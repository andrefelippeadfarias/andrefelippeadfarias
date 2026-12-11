"""O laço principal do guardião: comandos, modo, coleta, vigia, decisão, cérebro, manutenção e memória.

A ordem de `ciclo()` é a da seção 3 de docs/fase3.md; o caminho do evento à ação é o da seção 4.
Cada passo roda dentro de um `try` próprio: um defeito num passo vira só o nome da classe em
`falhas` e o ciclo segue. Texto hostil (`Evento.hostil`, o dado das perguntas) só existe em RAM.
"""

from __future__ import annotations

import collections
import json
import os
import threading
from datetime import timedelta

import guardiao
from guardiao import fotografia, higiene, modelos, politica, principal, roteiros, sistema, tempo
from guardiao import vigia as vigia_pkg
from guardiao.acoes import vigentes as vig
from guardiao.acoes.executor import Executor
from guardiao.alertas import mensagens, relatorio, telegram
from guardiao.cerebro import fila as fila_mod
from guardiao.estado import Armazem, Diario, ErroDiario, OutraExecucao, Trava
from guardiao.painel import contrato
from guardiao.painel import explicacao
from guardiao.painel import instantaneo as instantaneo_mod
from guardiao.painel import troca as troca_mod
from guardiao.painel.instantaneo import AnelDeEventos
from guardiao.painel.pendencias import CODIGO_ERRADO, ESTADO_CANCELADA_POR_ERROS, Pendencias
from guardiao.painel.series import Series
from guardiao.vigia import correlacao, linha_de_base

ESPERA_CEREBRO_S = 900
GRAVAR_MEMORIA_S = 60
CONFLITO_S = 3600
FALHAS_PARA_SAIR = 5
ESPERA_TRAVA_S = 60
PAUSA_TRAVA_S = 0.5
FOLGA_CADENCIA_S = 0.5
CADENCIAS = (("rapida", "rapida_s"), ("media", "media_s"), ("lenta", "lenta_s"))
PASSOS = ("comandos", "modo", "coleta", "vigia", "decisao", "cerebro", "manutencao", "memoria", "painel")
VERSAO_ARQUIVOS = 1
LIDOS_RESUMO = 2000
BOOT_DESCONHECIDO = "desconhecido"
JANELA_RESUMO_S = 86400
TETO_AVISO_S = 3600
LIDOS_ANEL = 1000
LIMPAR_RESPOSTAS_CICLOS = 30
EXCESSO_S = 3600
AVISO_S = 60
MAX_LINHAS_BASE = 12
MAX_LINHA_RESPOSTA = 500
TEXTO_AGUARDANDO = ("Pedido guardado. Para aplicar, responda ao Guardião no Telegram com o código que ele acabou de "
                    "mandar. Sem Telegram: rode sudo guardiao painel-confirmar no servidor.")
TEXTO_JA_HA = "já há um pedido aguardando confirmação"
TEXTO_PENDENCIAS_DEMAIS = "pedidos demais nesta hora; tente mais tarde"
TEXTO_TESTE_RECENTE = "o alerta de teste já foi mandado há pouco; espere alguns minutos"
TEXTO_RECARREGOU = "o guardião recarregou; pergunte de novo"
HORA_S = 3600
TEXTO_EXPLICAR = "explicação indisponível"
MAX_ESPERA_EXPLICAR = 3
IDADE_MAX_EXPLICAR_S = 90
DESCRICOES = {"parar": "parar o guardião: nada mais é feito até retomar",
              "soltar_tudo": "soltar todos os bloqueios do guardião"}


def _texto_resposta(texto) -> str:
    """Texto de resposta ao painel: cada linha limpa, sem controles, de tamanho limitado."""
    linhas = [higiene.limpar(linha, MAX_LINHA_RESPOSTA) for linha in str(texto).split("\n")[:20]]
    return "\n".join(linhas)[:contrato.MAX_TEXTO]


def _canonico(valor) -> str:
    return json.dumps(modelos.descongelar(valor), sort_keys=True, ensure_ascii=False, default=str)


class _Vista:
    """O retrato visto como se a coleta deste ciclo já estivesse juntada (para o fato `guardiao`)."""

    def __init__(self, retrato, fatos):
        self._retrato = retrato
        self._fatos = fatos

    def de(self, tipo) -> tuple:
        if tipo in self._fatos:
            return tuple(self._fatos[tipo])
        return self._retrato.de(tipo)


class Guardiao:
    """O vigia em execução. Atributos públicos: amb, executor, fila, cerebro, memoria, retrato,
    carteiro, eventos, aguardando, falhas."""

    def __init__(self, amb, cerebro=None, atender=None, troca=None):
        self.amb = amb
        self.cfg = amb.cfg
        self.executor = Executor(amb)
        self.fila = fila_mod.Fila(amb.cfg, amb.relogio)
        if cerebro is None:
            from guardiao.cerebro.ollama import Cerebro
            cerebro = Cerebro(amb)
        self.cerebro = cerebro
        self._atender = atender
        self.memoria = self._memoria_inicial()
        self.retrato = fotografia.Retrato()
        # Pendências do carteiro só em RAM: o texto do alerta leva texto do invasor (rotulado).
        self._correio: dict = {}
        self.carteiro = telegram.Carteiro(amb, self._correio)
        self.eventos = Diario(amb.pasta_dados, ("evento", "decisao"), amb.relogio, nome="eventos")
        self.aguardando: dict = {}
        self.falhas: dict = {}
        self._noturna = Armazem(amb.pasta_dados, lambda: {"versao": VERSAO_ARQUIVOS}, nome="noturna.json")
        self._checklist = Armazem(amb.pasta_dados, lambda: {"versao": VERSAO_ARQUIVOS}, nome="checklist.json")
        self._bases = Armazem(amb.pasta_dados, lambda: {"versao": linha_de_base.VERSAO}, nome="linha-de-base.json")
        self._base = None
        self._base_em = object()  # nunca igual a um valor lido: a primeira leitura sempre carrega
        self._ultima_coleta: dict = {}
        self._modo_anterior = None
        self._n = 0
        self._gravar = False
        self._gravada_em = amb.relogio()
        self._conflito_em = None
        self._foto = None
        self._est: dict = {}
        self._ciclo: dict = {}
        self._iniciar_painel(troca)

    def _iniciar_painel(self, troca) -> None:
        """Peças do painel (docs/painel.md). Com `painel.ligado` falso nada aqui é usado."""
        painel = self.cfg["painel"]
        self._painel_ligado = bool(painel["ligado"])
        self._troca = None
        if self._painel_ligado:
            if troca is not None:
                self._troca = troca
            else:
                uid = troca_mod.uid_da_conta(painel["conta"])
                if uid is not None:
                    self._troca = troca_mod.Troca(painel["pasta_troca"], uid, self.amb.relogio)
        agora = self.amb.relogio()
        self._pendencias = Pendencias()
        self._anel = AnelDeEventos()
        guardado = self.memoria.get("painel") if isinstance(self.memoria.get("painel"), dict) else {}
        self._series = Series.de_dict(guardado.get("series"), agora) if self._painel_ligado else Series()
        self._config_em = tempo.ler(guardado.get("config_em")) if isinstance(guardado.get("config_em"), str) else None
        self._sequencia = 0
        self._partida_em = tempo.iso(agora)
        self._painel_motivo = None
        # Explicações da IA: fila própria, atendida pela thread do cérebro só quando não há pergunta
        # de segurança. As duas threads gravam respostas na troca; a trava as põe em fila.
        self._explicar: collections.deque = collections.deque()
        self._orcamento_explicar = explicacao.Orcamento(painel["conversa"]["orcamento_hora"])
        self._trava_respostas = threading.Lock()
        self._recarregar = False
        self._avisos_painel: dict = {}
        self._excesso_em = None
        self._criadas_em: collections.deque = collections.deque()  # instantes das pendências criadas na última hora
        self._pendencias_demais_em = None   # último aviso ao dono de pendências demais
        self._teste_alerta_em = None        # último testar_alerta vindo do painel
        self._restos_em = None              # último registro de restos na fila

    # -- memória --------------------------------------------------------------------
    def _memoria_inicial(self) -> dict:
        try:
            mem = self.amb.memoria()
        except Exception:  # noqa: BLE001 - memória ilegível: começa do zero
            mem = {}
        mem = mem if isinstance(mem, dict) else {}
        mem.setdefault("versao", principal.VERSAO_MEMORIA)
        for chave in ("vigia", "telegram", "laco"):
            if not isinstance(mem.get(chave), dict):
                mem[chave] = {}
        return mem

    def _salvar_memoria(self) -> None:
        copia = dict(self.memoria)
        copia["vigia"] = {k: v for k, v in self.memoria.get("vigia", {}).items() if k != "anterior"}
        copia.setdefault("versao", principal.VERSAO_MEMORIA)
        self.amb.memorias.salvar(copia)
        self._gravar = False
        self._gravada_em = self.amb.relogio()

    def encerrar(self) -> None:
        """Grava a memória (saída limpa)."""
        self._salvar_memoria()

    # -- utilidades -----------------------------------------------------------------
    @property
    def _telegram_ligado(self) -> bool:
        return self.cfg["telegram"]["id_dono"] is not None

    def _avisar(self, texto, urgente: bool = False) -> None:
        if self._telegram_ligado:
            self.carteiro.entregar(texto, urgente)

    def _disjuntor(self, motivo: str) -> None:
        try:
            principal.acionar_disjuntor(self.amb, motivo)
        except Exception:  # noqa: BLE001 - se nem isso grava, o ciclo segue
            pass

    def _passo(self, nome, funcao) -> None:
        try:
            funcao()
        except ErroDiario:
            self._disjuntor("diário não grava")
            self._ciclo["falhas"][nome] = "ErroDiario"
        except Exception as e:  # noqa: BLE001 - só o nome da classe: a mensagem pode ter texto de fora
            self._ciclo["falhas"][nome] = type(e).__name__

    def _foto_atual(self):
        if self._foto is None:
            boot = fotografia.boot_id(self.amb.leitor) or self.memoria["vigia"].get("boot_id") or BOOT_DESCONHECIDO
            self._foto = self.retrato.fotografia(self.amb.relogio(), boot if isinstance(boot, str) else BOOT_DESCONHECIDO)
        return self._foto

    # -- o ciclo --------------------------------------------------------------------
    def ciclo(self) -> dict:
        self._n += 1
        self._ciclo = {"ciclo": self._n, "modo": None, "cadencias": [], "eventos": [], "acoes": [],
                       "perguntas": 0, "falhas": {}, "_agora": self.amb.relogio(), "_novos": []}
        self._passo("comandos", self._passo_comandos)
        self._passo("modo", self._passo_modo)
        if self._ciclo["modo"] is None:
            self._ciclo["modo"] = "contencao"  # modo ilegível: nada automático
        if self._ciclo["modo"] != "parado":
            self._passo("coleta", self._passo_coleta)
            self._passo("vigia", self._passo_vigia)
            self._passo("decisao", self._passo_decisao)
            self._passo("cerebro", self._passo_cerebro)
            self._passo("manutencao", self._passo_manutencao)
        self._passo("memoria", self._passo_memoria)
        if self._painel_ligado:
            self._passo("painel", self._passo_painel)
        resumo = {k: v for k, v in self._ciclo.items() if not k.startswith("_")}
        self.falhas = dict(resumo["falhas"])
        return resumo

    # 1. comandos do dono
    def _passo_comandos(self) -> None:
        itens = []
        if self._telegram_ligado:
            antes = self.memoria["telegram"].get("ultimo_id")
            for pedido in telegram.receber(self.amb, self.memoria["telegram"]):
                itens.append(("telegram", pedido))
            if self.memoria["telegram"].get("ultimo_id") != antes:
                self._gravar = True
        for pedido in self.amb.pedidos.consumir():
            origem = pedido.get("origem") or "cli"
            # A fila da linha de comando nunca fala pelo painel: só a pasta de troca tem essa origem.
            itens.append(("cli" if origem == contrato.ORIGEM else origem, pedido))
        if self._painel_ligado:
            itens.extend((contrato.ORIGEM, pedido) for pedido in self._pedidos_do_painel())
        atendeu = False
        for origem, pedido in itens:
            try:
                atendeu = self._um_comando(origem, pedido) or atendeu
            except ErroDiario:
                self._disjuntor("diário não grava")
            except Exception as e:  # noqa: BLE001 - erro num comando nunca derruba o ciclo
                self._ciclo["falhas"]["comando"] = type(e).__name__
        if atendeu or self._gravar:
            self._salvar_memoria()

    def _um_comando(self, origem, pedido) -> bool:
        if pedido.get("aviso") == "conflito_de_bot":
            agora = self._ciclo["_agora"]
            if self._conflito_em is None or tempo.idade(self._conflito_em, agora) >= CONFLITO_S:
                self._conflito_em = agora
                self._avisar(mensagens.conflito_de_bot(), urgente=True)
            return False
        if "resposta" in pedido:
            tipo = pedido["resposta"]
            if tipo == "status":
                self._avisar(mensagens.status(self.status()))
            elif tipo == "relatorio":
                self._avisar(self._texto_resumo(self._resultados_guardados()))
            else:
                self._avisar(mensagens.ajuda())
            return False
        if origem == contrato.ORIGEM:
            self._pedido_do_painel(pedido)
            return True
        if self._painel_ligado and pedido.get("comando") in contrato.COMANDOS_DE_CONFIRMACAO \
                and origem in ("telegram", "cli"):
            self._confirmacao(origem, pedido)
            return True
        atender = self._funcao_atender()
        texto = atender(self.amb, self.executor, pedido.get("comando"), dict(pedido.get("argumentos") or {}),
                        origem, self._foto_atual(), self.memoria)
        if pedido.get("comando") == "registrar_avaliacao":
            esquecer = getattr(self.cerebro, "esquecer", None)
            if callable(esquecer):
                esquecer()  # o laço passa a enxergar a aprovação nova já
        if isinstance(texto, str) and texto:
            self._avisar(texto)
        return True

    def _funcao_atender(self):
        if self._atender is not None:
            return self._atender
        from guardiao import comandos
        return comandos.atender

    # 1b. pedidos do painel (docs/painel.md, seção 5)
    def _pedidos_do_painel(self) -> list:
        if self._troca is None:
            return []
        try:
            if self._troca.conferir() is not None:
                return []
            pedidos, _descartados = self._troca.consumir()
            if getattr(self._troca, "restos", False):
                agora = self._ciclo["_agora"]
                if self._restos_em is None or not 0 <= tempo.idade(self._restos_em, agora) < HORA_S:
                    self._restos_em = agora
                    self.amb.diario.registrar("painel", motivo="restos na fila do painel que não saem")
            if self._troca.excedeu:
                agora = self._ciclo["_agora"]
                if self._excesso_em is None or not 0 <= tempo.idade(self._excesso_em, agora) < EXCESSO_S:
                    self._excesso_em = agora
                    self.amb.diario.registrar("painel", motivo="pedidos descartados por excesso")
            return list(pedidos)
        except ErroDiario:
            raise
        except Exception as e:  # noqa: BLE001 - a fila do painel nunca impede os outros comandos
            self._ciclo["falhas"]["painel"] = type(e).__name__
            return []

    def _responder(self, pedido, estado: str, texto) -> None:
        """Grava a resposta do pedido do painel (regravar o mesmo id substitui)."""
        if self._troca is None or not isinstance(pedido, dict) or not isinstance(pedido.get("id"), str) \
                or pedido.get("comando") not in contrato.COMANDOS_DO_PAINEL:
            return
        resposta = {"id": pedido["id"], "comando": pedido["comando"], "quando": tempo.iso(self.amb.relogio()),
                    "estado": estado, "texto": _texto_resposta(texto)}
        try:
            with self._trava_respostas:
                self._troca.responder(resposta)
        except Exception as e:  # noqa: BLE001 - resposta que não grava não derruba o ciclo
            self._ciclo.setdefault("falhas", {})["painel"] = type(e).__name__

    @staticmethod
    def _recusou(comando, texto) -> bool:
        """Como `comandos.atender` devolve as recusas: o nome do comando seguido de ':'."""
        from guardiao import comandos
        return not isinstance(texto, str) or texto in (comandos.TEXTO_DESCONHECIDO, comandos.TEXTO_DIARIO) \
            or texto.startswith(f"{comando}:")

    def _pedido_do_painel(self, pedido) -> None:
        comando = pedido.get("comando")
        argumentos = pedido.get("argumentos") if isinstance(pedido.get("argumentos"), dict) else {}
        if comando not in contrato.COMANDOS_DO_PAINEL:
            return  # a troca já filtra; defesa: comando fora da lista não tem resposta possível
        if comando in contrato.COMANDOS_COM_CONFIRMACAO:
            self._pedir_confirmacao(pedido, comando, argumentos)
        elif comando == "cancelar_pendencia":
            cancelado = self._pendencias.cancelar(self.amb.relogio())
            if cancelado is None:
                self._responder(pedido, "atendido", "não havia pedido aguardando confirmação")
                return
            self.amb.diario.registrar("painel", depois={"comando": cancelado["comando"]},
                                      motivo=f"pendência cancelada: {cancelado['comando']}")
            self._responder(cancelado, "recusado", "pedido cancelado")
            self._responder(pedido, "atendido", "pedido cancelado")
        elif comando == "aviso_painel":
            self._aviso_do_painel(pedido, argumentos)
        elif comando == "explicar":
            self._pedido_de_explicacao(pedido)
        else:
            aberta = self._pendencias.aberta(self.amb.relogio())
            if comando == "testar_alerta" and not self._teste_alerta_livre():
                self._responder(pedido, "recusado", TEXTO_TESTE_RECENTE)
                return
            if comando == "propor_base" and aberta is not None and aberta["pedido"].get("comando") == "aprovar_base":
                self._responder(pedido, "recusado", "há uma aprovação de linha de base aguardando confirmação; "
                                                    "cancele esse pedido antes de criar outra proposta")
                return
            texto = self._funcao_atender()(self.amb, self.executor, comando, dict(argumentos), contrato.ORIGEM,
                                           self._foto_atual(), self.memoria)
            self._responder(pedido, "recusado" if self._recusou(comando, texto) else "atendido", texto)

    def _teste_alerta_livre(self) -> bool:
        """testar_alerta do painel: no máximo um a cada INTERVALO_TESTE_ALERTA_S (marca quando libera)."""
        agora = self.amb.relogio()
        if self._teste_alerta_em is not None \
                and 0 <= tempo.idade(self._teste_alerta_em, agora) < contrato.INTERVALO_TESTE_ALERTA_S:
            return False
        self._teste_alerta_em = agora
        return True

    def _pendencias_livres(self, agora) -> bool:
        """No máximo MAX_PENDENCIAS_HORA pendências por hora corrida; passou, registra e avisa uma vez por hora."""
        while self._criadas_em and not 0 <= tempo.idade(self._criadas_em[0], agora) < HORA_S:
            self._criadas_em.popleft()
        if len(self._criadas_em) < contrato.MAX_PENDENCIAS_HORA:
            return True
        if self._pendencias_demais_em is None or not 0 <= tempo.idade(self._pendencias_demais_em, agora) < HORA_S:
            self._pendencias_demais_em = agora
            self.amb.diario.registrar("painel", motivo="pendências demais nesta hora")
            self._avisar(mensagens.pendencias_demais(), urgente=True)
        return False

    def _expirar_explicacoes(self) -> None:
        """Responde "expirado" a cada explicação que ainda espera (o laço vai acabar)."""
        while self._explicar:
            try:
                pedido, _quando = self._explicar.popleft()
            except IndexError:
                break
            self._responder(pedido, "expirado", TEXTO_RECARREGOU)

    def _pedido_de_explicacao(self, pedido) -> None:
        """Guarda o pedido para a thread do cérebro; sem resposta, o painel vê "pendente"."""
        agora = self.amb.relogio()
        if not self.cfg["painel"]["conversa"]["explicar"]:
            texto = "explicação desligada"
        elif not explicacao.argumentos_validos(pedido.get("argumentos")):
            texto = "pedido inválido"
        elif not self._orcamento_explicar.pode(agora):
            texto = "orçamento da hora gasto"
        elif len(self._explicar) >= MAX_ESPERA_EXPLICAR:
            texto = "fila cheia"
        else:
            self._explicar.append((pedido, agora))
            return
        self._responder(pedido, "recusado", texto)

    def atender_explicacao(self) -> bool:
        """Responde os pedidos velhos e explica UM, só com a fila de perguntas vazia. False se nada fez."""
        agora = self.amb.relogio()
        fez = False
        while self._explicar and tempo.idade(self._explicar[0][1], agora) > IDADE_MAX_EXPLICAR_S:
            self._responder(self._explicar.popleft()[0], "expirado", "a explicação demorou demais")
            fez = True
        if not self._explicar or self.fila.tamanho() != 0:
            return fez
        pedido, _quando = self._explicar.popleft()
        try:
            self._explicar_um(pedido)
        except Exception:  # noqa: BLE001 - uma explicação nunca mata a thread do cérebro
            self._responder(pedido, "recusado", "a IA não respondeu")
        return True

    def _explicar_um(self, pedido) -> None:
        argumentos = pedido["argumentos"]
        dado = explicacao.montar_dado(argumentos["pergunta"], argumentos["linhas"], self.amb.aleatorio.randrange)
        if dado is None:
            self._responder(pedido, "recusado", "não dá para explicar este texto")
            return
        if not self.cerebro.disponivel()[0]:
            self._responder(pedido, "recusado", "a IA local não está disponível")
            return
        self._orcamento_explicar.gastar(self.amb.relogio())
        texto = self.cerebro.escrever(explicacao.INSTRUCAO, dado, contrato.MAX_EXPLICACAO, contrato.PRAZO_EXPLICAR_S)
        if not isinstance(texto, str) or not texto:
            self._responder(pedido, "recusado", "a IA não respondeu")
            return
        self._responder(pedido, "atendido", explicacao.em_linhas(texto, MAX_LINHA_RESPOSTA))

    def _aviso_do_painel(self, pedido, argumentos) -> None:
        tipo = argumentos.get("tipo")
        if tipo not in contrato.TIPOS_DE_AVISO:
            self._responder(pedido, "recusado", "tipo de aviso desconhecido")
            return
        agora = self.amb.relogio()
        anterior = self._avisos_painel.get(tipo)
        if anterior is not None and 0 <= tempo.idade(anterior, agora) < AVISO_S:
            self._responder(pedido, "atendido", "aviso já mandado há menos de um minuto")
            return
        self._avisos_painel[tipo] = agora
        self.amb.diario.registrar("painel", depois={"aviso": tipo}, motivo=f"aviso do painel: {tipo}")
        texto = mensagens.entrada_no_painel() if tipo == "entrada" else mensagens.trava_no_painel()
        self._avisar(texto, urgente=tipo == "trava")
        self._responder(pedido, "atendido", "aviso registrado")

    def _validar_pendencia(self, comando, argumentos) -> tuple:
        """(ok, texto, linhas que descrevem o pedido). Valida sem aplicar nada."""
        from guardiao import comandos
        try:
            if comando == "config_aplicar":
                return comandos.conferir_config(self.amb, argumentos.get("config"), argumentos.get("base_sha"))
            if comando == "modo":
                novo = comandos._modo(argumentos)
                return True, "", [f"modo: {principal.modo_efetivo(self.amb)} -> {novo}"]
            if comando == "desbloquear":
                return True, "", [f"desbloquear o IP {comandos._ip(argumentos)}"]
            if comando == "isolar":
                minutos = comandos._minutos(argumentos)
                maximo = self.cfg["isolamento"]["max_min"]
                if minutos > maximo:
                    raise comandos.Recusa(f"minutos inválidos: use um número inteiro de 1 a {maximo}")
                return True, "", [f"isolar o servidor por {minutos} min (o SSH continua)"]
            if comando == "desfazer":
                return True, "", [f"desfazer a ação {comandos._id(argumentos)}"]
            if comando == "aprovar_base":
                return self._linhas_da_proposta()
            return True, "", [DESCRICOES.get(comando, comando)]
        except comandos.Recusa as e:
            return False, f"{comando}: {e}", []

    def _linhas_da_proposta(self) -> tuple:
        from guardiao import comandos
        propostas = Armazem(self.amb.pasta_dados, lambda: {"versao": linha_de_base.VERSAO},
                            nome=comandos.ARQUIVO_PROPOSTA)
        if not propostas.arquivo.exists():
            return False, "não há proposta de linha de base: peça uma proposta antes", []
        proposta, origem = propostas.carregar()
        if origem != "ok" or not linha_de_base.integra(proposta):
            return False, "a proposta de linha de base está adulterada ou malformada; peça outra", []
        aprovada = linha_de_base.fatos_aprovados(self._bases.carregar()[0]) or {}
        linhas = []
        for tipo in sorted(proposta["fatos"]):
            itens = proposta["fatos"][tipo]
            antes = aprovada.get(tipo) if isinstance(aprovada.get(tipo), dict) else {}
            novos = sum(1 for chave in itens if chave not in antes)
            sumidos = sum(1 for chave in antes if chave not in itens)
            linha = f"{tipo}: {len(itens)} itens"
            if aprovada:
                linha += f" ({novos} novos e {sumidos} sumidos em relação à base aprovada)"
            linhas.append(linha)
        return True, "", linhas[:MAX_LINHAS_BASE]

    def _impressao_da_proposta(self):
        """A impressão da proposta de linha de base que está no disco agora, ou None."""
        from guardiao import comandos
        try:
            propostas = Armazem(self.amb.pasta_dados, lambda: {"versao": linha_de_base.VERSAO},
                                nome=comandos.ARQUIVO_PROPOSTA)
            if not propostas.arquivo.exists():
                return None
            proposta, origem = propostas.carregar()
            if origem != "ok" or not linha_de_base.integra(proposta):
                return None
            return proposta["impressao"]
        except Exception:  # noqa: BLE001 - proposta ilegível: sem impressão, nada é aprovado
            return None

    def _pedir_confirmacao(self, pedido, comando, argumentos) -> None:
        ok, texto, linhas = self._validar_pendencia(comando, argumentos)
        if not ok:
            self._responder(pedido, "recusado", texto)
            return
        agora = self.amb.relogio()
        if self._pendencias.aberta(agora) is not None:
            self._responder(pedido, "recusado", TEXTO_JA_HA)
            return
        if not self._pendencias_livres(agora):
            self._responder(pedido, "recusado", TEXTO_PENDENCIAS_DEMAIS)
            return
        self._criadas_em.append(agora)
        self.amb.diario.registrar("painel", depois={"comando": comando}, motivo=f"pendência criada: {comando}")
        if comando == "aprovar_base":
            # A aprovação vale para ESTA proposta: se o arquivo for trocado até a confirmação, nada é aprovado.
            pedido = {**pedido, "argumentos": {"impressao": self._impressao_da_proposta()}}
        pendencia = self._pendencias.criar(pedido, linhas, agora, self.amb.sorteio)
        self._responder(pedido, "aguardando_confirmacao", TEXTO_AGUARDANDO)
        if pendencia is not None and self._telegram_ligado:
            self._avisar(mensagens.pendencia_do_painel(comando, linhas, pendencia["codigo"]), urgente=True)

    def _confirmacao(self, origem, pedido) -> None:
        """`confirmar` e `cancelar` vindos do Telegram do dono ou da linha de comando do root."""
        agora = self.amb.relogio()
        if pedido.get("comando") == "cancelar":
            cancelado = self._pendencias.cancelar(agora)
            if cancelado is None:
                self._avisar(mensagens.sem_pendencia())
                return
            self.amb.diario.registrar("painel", depois={"comando": cancelado["comando"]},
                                      motivo=f"pendência cancelada: {cancelado['comando']}")
            self._responder(cancelado, "recusado", "pedido cancelado")
            self._avisar(mensagens.pendencia_cancelada(cancelado["comando"]))
            return
        if origem == "cli":
            confirmado, motivo = self._pendencias.confirmar_sem_codigo(agora)
        else:
            argumentos = pedido.get("argumentos") if isinstance(pedido.get("argumentos"), dict) else {}
            confirmado, motivo = self._pendencias.confirmar(argumentos.get("codigo"), agora)
        if confirmado is None:
            if motivo == CODIGO_ERRADO:
                self._avisar(mensagens.codigo_errado())
            elif motivo == ESTADO_CANCELADA_POR_ERROS:
                self._avisar(mensagens.codigo_errado(cancelado=True), urgente=True)
                self._encerrar_pendencias()
            else:
                self._avisar(mensagens.sem_pendencia())
            return
        comando = confirmado["comando"]
        self.amb.diario.registrar("painel", depois={"comando": comando, "origem": origem},
                                  motivo=f"pendência confirmada: {comando}")
        aplicado, texto = self._aplicar_confirmado(confirmado)
        self._responder(confirmado, "atendido" if aplicado else "recusado", texto)
        self._avisar(mensagens.resultado_do_painel(comando, aplicado, texto))

    def _aplicar_confirmado(self, pedido) -> tuple:
        from guardiao import comandos
        comando = pedido["comando"]
        argumentos = dict(pedido.get("argumentos") or {})
        if comando == "config_aplicar":
            agora = self.amb.relogio()
            if self._config_em is not None and 0 <= tempo.idade(self._config_em, agora) < contrato.INTERVALO_CONFIG_S:
                return False, "o config mudou há menos de 2 minutos; peça de novo daqui a pouco"
            ok, texto, _caminhos = comandos.aplicar_config(self.amb, argumentos.get("config"),
                                                           argumentos.get("base_sha"))
            if ok:
                self._config_em = agora
                self._recarregar = True
                self.memoria.setdefault("painel", {})["config_em"] = tempo.iso(agora)
                self._gravar = True
            return ok, texto
        if comando == "aprovar_base":
            esperada = argumentos.pop("impressao", None)
            if not isinstance(esperada, str) or esperada != self._impressao_da_proposta():
                return False, "a proposta de linha de base mudou depois do pedido; nada foi aprovado. Peça de novo."
        texto = self._funcao_atender()(self.amb, self.executor, comando, argumentos, contrato.ORIGEM,
                                       self._foto_atual(), self.memoria)
        recusado = self._recusou(comando, texto) or "erro interno (" in texto or "recusado" in texto
        return not recusado, texto if isinstance(texto, str) else ""

    def _encerrar_pendencias(self) -> None:
        """As pendências que venceram ou erraram o código: regrava a resposta e registra no diário."""
        for pedido, estado in self._pendencias.encerradas():
            cancelada = estado == ESTADO_CANCELADA_POR_ERROS
            motivo = "cancelada depois de três códigos errados" if cancelada else "vencida"
            self.amb.diario.registrar("painel", depois={"comando": pedido.get("comando")},
                                      motivo=f"pendência {motivo}: {pedido.get('comando')}")
            self._responder(pedido, "recusado" if cancelada else "expirado",
                            "pedido cancelado depois de três códigos errados" if cancelada
                            else "o prazo de confirmação venceu; nada foi aplicado")

    # 2. modo
    def _passo_modo(self) -> None:
        modo = principal.modo_efetivo(self.amb)
        self._ciclo["modo"] = modo
        est, _ = self.amb.estado()
        self._est = est if isinstance(est, dict) else {}
        anterior, self._modo_anterior = self._modo_anterior, modo
        if anterior is None or anterior == modo:
            return
        disjuntor = self._est.get("disjuntor") if isinstance(self._est.get("disjuntor"), dict) else {}
        if modo == "contencao" and disjuntor.get("aberto"):
            self._avisar(mensagens.disjuntor(disjuntor.get("motivo") or "disjuntor aberto"), urgente=True)
        else:
            self._avisar(mensagens.modo(anterior, modo), urgente=modo == "contencao")

    # 3. coleta
    def _devidas(self, agora) -> list:
        vigia_cfg = self.cfg["vigia"]
        devidas = []
        for cadencia, chave in CADENCIAS:
            ultima = self._ultima_coleta.get(cadencia)
            if ultima is None or tempo.idade(ultima, agora) + FOLGA_CADENCIA_S >= vigia_cfg[chave]:
                devidas.append(cadencia)
        return devidas

    def _passo_coleta(self) -> None:
        agora = self._ciclo["_agora"]
        self._foto = None
        devidas = self._devidas(agora)
        self._ciclo["cadencias"] = devidas
        for cadencia in devidas:
            self._ultima_coleta[cadencia] = agora
        fatos, erros = {}, {}
        if devidas:
            fatos, erros = fotografia.coletar(self.amb, fotografia.tipos_de(devidas), self.memoria, agora)
            fatos, erros = dict(fatos), dict(erros)
        for tipo, motivo in erros.items():
            self._ciclo["falhas"][f"coleta:{tipo}"] = str(motivo)[:120]
        n_fatos, n_erros = self._noturna_nova()
        for tipo, lista in n_fatos.items():
            fatos.setdefault(tipo, lista)
        for tipo, motivo in n_erros.items():
            if tipo not in fatos:
                erros.setdefault(tipo, motivo)
        fatos[fotografia.TIPO_GUARDIAO] = [fotografia.fato_do_guardiao(self.amb, _Vista(self.retrato, fatos), agora)]
        self.retrato.juntar(fatos, erros)  # uma única juntada por ciclo: os eventos novos ficam visíveis

    def _noturna_nova(self) -> tuple:
        try:
            dados, _origem = self._noturna.carregar()
        except Exception:  # noqa: BLE001 - arquivo estragado é ignorado
            return {}, {}
        if not isinstance(dados, dict):
            return {}, {}
        quando = dados.get("quando")
        instante = tempo.ler(quando) if isinstance(quando, str) else None
        if instante is None:
            return {}, {}
        marca = self.memoria["laco"].get("noturna_em")
        marca = tempo.ler(marca) if isinstance(marca, str) else None
        if marca is not None and instante <= marca:
            return {}, {}
        fatos, erros = {}, {}
        brutos = dados.get("fatos") if isinstance(dados.get("fatos"), dict) else {}
        for tipo, lista in brutos.items():
            if tipo == fotografia.TIPO_GUARDIAO or not isinstance(lista, list):
                continue
            try:
                modelos.tipo_de_fato(tipo)
            except Exception:  # noqa: BLE001 - tipo fora do catálogo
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
                except Exception:  # noqa: BLE001
                    continue
                erros[tipo] = motivo[:200]
        self.memoria["laco"]["noturna_em"] = quando
        self._gravar = True
        return fatos, erros

    # 4. vigia
    def _base_aprovada(self):
        aprovada_em = (self._est.get("linha_de_base") or {}).get("aprovada_em") \
            if isinstance(self._est.get("linha_de_base"), dict) else None
        if aprovada_em != self._base_em:
            self._base_em = aprovada_em
            try:
                dados, _ = self._bases.carregar()
                self._base = linha_de_base.fatos_aprovados(dados)
            except Exception:  # noqa: BLE001 - base ilegível: sem base
                self._base = None
        return self._base

    def _passo_vigia(self) -> None:
        agora = self._ciclo["_agora"]
        base = self._base_aprovada()
        mem_vigia = self.memoria["vigia"]
        foto = self._foto_atual()
        ctx = correlacao.montar_contexto(base, mem_vigia, self.cfg, agora)
        eventos, falhas = vigia_pkg.detectar(foto, self.cfg, agora, ctx)
        for ident, classe in falhas.items():
            self._ciclo["falhas"][f"detector:{ident}"] = classe
        eventos = correlacao.filtrar(eventos, mem_vigia, self.cfg, agora)
        admins_antes = self._ips_admin(mem_vigia)
        correlacao.avancar(mem_vigia, foto, self.cfg, agora)
        self._ciclo["_novos"] = list(eventos)
        if self._ips_admin(mem_vigia) != admins_antes:
            self._admins_mudaram(foto)

    @staticmethod
    def _ips_admin(mem_vigia) -> frozenset:
        ips = mem_vigia.get("ips_admin")
        return frozenset(ips) if isinstance(ips, dict) else frozenset()

    def _admins_mudaram(self, foto) -> None:
        """Administrador novo (ou que saiu): recria a tabela já, para os conjuntos admins4/admins6."""
        try:
            if self._ciclo.get("modo") != "proteger":
                return
            tabela = next(iter(foto.de("tabela_guardiao")), None)
            if tabela is None or not tabela.dados.get("presente"):
                return
            self._salvar_memoria()
            # Ação automática precisa de um id de evento (contrato de Acao): um id próprio desta troca.
            ips = ",".join(sorted(self._ips_admin(self.memoria["vigia"])))
            ident = modelos.id_evento("admins", ips, tempo.iso(self._ciclo["_agora"]))
            resultado = self.executor.reaplicar(ident)
            self._ciclo.setdefault("acoes", []).append(("", "recriar_tabela", resultado))
        except ErroDiario:
            raise
        except Exception as e:  # noqa: BLE001 - os bloqueios de antes continuam valendo
            self._ciclo["falhas"]["admins"] = type(e).__name__

    # 5. decisão e ação
    def _passo_decisao(self) -> None:
        eventos = sorted(self._ciclo["_novos"], key=lambda e: -modelos.indice(e.gravidade))
        if eventos:
            # Solta antes o que venceu: o mesmo evento pode voltar no ciclo em que o prazo vence.
            try:
                self.executor.conciliar()
                self._avisar_soltos()
            except ErroDiario:
                raise
            except Exception as e:  # noqa: BLE001 - os eventos são tratados mesmo assim
                self._ciclo["falhas"]["decisao"] = type(e).__name__
        for evento in eventos:
            self._ciclo["eventos"].append(evento.id)
            try:
                self.tratar(evento)
            except ErroDiario:
                raise
            except Exception as e:  # noqa: BLE001 - um evento com defeito não impede os outros
                self._ciclo["falhas"]["decisao"] = type(e).__name__

    def _anteriores(self, evento) -> int:
        if "bloquear_ip" not in modelos.do_catalogo("detectores", evento.detector)["acoes"]:
            return 0
        try:
            alvo = modelos.montar_alvo(evento, "bloquear_ip")
        except modelos.ContratoInvalido:
            return 0
        return self.executor.anteriores("bloquear_ip", modelos.descongelar(alvo))

    def tratar(self, evento, respostas=None, primeira_vez: bool = True, item=None) -> list:
        """Evento -> decisão -> ações (seção 4 de docs/fase3.md). Devolve [(acao, resultado)] desta passada."""
        agora = self.amb.relogio()
        modo = self._ciclo.get("modo") or principal.modo_efetivo(self.amb)
        if primeira_vez:
            self.eventos.registrar("evento", depois=modelos.para_diario(evento))
        decisao = roteiros.decidir(evento, self.cfg, agora, respostas, self._anteriores(evento))
        self.eventos.registrar("decisao", depois=modelos.para_diario(decisao))
        if self._painel_ligado:
            self._anel.registrar(evento, decisao)
        tratadas = item["tratadas"] if item is not None else set()
        ativas = {(i["acao"].get("tipo"), _canonico(i["acao"].get("alvo"))) for i in self.executor.ativas()}
        resultados = []
        for acao in decisao.acoes:
            if acao.id in tratadas:
                continue
            if (acao.tipo, _canonico(acao.alvo)) in ativas:
                tratadas.add(acao.id)
                continue
            # A cada ação (seção 4): a evidência guardada e o teto por hora das ações anteriores contam.
            situacao = politica.montar_situacao(
                self.cfg, modo, agora, self._foto_atual(), self._base, self.memoria["vigia"],
                self.executor.feitas_na_hora(), self.executor.evidencias(), os.getpid(),
                liberados=self.executor.liberados())
            parecer = politica.avaliar(acao, situacao, decisao)
            if not parecer.permitida:
                self.executor.negar(acao, parecer)
                if parecer.regra == "teto_por_hora":
                    self._avisar_teto(acao, situacao)
                resultado = "negado"
            elif acao.tipo == "recriar_tabela":
                self._salvar_memoria()  # antes de recriar a tabela do firewall
                resultado = self.executor.reaplicar(evento.id)
            else:
                resultado = self.executor.aplicar(acao)
            tratadas.add(acao.id)
            resultados.append((acao, resultado))
            self._ciclo.setdefault("acoes", []).append((acao.id, acao.tipo, resultado))
        self._alertar(evento, decisao, resultados, primeira_vez, item)
        if primeira_vez:
            self._perguntar(evento, decisao, tratadas)
        return resultados

    def _avisar_teto(self, acao, situacao) -> None:
        """Avisa o dono, com urgência e no máximo uma vez por hora e por tipo, que o teto foi atingido.

        Não abre o disjuntor: quem controla muitos IPs desligaria o guardião inteiro só de estourar
        o teto de bloqueios. Os outros tipos de ação seguem protegendo.
        """
        agora = self.amb.relogio()
        avisados = self.memoria["laco"].get("tetos_avisados")
        if not isinstance(avisados, dict):
            avisados = {}
        anterior = tempo.ler(avisados.get(acao.tipo))
        if anterior is not None and timedelta(0) <= agora - anterior < timedelta(seconds=TETO_AVISO_S):
            return
        avisados[acao.tipo] = tempo.iso(agora)
        self.memoria["laco"]["tetos_avisados"] = avisados
        self._gravar = True
        self._avisar(mensagens.teto_atingido(acao.tipo, politica.teto_de(acao, situacao)), urgente=True)

    def _alertar(self, evento, decisao, resultados, primeira_vez, item) -> None:
        alerta = next((a for a in decisao.acoes if a.tipo == "alertar"), None)
        if alerta is not None:
            urgente = bool(alerta.parametros.get("urgente"))
            if primeira_vez:
                mandar = any(a.tipo == "alertar" and r == "feito" for a, r in resultados)
            else:
                subiu = modelos.indice(decisao.gravidade_final) > modelos.indice(item["gravidade"])
                novas = any(a.tipo != "alertar" for a, _r in resultados)
                mandar = subiu or novas
            if mandar:
                self._avisar(mensagens.texto(decisao.aviso, evento, decisao, resultados, self.cfg), urgente)
        for acao, resultado in resultados:
            if resultado == "falhou" and acao.tipo in vig.DE_REDE:
                self._avisar(mensagens.sem_bloqueio(acao), urgente=True)

    def _perguntar(self, evento, decisao, tratadas) -> None:
        pedidas = set()
        for pergunta_id, dado, alto in roteiros.perguntas_para(evento, self.cfg):
            if self.fila.pedir(evento.id, pergunta_id, dado, alto):
                pedidas.add(pergunta_id)
                self._ciclo["perguntas"] = self._ciclo.get("perguntas", 0) + 1
        if pedidas:
            self.aguardando[evento.id] = {"evento": evento, "respostas": {}, "pedidas": pedidas,
                                          "respondidas": set(), "tratadas": tratadas,
                                          "gravidade": decisao.gravidade_final, "desde": self.amb.relogio()}

    # 6. respostas do cérebro
    def _passo_cerebro(self) -> None:
        agora = self._ciclo["_agora"]
        for evento_id, pergunta_id, resposta in self.fila.prontas():
            item = self.aguardando.get(evento_id)
            if item is None:
                continue
            try:
                self._resposta(item, pergunta_id, resposta)
            except ErroDiario:
                raise
            except Exception as e:  # noqa: BLE001
                self.aguardando.pop(evento_id, None)
                self._ciclo["falhas"]["cerebro"] = type(e).__name__
        for evento_id, item in list(self.aguardando.items()):
            if tempo.idade(item["desde"], agora) > ESPERA_CEREBRO_S:
                del self.aguardando[evento_id]  # vale o que a regra já fez

    def _resposta(self, item, pergunta_id, resposta) -> None:
        evento = item["evento"]
        item["respondidas"].add(pergunta_id)
        if resposta is not None:
            item["respostas"][pergunta_id] = resposta
            for seguinte_id, dado, alto in roteiros.seguinte(evento, self.cfg, item["respostas"]):
                if seguinte_id in item["pedidas"]:
                    continue
                if self.fila.pedir(evento.id, seguinte_id, dado, alto):
                    item["pedidas"].add(seguinte_id)
                    self._ciclo["perguntas"] = self._ciclo.get("perguntas", 0) + 1
        if item["pedidas"] <= item["respondidas"]:
            self.aguardando.pop(evento.id, None)
            self.tratar(evento, dict(item["respostas"]), primeira_vez=False, item=item)

    def atender_cerebro(self) -> bool:
        """Atende UM pedido da fila; False se não havia pedido."""
        return fila_mod.atender(self.fila, self.cerebro)

    # 7. manutenção
    def _passo_manutencao(self) -> None:
        if "media" not in self._ciclo["cadencias"]:
            return
        self.executor.conciliar()
        self._avisar_soltos()
        if self._telegram_ligado:
            self.carteiro.reenviar()
        self._resumo_diario()

    def _avisar_soltos(self) -> None:
        for item in list(getattr(self.executor, "soltos_por_prazo", None) or ()):
            if not isinstance(item, dict):
                continue
            tentativa = item.get("tentativa", 1)
            desistiu = bool(item.get("desistiu"))
            resultado = item.get("resultado")
            # Tentativas 2 a 4 que falham não geram mensagem: o dono já sabe da primeira.
            if resultado in ("desfeito", "expirado") or tentativa == 1 or desistiu:
                self._avisar(mensagens.descongelado_por_prazo(item.get("id"), item.get("pid"), resultado,
                                                              tentativa, desistiu))

    def _resumo_diario(self) -> None:
        agora = self._ciclo["_agora"]
        local = agora + timedelta(hours=self.cfg["fuso_utc"])
        data = local.date().isoformat()
        if local.hour < self.cfg["vigia"]["hora_diaria"] or self.memoria["laco"].get("resumo_dia") == data:
            return
        from guardiao import checklist
        resultados = checklist.verificar(self._foto_atual(), self._base, self.cfg)
        self._checklist.salvar({"versao": VERSAO_ARQUIVOS, "quando": tempo.iso(agora),
                                "resultados": [r.para_dict() for r in resultados]})
        self.memoria["laco"]["resumo_dia"] = data
        self._gravar = True
        self._avisar(self._texto_resumo(resultados))

    def _resultados_guardados(self) -> list:
        dados, _ = self._checklist.carregar()
        saida = []
        for item in (dados.get("resultados") if isinstance(dados.get("resultados"), list) else []):
            try:
                saida.append(modelos.Resultado.de_dict(item))
            except Exception:  # noqa: BLE001
                continue
        return saida

    def _texto_resumo(self, resultados) -> str:
        agora = self.amb.relogio()
        eventos = [r.get("depois") for r in self.eventos.ultimos(LIDOS_RESUMO)
                   if r.get("registro") == "evento" and isinstance(r.get("depois"), dict)]
        acoes = self.amb.diario.ultimos(LIDOS_RESUMO)
        return relatorio.resumo_diario(self.amb, resultados, eventos, acoes, agora)

    # 8. memória
    def _passo_memoria(self) -> None:
        if self._gravar or tempo.idade(self._gravada_em, self._ciclo["_agora"]) >= GRAVAR_MEMORIA_S:
            self._salvar_memoria()

    # 9. painel
    def _medidas(self) -> dict:
        inicio = self._ciclo["_agora"]
        duracao = (self.amb.relogio() - inicio).total_seconds() * 1000
        rss = None
        try:
            for linha in self.amb.leitor.ler("/proc/self/status", 16384, seguir_link=True).decode(
                    "ascii", "replace").splitlines():
                if linha.startswith("VmRSS:"):
                    rss = int(linha.split()[1])
                    break
        except Exception:  # noqa: BLE001 - sem /proc: fica nulo
            rss = None
        tempos = os.times()
        return {"ciclo": {"numero": self._n, "inicio": tempo.iso(inicio), "duracao_ms": max(0, int(duracao)),
                          "cadencias": list(self._ciclo["cadencias"]), "falhas": dict(self._ciclo["falhas"])},
                "proprio": {"pid": os.getpid(), "rss_kb": rss, "cpu_s": round(tempos.user + tempos.system, 2)}}

    def _somar_series(self, agora) -> None:
        if self._ciclo["modo"] == "parado":
            return  # sem coleta neste ciclo: os eventos do retrato são os de antes
        novos = list(self._ciclo["_novos"])
        acoes = [a for a in self._ciclo["acoes"] if len(a) == 3]
        web = 0
        for fato in self.retrato.de("web_ip"):
            for campo in ("s4xx", "s5xx"):
                valor = fato.dados.get(campo)
                if isinstance(valor, int) and not isinstance(valor, bool) and valor > 0:
                    web += valor
        contas = {"ssh_falhas": len(self.retrato.de("ssh_falha")), "ssh_entradas": len(self.retrato.de("ssh_entrada")),
                  "web_erros": web, "eventos": len(novos),
                  "eventos_graves": sum(1 for e in novos if e.gravidade in ("alta", "critica")),
                  "acoes": sum(1 for a in acoes if a[2] in ("feito", "faria")),
                  "bloqueios": sum(1 for a in acoes if a[1] == "bloquear_ip" and a[2] == "feito"),
                  "perguntas_cerebro": int(self._ciclo.get("perguntas") or 0)}
        for nome, quantidade in contas.items():
            self._series.somar(nome, quantidade, agora)

    def _passo_painel(self) -> None:
        agora = self._ciclo["_agora"]
        self._somar_series(agora)
        if self._troca is None:
            self._painel_motivo = "a conta não existe"
            return
        self._painel_motivo = self._troca.conferir()
        if self._painel_motivo is not None:
            return
        self._pendencias.aberta(self.amb.relogio())  # a que venceu passa a encerrada
        self._encerrar_pendencias()
        medidas = self._medidas()
        agora = self.amb.relogio()
        self._sequencia += 1
        inst = instantaneo_mod.montar(self, sequencia=self._sequencia, partida_em=self._partida_em, anel=self._anel,
                                      series=self._series, pendencias=self._pendencias.para_instantaneo(agora),
                                      medidas=medidas, agora=agora)
        self._troca.publicar(contrato.ARQUIVO_INSTANTANEO, inst)
        if self._sequencia % LIMPAR_RESPOSTAS_CICLOS == 0:
            self._troca.limpar_respostas()

    def _guardar_series(self) -> None:
        self.memoria.setdefault("painel", {})["series"] = self._series.para_dict()

    # -- status, partida e produção -------------------------------------------------
    def status(self) -> dict:
        ativas = self.executor.ativas()
        bloqueios = sum(1 for i in ativas if i["acao"].get("tipo") in ("bloquear_ip", "bloquear_saida"))
        ultima = None
        for reg in reversed(self.amb.diario.ultimos(200)):
            acao = reg.get("acao")
            if reg.get("registro") in ("feito", "faria", "desfeito") and isinstance(acao, dict):
                try:
                    titulo = modelos.do_catalogo("acoes", acao.get("tipo"))["titulo"]
                except Exception:  # noqa: BLE001
                    titulo = "ação"
                ultima = f"{titulo} ({reg['registro']}, {reg.get('ts', '')})"
                break
        cerebro = False
        if self.cfg["ollama"]["ligado"]:
            try:
                cerebro = bool(self.cerebro.disponivel()[0])
            except Exception:  # noqa: BLE001
                cerebro = False
        idade = None
        fato = next(iter(self.retrato.de("backup")), None)
        if fato is not None and isinstance(fato.dados.get("idade_h"), (int, float)) \
                and not isinstance(fato.dados.get("idade_h"), bool):
            idade = int(fato.dados["idade_h"] * 3600)
        modo = self._modo_anterior or principal.modo_efetivo(self.amb)
        return {"modo": modo, "bloqueios": bloqueios, "ultima_acao": ultima, "cerebro": cerebro,
                "backup_idade_s": idade, "aguardando": len(self.aguardando), "ciclos": self._n}

    def partida(self) -> None:
        self.executor.conciliar()
        self._avisar_soltos()
        self._avisar(mensagens.inicio(guardiao.__version__, principal.modo_efetivo(self.amb)))
        recado = getattr(self.amb, "aviso_de_partida", None)
        if isinstance(recado, str) and recado:
            self.amb.aviso_de_partida = None
            self._avisar(higiene.limpar(recado, 400), urgente=True)
        if self._painel_ligado:
            self._partida_do_painel()

    def _partida_do_painel(self) -> None:
        """Esvazia a fila, carrega o anel com o diário e publica o config (docs/painel.md, seção 5)."""
        try:
            if self._troca is None or self._troca.conferir() is not None:
                return
            self._troca.esvaziar_fila()
            self._anel.carregar_do_diario(self.eventos.ultimos(LIDOS_ANEL))
            cfg = modelos.descongelar(self.cfg)
            from guardiao import comandos
            self._troca.publicar(contrato.ARQUIVO_CONFIG, {"config": cfg, "config_sha": comandos.sha_do_config(cfg)})
        except Exception:  # noqa: BLE001 - o painel nunca impede o vigia de partir
            pass

    def _laco_cerebro(self, parar, fim=None) -> None:
        """A thread do cérebro. `fim` é marcado quando ESTE laço termina (a recarga do config cria outro)."""
        while not parar.is_set() and not (fim is not None and fim.is_set()):
            try:
                atendeu = self.atender_cerebro()
            except Exception:  # noqa: BLE001 - a thread do cérebro nunca morre por um pedido
                atendeu = False
            if not atendeu and self.fila.tamanho() == 0:
                try:
                    atendeu = self.atender_explicacao()
                except Exception:  # noqa: BLE001 - idem para as explicações
                    atendeu = False
            if not atendeu:
                parar.wait(1)

    def _esperar_trava(self, parar):
        """A trava presa, ou None. Espera até ESPERA_TRAVA_S (um comando da linha de comando pode
        estar com ela por alguns segundos); conta por tentativas, sem ler o relógio."""
        tentativas = int(ESPERA_TRAVA_S / PAUSA_TRAVA_S)
        for n in range(tentativas):
            trava = Trava(self.amb.pasta_dados)
            try:
                trava.__enter__()
                return trava
            except OutraExecucao:
                pass
            if parar.is_set():
                return None
            self.amb.dormir(PAUSA_TRAVA_S)
        return None

    def rodar(self, parar) -> int:
        trava = self._esperar_trava(parar)
        if trava is None:
            return 3
        try:
            try:
                self.partida()
            except Exception:  # noqa: BLE001 - sem aviso de início o vigia ainda roda
                pass
            sistema.notificar_systemd("READY=1")
            fim = threading.Event()
            threading.Thread(target=self._laco_cerebro, args=(parar, fim), daemon=True,
                             name="guardiao-cerebro").start()
            codigo, seguidas = 0, 0
            while not parar.is_set():
                inicio = self.amb.relogio()
                try:
                    falhou = "coleta" in self.ciclo()["falhas"]
                except Exception:  # noqa: BLE001
                    falhou = True
                seguidas = seguidas + 1 if falhou else 0
                sistema.notificar_systemd("WATCHDOG=1")
                if self._recarregar:
                    codigo = contrato.RECARREGAR
                    self._guardar_series()
                    break
                if seguidas >= FALHAS_PARA_SAIR:
                    codigo = 1
                    break
                resta = self.cfg["vigia"]["rapida_s"] - tempo.idade(inicio, self.amb.relogio())
                if resta > 0 and not parar.is_set():
                    self.amb.dormir(resta)
            fim.set()  # antes de responder: a thread do cérebro deste laço não pega mais nada
            self._expirar_explicacoes()
            try:
                self.encerrar()
            except Exception:  # noqa: BLE001
                pass
            return codigo
        finally:
            if "fim" in locals():
                fim.set()  # a thread do cérebro deste laço para de pegar trabalho
            trava.__exit__(None, None, None)


__all__ = ["Guardiao", "ESPERA_CEREBRO_S", "PASSOS"]
