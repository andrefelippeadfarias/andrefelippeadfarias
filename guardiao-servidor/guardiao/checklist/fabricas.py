"""Fábricas de verificações do checklist.

Cada fábrica devolve uma função `verificar(foto, cfg, base) -> modelos.Resultado`, pura.
Nenhuma levanta exceção por dado estranho: vira veredito `erro`.
"""
from __future__ import annotations

from typing import Callable

from guardiao import higiene, modelos

LIMITE_CAMPO = 200
LIMITE_DETALHE = 400
MAX_DESCRITOS = 5

NAO_COLETADO = "{} não coletado"
FORA_DO_ESPERADO = "dado fora do esperado"
SEM_SABER = "não foi possível saber"
SEM_BASE = "sem linha de base aprovada"
AUSENTE = "fato não encontrado"

_ERROS_DE_DADO = (KeyError, TypeError, ValueError, AttributeError, IndexError)


def _veredito_valido(veredito: str) -> str:
    if veredito not in modelos.VEREDITOS:
        raise ValueError(f"veredito inválido: {veredito!r}")
    return veredito


def resultado(id_, veredito, encontrado="", esperado="", detalhe="") -> modelos.Resultado:
    """Resultado com a gravidade do catálogo e os textos limpos e cortados."""
    item = modelos.do_catalogo("verificacoes", id_)
    return modelos.Resultado(
        id=id_,
        veredito=veredito,
        gravidade=item["gravidade"],
        encontrado=higiene.limpar(encontrado, LIMITE_CAMPO),
        esperado=higiene.limpar(esperado, LIMITE_CAMPO),
        detalhe=higiene.limpar(detalhe, LIMITE_DETALHE),
    )


def sem_dado(id_, foto, *tipos):
    """Resultado `erro` se algum tipo não foi coletado; None se todos foram."""
    for tipo in tipos:
        if not foto.coletado(tipo):
            return resultado(id_, "erro", detalhe=NAO_COLETADO.format(tipo))
    return None


def _protegido(id_, esperado, corpo):
    def verificar(foto, cfg, base):
        try:
            return corpo(foto, cfg, base)
        except _ERROS_DE_DADO:
            return resultado(id_, "erro", esperado=esperado, detalhe=FORA_DO_ESPERADO)
    return verificar


def um_fato(id_, tipo, chave, decide: Callable, esperado, ausente="erro"):
    """Decide sobre um fato. `decide(dados, cfg, base)` devolve (ok, encontrado), ou None para "não sei"."""
    _veredito_valido(ausente)

    def corpo(foto, cfg, base):
        falta = sem_dado(id_, foto, tipo)
        if falta:
            return resultado(id_, "erro", esperado=esperado, detalhe=falta.detalhe)
        fato = foto.um(tipo, chave)
        if fato is None:
            return resultado(id_, ausente, esperado=esperado, detalhe=AUSENTE if ausente == "erro" else "")
        decisao = decide(fato.dados, cfg, base)
        if decisao is None:
            return resultado(id_, "erro", esperado=esperado, detalhe=SEM_SABER)
        ok, encontrado = decisao
        if not isinstance(ok, bool):
            raise TypeError("decide deve devolver bool")
        return resultado(id_, "passou" if ok else "falhou", str(encontrado), esperado)
    return _protegido(id_, esperado, corpo)


def campo_em(id_, tipo, chave, campo, aceitos, esperado, ausente="erro"):
    """Passa se dados[campo] está em `aceitos`."""
    aceitos = tuple(aceitos)

    def decide(dados, cfg, base):
        valor = dados[campo]
        if valor is None:
            return None
        return valor in aceitos, str(valor)
    return um_fato(id_, tipo, chave, decide, esperado, ausente)


def _numero(valor):
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise TypeError("esperado número")
    return valor


def _limite(limite, cfg):
    return _numero(limite(cfg) if callable(limite) else limite)


def campo_max(id_, tipo, chave, campo, maximo, esperado, ausente="erro"):
    """Passa se dados[campo] <= maximo (número ou função (cfg) -> número)."""
    def decide(dados, cfg, base):
        valor = dados[campo]
        if valor is None:
            return None
        return _numero(valor) <= _limite(maximo, cfg), str(valor)
    return um_fato(id_, tipo, chave, decide, esperado, ausente)


def campo_min(id_, tipo, chave, campo, minimo, esperado, ausente="erro"):
    """Passa se dados[campo] >= minimo (número ou função (cfg) -> número)."""
    def decide(dados, cfg, base):
        valor = dados[campo]
        if valor is None:
            return None
        return _numero(valor) >= _limite(minimo, cfg), str(valor)
    return um_fato(id_, tipo, chave, decide, esperado, ausente)


def _lista(fatos, descreve) -> str:
    nomes = [higiene.limpar(descreve(f), 60) for f in fatos[:MAX_DESCRITOS]]
    return f"{'; '.join(nomes)} ({len(fatos)} no total)"


def _filtro(id_, tipo, achar_ruins, esperado, descreve, vazio):
    _veredito_valido(vazio)

    def corpo(foto, cfg, base):
        falta = sem_dado(id_, foto, tipo)
        if falta:
            return resultado(id_, "erro", esperado=esperado, detalhe=falta.detalhe)
        fatos = foto.de(tipo)
        if not fatos:
            return resultado(id_, vazio, "nenhum", esperado)
        ruins = [f for f in fatos if achar_ruins(f.dados, cfg, base)]
        if ruins:
            return resultado(id_, "falhou", _lista(ruins, descreve), esperado)
        return resultado(id_, "passou", f"{len(fatos)} conferidos", esperado)
    return _protegido(id_, esperado, corpo)


def nenhum(id_, tipo, ruim: Callable, esperado, descreve: Callable, vazio="passou"):
    """Falha se algum fato do tipo é ruim(dados, cfg, base)."""
    return _filtro(id_, tipo, lambda d, c, b: bool(ruim(d, c, b)), esperado, descreve, vazio)


def todos(id_, tipo, bom: Callable, esperado, descreve: Callable, vazio="nao_se_aplica"):
    """Falha se algum fato do tipo não é bom(dados, cfg, base)."""
    return _filtro(id_, tipo, lambda d, c, b: not bom(d, c, b), esperado, descreve, vazio)


def sshd(id_, opcao, aceitos, esperado):
    """Opção efetiva do sshd; `aceitos` é tupla de textos ou função (valor) -> bool."""
    if callable(aceitos):
        aprova = aceitos
    else:
        conjunto = tuple(str(a).lower() for a in aceitos)
        aprova = lambda valor: valor.lower() in conjunto  # noqa: E731

    def decide(dados, cfg, base):
        valor = dados["valor"]
        if not isinstance(valor, str):
            raise TypeError("valor do sshd deve ser texto")
        return bool(aprova(valor)), valor
    return um_fato(id_, "sshd_opcao", opcao.lower(), decide, esperado, "erro")


def sysctl(id_, chave, aceitos, esperado):
    """Valor de um sysctl. `aceitos`: textos (comparam com `valor`), inteiros (com `inteiro`)
    ou função (valor_texto) -> bool. Chave ausente ou nula no kernel: `nao_se_aplica`."""
    def decide(dados, cfg, base):
        valor = dados["valor"]
        if valor is None:
            return "nao_se_aplica"
        if not isinstance(valor, str):
            raise TypeError("valor do sysctl deve ser texto")
        if callable(aceitos):
            return bool(aceitos(valor)), valor
        inteiro = dados.get("inteiro")
        for a in aceitos:
            if isinstance(a, bool):
                raise TypeError("aceito inválido")
            if isinstance(a, int) and inteiro == a and not isinstance(inteiro, bool):
                return True, valor
            if isinstance(a, str) and valor.strip() == a:
                return True, valor
        return False, valor

    def corpo(foto, cfg, base):
        fato = foto.um("sysctl", chave)
        if foto.coletado("sysctl") and fato is not None:
            decisao = decide(fato.dados, cfg, base)
            if decisao == "nao_se_aplica":
                return resultado(id_, "nao_se_aplica", "chave ausente neste kernel", esperado)
        return interno(foto, cfg, base)

    interno = um_fato(id_, "sysctl", chave, decide, esperado, "nao_se_aplica")
    return _protegido(id_, esperado, corpo)


def com_base(id_, tipo, funcao: Callable):
    """Verificação que compara com a linha de base: sem base aprovada é `erro`."""
    def corpo(foto, cfg, base):
        falta = sem_dado(id_, foto, tipo)
        if falta:
            return falta
        if base is None:
            return resultado(id_, "erro", detalhe=SEM_BASE)
        res = funcao(foto, cfg, base)
        if not isinstance(res, modelos.Resultado) or res.id != id_:
            raise TypeError("a função deve devolver o Resultado deste id")
        return res
    return _protegido(id_, "", corpo)
