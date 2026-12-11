"""Textos que o guardião manda ao dono pelo Telegram.

Funções puras, sem rede. Cada texto segue um modelo fixo. O que vem do servidor
passa por `higiene.desarmar`; o texto do invasor só aparece por `higiene.rotular`,
no fim; e o texto inteiro passa por `higiene.mascarar_segredos`.
"""

from __future__ import annotations

from guardiao import higiene, modelos, tempo

LIMITE = 3500
AVISO_CORTE = "\n[mensagem cortada: o resto está no diário do guardião]"

GRAVIDADES = {"info": "Informação", "baixa": "Gravidade baixa", "media": "Gravidade média",
              "alta": "Gravidade ALTA", "critica": "Gravidade CRÍTICA"}

RESULTADOS = {
    "feito": "feito",
    "reaplicado": "feito",
    "faria": "apenas registrado (modo observar)",
    "negado": "negado pela trava",
    "falhou": "falhou",
    "incerto": "não deu para confirmar se funcionou",
    "divergente": "feito, mas a conferência não bateu",
    "desfeito": "desfeito",
}

FRASES = {
    "DAC": "Movimento suspeito no acesso ao servidor",
    "DPO": "Mudança nas portas abertas para a internet",
    "DCO": "Mudança nas contas de usuário",
    "DCH": "Mudança nas chaves ou na configuração do SSH",
    "DPE": "Algo novo que roda sozinho no servidor",
    "DAR": "Mudança em arquivo importante",
    "DPR": "Processo suspeito rodando",
    "DIN": "Uma proteção do servidor mudou",
    "DWE": "Problema nos sites",
    "DIJ": "Texto tentando enganar o guardião",
    "DAU": "A auditoria do sistema viu algo suspeito",
    "DFE": "Uma ferramenta de segurança avisou",
    "DDO": "Mudança nos contêineres do Docker",
    "DIA": "Sinal de ataque com inteligência artificial",
}

NOMES_RESUMO = {
    "falhas": "tentativas erradas", "janela_s": "em segundos", "exe": "programa", "uid": "usuário (número)",
    "sinais": "sinais", "ip_remoto": "conectado a", "sessao": "sessão", "usuario": "conta",
    "ip_origem": "vindo do IP", "origem": "origem", "tamanho": "tamanho em bytes", "regras": "regras",
    # grupo DIA (ataques com IA)
    "servico": "serviço", "titulo": "nome do serviço", "endereco": "endereço", "alcance": "alcance",
    "unidade": "serviço do sistema", "conexoes": "conexões", "modelo": "modelo", "mudanca": "mudança",
    "agente": "agente de IA", "opcoes": "opções sem confirmação", "interativo": "iniciado por uma pessoa",
    "classe": "tipo de arquivo", "motivos": "motivos", "invisiveis": "caracteres invisíveis",
    "em_site": "dentro da pasta do site", "familias": "fornecedores", "quantas": "quantas chaves",
    "exposta_na_web": "o site entrega o arquivo", "legivel_por_outros": "outras contas podem ler",
    "modo": "permissões", "ip": "IP", "sondas_ia": "sondagens de serviços de IA",
    "sondas_segredo": "pedidos a arquivos sigilosos", "plugins_sondados": "plugins sondados",
    "enumeracao_wp": "listagens de usuários do WordPress", "total": "pedidos no total",
    "bloqueio_automatico": "bloqueio automático", "rastreador": "rastreador", "pedidos": "pedidos",
    "fatia_pct": "fatia do tráfego (%)", "alvo": "alvo", "ips": "IPs", "tentativas": "tentativas",
    "janela_h": "em horas", "max_por_ip": "tentativas máximas por IP", "grupos": "grupos de alerta",
    "eventos": "alertas graves", "ferramenta": "ferramenta", "padrao": "padrão",
}

NOTA_WORDPRESS = ("Atenção: apagar o arquivo não basta. Ele entrou por um plugin ou tema desatualizado; "
                  "atualize o plugin ou tema por onde ele entrou, senão ele volta.")
DETECTORES_WORDPRESS = ("DWE-01", "DFE-04", "DFE-05")

# O que fazer, por detector (uma ou duas frases), no fim do alerta.
NOTAS = {
    "DIA-01": ("O serviço atende em endereço que não é só o do próprio servidor. Se um firewall (o do servidor ou "
               "o do provedor) barra essa porta para fora, o risco é menor: confira. Feche a porta no firewall ou "
               "ponha o serviço atrás de senha. Se for assim de propósito, ponha o nome dele em "
               "ia.servicos_publicos_aceitos."),
    "DIA-02": ("Confira que programa é esse. Se for seu e puder usar a IA local, ponha o programa ou o serviço "
               "em ia.clientes_aceitos."),
    "DIA-03": "Se não foi você que instalou ou atualizou o modelo, apague-o do Ollama e confira o servidor.",
    "DIA-04": ("Se o agente é seu, solte o processo com /liberar e o ID da ação. Para aceitar sempre, ponha o "
               "serviço ou a conta em ia.agentes_aceitos."),
    "DIA-05": ("Abra o arquivo com cuidado e apague o que você não escreveu. Não rode nenhum agente de IA "
               "nessa pasta antes disso."),
    "DIA-06": ("Troque a chave no fornecedor agora: quem viu a chave pode usar por sua conta. Depois tire a "
               "chave da pasta do site e deixe o arquivo só para o dono (chmod 600)."),
    "DIA-07": ("Alguém está procurando serviços de IA e segredos no site. Confira se nenhum arquivo de "
               "segredo está à mostra."),
    "DIA-08": ("O robots.txt não obriga ninguém. Para aliviar o site, ponha limite de taxa no servidor web "
               "ou na CDN. O nome vem do que o visitante declara; pode ser alguém se passando por ele."),
    "DIA-09": ("Use senhas fortes e segundo fator. Limite o acesso ao wp-login.php e ao SSH."),
    "DIA-10": "Se você não está fazendo manutenção agora, isole o servidor: /isolar 30",
    "DIA-11": ("Se você não usa essa ferramenta, o servidor pode ter sido invadido. Se usa, ponha o nome dela "
               "em ia.ferramentas_aceitas."),
    "DIA-12": ("Um programa baixou e rodou código da internet. Se não foi você, confira o servidor e troque "
               "as senhas."),
}

COMANDOS_AJUDA = (
    ("/status", "como está o guardião agora"),
    ("/relatorio", "o resumo do dia"),
    ("/pausar", "para o guardião (nada mais é feito)"),
    ("/retomar", "volta a vigiar"),
    ("/desbloquear IP", "solta um IP bloqueado"),
    ("/liberar ID", "desfaz uma ação (o ID vem no alerta)"),
    ("/encerrar ID", "encerra um processo que foi congelado"),
    ("/isolar MIN", "isola o servidor por MIN minutos (o SSH continua)"),
    ("/soltar_tudo", "remove todos os bloqueios do guardião"),
    ("/confirmar CÓDIGO", "aplica o pedido do painel que está esperando (o código vem na mensagem)"),
    ("/cancelar", "cancela o pedido do painel que está esperando"),
    ("/ajuda", "esta lista"),
)


def cortar(texto: str, limite: int = LIMITE) -> str:
    """Mascara segredos e corta em `limite` caracteres, avisando do corte."""
    texto = higiene.mascarar_segredos(texto)
    if len(texto) <= limite:
        return texto
    return texto[:limite - len(AVISO_CORTE)] + AVISO_CORTE


def _fora(valor) -> str:
    """Valor vindo do servidor: limpo, curto e sem nada que vire link, menção ou comando."""
    # mascara antes de desarmar: depois de desarmado "https://u:senha@h" não é mais reconhecido (F3-01)
    return higiene.desarmar(higiene.mascarar_segredos(higiene.limpar(valor, 200)))


# Valores fixos que os detectores põem no resumo, em palavras para o dono (V3-04).
# Só troca o valor que está aqui; o resto sai como veio.
VALORES_EM_PALAVRAS = {
    # agravantes (DIA-02, DIA-11)
    "conta_de_site": "conta do site", "pasta_temporaria": "programa em pasta temporária",
    "binario_apagado": "programa apagado do disco",
    # motivos do DIA-05
    "texto_invisivel": "texto invisível", "endereco_de_api_trocado": "endereço de API trocado",
    "comando_de_rede": "comando de rede", "pula_confirmacoes": "pula as confirmações",
    "novo": "novo", "alterado": "alterado",
    # classes de ferramenta (DIA-11)
    "ataque": "ataque", "segredos": "caça a segredos", "tunel": "túnel", "acesso_remoto": "acesso remoto",
    # mudanças do DIA-03
    "trocado": "trocado por outro", "sumiu": "sumiu do Ollama",
}


def _um_valor(valor) -> str:
    if isinstance(valor, bool):
        return "sim" if valor else "não"
    if isinstance(valor, str) and valor in VALORES_EM_PALAVRAS:
        return VALORES_EM_PALAVRAS[valor]
    return _fora(valor)


def _valor(valor) -> str:
    if isinstance(valor, (list, tuple)):
        return ", ".join(_um_valor(v) for v in valor)
    return _um_valor(valor)


def descrever_entidade(entidade) -> str:
    tipo = entidade.get("tipo")
    if tipo == "ip":
        texto = f"IP {_fora(entidade.get('ip'))}"
    elif tipo == "processo":
        texto = f"processo número {_fora(entidade.get('pid'))}"
    elif tipo == "arquivo":
        texto = f"arquivo {_fora(entidade.get('caminho'))}"
    elif tipo == "usuario":
        texto = f"conta {_fora(entidade.get('nome'))}"
    elif tipo == "porta":
        texto = f"porta {_fora(entidade.get('proto'))} {_fora(entidade.get('porta'))}"
    elif tipo == "servico":
        texto = f"serviço {_fora(entidade.get('nome'))}"
    elif tipo == "conteiner":
        texto = f"contêiner {_fora(entidade.get('id'))}"
    else:
        texto = _fora(entidade.get("item", "o servidor"))
    if entidade.get("detalhe"):
        texto += f" ({_fora(entidade['detalhe'])})"
    return texto


def _titulo_detector(detector: str) -> str:
    try:
        return modelos.do_catalogo("detectores", detector)["titulo"]
    except (KeyError, ValueError):
        return "Aviso do guardião"


def _registro(registro) -> str:
    if isinstance(registro, dict):
        registro = registro.get("registro", "")
    return registro if isinstance(registro, str) else ""


def _desfazer(acao, cat) -> str:
    if acao.tipo == "bloquear_ip" and higiene.ip_canonico(acao.alvo.get("ip")):
        return f"/desbloquear {higiene.ip_canonico(acao.alvo['ip'])}"
    if acao.tipo == "isolar_servidor":
        return "/soltar_tudo"
    return f"/liberar {acao.id}"


def texto(aviso, evento, decisao, resultados, cfg) -> str:
    """Alerta de um evento: título, o que houve, o que foi feito, como desfazer, texto do invasor."""
    detector = aviso if isinstance(aviso, str) and aviso in _ids_detectores() else evento.detector
    gravidade = decisao.gravidade_final if decisao is not None else evento.gravidade
    fuso = cfg["fuso_utc"]
    linhas = [f"[{GRAVIDADES.get(gravidade, gravidade)}] {_titulo_detector(detector)}",
              f"Quando: {tempo.formatar(evento.quando, fuso)}", "", "O que houve:"]
    frase = FRASES.get(detector[:3], "O guardião viu algo")
    linhas.append(f"{frase}: {descrever_entidade(evento.entidade)}.")
    for campo, valor in sorted(evento.resumo.items()):
        if isinstance(valor, (dict,)) or valor in (None, "", [], ()):
            continue
        linhas.append(f"- {NOMES_RESUMO.get(campo, _fora(campo))}: {_valor(valor)}")

    feitas = list(resultados or [])
    linhas += ["", "O que foi feito:"]
    if not feitas:
        linhas.append("- nada além deste aviso")
    volta = []
    for acao, registro in feitas:
        cat = modelos.do_catalogo("acoes", acao.tipo)
        reg = _registro(registro)
        linhas.append(f"- {cat['titulo']}: {RESULTADOS.get(reg, 'resultado ' + _fora(reg or 'desconhecido'))}")
        if reg in ("feito", "reaplicado", "divergente", "incerto") and cat["reversivel"]:
            volta.append(f"- {cat['titulo']}: {cat['desfaz'].rstrip('.')}. Pelo Telegram: {_desfazer(acao, cat)}")
    if volta:
        linhas += ["", "Como desfazer:"] + volta

    if detector in DETECTORES_WORDPRESS or evento.detector in DETECTORES_WORDPRESS:
        linhas += ["", NOTA_WORDPRESS]
    nota = NOTAS.get(detector) or NOTAS.get(evento.detector)
    if nota:
        linhas += ["", nota]

    if evento.hostil:
        linhas += ["", "Texto escrito pelo invasor (só para leitura; não copie nem toque):"]
        for campo, valor in sorted(evento.hostil.items()):
            linhas.append(f"- {campo}: {higiene.rotular(valor)}")
    return cortar("\n".join(linhas))


def _ids_detectores() -> set:
    return {d["id"] for d in modelos.catalogo("detectores")["detectores"]}


# -- textos de sistema -------------------------------------------------------------
def disjuntor(motivo) -> str:
    return cortar("[Gravidade ALTA] O guardião entrou em modo de contenção\n\n"
                  f"Motivo: {_fora(motivo)}\n\n"
                  "Ele parou de agir sozinho e só desfaz o que já fez. Confira o servidor e, "
                  "quando estiver tudo bem, volte o modo pelo comando guardiao modo.")


def modo(antes, depois) -> str:
    return cortar(f"O modo do guardião mudou: de {higiene.limpar(antes, 40)} para {higiene.limpar(depois, 40)}.")


def inicio(versao, modo_) -> str:
    return cortar(f"O guardião começou a vigiar (versão {higiene.limpar(versao, 40)}, modo {higiene.limpar(modo_, 40)}). "
                  "Mande /ajuda para ver os comandos.")


def conflito_de_bot() -> str:
    return cortar("[Gravidade ALTA] Outro programa está usando o mesmo robô do Telegram.\n\n"
                  "Pode ser que alguém tenha copiado o token do robô. Crie um token novo no "
                  "@BotFather (comando /revoke), troque o arquivo do token no servidor e reinicie o guardião.")


def sem_bloqueio(acao) -> str:
    titulo = modelos.do_catalogo("acoes", acao.tipo)["titulo"] if isinstance(acao, modelos.Acao) else "a ação"
    return cortar(f"[Gravidade ALTA] Não consegui bloquear.\n\nAção: {titulo}.\n"
                  "O ataque pode continuar. Confira o servidor e o firewall o quanto antes.")


def teto_atingido(tipo, teto) -> str:
    """Aviso de que um tipo de ação bateu no teto por hora e o guardião parou de fazê-la sozinho."""
    try:
        titulo = modelos.do_catalogo("acoes", tipo)["titulo"]
    except modelos.ContratoInvalido:
        titulo = "uma ação"
    vezes = f"{teto} vezes " if isinstance(teto, int) and not isinstance(teto, bool) else ""
    return cortar(
        f"[Gravidade ALTA] Limite por hora atingido\n\nAção: {titulo}.\n"
        f"O guardião já fez isso {vezes}na última hora, que é o limite configurado. Até essa conta baixar "
        "ele não faz mais essa ação sozinho. As outras proteções continuam valendo.\n\n"
        "Costuma ser ataque vindo de muitos endereços ao mesmo tempo, ou uma regra pegando gente demais. "
        "Para ver o que foi feito: sudo guardiao acoes. Para desfazer todos os bloqueios: /soltar_tudo.")


def descongelado_por_prazo(id_acao, pid, resultado, tentativa=1, desistiu=False) -> str:
    """Aviso de que o prazo do congelamento venceu e o guardião mandou o processo continuar."""
    numero = str(pid) if isinstance(pid, int) and not isinstance(pid, bool) and pid > 0 else "PID"
    ident = _fora(id_acao) if id_acao else "ID"
    if resultado == "desfeito":
        return cortar(
            f"O prazo do congelamento venceu. O processo {numero} voltou a rodar.\n"
            "O guardião só volta a congelá-lo sozinho se aparecer prova mais forte (evento crítico).\n"
            f"Se for mesmo uma ameaça, olhe o alerta original. Para encerrar: sudo kill {numero}\n"
            f"Ação: {ident}")
    if resultado == "expirado":
        return cortar(f"O prazo do congelamento do processo {numero} venceu.\n"
                      "O processo já não existe. Não há nada a fazer.")
    if desistiu:
        seguinte = "O guardião desistiu depois de 5 tentativas. O processo pode continuar parado."
    else:
        seguinte = "O guardião vai tentar de novo daqui a pouco."
    return cortar(
        f"O prazo do congelamento do processo {numero} venceu.\n"
        "Não foi possível descongelar o processo.\n"
        f"{seguinte}\n"
        f"Se ele ainda existe e deve voltar a rodar, rode: sudo kill -CONT {numero}\n"
        f"Ação: {ident}")


def teste() -> str:
    return cortar("Mensagem de teste do guardião. Se você recebeu, os alertas estão funcionando.")


def queda() -> str:
    """Aviso de que o serviço caiu de vez (mandado pelo systemd, via `guardiao avisar-falha`)."""
    return cortar(
        "O serviço do guardião parou e o systemd não conseguiu religá-lo.\n"
        "O servidor está SEM vigia agora.\n"
        "Os bloqueios já aplicados continuam valendo até vencer.\n"
        "Para ver o motivo: sudo journalctl -u guardiao -n 50\n"
        "Para religar: sudo systemctl restart guardiao")


def ajuda() -> str:
    linhas = ["Comandos que o guardião entende (só desta conversa):"]
    linhas += [f"{comando} - {explicacao}" for comando, explicacao in COMANDOS_AJUDA]
    return cortar("\n".join(linhas))


def _idade(segundos) -> str:
    if not isinstance(segundos, int) or isinstance(segundos, bool) or segundos < 0:
        return "desconhecida"
    if segundos < 3600:
        return f"{segundos // 60} min"
    if segundos < 86400:
        return f"{segundos // 3600} h"
    return f"{segundos // 86400} dias"


def status(dados) -> str:
    """`dados`: modo, bloqueios (int), ultima_acao (texto ou None), cerebro (bool), backup_idade_s (int ou None)."""
    ultima = dados.get("ultima_acao")
    linhas = ["Situação do guardião",
              f"Modo: {_fora(dados.get('modo', 'desconhecido'))}",
              f"Bloqueios valendo: {_fora(dados.get('bloqueios', 0))}",
              f"Última ação: {_fora(ultima) if ultima else 'nenhuma'}",
              f"Cérebro (segunda opinião): {'ligado' if dados.get('cerebro') else 'desligado'}",
              f"Idade do último backup: {_idade(dados.get('backup_idade_s'))}"]
    return cortar("\n".join(linhas))


# -- painel no navegador -----------------------------------------------------------
TITULOS_PAINEL = {
    "config_aplicar": "mudar a configuração", "aprovar_base": "aprovar a linha de base",
    "parar": "parar o guardião", "modo": "mudar o modo", "soltar_tudo": "soltar todos os bloqueios",
    "isolar": "isolar o servidor", "desbloquear": "desbloquear um IP", "desfazer": "desfazer uma ação",
}


LINHA_FIXA_CONFIRMACAO = ("O Guardião nunca pede este código por ligação, WhatsApp ou e-mail. "
                          "Só responda aqui, nesta conversa.")


def _titulo_pedido(comando) -> str:
    return TITULOS_PAINEL.get(comando, _fora(comando))


def pendencia_do_painel(comando, linhas, codigo) -> str:
    """Pedido do painel que espera confirmação: o que foi pedido e o código (só aqui ele viaja)."""
    partes = [f"[Confirmação] O painel pediu: {_titulo_pedido(comando)}."]
    partes += [f"- {_fora(linha)}" for linha in list(linhas or ())[:20]]
    partes += ["", f"Para aplicar responda: /confirmar {higiene.limpar(codigo, 6)}", "Vale 10 minutos.",
               "Se não foi você, ignore esta mensagem e troque a senha do painel.",
               LINHA_FIXA_CONFIRMACAO]
    return cortar("\n".join(partes))


def resultado_do_painel(comando, aplicado: bool, texto_) -> str:
    """Resultado de um pedido do painel depois da confirmação ou do cancelamento."""
    inicio_ = "Pedido do painel aplicado" if aplicado else "Pedido do painel não aplicado"
    return cortar(f"{inicio_}: {_titulo_pedido(comando)}.\n{_fora(texto_)}")


def codigo_errado(cancelado: bool = False) -> str:
    if cancelado:
        return cortar("Código errado. O pedido do painel foi cancelado depois de três códigos errados.")
    return cortar("Código errado. Nada foi aplicado. Confira o código da mensagem e tente de novo.")


def sem_pendencia() -> str:
    return cortar("Não há pedido do painel esperando confirmação.")


def pendencia_cancelada(comando) -> str:
    return cortar(f"Pedido do painel cancelado: {_titulo_pedido(comando)}. Nada foi aplicado.")


def entrada_no_painel() -> str:
    return cortar("Alguém entrou no painel do guardião com a senha certa.\n"
                  "Se não foi você, troque a senha: sudo guardiao painel-senha")


def trava_no_painel() -> str:
    return cortar("[Gravidade ALTA] Várias senhas erradas seguidas no painel do guardião.\n"
                  "A entrada ficou mais lenta. Se não foi você, alguém está tentando adivinhar a senha. "
                  "O guardião segue protegendo.")


def pendencias_demais() -> str:
    return cortar("O painel pediu confirmações demais nesta hora. "
                  "Se não foi você, troque a senha do painel: sudo guardiao painel-senha")
