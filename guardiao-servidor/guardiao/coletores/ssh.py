"""Coletor do SSH: `ssh_servico`, `sshd_opcao`, `chave_autorizada` e `chave_servidor`.

A configuração vem de `sshd -T` (precisa de root). Das chaves só saem metadados e a impressão
digital no formato do OpenSSH; o comentário da chave e a chave inteira nunca saem daqui.
Arquivo de chaves autorizadas é lido sem seguir link.
"""
from __future__ import annotations

import base64
import binascii
import hashlib

from guardiao import higiene, sistema
from guardiao.coletores.comum import Coleta, motivo
from guardiao.coletores.contas import _analisar_passwd

TIPOS = ("ssh_servico", "sshd_opcao", "chave_autorizada", "chave_servidor")
MAX_ARQUIVO = 4 * 1024 * 1024
MAX_CHAVES_ARQUIVO = 1000
MAX_LISTA = 200
_ERROS = (OSError, ValueError, KeyError, IndexError)
ARQUIVOS_PADRAO = (".ssh/authorized_keys", ".ssh/authorized_keys2")
_PASTAS_UNIDADE = ("/etc/systemd/system", "/run/systemd/system", "/usr/lib/systemd/system", "/lib/systemd/system")
_PASTAS_DROPIN = ("/etc/systemd/system/ssh.socket.d", "/run/systemd/system/ssh.socket.d",
                  "/run/systemd/generator/ssh.socket.d", "/usr/lib/systemd/system/ssh.socket.d")
_TIPOS_CHAVE = {"ssh-rsa", "ssh-dss", "ssh-ed25519", "ssh-ed448", "ecdsa-sha2-nistp256", "ecdsa-sha2-nistp384",
                "ecdsa-sha2-nistp521", "sk-ecdsa-sha2-nistp256@openssh.com", "sk-ssh-ed25519@openssh.com"}
_BITS_FIXOS = {"ssh-ed25519": 256, "sk-ssh-ed25519@openssh.com": 256, "ssh-ed448": 456,
               "ecdsa-sha2-nistp256": 256, "ecdsa-sha2-nistp384": 384, "ecdsa-sha2-nistp521": 521,
               "sk-ecdsa-sha2-nistp256@openssh.com": 256}


# -- analisadores (puros) -------------------------------------------------------
def _analisar_sshd_t(texto: str) -> dict:
    """{nome: [valores]} na ordem em que o `sshd -T` escreve."""
    opcoes: dict = {}
    for linha in texto.splitlines():
        partes = linha.strip().split(None, 1)
        if not partes:
            continue
        opcoes.setdefault(partes[0].lower(), []).append(partes[1] if len(partes) > 1 else "")
    return opcoes


def _endereco_porta(texto: str):
    """'[::]:22', '0.0.0.0:22', '22' ou '::' -> (ip canônico ou None, porta ou None)."""
    texto = texto.strip()
    if texto.isdigit():
        return None, int(texto)
    if texto.startswith("["):
        fim = texto.find("]")
        ip, resto = texto[:fim + 1], texto[fim + 1:]
        porta = resto[1:] if resto.startswith(":") else ""
    elif texto.count(":") == 1:
        ip, porta = texto.split(":")
    else:
        ip, porta = texto, ""
    ip = ip.split()[0] if ip.split() else ip  # "listenaddress 0.0.0.0:22 rdomain x"
    return higiene.ip_canonico(ip), int(porta) if porta.isdigit() else None


def _analisar_listen_stream(textos: list) -> list:
    """Valores de ListenStream= em ordem de leitura; vazio zera a lista, como no systemd."""
    valores: list = []
    for texto in textos:
        for linha in texto.splitlines():
            limpa = linha.strip()
            if limpa.startswith("ListenStream="):
                valor = limpa.split("=", 1)[1].strip()
                valores = [] if not valor else valores + [valor]
    return valores


def _ler_string(blob: bytes, pos: int):
    if pos + 4 > len(blob):
        raise ValueError("blob curto")
    tamanho = int.from_bytes(blob[pos:pos + 4], "big")
    fim = pos + 4 + tamanho
    if fim > len(blob):
        raise ValueError("blob curto")
    return blob[pos + 4:fim], fim


def _bits(tipo: str, blob: bytes):
    if tipo in _BITS_FIXOS:
        return _BITS_FIXOS[tipo]
    if tipo in ("ssh-rsa", "ssh-dss"):
        _, pos = _ler_string(blob, 0)
        primeiro, pos = _ler_string(blob, pos)
        if tipo == "ssh-dss":
            return int.from_bytes(primeiro, "big").bit_length()
        modulo, _ = _ler_string(blob, pos)
        return int.from_bytes(modulo, "big").bit_length()
    return None


def _impressao(blob: bytes) -> str:
    return "SHA256:" + base64.b64encode(hashlib.sha256(blob).digest()).decode().rstrip("=")


def _separar_opcoes(texto: str):
    """Divide 'opcoes resto' respeitando aspas. Devolve (opcoes, resto)."""
    aspas = False
    for i, ch in enumerate(texto):
        if ch == '"':
            aspas = not aspas
        elif ch in " \t" and not aspas:
            return texto[:i], texto[i:].strip()
    return texto, ""


def _nomes_das_opcoes(texto: str) -> list:
    nomes, atual, aspas = [], "", False
    for ch in texto + ",":
        if ch == '"':
            aspas = not aspas
        if ch == "," and not aspas:
            nome = atual.split("=", 1)[0].strip().lower()
            if nome and nome not in nomes:
                nomes.append(higiene.limpar(nome, 40))
            atual = ""
            continue
        atual += ch
    return nomes


def _analisar_chave(linha: str):
    """Uma linha de authorized_keys ou .pub -> {tipo, impressao, bits, opcoes}, ou None se malformada."""
    limpa = linha.strip()
    if not limpa or limpa.startswith("#"):
        return None
    opcoes = []
    primeiro = limpa.split(None, 1)[0]
    if primeiro not in _TIPOS_CHAVE and not primeiro.endswith("-cert-v01@openssh.com"):
        texto_opcoes, limpa = _separar_opcoes(limpa)
        opcoes = _nomes_das_opcoes(texto_opcoes)
    partes = limpa.split(None, 2)
    if len(partes) < 2:
        return None
    tipo = partes[0]
    if tipo not in _TIPOS_CHAVE and not tipo.endswith("-cert-v01@openssh.com"):
        return None
    try:
        blob = base64.b64decode(partes[1], validate=True)
        interno, _ = _ler_string(blob, 0)
        if interno.decode("ascii") != tipo:
            return None
        bits = _bits(tipo, blob)
    except (binascii.Error, ValueError, UnicodeDecodeError):
        return None
    return {"tipo": tipo, "impressao": _impressao(blob), "bits": bits, "opcoes": opcoes}


# -- coleta -------------------------------------------------------------------
def _existe_em(leitor, pastas, nome: str) -> bool:
    return any(leitor.existe(f"{p}/{nome}") for p in pastas)


def _textos_socket(leitor) -> list:
    textos = []
    for pasta in _PASTAS_UNIDADE:
        try:
            textos.append(leitor.ler_texto(f"{pasta}/ssh.socket", MAX_ARQUIVO))
            break
        except OSError:
            continue
    for pasta in _PASTAS_DROPIN:
        try:
            nomes = leitor.listar(pasta, MAX_LISTA)
        except OSError:
            continue
        for nome in nomes:
            if nome.endswith(".conf"):
                try:
                    textos.append(leitor.ler_texto(f"{pasta}/{nome}", MAX_ARQUIVO))
                except OSError:
                    continue
    return textos


def _pid_vivo(leitor) -> bool:
    try:
        pid = int(leitor.ler_texto("/run/sshd.pid", 64).strip())
        return leitor.ler_texto(f"/proc/{pid}/comm", 64).strip().startswith("sshd")
    except (OSError, ValueError):
        return False


def _servico(c: Coleta, leitor, opcoes) -> None:
    quer = "/etc/systemd/system/{}.target.wants/{}"
    por_soquete = leitor.existe(quer.format("sockets", "ssh.socket"))
    unidade = None
    if por_soquete:
        unidade = "ssh.socket"
    else:
        for nome in ("ssh.service", "sshd.service"):
            if leitor.existe(quer.format("multi-user", nome)) or _existe_em(leitor, _PASTAS_UNIDADE, nome):
                unidade = nome
                break
    ativo = _pid_vivo(leitor) or (unidade is not None and leitor.existe(f"/run/systemd/units/invocation:{unidade}"))
    portas, enderecos = [], []
    if por_soquete:
        for valor in _analisar_listen_stream(_textos_socket(leitor)):
            ip, porta = _endereco_porta(valor)
            if porta is not None and porta not in portas:
                portas.append(porta)
            if ip and ip not in enderecos:
                enderecos.append(ip)
    elif opcoes is not None:
        for valor in opcoes.get("port", []):
            if valor.isdigit() and int(valor) not in portas:
                portas.append(int(valor))
        for valor in opcoes.get("listenaddress", []):
            ip, porta = _endereco_porta(valor)
            if porta is not None and porta not in portas:
                portas.append(porta)
            if ip and ip not in enderecos:
                enderecos.append(ip)
    c.fato("ssh_servico", "ssh_servico", {
        "ativo": ativo, "unidade": unidade, "por_soquete": por_soquete,
        "portas": portas[:MAX_LISTA], "enderecos": enderecos[:MAX_LISTA], "versao": None})


def _opcoes_fatos(c: Coleta, opcoes: dict) -> None:
    for nome, valores in opcoes.items():
        limpos = [higiene.limpar(v, higiene.LIMITE_SEGURO) for v in valores[:MAX_LISTA]]
        # o catálogo não aceita texto vazio em `valores`; `valor` guarda a primeira linha como veio
        nao_vazios = [v for v in limpos if v]
        if not nao_vazios:
            continue
        c.fato("sshd_opcao", higiene.limpar(nome, 100), {"nome": higiene.limpar(nome, 100),
                                                          "valor": limpos[0], "valores": nao_vazios})


def _arquivos_autorizados(opcoes, conta) -> list:
    """Caminhos de chaves autorizadas da conta, pelo AuthorizedKeysFile efetivo (ou o padrão)."""
    modelos_ = ARQUIVOS_PADRAO
    if opcoes and opcoes.get("authorizedkeysfile"):
        modelos_ = tuple(" ".join(opcoes["authorizedkeysfile"]).split())
    caminhos = []
    for modelo in modelos_:
        if modelo.lower() == "none":
            continue
        caminho = modelo.replace("%h", conta["home"]).replace("%u", conta["nome"]).replace("%%", "%")
        if "%" in caminho:
            continue  # %U, %i... dependem da conexão
        if not caminho.startswith("/"):
            caminho = conta["home"].rstrip("/") + "/" + caminho
        if caminho not in caminhos:
            caminhos.append(caminho)
    return caminhos


def _autorizadas(c: Coleta, leitor, opcoes) -> None:
    contas = _analisar_passwd(leitor.ler_texto("/etc/passwd", MAX_ARQUIVO))
    vistas = set()
    for conta in contas:
        if not conta["home"].startswith("/"):
            continue
        for caminho in _arquivos_autorizados(opcoes, conta):
            try:
                est = leitor.estado(caminho)
                if est.tipo != "arquivo":
                    raise sistema.CaminhoRecusado(0, "não é arquivo regular")
                texto = leitor.ler_texto(caminho, MAX_ARQUIVO)
            except (FileNotFoundError, NotADirectoryError):
                continue
            except sistema.CaminhoRecusado:
                # link (no arquivo ou no caminho) ou coisa estranha: nunca seguido; fica contado
                c.descartados["chave_autorizada"] = c.descartados.get("chave_autorizada", 0) + 1
                continue
            for linha in texto.splitlines()[:MAX_CHAVES_ARQUIVO]:
                chave = _analisar_chave(linha)
                if chave is None:
                    continue
                id_ = f"{conta['nome']}/{chave['impressao']}"
                if id_ in vistas:
                    continue
                vistas.add(id_)
                c.fato("chave_autorizada", id_, {
                    "usuario": conta["nome"], "arquivo": higiene.caminho_seguro(caminho),
                    "impressao": chave["impressao"], "tipo": chave["tipo"], "bits": chave["bits"],
                    "opcoes": chave["opcoes"][:MAX_LISTA], "modo": f"{est.modo:04o}", "dono_uid": est.uid})


def _servidor(c: Coleta, leitor) -> None:
    try:
        nomes = leitor.listar("/etc/ssh", MAX_LISTA)
    except FileNotFoundError:
        return
    for nome in nomes:
        if not (nome.startswith("ssh_host_") and nome.endswith("_key")):
            continue
        caminho = f"/etc/ssh/{nome}"
        est = leitor.estado(caminho)
        tipo = nome[len("ssh_host_"):-len("_key")] or None
        bits = None
        try:
            for linha in leitor.ler_texto(caminho + ".pub", 64 * 1024).splitlines():
                chave = _analisar_chave(linha)
                if chave:
                    bits = chave["bits"]
                    break
        except OSError:
            pass
        c.fato("chave_servidor", higiene.caminho_seguro(caminho), {
            "caminho": higiene.caminho_seguro(caminho), "tipo": higiene.limpar(tipo, 40) if tipo else None,
            "bits": bits, "modo": f"{est.modo:04o}", "uid": est.uid, "gid": est.gid})


def coletar(leitor, cfg, agora, tipos=None, memoria=None, rede=None) -> Coleta:
    c = Coleta(TIPOS, tipos, agora)
    opcoes, falha = None, ""
    if c.quer("ssh_servico", "sshd_opcao", "chave_autorizada"):
        try:
            s = leitor.rodar("sshd_efetivo")
            if s.ausente:
                opcoes = {}  # sem servidor SSH: nada a configurar, não é erro
            elif motivo(s):
                falha = motivo(s)
            else:
                opcoes = _analisar_sshd_t(s.saida)
        except _ERROS:
            falha = "falha ao rodar sshd -T"
    if c.quer("sshd_opcao"):
        if falha:
            c.erro("sshd_opcao", falha)
        else:
            _opcoes_fatos(c, opcoes)
    if c.quer("ssh_servico"):
        try:
            if falha and not leitor.existe("/etc/systemd/system/sockets.target.wants/ssh.socket"):
                c.erro("ssh_servico", falha)
            else:
                _servico(c, leitor, opcoes)
        except _ERROS:
            c.erro("ssh_servico", "falha ao ler o estado do SSH")
    if c.quer("chave_autorizada"):
        try:
            _autorizadas(c, leitor, opcoes)
        except _ERROS:
            c.erro("chave_autorizada", "falha ao ler as chaves autorizadas")
    if c.quer("chave_servidor"):
        try:
            _servidor(c, leitor)
        except _ERROS:
            c.erro("chave_servidor", "falha ao ler as chaves do servidor")
    return c
