"""Política: a trava final que diz se uma ação pode ser executada.

Função pura. A primeira regra que nega decide e dá o nome em Parecer.regra. Existe para o
guardião não trancar o dono para fora, não derrubar o próprio servidor e não virar arma.

No modo parado o dono ainda pode desfazer (soltar tudo, desbloquear IP). Um processo já solto
não é congelado de novo por uma regra, a menos que surja prova crítica contra ele.
"""
from __future__ import annotations

import ipaddress
import posixpath
import re
from dataclasses import dataclass, field

from guardiao import higiene, modelos, tempo

TELEGRAM = tuple(ipaddress.ip_network(r) for r in (
    "149.154.160.0/20", "91.108.4.0/22", "91.108.8.0/22", "91.108.12.0/22", "91.108.16.0/22",
    "91.108.20.0/22", "91.108.56.0/22", "2001:67c:4e8::/48", "2001:b28:f23c::/46"))
METADADOS = tuple(ipaddress.ip_network(r) for r in ("169.254.0.0/16", "fe80::/10", "fd00:ec2::254/128"))
LOOPBACK = tuple(ipaddress.ip_network(r) for r in ("127.0.0.0/8", "::1/128"))

# Proteção de processo de conta comum só com prova que o invasor não forja: o lugar no cgroup que o
# systemd do servidor deu (caminho desde a raiz), o executável conferido (exe_confere) e o pai.
# Nome de programa, nome de unidade e caminho do exe sozinhos o invasor escolhe.
# Proteção por nome só vale para programa instalado em pasta que só o root grava; sem isso o
# invasor copiava o vírus como /tmp/sshd e ele ficava intocável (auditoria F1).
PASTAS_DE_SISTEMA = ("/usr/sbin/", "/usr/bin/", "/sbin/", "/bin/", "/usr/local/sbin/", "/usr/local/bin/",
                     "/usr/lib/", "/usr/libexec/", "/lib/", "/snap/")
# Zero ou mais fatias e logo a primeira unidade .service; o que vem depois é subgrupo dela.
_UNIDADE_DE_SISTEMA = re.compile(r"(?:/[^/]+\.slice)*/([^/]+\.service)(?:/.*)?")
PASTAS_DO_SYSTEMD = ("/usr/lib/systemd/", "/lib/systemd/")
FAMILIA_SSH = frozenset({"sshd", "sshd-session", "sshd-auth"})
# Daemon que não roda como root: só protegido dentro da unidade dele.
UNIDADE_DO_DAEMON = {"ollama": "ollama.service"}

DESFAZER_DO_DONO = ("soltar_tudo", "desbloquear_ip")
ACOES_DE_IP = ("bloquear_ip", "bloquear_saida")
ACOES_DE_PROCESSO = ("congelar_processo", "encerrar_processo", "coletar_evidencias")


@dataclass(frozen=True)
class Situacao:
    cfg: object
    modo: str
    agora: object
    admins: tuple = ()
    proprios: tuple = ()
    essenciais: tuple = ()
    feitas_na_hora: dict = field(default_factory=dict)
    foto: object = None
    portas_base: frozenset = frozenset()
    evidencias: frozenset = frozenset()
    pid_proprio: int | None = None
    liberados: frozenset = frozenset()  # (pid, inicio, boot_id) já soltos pelo dono ou pelo prazo


# -- auxiliares -------------------------------------------------------------------
def _sec(cfg, nome) -> dict:
    try:
        valor = cfg[nome]
    except (KeyError, TypeError):
        return {}
    return valor if hasattr(valor, "get") else {}


def _rede(texto):
    canon = higiene.rede_canonica(texto, estrita=False) if isinstance(texto, str) else None
    return None if canon is None else ipaddress.ip_network(canon, strict=False)


def _redes(textos) -> tuple:
    return tuple(r for r in (_rede(t) for t in textos) if r is not None)


def _ip(texto):
    canon = higiene.ip_canonico(texto)
    return None if canon is None else ipaddress.ip_address(canon)


def _alcance_do_bloqueio(ip):
    """O que o executor bloqueia de fato: o IP sozinho, ou o /64 inteiro em IPv6."""
    if ip.version == 6:
        return ipaddress.ip_network(f"{ip}/64", strict=False)
    return ipaddress.ip_network(f"{ip}/32")


def _toca(bloqueio, redes) -> bool:
    return any(bloqueio.version == r.version and bloqueio.overlaps(r) for r in redes)


def _valor_cfg(cfg, caminho: str):
    secao, _, chave = caminho.partition(".")
    return _sec(cfg, secao).get(chave)


def _processo(foto, alvo) -> dict | None:
    if foto is None or getattr(foto, "boot_id", None) != alvo.get("boot_id"):
        return None
    for fato in foto.de("processo"):
        if fato.dados.get("pid") == alvo.get("pid") and fato.dados.get("inicio") == alvo.get("inicio"):
            return fato.dados
    return None


def _real(caminho) -> str | None:
    try:
        return higiene.caminho_real(caminho)
    except (ValueError, TypeError):
        return None


def _unidade_de_sistema(cgroup) -> str | None:
    """Unidade .service que o systemd do servidor deu, lida do caminho do cgroup desde a raiz.

    O último componente o invasor escolhe (unidade de usuário, contêiner); o começo do caminho, não.
    """
    if not isinstance(cgroup, str):
        return None
    casou = _UNIDADE_DE_SISTEMA.fullmatch(cgroup)
    return casou.group(1) if casou else None


def _exe_provado(dados) -> bool:
    """O exe só conta quando o coletor provou que o arquivo em execução é o desse caminho no servidor."""
    exe = dados.get("exe")
    return (dados.get("exe_confere") is True and isinstance(exe, str) and exe.startswith("/")
            and ".." not in exe.split("/"))


def _em_pasta_de_sistema(exe) -> bool:
    return (_real(exe) or exe).startswith(PASTAS_DE_SISTEMA)


def _pai_sshd_do_root(dados, foto) -> bool:
    """Sessão SSH só é protegida se o pai, na mesma fotografia, é o sshd do root com exe provado."""
    if foto is None:
        return False
    pais = [f.dados for f in foto.de("processo") if f.dados.get("pid") == dados.get("ppid")]
    if len(pais) != 1:  # sem pai, ou dois fatos com o mesmo pid: não há prova
        return False
    pai = pais[0]
    nasceu, filho_nasceu = pai.get("inicio"), dados.get("inicio")
    if not isinstance(nasceu, int) or not isinstance(filho_nasceu, int) or nasceu > filho_nasceu:
        return False  # pai mais novo que o filho é pid reaproveitado
    return (pai.get("uid") == 0 and pai.get("euid") == 0 and _exe_provado(pai)
            and _em_pasta_de_sistema(pai["exe"]) and posixpath.basename(pai["exe"]) in FAMILIA_SSH)


def _processo_protegido(dados, s) -> bool:
    """Regras R2 a R7: processo de conta comum protegido só com prova."""
    unidade = _unidade_de_sistema(dados.get("cgroup"))
    if unidade and unidade in set(_sec(s.cfg, "protegidos").get("unidades", ()) or ()):
        return True
    if not _exe_provado(dados):
        return False
    exe = _real(dados["exe"]) or dados["exe"]
    if exe in {_real(e) or e for e in _sec(s.cfg, "protegidos").get("executaveis", ()) or ()}:
        return True
    nome = posixpath.basename(exe)
    if posixpath.dirname(exe) + "/" in PASTAS_DO_SYSTEMD:
        return unidade == nome + ".service"
    if not exe.startswith(PASTAS_DE_SISTEMA):
        return False
    if nome in FAMILIA_SSH:
        return _pai_sshd_do_root(dados, s.foto)
    return nome in UNIDADE_DO_DAEMON and unidade == UNIDADE_DO_DAEMON[nome]


def _dentro_de_upload(caminho, cfg) -> bool:
    real = _real(caminho)
    if real is None or ".." in real.split("/"):
        return False
    for pasta in _sec(cfg, "web").get("pastas_upload", ()) or ():
        base = (_real(pasta) or pasta).rstrip("/")
        if base and ".." not in base.split("/") and real.startswith(base + "/") and len(real) > len(base) + 1:
            return True
    return False


# -- regras -----------------------------------------------------------------------
def _regra_modo(acao, s, cat):
    if s.modo not in modelos.MODOS:
        return "modo_parado"
    if s.modo == "parado":
        # O dono trancado para fora precisa conseguir desfazer mesmo com o guardião parado.
        if acao.origem == "dono" and acao.tipo in DESFAZER_DO_DONO:
            return None
        return "modo_parado"
    if s.modo == "contencao" and not cat.get("em_contencao"):
        return "modo_contencao"
    return None


def _regra_origem(acao, s, cat):
    if acao.origem not in cat.get("origens", ()):
        return "origem_invalida"
    if not cat.get("automatica") and acao.origem != "dono":
        return "origem_invalida"
    if acao.origem != "dono" and not acao.evento:
        return "origem_invalida"
    return None


def _regra_isolamento(acao, s, cat):
    if acao.tipo == "isolar_servidor":
        teto = _sec(s.cfg, "isolamento").get("max_min", 60)
        if not isinstance(acao.parametros.get("minutos"), int) or acao.parametros["minutos"] > min(teto, 60):
            return "isolamento_longo"
    return None


def _regra_ips(acao, s, cat):
    if "ip" not in acao.alvo:
        return None
    ip = _ip(acao.alvo["ip"])
    if ip is None:
        return "ip_invalido"
    if acao.tipo not in ACOES_DE_IP:
        return None
    bloqueio = _alcance_do_bloqueio(ip)
    if ip.is_loopback or _toca(bloqueio, LOOPBACK):
        return "loopback"
    if _toca(bloqueio, _redes(s.proprios)):
        return "ip_proprio"
    if _toca(bloqueio, _redes(s.admins)):
        return "admin_protegido"
    if _toca(bloqueio, _redes(s.essenciais)):
        return "essencial"
    if _toca(bloqueio, TELEGRAM):
        return "telegram"
    if ip.is_link_local or _toca(bloqueio, METADADOS):
        return "metadados"
    if ip.is_private or ip.is_reserved or ip.is_multicast or ip.is_unspecified or not ip.is_global:
        return "rede_privada"
    return None


def _regra_portas(acao, s, cat):
    if acao.tipo != "fechar_porta":
        return None
    portas_ssh = _sec(s.cfg, "ssh").get("portas", (22,)) or (22,)
    if acao.alvo.get("porta") in tuple(portas_ssh) + (22,):
        return "porta_ssh"
    if f"{acao.alvo.get('proto')}:{acao.alvo.get('porta')}" in s.portas_base:
        return "porta_da_base"
    return None


def _regra_processos(acao, s, cat):
    if acao.tipo not in ACOES_DE_PROCESSO:
        return None
    dados = _processo(s.foto, acao.alvo)
    if dados is None:
        return "processo_desconhecido"
    if acao.tipo == "coletar_evidencias":
        return None
    if acao.alvo.get("pid") == 1 or (s.pid_proprio is not None and acao.alvo.get("pid") == s.pid_proprio):
        return "pid_reservado"
    if dados.get("uid") == 0 or dados.get("euid") == 0:
        return "processo_do_root"
    if _processo_protegido(dados, s):
        return "processo_protegido"
    return None


def _regra_liberado(acao, s, cat, decisao):
    """Processo já solto não volta a ser congelado por regra, salvo com prova de gravidade crítica."""
    if acao.tipo != "congelar_processo" or acao.origem == "dono":
        return None
    if (acao.alvo.get("pid"), acao.alvo.get("inicio"), acao.alvo.get("boot_id")) not in s.liberados:
        return None
    if isinstance(decisao, modelos.Decisao) and decisao.gravidade_final == "critica":
        return None
    return "ja_liberado"


def _regra_sessao(acao, s, cat):
    if acao.tipo != "encerrar_sessao":
        return None
    usuarios = set(_sec(s.cfg, "administradores").get("usuarios", ()) or ())
    if acao.alvo.get("usuario") in usuarios:
        return "sessao_de_admin"
    fato = s.foto.um("sessao", acao.alvo.get("sessao")) if s.foto is not None else None
    # Sem ver a sessão não dá para saber se ela vem de um administrador: nega.
    if fato is None or fato.dados.get("usuario") in usuarios:
        return "sessao_de_admin"
    origem = _ip(fato.dados.get("ip_origem")) if fato.dados.get("ip_origem") else None
    if origem is not None and _toca(_alcance_do_bloqueio(origem), _redes(s.admins)):
        return "sessao_de_admin"
    return None


def _regra_upload(acao, s, cat):
    if acao.tipo == "quarentena_arquivo" and not _dentro_de_upload(acao.alvo.get("caminho"), s.cfg):
        return "fora_de_upload"
    return None


def _regra_prazo(acao, s, cat):
    duracao, teto = acao.parametros.get("duracao"), cat.get("prazo_teto")
    if duracao is None:
        return None
    if teto is None or not tempo.duracao_valida(duracao) or tempo.segundos(duracao) > tempo.segundos(teto):
        return "prazo_acima_do_teto"
    return None


def _regra_gravidade(acao, s, cat, decisao):
    if acao.origem == "dono":
        return None
    if not isinstance(decisao, modelos.Decisao):
        return "gravidade_insuficiente"
    if modelos.indice(decisao.gravidade_final) < modelos.indice(cat.get("gravidade_minima") or "info"):
        return "gravidade_insuficiente"
    minima = cat.get("gravidade_regra_minima")
    if minima and modelos.indice(decisao.gravidade_regra) < modelos.indice(minima):
        return "regra_insuficiente"
    return None


def _regra_evidencia(acao, s, cat):
    if cat.get("exige_evidencia"):
        chave = (acao.alvo.get("pid"), acao.alvo.get("inicio"), acao.alvo.get("boot_id"))
        if chave not in s.evidencias:
            return "sem_evidencia"
    return None


def _teto(acao, s, cat):
    nome = cat.get("teto_config")
    if not nome:
        return None
    valor = _valor_cfg(s.cfg, nome)
    return valor if isinstance(valor, int) else cat.get("teto_hora_padrao")


def _regra_teto(acao, s, cat):
    if acao.origem != "dono" and teto_estourado(acao, s):
        return "teto_por_hora"
    return None


_REGRAS = (_regra_modo, _regra_origem, _regra_isolamento, _regra_ips, _regra_portas, _regra_processos,
           _regra_sessao, _regra_upload, _regra_prazo)


# -- interface --------------------------------------------------------------------
def avaliar(acao: modelos.Acao, situacao: Situacao, decisao=None) -> modelos.Parecer:
    """Diz se a ação pode ser executada. Na dúvida, nega."""
    cat = modelos.do_catalogo("acoes", acao.tipo)
    for regra in _REGRAS:
        nome = regra(acao, situacao, cat)
        if nome:
            return modelos.Parecer(False, nome, acao)
    nome = (_regra_liberado(acao, situacao, cat, decisao) or _regra_gravidade(acao, situacao, cat, decisao) or _regra_evidencia(acao, situacao, cat)
            or _regra_teto(acao, situacao, cat))
    if nome:
        return modelos.Parecer(False, nome, acao)
    return modelos.Parecer(True, "permitida", acao)


def teto_de(acao: modelos.Acao, situacao: Situacao):
    """Teto por hora do tipo da ação, pelo catálogo e pelo config, ou None se o tipo não tem teto."""
    return _teto(acao, situacao, modelos.do_catalogo("acoes", acao.tipo))


def teto_estourado(acao: modelos.Acao, situacao: Situacao) -> bool:
    """O tipo da ação já alcançou o teto por hora. O laço avisa o dono; o disjuntor não abre por isso."""
    if acao.origem == "dono":
        return False
    teto = _teto(acao, situacao, modelos.do_catalogo("acoes", acao.tipo))
    if teto is None:
        return False
    return int((situacao.feitas_na_hora or {}).get(acao.tipo, 0)) >= teto


def _textos(valor) -> list:
    if isinstance(valor, str):
        return [valor]
    try:
        return [v for v in valor if isinstance(v, str)]
    except TypeError:
        return []


def montar_situacao(cfg, modo, agora, foto=None, base=None, memoria_vigia=None, feitas_na_hora=None,
                    evidencias=(), pid_proprio=None, liberados=()) -> Situacao:
    """Junta config, fotografia, linha de base e memória do vigia numa Situacao."""
    proprios, essenciais = [], []
    if foto is not None:
        for fato in foto.de("interface"):
            proprios += [ip for ip in (higiene.ip_canonico(e) for e in _textos(fato.dados.get("enderecos")))
                         if ip]
        for fato in foto.de("rota_padrao"):
            essenciais += _textos(fato.dados.get("gateway"))
        for fato in foto.de("dns"):
            essenciais += _textos(fato.dados.get("servidores"))
    sec = _sec(cfg, "essenciais")
    for chave in ("gateway", "dns", "extras"):
        essenciais += _textos(sec.get(chave) or ())
    admins = _textos(_sec(cfg, "administradores").get("ips") or ())
    if memoria_vigia and hasattr(memoria_vigia, "get"):
        admins += _textos(memoria_vigia.get("ips_admin") or ())
    portas = set()
    for dados in ((base or {}).get("escuta") or {}).values():
        if hasattr(dados, "get") and dados.get("proto") and dados.get("porta"):
            portas.add(f"{dados['proto']}:{dados['porta']}")

    def canon(lista):
        return tuple(dict.fromkeys(r for r in (higiene.rede_canonica(t, estrita=False) for t in lista) if r))

    return Situacao(cfg=cfg, modo=modo, agora=agora, admins=canon(admins), proprios=tuple(dict.fromkeys(proprios)),
                    essenciais=canon(essenciais), feitas_na_hora=dict(feitas_na_hora or {}), foto=foto,
                    portas_base=frozenset(portas), evidencias=frozenset(tuple(e) for e in evidencias),
                    pid_proprio=pid_proprio, liberados=frozenset(tuple(e) for e in liberados or ()))
