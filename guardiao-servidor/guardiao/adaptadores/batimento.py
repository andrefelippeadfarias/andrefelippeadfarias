"""Aviso de queda (healthchecks.io): um sinal `batimento_ok` a cada `batimento.intervalo_s`.

O endereço (UUID) é segredo: vem de `segredos.ler_segredo(batimento.arquivo_url)` e só sai por
`rede.pedir(..., segredo=...)`. Nunca entra em fato, erro, memória nem exceção.
`sinalizar_falha` manda `batimento_falha`; a integração chama quando um adaptador crítico para.
"""
from __future__ import annotations

from guardiao import segredos, tempo
from guardiao.coletores.comum import Coleta
from guardiao.rede import RedeErro

TIPOS = ("batimento",)
UID_DONO = 0  # dono exigido do arquivo do segredo; o teste troca pelo usuário atual


def _configurado(cfg) -> str:
    """Caminho do arquivo do segredo, ou "" se o batimento está desligado."""
    if not bool((cfg.get("adaptadores") or {}).get("batimento", False)):
        return ""
    caminho = (cfg.get("batimento") or {}).get("arquivo_url") or ""
    return caminho if isinstance(caminho, str) else ""


def _mandar(rede, rota: str, caminho: str) -> None:
    """Lê o segredo e faz o pedido. Levanta SegredoInvalido ou RedeErro (nenhum dos dois carrega o valor)."""
    segredo = segredos.ler_segredo(caminho, uid_dono=UID_DONO)
    try:
        rede.pedir(rota, segredo=segredo.revelar())
    finally:
        del segredo


def sinalizar_falha(rede, cfg) -> bool:
    """Avisa o healthchecks.io de que algo crítico parou. True se o aviso foi aceito."""
    caminho = _configurado(cfg)
    if not caminho or rede is None:
        return False
    try:
        _mandar(rede, "batimento_falha", caminho)
    except (segredos.SegredoInvalido, RedeErro, OSError, ValueError):
        return False
    return True


def coletar(leitor, cfg, agora, tipos=None, memoria=None, rede=None) -> Coleta:
    c = Coleta(TIPOS, tipos, agora)
    if not c.quer("batimento"):
        return c
    caminho = _configurado(cfg)
    if not caminho:
        c.fato("batimento", "batimento", {"estado": "desligado", "ultimo_sinal": None,
                                          "ultimo_ok": None, "falhas_seguidas": None})
        return c
    if rede is None:
        c.erro("batimento", "rede indisponível")
        return c
    memoria = {} if memoria is None else memoria
    try:
        intervalo = int((cfg.get("batimento") or {}).get("intervalo_s", 60))
        ultimo = memoria.get("ultimo")
        ultimo = tempo.ler(ultimo) if isinstance(ultimo, str) else None
        falhas = memoria.get("falhas")
        falhas = falhas if isinstance(falhas, int) and not isinstance(falhas, bool) and falhas >= 0 else 0
        if ultimo is None or tempo.idade(ultimo, agora) >= intervalo:
            try:
                _mandar(rede, "batimento_ok", caminho)
            except segredos.SegredoInvalido:
                c.erro("batimento", "arquivo do segredo do batimento recusado")
                return c
            except RedeErro as e:
                falhas += 1
                memoria["ok"] = False
                memoria["motivo"] = f"falha de rede: {e.tipo}"
            else:
                falhas = 0
                memoria["ok"] = True
                memoria.pop("motivo", None)
            memoria["ultimo"] = tempo.iso(agora)
            memoria["falhas"] = falhas
            ultimo = agora
        ok = memoria.get("ok") if isinstance(memoria.get("ok"), bool) else None
        dados = {"estado": "erro" if ok is False else "ok", "ultimo_sinal": tempo.iso(ultimo),
                 "ultimo_ok": ok, "falhas_seguidas": falhas}
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        c.erro("batimento", "batimento ilegível")
        return c
    c.fato("batimento", "batimento", dados)
    return c
