"""Linha de comando do guardião (`python3 -m guardiao [--config CAMINHO] <comando>`).

Só leitura, sempre direto: status, eventos, acoes, relatorio, checklist, diagnostico,
linha-de-base mostrar|diferencas. Escrevem arquivo próprio: linha-de-base criar, noturno,
avaliar-modelo, configurar-telegram. Mudam o guardião (parar, retomar, modo, ...): com o laço
vivo deixam um pedido; sem o laço pegam a trava e atendem na hora (`comandos.atender`).

Código de saída: 0 certo; 1 falhou (ou checklist com item alto/crítico falhando); 2 uso errado.
Nenhum traceback chega ao dono: exceção inesperada vira "erro interno (<Classe>)".
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import getpass
import io
import json
import os
import platform
import sys
from pathlib import Path

import guardiao
from guardiao import comandos, config, fotografia, higiene, iscas_ia, modelos, principal as princ, sistema, tempo
from guardiao.acoes.executor import Executor
from guardiao.alertas import mensagens, relatorio, telegram
from guardiao.cerebro import avaliacao
from guardiao.cerebro.ollama import Cerebro
from guardiao.checklist import CORRECOES
from guardiao.checklist import verificar as verificar_checklist
from guardiao.checklist.registro import correcao, resumo
from guardiao.estado import Armazem, Diario, OutraExecucao, Trava
from guardiao.painel import autenticacao, contrato, troca
from guardiao.rede import RedeErro
from guardiao.vigia import linha_de_base

CONFIG_PADRAO = "/etc/guardiao/config.json"
VERSAO_ARQUIVOS = 1
PEDIDO_REGISTRADO = ("pedido registrado; o guardião atende em até 10 segundos. O resultado chega pelo Telegram "
                     "(se estiver ligado) e aparece em 'sudo guardiao acoes'.")
CADENCIAS_CHECKLIST = ("rapida", "media", "lenta", "diaria")
CADENCIAS_NOTURNO = ("diaria", "noturna")
TIPOS_COM_AMOSTRA = ("wp_arquivo", "yara_achado")
BOOT_DESCONHECIDO = "desconhecido"
TENTATIVAS_TELEGRAM = 12
ESPERA_TELEGRAM_S = 5
MAX_LISTADOS = 30
LIDOS_EVENTOS = 20000
GRAVES = ("alta", "critica")
VEREDITOS_TEXTO = {"passou": "passaram", "falhou": "falharam", "nao_se_aplica": "não se aplicam", "erro": "erro"}
TEXTO_ENSAIO = (
    "O ensaio bloqueia de verdade o IP de documentação {ip} por 1 minuto, confere que o firewall\n"
    "obedeceu, desfaz o bloqueio e confere de novo. É pré-requisito do modo proteger.\n"
    "Para fazer, rode de novo com --confirmar."
)
AVISO_BASE = "Leia com calma. Se houver aqui algo que você não reconhece, NÃO aprove: pergunte antes a alguém de confiança."
TIPOS_LEGIVEIS = ("escuta", "usuario", "grupo_privilegiado", "sudo_regra", "chave_autorizada", "agendamento",
                  "suid", "conteiner")
LIMITE_CAMPO = 120


class _Falha(Exception):
    """Falha já explicada ao dono: a mensagem é texto seguro."""


# -- utilidades -------------------------------------------------------------------------
def _escrever(saida, texto: str = "") -> None:
    saida.write(texto + "\n")


def _laco_vivo(amb) -> bool:
    try:
        with Trava(amb.pasta_dados):
            return False
    except OutraExecucao:
        return True


def _armazem(amb, nome: str, versao=VERSAO_ARQUIVOS) -> Armazem:
    return Armazem(amb.pasta_dados, lambda: {"versao": versao}, nome=nome)


def _carregar(amb, nome: str, versao=VERSAO_ARQUIVOS):
    """O conteúdo do arquivo da pasta de dados, ou None se não existe ou não serve."""
    arm = _armazem(amb, nome, versao)
    if not arm.arquivo.exists() and not arm.copia.exists():
        return None
    dados, origem = arm.carregar()
    return dados if origem in ("ok", "bak") else None


def _base_aprovada(amb):
    """A base aprovada inteira (dict), ou None."""
    base = _carregar(amb, comandos.ARQUIVO_BASE, linha_de_base.VERSAO)
    return base if linha_de_base.fatos_aprovados(base) is not None else None


def _noturna(amb) -> tuple:
    """(fatos, erros) de noturna.json, só o que passa pelo contrato."""
    dados = _carregar(amb, "noturna.json")
    fatos, erros = {}, {}
    if not isinstance(dados, dict):
        return fatos, erros
    brutos = dados.get("fatos") if isinstance(dados.get("fatos"), dict) else {}
    for tipo, lista in brutos.items():
        if tipo == fotografia.TIPO_GUARDIAO or not isinstance(lista, list):
            continue
        bons = []
        for item in lista:
            try:
                fato = modelos.Fato.de_dict(item)
                modelos.validar_fato(fato)
            except Exception:  # noqa: BLE001 - item estragado é ignorado
                continue
            if fato.tipo == tipo:
                bons.append(fato)
        fatos[tipo] = bons
    brutos_erros = dados.get("erros") if isinstance(dados.get("erros"), dict) else {}
    for tipo, motivo in brutos_erros.items():
        if isinstance(tipo, str) and isinstance(motivo, str) and tipo not in fatos:
            try:
                modelos.tipo_de_fato(tipo)
            except Exception:  # noqa: BLE001 - tipo fora do catálogo
                continue
            erros[tipo] = motivo[:200]
    return fatos, erros


def _coletar(amb, cadencias, com_noturna: bool = True) -> tuple:
    """(fotografia, erros da coleta) com memória descartável."""
    agora = amb.relogio()
    coletados, erros_coleta = fotografia.coletar(amb, fotografia.tipos_de(cadencias), {}, agora)
    fatos, erros = _noturna(amb) if com_noturna else ({}, {})
    for tipo, lista in coletados.items():
        if tipo not in erros_coleta:
            fatos[tipo] = lista
            erros.pop(tipo, None)
    for tipo, motivo in erros_coleta.items():
        fatos.pop(tipo, None)
        erros[tipo] = motivo
    previa = fotografia.Retrato()
    previa.juntar(fatos, erros)
    fatos[fotografia.TIPO_GUARDIAO] = [fotografia.fato_do_guardiao(amb, previa, agora)]
    retrato = fotografia.Retrato()
    retrato.juntar(fatos, erros)
    boot = fotografia.boot_id(amb.leitor) or BOOT_DESCONHECIDO
    return retrato.fotografia(agora, boot), erros_coleta


def _mudar(amb, saida, comando: str, argumentos=None, foto_cadencias=None) -> int:
    """Comando que muda o guardião: pedido com o laço vivo, atendimento direto sem ele."""
    argumentos = dict(argumentos or {})
    if _laco_vivo(amb):
        amb.pedidos.deixar(comando, argumentos, origem="cli")
        _escrever(saida, PEDIDO_REGISTRADO)
        return 0
    # A coleta pode levar dezenas de segundos: roda sem a trava, para o serviço poder subir.
    foto = _coletar(amb, foto_cadencias, com_noturna=False)[0] if foto_cadencias else None
    try:
        with Trava(amb.pasta_dados):
            texto = comandos.atender(amb, Executor(amb), comando, argumentos, "cli", foto=foto,
                                     memoria=amb.memoria())
    except OutraExecucao:
        amb.pedidos.deixar(comando, argumentos, origem="cli")
        _escrever(saida, PEDIDO_REGISTRADO)
        return 0
    _escrever(saida, texto)
    return 0


# -- comandos que mudam o guardião ----------------------------------------------------------
def _cmd_parar(amb, args, saida, entrada) -> int:
    try:
        return _mudar(amb, saida, "parar")
    finally:
        if not amb.arquivo_parar.exists():  # parar é a saída de emergência: o arquivo existe sempre
            amb.arquivo_parar.touch(mode=0o600)


def _cmd_soltar_tudo(amb, args, saida, entrada) -> int:
    if _laco_vivo(amb):  # saída de emergência: não espera o laço
        texto = comandos.atender(amb, Executor(amb), "soltar_tudo", {}, "cli", memoria=amb.memoria())
        _escrever(saida, texto)
        return 0
    return _mudar(amb, saida, "soltar_tudo")


def _cmd_ensaio(amb, args, saida, entrada) -> int:
    if not args.confirmar:
        _escrever(saida, TEXTO_ENSAIO.format(ip=comandos.ENSAIO_IP))
        return 2
    return _mudar(amb, saida, "ensaio")


def _simples(comando, chave=None, campo=None, cadencias=None):
    def cmd(amb, args, saida, entrada) -> int:
        argumentos = {chave: getattr(args, campo)} if chave else {}
        return _mudar(amb, saida, comando, argumentos, cadencias)
    return cmd


# -- checklist ---------------------------------------------------------------------------
def _cmd_checklist(amb, args, saida, entrada) -> int:
    foto, _erros = _coletar(amb, CADENCIAS_CHECKLIST)
    base = _base_aprovada(amb)
    resultados = verificar_checklist(foto, linha_de_base.fatos_aprovados(base) if base else None, amb.cfg)
    graves = any(r.veredito == "falhou" and r.gravidade in GRAVES for r in resultados)
    if args.json:
        _escrever(saida, json.dumps([r.para_dict() for r in resultados], ensure_ascii=False, indent=1))
        return 1 if graves else 0
    contagem = resumo(resultados)
    partes = [f"{contagem['por_veredito'][v]} {t}" for v, t in VEREDITOS_TEXTO.items()]
    _escrever(saida, f"Checklist: {contagem['total']} itens. " + ", ".join(partes) + ".")
    por_categoria: dict = {}
    for r in resultados:
        if r.veredito == "falhou":
            item = modelos.do_catalogo("verificacoes", r.id)
            por_categoria.setdefault(item["categoria"], []).append(r)
    for categoria in sorted(por_categoria):
        _escrever(saida)
        _escrever(saida, f"== {categoria} ==")
        for r in por_categoria[categoria]:
            c = correcao(r.id, CORRECOES)
            _escrever(saida, f"[{r.id}] {c['titulo']} (gravidade {r.gravidade})")
            _escrever(saida, f"  encontrado: {r.encontrado}")
            _escrever(saida, f"  esperado: {r.esperado}")
            if c["motivo"]:
                _escrever(saida, f"  por que importa: {c['motivo']}")
            if c["passos"]:
                _escrever(saida, "  como corrigir:")
                for n, passo in enumerate(c["passos"], 1):
                    _escrever(saida, f"    {n}. {passo}")
            if c["aviso"]:
                _escrever(saida, f"  ATENÇÃO: {c['aviso']}")
    erros = [r for r in resultados if r.veredito == "erro"]
    if erros:
        _escrever(saida)
        _escrever(saida, "Não consegui verificar:")
        for r in erros:
            titulo = modelos.do_catalogo("verificacoes", r.id)["titulo"]
            _escrever(saida, f"  [{r.id}] {titulo}" + (f" ({r.detalhe})" if r.detalhe else ""))
    return 1 if graves else 0


# -- linha de base: mostrar para o dono -------------------------------------------------
def _campo(dados, nome: str) -> str:
    """Valor limpo e curto de `dados[nome]`; "?" se falta."""
    valor = dados.get(nome) if isinstance(dados, dict) else None
    return "?" if valor is None else higiene.limpar(str(valor), LIMITE_CAMPO)


def _itens(fatos, tipo: str) -> list:
    """[(chave, dados)] do tipo, em ordem de chave; tipo em formato estranho vira lista vazia."""
    grupo = fatos.get(tipo)
    if not isinstance(grupo, dict):
        return []
    return sorted(((str(k), v) for k, v in grupo.items()), key=lambda par: par[0])


def _filtrar(itens, condicao) -> tuple:
    """(os que passam, os que não passam). Dado estranho que derruba a condição fica nos que passam."""
    sim, nao = [], []
    for chave, dados in itens:
        try:
            passa = bool(condicao(dados))
        except Exception:  # noqa: BLE001 - na dúvida, mostrar ao dono
            passa = True
        (sim if passa else nao).append((chave, dados))
    return sim, nao


def _linhas(itens, formatar) -> list:
    linhas = []
    for chave, dados in itens:
        try:
            if not isinstance(dados, dict):
                raise TypeError("fato fora do formato")
            linhas.append("  " + formatar(dados))
        except Exception:  # noqa: BLE001 - formato estranho: mostra a chave
            linhas.append("  " + higiene.limpar(chave, LIMITE_CAMPO))
    return linhas


def _listar(saida, titulo: str, linhas) -> None:
    _escrever(saida)
    _escrever(saida, f"{titulo} ({len(linhas)}):")
    for linha in linhas[:MAX_LISTADOS]:
        _escrever(saida, linha)
    if len(linhas) > MAX_LISTADOS:
        _escrever(saida, f"  ... e mais {len(linhas) - MAX_LISTADOS}")


def _porta(d) -> str:
    endereco = _campo(d, "endereco")
    if ":" in endereco:
        endereco = f"[{endereco}]"
    programa = "programa desconhecido" if d.get("exe") is None else f"programa {_campo(d, 'exe')}"
    if d.get("unidade") is not None:
        programa += f" (serviço {_campo(d, 'unidade')})"
    return f"{_campo(d, 'proto')} {endereco}:{_campo(d, 'porta')} — {programa}"


def _secao_portas(fatos, saida) -> None:
    fora, internas = _filtrar(_itens(fatos, "escuta"), lambda d: d["alcance"] != "loopback")
    _listar(saida, "Portas abertas para fora", _linhas(fora, _porta))
    _escrever(saida, f"  e {len(internas)} portas só internas (do próprio servidor)")


def _secao_contas(fatos, saida) -> None:
    login, sem = _filtrar(_itens(fatos, "usuario"), lambda d: d["shell_de_login"] is True)
    _listar(saida, "Contas que podem entrar (têm shell de login)", _linhas(login, lambda d: (
        f"{_campo(d, 'nome')} (uid {_campo(d, 'uid')}, pasta {_campo(d, 'home')}, "
        f"senha: {_campo(d, 'senha_estado')})")))
    _escrever(saida, f"  e {len(sem)} contas de sistema sem login")


def _secao_root(fatos, saida) -> None:
    raiz, _ = _filtrar(_itens(fatos, "usuario"), lambda d: d["uid"] == 0)
    grupos, _ = _filtrar(_itens(fatos, "grupo_privilegiado"), lambda d: len(d["membros"]) > 0)
    linhas = _linhas(raiz, lambda d: f"{_campo(d, 'nome')} (uid 0)")
    linhas += _linhas(grupos, lambda d: f"grupo {_campo(d, 'nome')}: "
                                        + ", ".join(higiene.limpar(str(m), LIMITE_CAMPO) for m in d["membros"]))
    linhas += _linhas(_itens(fatos, "sudo_regra"), lambda d: f"{_campo(d, 'quem')}: {_campo(d, 'comandos')}"
                      + (" (sem pedir senha)" if d.get("nopasswd") is True else ""))
    _listar(saida, "Quem pode virar root", linhas)


def _secao_chaves(fatos, saida) -> None:
    _listar(saida, "Chaves SSH autorizadas", _linhas(_itens(fatos, "chave_autorizada"), lambda d: (
        f"{_campo(d, 'usuario')} — {_campo(d, 'tipo')} {_campo(d, 'impressao')}")))


def _secao_agendamentos(fatos, saida) -> None:
    _listar(saida, "Tarefas agendadas", _linhas(_itens(fatos, "agendamento"), lambda d: (
        f"{_campo(d, 'usuario')} — {_campo(d, 'arquivo')} ({_campo(d, 'horario')})")))


def _secao_suid(fatos, saida) -> None:
    fora, _ = _filtrar(_itens(fatos, "suid"), lambda d: d["de_pacote"] is not True)
    _listar(saida, "Programas com poder especial fora de pacote (SUID/SGID)",
            _linhas(fora, lambda d: f"{_campo(d, 'caminho')} (modo {_campo(d, 'modo')})"))


def _secao_conteineres(fatos, saida) -> None:
    itens = _itens(fatos, "conteiner")
    if itens:
        _listar(saida, "Contêineres do Docker", _linhas(itens, lambda d: (
            f"{_campo(d, 'nome')} — imagem {_campo(d, 'imagem')}"
            + (" (PRIVILEGIADO)" if d.get("privilegiado") is True else ""))))


def _secao_outros(fatos, saida) -> None:
    outros = sorted(str(t) for t in fatos if t not in TIPOS_LEGIVEIS)
    partes = [f"{higiene.limpar(t, LIMITE_CAMPO)}: {len(fatos[t]) if isinstance(fatos[t], dict) else 0}"
              for t in outros]
    _escrever(saida)
    _escrever(saida, "Outros itens guardados para comparação automática: " + (", ".join(partes) or "nenhum"))


# -- linha de base -------------------------------------------------------------------------
def _cmd_base(amb, args, saida, entrada) -> int:
    if args.acao == "aprovar":
        return _mudar(amb, saida, "aprovar_base")
    if args.acao == "criar":
        foto, _ = _coletar(amb, CADENCIAS_CHECKLIST)
        base = linha_de_base.criar(foto, amb.relogio())
        _armazem(amb, comandos.ARQUIVO_PROPOSTA, linha_de_base.VERSAO).salvar(base)
        _escrever(saida, "Proposta de linha de base gravada. Fatos por tipo:")
        for tipo in sorted(base["fatos"]):
            _escrever(saida, f"  {tipo}: {len(base['fatos'][tipo])}")
        _escrever(saida, "Revise com 'guardiao linha-de-base mostrar' e aprove com 'guardiao linha-de-base aprovar'.")
        return 0
    if args.acao == "mostrar":
        base = _carregar(amb, comandos.ARQUIVO_PROPOSTA, linha_de_base.VERSAO)
        nome = "proposta (ainda não aprovada)"
        if base is None:
            base, nome = _base_aprovada(amb), "aprovada"
        if base is None:
            raise _Falha("não há linha de base: crie com 'guardiao linha-de-base criar'")
        _escrever(saida, f"Linha de base {nome}, criada em {_campo(base, 'criada_em')}.")
        _escrever(saida, AVISO_BASE)
        fatos = base.get("fatos") if isinstance(base.get("fatos"), dict) else {}
        for secao in (_secao_portas, _secao_contas, _secao_root, _secao_chaves, _secao_agendamentos,
                      _secao_suid, _secao_conteineres, _secao_outros):
            secao(fatos, saida)
        return 0
    base = _base_aprovada(amb)  # diferencas
    if base is None:
        raise _Falha("não há linha de base aprovada")
    foto, _ = _coletar(amb, CADENCIAS_CHECKLIST)
    dif = linha_de_base.diferencas(base, foto)
    if not any(dif.values()):
        _escrever(saida, "Nada mudou desde a linha de base aprovada.")
        return 0
    for tipo, chave in dif["novos"]:
        _escrever(saida, f"novo: {tipo} {chave}")
    for tipo, chave in dif["sumidos"]:
        _escrever(saida, f"sumiu: {tipo} {chave}")
    for tipo, chave, campos in dif["mudados"]:
        _escrever(saida, f"mudou: {tipo} {chave} ({', '.join(campos)})")
    return 0


# -- leitura -----------------------------------------------------------------------------
def _ultimo_checklist(amb):
    dados = _carregar(amb, "checklist.json")
    if not isinstance(dados, dict) or not isinstance(dados.get("resultados"), list):
        return None, []
    resultados = []
    for item in dados["resultados"]:
        try:
            resultados.append(modelos.Resultado.de_dict(item))
        except Exception:  # noqa: BLE001 - item estragado é ignorado
            continue
    return dados.get("quando"), resultados


def _cmd_status(amb, args, saida, entrada) -> int:
    est, origem = amb.estado()
    _escrever(saida, f"Modo: {princ.modo_efetivo(amb)}")
    faltas = princ.falta_para_proteger(amb, est)
    _escrever(saida, "Para proteger falta: " + ("; ".join(faltas) if faltas else "nada"))
    disj = est.get("disjuntor") or {}
    _escrever(saida, "Disjuntor: " + (f"aberto desde {disj.get('desde')} ({disj.get('motivo')})"
                                      if disj.get("aberto") else "fechado"))
    if origem in ("bak", "perdido"):
        _escrever(saida, f"Estado recuperado ({origem}): retome com 'guardiao retomar'")
    aprovada = (est.get("linha_de_base") or {}).get("aprovada_em")
    _escrever(saida, "Linha de base: " + (f"aprovada em {aprovada}" if aprovada else "não aprovada"))
    _escrever(saida, "Laço do vigia: " + ("rodando" if _laco_vivo(amb) else "parado"))
    ativas = Executor(amb).ativas()
    _escrever(saida, f"Ações valendo: {len(ativas)}")
    for item in ativas[:MAX_LISTADOS]:
        acao = item["acao"]
        alvo = json.dumps(acao.get("alvo") or {}, ensure_ascii=False, sort_keys=True)
        _escrever(saida, f"  {acao.get('id')} {acao.get('tipo')} {alvo} até {item.get('expira_em') or 'desfazer'}")
    quando, resultados = _ultimo_checklist(amb)
    if quando:
        c = resumo(resultados)
        _escrever(saida, f"Último checklist: {quando} ({c['por_veredito']['falhou']} falharam de {c['total']})")
    else:
        _escrever(saida, "Último checklist: nenhum")
    cerebro = est.get("cerebro") or {}
    if cerebro.get("avaliado_em"):
        _escrever(saida, f"Cérebro: {cerebro.get('modelo')} avaliado em {cerebro['avaliado_em']}; "
                         f"perguntas liberadas: {', '.join(cerebro.get('liberadas') or [])}")
    else:
        _escrever(saida, "Cérebro: modelo não avaliado")
    _escrever(saida, _linha_painel(amb))
    return 0


def _linha_painel(amb) -> str:
    """A linha `Painel: …` de status e diagnostico: desligado, certo ou o motivo de não publicar."""
    painel = amb.cfg["painel"]
    if not painel["ligado"]:
        return "Painel: desligado"
    uid = troca.uid_da_conta(painel["conta"])
    if uid is None:
        motivo = f"a conta {painel['conta']} não existe"
    else:
        try:
            motivo = troca.Troca(painel["pasta_troca"], uid, amb.relogio).conferir()
        except Exception as e:  # noqa: BLE001 - conferir nunca derruba o comando
            motivo = f"não consegui conferir a pasta de troca ({type(e).__name__})"
    if motivo is None:
        return "Painel: ligado (pasta de troca certa)"
    return f"Painel: ligado, mas {higiene.limpar(str(motivo), 200)}"


def _diario_eventos(amb) -> Diario:
    return Diario(amb.pasta_dados, ("evento", "decisao"), amb.relogio, nome="eventos")


def _cmd_eventos(amb, args, saida, entrada) -> int:
    registros = [r for r in _diario_eventos(amb).ultimos(LIDOS_EVENTOS)
                 if r.get("registro") == "evento" and isinstance(r.get("depois"), dict)]
    registros = registros[-args.n:] if args.n > 0 else []
    if not registros:
        _escrever(saida, "Nenhum evento registrado.")
        return 0
    for r in registros:
        ev = r["depois"]
        try:
            titulo = modelos.do_catalogo("detectores", ev.get("detector"))["titulo"]
        except Exception:  # noqa: BLE001 - detector fora do catálogo
            titulo = "detector desconhecido"
        entidade = json.dumps(ev.get("entidade") or {}, ensure_ascii=False, sort_keys=True)
        _escrever(saida, f"{ev.get('quando')} [{ev.get('gravidade')}] {ev.get('detector')} {titulo} {entidade}")
    return 0


def _cmd_acoes(amb, args, saida, entrada) -> int:
    registros = amb.diario.ultimos(args.n) if args.n > 0 else []
    if not registros:
        _escrever(saida, "O diário está vazio.")
        return 0
    for r in registros:
        acao = r.get("acao") if isinstance(r.get("acao"), dict) else {}
        alvo = json.dumps(acao.get("alvo") or {}, ensure_ascii=False, sort_keys=True) if acao else ""
        partes = [str(r.get("ts")), str(r.get("registro"))]
        if acao:
            partes += [str(acao.get("tipo")), alvo, f"id={acao.get('id')}"]
        if r.get("motivo"):
            partes.append(f"- {r['motivo']}")
        # Defesa em profundidade: nada do diário chega cru ao terminal do root.
        _escrever(saida, " ".join(higiene.limpar(p, 300) for p in partes))
    return 0


def _cmd_relatorio(amb, args, saida, entrada) -> int:
    _quando, resultados = _ultimo_checklist(amb)
    eventos = [r.get("depois") for r in _diario_eventos(amb).ultimos(LIDOS_EVENTOS)
               if r.get("registro") == "evento" and isinstance(r.get("depois"), dict)]
    acoes = amb.diario.ultimos(LIDOS_EVENTOS)
    _escrever(saida, relatorio.resumo_diario(amb, resultados, eventos, acoes, amb.relogio()))
    return 0


# -- noturno ---------------------------------------------------------------------------
def _para_noturna(fato) -> dict:
    if fato.tipo in TIPOS_COM_AMOSTRA and "amostra" in fato.hostil:
        dados = {k: v for k, v in fato.dados.items() if k not in fato.hostil or k == "amostra"}
        return modelos.Fato(fato.tipo, fato.chave, dados, fato.quando, fato.fonte, ("amostra",)).para_dict()
    return fato.sem_hostis().para_dict()


def _cmd_noturno(amb, args, saida, entrada) -> int:
    agora = amb.relogio()
    memoria = copy.deepcopy(amb.memoria())  # só leitura: a cópia nunca é gravada
    fatos, erros = fotografia.coletar(amb, fotografia.tipos_de(CADENCIAS_NOTURNO), memoria, agora)
    dados = {"versao": VERSAO_ARQUIVOS, "quando": tempo.iso(agora),
             "fatos": {t: [_para_noturna(f) for f in lista] for t, lista in fatos.items() if t not in erros},
             "erros": {t: str(m)[:200] for t, m in erros.items()}}
    _armazem(amb, "noturna.json").salvar(dados)
    total = sum(len(v) for v in dados["fatos"].values())
    _escrever(saida, f"noturna.json gravado: {total} fatos de {len(dados['fatos'])} tipos; {len(erros)} tipos com erro.")
    return 0


# -- avaliar-modelo --------------------------------------------------------------------
def _cmd_avaliar(amb, args, saida, entrada) -> int:
    cerebro = Cerebro(amb)
    ok, motivo = cerebro.disponivel(avaliando=True)
    if not ok:
        raise _Falha(f"o cérebro não está disponível: {motivo}")
    modelo = amb.cfg["ollama"]["modelo"]
    digest = avaliacao.digest_atual(amb, modelo)
    if digest is None:
        raise _Falha("não consegui ler a impressão digital do modelo no Ollama")
    casos = avaliacao.carregar_casos()
    total = sum(len(lista) for lista in casos.values())
    _escrever(saida, f"Avaliando o modelo {modelo} com {total} casos. Em servidor sem placa de vídeo isso pode "
                     "levar de 15 minutos a mais de uma hora. Pode deixar rodando.")

    def progresso(pid, feitos, total_pergunta):
        if feitos % 10 == 0 or feitos == total_pergunta:
            _escrever(saida, f"  {pid}: {feitos} de {total_pergunta}")
    resultado = avaliacao.avaliar(cerebro, casos, progresso)
    if avaliacao.digest_atual(amb, modelo) != digest:
        raise _Falha("o modelo mudou durante a avaliação: nada foi registrado")
    _escrever(saida, avaliacao.texto(resultado))
    _escrever(saida, "Nas perguntas aprovadas o guardião passa a ouvir a IA; nas outras vale só a regra fixa.")
    _armazem(amb, comandos.ARQUIVO_AVALIACAO).salvar(
        {"versao": VERSAO_ARQUIVOS, "modelo": modelo, "digest": digest, "resultado": resultado})
    return _mudar(amb, saida, "registrar_avaliacao")


# -- diagnóstico --------------------------------------------------------------------------
def _pasta_gravavel(pasta: Path) -> bool:
    teste = pasta / ".diagnostico.tmp"
    try:
        teste.write_bytes(b"ok")
        teste.unlink()
        return True
    except OSError:
        return False


# Opções que fazem a leitura gravar no servidor ao rodar (ponto de leitura do auditd, relatório
# do lynis): rodar pela linha de comando faria o vigia perder eventos ou mudaria a comparação noturna.
OPCOES_QUE_GRAVAM = ("--checkpoint", "--report-file", "--log-file")


def _grava_ao_rodar(comando) -> bool:
    for parte in comando.argv:
        texto = str(parte)
        if texto in OPCOES_QUE_GRAVAM or texto.split("=", 1)[0] in OPCOES_QUE_GRAVAM:
            return True
    return False


# Os registros crus do auditd trazem a linha de comando de outros programas (proctitle=, a0=...) em hexadecimal.
PREFIXOS_SEM_AMOSTRA = ("ausearch_",)


def _gravar_amostras(amb, pasta: Path, saida) -> None:
    pasta.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(pasta, 0o700)
    gravadas = 0
    puladas, alheias = [], []
    for nome, comando in sorted(sistema.LEITURAS.items()):
        if comando.parametros:
            continue
        if _grava_ao_rodar(comando):
            puladas.append(nome)
            continue
        if nome.startswith(PREFIXOS_SEM_AMOSTRA):
            alheias.append(nome)
            continue
        try:
            r = amb.leitor.rodar(nome)
        except Exception:  # noqa: BLE001 - leitura recusada: segue para a próxima
            continue
        if r.ausente:
            continue
        caminho = pasta / f"{nome}.txt"
        fd = os.open(caminho, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as arq:
            arq.write(higiene.mascarar_segredos(r.saida))
        gravadas += 1
    _escrever(saida, f"Amostras: {gravadas} leituras gravadas em {pasta}")
    if puladas:
        _escrever(saida, "Fora das amostras (mudariam o servidor ao rodar): " + ", ".join(sorted(puladas)))
    if alheias:
        _escrever(saida, "Fora das amostras (trazem linha de comando de outros programas): "
                  + ", ".join(sorted(alheias)))


def _resumo_noturna(amb, saida) -> None:
    """A última rotina noturna, lida de noturna.json: o diagnóstico não roda as coletas pesadas."""
    dados = _carregar(amb, "noturna.json")
    if not isinstance(dados, dict) or not dados.get("quando"):
        _escrever(saida, "Rotina noturna: ainda não rodou (roda de madrugada; as coletas pesadas ficam com ela)")
        return
    _escrever(saida, f"Rotina noturna: última em {_campo(dados, 'quando')}")
    brutos = dados.get("erros") if isinstance(dados.get("erros"), dict) else {}
    noturnos = set(fotografia.tipos_de("noturna"))
    erros = {t: m for t, m in brutos.items() if t in noturnos and isinstance(m, str)}
    ausentes = sorted(t for t, m in erros.items() if "ausente" in m or "não instalad" in m)
    defeitos = sorted(t for t in erros if t not in ausentes)
    if ausentes:
        _escrever(saida, "Ferramentas da rotina noturna que não estão instaladas (não é defeito): "
                  + ", ".join(ausentes))
    if defeitos:
        _escrever(saida, "Coletas da rotina noturna com erro:")
        for tipo in defeitos:
            _escrever(saida, f"  {higiene.limpar(tipo, 200)}: {higiene.limpar(erros[tipo], 200)}")
    elif not ausentes:
        _escrever(saida, "Coletas da rotina noturna: nenhuma com erro")


def _cmd_diagnostico(amb, args, saida, entrada) -> int:
    _escrever(saida, f"Python {platform.python_version()}; guardião {guardiao.__version__}")
    _escrever(saida, "Config: válido")
    gravavel = _pasta_gravavel(amb.pasta_dados)
    _escrever(saida, "Pasta de dados: " + ("gravável" if gravavel else "NÃO gravável"))
    _escrever(saida, "Laço do vigia: " + ("rodando" if _laco_vivo(amb) else "parado"))
    _foto, erros = _coletar(amb, CADENCIAS_CHECKLIST, com_noturna=False)
    ausentes = sorted(t for t, m in erros.items() if "ausente" in m or "não instalad" in m)
    defeitos = sorted(t for t in erros if t not in ausentes)
    if defeitos:
        _escrever(saida, "Coletas com erro:")
        for tipo in defeitos:
            _escrever(saida, f"  {higiene.limpar(tipo, 200)}: {higiene.limpar(str(erros[tipo]), 200)}")
    else:
        _escrever(saida, "Coletas: nenhuma com erro")
    if ausentes:
        _escrever(saida, "Ferramentas que não estão instaladas (não é defeito): " + ", ".join(ausentes))
    _resumo_noturna(amb, saida)
    ok, motivo = Cerebro(amb).disponivel()
    _escrever(saida, "Ollama: " + ("disponível" if ok else f"indisponível ({motivo})"))
    if amb.cfg["telegram"]["id_dono"] is None:
        _escrever(saida, "Telegram: não configurado (telegram.id_dono vazio)")
    else:
        testado = (amb.estado()[0].get("telegram") or {}).get("testado_em")
        _escrever(saida, "Telegram: configurado; " + (f"testado em {testado}" if testado else "não testado"))
    _escrever(saida, _linha_painel(amb))
    if args.amostras:
        _gravar_amostras(amb, Path(args.amostras), saida)
    return 0 if gravavel else 1


# -- configurar-telegram ----------------------------------------------------------------
def _gravar_token(caminho: Path, valor: str) -> None:
    pasta = caminho.parent
    if not pasta.exists():
        pasta.mkdir(mode=0o700, parents=True)
        os.chmod(pasta, 0o700)
    fd = os.open(caminho, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        os.fchmod(fd, 0o600)
        os.write(fd, (valor + "\n").encode("ascii"))
    finally:
        os.close(fd)


def _remetente(dados):
    lista = dados.get("result") if isinstance(dados, dict) else None
    for atualizacao in reversed(lista if isinstance(lista, list) else []):
        msg = atualizacao.get("message") if isinstance(atualizacao, dict) else None
        if not isinstance(msg, dict):
            continue
        conversa, remetente = msg.get("chat"), msg.get("from")
        if isinstance(conversa, dict) and conversa.get("type") == "private" and isinstance(remetente, dict):
            uid = remetente.get("id")
            if isinstance(uid, int) and not isinstance(uid, bool):
                return uid
    return None


def _cmd_telegram(amb, args, saida, entrada) -> int:
    valor = str(entrada("Token do robô (não aparece na tela): ") or "").strip()
    if not valor or not valor.isascii() or not valor.isprintable() or any(c.isspace() for c in valor):
        raise _Falha("token vazio ou com caracteres inválidos: nada foi gravado")
    caminho = Path(amb.cfg["telegram"]["arquivo_token"])
    _gravar_token(caminho, valor)
    _escrever(saida, f"Token gravado em {caminho} (modo 0600).")
    try:
        r = amb.rede.pedir("telegram_eu", segredo=valor)
    except RedeErro as e:
        raise _Falha(f"o Telegram não respondeu ({e.tipo})") from None
    if not (isinstance(r.dados, dict) and r.dados.get("ok") is True):
        raise _Falha("o Telegram recusou o token")
    _escrever(saida, "Token aceito. Agora mande qualquer mensagem ao robô, em conversa privada (esperando até 60 s).")
    uid = None
    for tentativa in range(TENTATIVAS_TELEGRAM):
        if tentativa:
            amb.dormir(ESPERA_TELEGRAM_S)
        try:
            r = amb.rede.pedir("telegram_atualizacoes", {"timeout": 0, "allowed_updates": ["message"]}, segredo=valor)
        except RedeErro:
            continue
        uid = _remetente(r.dados)
        if uid is not None:
            break
    if uid is None:
        raise _Falha("nenhuma mensagem privada chegou em 60 s; rode de novo e mande a mensagem")
    _escrever(saida, f"Mensagem recebida do número {uid}.")
    resposta = str(args.perguntar("Gravar esse número como dono no config agora? [s/N] ") or "").strip()
    if resposta.lower() not in ("s", "sim"):
        _manual_id_dono(saida, uid)
        return 0
    try:
        _gravar_id_dono(args.config, uid)
    except Exception as e:  # noqa: BLE001 - qualquer falha: o dono faz à mão
        _escrever(saida, f"não consegui gravar no config ({type(e).__name__})")
        _manual_id_dono(saida, uid)
        return 1
    _escrever(saida, f"Número gravado em {args.config}.")
    _escrever(saida, "Para valer, reinicie o guardião: sudo systemctl restart guardiao")
    _escrever(saida, "Depois teste: sudo guardiao testar-alerta")
    return 0


def _manual_id_dono(saida, uid) -> None:
    _escrever(saida, "Ponha no config, na seção telegram:")
    _escrever(saida, f'  "id_dono": {uid}')


def _gravar_arquivo(caminho: Path, conteudo: bytes, exclusivo: bool) -> None:
    modo = os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC | (os.O_EXCL if exclusivo else os.O_TRUNC)
    fd = os.open(caminho, modo, 0o600)
    try:
        os.fchmod(fd, 0o600)
        os.write(fd, conteudo)
        os.fsync(fd)
    except BaseException:
        if exclusivo:  # o arquivo é nosso: não fica pela metade
            with contextlib.suppress(OSError):
                os.unlink(caminho)
        raise
    finally:
        os.close(fd)


def _gravar_id_dono(caminho_config, uid: int) -> None:
    """Põe `uid` em telegram.id_dono do config, com cópia `.anterior` e troca atômica. Levanta em falha."""
    caminho = Path(caminho_config)
    bruto = caminho.read_bytes()
    config.carregar(caminho)  # o config atual precisa ser válido (JSON estrito)
    dados = json.loads(bruto)
    dados.setdefault("telegram", {})["id_dono"] = uid
    config.validar(dados)
    novo = (json.dumps(dados, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    _gravar_arquivo(caminho.with_name(caminho.name + ".anterior"), bruto, exclusivo=False)
    temporario = caminho.with_name(f".{caminho.name}.{os.getpid()}.novo")
    _gravar_arquivo(temporario, novo, exclusivo=True)
    try:
        os.replace(temporario, caminho)
    except BaseException:
        with contextlib.suppress(OSError):
            temporario.unlink()
        raise


# -- painel-senha ------------------------------------------------------------------------
def _cmd_painel_senha(amb, args, saida, entrada) -> int:
    """Grava direto o resumo da senha do painel (o arquivo é do root; o painel só lê). Não vira pedido."""
    caminho = amb.cfg["painel"]["arquivo_senha"]
    try:
        return autenticacao.definir_senha_interativo(caminho, entrada, lambda texto: _escrever(saida, texto),
                                                     princ.bytes_aleatorios)
    except OSError as e:
        raise _Falha(f"não consegui gravar a senha em {caminho} ({type(e).__name__}); "
                     "confira se a pasta existe (o instalador a cria)") from None


# -- painel-confirmar --------------------------------------------------------------------
def _pendencias_publicadas(amb) -> list:
    """As pendências do último instantâneo publicado pelo vigia (lido como root, sem seguir link)."""
    caminho = Path(amb.cfg["painel"]["pasta_troca"]) / contrato.PASTA_SAIDA / contrato.ARQUIVO_INSTANTANEO
    try:
        fd = os.open(caminho, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
    except OSError:
        return []
    try:
        with os.fdopen(fd, "rb") as arquivo:
            bruto = arquivo.read(contrato.MAX_INSTANTANEO + 1)
    except OSError:
        return []
    if len(bruto) > contrato.MAX_INSTANTANEO:
        return []
    try:
        dados = json.loads(bruto.decode("utf-8"))
    except ValueError:
        return []
    lista = dados.get("pendencias") if isinstance(dados, dict) else None
    return [p for p in lista if isinstance(p, dict)] if isinstance(lista, list) else []


def _cmd_painel_confirmar(amb, args, saida, entrada) -> int:
    """Confirma (ou cancela) o pedido do painel que espera confirmação, pelo terminal do root."""
    if not amb.cfg["painel"]["ligado"]:
        raise _Falha("o painel está desligado (painel.ligado no config)")
    if not _laco_vivo(amb):
        raise _Falha("o guardião não está rodando; a confirmação só vale com ele vivo "
                     "(sudo systemctl start guardiao)")
    pendencias = _pendencias_publicadas(amb)
    if not pendencias:
        _escrever(saida, "Não há pedido aguardando confirmação.")
        return 0
    comando = "cancelar" if args.cancelar else "confirmar"
    for p in pendencias:
        _escrever(saida, f"Pedido do painel: {higiene.limpar(p.get('tipo'), 40)} "
                         f"(vale até {higiene.limpar(p.get('expira_em'), 20)})")
        mudancas = p.get("mudancas") if isinstance(p.get("mudancas"), list) else []
        for linha in mudancas[:40]:
            _escrever(saida, f"  {higiene.limpar(linha, 300)}")
    pergunta = "Cancelar? [s/N] " if args.cancelar else "Aplicar? [s/N] "
    resposta = str(args.perguntar(pergunta) or "").strip().lower()
    if resposta not in ("s", "sim"):
        _escrever(saida, "Nada foi feito.")
        return 0
    amb.pedidos.deixar(comando, {}, origem="cli")
    _escrever(saida, PEDIDO_REGISTRADO)
    return 0


# -- avisar-falha (uso do systemd) -------------------------------------------------------
def _cmd_avisar_falha(amb, args, saida, entrada) -> int:
    """Chamado pelo guardiao-falha.service: sem trava, sem estado, sem diário."""
    if amb.cfg["telegram"]["id_dono"] is None:
        _escrever(saida, "Telegram não configurado: aviso de queda não enviado")
        return 1
    if telegram.enviar(amb, mensagens.queda(), urgente=True):
        _escrever(saida, "aviso de queda enviado")
        return 0
    _escrever(saida, "não consegui enviar o aviso de queda")
    return 1


# -- vigiar ----------------------------------------------------------------------------
def _cmd_vigiar(amb, args, saida, entrada, injetado: bool = True) -> int:
    import threading

    from guardiao.laco import Guardiao
    parar = threading.Event()
    if not injetado:
        import signal
        for sinal in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sinal, lambda *_a: parar.set())
    while True:
        codigo = Guardiao(amb).rodar(parar)
        if codigo != contrato.RECARREGAR:
            return codigo
        if parar.is_set() or amb.arquivo_config is None:
            return 0
        cfg = _recarregar_config(amb)
        if cfg is amb.cfg:
            continue
        recado = amb.aviso_de_partida
        try:
            amb = _ambiente_recarregado(amb, cfg) if injetado else princ.ambiente_real(
                cfg, arquivo_config=amb.arquivo_config)
            amb.aviso_de_partida = recado
        except Exception as e:  # noqa: BLE001 - segue com o ambiente que já funcionava
            _aviso(f"guardião: não consegui montar o ambiente com o config novo ({type(e).__name__}); "
                   "sigo com o anterior")


def _aviso(texto: str) -> None:
    sys.stderr.write(texto + "\n")
    sys.stderr.flush()


def _ambiente_recarregado(amb, cfg):
    """Ambiente igual ao `amb`, com o config novo (relógio, sistema, rede e pastas reaproveitados)."""
    return princ.Ambiente(cfg, relogio=amb.relogio, dormir=amb.dormir, aleatorio=amb.aleatorio, sistema=amb.sistema,
                          transporte=amb.transporte, raiz=amb.raiz, pasta_dados=str(amb.pasta_dados),
                          arquivo_config=amb.arquivo_config, sorteio=amb.sorteio)


def _copias_anteriores(arquivo: Path) -> list:
    """As cópias `<nome>.antes-*` da mesma pasta que são arquivos de verdade, da mais nova à mais velha."""
    copias = []
    try:
        candidatos = list(arquivo.parent.glob(arquivo.name + ".antes-*"))
    except OSError:
        return []
    for copia in candidatos:
        try:
            info = copia.lstat()
        except OSError:
            continue
        if os.path.isfile(copia) and not copia.is_symlink():
            copias.append((info.st_mtime, copia.name, copia))
    return [c for _m, _n, c in sorted(copias, reverse=True)]


def _restaurar(copia: Path, arquivo: Path) -> None:
    """Põe a cópia por cima do config: temporário na mesma pasta (0600), fsync e troca atômica."""
    bruto = copia.read_bytes()
    temporario = arquivo.with_name(f".{arquivo.name}.{os.getpid()}.restaurado")
    with contextlib.suppress(FileNotFoundError):
        temporario.unlink()
    _gravar_arquivo(temporario, bruto, exclusivo=True)
    try:
        os.replace(temporario, arquivo)
    except BaseException:
        with contextlib.suppress(OSError):
            temporario.unlink()
        raise


AVISO_CONFIG_VOLTOU = ("O config novo não carregou. O guardião voltou para o config anterior e segue vigiando. "
                       "Confira o arquivo de config no servidor.")


def _recarregar_config(amb):
    """O config relido de `amb.arquivo_config`; se não carregar, a cópia anterior; senão, o de memória."""
    arquivo = amb.arquivo_config
    try:
        return config.carregar(arquivo)
    except (config.ConfigInvalida, OSError):
        pass
    for copia in _copias_anteriores(arquivo)[:1]:
        try:
            cfg = config.carregar(copia)
            _restaurar(copia, arquivo)
        except (config.ConfigInvalida, OSError):
            break
        _aviso(f"guardião: o config novo não carregou; voltei para a cópia {higiene.limpar(copia.name, 120)}")
        amb.aviso_de_partida = AVISO_CONFIG_VOLTOU
        return cfg
    _aviso("guardião: o config novo não carregou e não há cópia que sirva; sigo com o config anterior")
    amb.aviso_de_partida = AVISO_CONFIG_VOLTOU
    return amb.cfg


# -- iscas-ia -----------------------------------------------------------------------------
def _cmd_iscas_ia(amb, args, saida, entrada) -> int:
    """Mostra (ou, com --confirmar, cria) as iscas de chave de IA e as põe em iscas.arquivos."""
    itens = iscas_ia.planejar_iscas(amb.cfg, iscas_ia.contas_do_sistema(amb))
    no_config = set(amb.cfg["iscas"]["arquivos"])
    arquivo = amb.arquivo_config if amb.arquivo_config is not None else Path(args.config)
    with contextlib.suppress(config.ConfigInvalida, OSError, KeyError, TypeError):
        no_config |= set(config.carregar(arquivo)["iscas"]["arquivos"])  # o que será gravado é o do arquivo
    faltam = [i for i in itens if not iscas_ia.existe(amb, i["caminho"])]
    existentes = [i for i in itens if i not in faltam]
    # Só cria o que cabe em iscas.arquivos: isca fora do config fica no disco sem vigia.
    vagas = max(0, iscas_ia.MAX_ISCAS_NO_CONFIG - len(no_config))
    cabem, nao_cabem = [], []
    for i in faltam:
        if i["caminho"] in no_config:
            cabem.append(i)
        elif vagas > 0:
            cabem.append(i)
            vagas -= 1
        else:
            nao_cabem.append(i)
    cheio = [f"  não criei {i['caminho']}: iscas.arquivos já está cheio (máximo {iscas_ia.MAX_ISCAS_NO_CONFIG}). "
             f"Tire uma isca antiga do config e rode de novo." for i in nao_cabem]
    if not args.confirmar:
        _escrever(saida, "Iscas de chave de IA: arquivos falsos que ninguém de bem abre. Se alguém abrir, você é avisado.")
        for i in existentes:
            vigiada = "já vigiada" if i["caminho"] in no_config else "existe, mas não está no config"
            _escrever(saida, f"  já existe: {i['caminho']} ({vigiada})")
        for i in cabem:
            _escrever(saida, f"  criaria:   {i['caminho']} (modo {i['modo']:04o}, dono {i['conta']})")
        for linha in cheio:
            _escrever(saida, linha)
        if cabem:
            _escrever(saida, "Nada foi mudado. Para criar, rode: sudo guardiao iscas-ia --confirmar")
        return 0
    for linha in cheio:
        _escrever(saida, linha)
    if nao_cabem and not cabem:
        return 0
    criadas = []
    for i in cabem:
        try:
            iscas_ia.criar_isca(amb, i)
        except iscas_ia.IscaRecusada as e:
            _escrever(saida, f"  não criei {i['caminho']}: {e}")
            continue
        except OSError as e:
            _escrever(saida, f"  não criei {i['caminho']} ({type(e).__name__})")
            continue
        criadas.append(i["caminho"])
        _escrever(saida, f"  criei {i['caminho']}")
    for i in existentes:
        if i["caminho"] not in no_config:
            _escrever(saida, f"  {i['caminho']} já existia e não é minha: não mexi nem pus no config")
    try:
        acrescentados, sobra = iscas_ia.acrescentar_no_config(amb, arquivo, criadas)
    except (config.ConfigInvalida, OSError, ValueError) as e:
        raise _Falha(f"as iscas foram criadas, mas não consegui gravar o config ({type(e).__name__}); "
                     f"ponha os caminhos em iscas.arquivos à mão") from None
    for caminho in sobra:
        _escrever(saida, f"  {caminho} não coube em iscas.arquivos (máximo {iscas_ia.MAX_ISCAS_NO_CONFIG})")
    if acrescentados:
        _escrever(saida, f"Config gravado: {len(acrescentados)} iscas novas em iscas.arquivos.")
    if not criadas and not faltam:
        _escrever(saida, "Todas as iscas já existem. Nada a criar.")
    _escrever(saida, "Falta um passo: carregar as regras de vigia e reiniciar o Guardião:")
    _escrever(saida, f"  {iscas_ia.PASSO_FINAL}")
    return 0


# -- argumentos ----------------------------------------------------------------------------
def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="guardiao", description="Guardião do Servidor")
    p.add_argument("--config", default=CONFIG_PADRAO, help="arquivo de config (padrão %(default)s)")
    sub = p.add_subparsers(dest="comando", metavar="COMANDO")
    sub.required = True
    novo = sub.add_parser
    novo("status", help="modo, pendências e ações valendo")
    for nome, ajuda in (("eventos", "últimos eventos"), ("acoes", "últimos registros do diário")):
        s = novo(nome, help=ajuda)
        s.add_argument("-n", type=int, default=20)
    novo("relatorio", help="resumo do dia")
    s = novo("checklist", help="confere a segurança do servidor")
    s.add_argument("--json", action="store_true")
    s = novo("diagnostico", help="confere o próprio guardião")
    s.add_argument("--amostras", metavar="PASTA")
    s = novo("linha-de-base", help="criar, mostrar, diferencas ou aprovar")
    s.add_argument("acao", choices=("criar", "mostrar", "diferencas", "aprovar"))
    novo("noturno", help="coleta pesada (diária e noturna)")
    novo("avaliar-modelo", help="avalia o modelo do Ollama")
    novo("configurar-telegram", help="grava o token do robô")
    novo("painel-senha", help="define a senha do painel no navegador")
    s = novo("painel-confirmar", help="confirma o pedido do painel que espera confirmação")
    s.add_argument("--cancelar", action="store_true", help="cancela o pedido em vez de aplicar")
    novo("vigiar", help="roda o laço do vigia")
    novo("parar", help="para tudo")
    novo("retomar", help="retoma depois de parar ou do disjuntor")
    s = novo("modo", help="observar ou proteger")
    s.add_argument("modo", choices=princ.MODOS_DO_DONO)
    s = novo("desfazer", help="desfaz uma ação pelo id")
    s.add_argument("id")
    s = novo("desbloquear", help="desbloqueia um IP")
    s.add_argument("ip")
    novo("soltar-tudo", help="desfaz todos os bloqueios (emergência)")
    s = novo("isolar", help="isola o servidor por MIN minutos")
    s.add_argument("minutos", type=int)
    s = novo("encerrar", help="encerra um processo congelado (id da ação)")
    s.add_argument("id")
    novo("testar-alerta", help="manda uma mensagem de teste pelo Telegram")
    novo("avisar-falha", help="uso do systemd: avisa pelo Telegram que o serviço caiu")
    s = novo("ensaio", help="ensaio do firewall")
    s.add_argument("--confirmar", action="store_true")
    s = novo("iscas-ia", help="mostra ou cria as iscas de chave de IA")
    s.add_argument("--confirmar", action="store_true", help="cria as que faltam e grava o config")
    return p


COMANDOS = {
    "status": _cmd_status,
    "eventos": _cmd_eventos,
    "acoes": _cmd_acoes,
    "relatorio": _cmd_relatorio,
    "checklist": _cmd_checklist,
    "diagnostico": _cmd_diagnostico,
    "linha-de-base": _cmd_base,
    "noturno": _cmd_noturno,
    "avaliar-modelo": _cmd_avaliar,
    "configurar-telegram": _cmd_telegram,
    "painel-senha": _cmd_painel_senha,
    "painel-confirmar": _cmd_painel_confirmar,
    "parar": _cmd_parar,
    "retomar": _simples("retomar"),
    "modo": _simples("modo", "modo", "modo"),
    "desfazer": _simples("desfazer", "id", "id"),
    "desbloquear": _simples("desbloquear", "ip", "ip"),
    "soltar-tudo": _cmd_soltar_tudo,
    "isolar": _simples("isolar", "minutos", "minutos"),
    "encerrar": _simples("encerrar", "id", "id", ("rapida",)),
    "testar-alerta": _simples("testar_alerta"),
    "ensaio": _cmd_ensaio,
    "avisar-falha": _cmd_avisar_falha,
    "iscas-ia": _cmd_iscas_ia,
}


AVISO_EMERGENCIA = "Trancado para fora? sudo guardiao soltar-tudo funciona mesmo com o config quebrado."
PASSOS_FINAIS = ("Se ainda estiver trancado para fora: sudo nft delete table inet guardiao",
                 "Depois de consertar o config, rode de novo: sudo guardiao soltar-tudo")


LIMITE_CONFIG_EMERGENCIA = 1024 * 1024


def _config_de_emergencia(caminho):
    """Config de fábrica, mas com a pasta de dados do arquivo quebrado, se ela for legível e segura."""
    try:
        bruto = Path(caminho).read_bytes()
        if len(bruto) > LIMITE_CONFIG_EMERGENCIA:
            return config.padrao()
        dados = json.loads(bruto.decode("utf-8"))
    except Exception:  # noqa: BLE001 - arquivo ilegível: fica a pasta de fábrica
        return config.padrao()
    secao = dados.get("dados") if isinstance(dados, dict) else None
    pasta = secao.get("pasta") if isinstance(secao, dict) else None
    if not isinstance(pasta, str) or not pasta.startswith("/") or ".." in pasta:
        return config.padrao()
    try:
        return config.validar({"dados": {"pasta": pasta}})
    except Exception:  # noqa: BLE001 - pasta recusada pela validação
        return config.padrao()


def _soltar_tudo_de_fabrica(args, saida, entrada) -> int:
    """Saída de emergência com o config quebrado: solta os bloqueios com as configurações de fábrica."""
    _escrever(saida, "Config inválido: vou usar as configurações de fábrica só para soltar os bloqueios.")
    codigo = 0
    cfg = _config_de_emergencia(args.config)
    _escrever(saida, f"Pasta de dados usada: {cfg['dados']['pasta']}")
    try:
        amb = princ.ambiente_real(cfg)
    except Exception as e:  # noqa: BLE001 - nem o ambiente de fábrica deu para montar
        _escrever(saida, f"não consegui preparar o guardião ({type(e).__name__})")
        codigo = 1
    else:
        try:
            _cmd_soltar_tudo(amb, args, saida, entrada)
        except Exception as e:  # noqa: BLE001 - nenhum traceback chega ao dono
            _escrever(saida, f"erro interno ({type(e).__name__})")
            codigo = 1
    for linha in PASSOS_FINAIS:
        _escrever(saida, linha)
    return codigo


def sair_limpo_com_sinais() -> None:
    """Fora do vigia: SIGTERM e SIGHUP viram SystemExit, para o finally de quem roda um comando do sistema matar o grupo dele."""
    import signal

    def sair(numero, _quadro):
        raise SystemExit(128 + numero)
    for sinal in (signal.SIGTERM, signal.SIGHUP):
        if signal.getsignal(sinal) is signal.SIG_DFL:  # SIGHUP ignorado por nohup continua ignorado
            signal.signal(sinal, sair)


def principal(argv, amb=None, saida=None, entrada=None, perguntar=None) -> int:
    """Interpreta `argv`, roda o comando e devolve o código de saída. Nunca levanta."""
    saida = saida if saida is not None else sys.stdout
    entrada = entrada if entrada is not None else getpass.getpass
    erros = io.StringIO()
    try:
        with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(erros):
            args = _parser().parse_args(list(argv))
    except SystemExit as e:
        texto = erros.getvalue()
        if texto:
            saida.write(texto)
        return e.code if isinstance(e.code, int) else 2
    args.perguntar = perguntar if perguntar is not None else input
    injetado = amb is not None
    if amb is None:
        try:
            cfg = config.carregar(args.config)
        except config.ConfigInvalida as e:
            _escrever(saida, f"config inválido ({args.config}):")
            for problema in e.problemas:
                _escrever(saida, f"  - {problema}")
            if args.comando == "soltar-tudo":
                return _soltar_tudo_de_fabrica(args, saida, entrada)
            _escrever(saida, AVISO_EMERGENCIA)
            return 1
        try:
            amb = princ.ambiente_real(cfg, arquivo_config=args.config)
        except Exception as e:  # noqa: BLE001 - pasta de dados inacessível, por exemplo
            _escrever(saida, f"não consegui preparar o guardião ({type(e).__name__}); confira dados.pasta no config")
            return 1
    try:
        if args.comando == "vigiar":
            return _cmd_vigiar(amb, args, saida, entrada, injetado)
        return COMANDOS[args.comando](amb, args, saida, entrada)
    except _Falha as e:
        _escrever(saida, str(e))
        return 1
    except Exception as e:  # noqa: BLE001 - nenhum traceback chega ao dono
        _escrever(saida, f"erro interno ({type(e).__name__})")
        return 1


__all__ = ["principal", "sair_limpo_com_sinais", "COMANDOS", "CONFIG_PADRAO", "PEDIDO_REGISTRADO"]
