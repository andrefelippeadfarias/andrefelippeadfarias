"""Checklist BKP: backup configurado, fora do servidor e em dia."""
from __future__ import annotations

from guardiao.checklist import fabricas as fb

ESPERADO_BKP_01 = "restic ou borg funcionando, com repositório fora deste servidor"


def _bkp_01(dados, cfg, base):
    if dados["estado"] in ("ausente", "desligado") or dados["ferramenta"] == "nenhuma":
        return False, f"backup {dados['estado']}, ferramenta {dados['ferramenta']}"
    if dados["estado"] == "erro":
        return False, f"{dados['ferramenta']} não respondeu"
    if dados["remoto"] is None:
        return None
    if not dados["remoto"]:
        return False, f"{dados['ferramenta']} com repositório neste servidor"
    return True, f"{dados['ferramenta']} ok, repositório remoto"


# Sem backup nenhum (ou ferramenta ausente) é falha: o backup não é opcional para este item.
verificar_bkp_01 = fb.um_fato("BKP-01", "backup", None, _bkp_01, ESPERADO_BKP_01)

ESPERADO_BKP_02 = "último backup com no máximo backup.idade_max_h horas"


def _bkp_02(foto, cfg, base):
    falta = fb.sem_dado("BKP-02", foto, "backup")
    if falta:
        return fb.resultado("BKP-02", "erro", esperado=ESPERADO_BKP_02, detalhe=falta.detalhe)
    fato = foto.um("backup")
    if fato is None:
        return fb.resultado("BKP-02", "erro", esperado=ESPERADO_BKP_02, detalhe=fb.AUSENTE)
    d = fato.dados
    if d["estado"] in ("ausente", "desligado") or d["ferramenta"] == "nenhuma":
        # BKP-01 já acusa a falta de backup; aqui não há idade para medir.
        return fb.resultado("BKP-02", "nao_se_aplica", f"backup {d['estado']}", ESPERADO_BKP_02)
    if d["estado"] == "erro":
        return fb.resultado("BKP-02", "erro", esperado=ESPERADO_BKP_02, detalhe="consulta ao backup falhou")
    if d["idade_h"] is None:
        return fb.resultado("BKP-02", "falhou", "nenhum backup feito", ESPERADO_BKP_02)
    idade, maximo = d["idade_h"], cfg["backup"]["idade_max_h"]
    if isinstance(idade, bool) or not isinstance(idade, int):
        raise TypeError("idade_h deve ser inteiro")
    return fb.resultado("BKP-02", "passou" if idade <= maximo else "falhou", f"{idade} horas", ESPERADO_BKP_02)


def verificar_bkp_02(foto, cfg, base):
    try:
        return _bkp_02(foto, cfg, base)
    except (KeyError, TypeError, ValueError, AttributeError):
        return fb.resultado("BKP-02", "erro", esperado=ESPERADO_BKP_02, detalhe=fb.FORA_DO_ESPERADO)


VERIFICACOES = {
    "BKP-01": verificar_bkp_01,
    "BKP-02": verificar_bkp_02,
}

CORRECOES = {
    "BKP-01": {
        "motivo": "Sem backup fora do servidor, um ataque de sequestro de dados, um erro ou a perda do disco "
                  "apagam tudo de vez. A cópia precisa ficar em outro lugar.",
        "passos": [
            "Instale o restic: sudo apt update && sudo apt install -y restic",
            "Crie o repositório em outro servidor ou serviço: sudo restic -r sftp:USUARIO@OUTRO-SERVIDOR:/srv/restic init",
            "Faça o primeiro backup: sudo restic -r sftp:USUARIO@OUTRO-SERVIDOR:/srv/restic backup /etc /var/www /home /root",
            "Agende todo dia: sudo crontab -e e acrescente a linha "
            "30 3 * * * restic -r sftp:USUARIO@OUTRO-SERVIDOR:/srv/restic --password-file /root/.restic-senha "
            "backup /etc /var/www /home /root",
            "Informe ao guardião em backup.ferramenta, backup.repositorio e backup.arquivo_senha: "
            "sudo nano /etc/guardiao/config.json",
            "Confira depois: sudo restic -r sftp:USUARIO@OUTRO-SERVIDOR:/srv/restic snapshots",
        ],
        "aviso": "",
    },
    "BKP-02": {
        "motivo": "O último backup está velho: se algo der errado hoje, o que mudou desde então se perde.",
        "passos": [
            "Veja quando foi o último: sudo restic -r SEU-REPOSITORIO snapshots --latest 1 "
            "(no borg: sudo borg list --last 1 SEU-REPOSITORIO)",
            "Veja se o agendamento roda: sudo crontab -l e sudo journalctl -u cron --since yesterday | grep -i restic",
            "Rode um backup agora: sudo restic -r SEU-REPOSITORIO --password-file /root/.restic-senha backup /etc /var/www /home /root",
            "Confira depois: sudo restic -r SEU-REPOSITORIO snapshots --latest 1",
        ],
        "aviso": "",
    },
}
