"""Checklist PER: persistência (cron, systemd e arquivos de inicialização)."""
from __future__ import annotations

import re

from guardiao.checklist import arq
from guardiao.checklist import fabricas as fb

_ERROS = (KeyError, TypeError, ValueError, AttributeError, IndexError)

# /tmp, /var/tmp ou /dev/shm como início de um caminho (não dentro de outro nome)
_PASTA_TEMP = re.compile(r"(?:^|[\s;&|'\"=(<>`:@-])(?:/tmp|/var/tmp|/dev/shm)(?:/|\s|$|[;&|'\")`])")


def tem_pasta_temporaria(texto) -> bool:
    return isinstance(texto, str) and bool(_PASTA_TEMP.search(texto))


verificar_per_01 = arq.criticos(
    "PER-01",
    {"/etc/crontab": (0o133, 0o022, False), "/etc/cron.d": (0o133, 0o022, False),
     # no Debian a pasta é root:crontab 1730: o grupo crontab escreve por projeto
     "/var/spool/cron/crontabs": (0o002, 0o002, False)},
    "dono root, sem escrita de outros (crontab 0644, cron.d 0755)")

verificar_per_02 = fb.nenhum(
    "PER-02", "agendamento", lambda d, c, b: tem_pasta_temporaria(d["comando"]),
    "nenhum agendamento roda algo em /tmp, /var/tmp ou /dev/shm",
    lambda f: f"{f.dados['origem']} {f.dados['arquivo'] or ''} (usuário {f.dados['usuario'] or '?'})")

verificar_per_03 = fb.todos(
    "PER-03", "unidade_systemd",
    lambda d, c, b: d["modo"] is None or d["uid"] is None or (d["uid"] == 0 and not arq.modo(d["modo"]) & 0o022),
    "dono root, sem escrita de grupo e outros (0644)",
    lambda f: f"{f.dados['caminho'] or f.chave} {f.dados['modo']} uid={f.dados['uid']}")

verificar_per_04 = fb.nenhum(
    "PER-04", "unidade_systemd",
    lambda d, c, b: d["habilitada"] is True and tem_pasta_temporaria(d["exec_start"]),
    "nenhuma unidade habilitada executa algo em /tmp, /var/tmp ou /dev/shm",
    lambda f: f.chave)


def _inicializacao(id_, caminho, esperado, ruim):
    def corpo(foto, cfg, base):
        falta = fb.sem_dado(id_, foto, "arquivo_inicializacao")
        if falta:
            return fb.resultado(id_, "erro", esperado=esperado, detalhe=falta.detalhe)
        fato = foto.um("arquivo_inicializacao", caminho)
        if fato is None:
            return fb.resultado(id_, "passou", "ausente", esperado)
        d = fato.dados
        encontrado = f"{d['tamanho']} bytes" + (", executável" if d["executavel"] else "")
        return fb.resultado(id_, "falhou" if ruim(d) else "passou", encontrado, esperado)

    def verificar(foto, cfg, base):
        try:
            return corpo(foto, cfg, base)
        except _ERROS:
            return fb.resultado(id_, "erro", esperado=esperado, detalhe=fb.FORA_DO_ESPERADO)
    return verificar


verificar_per_05 = _inicializacao("PER-05", "/etc/ld.so.preload", "ausente ou vazio",
                                  lambda d: d["tamanho"] > 0)
verificar_per_06 = _inicializacao("PER-06", "/etc/rc.local", "ausente, vazio ou não executável",
                                  lambda d: d["tamanho"] > 0 and d["executavel"] is True)


VERIFICACOES = {
    "PER-01": verificar_per_01, "PER-02": verificar_per_02, "PER-03": verificar_per_03,
    "PER-04": verificar_per_04, "PER-05": verificar_per_05, "PER-06": verificar_per_06,
}

CORRECOES = {
    "PER-01": {
        "motivo": "Quem escreve nos arquivos do cron agenda comandos que rodam como root.",
        "passos": ["sudo chown root:root /etc/crontab && sudo chmod 644 /etc/crontab",
                   "sudo chown root:root /etc/cron.d && sudo chmod 755 /etc/cron.d",
                   "sudo chown root:crontab /var/spool/cron/crontabs && sudo chmod 1730 /var/spool/cron/crontabs",
                   "ls -ld /etc/crontab /etc/cron.d /var/spool/cron/crontabs"],
        "aviso": ""},
    "PER-02": {
        "motivo": "Programas legítimos não rodam de pastas temporárias. Um agendamento assim costuma ser um invasor "
                  "garantindo a volta.",
        "passos": ["Veja os agendamentos: sudo crontab -l; sudo ls -l /etc/cron.d; sudo ls /var/spool/cron/crontabs",
                   "Para a conta suspeita: sudo crontab -u NOME_DA_CONTA -e (apague a linha)",
                   "Em /etc/cron.d: sudo rm /etc/cron.d/NOME_DO_ARQUIVO",
                   "sudo grep -rn -e /tmp -e /dev/shm /etc/crontab /etc/cron.d /var/spool/cron/crontabs"],
        "aviso": ""},
    "PER-03": {
        "motivo": "Quem altera um arquivo de serviço do systemd faz o sistema rodar o programa dele como root.",
        "passos": ["sudo chown root:root /etc/systemd/system/NOME.service",
                   "sudo chmod 644 /etc/systemd/system/NOME.service",
                   "sudo systemctl daemon-reload",
                   "ls -l /etc/systemd/system/NOME.service"],
        "aviso": ""},
    "PER-04": {
        "motivo": "Um serviço que roda arquivo de pasta temporária é sinal forte de invasão.",
        "passos": ["Veja o que ele roda: systemctl cat NOME.service",
                   "sudo systemctl disable --now NOME.service",
                   "sudo rm /etc/systemd/system/NOME.service && sudo systemctl daemon-reload",
                   "systemctl list-unit-files --state=enabled"],
        "aviso": ""},
    "PER-05": {
        "motivo": "Esse arquivo força uma biblioteca em todo programa do sistema. É o truque clássico de rootkit.",
        "passos": ["cat /etc/ld.so.preload",
                   "sudo mv /etc/ld.so.preload /root/ld.so.preload.suspeito",
                   "ls -l /etc/ld.so.preload (deve dizer que não existe)"],
        "aviso": "Se o servidor começar a falhar depois disso, devolva o arquivo e peça ajuda: pode ser rootkit."},
    "PER-06": {
        "motivo": "O rc.local roda comandos como root a cada partida. Servidores atuais não precisam dele.",
        "passos": ["cat /etc/rc.local",
                   "sudo chmod -x /etc/rc.local",
                   "ls -l /etc/rc.local"],
        "aviso": ""},
}
