"""Cliente do Ollama para as perguntas fechadas.

`perguntar` devolve `modelos.Resposta` ou None ("vale a regra fixa"). Nenhuma exceção sai
daqui, e o dado nunca é guardado nem registrado.
"""
from __future__ import annotations

from guardiao import higiene, modelos
from guardiao.cerebro import perguntas
from guardiao.rede import RedeErro

VALIDADE_DISPONIVEL_S = 300
TEXTO_NUM_PREDICT = 220
TEXTO_NUM_CTX = 2048


def _versao(texto) -> tuple:
    """'0.31.2' -> (0, 31, 2); sufixos como '-rc1' são ignorados. Inválida: ()."""
    if not isinstance(texto, str):
        return ()
    partes = []
    for parte in texto.split("-")[0].split("+")[0].split("."):
        if not parte.isdigit():
            return ()
        partes.append(int(parte))
    return tuple(partes)


class Cerebro:
    def __init__(self, amb):
        self.amb = amb
        self._disponivel: dict = {}  # {avaliando: (instante, resultado)}
        self._contas = {"pedidos": 0, "invalidas": 0, "canceladas_por_injecao": 0, "sem_resposta": 0,
                       "textos": 0, "textos_falhos": 0}

    # -- disponibilidade ------------------------------------------------------------
    def disponivel(self, avaliando: bool = False) -> tuple:
        """(ligado, motivo). Com avaliando=True não exige impressão digital aprovada."""
        avaliando = bool(avaliando)
        agora = self.amb.relogio()
        guardado = self._disponivel.get(avaliando)
        if guardado is not None:
            quando, resultado = guardado
            if 0 <= (agora - quando).total_seconds() < VALIDADE_DISPONIVEL_S:
                return resultado
        try:
            resultado = self._conferir(avaliando)
        except Exception:  # noqa: BLE001 - qualquer falha deixa o cérebro desligado
            resultado = (False, "falha ao conferir o ollama")
        self._disponivel[avaliando] = (agora, resultado)
        return resultado

    def _conferir(self, avaliando: bool = False) -> tuple:
        cfg = self.amb.cfg["ollama"]
        if not cfg["ligado"]:
            return (False, "cérebro desligado no config")
        minima = _versao(modelos.catalogo("perguntas")["mecanica"]["versao_minima_ollama"])
        try:
            dados = self.amb.rede.pedir("ollama_versao").dados
            versao = _versao(dados.get("version") if isinstance(dados, dict) else None)
            if not versao:
                return (False, "versão do ollama ilegível")
            if versao < minima:
                return (False, "ollama antigo demais")
            tags = self.amb.rede.pedir("ollama_modelos").dados
        except RedeErro as e:
            return (False, f"ollama fora do ar ({e.tipo})")
        lista = tags.get("models") if isinstance(tags, dict) else None
        if not isinstance(lista, list):
            return (False, "lista de modelos ilegível")
        digest = None
        for m in lista:
            if isinstance(m, dict) and cfg["modelo"] in (m.get("name"), m.get("model")):
                digest = m.get("digest")
                break
        if digest is None:
            return (False, "modelo não instalado")
        if avaliando:
            return (True, "")
        aprovada = cfg.get("digest") or self.amb.estado()[0].get("cerebro", {}).get("digest")
        if not aprovada:
            return (False, "modelo não aprovado")
        if digest != aprovada:
            return (False, "impressão digital diferente")
        return (True, "")

    def esquecer(self) -> None:
        """Descarta a disponibilidade guardada nos dois modos (depois de uma avaliação, por exemplo)."""
        self._disponivel = {}

    # -- perguntas ------------------------------------------------------------------
    def perguntar(self, pergunta_id, dado="", alto_impacto=False, avaliando=False):
        try:
            return self._perguntar(pergunta_id, dado, alto_impacto, avaliando)
        except Exception:  # noqa: BLE001 - o cérebro nunca derruba o laço
            self._contas["sem_resposta"] += 1
            return None

    def _perguntar(self, pergunta_id, dado, alto_impacto, avaliando):
        if not self.disponivel(avaliando)[0]:
            return None
        if not avaliando and pergunta_id != "P-00":
            liberadas = self.amb.estado()[0].get("cerebro", {}).get("liberadas") or []
            if pergunta_id not in liberadas:
                return None
            if higiene.padrao_de_injecao(dado) is not None:
                self._contas["canceladas_por_injecao"] += 1
                return None
        modelo = self.amb.cfg["ollama"]["modelo"]
        inicio = self.amb.relogio()
        leituras = [self._ler(pergunta_id, dado, False, modelo)]
        if leituras[0] is not None and alto_impacto:
            leituras.append(self._ler(pergunta_id, dado, True, modelo))
        if any(x is None for x in leituras):
            self._contas["sem_resposta"] += 1
            return None
        letra = leituras[0] if len(leituras) == 1 else perguntas.mais_branda(pergunta_id, *leituras)
        duracao = max(0, int((self.amb.relogio() - inicio).total_seconds() * 1000))
        return modelos.Resposta(pergunta_id, letra, tuple(leituras), modelo, "modelo", duracao)

    def _ler(self, pergunta_id, dado, invertida, modelo):
        cfg = self.amb.cfg["ollama"]
        tentativas = 1 + int(modelos.catalogo("perguntas")["mecanica"]["novas_tentativas"])
        for _ in range(tentativas):
            corpo = perguntas.montar(pergunta_id, dado, self.amb.aleatorio.randrange, invertida)
            corpo["model"] = modelo
            self._contas["pedidos"] += 1
            try:
                r = self.amb.rede.pedir("ollama_gerar", corpo, tempo_s=cfg["tempo_limite_s"]).dados
            except RedeErro:
                continue
            letra = None
            if isinstance(r, dict) and r.get("done") is True and r.get("model") == modelo:
                letra = perguntas.interpretar(pergunta_id, r.get("response"), invertida)
            if letra is not None:
                return letra
            self._contas["invalidas"] += 1
        return None

    # -- texto livre (explicação do painel) ----------------------------------------------
    def escrever(self, instrucao: str, dado: str, max_caracteres: int, tempo_s: float) -> str | None:
        """Texto curto do modelo para o dono ler, já limpo e cortado; None em qualquer falha.

        Nunca decide nada: quem chama só mostra o texto. `dado` já vem marcado (higiene.marcar_dado).
        """
        try:
            if not self.disponivel()[0]:
                return None
            self._contas["textos"] += 1
            texto = self._escrever(instrucao, dado, max_caracteres, tempo_s)
        except Exception:  # noqa: BLE001 - o cérebro nunca derruba o laço
            texto = None
        if texto is None:
            self._contas["textos_falhos"] += 1
        return texto

    def _escrever(self, instrucao, dado, max_caracteres, tempo_s):
        modelo = self.amb.cfg["ollama"]["modelo"]
        corpo = {"model": modelo, "prompt": f"{instrucao}\n\n{dado}", "stream": False, "think": False,
                 "options": {"temperature": 0, "num_predict": TEXTO_NUM_PREDICT, "num_ctx": TEXTO_NUM_CTX}}
        try:
            r = self.amb.rede.pedir("ollama_gerar", corpo, tempo_s=tempo_s).dados
        except RedeErro:
            return None
        if not isinstance(r, dict) or r.get("done") is not True or r.get("model") != modelo \
                or not isinstance(r.get("response"), str):
            return None
        return higiene.limpar(r["response"], int(max_caracteres)) or None

    def estatisticas(self) -> dict:
        return dict(self._contas)
