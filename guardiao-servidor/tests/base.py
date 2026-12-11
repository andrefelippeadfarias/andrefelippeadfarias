"""Base de todo teste do guardião.

`Base` monta, em pasta temporária, um ambiente completo com o `SistemaSimulado`, o
`TransporteSimulado`, relógio falso e aleatório com semente fixa, e liga a TRAVA:
durante o teste, criar processo, mandar sinal ou abrir conexão de verdade levanta
`AssertionError`. Classes com `REAL = True` ficam livres da trava (e só elas podem
usar binários, processos ou sockets de verdade).
"""

from __future__ import annotations

import os
import random
import shutil
import signal
import socket
import subprocess
import tempfile
import unittest
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from guardiao import config, modelos, principal, tempo
from tests.simulador_rede import TransporteSimulado
from tests.simulador_sistema import BOOT_ID, SistemaSimulado

AMOSTRAS = Path(__file__).resolve().parent / "amostras"
INICIO = datetime(2026, 12, 9, 12, 0, 0, tzinfo=timezone.utc)
SEMENTE = 20261209

# (objeto, atributo, descrição) de tudo que a trava barra.
TRAVADOS = (
    (subprocess, "Popen", "subprocess.Popen"),
    (os, "kill", "os.kill"),
    (os, "pidfd_open", "os.pidfd_open"),
    (signal, "pidfd_send_signal", "signal.pidfd_send_signal"),
    (socket.socket, "connect", "socket.socket.connect"),
    (urllib.request, "urlopen", "urllib.request.urlopen"),
)

_AMOSTRA_POR_FORMATO = {"caminho": "/etc/exemplo", "instante": tempo.iso(INICIO), "ip": "203.0.113.7",
                        "duracao": "1h", "modo": "0644", "sha256": "a" * 64}


def ligar_trava(caso: unittest.TestCase) -> None:
    """Troca cada ponto de contato real por um que levanta AssertionError; desfeito no cleanup."""
    for alvo, nome, descricao in TRAVADOS:
        if not hasattr(alvo, nome):  # pidfd em sistema sem suporte
            continue

        def proibido(*_args, _descricao=descricao, **_kwargs):
            raise AssertionError(f"TRAVA: o teste usou {_descricao} de verdade. Use o SistemaSimulado ou o "
                                 "TransporteSimulado, ou marque a classe com REAL = True.")

        remendo = mock.patch.object(alvo, nome, side_effect=proibido)
        remendo.start()
        caso.addCleanup(remendo.stop)


def valor_padrao(espec):
    """Um valor válido para a especificação de campo do catálogo."""
    tipo = espec["tipo"]
    if tipo in ("lista_str", "lista_int"):
        return [valor_padrao({**espec, "tipo": tipo[6:]})]
    if tipo == "str":
        if "formato" in espec:
            return _AMOSTRA_POR_FORMATO[espec["formato"]]
        if "valores" in espec:
            return espec["valores"][0]
        return "x" * max(1, espec.get("minimo", 1))
    if tipo == "int":
        return espec.get("minimo", 0)
    if tipo == "float":
        return 1.5
    if tipo == "bool":
        return True
    return {}


def chave_padrao(item) -> str:
    if item["unico"]:
        return item["chave"]
    if item.get("chaves_fechadas"):
        return item["chaves_fixas"][0]
    return "exemplo-1"


class Base(unittest.TestCase):
    """Herde desta classe. Atributos prontos no setUp:

    `self.raiz` (raiz simulada), `self.dados` (pasta de dados), `self.sim`, `self.transporte`,
    `self.aleatorio`, `self.cfg`, `self.amb`; `self.agora` é o instante do relógio falso.
    """

    REAL = False
    CONFIG: dict = {}  # chaves extras do config para a classe (mescladas por cima da mínima)

    def setUp(self):
        super().setUp()
        if not getattr(self, "REAL", False):
            ligar_trava(self)
        self.sim = SistemaSimulado()
        self.addCleanup(self.sim.fechar)
        self.raiz = self.sim.raiz
        self.dados = tempfile.mkdtemp(prefix="guardiao-dados-")
        self.addCleanup(shutil.rmtree, self.dados, True)
        self.transporte = TransporteSimulado()
        self.agora = INICIO
        self.aleatorio = random.Random(SEMENTE)
        self.dormidas: list = []
        self.cfg = self.montar_config(self.CONFIG)
        self.amb = principal.ambiente_de_teste(self.cfg, self.sim, self.transporte, self.relogio, self.dados,
                                               dormir=self.dormidas.append, aleatorio=self.aleatorio)

    # -- relógio ---------------------------------------------------------------------
    def relogio(self) -> datetime:
        return self.agora

    def avancar(self, segundos: float) -> datetime:
        """Anda o relógio falso para a frente."""
        if segundos < 0:
            raise ValueError("o relógio só anda para a frente")
        self.agora = self.agora + timedelta(seconds=segundos)
        return self.agora

    # -- config ----------------------------------------------------------------------
    def montar_config(self, extras: dict | None = None) -> config.Config:
        """Config mínima válida, com a pasta de dados temporária, mais `extras` (por seção)."""
        dados = {"dados": {"pasta": self.dados}}
        for secao, valor in (extras or {}).items():
            dados[secao] = {**dados.get(secao, {}), **valor} if isinstance(valor, dict) else valor
        return config.validar(dados)

    # -- ajudantes -------------------------------------------------------------------
    def diario(self) -> list:
        """Todos os registros do diário, do mais antigo para o mais novo."""
        return self.amb.diario.ultimos(10 ** 6)

    def afirmar_zero_efeitos(self) -> None:
        """Nada alterou a máquina simulada (comando de efeito, sinal, arquivo)."""
        self.assertEqual(self.sim.efeitos_feitos(), [], "houve efeito na máquina")

    def fato(self, tipo_: str, /, chave_: str | None = None, **dados) -> modelos.Fato:
        """Fato válido pelo catálogo: campos não dados recebem um valor padrão válido.

        O tipo só por posição, para que um campo do fato possa se chamar `tipo`.
        """
        item = modelos.tipo_de_fato(tipo_)
        completos = {nome: valor_padrao(espec) for nome, espec in item["campos"].items()}
        desconhecidos = set(dados) - set(completos)
        if desconhecidos:
            raise KeyError(f"{tipo_} não tem os campos {sorted(desconhecidos)}")
        completos.update(dados)
        return modelos.novo_fato(tipo_, chave_ or chave_padrao(item), completos, tempo.iso(self.agora))

    def fotografia(self, *fatos: modelos.Fato, erros: dict | None = None, vazios=()) -> modelos.Fotografia:
        """Fotografia com os fatos dados (agrupados por tipo), no instante do relógio falso.

        `vazios`: tipos que foram coletados e vieram sem nenhum fato (`foto.coletado(tipo)` verdadeiro).
        """
        grupos: dict = {tipo: [] for tipo in vazios}
        for f in fatos:
            grupos.setdefault(f.tipo, []).append(f)
        foto = modelos.Fotografia(tempo.iso(self.agora), BOOT_ID, grupos, dict(erros or {}))
        modelos.validar_fotografia(foto)
        return foto

    def amostra(self, caminho_relativo: str) -> bytes:
        """Bytes de um arquivo de tests/amostras/ (ex.: 'reais/redis/ping.txt')."""
        caminho = (AMOSTRAS / caminho_relativo).resolve()
        if AMOSTRAS.resolve() not in caminho.parents:
            raise ValueError("amostra fora de tests/amostras")
        return caminho.read_bytes()
