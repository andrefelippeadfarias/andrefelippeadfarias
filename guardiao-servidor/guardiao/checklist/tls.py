"""Checklist TLS: validade dos certificados e permissão da chave privada."""
from __future__ import annotations

from guardiao.checklist import fabricas as fb

_ERROS = (KeyError, TypeError, ValueError, AttributeError, IndexError)


def _protegido(id_, esperado, corpo):
    def verificar(foto, cfg, base):
        try:
            return corpo(foto, cfg, base)
        except _ERROS:
            return fb.resultado(id_, "erro", esperado=esperado, detalhe=fb.FORA_DO_ESPERADO)
    return verificar


def _certificados(id_, esperado, ruim, descreve):
    """Confere cada certificado; sem certificado no config é `nao_se_aplica`.

    `ruim(dados, cfg)` devolve True (ruim), False (bom) ou None (não deu para saber).
    """
    def corpo(foto, cfg, base):
        falta = fb.sem_dado(id_, foto, "certificado")
        if falta:
            return fb.resultado(id_, "erro", esperado=esperado, detalhe=falta.detalhe)
        if not cfg["arquivos"]["certificados"]:
            return fb.resultado(id_, "nao_se_aplica", "nenhum certificado no config", esperado)
        fatos = foto.de("certificado")
        if not fatos:
            return fb.resultado(id_, "erro", esperado=esperado, detalhe=fb.AUSENTE)
        ruins = []
        for f in fatos:
            decisao = ruim(f.dados, cfg)
            if decisao is None:
                return fb.resultado(id_, "erro", esperado=esperado, detalhe=f"{fb.SEM_SABER}: {f.chave}")
            if decisao:
                ruins.append(f)
        if ruins:
            nomes = "; ".join(descreve(f) for f in ruins[:fb.MAX_DESCRITOS])
            return fb.resultado(id_, "falhou", f"{nomes} ({len(ruins)} no total)", esperado)
        return fb.resultado(id_, "passou", f"{len(fatos)} conferidos", esperado)
    return _protegido(id_, esperado, corpo)


def _dias(fato):
    return f"{fato.chave} ({fato.dados['dias_restantes']} dias)"


verificar_tls_01 = _certificados("TLS-01", "nenhum certificado vencido",
                                 lambda d, c: d["dias_restantes"] < 0, _dias)
verificar_tls_02 = _certificados("TLS-02", "todo certificado com mais dias que arquivos.aviso_certificado_dias",
                                 lambda d, c: d["dias_restantes"] < c["arquivos"]["aviso_certificado_dias"],
                                 _dias)


def _chave_aberta(d, cfg):
    if d["chave_modo"] is None:
        return None
    # 0640 é aceito (grupo ssl-cert no Debian); escrita do grupo ou qualquer acesso de outros não.
    return bool(int(d["chave_modo"], 8) & 0o037)


verificar_tls_03 = _certificados("TLS-03", "chave privada 0600 ou 0640, sem acesso de outros", _chave_aberta,
                                 lambda f: f"{f.dados['chave_caminho'] or f.chave} ({f.dados['chave_modo']})")

VERIFICACOES = {
    "TLS-01": verificar_tls_01,
    "TLS-02": verificar_tls_02,
    "TLS-03": verificar_tls_03,
}

_RENOVAR = [
    "Veja os certificados e as datas: sudo certbot certificates",
    "Teste a renovação sem trocar nada: sudo certbot renew --dry-run",
    "Renove: sudo certbot renew && sudo systemctl reload nginx",
    "Confira que a renovação automática está ligada: systemctl list-timers | grep certbot",
    "Confira depois: sudo openssl x509 -enddate -noout -in /etc/letsencrypt/live/SEU-DOMINIO/fullchain.pem",
]

CORRECOES = {
    "TLS-01": {
        "motivo": "Com o certificado vencido, os navegadores mostram alerta de site perigoso e os visitantes "
                  "deixam de confiar no site.",
        "passos": list(_RENOVAR),
        "aviso": "",
    },
    "TLS-02": {
        "motivo": "O certificado vai vencer em poucos dias. Se a renovação automática estiver quebrada, o site "
                  "passa a dar alerta de segurança.",
        "passos": list(_RENOVAR),
        "aviso": "",
    },
    "TLS-03": {
        "motivo": "Quem lê a chave privada consegue se passar pelo seu site. Ela deve ser lida só pelo root.",
        "passos": [
            "Feche a chave: sudo chown root:root /etc/letsencrypt/live/SEU-DOMINIO/privkey.pem && "
            "sudo chmod 0600 \"$(readlink -f /etc/letsencrypt/live/SEU-DOMINIO/privkey.pem)\"",
            "Feche a pasta das chaves: sudo chmod 0700 /etc/letsencrypt/archive /etc/letsencrypt/live",
            "Recarregue o servidor web: sudo nginx -t && sudo systemctl reload nginx",
            "Confira depois: sudo stat -L -c '%a %U' /etc/letsencrypt/live/SEU-DOMINIO/privkey.pem",
        ],
        "aviso": "",
    },
}
