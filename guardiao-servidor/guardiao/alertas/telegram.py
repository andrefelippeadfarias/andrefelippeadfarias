"""Conversa com o dono pelo Telegram: enviar alertas e receber os comandos dele.

O token vem de `segredos.ler_segredo` e só sai por `amb.rede.pedir(..., segredo=...)`.
Mensagens são texto puro (sem `parse_mode`). Só o dono, em conversa privada, com
mensagem recente e casando por inteiro com uma expressão fixa, vira comando.
Nenhum texto recebido passa por modelo de linguagem.
"""

from __future__ import annotations

import re

from guardiao import higiene, principal, segredos, tempo
from guardiao.alertas import mensagens
from guardiao.rede import RedeErro

MAX_ENVIO = 4000
CORTE = "\n[mensagem cortada]"
MAX_PENDENTES = 50
POR_MINUTO = 20
IDADE_MAX_S = 120
UID_DONO = 0  # dono esperado do arquivo do token (root); o teste troca se não roda como root

LEITURA = {"/status": "status", "/ajuda": "ajuda", "/relatorio": "relatorio"}
SIMPLES = {"/pausar": "parar", "/retomar": "retomar", "/soltar_tudo": "soltar_tudo", "/cancelar": "cancelar"}
_CONFIRMAR = re.compile(r"/confirmar ([0-9]{6})")
_DESBLOQUEAR = re.compile(r"/desbloquear ([0-9A-Fa-f.:]{2,45})")
_ISOLAR = re.compile(r"/isolar ([0-9]{1,4})")
_COM_ID = re.compile(r"/(liberar|encerrar) (ac-[0-9a-f]{12})")


def token(cfg) -> segredos.Segredo:
    """O token do robô, embrulhado. Levanta `SegredoInvalido` (sem o valor na mensagem)."""
    return segredos.ler_segredo(cfg["telegram"]["arquivo_token"], UID_DONO)


def _pedir(amb, rota, corpo=None):
    return amb.rede.pedir(rota, corpo, segredo=token(amb.cfg).revelar())


def enviar(amb, texto, urgente: bool = False) -> bool:
    """Manda `texto` ao dono. Qualquer falha devolve False, sem exceção."""
    texto = texto if isinstance(texto, str) else str(texto)
    if len(texto) > MAX_ENVIO:
        texto = texto[:MAX_ENVIO - len(CORTE)] + CORTE
    corpo = {"chat_id": amb.cfg["telegram"]["id_dono"], "text": texto,
             "disable_web_page_preview": True, "disable_notification": not urgente}
    try:
        resposta = _pedir(amb, "telegram_enviar", corpo)
    except (RedeErro, segredos.SegredoInvalido):
        return False
    dados = resposta.dados
    return isinstance(dados, dict) and dados.get("ok") is True


class Carteiro:
    """Entrega com fila de pendentes (em `memoria['pendentes']`) e limite próprio por minuto."""

    def __init__(self, amb, memoria: dict):
        self.amb = amb
        self.memoria = memoria
        self._envios: list = []

    def __repr__(self) -> str:
        return f"Carteiro({len(self.memoria.get('pendentes', []))} pendentes)"

    def _cabe(self) -> bool:
        agora = tempo.epoch(self.amb.relogio())
        self._envios = [t for t in self._envios if agora - t < 60]
        return len(self._envios) < POR_MINUTO

    def _tentar(self, texto, urgente) -> bool:
        if not self._cabe():
            return False
        self._envios.append(tempo.epoch(self.amb.relogio()))
        return enviar(self.amb, texto, urgente)

    def _guardar(self, texto, urgente) -> None:
        pendentes = self.memoria.setdefault("pendentes", [])
        pendentes.append({"texto": higiene.mascarar_segredos(texto), "urgente": bool(urgente)})
        del pendentes[:-MAX_PENDENTES]

    def entregar(self, texto, urgente: bool = False) -> bool:
        if self._tentar(texto, urgente):
            return True
        self._guardar(texto, urgente)
        return False

    def reenviar(self) -> int:
        """Manda as pendentes na ordem; para na primeira falha. Devolve quantas foram."""
        pendentes = self.memoria.setdefault("pendentes", [])
        enviadas = 0
        while pendentes:
            item = pendentes[0]
            if not self._tentar(item.get("texto", ""), item.get("urgente", False)):
                break
            pendentes.pop(0)
            enviadas += 1
        return enviadas


def interpretar(texto, cfg) -> dict:
    """Comando do dono a partir do texto exato. Fora da lista: resposta 'desconhecido'."""
    if texto in LEITURA:
        return {"resposta": LEITURA[texto]}
    if texto in SIMPLES:
        return {"comando": SIMPLES[texto], "argumentos": {}}
    casou = _CONFIRMAR.fullmatch(texto)
    if casou:
        return {"comando": "confirmar", "argumentos": {"codigo": casou.group(1)}}
    casou = _DESBLOQUEAR.fullmatch(texto)
    if casou and higiene.ip_canonico(casou.group(1)):
        return {"comando": "desbloquear", "argumentos": {"ip": higiene.ip_canonico(casou.group(1))}}
    casou = _ISOLAR.fullmatch(texto)
    if casou and 1 <= int(casou.group(1)) <= cfg["isolamento"]["max_min"]:
        return {"comando": "isolar", "argumentos": {"minutos": int(casou.group(1))}}
    casou = _COM_ID.fullmatch(texto)
    if casou:
        nome = "desfazer" if casou.group(1) == "liberar" else "encerrar"
        return {"comando": nome, "argumentos": {"id": casou.group(2)}}
    return {"resposta": "desconhecido"}


# Chaves que mostram que o texto não foi digitado pelo dono (encaminhado, bot inline etc.).
_DE_TERCEIROS = ("forward_origin", "forward_from", "forward_from_chat", "forward_from_message_id",
                 "forward_sender_name", "forward_signature", "forward_date", "is_automatic_forward", "via_bot",
                 "sender_chat", "sender_business_bot", "business_connection_id", "external_reply")


def _do_dono(msg, dono) -> bool:
    """Só texto digitado pelo próprio dono, na conversa privada dele, vira pedido.

    Mensagem encaminhada ou vinda de bot inline é recusada só pela presença da chave.
    """
    if not isinstance(msg, dict):
        return False
    remetente, conversa = msg.get("from"), msg.get("chat")
    return (isinstance(remetente, dict) and isinstance(conversa, dict) and conversa.get("type") == "private"
            and remetente.get("id") == dono and conversa.get("id") == dono
            and not isinstance(dono, bool) and isinstance(msg.get("text"), str)
            and not any(chave in msg for chave in _DE_TERCEIROS))


def receber(amb, memoria: dict) -> list:
    """Atualizações novas do Telegram, já filtradas e traduzidas em comandos ou respostas."""
    corpo = {"offset": int(memoria.get("ultimo_id", 0)) + 1, "timeout": 0, "allowed_updates": ["message"]}
    try:
        resposta = _pedir(amb, "telegram_atualizacoes", corpo)
    except RedeErro as e:
        if e.status == 409:
            return [{"aviso": "conflito_de_bot"}]
        return []
    except segredos.SegredoInvalido:
        return []
    dados = resposta.dados
    lista = dados.get("result") if isinstance(dados, dict) else None
    if not isinstance(lista, list):
        return []
    dono = amb.cfg["telegram"]["id_dono"]
    agora = tempo.epoch(amb.relogio())
    saida = []
    for atualizacao in lista:
        if not isinstance(atualizacao, dict):
            continue
        uid = atualizacao.get("update_id")
        if not isinstance(uid, int) or isinstance(uid, bool):
            continue
        if uid <= memoria.get("ultimo_id", 0):
            continue  # já visto: nunca reexecuta
        memoria["ultimo_id"] = uid
        msg = atualizacao.get("message")
        if not _do_dono(msg, dono):
            memoria["ignoradas"] = memoria.get("ignoradas", 0) + 1
            continue
        data = msg.get("date")
        if not isinstance(data, int) or isinstance(data, bool) or abs(agora - data) > IDADE_MAX_S:
            memoria["velhas"] = memoria.get("velhas", 0) + 1
            continue
        pedido = interpretar(msg["text"], amb.cfg)
        if "comando" in pedido and pedido["comando"] not in principal.COMANDOS:
            pedido = {"resposta": "desconhecido"}  # defesa: nunca sai comando fora da lista
        saida.append(pedido)
    return saida


def testar(amb) -> tuple:
    """Para o comando testar-alerta: o robô responde (getMe) e a mensagem de teste chega."""
    try:
        resposta = _pedir(amb, "telegram_eu")
    except segredos.SegredoInvalido:
        return False, "arquivo do token inválido ou ausente"
    except RedeErro as e:
        return False, f"o Telegram não respondeu ({e.tipo})"
    dados = resposta.dados
    if not (isinstance(dados, dict) and dados.get("ok") is True):
        return False, "o Telegram recusou o token"
    if not enviar(amb, mensagens.teste(), urgente=True):
        return False, "a mensagem de teste não foi entregue (confira o id do dono)"
    return True, "mensagem de teste entregue"
