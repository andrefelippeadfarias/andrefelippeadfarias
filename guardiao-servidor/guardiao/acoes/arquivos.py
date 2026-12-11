"""Quarentena de arquivo de pasta de upload, e a restauração idêntica (o desfazer).

O alvo é sempre o caminho seguro (codificado); o de verdade só aparece na hora de tocar o
disco. O diário guarda o caminho seguro, o SHA-256 e as permissões de antes; nunca o conteúdo.

Só a recusa que vem da origem (o arquivo do invasor) leva a marca "alvo: "; recusa do destino,
da pasta da quarentena ou da configuração é falha do mecanismo e conta para o disjuntor.
"""

from __future__ import annotations

import os

from guardiao import higiene, principal, sistema
from guardiao.acoes import motivos
from guardiao.sistema import PASTA_QUARENTENA, CaminhoRecusado, EfeitoNegado, ErroSistema

MEBI = 1024 * 1024
LIDOS_DO_DIARIO = 5000
SEM_EXECUCAO_NEM_OUTROS = 0o660   # na quarentena: tira execução e tudo de "outros"
MODO_RESTAURADO = 0o644           # na volta: sem execução e sem escrita para grupo e outros
DA_ORIGEM = (FileNotFoundError, NotADirectoryError, CaminhoRecusado)  # o que a origem provoca


def _registrar(amb, registro: str, acao, motivo: str = "", **campos) -> str:
    amb.diario.registrar(registro, acao=acao.para_dict(), motivo=motivo, **campos)
    return registro


def _max_bytes(amb) -> int:
    return int(amb.cfg["quarentena"]["tamanho_max_mb"]) * MEBI


def destino_de(acao) -> str:
    """Onde o arquivo da ação fica guardado (o id da ação é ac-<12 hex>: seguro como nome)."""
    return f"{PASTA_QUARENTENA}/{acao.id}"


def _na_pasta_upload(caminho: str, pastas) -> bool:
    return any(caminho.startswith(p.rstrip("/") + "/") for p in pastas)


def _garantir_pasta_quarentena(amb) -> None:
    """A pasta da quarentena é do guardião; nasce 0700 se ainda não existe (dentro da raiz do ambiente)."""
    pasta = os.path.join(str(amb.raiz), PASTA_QUARENTENA.lstrip("/"))
    os.makedirs(pasta, mode=0o700, exist_ok=True)


def _motivo_os(e: OSError, verbo: str) -> str:
    if isinstance(e, FileExistsError):
        return "o destino já existe; nada foi sobrescrito"
    return f"o sistema recusou {verbo} ({type(e).__name__})"


def _destino_sadio(amb, destino: str) -> bool:
    """A pasta da quarentena é pasta de verdade e o destino ainda não existe (qualquer dúvida: não)."""
    try:
        if amb.leitor.estado(PASTA_QUARENTENA).tipo != "pasta":
            return False
    except Exception:  # noqa: BLE001 - pasta sumida ou ilegível é defeito do guardião (REV5-03)
        return False
    try:
        amb.leitor.estado(destino)
    except FileNotFoundError:
        return True
    except Exception:  # noqa: BLE001 - qualquer outra resposta é dúvida sobre o destino
        return False
    return False


def _motivo_quarentena(e: BaseException, verbo: str, origem_suspeita: bool = True) -> str:
    """Como `_motivo_os`, mas marca como do alvo o que o alvo provoca: sumiu, link, hard link, troca.

    `origem_suspeita` falso (o destino não está sadio) tira a marca: a falha é do mecanismo.
    """
    if origem_suspeita and isinstance(e, DA_ORIGEM):
        return motivos.marcar(_motivo_os(e, verbo))
    if isinstance(e, OSError):
        return _motivo_os(e, verbo)
    return f"o sistema recusou {verbo} ({type(e).__name__})"


def quarentena(amb, acao) -> str:
    """Confere o arquivo pelo Leitor, move para a quarentena e tira as permissões perigosas."""
    _registrar(amb, "intencao", acao)
    try:
        origem = higiene.caminho_real(acao.alvo["caminho"])
    except ValueError:
        return _registrar(amb, "falhou", acao, motivos.marcar("caminho fora da forma codificada"))
    efeitos = principal.efeitos_do_modo(amb)
    if "arquivo_quarentena" not in efeitos.permitidos:
        return _registrar(amb, "faria", acao, f"quarentena não é permitida no modo {principal.modo_efetivo(amb)}")
    if not _na_pasta_upload(origem, efeitos.pastas_upload):
        return _registrar(amb, "falhou", acao, motivos.marcar("o arquivo não está numa pasta de upload configurada"))
    teto = _max_bytes(amb)
    try:
        est = amb.leitor.estado(origem)
        if est.tipo != "arquivo":
            return _registrar(amb, "falhou", acao, motivos.marcar(f"não é arquivo regular ({est.tipo})"))
        if est.tamanho > teto:
            return _registrar(amb, "falhou", acao, motivos.marcar("arquivo maior que quarentena.tamanho_max_mb"))
        sha = amb.leitor.resumo(origem, teto)
    except OSError as e:
        return _registrar(amb, "falhou", acao, _motivo_quarentena(e, "a leitura"))
    antes = {"modo": est.modo, "uid": est.uid, "gid": est.gid, "tamanho": est.tamanho, "sha256": sha}
    destino = destino_de(acao)
    try:
        _garantir_pasta_quarentena(amb)
    except OSError as e:
        return _registrar(amb, "falhou", acao, _motivo_os(e, "preparar a quarentena"), antes=antes)
    try:
        efeitos.mover(origem, destino, "arquivo_quarentena", teto)
    except EfeitoNegado as e:
        motivo = e.motivo[:200]
        return _registrar(amb, "falhou", acao, motivos.marcar(motivo) if e.motivo == sistema.FORA_DE_UPLOAD else motivo,
                          antes=antes)
    except (ErroSistema, OSError) as e:
        da_origem = isinstance(e, DA_ORIGEM) and _destino_sadio(amb, destino)
        return _registrar(amb, "falhou", acao, _motivo_quarentena(e, "mover", da_origem), antes=antes)
    depois = {"destino": destino}
    try:
        efeitos.modo_arquivo(destino, est.modo & SEM_EXECUCAO_NEM_OUTROS, "arquivo_quarentena")
        guardado = amb.leitor.resumo(destino, teto)
    except (ErroSistema, OSError) as e:
        return _registrar(amb, "incerto", acao, f"movido, mas sem conferência ({type(e).__name__})",
                          antes=antes, depois=depois)
    if guardado != sha:
        return _registrar(amb, "divergente", acao, "o conteúdo na quarentena não confere", antes=antes, depois=depois)
    return _registrar(amb, "feito", acao, antes=antes, depois=depois)


def _guardado(amb, acao):
    """O último registro da quarentena desta ação que levou o arquivo (feito, incerto ou divergente)."""
    for r in reversed(amb.diario.ultimos(LIDOS_DO_DIARIO)):
        dados = r.get("acao") or {}
        depois = r.get("depois") or {}
        if (r.get("registro") in ("feito", "incerto", "divergente") and dados.get("id") == acao.id
                and isinstance(depois, dict) and depois.get("destino") and isinstance(r.get("antes"), dict)):
            return r
    return None


def restaurar(amb, acao, em_qualquer_modo: bool = False) -> str:
    """Desfazer: devolve o arquivo idêntico ao lugar, sem execução, e confere o SHA-256.

    Pedido do dono (`em_qualquer_modo` ou origem "dono") vale em qualquer modo.
    """
    _registrar(amb, "intencao", acao, "desfazer")
    registro = _guardado(amb, acao)
    if registro is None:
        return _registrar(amb, "falhou", acao, "quarentena desta ação não achada no diário")
    antes, destino = registro["antes"], registro["depois"]["destino"]
    if destino != destino_de(acao):
        return _registrar(amb, "falhou", acao, "destino do diário não é o da ação")
    try:
        origem = higiene.caminho_real(acao.alvo["caminho"])
    except ValueError:
        return _registrar(amb, "falhou", acao, "caminho fora da forma codificada")
    efeitos = principal.efeitos_do_modo(amb, em_qualquer_modo=em_qualquer_modo or acao.origem == "dono")
    if "arquivo_restaurar" not in efeitos.permitidos:
        return _registrar(amb, "faria", acao, f"restauração não é permitida no modo {principal.modo_efetivo(amb)}")
    teto = _max_bytes(amb)
    try:
        efeitos.mover(destino, origem, "arquivo_restaurar", max(teto, int(antes.get("tamanho", 0)), 1))
    except EfeitoNegado as e:
        return _registrar(amb, "falhou", acao, e.motivo[:200])
    except (ErroSistema, OSError) as e:
        return _registrar(amb, "falhou", acao, _motivo_os(e, "mover"))
    try:
        efeitos.modo_arquivo(origem, int(antes.get("modo", 0o600)) & MODO_RESTAURADO, "arquivo_restaurar")
        sha = amb.leitor.resumo(origem, max(teto, int(antes.get("tamanho", 0)), 1))
    except (ErroSistema, OSError) as e:
        return _registrar(amb, "incerto", acao, f"restaurado, mas sem conferência ({type(e).__name__})")
    if sha != antes.get("sha256"):
        return _registrar(amb, "divergente", acao, "o arquivo restaurado não é idêntico ao guardado",
                          depois={"sha256": sha})
    return _registrar(amb, "desfeito", acao, depois={"sha256": sha})


ACOES = {"quarentena_arquivo": (quarentena, restaurar)}
