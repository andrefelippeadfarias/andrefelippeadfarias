"""A pasta de troca entre o vigia (root) e o painel (conta sem poderes).

Lado do vigia: `Troca` confere as pastas, publica o instantâneo e o config, grava respostas e lê a
fila de pedidos tratando cada arquivo como vindo de um desconhecido. Lado do painel: `FonteReal`
lê o que o vigia publicou e deixa pedidos. Tudo por descritor da pasta (docs/painel.md, seções 3 e 5).
Não cria pasta nenhuma; relógio e sorteio chegam por parâmetro.
"""

from __future__ import annotations

import json
import os
import pwd
import stat
from collections import deque
from pathlib import Path

from guardiao import modelos, tempo
from guardiao.painel import contrato

_O_PASTA = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_O_NOVO = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
_O_LER = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
_FOLGA_FUTURO_S = 60
_IDADE_TEMPORARIO_S = 60
_HORA_S = 3600
# Uma conta invadida pode encher a fila: o vigia nunca lista nem lê além destes tetos numa chamada.
_MAX_NOMES = 2048        # nomes da pasta vistos por chamada
_MAX_LIDOS = 64          # arquivos de pedido abertos e lidos por chamada (o resto é apagado sem ler)
# Pasta não vazia dentro da fila sai em profundidade limitada; o que sobrar fica para depois (restos).
_PROFUNDIDADE_MAX = 4
_MAX_ENTRADAS_REMOCAO = 4096


class ErroDeTroca(Exception):
    """Falha ao gravar ou ler a pasta de troca. A mensagem é curta e não traz texto de fora."""


def uid_da_conta(nome: str):
    """Número da conta pelo nome, ou None se ela não existe."""
    try:
        return pwd.getpwnam(nome).pw_uid
    except (KeyError, TypeError, ValueError):
        return None


def _escrever(fd: int, dados: bytes) -> None:
    while dados:
        dados = dados[os.write(fd, dados):]


def _ler_fd(fd: int, maximo: int) -> bytes:
    """Lê do descritor no máximo `maximo` bytes."""
    partes, total = [], 0
    while total < maximo:
        bloco = os.read(fd, min(1024 * 1024, maximo - total))
        if not bloco:
            break
        partes.append(bloco)
        total += len(bloco)
    return b"".join(partes)


def _nomes(dir_fd: int, teto: int = _MAX_NOMES) -> list:
    """Até `teto` nomes da pasta, em ordem, sem carregar uma listagem gigante inteira."""
    nomes = []
    with os.scandir(dir_fd) as entradas:
        for entrada in entradas:
            nomes.append(entrada.name)
            if len(nomes) >= teto:
                break
    return sorted(nomes)


def _apagar(nome: str, dir_fd: int) -> bool:
    """Apaga arquivo ou pasta vazia pelo nome; devolve se saiu."""
    try:
        os.unlink(nome, dir_fd=dir_fd)
        return True
    except OSError:
        pass  # pode ser pasta: tenta rmdir
    try:
        os.rmdir(nome, dir_fd=dir_fd)
        return True
    except OSError:
        return False


def _remover_dentro(fd: int, profundidade: int, orcamento: list) -> bool:
    """Esvazia a pasta aberta em `fd`, sem seguir link. Devolve se ficou vazia."""
    tudo = True
    with os.scandir(fd) as entradas:
        nomes = []
        for entrada in entradas:
            if orcamento[0] <= 0:
                return False
            orcamento[0] -= 1
            nomes.append(entrada.name)
    for nome in nomes:
        if not _remover_arvore(nome, fd, profundidade, orcamento):
            tudo = False
    return tudo


def _remover_arvore(nome: str, dir_fd: int, profundidade: int = 0, orcamento: list | None = None) -> bool:
    """Apaga `nome` (arquivo, link ou pasta com conteúdo) por descritor, até _PROFUNDIDADE_MAX níveis
    e _MAX_ENTRADAS_REMOCAO entradas. Link é só apagado, nunca seguido. Devolve se saiu."""
    if orcamento is None:
        orcamento = [_MAX_ENTRADAS_REMOCAO]
    if _apagar(nome, dir_fd):
        return True
    if profundidade >= _PROFUNDIDADE_MAX:
        return False
    try:
        fd = os.open(nome, _O_PASTA, dir_fd=dir_fd)
    except OSError:
        return False
    try:
        if not _remover_dentro(fd, profundidade + 1, orcamento):
            return False
    except OSError:
        return False
    finally:
        os.close(fd)
    try:
        os.rmdir(nome, dir_fd=dir_fd)
        return True
    except OSError:
        return False


def _gravar_em(dir_fd: int, nome: str, dados: bytes, modo: int, grupo: int = -1) -> None:
    """Temporário na pasta, fchmod, fchown do grupo, fsync e os.replace. Erro: ErroDeTroca."""
    temporario = ".tmp-" + nome
    try:
        fd = os.open(temporario, _O_NOVO, modo, dir_fd=dir_fd)
    except FileExistsError:
        # Sobra de uma gravação interrompida (a pasta é só do vigia): tira e tenta uma vez mais.
        try:
            os.unlink(temporario, dir_fd=dir_fd)
            fd = os.open(temporario, _O_NOVO, modo, dir_fd=dir_fd)
        except OSError:
            raise ErroDeTroca("não consegui criar o arquivo temporário") from None
    except OSError:
        raise ErroDeTroca("não consegui criar o arquivo temporário") from None
    try:
        try:
            os.fchmod(fd, modo)
            if grupo != -1:
                os.fchown(fd, -1, grupo)
            _escrever(fd, dados)
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(temporario, nome, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
    except OSError:
        try:
            os.unlink(temporario, dir_fd=dir_fd)
        except OSError:
            pass
        raise ErroDeTroca("não consegui gravar o arquivo") from None
    try:
        os.fsync(dir_fd)
    except OSError:
        pass


def _json(dados) -> bytes:
    try:
        return json.dumps(dados, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, RecursionError):
        raise ErroDeTroca("dados que não viram JSON") from None


class Troca:
    """Lado do vigia: publica, responde e consome a fila de pedidos."""

    def __init__(self, pasta, uid_painel: int, relogio, uid_vigia=None):
        self.pasta = Path(pasta)
        self.uid_painel = uid_painel
        self.relogio = relogio
        self.uid_vigia = os.geteuid() if uid_vigia is None else uid_vigia
        self.excedeu = False
        self.restos = False      # algo na fila que não saiu nem com a remoção em profundidade
        self._aceitos = deque()  # instantes (s) dos pedidos aceitos na última hora

    # -- conferência ---------------------------------------------------------------------------
    def _pasta_segura(self, caminho: Path, rotulo: str):
        try:
            st = os.lstat(caminho)
        except OSError:
            return f"{rotulo} não existe"
        if not stat.S_ISDIR(st.st_mode):
            return f"{rotulo} não é pasta de verdade"
        if st.st_uid != self.uid_vigia:
            return f"{rotulo} tem dono errado"
        if st.st_mode & 0o022:
            return f"{rotulo} aceita escrita de outras contas"
        return None

    def conferir(self):
        """None se as pastas conferem; senão um motivo curto."""
        saida = self.pasta / contrato.PASTA_SAIDA
        for caminho, rotulo in ((self.pasta, "a pasta de troca"), (saida, "saida/"),
                                (saida / contrato.PASTA_RESPOSTAS, "saida/respostas/")):
            motivo = self._pasta_segura(caminho, rotulo)
            if motivo:
                return motivo
        try:
            st = os.lstat(self.pasta / contrato.PASTA_PEDIDOS)
        except OSError:
            return "pedidos/ não existe"
        if not stat.S_ISDIR(st.st_mode):
            return "pedidos/ não é pasta de verdade"
        if st.st_uid != self.uid_painel:
            return "pedidos/ não é da conta do painel"
        return None

    # -- gravação ------------------------------------------------------------------------------
    def _abrir(self, *partes) -> int:
        caminho = self.pasta.joinpath(*partes)
        try:
            return os.open(caminho, _O_PASTA)
        except OSError:
            raise ErroDeTroca("pasta de troca indisponível") from None

    def _gravar(self, partes: tuple, nome: str, dados: dict) -> None:
        bruto = _json(dados)
        if len(bruto) > contrato.MAX_INSTANTANEO:
            raise ErroDeTroca("dados acima do limite")
        fd = self._abrir(*partes)
        try:
            grupo = os.fstat(fd).st_gid
            _gravar_em(fd, nome, bruto, 0o640, grupo)
        finally:
            os.close(fd)

    def publicar(self, nome: str, dados: dict) -> None:
        """Grava saida/<nome> (só o instantâneo ou o config) de forma atômica."""
        if nome not in (contrato.ARQUIVO_INSTANTANEO, contrato.ARQUIVO_CONFIG):
            raise ErroDeTroca("nome de arquivo fora do contrato")
        self._gravar((contrato.PASTA_SAIDA,), nome, dados)

    def responder(self, resposta: dict) -> None:
        """Grava saida/respostas/<id>.json; regravar o mesmo id substitui."""
        if not contrato.resposta_valida(resposta):
            raise ErroDeTroca("resposta fora do contrato")
        self._gravar((contrato.PASTA_SAIDA, contrato.PASTA_RESPOSTAS), resposta["id"] + ".json", resposta)

    def limpar_respostas(self) -> int:
        """Apaga respostas vencidas e o excedente (as mais velhas primeiro). Devolve quantas apagou."""
        try:
            fd = self._abrir(contrato.PASTA_SAIDA, contrato.PASTA_RESPOSTAS)
        except ErroDeTroca:
            return 0
        apagadas = 0
        try:
            agora = self.relogio().timestamp()
            vivas = []
            for nome in _nomes(fd, 4 * _MAX_NOMES):
                if not contrato.E_NOME_PEDIDO.fullmatch(nome):
                    continue
                try:
                    st = os.stat(nome, dir_fd=fd, follow_symlinks=False)
                except OSError:
                    continue
                if agora - st.st_mtime > contrato.VALIDADE_RESPOSTA_S:
                    apagadas += _apagar(nome, fd)
                else:
                    vivas.append((st.st_mtime_ns, nome))
            vivas.sort()
            for _, nome in vivas[:max(0, len(vivas) - contrato.MAX_RESPOSTAS)]:
                apagadas += _apagar(nome, fd)
        finally:
            os.close(fd)
        return apagadas

    # -- fila ----------------------------------------------------------------------------------
    def _abrir_fila(self):
        try:
            return os.open(self.pasta / contrato.PASTA_PEDIDOS, _O_PASTA)
        except OSError:
            return None

    def esvaziar_fila(self) -> int:
        """Apaga tudo o que houver em pedidos/. Devolve quantos itens saíram."""
        fd = self._abrir_fila()
        if fd is None:
            return 0
        try:
            apagados = 0
            for _rodada in range(64):  # fila gigante sai em rodadas; o que sobrar sai nos próximos ciclos
                try:
                    nomes = _nomes(fd)
                except OSError:
                    break
                saiu = sum(_apagar(nome, fd) for nome in nomes)
                apagados += saiu
                if not nomes or saiu == 0:
                    break
            return apagados
        finally:
            os.close(fd)

    def _ler_pedido(self, nome: str, fd_pasta: int):
        """(mtime_ns, bruto) de um arquivo da fila que passou nas conferências, ou None. Sempre apaga."""
        try:
            fd = os.open(nome, _O_LER, dir_fd=fd_pasta)
        except OSError:
            self._tirar(nome, fd_pasta)
            return None
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_uid != self.uid_painel \
                    or st.st_size > contrato.MAX_PEDIDO:
                return None
            bruto = _ler_fd(fd, contrato.MAX_PEDIDO + 1)
            if len(bruto) > contrato.MAX_PEDIDO:
                return None
            return st.st_mtime_ns, bruto
        except OSError:
            return None
        finally:
            os.close(fd)
            self._tirar(nome, fd_pasta)  # apaga antes de interpretar

    def _interpretar(self, nome: str, bruto: bytes, agora):
        try:
            pedido = modelos.json_estrito(bruto.decode("utf-8"))
        except (UnicodeDecodeError, modelos.ContratoInvalido, RecursionError):
            return None
        if not contrato.pedido_valido(pedido) or pedido["id"] + ".json" != nome:
            return None
        quando = tempo.ler(pedido["quando"])
        if quando is None:
            return None
        diferenca = (agora - quando).total_seconds()
        if diferenca > contrato.IDADE_MAX_PEDIDO_S or diferenca < -_FOLGA_FUTURO_S:
            return None
        return pedido

    def consumir(self):
        """(pedidos válidos em ordem de modificação, quantos itens foram descartados)."""
        self.excedeu = False
        self.restos = False
        fd = self._abrir_fila()
        if fd is None:
            return [], 0
        descartados = 0
        lidos = []
        try:
            agora = self.relogio()
            try:
                nomes = _nomes(fd)
            except OSError:
                return [], 0
            abertos = 0
            for nome in nomes:
                try:
                    if nome.startswith("."):
                        self._temporario(nome, fd, agora.timestamp())
                        continue
                    if not contrato.E_NOME_PEDIDO.fullmatch(nome):
                        self._tirar(nome, fd)
                        descartados += 1
                        continue
                    if abertos >= _MAX_LIDOS:  # fila cheia demais: sai sem ler, para não gastar a memória do vigia
                        self._tirar(nome, fd)
                        descartados += 1
                        self.excedeu = True
                        continue
                    abertos += 1
                    lido = self._ler_pedido(nome, fd)
                    if lido is None:
                        descartados += 1
                        continue
                    lidos.append((lido[0], nome, lido[1]))
                except Exception:  # um item ruim nunca impede os outros
                    descartados += 1
            lidos.sort(key=lambda x: (x[0], x[1]))
            pedidos = []
            instante = agora.timestamp()
            while self._aceitos and instante - self._aceitos[0] >= _HORA_S:
                self._aceitos.popleft()
            for _, nome, bruto in lidos:
                try:
                    pedido = self._interpretar(nome, bruto, agora)
                except Exception:
                    pedido = None
                if pedido is None:
                    descartados += 1
                elif len(pedidos) >= contrato.MAX_PEDIDOS_POR_CICLO or len(self._aceitos) >= contrato.MAX_PEDIDOS_HORA:
                    descartados += 1
                    self.excedeu = True
                else:
                    pedidos.append(pedido)
                    self._aceitos.append(instante)
            return pedidos, descartados
        finally:
            os.close(fd)

    def _tirar(self, nome: str, fd: int) -> None:
        """Apaga um item da fila, pasta cheia inclusive; o que não sai marca `restos`."""
        try:
            saiu = _remover_arvore(nome, fd)
        except Exception:  # noqa: BLE001 - nunca levanta por causa de um item da fila
            saiu = False
        if not saiu:
            try:
                os.stat(nome, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                return  # já não existe
            except OSError:
                pass
            self.restos = True

    @staticmethod
    def _temporario(nome: str, fd: int, agora_s: float) -> None:
        try:
            st = os.stat(nome, dir_fd=fd, follow_symlinks=False)
        except OSError:
            return
        if agora_s - st.st_mtime > _IDADE_TEMPORARIO_S:
            _apagar(nome, fd)


class FonteReal:
    """Lado do painel: lê o que o vigia publicou e deixa pedidos na fila."""

    def __init__(self, pasta, relogio, sorteio):
        self.pasta = Path(pasta)
        self.relogio = relogio
        self.sorteio = sorteio
        self._chave = None
        self._ultimo = None

    def _ler(self, *partes, maximo: int = contrato.MAX_INSTANTANEO):
        """(chave, bruto) de um arquivo regular, ou None."""
        try:
            fd = os.open(self.pasta.joinpath(*partes), _O_LER)
        except OSError:
            return None
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_size > maximo:
                return None
            return (st.st_mtime_ns, st.st_size), _ler_fd(fd, maximo + 1)
        except OSError:
            return None
        finally:
            os.close(fd)

    def instantaneo(self):
        """(dict, idade_s) do último instantâneo que conferiu, ou (None, None)."""
        lido = self._ler(contrato.PASTA_SAIDA, contrato.ARQUIVO_INSTANTANEO)
        if lido is not None and lido[0] != self._chave:
            self._chave = lido[0]
            bruto = lido[1]
            if len(bruto) <= contrato.MAX_INSTANTANEO:
                try:
                    dados = json.loads(bruto.decode("utf-8"))
                except (UnicodeDecodeError, ValueError, RecursionError):
                    dados = None
                if dados is not None and contrato.conferir_instantaneo(dados) == []:
                    self._ultimo = dados
        if self._ultimo is None:
            return None, None
        gerado = tempo.ler(self._ultimo.get("gerado_em"))
        if gerado is None:
            return self._ultimo, 0.0
        return self._ultimo, max(0.0, (self.relogio() - gerado).total_seconds())

    def config(self):
        """{"config": ..., "config_sha": ...} publicado pelo vigia, ou None."""
        lido = self._ler(contrato.PASTA_SAIDA, contrato.ARQUIVO_CONFIG)
        if lido is None:
            return None
        try:
            dados = json.loads(lido[1].decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError):
            return None
        if isinstance(dados, dict) and set(dados) == {"config", "config_sha"}:
            return dados
        return None

    def deixar(self, comando: str, argumentos: dict) -> str:
        """Grava um pedido em pedidos/ e devolve o id. Erro: ErroDeTroca."""
        pedido = {"id": self.sorteio(16).hex(), "comando": comando, "argumentos": argumentos,
                  "quando": tempo.iso(self.relogio())}
        if not contrato.pedido_valido(pedido):
            raise ErroDeTroca("pedido fora do contrato")
        bruto = _json(pedido)
        if len(bruto) > contrato.MAX_PEDIDO:
            raise ErroDeTroca("pedido acima do limite")
        try:
            fd_pasta = os.open(self.pasta / contrato.PASTA_PEDIDOS, _O_PASTA)
        except OSError:
            raise ErroDeTroca("pasta de pedidos indisponível") from None
        temporario = "." + pedido["id"] + ".tmp"
        try:
            try:
                fd = os.open(temporario, _O_NOVO, 0o600, dir_fd=fd_pasta)
            except OSError:
                raise ErroDeTroca("não consegui criar o pedido") from None
            try:
                try:
                    _escrever(fd, bruto)
                    os.fsync(fd)
                finally:
                    os.close(fd)
                os.replace(temporario, pedido["id"] + ".json", src_dir_fd=fd_pasta, dst_dir_fd=fd_pasta)
            except OSError:
                try:
                    os.unlink(temporario, dir_fd=fd_pasta)
                except OSError:
                    pass
                raise ErroDeTroca("não consegui gravar o pedido") from None
        finally:
            os.close(fd_pasta)
        return pedido["id"]

    def respostas(self, ids) -> list:
        """As respostas válidas que já existem para esses ids."""
        achadas = []
        for id_ in ids:
            if not isinstance(id_, str) or not contrato.E_ID_PEDIDO.fullmatch(id_):
                continue
            lido = self._ler(contrato.PASTA_SAIDA, contrato.PASTA_RESPOSTAS, id_ + ".json", maximo=contrato.MAX_PEDIDO)
            if lido is None:
                continue
            try:
                dados = json.loads(lido[1].decode("utf-8"))
            except (UnicodeDecodeError, ValueError, RecursionError):
                continue
            if contrato.resposta_valida(dados) and dados["id"] == id_:
                achadas.append(dados)
        return achadas
