"""Fotografia: chama os 26 produtores (coletores e adaptadores) e guarda o último estado de cada tipo.

`coletar` nunca levanta por causa de um produtor. `Retrato` junta coletas de cadências diferentes
para que os detectores vejam sempre o estado inteiro e os eventos novos uma única vez.
"""

from __future__ import annotations

import re

import guardiao
from guardiao import modelos, principal, tempo
from guardiao.adaptadores import (auditd, backup, bancos, batimento, crowdsec, docker, fail2ban, lynis, reputacao,
                                  ssh_audit, wpcli, yarax)
from guardiao.coletores import (agendamentos, arquivos, contas, diario_sistema, firewall, maquina, ollama, pacotes,
                                processos, rede_local, servicos, sessoes, ssh, web_logs)

TIPO_GUARDIAO = "guardiao"
SEM_RESPOSTA = "sem resposta do coletor"
CAMINHO_BOOT_ID = "/proc/sys/kernel/random/boot_id"
_BOOT_ID = re.compile(r"[0-9a-f]{32}")

PRODUTORES = {
    "maquina": maquina, "rede_local": rede_local, "sessoes": sessoes, "contas": contas, "ssh": ssh,
    "agendamentos": agendamentos, "arquivos": arquivos, "firewall": firewall, "pacotes": pacotes,
    "servicos": servicos, "diario_sistema": diario_sistema, "processos": processos, "web_logs": web_logs,
    "ollama": ollama,
    "auditd": auditd, "lynis": lynis, "crowdsec": crowdsec, "fail2ban": fail2ban, "wpcli": wpcli, "yarax": yarax,
    "ssh_audit": ssh_audit, "backup": backup, "docker": docker, "bancos": bancos, "reputacao": reputacao,
    "batimento": batimento,
}


def tipos_de(cadencias) -> tuple:
    """Tipos das cadências dadas, na ordem do catálogo, sem o tipo `guardiao`."""
    if isinstance(cadencias, str):
        cadencias = (cadencias,)
    escolhidas = set(cadencias)
    return tuple(t for t in modelos.ids_do_catalogo("fatos")
                 if t != TIPO_GUARDIAO and modelos.tipo_de_fato(t)["cadencia"] in escolhidas)


def _uma_coleta(modulo, amb, seus, memoria, agora):
    """(fatos, erros) de um produtor. Qualquer defeito dele vira erro nos tipos pedidos dele."""
    try:
        c = modulo.coletar(amb.leitor, amb.cfg, agora, tipos=seus, memoria=memoria, rede=amb.rede)
        coletados = [t for t in c.coletados if t in seus]
        brutos = list(c.fatos)
        erros = {t: str(m) for t, m in dict(c.erros).items() if t in seus}
    except Exception as e:  # produtor com defeito não pode derrubar a coleta dos outros
        motivo = f"falha interna ({type(e).__name__})"
        return {}, {t: motivo for t in seus}
    fatos = {t: [] for t in coletados if t not in erros}
    for f in brutos:
        if isinstance(f, modelos.Fato) and f.tipo in fatos:
            fatos[f.tipo].append(f)
    for t in seus:
        if t not in fatos and t not in erros:
            erros[t] = SEM_RESPOSTA
    return fatos, erros


def coletar(amb, tipos, memoria, agora) -> tuple:
    """({tipo: [Fato]}, {tipo: motivo do erro}). Só chama os produtores donos de algum tipo pedido."""
    pedidos = set(tipos) - {TIPO_GUARDIAO}
    fatos: dict = {}
    erros: dict = {}
    for nome, modulo in PRODUTORES.items():
        seus = tuple(t for t in modulo.TIPOS if t in pedidos)
        if not seus:
            continue
        f, e = _uma_coleta(modulo, amb, seus, memoria.setdefault(nome, {}), agora)
        fatos.update(f)
        erros.update(e)
    return fatos, erros


def boot_id(leitor) -> str:
    """boot_id do kernel sem hífens (32 hex minúsculos); "" se ilegível ou fora do formato."""
    try:
        texto = leitor.ler_texto(CAMINHO_BOOT_ID, 128)
    except (OSError, ValueError):
        return ""
    valor = texto.strip().replace("-", "").lower()
    return valor if _BOOT_ID.fullmatch(valor) else ""


class Retrato:
    """O último estado conhecido de cada tipo.

    - Natureza `estado`: tipo coletado troca a lista inteira.
    - Tipo com erro sai do retrato e fica em `erros` até ser coletado de novo.
    - Natureza `evento`: só os eventos novos; os de uma juntada somem na juntada seguinte. O tipo
      continua contando como coletado (vazio): já foi lido e não há nada novo.
    """

    def __init__(self):
        self._estado: dict = {}
        self._eventos: dict = {}
        self._erros: dict = {}

    def juntar(self, fatos, erros) -> None:
        self._eventos = {t: [] for t in self._eventos}
        for tipo, lista in fatos.items():
            if tipo in erros:
                continue
            self._erros.pop(tipo, None)
            if modelos.tipo_de_fato(tipo)["natureza"] == "evento":
                self._eventos[tipo] = list(lista)
                self._estado.pop(tipo, None)
            else:
                self._estado[tipo] = list(lista)
        for tipo, motivo in erros.items():
            self._estado.pop(tipo, None)
            self._eventos.pop(tipo, None)
            self._erros[tipo] = str(motivo)

    def fotografia(self, agora, boot) -> modelos.Fotografia:
        fatos = {**self._estado, **self._eventos}
        return modelos.Fotografia(tempo.iso(agora), boot, fatos, dict(self._erros))

    def coletado(self, tipo) -> bool:
        return tipo in self._estado or tipo in self._eventos

    def de(self, tipo) -> tuple:
        """Fatos do tipo no retrato (estado ou eventos da última juntada)."""
        return tuple(self._estado.get(tipo) or self._eventos.get(tipo) or ())

    def tipos_de_estado(self) -> dict:
        """{tipo: tupla de fatos} dos tipos de natureza `estado` no retrato (cópia para leitura)."""
        return {tipo: tuple(lista) for tipo, lista in self._estado.items()}

    def erros(self) -> dict:
        """Cópia de {tipo: motivo} dos tipos que falharam na última coleta."""
        return dict(self._erros)


def fato_do_guardiao(amb, retrato, agora) -> modelos.Fato:
    """O fato `guardiao` (estado do próprio guardião), válido pelo catálogo."""
    est, _ = amb.estado()
    secao = (lambda nome: est.get(nome) or {})
    aprovada_em = secao("linha_de_base").get("aprovada_em") or None
    firewall_fato = next(iter(retrato.de("firewall")), None)
    dados = {
        "versao": guardiao.__version__,
        "modo": principal.modo_efetivo(amb),
        "base_aprovada": aprovada_em is not None,
        "base_aprovada_em": aprovada_em,
        "telegram_testado": bool(secao("telegram").get("testado_em")),
        "ensaio_feito": bool(secao("ensaio").get("feito_em")),
        "modelo_avaliado": bool(secao("cerebro").get("avaliado_em")),
        "cerebro_ligado": bool(amb.cfg["ollama"]["ligado"]),
        "disjuntor": bool(secao("disjuntor").get("aberto")),
        "firewall_capaz": bool(firewall_fato is not None and firewall_fato.dados.get("nft_disponivel")),
    }
    return modelos.novo_fato(TIPO_GUARDIAO, TIPO_GUARDIAO, dados, tempo.iso(agora))


__all__ = ["PRODUTORES", "tipos_de", "coletar", "boot_id", "fato_do_guardiao", "Retrato", "SEM_RESPOSTA"]
