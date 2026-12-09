"""O laço principal do guardião: comandos, modo, coleta, vigia, decisão, cérebro, manutenção e memória.

A ordem de `ciclo()` é a da seção 3 de docs/fase3.md; o caminho do evento à ação é o da seção 4.
Cada passo roda dentro de um `try` próprio: um defeito num passo vira só o nome da classe em
`falhas` e o ciclo segue. Texto hostil (`Evento.hostil`, o dado das perguntas) só existe em RAM.
"""

from __future__ import annotations

import json
import os
import threading
from datetime import timedelta

import guardiao
from guardiao import fotografia, modelos, politica, principal, roteiros, sistema, tempo
from guardiao import vigia as vigia_pkg
from guardiao.acoes import vigentes as vig
from guardiao.acoes.executor import Executor
from guardiao.alertas import mensagens, relatorio, telegram
from guardiao.cerebro import fila as fila_mod
from guardiao.estado import Armazem, Diario, ErroDiario, OutraExecucao, Trava
from guardiao.vigia import correlacao, linha_de_base

ESPERA_CEREBRO_S = 900
GRAVAR_MEMORIA_S = 60
CONFLITO_S = 3600
FALHAS_PARA_SAIR = 5
ESPERA_TRAVA_S = 60
PAUSA_TRAVA_S = 0.5
FOLGA_CADENCIA_S = 0.5
CADENCIAS = (("rapida", "rapida_s"), ("media", "media_s"), ("lenta", "lenta_s"))
PASSOS = ("comandos", "modo", "coleta", "vigia", "decisao", "cerebro", "manutencao", "memoria")
VERSAO_ARQUIVOS = 1
LIDOS_RESUMO = 2000
BOOT_DESCONHECIDO = "desconhecido"
JANELA_RESUMO_S = 86400
TETO_AVISO_S = 3600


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

    def __init__(self, amb, cerebro=None, atender=None):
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
            itens.append((pedido.get("origem") or "cli", pedido))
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
        atender = self._atender
        if atender is None:
            from guardiao import comandos
            atender = comandos.atender
        texto = atender(self.amb, self.executor, pedido.get("comando"), dict(pedido.get("argumentos") or {}),
                        origem, self._foto_atual(), self.memoria)
        if pedido.get("comando") == "registrar_avaliacao":
            esquecer = getattr(self.cerebro, "esquecer", None)
            if callable(esquecer):
                esquecer()  # o laço passa a enxergar a aprovação nova já
        if isinstance(texto, str) and texto:
            self._avisar(texto)
        return True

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

    def _laco_cerebro(self, parar) -> None:
        while not parar.is_set():
            try:
                atendeu = self.atender_cerebro()
            except Exception:  # noqa: BLE001 - a thread do cérebro nunca morre por um pedido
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
            threading.Thread(target=self._laco_cerebro, args=(parar,), daemon=True, name="guardiao-cerebro").start()
            codigo, seguidas = 0, 0
            while not parar.is_set():
                inicio = self.amb.relogio()
                try:
                    falhou = "coleta" in self.ciclo()["falhas"]
                except Exception:  # noqa: BLE001
                    falhou = True
                seguidas = seguidas + 1 if falhou else 0
                sistema.notificar_systemd("WATCHDOG=1")
                if seguidas >= FALHAS_PARA_SAIR:
                    codigo = 1
                    break
                resta = self.cfg["vigia"]["rapida_s"] - tempo.idade(inicio, self.amb.relogio())
                if resta > 0 and not parar.is_set():
                    self.amb.dormir(resta)
            try:
                self.encerrar()
            except Exception:  # noqa: BLE001
                pass
            return codigo
        finally:
            trava.__exit__(None, None, None)


__all__ = ["Guardiao", "ESPERA_CEREBRO_S", "PASSOS"]
