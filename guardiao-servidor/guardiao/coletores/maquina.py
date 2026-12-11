"""Coletor da máquina: identidade e saúde, relógio, discos, opções de montagem e sysctl.

Tudo vem de arquivos de /proc e /etc pelo `Leitor`, menos o relógio (`timedatectl show`).
"""
from __future__ import annotations

import re
from datetime import timedelta

from guardiao import higiene, modelos, tempo
from guardiao.coletores.comum import Coleta, motivo

TIPOS = ("maquina", "relogio", "disco", "montagem", "sysctl")

_ERROS = (OSError, ValueError, KeyError, IndexError)
_PEQUENO = 64 * 1024
_CPUINFO = 4 * 1024 * 1024
_MOUNTS = 2 * 1024 * 1024
LIMITE_MONTAGENS = 4096

# Debian e Ubuntu trazem /etc/os-release como link para ../usr/lib/os-release.
ORIGENS_OS_RELEASE = ("/etc/os-release", "/usr/lib/os-release")
# (caminho, seguir_link). Primeiro a visão do processo 1: dentro do serviço (ProtectSystem, ProtectHome)
# a tabela própria do guardião mostra /usr, /etc e /home remontados só leitura, o que não é verdade lá fora.
ORIGENS_MONTAGENS = (("/proc/1/mounts", False), ("/proc/self/mounts", True))

# Sistemas de arquivos de disco de verdade (fora: tmpfs, proc, squashfs de snap, overlay e afins).
FS_REAIS = frozenset(("ext2", "ext3", "ext4", "xfs", "btrfs", "zfs", "f2fs", "jfs", "reiserfs", "vfat", "exfat",
                      "ntfs", "ntfs3", "fuseblk"))
PASTAS_MONTAGEM = tuple(modelos.tipo_de_fato("montagem")["chaves_fixas"])
CHAVES_SYSCTL = tuple(modelos.tipo_de_fato("sysctl")["chaves_fixas"])

# e_machine do cabeçalho ELF, para kernel sem /proc/sys/kernel/arch (anterior ao 6.1).
_ELF = {0x3E: "x86_64", 0xB7: "aarch64", 0x03: "i686", 0x28: "armv7l", 0xF3: "riscv64", 0x15: "ppc64le",
        0x16: "s390x"}
_SERVICOS_HORA = (("/run/chrony", "chrony.service"), ("/run/systemd/timesync", "systemd-timesyncd.service"),
                  ("/run/ntpd.pid", "ntp.service"), ("/run/ntpsec", "ntpsec.service"))
_OCTAL = re.compile(r"\\([0-7]{3})")


# ---------------------------------------------------------------------------
# Analisadores (funções puras)
# ---------------------------------------------------------------------------

def _analisar_os_release(texto: str) -> dict:
    """Linhas CHAVE=valor de /etc/os-release, sem aspas."""
    valores = {}
    for linha in texto.splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        chave, valor = linha.split("=", 1)
        valor = valor.strip()
        if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in "\"'":
            valor = valor[1:-1]
        valores[chave.strip()] = valor
    return valores


def _analisar_meminfo(texto: str) -> dict:
    """{'MemTotal': kb, ...}."""
    valores = {}
    for linha in texto.splitlines():
        nome, _, resto = linha.partition(":")
        partes = resto.split()
        if partes and partes[0].isdigit():
            valores[nome.strip()] = int(partes[0])
    return valores


def _analisar_cpus(texto: str) -> int:
    return sum(1 for linha in texto.splitlines() if re.match(r"processor\s*:", linha))


def _analisar_uptime(texto: str) -> int:
    segundos = float(texto.split()[0])
    if not 0 <= segundos < 10 ** 10:
        raise ValueError("uptime fora da faixa")
    return int(segundos)


def _analisar_carga(texto: str) -> float:
    carga = float(texto.split()[0])
    if not 0 <= carga < 10 ** 7:
        raise ValueError("carga fora da faixa")
    return carga


def _arquitetura_elf(cabecalho: bytes) -> str | None:
    if len(cabecalho) < 20 or cabecalho[:4] != b"\x7fELF":
        return None
    ordem = "little" if cabecalho[5] == 1 else "big"
    return _ELF.get(int.from_bytes(cabecalho[18:20], ordem))


def _analisar_timedatectl(texto: str) -> dict:
    """`timedatectl show` -> {'sincronizado', 'ntp_ligado', 'fuso'}; ValueError se faltar algo."""
    valores = dict(linha.split("=", 1) for linha in texto.splitlines() if "=" in linha)
    if "NTPSynchronized" not in valores or "NTP" not in valores:
        raise ValueError("saída sem NTP")
    fuso = higiene.limpar(valores.get("Timezone", ""), 100)
    if not fuso:
        raise ValueError("saída sem fuso")
    return {"sincronizado": valores["NTPSynchronized"].strip() == "yes",
            "ntp_ligado": valores["NTP"].strip() == "yes", "fuso": fuso}


def _desescapar(campo: str) -> str:
    """/proc/self/mounts troca espaço, tab, quebra e barra invertida por \\ooo."""
    return _OCTAL.sub(lambda m: chr(int(m.group(1), 8)), campo)


def _analisar_mounts(texto: str) -> list:
    """[(dispositivo, ponto, tipo_fs, [opções])] na ordem do arquivo. Linha malformada é pulada."""
    montagens = []
    for linha in texto.splitlines():
        partes = linha.split()
        if len(partes) < 4 or not partes[1].startswith("/"):
            continue
        montagens.append((_desescapar(partes[0]), _desescapar(partes[1]), partes[2], partes[3].split(",")))
    return montagens


def _contem(ponto: str, caminho: str) -> bool:
    return ponto == "/" or caminho == ponto or caminho.startswith(ponto.rstrip("/") + "/")


def _montagem_de(montagens: list, caminho: str):
    """A montagem que vale para o caminho: a última, entre as de ponto mais longo que o contém."""
    melhor = None
    for item in montagens:
        if _contem(item[1], caminho) and (melhor is None or len(item[1]) >= len(melhor[1])):
            melhor = item
    return melhor


def _valor_sysctl(texto: str) -> tuple:
    valor = higiene.limpar(texto.rstrip("\n"), higiene.LIMITE_SEGURO)
    inteiro = int(valor) if re.fullmatch(r"-?[0-9]{1,10}", valor) else None
    if inteiro is not None and not -2147483648 <= inteiro <= 2 ** 63:
        inteiro = None
    return valor, inteiro


# ---------------------------------------------------------------------------
# Coleta
# ---------------------------------------------------------------------------

def _texto(leitor, caminho: str, limite: int = _PEQUENO, seguir_link: bool = False) -> str:
    return leitor.ler_texto(caminho, limite, seguir_link=seguir_link)


def _os_release(leitor) -> dict:
    """A primeira origem legível vence; se nenhuma lê, sobe o último erro."""
    erro = None
    for caminho in ORIGENS_OS_RELEASE:
        try:
            return _analisar_os_release(_texto(leitor, caminho, seguir_link=True))
        except _ERROS as e:
            erro = e
    raise erro


def _arquitetura(leitor) -> str:
    try:
        arq = higiene.limpar(_texto(leitor, "/proc/sys/kernel/arch").strip(), 40)
        if arq:
            return arq
    except OSError:
        pass
    for binario in ("/usr/bin/env", "/bin/sh"):
        try:
            arq = _arquitetura_elf(leitor.ler(binario, 64, seguir_link=True))
        except OSError:
            continue
        if arq:
            return arq
    return "desconhecida"


def _maquina(c: Coleta, leitor, agora) -> None:
    boot_id = _texto(leitor, "/proc/sys/kernel/random/boot_id").strip()
    if not re.fullmatch(r"[0-9a-f-]{8,64}", boot_id):
        raise ValueError("boot_id malformado")
    hostname = higiene.limpar(_texto(leitor, "/proc/sys/kernel/hostname").strip(), 255)
    kernel = higiene.limpar(_texto(leitor, "/proc/sys/kernel/osrelease").strip(), 200)
    os_release = _os_release(leitor)
    ligado_s = _analisar_uptime(_texto(leitor, "/proc/uptime"))
    memoria = _analisar_meminfo(_texto(leitor, "/proc/meminfo"))
    cpus = _analisar_cpus(_texto(leitor, "/proc/cpuinfo", _CPUINFO))
    dados = {
        "boot_id": boot_id,
        "hostname": hostname,
        "kernel": kernel,
        "arquitetura": _arquitetura(leitor),
        "distro_id": higiene.limpar(os_release.get("ID", ""), 60).lower(),
        "distro_versao": higiene.limpar(os_release.get("VERSION_ID", ""), 60),
        "distro_nome": higiene.limpar(os_release.get("PRETTY_NAME", ""), 200),
        "boot_em": tempo.iso(agora - timedelta(seconds=ligado_s)),
        "ligado_s": ligado_s,
        "cpus": max(1, cpus),
        "carga_1m": _analisar_carga(_texto(leitor, "/proc/loadavg")),
        "mem_total_kb": memoria["MemTotal"],
        "mem_disponivel_kb": memoria.get("MemAvailable", memoria.get("MemFree", 0)),
        "swap_total_kb": memoria.get("SwapTotal", 0),
        "swap_livre_kb": memoria.get("SwapFree", 0),
        "reinicio_pendente": leitor.existe("/run/reboot-required"),
    }
    if not all(dados[k] for k in ("hostname", "kernel", "distro_id", "distro_versao", "distro_nome")):
        raise ValueError("identidade incompleta")
    c.fato("maquina", "maquina", dados)


def _relogio(c: Coleta, leitor) -> None:
    s = leitor.rodar("timedatectl")
    if motivo(s):
        c.erro("relogio", motivo(s))
        return
    try:
        dados = _analisar_timedatectl(s.saida)
    except ValueError:
        c.erro("relogio", "saída do timedatectl malformada")
        return
    dados["servico"] = None
    if dados["ntp_ligado"]:
        dados["servico"] = next((unidade for marca, unidade in _SERVICOS_HORA if leitor.existe(marca)), None)
    c.fato("relogio", "relogio", dados)


def _ler_montagens(leitor) -> list:
    erro: Exception = ValueError("tabela de montagens vazia")
    montagens = []
    for caminho, seguir in ORIGENS_MONTAGENS:
        try:
            montagens = _analisar_mounts(_texto(leitor, caminho, _MOUNTS, seguir))
        except _ERROS as e:
            erro = e
            continue
        if montagens:
            break
        erro = ValueError("tabela de montagens vazia")
    if not montagens:
        raise erro
    if len(montagens) > LIMITE_MONTAGENS:
        raise ValueError("montagens demais")
    return montagens


def _disco(c: Coleta, leitor, montagens: list) -> None:
    reais = {}
    for dispositivo, ponto, tipo_fs, opcoes in montagens:
        if tipo_fs in FS_REAIS:
            reais[ponto] = (dispositivo, tipo_fs, opcoes)
        else:
            reais.pop(ponto, None)  # montado por cima: o que vale é o último
    for ponto in sorted(reais):
        dispositivo, tipo_fs, opcoes = reais[ponto]
        espaco = leitor.espaco(ponto)
        total_kb, livre_kb = espaco.total // 1024, min(espaco.livre, espaco.total) // 1024
        uso = 0 if total_kb == 0 else round((total_kb - livre_kb) * 100 / total_kb)
        inodes = None
        if espaco.inodes > 0:
            inodes = round((espaco.inodes - min(espaco.inodes_livres, espaco.inodes)) * 100 / espaco.inodes)
        c.fato("disco", higiene.caminho_seguro(ponto), {
            "montagem": higiene.caminho_seguro(ponto),
            "dispositivo": higiene.limpar(dispositivo, 300) or "?",
            "tipo_fs": tipo_fs,
            "total_kb": total_kb,
            "livre_kb": livre_kb,
            "uso_pct": max(0, min(100, uso)),
            "inodes_uso_pct": inodes,
            "somente_leitura": "ro" in opcoes,
        })


def _montagem(c: Coleta, montagens: list) -> None:
    for pasta in PASTAS_MONTAGEM:
        item = _montagem_de(montagens, pasta)
        opcoes = [higiene.limpar(o, 200) for o in item[3]][:200] if item else []
        opcoes = [o for o in opcoes if o]
        c.fato("montagem", pasta, {
            "caminho": higiene.caminho_seguro(pasta),
            "separada": bool(item) and item[1] == pasta,
            "tipo_fs": higiene.limpar(item[2], 60) if item else None,
            "opcoes": opcoes,
            "noexec": "noexec" in opcoes,
            "nosuid": "nosuid" in opcoes,
            "nodev": "nodev" in opcoes,
        })


def _sysctl(c: Coleta, leitor) -> None:
    for chave in CHAVES_SYSCTL:
        try:
            texto = _texto(leitor, "/proc/sys/" + chave.replace(".", "/"), 4096)
        except FileNotFoundError:
            continue  # não existe neste kernel: o catálogo manda não gerar fato
        valor, inteiro = _valor_sysctl(texto)
        c.fato("sysctl", chave, {"nome": chave, "valor": valor, "inteiro": inteiro})


def coletar(leitor, cfg, agora, tipos=None, memoria=None, rede=None) -> Coleta:
    c = Coleta(TIPOS, tipos, agora)
    if c.quer("maquina"):
        try:
            _maquina(c, leitor, agora)
        except _ERROS:
            c.erro("maquina", "leitura indisponível")
    if c.quer("relogio"):
        try:
            _relogio(c, leitor)
        except _ERROS:
            c.erro("relogio", "leitura indisponível")
    if c.quer("disco", "montagem"):
        try:
            montagens = _ler_montagens(leitor)
        except _ERROS:
            c.erro_em([t for t in ("disco", "montagem") if c.quer(t)], "montagens ilegíveis")
            montagens = None
        if montagens is not None and c.quer("disco"):
            try:
                _disco(c, leitor, montagens)
            except _ERROS:
                c.erro("disco", "espaço em disco ilegível")
        if montagens is not None and c.quer("montagem"):
            try:
                _montagem(c, montagens)
            except _ERROS:
                c.erro("montagem", "leitura indisponível")
    if c.quer("sysctl"):
        try:
            _sysctl(c, leitor)
        except _ERROS:
            c.erro("sysctl", "sysctl ilegível")
    return c
