"""Disco de estado do guardião: trava, estado atômico, diário encadeado e fila de pedidos.

Tudo mora na pasta de dados (`/var/lib/guardiao`), com pastas 0700 e arquivos
0600. Nada aqui lê o relógio do sistema: o instante vem de `relogio()`, uma
função sem argumentos que devolve `datetime` com fuso.

- `Trava`: exclusão entre processos por `flock`; o kernel solta se o processo morrer.
- `Armazem`: estado em JSON com gravação atômica e cópia `.bak`; avisa quando recuperou.
- `Diario`: JSONL só de acréscimo, cada linha presa à anterior por SHA-256.
- `Pedidos`: fila em pasta; a linha de comando e o Telegram deixam, o daemon consome.
- `gravar_lista`: arquivo de texto privado, uma linha por item (a lista de arquivos do YARA).
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import shutil
import stat
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable, Optional

GENESE = "0" * 64                 # `anterior` do primeiro registro de todos
CAMPOS_DIARIO = ("seq", "ts", "ciclo", "registro", "acao", "antes", "depois", "motivo", "anterior")
CAMPOS_PEDIDO = ("comando", "argumentos", "origem", "quando")
ORIGENS_DE_CONTENCAO = frozenset({"bak", "perdido"})  # `Armazem.carregar` devolveu isto: entrar em contenção
MAX_LINHA = 32 * 1024
_CAUDA = 4 * MAX_LINHA            # quanto do fim do arquivo é lido para achar a última linha
_MAX_ESTADO = 64 * 1024 * 1024
_FORMATO = "%Y-%m-%dT%H:%M:%SZ"
_O_SEGURO = os.O_CLOEXEC | os.O_NOFOLLOW
_NOME_LISTA = re.compile(r"[a-z0-9][a-z0-9_-]{0,40}\.txt")
_CONTROLE = re.compile(r"[\x00-\x1f\x7f]")


class ErroEstado(Exception):
    """Base dos erros deste módulo."""


class OutraExecucao(ErroEstado):
    """Outro processo segura a trava."""


class ErroDiario(ErroEstado):
    """O diário não aceitou ou não gravou o registro. Sem intenção gravada não há efeito."""


def _instante(relogio: Callable[[], datetime]) -> datetime:
    agora = relogio()
    if not isinstance(agora, datetime) or agora.tzinfo is None:
        raise ErroEstado("o relógio deve devolver datetime com fuso")
    return agora.astimezone(timezone.utc)


def _criar_pasta(pasta: Path) -> None:
    """Cria a pasta e as que faltarem acima dela, todas 0700 (o `mode` do makedirs só vale para a última)."""
    faltam, atual = [], Path(pasta)
    while not atual.exists():
        faltam.append(atual)
        atual = atual.parent
    for nova in reversed(faltam):
        try:
            os.mkdir(nova, 0o700)
        except FileExistsError:  # outro processo criou no mesmo instante
            pass
    st = os.lstat(pasta)
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.geteuid():
        raise ErroEstado(f"{pasta}: não é pasta própria (link, arquivo ou de outro dono)")
    if stat.S_IMODE(st.st_mode) & 0o077:
        os.chmod(pasta, 0o700)  # lstat acima garantiu pasta de verdade, não link


def _sincronizar_pasta(pasta: Path) -> None:
    fd = os.open(pasta, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _escrever(fd: int, dados: bytes) -> None:
    while dados:
        dados = dados[os.write(fd, dados):]


def _gravar_atomico(destino: Path, dados: bytes) -> None:
    """Arquivo temporário na mesma pasta, fsync do arquivo, rename, fsync da pasta."""
    temporario = destino.with_name("." + destino.name + ".tmp")
    fd = os.open(temporario, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | _O_SEGURO, 0o600)
    try:
        try:
            _escrever(fd, dados)
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(temporario, destino)
    except BaseException:
        try:
            os.unlink(temporario)  # não deixa resto de gravação que falhou
        except OSError:
            pass
        raise
    _sincronizar_pasta(destino.parent)


def gravar_lista(pasta, nome: str, linhas: Iterable[str]) -> str:
    """Grava um arquivo de texto 0600 com uma linha por item, de forma atômica, e devolve o caminho dele.

    É como a lista de arquivos chega ao `yr scan --scan-list` (leitura `yr_lista`), que só a lê de arquivo.
    """
    if not isinstance(nome, str) or not _NOME_LISTA.fullmatch(nome):
        raise ErroEstado("nome de lista fora do padrão")
    itens = list(linhas)
    if not itens or any(not isinstance(i, str) or not i or _CONTROLE.search(i) for i in itens):
        raise ErroEstado("a lista deve ter ao menos uma linha, todas de texto e sem caracteres de controle")
    _criar_pasta(Path(pasta))
    destino = Path(pasta) / nome
    _gravar_atomico(destino, ("\n".join(itens) + "\n").encode("utf-8"))
    return str(destino)


def _ler_limitado(caminho: Path, max_bytes: int) -> Optional[bytes]:
    """Conteúdo de arquivo regular de até `max_bytes`; None se for maior ou de outro tipo."""
    fd = os.open(caminho, os.O_RDONLY | os.O_NONBLOCK | _O_SEGURO)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size > max_bytes:
            return None
        partes = []
        while True:
            bloco = os.read(fd, 1024 * 1024)
            if not bloco:
                return b"".join(partes)
            partes.append(bloco)
    finally:
        os.close(fd)


def _json(dados) -> str:
    return json.dumps(dados, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _sha(bruto: bytes) -> str:
    return hashlib.sha256(bruto).hexdigest()


# ---------------------------------------------------------------------------
# Trava
# ---------------------------------------------------------------------------

class Trava:
    """Exclusão entre processos com `flock`. Não fica órfã: o kernel a solta quando o processo morre.

    Sem `esperar`, quem chega depois recebe `OutraExecucao`; com `esperar`, aguarda a vez.
    """

    def __init__(self, pasta, nome: str = "guardiao.trava", esperar: bool = False):
        self.caminho = Path(pasta) / nome
        self._esperar = esperar
        self._fd: Optional[int] = None

    def __enter__(self) -> "Trava":
        _criar_pasta(self.caminho.parent)
        fd = os.open(self.caminho, os.O_RDWR | os.O_CREAT | _O_SEGURO, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | (0 if self._esperar else fcntl.LOCK_NB))
        except BlockingIOError:
            os.close(fd)
            raise OutraExecucao("outra execução do guardião está em andamento") from None
        except BaseException:
            os.close(fd)
            raise
        self._fd = fd
        return self

    def __exit__(self, *exc) -> bool:
        if self._fd is not None:
            os.close(self._fd)  # fechar o descritor solta a trava
            self._fd = None
        return False


# ---------------------------------------------------------------------------
# Armazém
# ---------------------------------------------------------------------------

class Armazem:
    """Estado do guardião em um JSON, com gravação atômica e cópia da versão anterior.

    `inicial` é uma função que devolve o estado de partida (um dict com `versao`).
    """

    def __init__(self, pasta, inicial: Callable[[], dict], nome: str = "estado.json"):
        self.pasta = Path(pasta)
        _criar_pasta(self.pasta)
        self.arquivo = self.pasta / nome
        self.copia = self.pasta / (nome + ".bak")
        self._inicial = inicial
        modelo = inicial()
        if not isinstance(modelo, dict) or "versao" not in modelo:
            raise ErroEstado("o estado inicial deve ser um dict com o campo 'versao'")
        self._versao = modelo["versao"]

    def _ler(self, caminho: Path) -> tuple:
        """(situação, dados): 'ok', 'ausente' ou 'corrompido'."""
        try:
            bruto = _ler_limitado(caminho, _MAX_ESTADO)
            dados = json.loads(bruto.decode("utf-8")) if bruto is not None else None
        except FileNotFoundError:
            return "ausente", None
        except (OSError, ValueError):  # ValueError inclui JSON e UTF-8 inválidos
            return "corrompido", None
        if not isinstance(dados, dict) or dados.get("versao") != self._versao:
            return "corrompido", None
        return "ok", dados

    def carregar(self) -> tuple:
        """Devolve (estado, origem).

        origem: 'ok'; 'novo' (primeira execução); 'bak' (o principal faltou ou estava corrompido e
        valeu a cópia); 'perdido' (havia arquivo, nenhum serviu, voltou o estado inicial). Em 'bak'
        e 'perdido' (`ORIGENS_DE_CONTENCAO`) quem chama entra em contenção.
        """
        principal, copia = self._ler(self.arquivo), self._ler(self.copia)
        for (situacao, dados), origem in ((principal, "ok"), (copia, "bak")):
            if situacao == "ok":
                return {**self._inicial(), **dados}, origem
        ausentes = principal[0] == copia[0] == "ausente"
        return self._inicial(), "novo" if ausentes else "perdido"

    def salvar(self, estado: dict) -> None:
        """Grava o estado. O principal só vira `.bak` se ainda estiver íntegro, para não perder a cópia boa."""
        if not isinstance(estado, dict) or estado.get("versao") != self._versao:
            raise ErroEstado("estado sem o campo 'versao' esperado")
        try:
            dados = json.dumps(estado, ensure_ascii=False, indent=1, sort_keys=True, allow_nan=False).encode("utf-8")
        except (TypeError, ValueError) as e:
            raise ErroEstado(f"estado não é JSON ({type(e).__name__})") from None
        try:
            if self._ler(self.arquivo)[0] == "ok":
                self._guardar_copia()
            _gravar_atomico(self.arquivo, dados)
        except OSError as e:
            raise ErroEstado(f"o estado não gravou ({e.strerror or type(e).__name__})") from e

    def _guardar_copia(self) -> None:
        """A cópia troca de uma vez só: nunca existe `.bak` pela metade."""
        temporario = self.copia.with_name("." + self.copia.name + ".tmp")
        try:
            os.unlink(temporario)
        except FileNotFoundError:
            pass
        try:
            os.link(self.arquivo, temporario)  # mesmo conteúdo sem copiar; o principal novo terá outro inode
        except OSError:
            shutil.copyfile(self.arquivo, temporario)
            os.chmod(temporario, 0o600)
        try:
            os.replace(temporario, self.copia)
        finally:
            try:
                os.unlink(temporario)  # sobra se o rename falhou ou se os dois nomes já eram o mesmo arquivo
            except FileNotFoundError:
                pass


# ---------------------------------------------------------------------------
# Diário
# ---------------------------------------------------------------------------

class Diario:
    """Diário só de acréscimo, em JSONL, com cadeia de hashes.

    Cada linha é `{seq, ts, ciclo, registro, acao, antes, depois, motivo, anterior}`, e
    `anterior` é o SHA-256 da linha de cima. Ao passar de `max_bytes` o arquivo é guardado
    como `<nome>-000001.jsonl` e um novo começa, apontando para a última linha do antigo.
    `registros` é a lista fechada de valores aceitos em `registro`.
    """

    def __init__(self, pasta, registros: Iterable[str], relogio: Callable[[], datetime], nome: str = "diario",
                 max_bytes: int = 4 * 1024 * 1024, manter: int = 20):
        self.pasta = Path(pasta)
        _criar_pasta(self.pasta)
        self.nome = nome
        self.arquivo = self.pasta / f"{nome}.jsonl"
        self.ancora = self.pasta / f"{nome}.ancora"
        self._antigo = re.compile(re.escape(nome) + r"-([0-9]{6})\.jsonl")
        self._registros = frozenset(registros)
        self._relogio = relogio
        self._max_bytes = max_bytes
        self._manter = manter

    # -- escrita -------------------------------------------------------------
    def registrar(self, registro: str, acao=None, antes=None, depois=None, motivo: str = "", ciclo=0) -> dict:
        """Acrescenta um registro, com fsync, e o devolve. Levanta `ErroDiario` se não gravar."""
        if not isinstance(registro, str) or registro not in self._registros:
            raise ErroDiario("tipo de registro fora da lista aceita")
        ts = _instante(self._relogio).strftime(_FORMATO)
        try:
            with Trava(self.pasta, f"{self.nome}.trava", esperar=True):
                seq, anterior, incompleta = self._cauda()
                linha = {"seq": seq + 1, "ts": ts, "ciclo": ciclo, "registro": registro, "acao": acao,
                         "antes": antes, "depois": depois, "motivo": str(motivo), "anterior": anterior}
                try:
                    bruto = _json(linha).encode("utf-8")
                except (TypeError, ValueError):
                    raise ErroDiario("registro com valor que não é JSON") from None
                if len(bruto) > MAX_LINHA:
                    raise ErroDiario(f"registro maior que {MAX_LINHA} bytes")
                self._anexar(bruto, incompleta)
                return linha
        except OSError as e:
            raise ErroDiario(f"o diário não gravou ({e.strerror or type(e).__name__}): "
                             "sem intenção gravada não há efeito") from e

    def _anexar(self, bruto: bytes, incompleta: bool) -> None:
        """Grava a linha e só volta depois do fsync. Linha cortada por queda anterior é fechada antes."""
        try:
            tamanho = os.lstat(self.arquivo).st_size
        except FileNotFoundError:
            tamanho = 0
        if tamanho and tamanho + len(bruto) + 2 > self._max_bytes:
            self._girar()
            tamanho, incompleta = 0, False
        fd = os.open(self.arquivo, os.O_WRONLY | os.O_APPEND | os.O_CREAT | _O_SEGURO, 0o600)
        try:
            try:
                _escrever(fd, (b"\n" if incompleta and tamanho else b"") + bruto + b"\n")
                os.fsync(fd)
            except OSError:
                try:
                    os.ftruncate(fd, tamanho)  # não deixa meia linha para trás
                except OSError:
                    pass
                raise
        finally:
            os.close(fd)
        if tamanho == 0:
            _sincronizar_pasta(self.pasta)

    def _girar(self) -> None:
        """Guarda o arquivo cheio com o próximo número e apaga os mais velhos além de `manter`."""
        antigos = self._antigos()
        proximo = int(self._antigo.fullmatch(antigos[-1].name).group(1)) + 1 if antigos else 1
        os.rename(self.arquivo, self.pasta / f"{self.nome}-{proximo:06d}.jsonl")
        apagar = antigos[:max(0, len(antigos) + 1 - self._manter)]
        if apagar:
            # Antes de apagar, guarda onde a cadeia passa a começar: sem isso, cortar o início não se nota.
            restantes = self._antigos()[len(apagar):]
            primeiro = self._primeiro(restantes[0]) if restantes else None
            if primeiro is not None:
                self._gravar_ancora({"seq": primeiro["seq"], "anterior": primeiro["anterior"]})
        for velho in apagar:
            velho.unlink()

    def _gravar_ancora(self, ancora: dict) -> None:
        temporario = self.pasta / f".{self.nome}.ancora.tmp"
        try:
            os.unlink(temporario)
        except FileNotFoundError:
            pass
        fd = os.open(temporario, os.O_WRONLY | os.O_CREAT | os.O_EXCL | _O_SEGURO, 0o600)
        try:
            _escrever(fd, _json(ancora).encode("utf-8"))
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(temporario, self.ancora)
        _sincronizar_pasta(self.pasta)

    def _ler_ancora(self) -> Optional[dict]:
        try:
            fd = os.open(self.ancora, os.O_RDONLY | _O_SEGURO)
        except FileNotFoundError:
            return None
        with os.fdopen(fd, "rb") as f:
            bruto = f.read(4096)
        try:
            dados = json.loads(bruto.decode("utf-8"))
        except ValueError:
            return {}
        ok = isinstance(dados, dict) and type(dados.get("seq")) is int and isinstance(dados.get("anterior"), str)
        return dados if ok else {}

    def _primeiro(self, caminho: Path) -> Optional[dict]:
        linhas = self._linhas(caminho)[0]
        return self._registro(linhas[0]) if linhas else None

    # -- leitura -------------------------------------------------------------
    def _antigos(self) -> list:
        return sorted(p for p in self.pasta.iterdir() if self._antigo.fullmatch(p.name))

    def _arquivos(self) -> list:
        return self._antigos() + ([self.arquivo] if self.arquivo.exists() else [])

    @staticmethod
    def _linhas(caminho: Path, cauda: int = 0) -> tuple:
        """(linhas brutas, se o arquivo termina em quebra de linha). Com `cauda`, só o fim do arquivo."""
        with os.fdopen(os.open(caminho, os.O_RDONLY | _O_SEGURO), "rb") as f:
            tamanho = f.seek(0, os.SEEK_END)
            comeco = max(0, tamanho - cauda) if cauda else 0
            f.seek(comeco)
            bruto = f.read()
        linhas = bruto.split(b"\n")
        if comeco:
            linhas = linhas[1:]  # o primeiro pedaço pode ser meia linha
        completa = bruto.endswith(b"\n")
        return (linhas[:-1] if completa or not bruto else linhas), completa or not bruto

    @staticmethod
    def _registro(bruto: bytes) -> Optional[dict]:
        try:
            dados = json.loads(bruto.decode("utf-8"))
        except ValueError:
            return None
        ok = isinstance(dados, dict) and set(dados) == set(CAMPOS_DIARIO) and type(dados["seq"]) is int
        return dados if ok else None

    def _cauda(self) -> tuple:
        """(seq do último registro legível, hash da última linha, se a última linha ficou sem fim).

        No começo de tudo é (0, GENESE, False). A cadeia sempre parte dos bytes da última linha,
        mesmo ilegível: a verificação a acusa, mas o diário não trava por causa dela.
        """
        resumo, incompleta = None, False
        for caminho in reversed(self._arquivos()):
            linhas, completa = self._linhas(caminho, _CAUDA)
            if linhas and resumo is None:
                resumo, incompleta = _sha(linhas[-1]), not completa
            for bruto in reversed(linhas):
                registro = self._registro(bruto)
                if registro is not None:
                    return registro["seq"], resumo, incompleta
        return 0, resumo or GENESE, incompleta

    def cabeca(self) -> dict:
        """`{"seq", "hash"}` da última linha. Guardada fora do diário, denuncia corte no fim dele."""
        seq, resumo, _ = self._cauda()
        return {"seq": seq, "hash": resumo}

    def ultimos(self, n: int) -> list:
        """Os últimos `n` registros legíveis, do mais antigo para o mais novo."""
        achados = []
        for caminho in reversed(self._arquivos()):
            for bruto in reversed(self._linhas(caminho)[0]):
                if len(achados) >= n:
                    return achados[::-1]
                registro = self._registro(bruto)
                if registro is not None:
                    achados.append(registro)
        return achados[::-1]

    def verificar(self, cabeca: Optional[dict] = None) -> list:
        """Confere a cadeia inteira e devolve a lista de problemas (vazia: íntegro).

        Acusa linha ilegível, linha que não aponta para a de cima (alterada ou removida),
        sequência fora de ordem e tipo de registro desconhecido. Com `cabeca` (guardada de
        `cabeca()`), acusa também o corte ou a troca das últimas linhas.
        """
        problemas = []
        seq = resumo = None   # da linha de cima; seq fica None depois de linha ilegível
        legivel = 0           # seq do último registro legível
        inicio = True         # ainda não passou pela primeira linha da cadeia
        ancora = self._ler_ancora()
        if ancora == {}:
            problemas.append(f"{self.ancora.name}: âncora do início ilegível")
        for caminho in self._arquivos():
            for numero, bruto in enumerate(self._linhas(caminho)[0], 1):
                onde = f"{caminho.name}:{numero}"
                registro = self._registro(bruto)
                if inicio and registro is not None:
                    do_comeco = registro["seq"] == 1 and registro["anterior"] == GENESE
                    da_ancora = bool(ancora) and (registro["seq"], registro["anterior"]) == (ancora["seq"],
                                                                                          ancora["anterior"])
                    if not (do_comeco or da_ancora):
                        problemas.append(f"{onde}: início do diário removido (a primeira linha não é a 1 "
                                         "nem confere com a âncora guardada no giro)")
                    resumo = resumo if resumo is not None else (registro["anterior"] if da_ancora else None)
                inicio = False
                if registro is None:
                    problemas.append(f"{onde}: linha ilegível ou incompleta")
                    seq, resumo = None, _sha(bruto)
                    continue
                esperado = resumo if resumo is not None else (GENESE if registro["seq"] == 1 else None)
                if esperado is not None and registro["anterior"] != esperado:
                    problemas.append(f"{onde}: não encadeia com a linha anterior (linha alterada ou removida)")
                if seq is not None and registro["seq"] != seq + 1:
                    problemas.append(f"{onde}: sequência fora de ordem (esperado {seq + 1}, veio {registro['seq']})")
                if registro["registro"] not in self._registros:
                    problemas.append(f"{onde}: tipo de registro desconhecido")
                seq = legivel = registro["seq"]
                resumo = _sha(bruto)
        if cabeca is not None and (cabeca.get("seq"), cabeca.get("hash")) != (legivel, resumo or GENESE):
            problemas.append("o fim do diário não confere com a cabeça guardada (linhas finais removidas ou alteradas)")
        return problemas


# ---------------------------------------------------------------------------
# Pedidos
# ---------------------------------------------------------------------------

class Pedidos:
    """Fila de pedidos em pasta: um arquivo por pedido, com nome que ordena por instante.

    `comandos` é a lista fechada de pedidos aceitos. O que estiver malformado, for de
    outro dono ou não for arquivo regular vai para a subpasta `rejeitados`.
    """

    def __init__(self, pasta, relogio: Callable[[], datetime], comandos: Iterable[str], max_bytes: int = 64 * 1024):
        self.pasta = Path(pasta)
        self.rejeitados = self.pasta / "rejeitados"
        _criar_pasta(self.rejeitados)
        self._relogio = relogio
        self._comandos = frozenset(comandos)
        self._max_bytes = max_bytes
        self._conta = 0

    def deixar(self, comando: str, argumentos: Optional[dict] = None, origem: str = "cli") -> str:
        """Grava um pedido (escrita atômica) e devolve o identificador dele."""
        agora = _instante(self._relogio)
        pedido = {"comando": comando, "argumentos": argumentos or {}, "origem": origem,
                  "quando": agora.strftime(_FORMATO)}
        if not self._valido(pedido):
            raise ErroEstado("pedido recusado: comando fora da lista ou campos inválidos")
        try:
            bruto = _json(pedido).encode("utf-8")
        except (TypeError, ValueError):
            raise ErroEstado("pedido com valor que não é JSON") from None
        if len(bruto) > self._max_bytes:
            raise ErroEstado("pedido grande demais")
        self._conta += 1
        identificador = f"{agora:%Y%m%dT%H%M%S%f}-{self._conta:04d}-{_sha(bruto)[:12]}"
        try:
            _gravar_atomico(self.pasta / f"{identificador}.json", bruto)
        except OSError as e:
            raise ErroEstado(f"o pedido não gravou ({e.strerror or type(e).__name__})") from e
        return identificador

    def _valido(self, pedido) -> bool:
        return (isinstance(pedido, dict) and set(pedido) == set(CAMPOS_PEDIDO)
                and isinstance(pedido["comando"], str) and pedido["comando"] in self._comandos
                and isinstance(pedido["argumentos"], dict)
                and isinstance(pedido["origem"], str) and 0 < len(pedido["origem"]) <= 40
                and isinstance(pedido["quando"], str) and len(pedido["quando"]) == 20)

    def _ler(self, caminho: Path) -> Optional[dict]:
        """O pedido, se for arquivo regular nosso, pequeno e bem formado."""
        try:
            if os.lstat(caminho).st_uid != os.geteuid():
                return None
            bruto = _ler_limitado(caminho, self._max_bytes)
            pedido = json.loads(bruto.decode("utf-8")) if bruto is not None else None
        except (OSError, ValueError):
            return None
        return pedido if self._valido(pedido) else None

    def _rejeitar(self, caminho: Path, nome: str) -> None:
        """Tira o item da fila; se o nome já existe em `rejeitados`, usa um sufixo; se nada der, apaga."""
        for n in range(100):
            try:
                os.replace(caminho, self.rejeitados / (nome if n == 0 else f"{nome}.{n}"))
                return
            except OSError:
                continue
        try:
            os.unlink(caminho) if not stat.S_ISDIR(os.lstat(caminho).st_mode) else os.rmdir(caminho)
        except OSError:
            pass  # não trava a fila: o item fica, mas os outros pedidos seguem

    def consumir(self, limite: int = 100) -> list:
        """Lê os pedidos em ordem, remove cada um da fila e devolve a lista (com o campo `id`)."""
        nomes = sorted(n for n in os.listdir(self.pasta) if not n.startswith(".") and n != self.rejeitados.name)
        pedidos = []
        for nome in nomes[:limite]:
            caminho = self.pasta / nome
            pedido = self._ler(caminho) if nome.endswith(".json") else None
            if pedido is None:
                self._rejeitar(caminho, nome)
                continue
            os.unlink(caminho)
            pedidos.append({**pedido, "id": nome[:-len(".json")]})
        if nomes:
            _sincronizar_pasta(self.pasta)
        return pedidos
