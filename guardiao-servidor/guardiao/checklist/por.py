"""Checklist POR: portas expostas e bancos de dados sem senha."""
from __future__ import annotations

from guardiao import higiene
from guardiao.checklist import fabricas as fb

# Portas padrão e executáveis de cada família de serviço que não deve ficar na internet.
BANCOS_PORTAS = frozenset({3306, 33060, 5432, 1433, 1521, 27017, 27018, 27019, 9200, 9300, 5984, 8086,
                           9042, 7474, 7687, 8123, 26257, 28015})
BANCOS_EXES = frozenset({"mysqld", "mariadbd", "postgres", "mongod", "mongos", "sqlservr", "influxd",
                         "clickhouse", "clickhouse-server", "cockroach", "couchdb", "neo4j"})
CACHE_PORTAS = frozenset({6379, 6380, 16379, 26379, 11211, 5672, 15672, 25672, 4369, 9092, 2181, 4222,
                          61613, 61616, 1883, 8883})
CACHE_EXES = frozenset({"redis-server", "redis-sentinel", "valkey-server", "keydb-server", "memcached",
                        "beam.smp", "epmd", "nats-server", "mosquitto"})
PAINEIS_PORTAS = frozenset({21, 23, 69, 111, 135, 139, 161, 445, 512, 513, 514, 873, 2049, 2375, 2376,
                            3389, 5900, 5901, 5902, 5903, 5601, 6000, 8006, 9090, 10000, 2082, 2083, 2086,
                            2087, 2095, 2096, 11434})
PAINEIS_EXES = frozenset({"vsftpd", "proftpd", "pure-ftpd", "in.telnetd", "telnetd", "in.tftpd", "rpcbind",
                          "smbd", "nmbd", "rsync", "snmpd", "xrdp", "Xvnc", "x11vnc", "miniserv.pl", "cockpit-ws",
                          "ollama", "kibana", "nfsd"})


def _nome(exe) -> str:
    return str(exe).rsplit("/", 1)[-1] if exe else ""


def _exposto(portas, exes):
    def ruim(d, cfg, base):
        if d["alcance"] not in higiene.ALCANCES_PUBLICOS:
            return False
        return d["porta"] in portas or _nome(d["exe"]) in exes
    return ruim


def _descreve_escuta(fato):
    nome = _nome(fato.dados["exe"])
    return f"{fato.chave} ({nome})" if nome else fato.chave


verificar_por_01 = fb.nenhum("POR-01", "escuta", _exposto(BANCOS_PORTAS, BANCOS_EXES),
                             "banco só em 127.0.0.1 ou rede privada", _descreve_escuta)
verificar_por_02 = fb.nenhum("POR-02", "escuta", _exposto(CACHE_PORTAS, CACHE_EXES),
                             "cache e fila só em 127.0.0.1 ou rede privada", _descreve_escuta)
verificar_por_03 = fb.nenhum("POR-03", "escuta", _exposto(PAINEIS_PORTAS, PAINEIS_EXES),
                             "painéis e serviços legados fora da internet", _descreve_escuta)


def _sem_banco(id_, foto, campo):
    """`nao_se_aplica` quando o adaptador de bancos diz que este banco não está instalado ou ligado."""
    if not foto.coletado("bancos"):
        return None
    fato = foto.um("bancos")
    if fato is None:
        return None
    estado = fato.dados.get(campo)
    if estado in ("ausente", "desligado"):
        return fb.resultado(id_, "nao_se_aplica", f"{campo} {estado}")
    if estado == "erro":
        return fb.resultado(id_, "erro", detalhe=f"consulta ao {campo} falhou")
    return None


def _com_banco(id_, campo, verificar):
    def funcao(foto, cfg, base):
        return _sem_banco(id_, foto, campo) or verificar(foto, cfg, base)
    return funcao


def _redis_aberto(d, cfg, base):
    if not d["responde"]:
        return False
    if d["exige_senha"] is None:
        raise ValueError("redis respondeu sem dizer se exige senha")
    return not d["exige_senha"]


verificar_por_04 = _com_banco("POR-04", "redis", fb.nenhum(
    "POR-04", "redis", _redis_aberto, "toda instância responde NOAUTH sem senha",
    lambda f: f"{f.dados['endereco']}/{f.dados['porta']}", vazio="nao_se_aplica"))

verificar_por_05 = _com_banco("POR-05", "postgres", fb.nenhum(
    "POR-05", "pg_hba_regra", lambda d, c, b: d["confia"] and d["de_rede"],
    "nenhuma regra de rede com método trust", lambda f: f"{f.dados['tipo']} linha trust",
    vazio="nao_se_aplica"))

verificar_por_06 = _com_banco("POR-06", "mysql", fb.nenhum(
    "POR-06", "mysql_conta", lambda d, c, b: d["sem_senha"], "toda conta com senha ou socket",
    lambda f: "conta anônima" if not f.dados["usuario"] else f"{f.dados['usuario']}@{f.dados['host']}",
    vazio="nao_se_aplica"))


VERIFICACOES = {
    "POR-01": verificar_por_01,
    "POR-02": verificar_por_02,
    "POR-03": verificar_por_03,
    "POR-04": verificar_por_04,
    "POR-05": verificar_por_05,
    "POR-06": verificar_por_06,
}

CORRECOES = {
    "POR-01": {
        "motivo": "Banco de dados aberto para a internet é alvo de robôs que tentam senhas e roubam dados. "
                  "Ele deve atender só o próprio servidor ou a rede interna.",
        "passos": ["sudo ss -tlnp (veja em que endereço o banco escuta)",
                   "MySQL/MariaDB: em /etc/mysql/mysql.conf.d/mysqld.cnf (ou /etc/mysql/mariadb.conf.d/50-server.cnf) "
                   "deixe bind-address = 127.0.0.1 e rode sudo systemctl restart mysql (ou mariadb)",
                   "PostgreSQL: em /etc/postgresql/*/main/postgresql.conf deixe listen_addresses = 'localhost' "
                   "e rode sudo systemctl restart postgresql",
                   "Enquanto isso, feche a porta no firewall, por exemplo: sudo ufw deny 3306/tcp",
                   "Para conferir: sudo ss -tlnp (deve aparecer 127.0.0.1, não 0.0.0.0)"],
        "aviso": "",
    },
    "POR-02": {
        "motivo": "Redis, Memcached e filas quase nunca têm senha forte. Abertos para a internet, viram porta "
                  "de entrada para invasores.",
        "passos": ["sudo ss -tlnp (veja em que endereço o serviço escuta)",
                   "Redis: em /etc/redis/redis.conf deixe 'bind 127.0.0.1 -::1' e 'protected-mode yes', depois "
                   "sudo systemctl restart redis-server",
                   "Memcached: em /etc/memcached.conf deixe '-l 127.0.0.1', depois sudo systemctl restart memcached",
                   "Enquanto isso, feche a porta no firewall, por exemplo: sudo ufw deny 6379/tcp",
                   "Para conferir: sudo ss -tlnp"],
        "aviso": "",
    },
    "POR-03": {
        "motivo": "Painéis de administração e serviços antigos (FTP, Telnet, VNC, RDP) são atacados o tempo "
                  "todo e muitos enviam senhas sem criptografia.",
        "passos": ["sudo ss -tulnp (descubra que programa usa a porta)",
                   "Se não usa o serviço: sudo systemctl disable --now NOME_DO_SERVICO",
                   "Se usa, libere só o seu IP (troque SEU_IP e PORTA): sudo ufw allow from SEU_IP to any port PORTA, "
                   "depois sudo ufw deny PORTA",
                   "Para conferir: sudo ss -tulnp e sudo ufw status numbered"],
        "aviso": "Se o serviço for o painel que você usa para administrar o servidor, mantenha uma sessão SSH "
                 "aberta e teste o acesso por outra antes de fechar a porta.",
    },
    "POR-04": {
        "motivo": "Redis sem senha deixa qualquer um que alcance a porta ler, apagar e até usar o Redis para "
                  "invadir o servidor.",
        "passos": ["Gere uma senha: openssl rand -base64 32",
                   "Em /etc/redis/redis.conf acrescente: requirepass SENHA_GERADA",
                   "sudo systemctl restart redis-server",
                   "Atualize a senha nos programas que usam o Redis.",
                   "Para conferir: redis-cli ping (deve responder NOAUTH)"],
        "aviso": "",
    },
    "POR-05": {
        "motivo": "O método trust deixa entrar no PostgreSQL sem senha nenhuma. Pela rede, isso abre o banco "
                  "para qualquer um.",
        "passos": ["sudo -u postgres psql -c 'select * from pg_hba_file_rules' (ache as linhas trust)",
                   "Em /etc/postgresql/*/main/pg_hba.conf troque 'trust' por 'scram-sha-256' nas linhas host",
                   "sudo systemctl reload postgresql",
                   "Para conferir: sudo -u postgres psql -c \"select type, address, auth_method from "
                   "pg_hba_file_rules\""],
        "aviso": "",
    },
    "POR-06": {
        "motivo": "Conta do MySQL sem senha deixa qualquer pessoa ou programa entrar no banco.",
        "passos": ["sudo mysql -e \"select user, host from mysql.user where authentication_string = ''\"",
                   "Para cada conta: sudo mysql -e \"ALTER USER 'USUARIO'@'HOST' IDENTIFIED BY 'SENHA_FORTE'\"",
                   "Contas anônimas: sudo mysql -e \"DROP USER ''@'localhost'\"",
                   "Para conferir: repita o primeiro comando (não deve listar nada)"],
        "aviso": "",
    },
}
