"""Ponto de montagem: o `Ambiente` com tudo que é externo, e os modos do guardião.

É o único módulo, além de `tempo.py`, que pode criar o relógio, o aleatório e o
`Sistema` reais. Os demais recebem o que precisam por parâmetro.

Modos (`modelos.MODOS`), do mais forte para o mais fraco:
- `parado`: existe o arquivo PARAR na pasta de dados. Vence tudo.
- `contencao`: disjuntor aberto, ou estado recuperado de cópia (`bak`/`perdido`). Só desfaz.
- `observar` ou `proteger`: o modo guardado no estado, que nasce do config e só muda por
  comando do dono. `proteger` sem os pré-requisitos (`falta_para_proteger`) vale `observar`.

O laço do vigia e a linha de comando ficam em outros módulos.
"""

from __future__ import annotations

import os
import random
import time
from pathlib import Path
from typing import Callable, Mapping, Optional

from . import modelos, tempo
from .estado import ORIGENS_DE_CONTENCAO, Armazem, Diario, ErroDiario, ErroEstado, Pedidos
from .rede import Rede, transporte_urllib
from .sistema import EFEITOS, Efeitos, Leitor, Sistema, permitidos_por_modo

ARQUIVO_PARAR = "PARAR"
VERSAO_ESTADO = 1
MODOS_DO_DONO = ("observar", "proteger")  # os únicos que o dono escolhe; os outros são consequência
# Pedidos que a linha de comando e o Telegram podem deixar na fila (estado.Pedidos).
COMANDOS = ("parar", "retomar", "modo", "desfazer", "desbloquear", "soltar_tudo", "isolar", "encerrar",
            "aprovar_base", "testar_alerta", "ensaio",
            # Confirmação e cancelamento dos pedidos do painel: só do Telegram e da linha de comando
            # (a regra fica em comandos.atender e no laço). Os comandos só do painel não entram aqui.
            "confirmar", "cancelar",
            "registrar_avaliacao")
VERSAO_MEMORIA = 1
EFEITOS_DO_ENSAIO = frozenset({"nft_aplicar", "nft_desfazer"})
EFEITOS_DE_DESFAZER = frozenset(nome for nome, efeito in EFEITOS.items() if efeito.classe == "desfazer")


class ModoRecusado(ErroEstado):
    """Mudança de modo recusada. `faltas` diz o que falta (vazio quando o motivo é outro)."""

    def __init__(self, mensagem: str, faltas: tuple = ()):
        self.faltas = tuple(faltas)
        super().__init__(mensagem)


def estado_inicial(cfg) -> dict:
    """Estado de partida. O modo nasce do config; o resto, desligado."""
    return {
        "versao": VERSAO_ESTADO,
        "modo": cfg["modo_inicial"],
        "disjuntor": {"aberto": False, "desde": None, "motivo": ""},
        "linha_de_base": {"aprovada_em": None},
        "telegram": {"testado_em": None},
        "ensaio": {"feito_em": None},
    }


class Ambiente:
    """Tudo que é externo ao guardião, injetável.

    `relogio()` devolve `datetime` em UTC; `dormir(segundos)`; `aleatorio` é um
    `random.Random`; `sistema` é o `Sistema` (ou o simulado); `transporte` é o da `Rede`;
    `raiz` é a raiz do sistema de arquivos vista pelo `Leitor`; `pasta_dados` é onde
    ficam estado, diário, pedidos e o arquivo PARAR. `memorias` é o `Armazem` de
    `memoria.json` (a memória dos produtores, do vigia e do laço; não mora em `estado.json`)
    e `memoria()` devolve o que está nele agora. `arquivo_config` é o arquivo de onde o
    config veio (o comando `vigiar` o relê quando o laço pede para recarregar); None se não há.
    """

    def __init__(self, cfg, *, relogio: Callable, dormir: Callable, aleatorio: random.Random, sistema,
                 transporte: Callable, raiz: str = "/", pasta_dados: Optional[str] = None,
                 arquivo_config=None, sorteio=None):
        self.cfg = cfg
        self.arquivo_config = Path(arquivo_config) if arquivo_config is not None else None
        self.relogio = relogio
        self.dormir = dormir
        self.aleatorio = aleatorio
        # Sorteio que ninguém prevê (código de confirmação do painel). Nos testes é o mesmo `aleatorio`.
        self.sorteio = sorteio if sorteio is not None else aleatorio
        # Recado que o laço manda ao dono na partida (ex.: o config novo não carregou). O laço apaga depois de mandar.
        self.aviso_de_partida: Optional[str] = None
        self.sistema = sistema
        self.transporte = transporte
        self.raiz = raiz
        self.pasta_dados = Path(pasta_dados if pasta_dados is not None else cfg["dados"]["pasta"])
        self.leitor = Leitor(sistema, raiz)
        self.rede = Rede(transporte, cfg["ollama"]["url"])
        self.armazem = Armazem(self.pasta_dados, lambda: estado_inicial(cfg))
        self.diario = Diario(self.pasta_dados, modelos.REGISTROS, relogio)
        self.pedidos = Pedidos(self.pasta_dados / "pedidos", relogio, COMANDOS)
        self.memorias = Armazem(self.pasta_dados, lambda: {"versao": VERSAO_MEMORIA}, nome="memoria.json")

    def agora(self):
        return self.relogio()

    def estado(self) -> tuple:
        """(estado, origem) como estão no disco agora."""
        return self.armazem.carregar()

    def memoria(self) -> dict:
        """A memória como está no disco agora (dict vazio se não houver ou não for dict).

        O `Armazem` exige o campo `versao`; ele faz parte do dict devolvido e quem grava
        de volta com `memorias.salvar` deve mantê-lo.
        """
        dados, _origem = self.memorias.carregar()
        return dados if isinstance(dados, dict) else {}

    @property
    def arquivo_parar(self) -> Path:
        return self.pasta_dados / ARQUIVO_PARAR


def ambiente_real(cfg, arquivo_config=None) -> Ambiente:
    """O ambiente de produção: relógio, sono, aleatório, sistema e rede de verdade."""
    return Ambiente(cfg, relogio=tempo.agora, dormir=time.sleep, aleatorio=random.Random(),
                    sistema=Sistema(), transporte=transporte_urllib, raiz="/", arquivo_config=arquivo_config,
                    sorteio=random.SystemRandom())


def ambiente_de_teste(cfg, sistema, transporte, relogio: Callable, pasta_dados, dormir: Optional[Callable] = None,
                      aleatorio: Optional[random.Random] = None, arquivo_config=None) -> Ambiente:
    """O ambiente dos testes: recebe os simuladores; a raiz é a do `SistemaSimulado`."""
    return Ambiente(cfg, relogio=relogio, dormir=dormir or (lambda _s: None),
                    aleatorio=aleatorio or random.Random(0), sistema=sistema, transporte=transporte,
                    raiz=getattr(sistema, "raiz", "/"), pasta_dados=str(pasta_dados), arquivo_config=arquivo_config)


def bytes_aleatorios(n: int) -> bytes:
    """`n` bytes do sorteio do sistema operacional (sal de senha, códigos)."""
    return os.urandom(n)


# -- modos ---------------------------------------------------------------------------
def falta_para_proteger(amb: Ambiente, est: Optional[dict] = None) -> list:
    """O que falta para ligar `proteger`, em texto para o dono. Lista vazia: pode ligar."""
    if est is None:
        est, _ = amb.estado()
    faltas = []
    if not (est.get("linha_de_base") or {}).get("aprovada_em"):
        faltas.append("linha de base aprovada")
    if amb.cfg["telegram"]["id_dono"] is None or not (est.get("telegram") or {}).get("testado_em"):
        faltas.append("Telegram configurado e testado")
    if not amb.cfg["administradores"]["ips"]:
        faltas.append("administradores definidos (administradores.ips)")
    if not (est.get("ensaio") or {}).get("feito_em"):
        faltas.append("ensaio feito")
    return faltas


def modo_efetivo(amb: Ambiente) -> str:
    """O modo que vale agora: PARAR > contenção > modo guardado (proteger só com tudo pronto)."""
    if amb.arquivo_parar.exists():
        return "parado"
    est, origem = amb.estado()
    if origem in ORIGENS_DE_CONTENCAO or (est.get("disjuntor") or {}).get("aberto"):
        return "contencao"
    modo = est.get("modo")
    if modo == "proteger" and not falta_para_proteger(amb, est):
        return "proteger"
    return "observar"  # modo desconhecido, observar, ou proteger sem os pré-requisitos


def efeitos_do_modo(amb: Ambiente, validadores: Optional[Mapping[str, Callable]] = None,
                    em_qualquer_modo: bool = False) -> Efeitos:
    """O `Efeitos` do modo efetivo: único caminho para quem altera a máquina.

    Com `em_qualquer_modo=True` (só para desfazer pedido pelo dono), soma aos efeitos do modo
    todos os efeitos de classe `desfazer`: abrir o que o próprio guardião fechou vale em qualquer
    modo, até em `observar` e `parado`. As ações automáticas usam o padrão (`False`).
    """
    permitidos = permitidos_por_modo(modo_efetivo(amb))
    if em_qualquer_modo:
        permitidos = permitidos | EFEITOS_DE_DESFAZER
    return Efeitos(amb.sistema, permitidos, validadores, pastas_upload=amb.cfg["web"]["pastas_upload"])


def efeitos_de_ensaio(amb: Ambiente, validadores: Optional[Mapping[str, Callable]] = None) -> Efeitos:
    """O `Efeitos` do comando `ensaio` do dono, e só dele.

    O ensaio é pré-requisito de `proteger`: precisa bloquear de verdade um IP de documentação
    por 1 minuto e desfazer, para provar que o firewall obedece. Por isso libera exatamente
    `nft_aplicar` e `nft_desfazer` mesmo em `observar`. Em `parado` e `contencao` nada é liberado.
    """
    modo = modo_efetivo(amb)
    permitidos = frozenset() if modo in ("parado", "contencao") else EFEITOS_DO_ENSAIO
    return Efeitos(amb.sistema, permitidos, validadores, pastas_upload=amb.cfg["web"]["pastas_upload"])


def _registrar(amb: Ambiente, registro: str, antes, depois, motivo: str) -> None:
    """Grava no diário ANTES de mudar o estado. Se não gravar, `ErroDiario` sobe e nada muda."""
    amb.diario.registrar(registro, antes=antes, depois=depois, motivo=motivo)


def mudar_modo(amb: Ambiente, novo: str, motivo: str = "comando do dono") -> dict:
    """Troca o modo guardado (`observar` ou `proteger`). `proteger` exige `falta_para_proteger` vazio."""
    if novo not in MODOS_DO_DONO:
        raise ModoRecusado(f"modo que o dono pode escolher: {', '.join(MODOS_DO_DONO)}")
    est, _ = amb.estado()
    if novo == "proteger":
        faltas = falta_para_proteger(amb, est)
        if faltas:
            raise ModoRecusado("falta para ligar proteger: " + "; ".join(faltas), faltas)
    _registrar(amb, "modo", {"modo": est.get("modo")}, {"modo": novo}, motivo)
    est["modo"] = novo
    amb.armazem.salvar(est)
    return est


def acionar_disjuntor(amb: Ambiente, motivo: str) -> dict:
    """Abre o disjuntor: daqui em diante só desfaz, até o dono retomar."""
    est, _ = amb.estado()
    antes = dict(est.get("disjuntor") or {})
    depois = {"aberto": True, "desde": tempo.iso(amb.agora()), "motivo": str(motivo)[:200]}
    _registrar(amb, "disjuntor", antes, depois, depois["motivo"])
    est["disjuntor"] = depois
    amb.armazem.salvar(est)
    return est


def retomar(amb: Ambiente, motivo: str = "comando do dono") -> dict:
    """Fecha o disjuntor, tira o arquivo PARAR e aceita o estado atual (mesmo recuperado de cópia)."""
    est, origem = amb.estado()
    parado = amb.arquivo_parar.exists()
    _registrar(amb, "retomada", {"disjuntor": est.get("disjuntor"), "parado": parado, "origem": origem},
               {"disjuntor": {"aberto": False, "desde": None, "motivo": ""}, "parado": False}, motivo)
    est["disjuntor"] = {"aberto": False, "desde": None, "motivo": ""}
    amb.armazem.salvar(est)  # grava de novo: a origem deixa de ser `bak`/`perdido`
    if parado:
        amb.arquivo_parar.unlink()
    return est


__all__ = ["Ambiente", "ambiente_real", "ambiente_de_teste", "bytes_aleatorios", "estado_inicial",
           "falta_para_proteger",
           "modo_efetivo", "efeitos_do_modo", "efeitos_de_ensaio", "mudar_modo", "acionar_disjuntor", "retomar", "ModoRecusado",
           "ErroDiario", "COMANDOS", "ARQUIVO_PARAR"]
