"""Sistema de mentira para os testes, com a mesma interface pública do `Sistema` real.

Nada aqui cria processo nem manda sinal: os comandos têm resposta programada, os
processos são uma tabela em memória e os arquivos moram numa pasta temporária de
verdade, que serve de raiz para o `Leitor`. Toda chamada fica registrada, então um
teste prova "zero efeitos" com `sim.efeitos_feitos() == []`.

    sim = SistemaSimulado()
    self.addCleanup(sim.fechar)
    sim.programar("sshd_efetivo", "port 22\n")
    sim.arquivo("/etc/passwd", "root:x:0:0::/root:/bin/bash\n")
    leitor = sim.leitor()

Comando sem resposta programada devolve `Saida(ausente=True)`: a máquina simulada
não tem ferramenta nenhuma até o teste dizer que tem.
"""

from __future__ import annotations

import errno
import os
import shutil
import signal
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Mapping, Optional
from unittest import mock

from guardiao.sistema import (EFEITOS, LEITURAS, VALIDADORES, Comando, ComandoNegado, EfeitoNegado,
                              IdentidadeDivergente, Leitor, ParametroInvalido, Saida, Sistema, validar_parametros)

BOOT_ID = "0b5e6c1e-7a11-4000-8000-000000000001"
ESTADOS = ("vivo", "parado", "morto")
OPERACOES = ("sinal", "mover", "modo")


@dataclass(frozen=True)
class Chamada:
    """Uma chamada ao sistema simulado."""

    tipo: str                 # comando, sinal, mover ou modo
    nome: str                 # nome do comando, do sinal (SIGSTOP, ...) ou da operação
    classe: str               # leitura, aplicar ou desfazer; sinais e arquivos são "efeito"
    args: Mapping
    entrada: Optional[bytes] = None


@dataclass
class Processo:
    """Processo falso. `sinais` guarda, em ordem, os nomes dos sinais que chegaram."""

    pid: int
    inicio: int
    estado: str = "vivo"      # um de ESTADOS
    ignora_term: bool = False  # só morre com SIGKILL
    sinais: list = field(default_factory=list)
    _term_pendente: bool = False


@dataclass
class _Resposta:
    nome: str
    args: Mapping
    saida: str
    codigo: int
    erro: str
    ausente: bool
    esgotou: bool
    duracao_ms: int
    vezes: Optional[int]
    funcao: Optional[Callable]


class ToqueReal(BaseException):
    """O teste tocou o mundo de verdade. Não é `Exception` para nenhum `except Exception` o engolir."""


def barrar_real(caso) -> None:
    """Faz o teste falhar (`ToqueReal`) se criar processo ou mandar sinal de verdade. Chamar no `setUp`."""
    def proibido(*args, **kwargs):
        raise ToqueReal("o teste tocou processo ou sinal de verdade")

    for alvo, nome in ((subprocess, "Popen"), (os, "posix_spawn"), (os, "kill"), (os, "killpg"),
                       (os, "pidfd_open"), (signal, "pidfd_send_signal")):
        remendo = mock.patch.object(alvo, nome, side_effect=proibido)
        remendo.start()
        caso.addCleanup(remendo.stop)


class SistemaSimulado:
    """Troca o `Sistema` em `Leitor(sim, sim.raiz)` e `Efeitos(sim, permitidos, validadores)`."""

    def __init__(self, raiz: Optional[str] = None, boot_id: str = BOOT_ID):
        self._propria = raiz is None
        self.raiz = tempfile.mkdtemp(prefix="guardiao-raiz-") if raiz is None else str(raiz)
        self.boot_id = boot_id
        self.chamadas: list = []
        self.processos: dict = {}
        self._respostas: list = []
        self._falhas: list = []
        self._disco = Sistema(raiz=self.raiz)  # só as operações de arquivo, presas à raiz temporária

    def fechar(self) -> None:
        """Apaga a raiz temporária (se foi criada aqui)."""
        if self._propria:
            for pasta, _, _ in os.walk(self.raiz):  # pasta sem permissão não pode impedir a limpeza
                os.chmod(pasta, 0o700)
            shutil.rmtree(self.raiz, ignore_errors=True)

    # -- programação ---------------------------------------------------------
    def programar(self, nome: str, saida: str = "", codigo: int = 0, erro: str = "", *, ausente: bool = False,
                  esgotou: bool = False, duracao_ms: int = 0, args: Optional[Mapping] = None,
                  vezes: Optional[int] = None, funcao: Optional[Callable] = None) -> None:
        """Define a resposta de um comando das tabelas.

        `args` restringe a resposta às chamadas com aqueles valores (os demais parâmetros ficam
        livres). `vezes` faz a resposta valer só N chamadas; as temporárias saem em fila, antes
        das permanentes. Entre permanentes vale a mais específica e, no empate, a mais nova.
        `funcao(args, entrada)` calcula a resposta na hora: devolve `Saida` ou o texto da saída.
        """
        comando = LEITURAS.get(nome) or EFEITOS.get(nome)
        if not isinstance(comando, Comando):
            raise ValueError(f"'{nome}' não é comando de LEITURAS nem de EFEITOS")
        filtro = {}
        for chave, valor in (args or {}).items():
            parametro = comando.parametros.get(chave)
            if parametro is None:
                raise ValueError(f"'{nome}' não tem o parâmetro '{chave}'")
            filtro[chave] = VALIDADORES[parametro.tipo](parametro, valor)
        if vezes is not None and vezes < 1:
            raise ValueError("'vezes' começa em 1")
        self._respostas.append(_Resposta(nome, filtro, saida, codigo, erro, ausente, esgotou, duracao_ms, vezes, funcao))

    def falhar(self, operacao: str, erro: BaseException, vezes: int = 1) -> None:
        """As próximas `vezes` chamadas de `sinal`, `mover` ou `modo` levantam `erro` e nada acontece."""
        if operacao not in OPERACOES:
            raise ValueError(f"operação fora de {OPERACOES}")
        self._falhas.extend([(operacao, erro)] * vezes)

    def processo(self, pid: int, inicio: int, estado: str = "vivo", ignora_term: bool = False) -> Processo:
        """Põe um processo falso na tabela."""
        if estado not in ESTADOS:
            raise ValueError(f"estado fora de {ESTADOS}")
        self.processos[pid] = Processo(pid, inicio, estado, ignora_term)
        return self.processos[pid]

    # -- árvore de arquivos --------------------------------------------------
    def caminho(self, caminho: str) -> Path:
        """Onde um caminho da árvore falsa mora de verdade no disco."""
        partes = [p for p in str(caminho).split("/") if p]
        if not str(caminho).startswith("/") or ".." in partes:
            raise ValueError("use caminho absoluto, sem '..'")
        return Path(self.raiz).joinpath(*partes)

    def pasta(self, caminho: str, modo: int = 0o755) -> Path:
        real = self.caminho(caminho)
        real.mkdir(parents=True, exist_ok=True)
        os.chmod(real, modo)
        return real

    def arquivo(self, caminho: str, conteudo="", modo: int = 0o644, mtime: Optional[float] = None) -> Path:
        """Cria (ou troca) um arquivo; as pastas do caminho nascem junto."""
        real = self.caminho(caminho)
        real.parent.mkdir(parents=True, exist_ok=True)
        real.write_bytes(conteudo.encode("utf-8") if isinstance(conteudo, str) else conteudo)
        os.chmod(real, modo)
        if mtime is not None:
            os.utime(real, (mtime, mtime))
        return real

    def link(self, caminho: str, alvo: str) -> Path:
        """Cria um link simbólico. `alvo` vai como está: absoluto aponta para dentro da raiz falsa
        quando o `Leitor` o segue, e para a máquina de verdade para quem o seguir por fora."""
        real = self.caminho(caminho)
        real.parent.mkdir(parents=True, exist_ok=True)
        os.symlink(alvo, real)
        return real

    def permissoes(self, caminho: str, modo: int) -> None:
        os.chmod(self.caminho(caminho), modo)

    def conteudo(self, caminho: str) -> bytes:
        return self.caminho(caminho).read_bytes()

    def existe(self, caminho: str) -> bool:
        return os.path.lexists(self.caminho(caminho))

    def leitor(self) -> Leitor:
        return Leitor(self, self.raiz)

    # -- consulta do registro ------------------------------------------------
    def comandos(self, nome: Optional[str] = None) -> list:
        """Chamadas de comando, na ordem (todas, ou só as de um nome)."""
        return [c for c in self.chamadas if c.tipo == "comando" and nome in (None, c.nome)]

    def efeitos_feitos(self) -> list:
        """Tudo o que alterou a máquina simulada: comandos de efeito, sinais entregues e arquivos mexidos."""
        return [c for c in self.chamadas if c.classe != "leitura"]

    # -- interface do Sistema ------------------------------------------------
    def executar(self, comando: Comando, args: Mapping, entrada: Optional[bytes] = None) -> Saida:
        if not isinstance(comando, Comando):
            raise ComandoNegado("só comandos declarados podem ser executados")
        valores = validar_parametros(comando, args)
        if bool(comando.entrada) != (entrada is not None):
            raise ParametroInvalido(f"{comando.nome}: entrada padrão não confere com a declaração")
        self.chamadas.append(Chamada("comando", comando.nome, comando.classe, valores, entrada))
        resposta = self._escolher(comando.nome, valores)
        if resposta is None or resposta.ausente:
            return Saida(-1, "", f"ferramenta ausente: {comando.nome}", ausente=True)
        saida, codigo, erro = resposta.saida, resposta.codigo, resposta.erro
        if resposta.funcao is not None:
            calculada = resposta.funcao(dict(valores), entrada)
            if isinstance(calculada, Saida):
                return calculada
            saida = calculada
        bruto = saida.encode("utf-8")
        truncada = len(bruto) > comando.max_bytes
        if truncada:
            saida = bruto[:comando.max_bytes].decode("utf-8", "replace")
        interrompido = truncada or resposta.esgotou
        return Saida(-1 if interrompido else codigo, saida, erro, truncada=truncada, esgotou=resposta.esgotou,
                     duracao_ms=resposta.duracao_ms, ok=not interrompido and codigo in comando.codigos_ok)

    def _escolher(self, nome: str, valores: Mapping) -> Optional[_Resposta]:
        candidatas = [r for r in self._respostas
                      if r.nome == nome and all(valores.get(k) == v for k, v in r.args.items())]
        temporarias = [r for r in candidatas if r.vezes is not None]
        if temporarias:
            resposta = temporarias[0]
            resposta.vezes -= 1
            if resposta.vezes == 0:
                self._respostas.remove(resposta)
            return resposta
        return max(reversed(candidatas), key=lambda r: len(r.args), default=None)

    def _falha_programada(self, operacao: str) -> None:
        for indice, (qual, erro) in enumerate(self._falhas):
            if qual == operacao:
                del self._falhas[indice]
                raise erro

    def sinalizar(self, pid: int, inicio: int, sinal: int, boot_id: str) -> None:
        """Mesmas recusas do real; sinal entregue muda o estado do processo falso e fica registrado."""
        if pid <= 1 or pid == os.getpid():
            raise EfeitoNegado("sinal", "o alvo é o init ou o próprio guardião")
        self._falha_programada("sinal")
        processo = self.processos.get(pid)
        if processo is None or processo.estado == "morto":
            raise ProcessLookupError(errno.ESRCH, "o processo não existe")
        if boot_id != self.boot_id or inicio != processo.inicio:
            raise IdentidadeDivergente(f"o processo {pid} não é mais o que foi visto; nenhum sinal enviado")
        nome = signal.Signals(sinal).name
        processo.sinais.append(nome)
        if nome == "SIGKILL":
            processo.estado = "morto"
        elif nome == "SIGSTOP":
            processo.estado = "parado"
        elif nome == "SIGTERM" and not processo.ignora_term:
            # processo parado só recebe o SIGTERM quando voltar a andar
            processo._term_pendente = processo.estado == "parado"
            processo.estado = "parado" if processo._term_pendente else "morto"
        elif nome == "SIGCONT" and processo.estado == "parado":
            processo.estado = "morto" if processo._term_pendente else "vivo"
        self.chamadas.append(Chamada("sinal", nome, "efeito", {"pid": pid, "inicio": inicio}))

    def mover(self, origem: str, destino: str, max_bytes: int) -> None:
        """Move de verdade, dentro da raiz temporária, com as mesmas recusas do real."""
        self._falha_programada("mover")
        self._disco.mover(origem, destino, max_bytes)
        self.chamadas.append(Chamada("mover", "mover", "efeito",
                                     {"origem": origem, "destino": destino, "max_bytes": max_bytes}))

    def modo_arquivo(self, caminho: str, modo: int) -> None:
        self._falha_programada("modo")
        self._disco.modo_arquivo(caminho, modo)
        self.chamadas.append(Chamada("modo", "modo_arquivo", "efeito", {"caminho": caminho, "modo": modo}))
