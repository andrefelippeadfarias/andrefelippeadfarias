"""O que um detector pode consultar além da fotografia: a linha de base, o ciclo anterior e o passado recente.

Detectores são funções puras `detectar_<id>(foto, cfg, agora, ctx)`. O `Contexto` é só
leitura: quem o monta e atualiza é `vigia/correlacao.py`, nunca o detector.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping, Optional


@dataclass(frozen=True)
class Contexto:
    """Memória de leitura dos detectores.

    - `base`: os `fatos` da linha de base APROVADA, `{tipo: {chave: dados}}`. None quando
      não há base aprovada. Base não aprovada nunca chega aqui.
    - `anterior`: os fatos de natureza `estado` do ciclo anterior, na mesma forma
      `{tipo: {chave: dados}}`. Vazio no primeiro ciclo.
    - `historico`: fatos de natureza `evento` de ciclos anteriores que ainda estão dentro
      da janela de memória do vigia, do mais antigo ao mais novo.
    - `memoria`: o que o vigia aprendeu, só leitura. Chaves fixas:
        `ips_admin`  {ip: instante ISO do último login por chave de um administrador}
        `boot_id`    boot_id do ciclo anterior ("" no primeiro ciclo)
        `recentes`   tupla de {"detector", "quando", "gravidade"} dos eventos emitidos há até 3600 s
                     (os do ciclo anterior para trás), do mais antigo ao mais novo
        `lenta`      {"AAAA-MM-DDTHH" (UTC): {"ssh": {ip: n}, "wp": {ip: n}}}: tentativas de senha por hora
                     e por IP canônico (ssh_falha e web_total.wp_login_ips dos ciclos anteriores), até 24 h
    """

    base: Optional[Mapping] = None
    anterior: Mapping = field(default_factory=dict)
    historico: tuple = ()
    memoria: Mapping = field(default_factory=dict)

    # ---- linha de base ----
    def tem_base(self, tipo: str) -> bool:
        """Há base aprovada E ela cobre este tipo? Sem isso, detector que compara com a base não emite nada."""
        return self.base is not None and tipo in self.base

    def na_base(self, tipo: str, chave: str):
        """`dados` aprovados deste fato, ou None se não está na base (ou não há base para o tipo)."""
        if not self.tem_base(tipo):
            return None
        return self.base[tipo].get(chave)

    def novos(self, foto, tipo: str) -> tuple:
        """Fatos do tipo na fotografia cuja chave não está na base. Vazio se não há base para o tipo."""
        if not self.tem_base(tipo):
            return ()
        aprovados = self.base[tipo]
        return tuple(f for f in foto.de(tipo) if f.chave not in aprovados)

    def mudados(self, foto, tipo: str, campos) -> tuple:
        """Pares (fato, dados_da_base) em que algum dos `campos` difere do aprovado. Fato novo não entra."""
        if not self.tem_base(tipo):
            return ()
        pares = []
        for f in foto.de(tipo):
            antes = self.base[tipo].get(f.chave)
            if antes is not None and any(f.dados.get(c) != antes.get(c) for c in campos):
                pares.append((f, antes))
        return tuple(pares)

    # ---- ciclo anterior ----
    def antes(self, tipo: str, chave: str):
        """`dados` deste fato no ciclo anterior, ou None."""
        return self.anterior.get(tipo, {}).get(chave)

    # ---- passado recente ----
    def eventos(self, foto, tipo: str) -> tuple:
        """Histórico do tipo seguido dos fatos da fotografia, em ordem de `quando`, sem repetir chave."""
        vistos, saida = set(), []
        for f in sorted((*[h for h in self.historico if h.tipo == tipo], *foto.de(tipo)), key=lambda x: x.quando):
            if f.chave not in vistos:
                vistos.add(f.chave)
                saida.append(f)
        return tuple(saida)
