"""Checklist INT: proteções de intrusão (banidor de força bruta, auditd, AppArmor)."""
from __future__ import annotations

from guardiao.checklist import fabricas as fb

_ERROS = (KeyError, TypeError, ValueError, AttributeError, IndexError)
CHAVES_AUDITD = ("guardiao_isca", "guardiao_sensivel")


def _protegido(id_, esperado, corpo):
    def verificar(foto, cfg, base):
        try:
            return corpo(foto, cfg, base)
        except _ERROS:
            return fb.resultado(id_, "erro", esperado=esperado, detalhe=fb.FORA_DO_ESPERADO)
    return verificar


_ESPERADO_01 = "fail2ban ativo, ou CrowdSec com o bloqueador ativo, ou o guardião em proteger"


def _int_01(foto, cfg, base):
    falta = fb.sem_dado("INT-01", foto, "protecao")
    if falta:
        return fb.resultado("INT-01", "erro", esperado=_ESPERADO_01, detalhe=falta.detalhe)

    def ativa(nome):
        fato = foto.um("protecao", nome)
        return fato is not None and fato.dados["ativa"] is True

    if ativa("fail2ban"):
        return fb.resultado("INT-01", "passou", "fail2ban ativo", _ESPERADO_01)
    if ativa("crowdsec") and ativa("crowdsec_bloqueador"):
        return fb.resultado("INT-01", "passou", "CrowdSec e bloqueador ativos", _ESPERADO_01)
    achado = "CrowdSec ativo sem bloqueador" if ativa("crowdsec") else "nenhum banidor ativo"
    if not foto.coletado("guardiao"):
        return fb.resultado("INT-01", "erro", achado, _ESPERADO_01, fb.NAO_COLETADO.format("guardiao"))
    guardiao = foto.um("guardiao")
    if guardiao is not None and guardiao.dados["modo"] == "proteger":
        return fb.resultado("INT-01", "passou", "o guardião bloqueia em modo proteger", _ESPERADO_01)
    return fb.resultado("INT-01", "falhou", achado, _ESPERADO_01)


verificar_int_01 = _protegido("INT-01", _ESPERADO_01, _int_01)


def _int_02(d, cfg, base):
    if d["estado"] == "erro":
        return None
    if d["estado"] != "ok":
        return False, f"auditd {d['estado']}"
    if d["regras_guardiao"] is None:
        return None
    faltam = [c for c in CHAVES_AUDITD if c not in d["chaves"]]
    if d["regras_guardiao"] < 1 or faltam:
        return False, f"{d['regras_guardiao']} regras do guardião; faltam: {', '.join(faltam) or 'nenhuma'}"
    return True, f"{d['regras_guardiao']} regras do guardião"


verificar_int_02 = fb.um_fato("INT-02", "auditd", None, _int_02,
                              "auditd ok, com as regras guardiao_isca e guardiao_sensivel carregadas")


def _int_03(d, cfg, base):
    if not d["disponivel"]:
        return False, "aa-status não respondeu (AppArmor ausente?)"
    if not d["ativo"]:
        return False, "AppArmor desligado"
    if d["perfis_impostos"] < 1:
        return False, "ativo, mas nenhum perfil imposto"
    return True, f"ativo, {d['perfis_impostos']} perfis impostos"


verificar_int_03 = fb.um_fato("INT-03", "apparmor", None, _int_03, "AppArmor ativo com perfis impostos")


VERIFICACOES = {"INT-01": verificar_int_01, "INT-02": verificar_int_02, "INT-03": verificar_int_03}

CORRECOES = {
    "INT-01": {
        "motivo": "Robôs tentam senhas no SSH o dia todo. Um banidor bloqueia quem erra demais.",
        "passos": ["sudo apt install -y fail2ban",
                   "printf '[sshd]\\nenabled = true\\n' | sudo tee /etc/fail2ban/jail.d/sshd.local",
                   "sudo systemctl enable --now fail2ban",
                   "sudo fail2ban-client status sshd"],
        "aviso": ("Antes, garanta que o seu IP não vai ser banido: ponha-o em ignoreip no "
                  "/etc/fail2ban/jail.d/sshd.local. Mantenha uma sessão aberta e teste o login em outra janela.")},
    "INT-02": {
        "motivo": "O auditd anota quem mexe em arquivos sensíveis. O guardião usa essas anotações para notar invasões.",
        "passos": ["sudo apt install -y auditd",
                   "sudo systemctl enable --now auditd",
                   "Reinstale as regras do guardião (veja a instalação do guardião) e rode: sudo augenrules --load",
                   "sudo auditctl -l | grep guardiao_"],
        "aviso": ""},
    "INT-03": {
        "motivo": "O AppArmor limita o que cada programa pode fazer. Se um serviço for invadido, o estrago fica menor.",
        "passos": ["sudo apt install -y apparmor apparmor-utils",
                   "sudo systemctl enable --now apparmor",
                   "sudo aa-status"],
        "aviso": ""},
}
