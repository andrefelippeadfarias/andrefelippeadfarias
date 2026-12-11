"""As rotas do painel como código puro (docs/painel.md, seções 6 e 12).

Recebe o pedido já interpretado pelo servidor HTTP e devolve a resposta em dicionário.
Sem rede e sem relógio próprio: o relógio, a fonte e as sessões chegam por parâmetro.
Nenhuma exceção escapa de `Api.tratar`: qualquer falha vira 500 sem detalhe.
"""

from __future__ import annotations

import hmac
import json
import math
import re
import threading
from dataclasses import dataclass, field

from guardiao import higiene, modelos
from guardiao.painel import contrato, conversa, formulario
from guardiao.painel.autenticacao import conferir_senha
from guardiao.painel.troca import ErroDeTroca

MAX_IDS_SESSAO = 50
MAX_SENHA = 256
PRAZO_EXPLICACAO_S = 150
MAX_PULSO = 60
TENTATIVA_DE_TRAVA = 5
_E_ACAO = re.compile(r"ac-[0-9a-f]{12}")
_E_CONVERSA = re.compile(r"/api/conversa/([0-9a-f]{32})")
_E_HOST_LOCAL = re.compile(r"(?:127\.0\.0\.1|localhost)(?::[0-9]{1,5})?")
_ESTADOS_FINAIS = ("atendido", "recusado", "expirado")

# rota -> (método, exige sessão, renova o prazo)
ROTAS = {
    "/api/sessao": ("GET", False, False),
    "/api/entrar": ("POST", False, False),
    "/api/sair": ("POST", True, True),
    "/api/presente": ("POST", True, True),
    "/api/pulso": ("GET", True, False),
    "/api/instantaneo": ("GET", True, False),
    "/api/vitais": ("GET", True, False),
    "/api/catalogo": ("GET", True, True),
    "/api/comando": ("POST", True, True),
    "/api/config/conferir": ("POST", True, True),
    "/api/config/aplicar": ("POST", True, True),
    "/api/conversa": ("POST", True, True),
}
ROTA_CONVERSA_ID = ("GET", True, False)

# comando -> (título para o dono, nomes e formas dos argumentos)
TITULOS_DOS_COMANDOS = {
    "config_aplicar": ("Aplicar a configuração nova", {"config": "config", "base_sha": "sha"}),
    "aprovar_base": ("Aprovar a linha de base proposta", {}),
    "parar": ("Parar o Guardião", {}),
    "modo": ("Mudar o modo", {"modo": "modo"}),
    "soltar_tudo": ("Soltar tudo o que está em vigor", {}),
    "isolar": ("Isolar o servidor por alguns minutos", {"minutos": "minutos"}),
    "desbloquear": ("Desbloquear um IP", {"ip": "ip"}),
    "desfazer": ("Desfazer uma ação", {"id": "acao"}),
    "retomar": ("Retomar o Guardião", {}),
    "encerrar": ("Encerrar um processo congelado", {"id": "acao"}),
    "testar_alerta": ("Testar o alerta", {}),
    "propor_base": ("Propor uma linha de base nova", {}),
    "rodar_checklist": ("Rodar o checklist agora", {}),
    "cancelar_pendencia": ("Cancelar o pedido que aguarda confirmação", {}),
}

_MENSAGENS = {
    "pedido_invalido": "O pedido veio num formato que o painel não entende.",
    "sem_sessao": "Entre com a senha do painel.",
    "csrf": "Pedido sem a marca da sessão. Recarregue a página.",
    "origem": "Pedido de outro endereço. Recarregue a página.",
    "comando_interno": "Esse pedido não pode ser feito pela tela.",
    "nao_encontrado": "Não achei o que foi pedido.",
    "metodo": "Método não aceito nesta rota.",
    "host": "Endereço do painel fora da lista. Use localhost, 127.0.0.1 ou um nome de painel.nomes.",
    "devagar": "Pedidos demais. Espere um pouco.",
    "sem_instantaneo": "O Guardião ainda não publicou nada.",
    "senha_nao_definida": "A senha do painel ainda não foi definida. Rode: sudo guardiao painel-senha",
    "senha_errada": "Senha errada.",
    "entrada_travada": "Espere um pouco antes de tentar de novo.",
    "config_mudou": "A configuração mudou enquanto você editava. Confira de novo.",
    "erro_interno": "Algo deu errado no painel. Tente de novo.",
}


@dataclass
class Pedido:
    """Um pedido HTTP já interpretado."""

    metodo: str
    caminho: str
    consulta: dict = field(default_factory=dict)
    cabecalhos: dict = field(default_factory=dict)
    corpo: bytes = b""
    cookie: str | None = None


@dataclass
class Resposta:
    """A resposta de uma rota: código, dados e o que vai nos cabeçalhos."""

    status: int
    dados: dict
    cookie: str | None = None
    etag: str | None = None
    nao_mudou: bool = False


class _Recusa(Exception):
    """Erro de rota já pronto para o dono."""

    def __init__(self, status: int, erro: str, mensagem: str | None = None, **extras):
        super().__init__(erro)
        self.resposta = _erro(status, erro, mensagem, **extras)


def _erro(status: int, erro: str, mensagem: str | None = None, **extras) -> Resposta:
    dados = {"erro": erro, "mensagem": mensagem or _MENSAGENS.get(erro, "")}
    dados.update(extras)
    return Resposta(status, dados)


def _recusar_constante(_nome):
    raise ValueError("constante não finita")


def _float_finito(texto: str) -> float:
    numero = float(texto)
    if not math.isfinite(numero):
        raise ValueError("número não finito")
    return numero


def _json_objeto(corpo: bytes) -> dict:
    """O corpo como objeto JSON; senão, 400. Recusa Infinity, NaN, 1e400 e aninhamento absurdo."""
    try:
        dados = json.loads(corpo.decode("utf-8"), parse_constant=_recusar_constante, parse_float=_float_finito)
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise _Recusa(400, "pedido_invalido") from None
    if not isinstance(dados, dict):
        raise _Recusa(400, "pedido_invalido")
    return dados


def _e_int(valor) -> bool:
    return isinstance(valor, int) and not isinstance(valor, bool)


def argumentos_validos(comando: str, argumentos) -> bool:
    """A forma dos argumentos de cada comando (seção 5)."""
    if not isinstance(argumentos, dict):
        return False
    if comando == "modo":
        return set(argumentos) == {"modo"} and argumentos["modo"] in ("observar", "proteger")
    if comando == "desbloquear":
        ip = argumentos.get("ip")
        return set(argumentos) == {"ip"} and isinstance(ip, str) and 0 < len(ip) <= 45 \
            and higiene.ip_canonico(ip) is not None
    if comando == "isolar":
        minutos = argumentos.get("minutos")
        return set(argumentos) == {"minutos"} and _e_int(minutos) and 1 <= minutos <= 60
    if comando in ("desfazer", "encerrar"):
        id_ = argumentos.get("id")
        return set(argumentos) == {"id"} and isinstance(id_, str) and _E_ACAO.fullmatch(id_) is not None
    return argumentos == {}


def _mensagem_limpa(mensagem: str) -> bool:
    """Sem caracteres de controle (fora quebra de linha e tabulação) e sem substitutos soltos."""
    try:
        mensagem.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return not any((ord(c) < 0x20 and c not in "\n\t") or c == "\x7f" for c in mensagem)


def _descongelado(valor):
    return modelos.descongelar(valor)


def montar_catalogo(versao: str, conversa_ligada: bool) -> dict:
    """O catálogo da seção 12. Todo texto aqui é fixo do projeto."""
    from guardiao import checklist  # import tardio: o checklist puxa muitos módulos
    from guardiao.checklist.registro import correcao

    det = modelos.catalogo("detectores")
    detectores = {}
    for id_ in modelos.ids_do_catalogo("detectores"):
        item = modelos.do_catalogo("detectores", id_)
        detectores[id_] = {"titulo": item["titulo"], "grupo": item["grupo"], "gravidade": item["gravidade"],
                           "resposta": item.get("resposta", "")}
    grupos = {g: v["titulo"] for g, v in det["grupos"].items()}

    ver = modelos.catalogo("verificacoes")
    verificacoes = {}
    for id_ in modelos.ids_do_catalogo("verificacoes"):
        item = modelos.do_catalogo("verificacoes", id_)
        c = correcao(id_, checklist.CORRECOES)
        verificacoes[id_] = {"titulo": item["titulo"], "categoria": item["categoria"], "gravidade": item["gravidade"],
                             "motivo": c["motivo"], "passos": list(c["passos"]), "aviso": c["aviso"]}
    categorias = {cat: v["titulo"] for cat, v in ver["categorias"].items()}

    acoes = {}
    for tipo in modelos.ids_do_catalogo("acoes"):
        item = modelos.do_catalogo("acoes", tipo)
        acoes[tipo] = {"titulo": item["titulo"], "classe": item["classe"], "reversivel": bool(item["reversivel"]),
                       "desfaz": item.get("desfaz") or ""}

    fatos = {}
    for tipo in modelos.ids_do_catalogo("fatos"):
        item = modelos.do_catalogo("fatos", tipo)
        campos = {nome: (espec.get("descricao") or "") for nome, espec in (item.get("campos") or {}).items()}
        fatos[tipo] = {"descricao": item.get("descricao", ""), "natureza": item["natureza"],
                       "cadencia": item["cadencia"], "campos": campos}
    cadencias = dict(modelos.catalogo("fatos")["cadencias"])

    comandos = {}
    for nome in contrato.COMANDOS_COM_CONFIRMACAO + contrato.COMANDOS_DIRETOS:
        titulo, args = TITULOS_DOS_COMANDOS[nome]
        comandos[nome] = {"titulo": titulo, "confirmacao": nome in contrato.COMANDOS_COM_CONFIRMACAO,
                          "argumentos": dict(args)}
    return _descongelado({
        "versao": versao, "detectores": detectores, "grupos_de_detectores": grupos, "verificacoes": verificacoes,
        "categorias": categorias, "acoes": acoes, "fatos": fatos, "cadencias": cadencias, "comandos": comandos,
        "formulario": formulario.descrever(),
        "conversa": {"ligada": conversa_ligada, "sugestoes": conversa.sugestoes_iniciais()},
    })


class Api:
    """As rotas do painel. Uma instância por processo; segura para várias threads."""

    def __init__(self, *, fonte, sessoes, porteiro, historico, ler_senha, agora_iso, versao: str, porta: int,
                 demonstracao: bool = False, relogio_s=None):
        self.fonte = fonte
        self.sessoes = sessoes
        self.porteiro = porteiro
        self.historico = historico
        self.ler_senha = ler_senha
        self.agora_iso = agora_iso
        self.versao = versao
        self.porta = int(porta)
        self.demonstracao = bool(demonstracao)
        self.relogio_s = relogio_s if relogio_s is not None else (lambda: 0.0)
        self._trava = threading.Lock()
        self._trava_entrada = threading.Lock()  # uma senha avaliada por vez (W-01)
        self._catalogo = None
        self.https = False
        self.nomes: tuple = ()
        self.conversa_ligada = True
        self.conversa_explicar = True
        self.sessao_min = 30

    # -- configuração ----------------------------------------------------------------------
    def configurar(self, painel_cfg) -> None:
        """Aplica a seção `painel` do config (na partida e quando o config publicado muda)."""
        if not isinstance(painel_cfg, dict):
            return
        minutos = painel_cfg.get("sessao_min")
        if _e_int(minutos) and 1 <= minutos <= 24 * 60:
            self.sessao_min = minutos
            ajustar = getattr(self.sessoes, "ajustar_inatividade", None)
            if callable(ajustar):
                ajustar(minutos * 60)
        self.https = painel_cfg.get("https") is True
        nomes = painel_cfg.get("nomes")
        if isinstance(nomes, (list, tuple)):
            self.nomes = tuple(n.lower() for n in nomes if isinstance(n, str) and n and len(n) <= 253)
        papo = painel_cfg.get("conversa")
        if isinstance(papo, dict):
            ligada = papo.get("ligada") is not False
            with self._trava:
                if ligada != self.conversa_ligada:
                    self._catalogo = None
                self.conversa_ligada = ligada
            self.conversa_explicar = papo.get("explicar") is not False

    # -- conferências ----------------------------------------------------------------------
    def host_valido(self, host) -> bool:
        """Host aceito: 127.0.0.1 e localhost (com qualquer porta), ou um nome de painel.nomes.

        A porta de 127.0.0.1 e de localhost é livre porque o túnel SSH pode usar outra porta no computador
        do dono. A troca de DNS (rebinding) continua barrada: o navegador da vítima manda o nome do site
        do atacante, que nunca é `localhost` nem `127.0.0.1`.
        """
        if not isinstance(host, str) or not host or len(host) > 300:
            return False
        host = host.strip().lower()
        if _E_HOST_LOCAL.fullmatch(host):
            porta = host.partition(":")[2]
            return not porta or 1 <= int(porta) <= 65535
        aceitos = set()
        for nome in self.nomes:
            aceitos.update((nome, f"{nome}:{self.porta}", f"{nome}:443"))
        return host in aceitos

    def tratar(self, pedido: Pedido) -> Resposta:
        """Atende um pedido. Nunca levanta."""
        try:
            return self._tratar(pedido)
        except _Recusa as r:
            return r.resposta
        except Exception:  # noqa: BLE001 - nenhum detalhe da falha vai ao navegador
            return _erro(500, "erro_interno")

    def _tratar(self, pedido: Pedido) -> Resposta:
        metodo = pedido.metodo
        if metodo not in ("GET", "POST"):
            return _erro(405, "metodo")
        cab = {str(k).lower(): v for k, v in (pedido.cabecalhos or {}).items()}
        host = cab.get("host")
        if not self.host_valido(host):
            return _erro(421, "host")
        if metodo == "POST":
            origem = cab.get("origin")
            h = host.strip().lower()
            if not isinstance(origem, str) or origem.strip().lower() not in (f"http://{h}", f"https://{h}"):
                return _erro(403, "origem")
        caminho = pedido.caminho
        id_conversa = None
        if caminho in ROTAS:
            rota = ROTAS[caminho]
        else:
            achado = _E_CONVERSA.fullmatch(caminho) if isinstance(caminho, str) else None
            if achado is None:
                return _erro(404, "nao_encontrado")
            rota, id_conversa = ROTA_CONVERSA_ID, achado.group(1)
        metodo_rota, exige, renova = rota
        if metodo != metodo_rota:
            return _erro(405, "metodo")
        cookie = pedido.cookie
        sessao = None
        if exige:
            if self.sessoes.validar(cookie, renovar=False) is None:
                return _erro(401, "sem_sessao")
            if metodo == "POST" and not self.sessoes.csrf_confere(cookie, cab.get("x-guardiao-csrf")):
                return _erro(403, "csrf")
            if not self.sessoes.permitir(cookie):
                return _erro(429, "devagar")
            sessao = self.sessoes.validar(cookie, renovar=renova)
            if sessao is None:
                return _erro(401, "sem_sessao")
        if id_conversa is not None:
            return self._conversa_id(sessao, id_conversa)
        nome = caminho.replace("/api/", "", 1).replace("/", "_")
        return getattr(self, "_r_" + nome)(pedido, cookie, sessao)

    # -- ajudas de sessão ------------------------------------------------------------------
    def _guardar_id(self, sessao: dict, id_: str) -> None:
        with self._trava:
            ordem = sessao.setdefault("ordem_api", [])
            ordem.append(id_)
            sessao.setdefault("pedidos", set()).add(id_)
            while len(ordem) > MAX_IDS_SESSAO:
                velho = ordem.pop(0)
                sessao["pedidos"].discard(velho)

    def _ids(self, sessao: dict) -> list:
        with self._trava:
            return list(sessao.get("ordem_api", []))

    def _tirar_id(self, sessao: dict, id_: str) -> None:
        with self._trava:
            ordem = sessao.get("ordem_api", [])
            if id_ in ordem:
                ordem.remove(id_)
            sessao.get("pedidos", set()).discard(id_)

    def _config_em_vigor(self):
        """(config, sha) em vigor, ou 503."""
        d, _ = self.fonte.instantaneo()
        if isinstance(d, dict) and isinstance(d.get("config"), dict):
            return d["config"]
        publicado = self.fonte.config()
        if isinstance(publicado, dict) and isinstance(publicado.get("config"), dict):
            return publicado["config"]
        raise _Recusa(503, "sem_instantaneo")

    def _deixar(self, comando: str, argumentos: dict) -> str:
        try:
            return self.fonte.deixar(comando, argumentos)
        except ErroDeTroca:
            raise _Recusa(503, "sem_instantaneo", "não consegui falar com o Guardião") from None

    # -- rotas -----------------------------------------------------------------------------
    def _r_sessao(self, pedido, cookie, _sessao) -> Resposta:
        sessao = self.sessoes.validar(cookie, renovar=False)
        definida = True if self.demonstracao else self.ler_senha() is not None
        return Resposta(200, {"autenticado": sessao is not None, "csrf": sessao["csrf"] if sessao else None,
                              "versao": self.versao if sessao else None, "demonstracao": self.demonstracao,
                              "senha_definida": definida,
                              "sessao_s": self.sessoes.restante(cookie) if sessao else 0})

    def _r_entrar(self, pedido, cookie, _sessao) -> Resposta:
        corpo = _json_objeto(pedido.corpo)
        senha = corpo.get("senha")
        if set(corpo) != {"senha"} or not isinstance(senha, str) or len(senha) > MAX_SENHA:
            raise _Recusa(400, "pedido_invalido")
        registro = None
        if not self.demonstracao:
            registro = self.ler_senha()
            if registro is None:
                return _erro(503, "senha_nao_definida")
        espera = self.porteiro.espera()
        if espera > 0:
            return _erro(423, "entrada_travada", espere_s=max(1, math.ceil(espera)))
        if not self._trava_entrada.acquire(blocking=False):
            return _erro(423, "entrada_travada", espere_s=1)
        try:
            return self._avaliar_senha(registro, senha)
        finally:
            self._trava_entrada.release()

    def _avaliar_senha(self, registro, senha: str) -> Resposta:
        """Só com a trava de entrada na mão: reconfere a espera, avalia e registra o resultado."""
        espera = self.porteiro.espera()
        if espera > 0:
            return _erro(423, "entrada_travada", espere_s=max(1, math.ceil(espera)))
        if self.demonstracao:
            certa = hmac.compare_digest(senha.encode("utf-8", "surrogatepass"),
                                        contrato.SENHA_DEMONSTRACAO.encode("utf-8"))
        else:
            certa = conferir_senha(registro, senha)
        if not certa:
            erros = self.porteiro.errou()
            if erros == TENTATIVA_DE_TRAVA and not self.demonstracao:
                self._avisar("trava")
            return _erro(401, "senha_errada", espere_s=max(1, math.ceil(self.porteiro.espera())))
        self.porteiro.acertou()
        novo, csrf = self.sessoes.abrir()
        if not self.demonstracao:
            self._avisar("entrada")
        return Resposta(200, {"autenticado": True, "csrf": csrf}, cookie=novo)

    def _avisar(self, tipo: str) -> None:
        try:
            self.fonte.deixar("aviso_painel", {"tipo": tipo})
        except Exception:  # noqa: BLE001 - o aviso é um extra; a entrada segue
            pass

    def _r_sair(self, pedido, cookie, _sessao) -> Resposta:
        self.sessoes.fechar(cookie)
        return Resposta(200, {"autenticado": False}, cookie="")

    def _r_presente(self, pedido, cookie, _sessao) -> Resposta:
        return Resposta(200, {"sessao_s": self.sessoes.restante(cookie)})

    def _r_pulso(self, pedido, cookie, sessao) -> Resposta:
        bruto = (pedido.consulta or {}).get("seq", "0")
        if not isinstance(bruto, str) or not bruto.isdigit() or not bruto.isascii() or len(bruto) > 18:
            raise _Recusa(400, "pedido_invalido", "seq deve ser um número inteiro.")
        vitais = self.historico.desde(int(bruto), MAX_PULSO)
        d, idade = self.fonte.instantaneo()
        resumo = None
        if isinstance(d, dict):
            resumo = {"sequencia": d.get("sequencia"), "gerado_em": d.get("gerado_em"),
                      "idade_s": round(float(idade or 0.0), 1)}
        respostas = []
        ids = self._ids(sessao)
        if ids:
            for r in self.fonte.respostas(ids):
                if not isinstance(r, dict) or r.get("id") not in ids:
                    continue
                respostas.append(r)
                if r.get("estado") in _ESTADOS_FINAIS:
                    self._tirar_id(sessao, r["id"])
        return Resposta(200, {"agora": self.agora_iso(), "seq": vitais[-1]["seq"] if vitais else int(bruto),
                              "vitais": vitais, "instantaneo": resumo, "respostas": respostas,
                              "sessao_s": self.sessoes.restante(cookie)})

    def _r_instantaneo(self, pedido, cookie, _sessao) -> Resposta:
        d, _ = self.fonte.instantaneo()
        if not isinstance(d, dict):
            return _erro(503, "sem_instantaneo")
        etag = '"' + str(d.get("sequencia")) + '"'
        pedida = {str(k).lower(): v for k, v in (pedido.cabecalhos or {}).items()}.get("if-none-match")
        if isinstance(pedida, str) and pedida.strip() == etag:
            return Resposta(304, {}, etag=etag, nao_mudou=True)
        return Resposta(200, d, etag=etag)

    def _r_vitais(self, pedido, cookie, _sessao) -> Resposta:
        janela = (pedido.consulta or {}).get("janela")
        if janela not in ("15min", "24h"):
            raise _Recusa(400, "pedido_invalido", "janela deve ser 15min ou 24h.")
        return Resposta(200, self.historico.janela(janela))

    def _r_catalogo(self, pedido, cookie, _sessao) -> Resposta:
        with self._trava:
            if self._catalogo is None:
                self._catalogo = montar_catalogo(self.versao, self.conversa_ligada)
            return Resposta(200, self._catalogo)

    def _r_comando(self, pedido, cookie, sessao) -> Resposta:
        corpo = _json_objeto(pedido.corpo)
        comando = corpo.get("comando")
        argumentos = corpo.get("argumentos", {})
        if not set(corpo) <= {"comando", "argumentos"} or not isinstance(comando, str):
            raise _Recusa(400, "pedido_invalido")
        if comando == "config_aplicar" or comando not in contrato.COMANDOS_COM_CONFIRMACAO + contrato.COMANDOS_DIRETOS:
            return _erro(403, "comando_interno")
        if not argumentos_validos(comando, argumentos):
            raise _Recusa(400, "pedido_invalido", "Argumentos fora da forma deste pedido.")
        id_ = self._deixar(comando, argumentos)
        self._guardar_id(sessao, id_)
        return Resposta(200, {"id": id_})

    def _r_config_conferir(self, pedido, cookie, _sessao) -> Resposta:
        corpo = _json_objeto(pedido.corpo)
        if set(corpo) != {"mudancas"} or not isinstance(corpo["mudancas"], dict):
            raise _Recusa(400, "pedido_invalido")
        resultado = formulario.conferir(self._config_em_vigor(), corpo["mudancas"])
        return Resposta(200, {k: v for k, v in resultado.items() if k != "candidato"})

    def _r_config_aplicar(self, pedido, cookie, sessao) -> Resposta:
        corpo = _json_objeto(pedido.corpo)
        if set(corpo) != {"mudancas", "base_sha"} or not isinstance(corpo["mudancas"], dict) \
                or not isinstance(corpo["base_sha"], str):
            raise _Recusa(400, "pedido_invalido")
        resultado = formulario.conferir(self._config_em_vigor(), corpo["mudancas"])
        if not hmac.compare_digest(corpo["base_sha"].encode("utf-8", "surrogatepass"),
                                   str(resultado["base_sha"]).encode("utf-8")):
            return _erro(409, "config_mudou")
        if not resultado["ok"]:
            problemas = [str(p) for p in resultado["problemas"][:3]]
            return _erro(400, "pedido_invalido", " ".join(problemas) or _MENSAGENS["pedido_invalido"])
        id_ = self._deixar("config_aplicar", {"config": resultado["candidato"], "base_sha": corpo["base_sha"]})
        self._guardar_id(sessao, id_)
        return Resposta(200, {"id": id_})

    def _r_conversa(self, pedido, cookie, sessao) -> Resposta:
        corpo = _json_objeto(pedido.corpo)
        mensagem = corpo.get("mensagem")
        if set(corpo) != {"mensagem"} or not isinstance(mensagem, str) \
                or not 1 <= len(mensagem) <= contrato.MAX_MENSAGEM_CONVERSA:
            raise _Recusa(400, "pedido_invalido",
                          f"A mensagem deve ter de 1 a {contrato.MAX_MENSAGEM_CONVERSA} caracteres.")
        if not _mensagem_limpa(mensagem):
            raise _Recusa(400, "pedido_invalido", "A mensagem tem caracteres que o painel não aceita.")
        if not self.conversa_ligada:
            return _erro(403, "comando_interno", "a conversa está desligada")
        d, _ = self.fonte.instantaneo()
        resposta = conversa.responder(mensagem, d if isinstance(d, dict) else None, self.historico.resumo(),
                                      self.agora_iso())
        id_ = None
        if not self.conversa_explicar:
            estado = "desligada"
        else:
            estado = "indisponivel"
            argumentos = conversa.pedido_de_explicacao(mensagem, resposta)
            if argumentos is not None:
                try:
                    id_ = self.fonte.deixar("explicar", argumentos)
                    estado = "pendente"
                except ErroDeTroca:
                    id_ = None
        if id_ is not None:
            with self._trava:
                pedidas = sessao.setdefault("explicacoes", {})
                pedidas[id_] = self.relogio_s()
                while len(pedidas) > MAX_IDS_SESSAO:
                    del pedidas[next(iter(pedidas))]
        return Resposta(200, {"id": id_, "resposta": resposta, "explicacao": {"estado": estado}})

    def _conversa_id(self, sessao, id_: str) -> Resposta:
        with self._trava:
            pedida_em = sessao.get("explicacoes", {}).get(id_)
        if pedida_em is None:
            return _erro(404, "nao_encontrado")
        achadas = [r for r in self.fonte.respostas([id_]) if isinstance(r, dict) and r.get("id") == id_]
        if not achadas:
            if self.relogio_s() - pedida_em < PRAZO_EXPLICACAO_S:
                return Resposta(200, {"estado": "pendente", "texto": None})
            return Resposta(200, {"estado": "falhou", "texto": None})
        r = achadas[0]
        if r.get("estado") == "atendido":
            return Resposta(200, {"estado": "pronta", "texto": r.get("texto")})
        if r.get("estado") in ("recusado", "expirado"):
            return Resposta(200, {"estado": "falhou", "texto": None})
        return Resposta(200, {"estado": "pendente", "texto": None})


__all__ = ["Api", "Pedido", "Resposta", "ROTAS", "argumentos_validos", "montar_catalogo"]
