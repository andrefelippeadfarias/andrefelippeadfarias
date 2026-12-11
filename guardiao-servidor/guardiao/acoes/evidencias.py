"""Coleta de evidências de um processo, antes de congelar ou encerrar.

Guarda em `<pasta de dados>/evidencias/<id da ação>.json` o retrato do processo (stat,
status, linha de comando mascarada, exe, cwd, descritores, maps, conexões) e, se couber, a
cópia do executável em `<id>.bin` (lida por `/proc/<pid>/exe`, por isso vale também para
binário apagado e memfd). Nunca lê `environ`. O diário leva só o nome do arquivo, o
SHA-256 do binário e o tamanho: o que o processo controla fica fora dele.
"""

from __future__ import annotations

import hashlib
import json
import os
import stat as st_

from guardiao import higiene, principal, tempo
from guardiao.sistema import CaminhoRecusado, ErroSistema, IdentidadeDivergente, inicio_do_stat

KIB = 1024
MEBI = 1024 * KIB
MAX_FD = 64
MAX_MAPS = 64 * KIB
MAX_TEXTO = 64 * KIB
MAX_BINARIO = 20 * MEBI
MAX_PASTA = 500 * MEBI
PASTA = "evidencias"
BOOT_ID = "/proc/sys/kernel/random/boot_id"


def _registrar(amb, registro: str, acao, motivo: str = "", **campos) -> str:
    amb.diario.registrar(registro, acao=acao.para_dict(), motivo=motivo, **campos)
    return registro


def _texto(amb, caminho: str, limite: int = MAX_TEXTO) -> str:
    return amb.leitor.ler(caminho, limite).decode("utf-8", "replace")


def _linha_de_comando(bruto: bytes) -> str:
    partes = [p.decode("utf-8", "replace") for p in bruto.split(b"\x00") if p]
    return higiene.mascarar_segredos(higiene.limpar(" ".join(partes), None))


def _ler_tudo(amb, pid: int) -> tuple:
    """(dados, erros): cada leitura em separado; a que falha vira só o nome do erro."""
    base = f"/proc/{pid}"
    dados, erros = {}, {}

    def guardar(nome, funcao):
        try:
            dados[nome] = funcao()
        except (OSError, ValueError, ErroSistema) as e:
            erros[nome] = type(e).__name__

    guardar("status", lambda: higiene.limpar(_texto(amb, f"{base}/status"), None))
    guardar("cmdline", lambda: _linha_de_comando(amb.leitor.ler(f"{base}/cmdline", MAX_TEXTO)))
    guardar("exe", lambda: higiene.limpar(amb.leitor.link(f"{base}/exe"), None))
    guardar("cwd", lambda: higiene.limpar(amb.leitor.link(f"{base}/cwd"), None))
    guardar("fd", lambda: _descritores(amb, f"{base}/fd"))
    guardar("maps", lambda: _texto(amb, f"{base}/maps", MAX_MAPS))
    guardar("conexoes", lambda: _conexoes(amb, pid))
    return dados, erros


def _descritores(amb, pasta: str) -> dict:
    nomes = amb.leitor.listar(pasta, MAX_FD + 1)
    alvos = {}
    for nome in nomes[:MAX_FD]:
        try:
            alvos[nome] = higiene.limpar(amb.leitor.link(f"{pasta}/{nome}"), None)
        except OSError as e:
            alvos[nome] = f"<{type(e).__name__}>"
    return {"alvos": alvos, "cortado": len(nomes) > MAX_FD}


def _conexoes(amb, pid: int) -> list:
    saida = amb.leitor.rodar("ss_conexoes")
    if not saida.ok:
        raise ValueError("ss_conexoes sem saída")
    marca = f"pid={pid},"
    return [higiene.limpar(linha, None) for linha in saida.saida.splitlines() if marca in linha]


def _ocupado(pasta: str) -> int:
    total = 0
    with os.scandir(pasta) as itens:
        for item in itens:
            if item.is_file(follow_symlinks=False):
                total += item.stat(follow_symlinks=False).st_size
    return total


def _binario(amb, exe, pid: int, inicio: int, pasta: str):
    """(bytes, nota): os bytes do executável, ou None e o motivo de não copiar.

    Lê pelo link do kernel (`Leitor.ler_exe`), que abre também binário apagado e memfd, e
    confere a hora de início antes e depois da leitura.
    """
    if not exe:
        return None, "executável ilegível"
    if _ocupado(pasta) >= MAX_PASTA:
        return None, "pasta de evidências cheia (500 MiB)"
    try:
        bruto = amb.leitor.ler_exe(pid, inicio, MAX_BINARIO + 1)
    except IdentidadeDivergente:
        return None, "processo trocou durante a cópia"
    except CaminhoRecusado:
        return None, "executável não é arquivo regular"
    except (OSError, ErroSistema) as e:
        return None, f"executável ilegível ({type(e).__name__})"
    if len(bruto) > MAX_BINARIO:
        return None, "executável maior que 20 MiB"
    return bruto, ""


def _pasta(amb) -> str:
    pasta = os.path.join(str(amb.pasta_dados), PASTA)
    os.makedirs(pasta, mode=0o700, exist_ok=True)
    if not st_.S_ISDIR(os.lstat(pasta).st_mode):
        raise NotADirectoryError("a pasta de evidências não é pasta")
    os.chmod(pasta, 0o700)
    return pasta


def _criar(caminho: str) -> int:
    return os.open(caminho, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)


def _escrever(fd: int, dados: bytes) -> None:
    with os.fdopen(fd, "wb") as f:
        f.write(dados)
        f.flush()
        os.fsync(f.fileno())


def coletar(amb, acao) -> str:
    """Confere a identidade, lê o retrato do processo e grava; não muda o servidor."""
    _registrar(amb, "intencao", acao)
    if principal.modo_efetivo(amb) == "parado":
        return _registrar(amb, "faria", acao, "guardião parado")
    pid, inicio, boot = acao.alvo["pid"], acao.alvo["inicio"], acao.alvo["boot_id"]
    try:
        texto_stat = _texto(amb, f"/proc/{pid}/stat", 4096)
    except OSError:
        return _registrar(amb, "falhou", acao, "o processo não existe mais")
    try:
        atual = inicio_do_stat(texto_stat)
    except ValueError:
        return _registrar(amb, "falhou", acao, "stat do processo ilegível")
    try:
        boot_atual = amb.leitor.ler_texto(BOOT_ID, 128).strip()
    except OSError:
        boot_atual = boot  # sem como ler o boot, vale o início
    # A fotografia guarda o boot_id sem hífens; o arquivo do kernel tem hífens.
    if atual != inicio or str(boot_atual).replace("-", "").lower() != str(boot).replace("-", "").lower():
        return _registrar(amb, "divergente", acao, "o pid agora é de outro processo")
    dados, erros = _ler_tudo(amb, pid)
    dados["stat"] = higiene.limpar(texto_stat, None)
    try:
        pasta = _pasta(amb)
    except OSError as e:
        return _registrar(amb, "falhou", acao, f"não deu para preparar a pasta de evidências ({type(e).__name__})")
    try:
        arquivo = os.path.join(pasta, f"{acao.id}.json")
        fd = _criar(arquivo)
    except FileExistsError:
        return _registrar(amb, "falhou", acao, "arquivo de evidência já existe")
    except OSError as e:
        return _registrar(amb, "falhou", acao, f"não deu para criar a evidência ({type(e).__name__})")
    binario = {"copiado": False, "sha256": None, "tamanho": None, "nota": ""}
    try:
        bruto, nota = _binario(amb, dados.get("exe"), pid, inicio, pasta)
        if bruto is None:
            binario["nota"] = nota
        else:
            _escrever(_criar(os.path.join(pasta, f"{acao.id}.bin")), bruto)
            binario.update(copiado=True, sha256=hashlib.sha256(bruto).hexdigest(), tamanho=len(bruto))
    except OSError as e:
        binario["nota"] = f"cópia do executável falhou ({type(e).__name__})"
    retrato = {"acao": acao.id, "pid": pid, "inicio": inicio, "boot_id": boot,
               "instante": tempo.iso(amb.relogio()), **dados, "erros": erros, "binario": binario}
    try:
        _escrever(fd, json.dumps(retrato, ensure_ascii=False, sort_keys=True, indent=1).encode("utf-8"))
    except (OSError, TypeError, ValueError) as e:
        return _registrar(amb, "falhou", acao, f"não deu para gravar a evidência ({type(e).__name__})")
    return _registrar(amb, "feito", acao, depois={"arquivo": arquivo, "sha256": binario["sha256"],
                                                  "tamanho": binario["tamanho"]})


ACOES = {"coletar_evidencias": (coletar, None)}
