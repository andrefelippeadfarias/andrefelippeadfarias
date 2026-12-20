"""Linha de base: o estado aprovado pelo dono com que o vigia compara cada fotografia.

Só fatos de natureza `estado` e de tipos estáveis (TIPOS_DA_BASE), sempre sem campos hostis.
A `impressao` (SHA-256 do JSON canônico dos fatos) denuncia alteração por fora: base
adulterada, malformada ou não aprovada nunca silencia nada (`fatos_aprovados` devolve None).
"""
from __future__ import annotations

import hashlib

from guardiao import modelos, tempo

VERSAO = 1

# Tipos de natureza estado que entram na base. Ficam de fora os que mudam sozinhos
# (processo, conexao_saida, sessao, nft_elemento, crowdsec_decisao, journal_estado, web_log,
# guardiao, batimento, reputacao, maquina, disco, relogio, pacotes).
TIPOS_DA_BASE = (
    "montagem", "sysctl", "escuta", "interface", "rota_padrao", "dns", "usuario", "grupo_privilegiado",
    "sudo_regra", "ssh_servico", "sshd_opcao", "chave_autorizada", "chave_servidor", "agendamento",
    "unidade_systemd", "arquivo_inicializacao", "arquivo_critico", "suid", "upload_suspeito", "arquivo_log",
    "web_exposto", "wp_config", "certificado", "firewall", "ufw_regra", "tabela_guardiao", "pacote",
    "pacote_alterado", "servico", "servico_exposicao", "protecao", "apparmor", "ollama", "ollama_modelo",
    "auditd", "lynis", "lynis_achado", "crowdsec", "fail2ban", "fail2ban_jaula", "wpcli", "wp_site",
    "wp_arquivo", "wp_plugin", "yarax", "yara_achado", "ssh_audit", "backup", "docker", "conteiner",
    "bancos", "redis", "pg_hba_regra", "mysql_conta", "arquivo_agente",
)

_CHAVES = frozenset(("versao", "criada_em", "aprovada_em", "boot_id", "fatos", "impressao"))


def _tipos_da_base():
    return tuple(t for t in TIPOS_DA_BASE if modelos.tipo_de_fato(t)["natureza"] == "estado")


def _impressao(fatos) -> str:
    return hashlib.sha256(modelos.canonico(fatos).encode("utf-8")).hexdigest()


def criar(foto, agora) -> dict:
    """Base nova (não aprovada) com os tipos da base coletados nesta fotografia."""
    fatos = {}
    for tipo in _tipos_da_base():
        if foto.coletado(tipo):
            fatos[tipo] = {f.chave: modelos.descongelar(f.sem_hostis().dados) for f in foto.de(tipo)}
    return {"versao": VERSAO, "criada_em": tempo.iso(agora), "aprovada_em": None, "boot_id": foto.boot_id,
            "fatos": fatos, "impressao": _impressao(fatos)}


def aprovar(base, agora) -> dict:
    """Cópia da base com `aprovada_em`. Recusa (ValueError) base que não está íntegra."""
    if not integra(base):
        raise ValueError("linha de base adulterada ou malformada: não pode ser aprovada")
    copia = modelos.descongelar(base)
    copia["aprovada_em"] = tempo.iso(agora)
    return copia


def integra(base) -> bool:
    """A base tem a forma do schema e a impressão confere com os fatos."""
    try:
        if not isinstance(base, dict) or set(base) != _CHAVES or base["versao"] != VERSAO \
                or isinstance(base["versao"], bool):
            return False
        if not isinstance(base["criada_em"], str) or not tempo.valido(base["criada_em"]):
            return False
        if base["aprovada_em"] is not None and not (isinstance(base["aprovada_em"], str)
                                                    and tempo.valido(base["aprovada_em"])):
            return False
        if not isinstance(base["boot_id"], str) or not base["boot_id"]:
            return False
        fatos = base["fatos"]
        if not isinstance(fatos, dict):
            return False
        for tipo, itens in fatos.items():
            if tipo not in TIPOS_DA_BASE or not isinstance(itens, dict):
                return False
            if not all(isinstance(k, str) and k and isinstance(v, dict) for k, v in itens.items()):
                return False
        return isinstance(base["impressao"], str) and base["impressao"] == _impressao(fatos)
    except (TypeError, ValueError, modelos.ContratoInvalido):
        return False


def fatos_aprovados(base):
    """Os `fatos` da base aprovada e íntegra; None em qualquer outro caso."""
    if not integra(base) or base["aprovada_em"] is None:
        return None
    return modelos.descongelar(base["fatos"])


def diferencas(base, foto) -> dict:
    """O que mudou desde a base, só nos tipos que a base cobre e que foram coletados nesta fotografia.

    `novos` e `sumidos`: listas de (tipo, chave); `mudados`: (tipo, chave, [campos que mudaram]).
    """
    saida = {"novos": [], "sumidos": [], "mudados": []}
    if not integra(base):
        return saida
    for tipo in sorted(base["fatos"]):
        if not foto.coletado(tipo):
            continue
        aprovados = base["fatos"][tipo]
        atuais = {f.chave: modelos.descongelar(f.sem_hostis().dados) for f in foto.de(tipo)}
        for chave in sorted(atuais):
            if chave not in aprovados:
                saida["novos"].append((tipo, chave))
            else:
                campos = sorted(c for c in set(atuais[chave]) | set(aprovados[chave])
                                if atuais[chave].get(c) != aprovados[chave].get(c))
                if campos:
                    saida["mudados"].append((tipo, chave, campos))
        saida["sumidos"].extend((tipo, chave) for chave in sorted(aprovados) if chave not in atuais)
    return saida
