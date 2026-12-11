"""Coletor de arquivos: críticos, logs, SUID, uploads, sites, wp-config e certificados.

Tudo pelo `Leitor`, sem seguir link (a não ser nos certificados do config, que no
Let's Encrypt são links por natureza). Conteúdo de terceiros nunca vira chave nem motivo.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import ipaddress
import posixpath
import re
from datetime import datetime

from guardiao import higiene, ia, modelos, tempo
from guardiao.coletores.comum import Coleta, motivo
from guardiao.coletores.contas import _analisar_passwd, _shell_de_login
from guardiao.sistema import ErroSistema

TIPOS = ("arquivo_critico", "arquivo_log", "suid", "upload_suspeito", "web_exposto", "wp_config", "certificado",
         "arquivo_agente", "chave_ia")
_ERROS = (OSError, ValueError, KeyError, IndexError)

MAX_SOMA = 64 * 1024 * 1024        # arquivo maior que isto fica sem soma
MAX_ITENS_PASTA = 5000             # soma de pasta: itens no total
MAX_FUNDO_PASTA = 8                # soma de pasta: níveis
MAX_SUID = 5000
MAX_DPKG = 300                     # consultas ao dpkg por coleta; o resto fica sem resposta
MAX_UPLOAD_ITENS = 20000           # entradas visitadas por pasta de upload
MAX_UPLOAD_FUNDO = 12
MAX_UPLOAD_FATOS = 1000
MAX_RAIZ_SITE = 2000
MAX_WP_CONFIG = 256 * 1024
MAX_CERT = 256 * 1024
AMOSTRA = 1500
MAX_AGENTE = 256 * 1024            # bytes lidos por arquivo de agente ou de chave
MAX_ARQUIVOS_IA = 400              # arquivos de agente e de chave examinados por coleta
MAX_CONTAS_IA = 50                 # pastas pessoais olhadas
MAX_PASSWD = 4 * 1024 * 1024
MAX_PASTA_DE_REGRAS = 200          # nomes listados em .cursor/rules/ antes de filtrar
NOMES_COM_CHAVE = (".env", ".env.local", ".env.production", ".env.prod", ".env.development", ".bashrc", ".profile",
                   ".zshrc", ".bash_profile", ".netrc", ".claude.json", ".config/openai/config.json",
                   ".openai/auth.json", ".anthropic/config.json", ".codex/auth.json", ".gemini/.env",
                   "docker-compose.yml", "docker-compose.yaml", "config.json", "settings.json", "wp-config.php",
                   ".npmrc")

CRITICOS = (
    ("/etc/passwd", "contas"), ("/etc/shadow", "contas"), ("/etc/group", "contas"), ("/etc/gshadow", "contas"),
    ("/etc/sudoers", "sudo"), ("/etc/sudoers.d", "sudo"),
    ("/etc/ssh/sshd_config", "ssh"), ("/etc/ssh/sshd_config.d", "ssh"), ("/root/.ssh/authorized_keys", "ssh"),
    ("/etc/crontab", "agendamento"), ("/etc/cron.d", "agendamento"), ("/var/spool/cron/crontabs", "agendamento"),
    ("/etc/pam.d/common-auth", "pam"), ("/etc/pam.d/sshd", "pam"), ("/etc/pam.d/sudo", "pam"),
    ("/etc/ld.so.preload", "rede"), ("/etc/hosts", "rede"), ("/etc/resolv.conf", "rede"),
    ("/etc/nsswitch.conf", "rede"),
    ("/etc/guardiao/config.json", "guardiao"), ("/opt/guardiao", "guardiao"),
    ("/etc/systemd/system/guardiao.service", "guardiao"),
    ("/etc/systemd/system/ollama.service", "ollama"),
)
LOGS = ("/var/log/auth.log", "/var/log/syslog")

_TIPO_CRITICO = {"arquivo": "arquivo", "pasta": "pasta", "link": "link"}


def _modo(m: int) -> str:
    return f"{m & 0o7777:04o}"


def _instante(mtime: float) -> str:
    return tempo.iso(tempo.de_epoch(int(mtime)))


def _soma(leitor, caminho: str):
    try:
        return leitor.resumo(caminho, MAX_SOMA)
    except OSError:
        return None


def _soma_pasta(leitor, caminho: str):
    """Soma da lista ordenada de 'nome modo soma' do que há dentro (recursiva). None se passou do teto."""
    linhas, contagem = [], [0]

    def visitar(pasta: str, prefixo: str, fundo: int) -> bool:
        if fundo > MAX_FUNDO_PASTA:
            return False
        nomes = leitor.listar(pasta, MAX_ITENS_PASTA + 1)
        for nome in nomes:
            contagem[0] += 1
            if contagem[0] > MAX_ITENS_PASTA:
                return False
            filho = pasta.rstrip("/") + "/" + nome
            st = leitor.estado(filho)
            relativo = prefixo + higiene.codificar(nome)
            if st.tipo == "arquivo":
                soma = _soma(leitor, filho) or "-"
            elif st.tipo == "link":
                soma = hashlib.sha256(higiene.codificar(leitor.link(filho)).encode()).hexdigest()
            else:
                soma = "-"
            linhas.append(f"{relativo} {st.tipo} {_modo(st.modo)} {st.uid} {st.gid} {soma}")
            if st.tipo == "pasta" and not visitar(filho, relativo + "/", fundo + 1):
                return False
        return True

    if not visitar(caminho, "", 0):
        return None
    return hashlib.sha256("\n".join(sorted(linhas)).encode()).hexdigest()


def _criticos(cfg) -> list:
    itens, vistos = [], set()
    extras = [(p, "extra") for p in cfg.get("arquivos", {}).get("criticos_extras", [])]
    for caminho, papel in list(CRITICOS) + extras:
        if caminho not in vistos:
            vistos.add(caminho)
            itens.append((caminho, papel))
    return itens


def _coletar_criticos(c: Coleta, leitor, cfg) -> None:
    for caminho, papel in _criticos(cfg):
        chave = higiene.caminho_seguro(caminho)
        dados = {"caminho": chave, "existe": False, "papel": papel, "tipo": None, "sha256": None, "modo": None,
                 "uid": None, "gid": None, "tamanho": None, "modificado_em": None}
        try:
            st = leitor.estado(caminho)
        except FileNotFoundError:
            c.fato("arquivo_critico", chave, dados)
            continue
        tipo = _TIPO_CRITICO.get(st.tipo, "outro")
        if tipo == "arquivo":
            soma = _soma(leitor, caminho)
        elif tipo == "pasta":
            soma = _soma_pasta(leitor, caminho)
        elif tipo == "link":
            soma = hashlib.sha256(higiene.codificar(leitor.link(caminho)).encode()).hexdigest()
        else:
            soma = None
        dados.update(existe=True, tipo=tipo, sha256=soma, modo=_modo(st.modo), uid=st.uid, gid=st.gid,
                     tamanho=st.tamanho, modificado_em=_instante(st.mtime))
        c.fato("arquivo_critico", chave, dados)


def _coletar_logs(c: Coleta, leitor, cfg) -> None:
    caminhos = list(LOGS) + [p for p in cfg.get("web", {}).get("logs", []) if p not in LOGS]
    for caminho in caminhos:
        try:
            st = leitor.estado(caminho)
        except FileNotFoundError:
            continue
        if st.tipo != "arquivo":
            continue
        chave = higiene.caminho_seguro(caminho)
        c.fato("arquivo_log", chave, {"caminho": chave, "tamanho": st.tamanho, "inode": st.inode,
                                      "modo": _modo(st.modo), "uid": st.uid, "gid": st.gid,
                                      "modificado_em": _instante(st.mtime)})


# -- SUID -----------------------------------------------------------------------
def _analisar_find_suid(texto: str) -> list:
    """Registros de `find -printf '%m\\t%U\\t%G\\t%s\\t%p\\0'`: [{modo, uid, gid, tamanho, caminho}].

    O caminho vem por último e pode ter tabulação ou quebra de linha: divide-se só nas
    quatro primeiras tabulações. Registro sem o NUL final (saída cortada) é descartado.
    """
    registros = texto.split("\0")
    itens = []
    for registro in registros[:-1]:
        partes = registro.split("\t", 4)
        if len(partes) != 5 or not partes[4].startswith("/"):
            continue
        try:
            modo, uid, gid, tamanho = int(partes[0], 8), int(partes[1]), int(partes[2]), int(partes[3])
        except ValueError:
            continue
        if min(uid, gid, tamanho) < 0 or not modo & 0o6000:
            continue
        itens.append({"modo": modo, "uid": uid, "gid": gid, "tamanho": tamanho, "caminho": partes[4]})
    return itens


def _de_pacote(leitor, caminho: str):
    """dpkg -S: True se o arquivo é de pacote, False se não é, None se não deu para saber."""
    try:
        s = leitor.rodar("dpkg_dono", arquivo=caminho)
    except ErroSistema:
        return None
    if s.ausente or s.esgotou or s.truncada or s.codigo not in (0, 1):
        return None
    return s.codigo == 0


def amostra_de(cabeca: bytes):
    """Primeiros AMOSTRA caracteres de bytes do invasor, para o cérebro (P-03); None se vazio."""
    if not cabeca:
        return None
    texto = bytes(cabeca).decode("utf-8", errors="replace")[:AMOSTRA]
    return texto[:modelos.LIMITE_HOSTIL] or None


def _coletar_suid(c: Coleta, leitor) -> None:
    s = leitor.rodar("find_suid", raiz="/")
    if motivo(s):
        c.erro("suid", motivo(s))
        return
    itens = _analisar_find_suid(s.saida)
    if len(itens) > MAX_SUID:
        c.erro("suid", "lista de SUID longa demais")
        return
    consultas = 0
    for item in itens:
        modo, uid, gid, soma = item["modo"], item["uid"], item["gid"], None
        de_pacote = None
        if consultas < MAX_DPKG:
            consultas += 1
            de_pacote = _de_pacote(leitor, item["caminho"])
        try:
            st = leitor.estado(item["caminho"])
        except OSError:
            st = None
        if st is not None and st.tipo == "arquivo":
            modo, uid, gid = st.modo, st.uid, st.gid
            soma = _soma(leitor, item["caminho"])
        chave = higiene.caminho_seguro(item["caminho"])
        c.fato("suid", chave, {"caminho": chave, "modo": _modo(modo), "uid": uid, "gid": gid,
                               "suid": bool(modo & 0o4000), "sgid": bool(modo & 0o2000),
                               "de_pacote": de_pacote, "sha256": soma})


# -- uploads ----------------------------------------------------------------------
_EXT_PHP = (".php", ".phtml", ".phar", ".php3", ".php4", ".php5", ".php7", ".php8", ".pht", ".phps")
_EXT_SCRIPT = (".pl", ".py", ".sh", ".cgi", ".bash", ".rb")


def _classe_upload(nome: str, cabeca: bytes, executavel: bool):
    """Classe do arquivo de upload, ou None se é inofensivo. `cabeca`: os primeiros bytes."""
    baixo = nome.lower()
    if cabeca.startswith(b"\x7fELF"):
        return "elf"
    if baixo.endswith(_EXT_PHP) or b"<?php" in cabeca.lower():
        return "php"
    if baixo == ".htaccess" or baixo == ".user.ini":
        return "htaccess"
    if baixo.endswith(_EXT_SCRIPT) or cabeca.startswith(b"#!"):
        return "script"
    if executavel:
        return "executavel"
    return None


def _coletar_uploads(c: Coleta, leitor, cfg) -> None:
    achados = []
    for pasta in cfg.get("web", {}).get("pastas_upload", []):
        try:
            raiz = leitor.estado(pasta)
        except FileNotFoundError:
            continue
        if raiz.tipo != "pasta":
            continue
        visitados = [0]

        def visitar(atual: str, fundo: int) -> None:
            nomes = leitor.listar(atual, MAX_UPLOAD_ITENS + 1)
            for nome in nomes:
                visitados[0] += 1
                if visitados[0] > MAX_UPLOAD_ITENS:
                    raise ValueError("pasta de upload grande demais")
                caminho = atual.rstrip("/") + "/" + nome
                st = leitor.estado(caminho)  # lstat: link fica como link e nunca é seguido
                if st.tipo == "pasta":
                    if fundo >= MAX_UPLOAD_FUNDO:
                        raise ValueError("pasta de upload funda demais")
                    visitar(caminho, fundo + 1)
                elif st.tipo == "arquivo":
                    try:
                        cabeca = leitor.ler(caminho, AMOSTRA)
                        legivel = True
                    except OSError:
                        cabeca, legivel = b"", False
                    classe = _classe_upload(nome, cabeca, bool(st.modo & 0o111))
                    if classe:
                        achados.append((pasta, caminho, nome, classe, st, amostra_de(cabeca) if legivel else None))

        visitar(pasta, 0)
    if len(achados) > MAX_UPLOAD_FATOS:
        raise ValueError("arquivos suspeitos demais")
    for pasta, caminho, nome, classe, st, amostra in achados:
        chave = higiene.caminho_seguro(caminho)
        soma = None
        if st.tamanho <= cfg.get("quarentena", {}).get("tamanho_max_mb", 50) * 1024 * 1024:
            soma = _soma(leitor, caminho)
        c.fato("upload_suspeito", chave, {
            "pasta": higiene.caminho_seguro(pasta), "caminho": chave, "nome": nome[:modelos.LIMITE_HOSTIL],
            "classe": classe, "executavel": bool(st.modo & 0o111), "tamanho": st.tamanho, "uid": st.uid,
            "modo": _modo(st.modo), "modificado_em": _instante(st.mtime), "sha256": soma, "amostra": amostra})


# -- sites ------------------------------------------------------------------------
_COPIA_CONFIG = re.compile(r"^(wp-config|config|configuration|settings|local\.xml|database)"
                           r".*(\.bak|\.old|\.orig|\.save|\.swp|\.swo|\.txt|\.dist|\.copy|~|\.php\d|\.tmp)$", re.I)
_EXPOSTOS = (
    (re.compile(r"^\.git$|^\.svn$|^\.hg$"), "git"),
    (re.compile(r"^\.env(\..*)?$", re.I), "env"),
    (_COPIA_CONFIG, "copia_config"),
    (re.compile(r"\.sql(\.gz|\.bz2|\.xz|\.zip)?$", re.I), "dump_sql"),
    (re.compile(r"^id_(rsa|dsa|ecdsa|ed25519)$|\.(pem|key|p12|pfx)$", re.I), "chave_privada"),
    (re.compile(r"^(php)?info\.php$|^phpinfo\.php\d?$|^test\.php$", re.I), "phpinfo"),
    (re.compile(r"\.(zip|tar|tar\.gz|tgz|tar\.bz2|tar\.xz|rar|7z|bak|old|swp|log)$|^\.htpasswd$|^\.DS_Store$", re.I),
     "outro"),
)


def _classe_exposto(nome: str):
    for padrao, classe in _EXPOSTOS:
        if padrao.search(nome):
            return classe
    return None


def _sites(cfg) -> list:
    return [s["caminho"] for s in cfg.get("web", {}).get("sites_wordpress", []) if s.get("caminho")]


def _coletar_expostos(c: Coleta, leitor, cfg) -> None:
    for site in _sites(cfg):
        try:
            raiz = leitor.estado(site)
        except FileNotFoundError:
            continue
        if raiz.tipo != "pasta":
            continue
        nomes = leitor.listar(site, MAX_RAIZ_SITE + 1)
        if len(nomes) > MAX_RAIZ_SITE:
            raise ValueError("raiz de site grande demais")
        for nome in nomes:
            classe = _classe_exposto(nome)
            if classe is None:
                continue
            caminho = site.rstrip("/") + "/" + nome
            st = leitor.estado(caminho)
            if st.tipo not in ("arquivo", "pasta"):
                continue
            chave = higiene.caminho_seguro(caminho)
            c.fato("web_exposto", chave, {"site": higiene.caminho_seguro(site), "caminho": chave, "classe": classe,
                                          "tamanho": st.tamanho, "modo": _modo(st.modo), "uid": st.uid,
                                          "legivel_por_outros": bool(st.modo & 0o004)})


def _constante(texto: str, nome: str) -> bool:
    """A constante do wp-config está definida como verdadeira? Ignora linhas comentadas."""
    padrao = re.compile(r"define\s*\(\s*['\"]" + nome + r"['\"]\s*,\s*(true|1|'1'|\"1\")\s*\)", re.I)
    for linha in texto.splitlines():
        limpa = linha.strip()
        if limpa.startswith(("//", "#", "*", "/*")):
            continue
        if padrao.search(limpa):
            return True
    return False


def _analisar_wp_config(texto: str) -> dict:
    return {"edicao_desligada": _constante(texto, "DISALLOW_FILE_EDIT"),
            "depuracao_ligada": _constante(texto, "WP_DEBUG")}


def _coletar_wp_config(c: Coleta, leitor, cfg) -> None:
    for site in _sites(cfg):
        caminho = None
        for candidato in (site.rstrip("/") + "/wp-config.php", site.rstrip("/").rsplit("/", 1)[0] + "/wp-config.php"):
            try:
                st = leitor.estado(candidato)
            except FileNotFoundError:
                continue
            if st.tipo == "arquivo":
                caminho = candidato
                break
        if caminho is None:
            continue
        try:
            constantes = _analisar_wp_config(leitor.ler_texto(caminho, MAX_WP_CONFIG))
        except OSError:
            constantes = {"edicao_desligada": None, "depuracao_ligada": None}
        chave = higiene.caminho_seguro(caminho)
        c.fato("wp_config", chave, dict(constantes, site=higiene.caminho_seguro(site), caminho=chave,
                                         modo=_modo(st.modo), uid=st.uid, gid=st.gid,
                                         legivel_por_outros=bool(st.modo & 0o004)))


# -- certificados -----------------------------------------------------------------
_MESES = {m: i for i, m in enumerate(("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov",
                                      "Dec"), 1)}


def _data_openssl(texto: str) -> datetime:
    """'Jan  8 01:04:22 2027 GMT' (dia com dois espaços) -> datetime em UTC."""
    partes = texto.split()
    if len(partes) != 5 or partes[4] != "GMT":
        raise ValueError("data do openssl fora do formato")
    h, mi, se = (int(x) for x in partes[2].split(":"))
    return datetime(int(partes[3]), _MESES[partes[0]], int(partes[1]), h, mi, se, tzinfo=tempo.UTC)


def _analisar_x509(texto: str) -> dict:
    """{fim, sujeito, emissor} da saída de `openssl x509 -noout -enddate -subject -issuer`."""
    campos = {}
    for linha in texto.splitlines():
        nome, _, valor = linha.partition("=")
        if nome in ("notAfter", "subject", "issuer") and nome not in campos:
            campos[nome] = valor.strip()
    return {"fim": _data_openssl(campos["notAfter"]), "sujeito": campos["subject"], "emissor": campos["issuer"]}


def _tlv(der: bytes, i: int) -> tuple:
    """(etiqueta, início do conteúdo, fim do conteúdo) do elemento DER em `i`."""
    etiqueta, tam = der[i], der[i + 1]
    i += 2
    if tam & 0x80:
        n = tam & 0x7F
        if not 1 <= n <= 4:
            raise ValueError("tamanho DER inválido")
        tam = int.from_bytes(der[i:i + n], "big")
        i += n
    if i + tam > len(der):
        raise ValueError("DER cortado")
    return etiqueta, i, i + tam


def _filhos(der: bytes, inicio: int, fim: int) -> list:
    itens = []
    while inicio < fim:
        item = _tlv(der, inicio)
        itens.append(item)
        inicio = item[2]
    return itens


def _tempo_der(etiqueta: int, valor: bytes) -> datetime:
    texto = valor.decode("ascii")
    if etiqueta == 0x17:
        ano = int(texto[:2])
        texto = str(ano + (1900 if ano >= 50 else 2000)) + texto[2:]
    elif etiqueta != 0x18:
        raise ValueError("tempo DER desconhecido")
    return datetime.strptime(texto, "%Y%m%d%H%M%SZ").replace(tzinfo=tempo.UTC)


_OID_SAN = bytes.fromhex("551d11")


def _analisar_pem(texto: str) -> dict:
    """{inicio, nomes} do primeiro certificado de um PEM, lendo o DER à mão (só biblioteca padrão)."""
    m = re.search(r"-----BEGIN CERTIFICATE-----(.+?)-----END CERTIFICATE-----", texto, re.S)
    if not m:
        raise ValueError("sem certificado PEM")
    try:
        der = base64.b64decode("".join(m.group(1).split()), validate=True)
    except binascii.Error as e:
        raise ValueError("base64 inválido") from e
    _, a, b = _tlv(der, 0)
    _, a, b = _tlv(der, a)                      # tbsCertificate
    campos = _filhos(der, a, b)
    if campos and campos[0][0] == 0xA0:         # versão explícita
        campos = campos[1:]
    validade = _filhos(der, campos[3][1], campos[3][2])
    inicio = _tempo_der(validade[0][0], der[validade[0][1]:validade[0][2]])
    nomes = []
    for etiqueta, x, y in campos[6:]:
        if etiqueta != 0xA3:
            continue
        _, x, y = _tlv(der, x)
        for _, ex, ey in _filhos(der, x, y):
            partes = _filhos(der, ex, ey)
            if der[partes[0][1]:partes[0][2]] != _OID_SAN:
                continue
            _, sx, sy = _tlv(der, partes[-1][1])
            for et, nx, ny in _filhos(der, sx, sy):
                if et == 0x82:
                    nomes.append(der[nx:ny].decode("ascii", "replace"))
                elif et == 0x87:
                    nomes.append(str(ipaddress.ip_address(der[nx:ny])))
    return {"inicio": inicio, "nomes": nomes}


def _chave_ao_lado(leitor, caminho: str):
    pasta, _, nome = caminho.rpartition("/")
    base = nome.rsplit(".", 1)[0]
    candidatos = [pasta + "/privkey.pem"] if nome in ("fullchain.pem", "cert.pem", "chain.pem") else []
    candidatos += [pasta + "/" + base + ".key", pasta + "/" + base + ".key.pem"]
    for candidato in candidatos:
        try:
            st = leitor.estado(candidato, seguir_link=True)
        except OSError:
            continue
        if st.tipo == "arquivo":
            return higiene.caminho_seguro(candidato), _modo(st.modo)
    return None, None


def _coletar_certificados(c: Coleta, leitor, cfg, agora) -> None:
    for caminho in cfg.get("arquivos", {}).get("certificados", []):
        try:
            s = leitor.rodar("openssl_certificado", arquivo=caminho)
        except ErroSistema:
            c.erro("certificado", "caminho de certificado fora das pastas permitidas")
            return
        if motivo(s):
            if not s.ausente and not s.esgotou and not leitor.existe(caminho):
                continue  # certificado do config que não existe: fora da lista
            c.erro("certificado", motivo(s))
            return
        x509 = _analisar_x509(s.saida)
        try:
            pem = _analisar_pem(leitor.ler_texto(caminho, MAX_CERT, seguir_link=True))
        except _ERROS:
            pem = {"inicio": None, "nomes": []}  # sem início o fato é descartado e contado
        chave_caminho, chave_modo = _chave_ao_lado(leitor, caminho)
        segura = higiene.caminho_seguro(caminho)
        restam = (x509["fim"] - agora).total_seconds()
        c.fato("certificado", segura, {
            "caminho": segura, "sujeito": higiene.limpar(x509["sujeito"], 500) or "-",
            "emissor": higiene.limpar(x509["emissor"], 500) or "-",
            "nomes": [higiene.limpar(n, 253) for n in pem["nomes"][:100] if higiene.limpar(n, 253)],
            "inicio": tempo.iso(pem["inicio"]) if pem["inicio"] else None, "fim": tempo.iso(x509["fim"]),
            "dias_restantes": max(-36500, int(restam // 86400)),
            "autoassinado": x509["sujeito"] == x509["emissor"],
            "chave_caminho": chave_caminho, "chave_modo": chave_modo})


# -- arquivos de agente de IA e chaves de API ---------------------------------------
def _normal(caminho):
    """Caminho absoluto na forma normal (sem "//", "/./", ".." nem barra no fim), ou None se não é absoluto."""
    if not isinstance(caminho, str) or not caminho.startswith("/"):
        return None
    normal = posixpath.normpath(caminho)
    if normal.startswith("//"):  # normpath guarda as duas barras do começo
        normal = "/" + normal.lstrip("/")
    return normal


def _lugares_ia(leitor, cfg) -> list:
    """Pastas onde procurar: pessoais (contas com shell de login e root), sites e pasta-mãe, pastas de projeto."""
    lugares = ["/root"]
    try:
        contas = _analisar_passwd(leitor.ler_texto("/etc/passwd", MAX_PASSWD))
    except FileNotFoundError:
        contas = []
    pessoais = [conta["home"] for conta in contas
                if (conta["uid"] == 0 or _shell_de_login(conta["shell"])) and _normal(conta["home"]) is not None]
    lugares += pessoais[:MAX_CONTAS_IA]
    for site in _sites(cfg):
        lugares += [site, site.rstrip("/").rsplit("/", 1)[0] or "/"]
    lugares += list(cfg.get("ia", {}).get("pastas_de_projeto", []))
    vistos, saida = set(), []
    for lugar in lugares:
        lugar = _normal(lugar)
        if lugar is not None and lugar not in vistos and lugar != "/":
            vistos.add(lugar)
            saida.append(lugar)
    return saida


def _candidatos_ia(leitor, lugar: str, e_isca) -> list:
    """[(caminho, classe de agente ou None, procura chave)] de um lugar. Isca nunca entra (nem estado)."""
    itens: dict = {}
    for relativo, classe in ia.ARQUIVOS_DE_AGENTE:
        if relativo.endswith("/"):
            pasta = lugar + "/" + relativo.rstrip("/")
            try:
                if leitor.estado(pasta).tipo != "pasta":
                    continue
                nomes = leitor.listar(pasta, MAX_PASTA_DE_REGRAS)
            except OSError:
                continue
            nomes = [n for n in nomes if n.lower().endswith(ia.EXTENSOES_DE_PASTA_DE_REGRAS)]
            for nome in nomes[:ia.MAX_ARQUIVOS_EM_PASTA_DE_REGRAS]:
                itens.setdefault(pasta + "/" + nome, [None, False])[0] = classe
        else:
            itens.setdefault(lugar + "/" + relativo, [None, False])[0] = classe
    for relativo in NOMES_COM_CHAVE:
        itens.setdefault(lugar + "/" + relativo, [None, False])[1] = True
    return [(caminho, classe, chave) for caminho, (classe, chave) in itens.items() if not e_isca(caminho)]


def _dentro(caminho: str, pastas) -> bool:
    return any(caminho.startswith(p.rstrip("/") + "/") for p in pastas)


def _coletar_ia(c: Coleta, leitor, cfg) -> None:
    # normalizado também aqui: um config antigo pode ter isca escrita com "//" ou "/./"
    iscas = {_normal(i) for i in cfg.get("iscas", {}).get("arquivos", [])} - {None}

    def e_isca(caminho: str) -> bool:
        normal = _normal(caminho)
        return normal is None or normal in iscas or ia.e_isca_de_ia(normal)

    sites = _sites(cfg)
    vistos, examinados = set(), 0
    for lugar in _lugares_ia(leitor, cfg):
        for caminho, classe, procura_chave in _candidatos_ia(leitor, lugar, e_isca):
            if caminho in vistos:
                continue
            vistos.add(caminho)
            if examinados >= MAX_ARQUIVOS_IA:
                return
            try:
                st = leitor.estado(caminho)  # lstat: link fica como link e nunca é seguido
                if st.tipo != "arquivo":
                    continue
                examinados += 1
                bruto = leitor.ler(caminho, MAX_AGENTE + 1)
            except OSError:
                continue  # ausente, sem permissão ou com link no meio do caminho
            grande = st.tamanho > MAX_AGENTE or len(bruto) > MAX_AGENTE
            texto = bruto[:MAX_AGENTE].decode("utf-8", "replace")
            soma = None if grande else hashlib.sha256(bruto).hexdigest()
            del bruto
            seguro = higiene.caminho_seguro(caminho)
            em_site = _dentro(caminho, sites)
            if classe is not None and c.quer("arquivo_agente"):
                sinais = ia.analisar_arquivo_de_agente(texto, classe)
                c.fato("arquivo_agente", seguro, {
                    "caminho": seguro, "classe": classe, "uid": st.uid, "modo": _modo(st.modo),
                    "tamanho": st.tamanho, "sha256": soma, "modificado_em": _instante(st.mtime),
                    "invisiveis": sinais["invisiveis"], "comando_de_rede": sinais["comando_de_rede"],
                    "pula_confirmacoes": sinais["pula_confirmacoes"], "url_base_fora": sinais["url_base_fora"],
                    "executa": sinais["executa"], "em_site": em_site})
            if procura_chave and c.quer("chave_ia"):
                achadas = ia.chaves_em(texto)
                quantas = sum(achadas.values())
                if quantas >= 1:
                    c.fato("chave_ia", seguro, {
                        "caminho": seguro, "familias": sorted(achadas), "quantas": quantas, "uid": st.uid,
                        "modo": _modo(st.modo), "legivel_por_outros": bool(st.modo & 0o004),
                        "exposta_na_web": em_site and not caminho.lower().endswith(".php")})
            del texto


# -- coleta -----------------------------------------------------------------------
def coletar(leitor, cfg, agora, tipos=None, memoria=None, rede=None) -> Coleta:
    c = Coleta(TIPOS, tipos, agora)
    passos = (("arquivo_critico", lambda: _coletar_criticos(c, leitor, cfg)),
              ("arquivo_log", lambda: _coletar_logs(c, leitor, cfg)),
              ("suid", lambda: _coletar_suid(c, leitor)),
              ("upload_suspeito", lambda: _coletar_uploads(c, leitor, cfg)),
              ("web_exposto", lambda: _coletar_expostos(c, leitor, cfg)),
              ("wp_config", lambda: _coletar_wp_config(c, leitor, cfg)),
              ("certificado", lambda: _coletar_certificados(c, leitor, cfg, agora)))
    for tipo, passo in passos:
        if not c.quer(tipo):
            continue
        try:
            passo()
        except _ERROS as e:
            c.erro(tipo, f"falha de leitura ({type(e).__name__})")
    if c.quer("arquivo_agente", "chave_ia"):
        try:
            _coletar_ia(c, leitor, cfg)
        except _ERROS as e:
            c.erro_em([t for t in ("arquivo_agente", "chave_ia") if c.quer(t)],
                      f"falha de leitura ({type(e).__name__})")
    return c
