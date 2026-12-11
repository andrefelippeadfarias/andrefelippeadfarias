"""Checklist IA: inteligência artificial no servidor (versão 1.2).

As regras de "aceito" (serviço exposto de propósito, programa que pode usar a IA local) ficam em
`guardiao.ia` e são as mesmas dos detectores DIA-01 e DIA-02.
"""
from __future__ import annotations

from guardiao import higiene, ia
from guardiao.checklist import fabricas as fb

_ERROS = (KeyError, TypeError, ValueError, AttributeError, IndexError)


def _protegido(id_, esperado, corpo):
    def verificar(foto, cfg, base):
        try:
            return corpo(foto, cfg, base)
        except _ERROS:
            return fb.resultado(id_, "erro", esperado=esperado, detalhe=fb.FORA_DO_ESPERADO)
    return verificar


# -- IA-01: serviço de IA em endereço público -------------------------------------------------

ESPERADO_IA_01 = "nenhum serviço de IA fora de ia.servicos_publicos_aceitos escutando fora do loopback"


def _servicos_expostos(foto, cfg) -> list:
    cmdlines = {}
    if foto.coletado("processo"):
        cmdlines = {f.dados["pid"]: f.dados["cmdline"] for f in foto.de("processo")}
    achados = {}
    for f in foto.de("escuta"):
        d = f.dados
        if d["alcance"] == "loopback":
            continue
        nome = ia.servico_de(d["exe"], d["unidade"], cmdlines.get(d["pid"]), None)
        if nome and not ia.servico_aceito(nome, cfg):
            achados.setdefault((d["proto"], d["porta"]), f"{nome} em {f.chave}")
    if foto.coletado("conteiner"):
        for f in foto.de("conteiner"):
            nome = ia.servico_de(None, None, None, f.dados["imagem"])
            if not nome or ia.servico_aceito(nome, cfg):
                continue
            for publicada in f.dados["publicadas"]:
                proto, endereco, porta = str(publicada).split("/", 2)
                if higiene.alcance(endereco) == "loopback":
                    continue
                achados.setdefault((proto, porta), f"{nome} (contêiner) em {publicada}")
    return [achados[k] for k in sorted(achados, key=lambda k: (str(k[0]), str(k[1])))]


def _ia_01(foto, cfg, base):
    falta = fb.sem_dado("IA-01", foto, "escuta")
    if falta:
        return fb.resultado("IA-01", "erro", esperado=ESPERADO_IA_01, detalhe=falta.detalhe)
    expostos = _servicos_expostos(foto, cfg)
    if expostos:
        texto = f"{'; '.join(expostos[:fb.MAX_DESCRITOS])} ({len(expostos)} no total)"
        return fb.resultado("IA-01", "falhou", texto, ESPERADO_IA_01)
    return fb.resultado("IA-01", "passou", f"{len(foto.de('escuta'))} portas conferidas", ESPERADO_IA_01)


verificar_ia_01 = _protegido("IA-01", ESPERADO_IA_01, _ia_01)

# -- IA-02: quem usa a IA local ---------------------------------------------------------------

ESPERADO_IA_02 = "só o guardião, o Ollama e os programas de ia.clientes_aceitos conversam com a IA local"


def _descreve_cliente(fato):
    d = fato.dados
    return f"{d['exe'] or 'programa sem caminho'} ({d['unidade'] or 'sem serviço'})"


_ia_02_clientes = fb.todos("IA-02", "cliente_ia",
                           lambda d, c, b: ia.cliente_aceito(d["exe"], d["unidade"], c),
                           ESPERADO_IA_02, _descreve_cliente, vazio="passou")


def _ia_02(foto, cfg, base):
    if foto.coletado("ollama"):
        ollama = foto.um("ollama")
        if ollama is not None and ollama.dados["instalado"] is False:
            return fb.resultado("IA-02", "nao_se_aplica", "ollama não instalado", ESPERADO_IA_02)
    return _ia_02_clientes(foto, cfg, base)


verificar_ia_02 = _protegido("IA-02", ESPERADO_IA_02, _ia_02)

# -- IA-03: chaves de API expostas ------------------------------------------------------------


def _descreve_chave(fato):
    d = fato.dados
    onde = "na pasta do site" if d["exposta_na_web"] else f"legível por todos ({d['modo']})"
    return f"{d['caminho']} {onde}"


verificar_ia_03 = fb.nenhum("IA-03", "chave_ia",
                            lambda d, c, b: d["exposta_na_web"] or d["legivel_por_outros"],
                            "nenhuma chave de IA na pasta de um site nem legível por outras contas",
                            _descreve_chave)

# -- IA-04 e IA-05: arquivos de agente ---------------------------------------------------------

verificar_ia_04 = fb.nenhum("IA-04", "arquivo_agente", lambda d, c, b: d["pula_confirmacoes"],
                            "nenhum arquivo de agente que pula as confirmações",
                            lambda f: f"{f.dados['caminho']} ({f.dados['classe']})")


def _motivos_ia_05(d) -> list:
    motivos = []
    if int(d["invisiveis"]) > 0:
        motivos.append(f"{int(d['invisiveis'])} caracteres invisíveis")
    if d["url_base_fora"]:
        motivos.append("endereço de API trocado")
    if d["comando_de_rede"] and d["executa"]:
        motivos.append("roda comando de rede")
    return motivos


verificar_ia_05 = fb.nenhum("IA-05", "arquivo_agente", lambda d, c, b: _motivos_ia_05(d),
                            "arquivos de agente sem texto invisível, endereço de API trocado nem comando de rede",
                            lambda f: f"{f.dados['caminho']}: {', '.join(_motivos_ia_05(f.dados))}")

# -- IA-06: isca de chave de IA vigiada --------------------------------------------------------

ESPERADO_IA_06 = "auditd ligado com as regras do guardião e uma isca de IA em iscas.arquivos"


def _ia_06(foto, cfg, base):
    falta = fb.sem_dado("IA-06", foto, "auditd")
    if falta:
        return fb.resultado("IA-06", "erro", esperado=ESPERADO_IA_06, detalhe=falta.detalhe)
    fato = foto.um("auditd")
    if fato is None:
        return fb.resultado("IA-06", "erro", esperado=ESPERADO_IA_06, detalhe=fb.AUSENTE)
    d = fato.dados
    iscas = [c for c in cfg["iscas"]["arquivos"] if ia.e_isca_de_ia(c)]
    problemas = []
    if d["estado"] != "ok":
        problemas.append(f"auditd {d['estado']}")
    elif not d["regras_guardiao"]:
        problemas.append("regras do guardião não carregadas")
    if not iscas:
        problemas.append("nenhuma isca de IA no config")
    if problemas:
        return fb.resultado("IA-06", "falhou", "; ".join(problemas), ESPERADO_IA_06)
    return fb.resultado("IA-06", "passou", f"{len(iscas)} iscas de IA vigiadas", ESPERADO_IA_06)


verificar_ia_06 = _protegido("IA-06", ESPERADO_IA_06, _ia_06)

VERIFICACOES = {
    "IA-01": verificar_ia_01,
    "IA-02": verificar_ia_02,
    "IA-03": verificar_ia_03,
    "IA-04": verificar_ia_04,
    "IA-05": verificar_ia_05,
    "IA-06": verificar_ia_06,
}

CORRECOES = {
    "IA-01": {
        "motivo": "Serviços de IA e de automação (Ollama, n8n, Jupyter e outros) costumam vir sem senha. Abertos "
                  "para a internet, qualquer um usa a sua máquina, lê os seus dados ou roda comandos nela.",
        "passos": [
            "Veja quem escuta em endereço público: sudo ss -ltnp",
            "Faça o serviço escutar só em 127.0.0.1, ou feche a porta no firewall: sudo ufw deny <porta>",
            "Se precisa dele na internet, ponha atrás de senha (proxy com login) e aceite em ia.servicos_publicos_aceitos",
        ],
        "aviso": "Fechar a porta derruba quem usa o serviço de fora. Avise antes.",
    },
    "IA-02": {
        "motivo": "A IA local só deve ser usada pelos seus programas. Um programa estranho conversando com ela pode "
                  "ser um invasor usando a sua IA para trabalhar por ele.",
        "passos": [
            "Veja quem conversa com o Ollama: sudo ss -tnp | grep 11434",
            "Se o programa é seu, aceite em ia.clientes_aceitos",
            "Se não conhece o programa, guarde as evidências e chame quem cuida do servidor",
        ],
        "aviso": "",
    },
    "IA-03": {
        "motivo": "Quem vê uma chave de API de IA pode usar por sua conta e gastar o seu dinheiro. Arquivo na pasta do "
                  "site pode ser baixado por qualquer um.",
        "passos": [
            "Tire a chave da pasta do site e guarde fora dela",
            "Deixe o arquivo só para o dono: sudo chmod 600 <arquivo>",
            "Troque a chave no painel do fornecedor: a antiga pode já ter sido vista",
        ],
        "aviso": "Depois de trocar a chave, atualize os programas que usam a chave antiga.",
    },
    "IA-04": {
        "motivo": "Agente de IA que não pede confirmação faz o que um texto malicioso mandar, sem ninguém ver: apagar "
                  "arquivos, mandar segredos para fora, instalar programas.",
        "passos": [
            "Abra o arquivo apontado e tire a opção que pula as confirmações (bypassPermissions, yolo, autoApprove)",
            "Se precisa do agente sozinho, rode só num serviço aceito em ia.agentes_aceitos",
        ],
        "aviso": "",
    },
    "IA-05": {
        "motivo": "Texto invisível, comando de rede ou endereço de API trocado num arquivo de agente são formas de "
                  "mandar o agente fazer o que o invasor quer, ou de desviar as suas conversas para outro lugar.",
        "passos": [
            "Abra o arquivo apontado e confira cada linha; texto invisível aparece com: cat -A <arquivo>",
            "Apague o que você não escreveu e volte o endereço da API para o do fornecedor",
            "Se o arquivo veio de um projeto baixado, desconfie do projeto inteiro",
        ],
        "aviso": "",
    },
    "IA-06": {
        "motivo": "Uma isca é um arquivo falso com cara de chave de IA. Ninguém de bem abre. Se alguém ou algum agente "
                  "abrir, o Guardião avisa na hora.",
        "passos": [
            "Veja as iscas que seriam criadas: sudo guardiao iscas-ia",
            "Crie as que faltam: sudo guardiao iscas-ia --confirmar",
            "Carregue as regras e reinicie o Guardião: sudo /opt/guardiao/instalacao/instalar.sh --regras",
            "Para conferir: sudo guardiao checklist (o item IA-06 deve passar)",
        ],
        "aviso": "Não abra as iscas nem deixe programa de backup ler essas pastas sem pôr o programa em "
                 "iscas.excecoes: cada leitura vira alerta.",
    },
}
