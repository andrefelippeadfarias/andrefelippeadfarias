"""Checklist ATU: atualizações do sistema."""
from __future__ import annotations

from guardiao.checklist import fabricas as fb

LIMITE_LISTA_H = 168

# Fim do suporte de segurança gratuito (Ubuntu sem Pro; Debian contando o LTS), "AAAA-MM-DD".
FIM_DO_SUPORTE = {
    "ubuntu": {
        "18.04": "2023-05-31", "20.04": "2025-05-31", "22.04": "2027-06-01", "24.04": "2029-05-31",
        "24.10": "2025-07-10", "25.04": "2026-01-15", "25.10": "2026-07-09", "26.04": "2031-05-31",
        "26.10": "2027-07-31",
    },
    "debian": {"9": "2022-06-30", "10": "2024-06-30", "11": "2026-08-31", "12": "2028-06-30",
               "13": "2030-06-30"},
}


def _lista(nomes) -> str:
    nomes = list(nomes)
    if not nomes:
        return ""
    return ", ".join(str(n) for n in nomes[:5]) + f" ({len(nomes)} no total)"


def verificar_atu_01(foto, cfg, base):
    def decide(dados, cfg, base):
        n = dados["pendentes_seguranca"]
        if n == 0:
            return True, "0"
        return False, f"{n}: {_lista(dados['lista_seguranca'])}" if dados["lista_seguranca"] else str(n)
    return fb.um_fato("ATU-01", "pacotes", None, decide, "0 pendentes de segurança")(foto, cfg, base)


def verificar_atu_02(foto, cfg, base):
    def decide(dados, cfg, base):
        if not dados["automaticas_instaladas"]:
            return False, "unattended-upgrades não instalado"
        if not dados["automaticas_ligadas"]:
            return False, "instalado, mas desligado"
        return True, "instalado e ligado"
    return fb.um_fato("ATU-02", "pacotes", None, decide, "unattended-upgrades instalado e ligado")(foto, cfg, base)


verificar_atu_03 = fb.campo_max("ATU-03", "pacotes", None, "idade_lista_h", LIMITE_LISTA_H,
                                f"até {LIMITE_LISTA_H} horas")


def verificar_atu_04(foto, cfg, base):
    esperado = "sem reinício pendente"
    falta = fb.sem_dado("ATU-04", foto, "pacotes")
    if falta:
        return fb.resultado("ATU-04", "erro", esperado=esperado, detalhe=falta.detalhe)
    fato = foto.um("pacotes")
    if fato is None:
        return fb.resultado("ATU-04", "erro", esperado=esperado, detalhe=fb.AUSENTE)
    kernel = fato.dados.get("kernel_pendente")
    reinicio = fato.dados.get("reinicio_pendente")
    if kernel is True:
        return fb.resultado("ATU-04", "falhou", "kernel novo instalado, falta reiniciar", esperado)
    if reinicio is True:
        return fb.resultado("ATU-04", "falhou", "/run/reboot-required existe", esperado)
    if kernel is False and reinicio is False:
        return fb.resultado("ATU-04", "passou", "nenhum", esperado)
    if kernel is None and reinicio is False:
        return fb.resultado("ATU-04", "passou", "nenhum", esperado,
                            "sem needrestart: conferido só /run/reboot-required")
    return fb.resultado("ATU-04", "erro", esperado=esperado, detalhe=fb.FORA_DO_ESPERADO)


def verificar_atu_05(foto, cfg, base):
    esperado = "nenhum serviço"
    falta = fb.sem_dado("ATU-05", foto, "pacotes")
    if falta:
        return fb.resultado("ATU-05", "erro", esperado=esperado, detalhe=falta.detalhe)
    fato = foto.um("pacotes")
    if fato is None:
        return fb.resultado("ATU-05", "erro", esperado=esperado, detalhe=fb.AUSENTE)
    if fato.dados.get("needrestart") is not True:
        return fb.resultado("ATU-05", "nao_se_aplica", "needrestart ausente", esperado)
    servicos = fato.dados.get("servicos_pendentes")
    if not isinstance(servicos, (list, tuple)):
        return fb.resultado("ATU-05", "erro", esperado=esperado, detalhe=fb.FORA_DO_ESPERADO)
    if servicos:
        return fb.resultado("ATU-05", "falhou", _lista(servicos), esperado)
    return fb.resultado("ATU-05", "passou", "nenhum", esperado)


def verificar_atu_06(foto, cfg, base):
    def decide(dados, cfg, base):
        distro = str(dados["distro_id"]).lower()
        versao = str(dados["distro_versao"])
        fim = FIM_DO_SUPORTE.get(distro, {}).get(versao)
        if fim is None:
            return None
        return foto.quando[:10] < fim, f"{distro} {versao} (suporte até {fim})"
    return fb.um_fato("ATU-06", "maquina", None, decide, "versão com suporte de segurança")(foto, cfg, base)


VERIFICACOES = {
    "ATU-01": verificar_atu_01,
    "ATU-02": verificar_atu_02,
    "ATU-03": verificar_atu_03,
    "ATU-04": verificar_atu_04,
    "ATU-05": verificar_atu_05,
    "ATU-06": verificar_atu_06,
}

CORRECOES = {
    "ATU-01": {
        "motivo": "Atualizações de segurança fecham falhas já conhecidas por invasores. "
                  "Enquanto estiverem pendentes, o servidor fica vulnerável.",
        "passos": ["sudo apt update", "sudo apt upgrade -y",
                   "Para conferir: apt list --upgradable 2>/dev/null | grep -i security"],
        "aviso": "",
    },
    "ATU-02": {
        "motivo": "Com as atualizações automáticas, as correções de segurança entram sozinhas todo dia, "
                  "sem depender de você lembrar.",
        "passos": ["sudo apt install -y unattended-upgrades",
                   "sudo dpkg-reconfigure -plow unattended-upgrades (responda Sim)",
                   "Para conferir: cat /etc/apt/apt.conf.d/20auto-upgrades (os dois valores devem ser \"1\")"],
        "aviso": "",
    },
    "ATU-03": {
        "motivo": "Se a lista de pacotes está velha, o sistema não sabe que existem correções novas.",
        "passos": ["sudo apt update",
                   "Para conferir: ls -l /var/lib/apt/periodic/update-success-stamp /var/lib/apt/lists"],
        "aviso": "",
    },
    "ATU-04": {
        "motivo": "Um kernel novo só protege depois que a máquina reinicia. Até lá, o kernel antigo, "
                  "com as falhas, continua rodando.",
        "passos": ["Escolha um horário de pouco movimento e rode: sudo reboot",
                   "Depois de voltar, para conferir: ls /run/reboot-required (não deve existir) e uname -r"],
        "aviso": "",
    },
    "ATU-05": {
        "motivo": "Serviços que não foram reiniciados continuam usando a versão antiga, com falha, "
                  "das bibliotecas já atualizadas.",
        "passos": ["sudo needrestart -r a",
                   "Para conferir: sudo needrestart -b (a lista NEEDRESTART-SVC deve vir vazia)"],
        "aviso": "",
    },
    "ATU-06": {
        "motivo": "Uma versão do sistema fora do suporte não recebe mais correções de segurança. "
                  "Cada falha nova fica aberta para sempre.",
        "passos": ["Faça uma cópia de segurança completa do servidor antes de tudo.",
                   "Ubuntu: sudo apt update && sudo apt upgrade -y && sudo do-release-upgrade",
                   "Debian: troque o nome da versão em /etc/apt/sources.list, depois "
                   "sudo apt update && sudo apt full-upgrade -y",
                   "Para conferir: cat /etc/os-release"],
        "aviso": "A troca de versão reinicia serviços e a máquina. Faça em horário calmo, com cópia de "
                 "segurança, e mantenha uma sessão SSH aberta até confirmar que consegue entrar por outra.",
    },
}
