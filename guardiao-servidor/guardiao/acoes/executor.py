"""O executor: aplica uma ação já aprovada pela política, desfaz pelo id, concilia e reaplica.

Não decide nada: quem decide é a política. Aqui só se chama a função certa do `ACOES` juntado,
se conta falha seguida (duas seguidas de ações que alteram o servidor abrem o disjuntor) e se
lê do diário o que está valendo. Falha causada pelo alvo (motivo marcado por `motivos.marcar`:
arquivo que sumiu ou tem hard link, processo que já terminou...) não conta nem zera a contagem,
porque o invasor provoca essas falhas quando quer e, se contassem, desligaria o guardião.
"""
from __future__ import annotations

from datetime import timedelta

from guardiao import modelos, principal, tempo
from guardiao.acoes import arquivos, evidencias, firewall, motivos, processos
from guardiao.acoes import vigentes as vig
from guardiao.estado import ErroDiario

LIDOS_DO_DIARIO = 20000
LIBERADOS_DIAS = 30  # com 5000, sob ataque, os bloqueios de 7 dias sumiam em dois dias
FALHAS_PARA_DISJUNTOR = 2
HORA_S = 3600
TENTATIVAS_DE_SOLTAR = 5  # SIGCONT que falha no prazo vencido: tenta de novo até 5 vezes
FALHAS_AO_SOLTAR = ("falhou", "incerto", "divergente")


def registrar_alerta(amb, acao) -> str:
    """Só registra: quem monta e manda a mensagem é o laço principal."""
    amb.diario.registrar("intencao", acao=acao.para_dict())
    resultado = "faria" if principal.modo_efetivo(amb) == "parado" else "feito"
    amb.diario.registrar(resultado, acao=acao.para_dict())
    return resultado


def juntar() -> dict:
    """O dicionário único tipo -> (executar, desfazer | None), de uma lista fechada de módulos."""
    juntas: dict = {}
    for modulo in (firewall, processos, arquivos, evidencias):
        juntas.update(modulo.ACOES)
    juntas["alertar"] = (registrar_alerta, None)
    return juntas


def _altera_servidor(tipo: str) -> bool:
    try:
        return bool(modelos.do_catalogo("acoes", tipo).get("altera_servidor", True))
    except modelos.ContratoInvalido:  # tipo fora do catálogo: na dúvida, conta
        return True


def acao_do_diario(dados) -> modelos.Acao:
    """Acao de um registro do diário. Congelamento gravado antes de ter prazo ganha o prazo padrão do catálogo."""
    if isinstance(dados, dict) and dados.get("tipo") == "congelar_processo" \
            and isinstance(dados.get("parametros"), dict) and "duracao" not in dados["parametros"]:
        padrao = modelos.do_catalogo("acoes", "congelar_processo")["prazo_padrao"]
        dados = dict(dados, parametros=dict(dados["parametros"], duracao=padrao))
    return modelos.Acao.de_dict(dados)


class Executor:
    """Aplica ações aprovadas pelas funções de `acoes` (padrão: `juntar()`)."""

    def __init__(self, amb, acoes=None):
        self.amb = amb
        self.acoes = dict(acoes) if acoes is not None else juntar()
        self._cabeca_lida = None
        self._lidos = []
        self.soltos_por_prazo: list = []  # congelamentos que o prazo soltou no último conciliar

    # -- leitura --------------------------------------------------------------------
    def _registros(self) -> list:
        """Os últimos registros do diário; só relê quando a cabeça do diário mudou."""
        cabeca = self.amb.diario.cabeca()
        if cabeca != self._cabeca_lida:
            self._lidos = self.amb.diario.ultimos(LIDOS_DO_DIARIO)
            self._cabeca_lida = cabeca
        return list(self._lidos)

    def _registrar(self, registro: str, acao, motivo: str = "") -> str:
        self.amb.diario.registrar(registro, acao=acao.para_dict(), motivo=motivo)
        return registro

    def _disjuntor(self, motivo: str) -> None:
        """Abre o disjuntor; se nem o diário grava, abre direto no estado (nunca em silêncio)."""
        try:
            principal.acionar_disjuntor(self.amb, motivo)
        except ErroDiario:
            est, _ = self.amb.estado()
            est["disjuntor"] = {"aberto": True, "desde": tempo.iso(self.amb.relogio()), "motivo": motivo[:200]}
            self.amb.armazem.salvar(est)

    def _falha_do_alvo(self, acao) -> bool:
        """True se o último registro do diário é 'falhou' desta ação com motivo marcado como do alvo."""
        try:
            ultimo = self.amb.diario.ultimos(1)[-1]
            return ultimo.get("registro") == "falhou" and isinstance(ultimo.get("acao"), dict) \
                and ultimo["acao"].get("id") == acao.id and motivos.do_alvo(ultimo.get("motivo"))
        except Exception:  # noqa: BLE001 - na dúvida, a falha conta
            return False

    def _contar(self, acao, resultado: str) -> None:
        if not _altera_servidor(acao.tipo) or resultado not in ("feito", "falhou"):
            return
        if resultado == "falhou" and self._falha_do_alvo(acao):
            return  # provocada pelo alvo: nem soma nem zera
        est, _ = self.amb.estado()
        sec = est.get("executor") if isinstance(est.get("executor"), dict) else {}
        anterior = sec.get("falhas_seguidas") if isinstance(sec.get("falhas_seguidas"), int) else 0
        falhas = anterior + 1 if resultado == "falhou" else 0
        if falhas == anterior:
            return
        est["executor"] = dict(sec, falhas_seguidas=falhas)
        self.amb.armazem.salvar(est)
        if falhas >= FALHAS_PARA_DISJUNTOR:
            self._disjuntor(f"{FALHAS_PARA_DISJUNTOR} falhas seguidas ({acao.tipo})")

    def _chamar(self, funcao, acao, **extras) -> str:
        """Chama a função; ErroDiario abre o disjuntor; outra exceção vira 'falhou' com o nome da classe."""
        try:
            return funcao(self.amb, acao, **extras)
        except ErroDiario:
            self._disjuntor("diário não grava")
            return "falhou"
        except Exception as e:  # noqa: BLE001 - a mensagem pode ter texto de terceiros: só a classe
            try:
                return self._registrar("falhou", acao, type(e).__name__)
            except ErroDiario:
                self._disjuntor("diário não grava")
                return "falhou"

    # -- operações ------------------------------------------------------------------
    def aplicar(self, acao) -> str:
        par = self.acoes.get(acao.tipo)
        if par is None:
            try:
                return self._registrar("falhou", acao, "tipo sem executor")
            except ErroDiario:
                self._disjuntor("diário não grava")
                return "falhou"
        resultado = self._chamar(par[0], acao)
        self._contar(acao, resultado)
        return resultado

    def negar(self, acao, parecer) -> None:
        self._registrar("negado", acao, parecer.regra)

    def desfazer(self, id_acao: str, em_qualquer_modo: bool = False) -> str:
        """Desfaz a ação vigente pelo id. `em_qualquer_modo=True` só quando o dono pediu."""
        item = next((i for i in self.ativas() if i["acao"].get("id") == id_acao), None)
        if item is None:
            self.amb.diario.registrar("falhou", motivo="ação não está valendo")
            return "falhou"
        acao = acao_do_diario(item["acao"])
        par = self.acoes.get(acao.tipo)
        if par is None or par[1] is None:
            return self._registrar("falhou", acao, "não tem volta")
        if em_qualquer_modo:
            return self._chamar(par[1], acao, em_qualquer_modo=True)
        return self._chamar(par[1], acao)

    def conciliar(self) -> list:
        """Grava 'expirado' para o que venceu e ainda consta como feito (o kernel já tirou).

        Congelamento vencido é diferente: o kernel não solta sozinho. Manda o processo continuar
        (desfazer, em qualquer modo) e anota em `soltos_por_prazo`. Se o SIGCONT falhou antes
        (último registro falhou/incerto/divergente depois de um ATIVO), tenta de novo a cada
        conciliar, até TENTATIVAS_DE_SOLTAR vezes. Tudo contado do diário.
        """
        self.soltos_por_prazo = []
        agora = self.amb.relogio()
        ultimo: dict = {}
        acoes: dict = {}
        primeiro: dict = {}
        falhas: dict = {}  # registros seguidos não ATIVOS desde o último ATIVO
        for reg in self._registros():
            acao = reg.get("acao")
            if reg.get("registro") not in vig.RESULTADOS or not isinstance(acao, dict) \
                    or not isinstance(acao.get("id"), str) or acao.get("tipo") in vig.NUNCA_VIGENTES:
                continue
            ident = acao["id"]
            ultimo[ident], acoes[ident] = reg["registro"], acao
            if reg["registro"] in vig.ATIVOS:
                primeiro.setdefault(ident, tempo.ler(reg.get("ts")))
                falhas[ident] = 0
            elif ident in falhas:
                falhas[ident] += 1
        vencidas = []
        for ident, registro in ultimo.items():
            if primeiro.get(ident) is None:
                continue
            repetir = registro in FALHAS_AO_SOLTAR and acoes[ident].get("tipo") == "congelar_processo" \
                and ident in falhas
            if registro not in vig.ATIVOS and not repetir:
                continue
            if repetir and falhas[ident] >= TENTATIVAS_DE_SOLTAR:
                continue  # já desistiu antes
            try:
                prazo = vig.prazo_s(acoes[ident])
            except ValueError:
                continue
            if prazo is not None and tempo.restante(primeiro[ident], prazo, agora) <= 0:
                if acoes[ident].get("tipo") == "congelar_processo":
                    self._soltar_congelado(acoes[ident], falhas[ident] + 1 if repetir else 1)
                else:
                    self.amb.diario.registrar("expirado", acao=acoes[ident], motivo="prazo vencido")
                vencidas.append(ident)
        return vencidas

    def _soltar_congelado(self, dados: dict, tentativa: int = 1) -> None:
        """SIGCONT no congelamento vencido; se o processo já não existe, só grava 'expirado'."""
        alvo = dados.get("alvo") if isinstance(dados.get("alvo"), dict) else {}
        pid = alvo.get("pid")
        par = self.acoes.get("congelar_processo")
        try:
            acao = acao_do_diario(dados)
        except Exception:  # noqa: BLE001 - registro estragado: não fica vigente para sempre
            acao = None
        sumiu = acao is None or processos.estado_do_processo(self.amb, alvo.get("pid"), alvo.get("inicio")) \
            == processos.SUMIU
        if sumiu or par is None or par[1] is None:
            self.amb.diario.registrar("expirado", acao=dados, motivo="processo já não existe")
            resultado = "expirado"
        else:
            resultado = self._chamar(par[1], acao, em_qualquer_modo=True)
            if resultado not in vig.RESULTADOS or resultado in vig.ATIVOS:
                # 'faria' ou algo inesperado: não deixa a ação vigente para sempre
                self.amb.diario.registrar("expirado", acao=dados, motivo="prazo vencido")
        desistiu = resultado in FALHAS_AO_SOLTAR and tentativa >= TENTATIVAS_DE_SOLTAR
        self.soltos_por_prazo.append({"id": dados.get("id"), "pid": pid, "resultado": resultado,
                                      "tentativa": tentativa, "desistiu": desistiu})

    def reaplicar(self, evento_id: str) -> str:
        """Recria a tabela com o tempo restante e marca cada ação de rede vigente como 'reaplicado'."""
        acao = modelos.nova_acao("recriar_tabela", {}, {}, evento_id, "regra", tempo.iso(self.amb.relogio()))
        resultado = self.aplicar(acao)
        if resultado == "feito":
            for item in vig.de_rede(self.ativas()):
                self.amb.diario.registrar("reaplicado", acao=item["acao"], depois={"restam_s": item["restam_s"]})
        return resultado

    def ativas(self) -> list:
        return vig.vigentes(self._registros(), self.amb.relogio())

    def _feitos_desde(self, segundos: int):
        limite = self.amb.relogio() - timedelta(seconds=segundos)
        for reg in self._registros():
            ts = tempo.ler(reg.get("ts"))
            if reg.get("registro") == "feito" and isinstance(reg.get("acao"), dict) and ts is not None \
                    and ts >= limite:
                yield reg["acao"]

    def feitas_na_hora(self) -> dict:
        contagem: dict = {}
        for acao in self._feitos_desde(HORA_S):
            contagem[acao.get("tipo")] = contagem.get(acao.get("tipo"), 0) + 1
        return contagem

    def anteriores(self, tipo: str, alvo, dias: int = 30) -> int:
        return sum(1 for a in self._feitos_desde(dias * 86400) if a.get("tipo") == tipo and a.get("alvo") == alvo)

    def evidencias(self) -> frozenset:
        achados = set()
        for reg in self._registros():
            acao = reg.get("acao")
            if reg.get("registro") == "feito" and isinstance(acao, dict) and acao.get("tipo") == "coletar_evidencias" \
                    and isinstance(acao.get("alvo"), dict):
                alvo = acao["alvo"]
                achados.add((alvo.get("pid"), alvo.get("inicio"), alvo.get("boot_id")))
        return frozenset(achados)


    def liberados(self) -> frozenset:
        """(pid, inicio, boot_id) de congelamentos cujo último registro é desfeito ou expirado (30 dias)."""
        limite = self.amb.relogio() - timedelta(days=LIBERADOS_DIAS)
        ultimo: dict = {}
        for reg in self._registros():
            acao = reg.get("acao")
            if reg.get("registro") not in vig.RESULTADOS or not isinstance(acao, dict) \
                    or acao.get("tipo") != "congelar_processo" or not isinstance(acao.get("id"), str):
                continue
            ultimo[acao["id"]] = (reg["registro"], tempo.ler(reg.get("ts")), acao.get("alvo"))
        achados = set()
        for registro, ts, alvo in ultimo.values():
            if registro in ("desfeito", "expirado") and ts is not None and ts >= limite and isinstance(alvo, dict):
                achados.add((alvo.get("pid"), alvo.get("inicio"), alvo.get("boot_id")))
        return frozenset(achados)


__all__ = ["Executor", "acao_do_diario", "juntar", "registrar_alerta"]
