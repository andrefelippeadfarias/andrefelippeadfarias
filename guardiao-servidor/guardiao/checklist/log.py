"""Checklist LOG: registros do sistema, relógio e espaço em disco."""
from __future__ import annotations

from guardiao.checklist import fabricas as fb

_ERROS = (KeyError, TypeError, ValueError, AttributeError, IndexError)
PASTA_LOGS = "/var/log"


def _protegido(id_, esperado, corpo):
    def verificar(foto, cfg, base):
        try:
            return corpo(foto, cfg, base)
        except _ERROS:
            return fb.resultado(id_, "erro", esperado=esperado, detalhe=fb.FORA_DO_ESPERADO)
    return verificar


verificar_log_01 = fb.um_fato(
    "LOG-01", "journal_estado", None,
    lambda d, c, b: None if d["persistente"] is None else (
        d["persistente"] is True, "em disco" if d["persistente"] else "só na memória"),
    "gravado em /var/log/journal")


def _log_02(d, cfg, base):
    if d["sincronizado"] is True:
        return True, f"sincronizado ({d['servico'] or 'serviço não identificado'})"
    if not d["ntp_ligado"]:
        return False, "NTP desligado"
    return False, f"NTP ligado, mas não sincronizado ({d['servico'] or 'nenhum serviço ativo'})"


verificar_log_02 = fb.um_fato("LOG-02", "relogio", None, _log_02, "relógio sincronizado por NTP")

verificar_log_03 = fb.todos(
    "LOG-03", "arquivo_log", lambda d, c, b: not int(d["modo"], 8) & 0o007,
    "sem permissão para outros (0640 ou mais fechado)",
    lambda f: f"{f.dados['caminho']} {f.dados['modo']}")

verificar_log_04 = fb.um_fato(
    "LOG-04", "protecao", "logrotate",
    lambda d, c, b: (d["ativa"] is True, "ativa" if d["ativa"] else (
        "instalada e parada" if d["instalada"] else "não instalada")),
    "logrotate instalado e com o timer ativo")


def _dentro(pasta, montagem):
    return montagem == "/" or pasta == montagem or pasta.startswith(montagem.rstrip("/") + "/")


def _log_05(foto, cfg, base):
    maximo = cfg["disco"]["uso_max_pct"]
    esperado = f"uso até {maximo}%"
    falta = fb.sem_dado("LOG-05", foto, "disco")
    if falta:
        return fb.resultado("LOG-05", "erro", esperado=esperado, detalhe=falta.detalhe)
    candidatos = [f for f in foto.de("disco") if _dentro(PASTA_LOGS, f.dados["montagem"])]
    if not candidatos:
        return fb.resultado("LOG-05", "erro", esperado=esperado, detalhe="partição dos logs não encontrada")
    fato = max(candidatos, key=lambda f: len(f.dados["montagem"]))
    uso = fato.dados["uso_pct"]
    encontrado = f"{fato.dados['montagem']} com {uso}% em uso"
    return fb.resultado("LOG-05", "passou" if uso <= maximo else "falhou", encontrado, esperado)


verificar_log_05 = _protegido("LOG-05", "", _log_05)

verificar_log_06 = fb.sshd("LOG-06", "loglevel", ("INFO", "VERBOSE"), "INFO ou VERBOSE")


VERIFICACOES = {
    "LOG-01": verificar_log_01, "LOG-02": verificar_log_02, "LOG-03": verificar_log_03,
    "LOG-04": verificar_log_04, "LOG-05": verificar_log_05, "LOG-06": verificar_log_06,
}

CORRECOES = {
    "LOG-01": {
        "motivo": "Sem gravar em disco, os registros somem a cada reinício, e com eles as pistas de uma invasão.",
        "passos": ["sudo mkdir -p /var/log/journal",
                   "sudo systemd-tmpfiles --create --prefix /var/log/journal",
                   "sudo sed -i 's/^#\\?Storage=.*/Storage=persistent/' /etc/systemd/journald.conf",
                   "sudo systemctl restart systemd-journald",
                   "journalctl --disk-usage"],
        "aviso": ""},
    "LOG-02": {
        "motivo": "Com a hora errada, os registros ficam fora de ordem e certificados e senhas de uso único falham.",
        "passos": ["sudo apt install -y systemd-timesyncd",
                   "sudo timedatectl set-ntp true",
                   "sudo systemctl restart systemd-timesyncd",
                   "timedatectl status (procure 'System clock synchronized: yes')"],
        "aviso": ""},
    "LOG-03": {
        "motivo": "Os logs mostram nomes de usuários, endereços e erros. Qualquer conta do servidor não deve lê-los.",
        "passos": ["sudo chmod o-rwx /var/log/auth.log /var/log/syslog",
                   "ls -l /var/log/auth.log /var/log/syslog"],
        "aviso": ""},
    "LOG-04": {
        "motivo": "Sem rotação, os logs crescem até encher o disco e o servidor para.",
        "passos": ["sudo apt install -y logrotate",
                   "sudo systemctl enable --now logrotate.timer",
                   "systemctl status logrotate.timer --no-pager"],
        "aviso": ""},
    "LOG-05": {
        "motivo": "Com o disco cheio, os logs param de ser gravados e vários serviços falham.",
        "passos": ["df -h /var/log",
                   "sudo du -xh /var/log | sort -h | tail -20",
                   "sudo journalctl --vacuum-size=500M",
                   "sudo apt clean",
                   "df -h /var/log"],
        "aviso": ""},
    "LOG-06": {
        "motivo": "Com pouco registro, o SSH não anota as tentativas de entrada, e o guardião fica cego para elas.",
        "passos": ["echo 'LogLevel VERBOSE' | sudo tee /etc/ssh/sshd_config.d/60-guardiao-log.conf",
                   "sudo sshd -t",
                   "sudo systemctl reload ssh",
                   "sudo sshd -T | grep -i loglevel"],
        "aviso": "Mantenha a sessão SSH atual aberta e teste o login em outra janela antes de sair."},
}
