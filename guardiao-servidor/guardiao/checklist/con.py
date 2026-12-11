"""Checklist CON: contas, senhas, sudo e grupos de administração."""
from __future__ import annotations

from guardiao.checklist import fabricas as fb

_ERROS = (KeyError, TypeError, ValueError, AttributeError, IndexError)

ALGORITMOS_FORTES = ("yescrypt", "gost_yescrypt", "sha512", "bcrypt")
# Contas de sistema que, por tradição, têm "shell" próprio sem dar login (CIS 5.4.2.7).
SHELL_PERMITIDO = ("root", "sync", "shutdown", "halt")
GRUPOS_ADMIN = ("root", "sudo", "admin", "wheel", "docker", "lxd", "libvirt")
GRUPOS_DISCO_SENHA = ("disk", "shadow")
SEM_ADMINS = "administradores.usuarios vazio no config: declare quem administra"

AVISO_CONTAS = ("Mantenha uma sessão aberta como administrador (sudo -i) enquanto mexe em contas e grupos, "
                "e teste a entrada e o sudo numa SEGUNDA sessão antes de fechar a primeira.")


def _protegido(id_, esperado, corpo):
    def verificar(foto, cfg, base):
        try:
            return corpo(foto, cfg, base)
        except _ERROS:
            return fb.resultado(id_, "erro", esperado=esperado, detalhe=fb.FORA_DO_ESPERADO)
    return verificar


def _lista(nomes) -> str:
    nomes = sorted(nomes)
    return ", ".join(nomes[:fb.MAX_DESCRITOS]) + f" ({len(nomes)} no total)"


def _sobre_usuarios(id_, esperado, decide):
    """`decide(fatos, cfg)` devolve (veredito, encontrado, detalhe)."""
    def corpo(foto, cfg, base):
        falta = fb.sem_dado(id_, foto, "usuario")
        if falta:
            return fb.resultado(id_, "erro", esperado=esperado, detalhe=falta.detalhe)
        fatos = foto.de("usuario")
        if not fatos:
            return fb.resultado(id_, "erro", esperado=esperado, detalhe=fb.AUSENTE)
        veredito, encontrado, detalhe = decide(fatos, cfg)
        return fb.resultado(id_, veredito, encontrado, esperado, detalhe)
    return _protegido(id_, esperado, corpo)


def _con_01(fatos, cfg):
    intrusos = [f.dados["nome"] for f in fatos if f.dados["uid"] == 0 and f.dados["nome"] != "root"]
    if intrusos:
        return "falhou", _lista(intrusos), ""
    return "passou", "só root", ""


verificar_con_01 = _sobre_usuarios("CON-01", "só root com UID 0", _con_01)


def _con_02(fatos, cfg):
    vazias = [f.dados["nome"] for f in fatos if f.dados["senha_estado"] == "vazia"]
    if vazias:
        return "falhou", _lista(vazias), ""
    if any(f.dados["senha_estado"] == "desconhecido" for f in fatos):
        return "erro", "", "shadow ilegível"
    return "passou", f"{len(fatos)} conferidas", ""


verificar_con_02 = _sobre_usuarios("CON-02", "nenhuma senha vazia", _con_02)


def _con_03(fatos, cfg):
    servico = [f for f in fatos if f.dados["de_sistema"] and f.dados["nome"] not in SHELL_PERMITIDO]
    com_shell = [f.dados["nome"] for f in servico if f.dados["shell_de_login"]]
    if com_shell:
        return "falhou", _lista(com_shell), ""
    return "passou", f"{len(servico)} contas de serviço conferidas", ""


verificar_con_03 = _sobre_usuarios("CON-03", "nologin ou false nas contas de serviço", _con_03)


def _con_04(fatos, cfg):
    if any(f.dados["senha_estado"] == "desconhecido" for f in fatos):
        return "erro", "", "shadow ilegível"
    com_senha = [f for f in fatos if f.dados["senha_estado"] == "definida"]
    if not com_senha:
        return "nao_se_aplica", "nenhuma conta com senha", ""
    if any(f.dados["senha_algoritmo"] is None for f in com_senha):
        return "erro", "", fb.SEM_SABER
    fracas = [f"{f.dados['nome']} ({f.dados['senha_algoritmo']})" for f in com_senha
              if f.dados["senha_algoritmo"] not in ALGORITMOS_FORTES]
    if fracas:
        return "falhou", _lista(fracas), ""
    return "passou", f"{len(com_senha)} senhas conferidas", ""


verificar_con_04 = _sobre_usuarios("CON-04", "yescrypt ou sha512", _con_04)


def _modo_aberto(modo: str) -> bool:
    return bool(int(modo, 8) & 0o027)


def _con_08(fatos, cfg):
    pessoas = [f for f in fatos if not f.dados["de_sistema"] and f.dados["home_modo"] is not None]
    if not pessoas:
        return "nao_se_aplica", "nenhuma pasta pessoal", ""
    abertas = [f"{f.dados['nome']} ({f.dados['home_modo']})" for f in pessoas if _modo_aberto(f.dados["home_modo"])]
    if abertas:
        return "falhou", _lista(abertas), ""
    return "passou", f"{len(pessoas)} pastas conferidas", ""


verificar_con_08 = _sobre_usuarios("CON-08", "0750 ou mais fechado", _con_08)


def _con_09(fatos, cfg):
    por_uid: dict = {}
    for f in fatos:
        por_uid.setdefault(f.dados["uid"], []).append(f.dados["nome"])
    repetidos = [f"{uid}: {'/'.join(sorted(nomes))}" for uid, nomes in sorted(por_uid.items()) if len(nomes) > 1]
    if repetidos:
        return "falhou", _lista(repetidos), ""
    return "passou", f"{len(fatos)} contas conferidas", ""


verificar_con_09 = _sobre_usuarios("CON-09", "cada UID em uma só conta", _con_09)

verificar_con_05 = fb.nenhum(
    "CON-05", "sudo_regra", lambda d, c, b: d["nopasswd"] and d["tudo"],
    "nenhuma regra NOPASSWD: ALL",
    lambda f: f"{f.dados['quem']} em {f.dados['arquivo']}:{f.dados['linha']}")


def _verificar_con_06(foto, cfg, base):
    esperado = "só root e administradores.usuarios"
    falta = fb.sem_dado("CON-06", foto, "grupo_privilegiado")
    if falta:
        return fb.resultado("CON-06", "erro", esperado=esperado, detalhe=falta.detalhe)
    conhecidos = set(cfg["administradores"]["usuarios"]) | {"root"}
    grupos = [f for f in foto.de("grupo_privilegiado") if f.dados["nome"] in GRUPOS_ADMIN]
    estranhos = sorted({f"{m} em {f.dados['nome']}" for f in grupos for m in f.dados["membros"]
                        if m not in conhecidos})
    if not estranhos:
        return fb.resultado("CON-06", "passou", f"{len(grupos)} grupos conferidos", esperado)
    if len(conhecidos) == 1:
        return fb.resultado("CON-06", "erro", _lista(estranhos), esperado, SEM_ADMINS)
    return fb.resultado("CON-06", "falhou", _lista(estranhos), esperado)


verificar_con_06 = _protegido("CON-06", "só root e administradores.usuarios", _verificar_con_06)

verificar_con_07 = fb.nenhum(
    "CON-07", "grupo_privilegiado",
    lambda d, c, b: d["nome"] in GRUPOS_DISCO_SENHA and bool(d["membros"]),
    "disk e shadow sem membros",
    lambda f: f"{f.dados['nome']}: {', '.join(f.dados['membros'])}")


VERIFICACOES = {
    "CON-01": verificar_con_01,
    "CON-02": verificar_con_02,
    "CON-03": verificar_con_03,
    "CON-04": verificar_con_04,
    "CON-05": verificar_con_05,
    "CON-06": verificar_con_06,
    "CON-07": verificar_con_07,
    "CON-08": verificar_con_08,
    "CON-09": verificar_con_09,
}

CORRECOES = {
    "CON-01": {
        "motivo": "Toda conta com UID 0 é um root disfarçado. Uma segunda conta assim costuma ser porta dos "
                  "fundos deixada por invasor.",
        "passos": ["awk -F: '$3 == 0 {print $1}' /etc/passwd (veja quem tem UID 0)",
                   "Se a conta não é sua: sudo usermod -L NOME e sudo usermod -s /usr/sbin/nologin NOME",
                   "Depois de entender a origem, apague: sudo userdel NOME",
                   "Para conferir: awk -F: '$3 == 0 {print $1}' /etc/passwd (só root)"],
        "aviso": AVISO_CONTAS,
    },
    "CON-02": {
        "motivo": "Conta com senha vazia deixa qualquer um entrar sem digitar nada.",
        "passos": ["sudo awk -F: '$2 == \"\" {print $1}' /etc/shadow (veja quais são)",
                   "Para travar a conta: sudo passwd -l NOME",
                   "Ou defina uma senha: sudo passwd NOME",
                   "Para conferir: repita o primeiro comando (não deve listar nada)"],
        "aviso": AVISO_CONTAS,
    },
    "CON-03": {
        "motivo": "Contas de serviço não precisam entrar no sistema. Sem shell, um invasor não consegue "
                  "usá-las para abrir uma sessão.",
        "passos": ["awk -F: '$3 < 1000 {print $1, $7}' /etc/passwd (veja os shells)",
                   "Para cada conta de serviço com bash ou sh: sudo usermod -s /usr/sbin/nologin NOME",
                   "Para conferir: repita o primeiro comando"],
        "aviso": AVISO_CONTAS + " Não mude o shell da sua própria conta nem do root.",
    },
    "CON-04": {
        "motivo": "Senhas guardadas com algoritmo antigo (MD5, DES) são quebradas rápido se alguém copiar "
                  "o arquivo de senhas.",
        "passos": ["grep ENCRYPT_METHOD /etc/login.defs (deve ser YESCRYPT ou SHA512)",
                   "Se não for: sudo sed -i 's/^ENCRYPT_METHOD.*/ENCRYPT_METHOD YESCRYPT/' /etc/login.defs",
                   "Troque a senha de cada conta listada: sudo passwd NOME",
                   "Para conferir: sudo awk -F: '$2 ~ /^\\$(1|2a?|5)\\$/ {print $1}' /etc/shadow (não deve listar nada)"],
        "aviso": AVISO_CONTAS,
    },
    "CON-05": {
        "motivo": "Sudo sem senha para tudo faz que quem roubar a sessão de uma conta vire root na hora.",
        "passos": ["sudo grep -rn NOPASSWD /etc/sudoers /etc/sudoers.d (veja as regras)",
                   "Edite com sudo visudo -f /etc/sudoers.d/NOME_DO_ARQUIVO e troque 'NOPASSWD: ALL' por 'ALL'",
                   "Confirme que você sabe a senha da sua conta antes de salvar.",
                   "Para conferir: sudo visudo -c e sudo -k; sudo true (deve pedir a senha)"],
        "aviso": AVISO_CONTAS + " Sem saber a senha da sua conta, você perde o sudo.",
    },
    "CON-06": {
        "motivo": "Quem está em sudo, docker ou lxd pode virar root. Só quem você conhece deve estar nesses grupos.",
        "passos": ["getent group sudo admin wheel docker lxd libvirt (veja os membros)",
                   "Para tirar uma conta: sudo gpasswd -d NOME GRUPO",
                   "Se a conta é sua, acrescente o nome em administradores.usuarios no config do guardião.",
                   "Para conferir: repita o primeiro comando"],
        "aviso": AVISO_CONTAS + " Não tire a sua própria conta do grupo sudo.",
    },
    "CON-07": {
        "motivo": "O grupo disk lê o disco inteiro, inclusive senhas, e o shadow lê o arquivo de senhas. "
                  "Nenhuma pessoa precisa estar neles.",
        "passos": ["getent group disk shadow (veja os membros)",
                   "Para tirar uma conta: sudo gpasswd -d NOME disk (ou shadow)",
                   "Para conferir: repita o primeiro comando (a última parte deve vir vazia)"],
        "aviso": AVISO_CONTAS,
    },
    "CON-08": {
        "motivo": "Pasta pessoal aberta deixa outros usuários lerem arquivos, chaves SSH e senhas guardadas.",
        "passos": ["ls -ld /home/* (veja as permissões)",
                   "Para cada pasta aberta: sudo chmod 750 /home/NOME",
                   "Para que as novas já nasçam fechadas: sudo sed -i 's/^HOME_MODE.*/HOME_MODE 0750/' /etc/login.defs",
                   "Para conferir: ls -ld /home/*"],
        "aviso": "",
    },
    "CON-09": {
        "motivo": "Duas contas com o mesmo UID são a mesma pessoa para o sistema. Isso costuma esconder uma "
                  "conta criada por invasor.",
        "passos": ["awk -F: '{print $3}' /etc/passwd | sort | uniq -d (veja os UIDs repetidos)",
                   "awk -F: '$3 == UID {print $1}' /etc/passwd (troque UID para ver as contas)",
                   "Se uma não é sua: sudo usermod -L NOME e sudo usermod -s /usr/sbin/nologin NOME",
                   "Para conferir: repita o primeiro comando (não deve listar nada)"],
        "aviso": AVISO_CONTAS,
    },
}
