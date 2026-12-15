"""Leitura e validação do config.json do guardião.

A validação repete, à mão, as regras de `schemas/config.schema.json` (não há
biblioteca de schema no servidor). As faixas são rígidas: têm mínimo e máximo,
e o config só escolhe dentro delas. Tudo tem padrão seguro: um config vazio
vale e deixa o guardião em `observar`. O erro lista todos os problemas, cada
um com o caminho da chave.

`ESPEC` é a tabela única das chaves: dela saem a validação, os padrões e a
documentação. O teste de contratos confere que ela e o schema dizem o mesmo.
"""

from __future__ import annotations

import ipaddress
import posixpath
import re
from pathlib import Path

from . import higiene, ia, tempo
from .modelos import ContratoInvalido, Lista, Mapa, json_estrito

TAMANHO_MAX = 262144          # bytes do arquivo de config
PREFIXO_MIN_V4 = 8            # prefixo de administrador não mais largo que /8
PREFIXO_MIN_V6 = 32           # o equivalente em IPv6: o bloco de um provedor inteiro
CDN_MIN_V4 = 8                # faixa de CDN não mais larga que /8 (IPv4)
CDN_MIN_V6 = 16               # nem que /16 (IPv6)
PRIMEIRO_BLOQUEIO_MAX = "24h"
SUBPASTAS = ("quarentena", "evidencias", "pedidos", "amostras", "relatorios")
# Pastas que nunca podem ser "pasta de upload": a quarentena move arquivos de dentro delas.
PASTAS_PROIBIDAS = ("/etc", "/usr", "/bin", "/sbin", "/lib", "/lib64", "/boot", "/proc", "/sys", "/dev", "/run", "/root",
                    "/var/lib", "/var/log", "/var/spool", "/var/backups", "/var/cache", "/var/mail",
                    "/var/lib/guardiao", "/opt/guardiao")
ADAPTADORES = {"auditd": True, "lynis": True, "crowdsec": True, "fail2ban": True, "wpcli": True, "yarax": True,
               "ssh_audit": True, "docker": True, "bancos": True, "backup": False, "reputacao": False, "batimento": False}

# Formas de texto. A mesma expressão vale aqui e no schema (campo `pattern`).
PADROES = {
    "caminho": r"^/[A-Za-z0-9._@%+=:,~/ -]{0,1023}$",
    "nome": r"^[A-Za-z0-9_][A-Za-z0-9_.@-]{0,63}$",
    "unidade": r"^[A-Za-z0-9_.@:-]{1,240}\.service$",
    "modelo": r"^[A-Za-z0-9][A-Za-z0-9._/:-]{0,119}$",
    "digest": r"^([0-9a-f]{64})?$",
    "repositorio": r"^[A-Za-z0-9._@%+=:,~/-]{0,500}$",
    "programa": r"^/[A-Za-z0-9._/+-]{1,254}$",
    "caminho_ou_vazio": r"^(/[A-Za-z0-9._@%+=:,~/ -]{0,1023})?$",
    # Caminho na forma normal (iscas e pastas de projeto): comparado por igualdade de texto com o que se lê.
    "caminho_normal": r"^/[A-Za-z0-9._@%+=:,~/ -]{0,1023}$",
    "url_loopback": r"^http://(127\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}|\[::1\])(:[0-9]{1,5})?/?$",
    "ip": r"^[0-9A-Fa-f:.]{2,45}$",
    "rede": r"^([0-9.]{7,15}(/([89]|[12][0-9]|3[0-2]))?|[0-9A-Fa-f.]*:[0-9A-Fa-f:.]*(/(3[2-9]|[4-9][0-9]|1[01][0-9]|12[0-8]))?)$",
    "rede_cdn": r"^([0-9.]{7,15}(/([89]|[12][0-9]|3[0-2]))?|[0-9A-Fa-f.]*:[0-9A-Fa-f:.]*(/(1[6-9]|[2-9][0-9]|1[01][0-9]|12[0-8]))?)$",
    # Nome de DNS sem porta: rótulos de 1 a 63 caracteres, sem hífen na ponta, até 253 no total.
    "host": (r"^(?=.{1,253}$)[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
             r"(\.[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$"),
    # Caminho de programa ou nome de serviço do systemd (clientes aceitos da IA local).
    "programa_ou_unidade": r"^(/[A-Za-z0-9._/+-]{1,254}|[A-Za-z0-9_.@:-]{1,240}\.service)$",
    # Listas fechadas de guardiao/ia.py: só os nomes de lá valem.
    "servico_ia": "^(" + "|".join(sorted(ia.NOMES_DE_SERVICOS)) + ")$",
    "ferramenta_ia": "^(" + "|".join(sorted(ia.FERRAMENTAS)) + ")$",
}
_SUBIDA = re.compile(r"(^|/)\.\.(/|$)")  # segmento `..` em caminho; o schema recusa com a mesma expressão
PADRAO_SUBIDA = _SUBIDA.pattern
PADRAO_NAO_NORMAL = r"(^|/)\.\.(/|$)|//|/\.(/|$)|./$"  # o schema recusa caminho_normal com esta expressão
_URL = re.compile(r"http://(?:\[([0-9A-Fa-f:.]+)\]|([0-9.]+))(?::([0-9]+))?/?")
_FORMATO = {
    "caminho": "esperado caminho absoluto, só com letras, números, espaço e . _ @ % + = : , ~ -",
    "caminho_ou_vazio": "esperado caminho absoluto ou vazio",
    "caminho_normal": "escreva o caminho sem barras repetidas, sem /./ e sem barra no fim",
    "programa": "esperado caminho absoluto de programa, só com letras, números e . _ / + -",
    "nome": "esperado nome de conta ou de contêiner (letras, números e . _ @ -)",
    "unidade": "esperado nome de serviço do systemd terminado em .service",
    "modelo": "esperado nome de modelo do Ollama, ex.: qwen3:4b",
    "digest": "esperado vazio ou 64 dígitos hexadecimais minúsculos",
    "repositorio": "esperado repositório sem espaços",
    "url_loopback": "o Ollama só pode ficar em loopback e em porta de 1024 a 65535: use http://127.0.0.1:11434 ou http://[::1]:11434",
    "ip": "não é um endereço IP válido",
    "rede": f"esperado IP ou prefixo de /{PREFIXO_MIN_V4} a /32 (IPv4) ou de /{PREFIXO_MIN_V6} a /128 (IPv6)",
    "rede_cdn": f"esperado IP ou prefixo de /{CDN_MIN_V4} a /32 (IPv4) ou de /{CDN_MIN_V6} a /128 (IPv6)",
    "host": "esperado nome de endereço, como painel.exemplo.com.br (sem porta, sem barra e sem espaço)",
    "programa_ou_unidade": "esperado caminho absoluto de programa ou nome de serviço terminado em .service",
    "servico_ia": "esperado um de " + ", ".join(sorted(ia.NOMES_DE_SERVICOS)),
    "ferramenta_ia": "esperado um de " + ", ".join(sorted(ia.FERRAMENTAS)),
}


class ConfigInvalida(ValueError):
    """Config fora das regras. `problemas` traz todos, cada um com o caminho da chave."""

    def __init__(self, problemas):
        self.problemas = tuple([problemas] if isinstance(problemas, str) else problemas)
        super().__init__("config inválido: " + "; ".join(self.problemas))


# -- tabela das chaves -----------------------------------------------------------
def _int(padrao, minimo, maximo, descricao, nulo=False):
    return {"tipo": "int", "padrao": padrao, "minimo": minimo, "maximo": maximo, "nulo": nulo, "descricao": descricao}


def _bool(padrao, descricao):
    return {"tipo": "bool", "padrao": padrao, "descricao": descricao}


def _enum(padrao, valores, descricao):
    return {"tipo": "enum", "padrao": padrao, "valores": tuple(valores), "descricao": descricao}


def _texto(forma, padrao, descricao):
    return {"tipo": "texto", "forma": forma, "padrao": padrao, "descricao": descricao}


def _lista(item, maximo, descricao, padrao=(), minimo=0):
    """`item` é uma folha (texto, int) ou um objeto {chave: folha} em que todas as chaves são obrigatórias."""
    return {"tipo": "lista", "item": item, "minimo": minimo, "maximo": maximo, "padrao": tuple(padrao), "descricao": descricao}


_PORTA = _int(None, 1, 65535, "porta")
_DURACOES = tuple(tempo.DURACOES)
PRAZOS_CONGELAMENTO = ("15min", "30min", "1h", "2h", "6h", "12h", "24h")
_ATE_24H = tuple(d for d in _DURACOES if tempo.DURACOES[d] <= tempo.DURACOES[PRIMEIRO_BLOQUEIO_MAX])

ESPEC = {
    "versao": _int(1, 1, 1, "Versão do formato do config."),
    "modo_inicial": _enum("observar", ("observar", "proteger"),
                          "Modo em que o guardião parte. `proteger` exige administradores e Telegram definidos."),
    "fuso_utc": _int(-3, -12, 14, "Fuso do dono em horas em relação ao UTC, para as mensagens."),
    "administradores": {
        "ips": _lista(_texto("rede", None, "IP ou prefixo"), 64,
                      "IPs e prefixos que nunca são bloqueados. Prefixo de /8 a /32 (IPv4) ou de /32 a /128 (IPv6)."),
        "usuarios": _lista(_texto("nome", None, "conta"), 32, "Contas de administrador do servidor."),
        "aprender_por_chave": _bool(True, "Login com chave SSH de um administrador ensina o IP de origem."),
        "validade_aprendido_dias": _int(30, 1, 90, "Por quantos dias vale um IP aprendido."),
    },
    "ssh": {
        "portas": _lista(_PORTA, 8, "Portas do SSH; o guardião nunca as fecha.", (22,), minimo=1),
        "limiar_falhas": _int(8, 3, 30, "Falhas de um IP, dentro da janela, que contam como força bruta."),
        "janela_s": _int(600, 60, 3600, "Janela das falhas, em segundos."),
        "limiar_distribuida": _int(30, 5, 500, "IPs diferentes falhando na janela que contam como ataque distribuído."),
    },
    "bloqueio": {
        "primeiro": _enum("1h", _ATE_24H, "Prazo do primeiro bloqueio de um IP (até 24 h)."),
        "segundo": _enum("24h", _DURACOES, "Prazo do segundo bloqueio do mesmo IP."),
        "teto": _enum("7d", _DURACOES, "Prazo do terceiro bloqueio em diante (até 7 dias)."),
    },
    "tetos": {
        "bloqueios_hora": _int(60, 1, 300, "Bloqueios de IP por hora. Ao atingir, o guardião avisa o dono "
                                               "e para de bloquear sozinho até a conta baixar."),
        "desbloqueios_hora": _int(120, 1, 600, "Desbloqueios de IP por hora."),
        "fechamentos_hora": _int(10, 1, 30, "Fechamentos de porta por hora."),
        "saidas_hora": _int(20, 1, 60, "Bloqueios de saída por hora."),
        "congelamentos_hora": _int(10, 1, 30, "Processos congelados por hora."),
        "encerramentos_hora": _int(5, 1, 20, "Processos encerrados por hora."),
        "sessoes_hora": _int(5, 1, 20, "Sessões encerradas por hora."),
        "evidencias_hora": _int(20, 1, 60, "Coletas de evidência por hora."),
        "alertas_hora": _int(30, 1, 120, "Alertas na hora por hora; o resto vai para o resumo."),
        "recriacoes_hora": _int(6, 1, 12, "Recriações da tabela do firewall por hora."),
    },
    "ollama": {
        "ligado": _bool(True, "Usar o cérebro. Desligado, vale só a regra fixa."),
        "url": _texto("url_loopback", "http://127.0.0.1:11434", "Endereço do Ollama; só loopback (127.0.0.0/8 ou ::1), em http."),
        "modelo": _texto("modelo", "qwen3:4b", "Modelo aprovado."),
        "digest": _texto("digest", "", "Impressão digital do modelo aprovado (64 hex); vazio antes do avaliar-modelo."),
        "uid": _int(None, 1, 65533, "UID da conta do Ollama, para a regra do firewall; nulo se não se sabe.", nulo=True),
        "uids_extras": _lista(_int(None, 1, 65533, "UID"), 16,
                              "UIDs de outras contas do servidor que podem usar o Ollama local (programas seus que consultam o modelo). "
                              "O root e a conta do Ollama já podem."),
        "orcamento_hora": _int(120, 1, 240, "Chamadas ao modelo por hora."),
        "fila": _int(50, 1, 200, "Perguntas esperando na fila."),
        "tempo_limite_s": _int(60, 5, 120, "Tempo máximo de uma resposta."),
        "tempo_conexao_s": _int(3, 1, 10, "Tempo máximo para conectar."),
    },
    "telegram": {
        "id_dono": _int(None, 1, 9999999999999, "Id numérico do dono no Telegram; nulo enquanto não configurado.", nulo=True),
        "arquivo_token": _texto("caminho", "/etc/guardiao/segredos/telegram", "Arquivo (root, 0600) com o token do robô."),
        "tempo_limite_s": _int(20, 5, 60, "Tempo máximo de uma chamada ao Telegram."),
    },
    "web": {
        "pastas_upload": _lista(_texto("caminho", None, "pasta"), 64, "Pastas de upload vigiadas; a quarentena só age dentro delas."),
        "sites_wordpress": _lista({"caminho": _texto("caminho", None, "Raiz do site."),
                                   "usuario": _texto("nome", None, "Conta do site; o wp-cli roda com ela.")}, 32,
                                  "Sites WordPress."),
        "logs": _lista(_texto("caminho", None, "arquivo"), 32, "Logs de acesso do servidor web."),
        "usuarios_web": _lista(_texto("nome", None, "conta"), 16, "Contas do servidor web e do PHP.", ("www-data",)),
        "comandos_aceitos": _lista(_texto("programa", None, "programa"), 16,
                                   "Programas que o servidor web pode chamar por `sh -c` sem alarme (ex.: o envio de e-mail do PHP).",
                                   ("/usr/sbin/sendmail",)),
        "cdn_redes": _lista(_texto("rede_cdn", None, "IP ou prefixo"), 64,
                            "Faixas de IP da CDN ou do proxy que fica na frente do site. "
                            "O guardião nunca carrega lista de reputação que toque nelas."),
        "bloqueio_automatico": _bool(False, "Bloquear IP por log web. Desligado por padrão: atrás de CDN o IP é o da CDN."),
        "limiar_erros": _int(100, 20, 5000, "Erros de um IP, dentro da janela, que contam como rajada."),
        "janela_s": _int(300, 60, 3600, "Janela dos erros web, em segundos."),
    },
    "docker": {
        "privilegiados_permitidos": _lista(_texto("nome", None, "contêiner"), 32, "Contêineres que podem ser privilegiados."),
        "sock_permitido": _lista(_texto("nome", None, "contêiner"), 32, "Contêineres que podem montar o docker.sock."),
    },
    "bancos": {
        "redis_portas": _lista(_PORTA, 8, "Portas do Redis em 127.0.0.1 a consultar.", (6379,)),
        "postgres": _bool(True, "Consultar as regras do PostgreSQL."),
        "mysql": _bool(True, "Consultar as contas do MySQL ou MariaDB."),
    },
    "adaptadores": {nome: _bool(ligado, f"Usar o adaptador {nome}.") for nome, ligado in ADAPTADORES.items()},
    "iscas": {
        "arquivos": _lista(_texto("caminho_normal", None, "arquivo"), 32, "Arquivos-isca vigiados pelo auditd."),
        "excecoes": _lista(_texto("caminho_normal", None, "executável"), 16, "Executáveis que podem ler as iscas (o backup)."),
    },
    "backup": {
        "ferramenta": _enum("nenhuma", ("nenhuma", "restic", "borg"), "Ferramenta de backup em uso."),
        "repositorio": _texto("repositorio", "", "Repositório; nunca com senha dentro."),
        "arquivo_senha": _texto("caminho_ou_vazio", "", "Arquivo (root, 0600) com a senha do repositório."),
        "idade_max_h": _int(26, 1, 168, "Idade máxima do último backup, em horas."),
    },
    "reputacao": {
        "idade_max_h": _int(72, 24, 168, "Idade máxima da lista Spamhaus DROP antes de avisar."),
    },
    "batimento": {
        "arquivo_url": _texto("caminho", "/etc/guardiao/segredos/batimento", "Arquivo (root, 0600) com o endereço do aviso de queda."),
        "intervalo_s": _int(60, 30, 3600, "Intervalo entre sinais."),
    },
    "essenciais": {
        "dns": _lista(_texto("ip", None, "IP"), 8, "Servidores DNS que nunca são bloqueados, além dos detectados."),
        "gateway": _lista(_texto("ip", None, "IP"), 4, "Gateways que nunca são bloqueados, além dos detectados."),
        "extras": _lista(_texto("rede", None, "IP ou prefixo"), 32, "Outros destinos que continuam alcançáveis no isolamento."),
    },
    "protegidos": {
        "unidades": _lista(_texto("unidade", None, "unidade"), 64,
                           "Serviços do sistema cujos processos nunca são congelados nem encerrados; tudo que o serviço lançar fica protegido."),
        "executaveis": _lista(_texto("caminho", None, "executável"), 64,
                              "Executáveis que nunca são congelados nem encerrados; só vale quando o arquivo em execução é o mesmo desse caminho."),
    },
    "quarentena": {
        "tamanho_max_mb": _int(50, 1, 50, "Maior arquivo que vai para a quarentena."),
        "teto_hora": _int(20, 1, 60, "Arquivos em quarentena por hora."),
    },
    "isolamento": {
        "max_min": _int(60, 1, 60, "Duração máxima de um /isolar, em minutos."),
    },
    "congelamento": {
        "prazo": _enum("1h", PRAZOS_CONGELAMENTO,
                       "Por quanto tempo um processo fica congelado antes de voltar a rodar sozinho."),
    },
    "dados": {
        "pasta": _texto("caminho", "/var/lib/guardiao", "Pasta de dados; as subpastas têm nome fixo (config.SUBPASTAS)."),
    },
    "vigia": {
        "rapida_s": _int(10, 5, 60, "Cadência rápida: registros, portas, processos."),
        "media_s": _int(60, 30, 600, "Cadência média: sessões, contas, chaves, agendamentos."),
        "lenta_s": _int(900, 300, 3600, "Cadência lenta: uploads, SSH efetivo, firewall, Ollama."),
        "hora_diaria": _int(6, 0, 23, "Hora local da rotina diária e do resumo."),
    },
    "disco": {
        "uso_max_pct": _int(90, 50, 99, "Uso de disco que dispara o alerta."),
    },
    "registros": {
        "max_linhas_ciclo": _int(5000, 100, 50000, "Teto de linhas de log lidas por ciclo."),
        "enxurrada_por_min": _int(3000, 100, 100000, "Linhas por minuto que contam como enxurrada."),
    },
    "arquivos": {
        "criticos_extras": _lista(_texto("caminho", None, "caminho"), 64, "Arquivos e pastas críticos além da lista fixa."),
        "certificados": _lista(_texto("caminho", None, "caminho"), 32, "Certificados TLS a conferir."),
        "aviso_certificado_dias": _int(14, 1, 60, "Dias antes do vencimento para avisar."),
    },
    "painel": {
        "ligado": _bool(False, "Ligar o painel no navegador. Desligado, o guardião não publica nada para ele."),
        "porta": _int(8787, 1024, 65535, "Porta do painel em 127.0.0.1. Só muda pela linha de comando."),
        "conta": _texto("nome", "guardiao-painel", "Conta do sistema com que o painel roda, sem poderes."),
        "pasta_troca": _texto("caminho", "/run/guardiao-painel",
                              "Pasta onde o guardião publica os dados e o painel deixa os pedidos."),
        "arquivo_senha": _texto("caminho", "/var/lib/guardiao-painel/senha.json",
                                "Arquivo com o resumo da senha do painel; grave com guardiao painel-senha."),
        "sessao_min": _int(30, 5, 240, "Minutos sem mexer na tela até a sessão do painel cair."),
        "https": _bool(False, "Ligue quando o painel fica atrás de um proxy com HTTPS: o cookie passa a ser Secure."),
        "nomes": _lista(_texto("host", None, "nome"), 8,
                        "Nomes de endereço aceitos além de 127.0.0.1 e localhost (para quem usa proxy), sem porta."),
        "conversa": {
            "ligada": _bool(True, "Mostrar a conversa com o guardião no painel."),
            "explicar": _bool(True, "Pedir à IA local uma explicação curta abaixo de cada resposta da conversa."),
            "orcamento_hora": _int(30, 0, 120, "Explicações da IA por hora pedidas pela conversa."),
        },
    },
    "ia": {
        "servicos_publicos_aceitos": _lista(_texto("servico_ia", None, "serviço"), 20,
                                            "Serviços de IA (nomes de ia.SERVICOS) que o dono expõe de propósito."),
        "clientes_aceitos": _lista(_texto("programa_ou_unidade", None, "programa ou serviço"), 20,
                                   "Programas ou serviços do systemd que podem usar a IA local."),
        "agentes_aceitos": _lista(_texto("nome", None, "serviço ou conta"), 20,
                                  "Serviços ou contas onde um agente de IA pode rodar sem confirmações."),
        "ferramentas_aceitas": _lista(_texto("ferramenta_ia", None, "ferramenta"), 20,
                                      "Ferramentas da lista (ia.FERRAMENTAS) que o dono usa de verdade."),
        "pastas_de_projeto": _lista(_texto("caminho_normal", None, "pasta"), 20,
                                    "Pastas onde mais procurar arquivos de agente de IA e chaves de API."),
        "limiar_sondas": _int(5, 2, 100, "Sondagens de IA ou de segredos de um IP, na janela web, que viram evento."),
        "limiar_plugins": _int(15, 5, 200, "Plugins distintos do WordPress sondados por um IP na janela web."),
        "rastreadores_limiar": _int(600, 50, 100000, "Pedidos de rastreadores de IA na janela web que pesam no site."),
        "lenta_janela_h": _int(6, 1, 24, "Janela da pulverização lenta de senhas, em horas."),
        "lenta_ips": _int(50, 5, 1000, "IPs distintos, cada um com poucas tentativas, que contam como pulverização."),
        "lenta_max_por_ip": _int(4, 1, 20, "Tentativas por IP que ainda contam como poucas."),
        "rajada_janela_s": _int(600, 60, 3600, "Janela da invasão em velocidade de máquina, em segundos."),
        "rajada_grupos": _int(3, 2, 6, "Grupos distintos de detector com alerta grave na janela da rajada."),
    },
}


# -- valores somente leitura -----------------------------------------------------
class Secao(Mapa):
    """Parte do config: dict somente leitura que também se lê por atributo (`cfg.ssh.limiar_falhas`)."""

    __slots__ = ()

    def __getattr__(self, nome):
        try:
            return self[nome]
        except KeyError:
            raise AttributeError(f"chave de config desconhecida: {nome}") from None


class Config(Secao):
    """O config validado, com os padrões preenchidos. Imutável."""

    __slots__ = ()

    def pasta_de(self, nome: str) -> str:
        """Subpasta de dados (`quarentena`, `evidencias`, `pedidos`, `amostras`, `relatorios`)."""
        if nome not in SUBPASTAS:
            raise KeyError(f"subpasta de dados desconhecida: {nome}")
        return f"{self['dados']['pasta'].rstrip('/')}/{nome}"

    @property
    def escalada(self) -> tuple:
        """Prazos do primeiro, do segundo e dos demais bloqueios do mesmo IP."""
        b = self["bloqueio"]
        return (b["primeiro"], b["segundo"], b["teto"])


# -- validação -------------------------------------------------------------------
def _texto_ok(forma: str, valor, onde: str, problemas: list):
    """Confere um texto pela forma e devolve o valor normalizado (ou None se inválido)."""
    if not isinstance(valor, str):
        problemas.append(f"{onde}: esperado texto")
        return None
    if not re.fullmatch(PADROES[forma], valor):
        problemas.append(f"{onde}: {_FORMATO[forma]}")
        return None
    if forma in ("caminho", "caminho_ou_vazio", "caminho_normal") and _SUBIDA.search(valor):
        problemas.append(f"{onde}: caminho não pode ter `..`")
        return None
    if forma == "caminho_normal" and (posixpath.normpath(valor) != valor or "//" in valor):
        problemas.append(f"{onde}: {_FORMATO[forma]}")
        return None
    if forma in ("programa", "programa_ou_unidade") and ".." in valor:
        problemas.append(f"{onde}: caminho não pode ter `..`")
        return None
    if forma == "url_loopback":
        return _url_loopback(valor, onde, problemas)
    if forma == "ip":
        ip = higiene.ip_canonico(valor)
        if ip is None or ipaddress.ip_address(ip).is_unspecified:
            problemas.append(f"{onde}: {_FORMATO[forma]}")
            return None
        return ip
    if forma == "rede":
        return _rede(valor, onde, problemas)
    if forma == "rede_cdn":
        return _rede_cdn(valor, onde, problemas)
    return valor


def _url_loopback(valor: str, onde: str, problemas: list):
    """O endereço do Ollama só vale em loopback. A decisão é do `ipaddress`, não do texto."""
    partes = _URL.fullmatch(valor)
    try:
        ip = ipaddress.ip_address(partes.group(1) or partes.group(2)) if partes else None
    except ValueError:
        ip = None
    porta = int(partes.group(3)) if partes and partes.group(3) else 11434
    if ip is None or not ip.is_loopback or not 1024 <= porta <= 65535:
        problemas.append(f"{onde}: {_FORMATO['url_loopback']}")
        return None
    return valor.rstrip("/")


def _rede(valor: str, onde: str, problemas: list):
    rede = higiene.rede_canonica(valor)
    if rede is None:
        problemas.append(f"{onde}: não é IP nem prefixo válido (prefixo sem bits de máquina, ex.: 203.0.113.0/24)")
        return None
    objeto = ipaddress.ip_network(rede)
    minimo = PREFIXO_MIN_V4 if objeto.version == 4 else PREFIXO_MIN_V6
    if objeto.prefixlen < minimo or objeto.network_address.is_unspecified:
        problemas.append(f"{onde}: {_FORMATO['rede']}")
        return None
    return rede


def _rede_cdn(valor: str, onde: str, problemas: list):
    """Faixa de CDN: bits de máquina são zerados; não pode ser mais larga que /8 (IPv4) ou /16 (IPv6)."""
    rede = higiene.rede_canonica(valor, estrita=False)
    objeto = ipaddress.ip_network(rede) if rede else None
    if objeto is None or objeto.prefixlen < (CDN_MIN_V4 if objeto.version == 4 else CDN_MIN_V6):
        problemas.append(f"{onde}: {_FORMATO['rede_cdn']}")
        return None
    return rede


def _folha(valor, espec, onde: str, problemas: list):
    tipo = espec["tipo"]
    if valor is None and espec.get("nulo"):
        return None
    if tipo == "int":
        if isinstance(valor, bool) or not isinstance(valor, int):
            problemas.append(f"{onde}: esperado número inteiro")
        elif not espec["minimo"] <= valor <= espec["maximo"]:
            problemas.append(f"{onde}: deve ficar entre {espec['minimo']} e {espec['maximo']}")
        else:
            return valor
    elif tipo == "bool":
        if isinstance(valor, bool):
            return valor
        problemas.append(f"{onde}: esperado true ou false")
    elif tipo == "enum":
        if isinstance(valor, str) and valor in espec["valores"]:
            return valor
        problemas.append(f"{onde}: esperado um de {', '.join(espec['valores'])}")
    elif tipo == "texto":
        return _texto_ok(espec["forma"], valor, onde, problemas)
    else:
        return _lista_ok(valor, espec, onde, problemas)
    return None


def _lista_ok(valor, espec, onde: str, problemas: list):
    if not isinstance(valor, list):
        problemas.append(f"{onde}: esperada lista")
        return None
    if not espec["minimo"] <= len(valor) <= espec["maximo"]:
        problemas.append(f"{onde}: de {espec['minimo']} a {espec['maximo']} itens")
        return None
    itens = []
    for i, item in enumerate(valor):
        lugar = f"{onde}[{i}]"
        if "tipo" in espec["item"]:
            itens.append(_folha(item, espec["item"], lugar, problemas))
        else:
            itens.append(_secao(item, espec["item"], lugar, problemas, completa=True))
    textos = [repr(i) for i in itens]
    if len(set(textos)) != len(textos) and None not in itens:
        problemas.append(f"{onde}: item repetido")
    return itens


def _secao(valor, espec, onde: str, problemas: list, completa: bool = False):
    """Confere um objeto: chave desconhecida é erro; chave ausente recebe o padrão (ou é erro, se `completa`)."""
    prefixo = f"{onde}." if onde else ""
    if not isinstance(valor, dict):
        problemas.append(f"{onde or 'config'}: esperado objeto")
        return None
    for chave in valor:
        if chave not in espec:
            problemas.append(f"{prefixo}{higiene.limpar(chave, 40)}: chave desconhecida")
    saida = {}
    for chave, sub in espec.items():
        lugar = f"{prefixo}{chave}"
        if chave not in valor:
            if completa:
                problemas.append(f"{lugar}: chave obrigatória")
            saida[chave] = _padrao(sub)
        elif "tipo" in sub:
            saida[chave] = _folha(valor[chave], sub, lugar, problemas)
        else:
            saida[chave] = _secao(valor[chave], sub, lugar, problemas)
    return saida


def _padrao(espec):
    if "tipo" not in espec:
        return {chave: _padrao(sub) for chave, sub in espec.items()}
    return list(espec["padrao"]) if espec["tipo"] == "lista" else espec["padrao"]


def _regras_cruzadas(c: dict, problemas: list) -> None:
    """Regras entre chaves. Só rodam com as chaves individuais já válidas."""
    b = c["bloqueio"]
    if not tempo.segundos(b["primeiro"]) <= tempo.segundos(b["segundo"]) <= tempo.segundos(b["teto"]):
        problemas.append("bloqueio: os prazos devem crescer (primeiro <= segundo <= teto)")
    v = c["vigia"]
    if not v["rapida_s"] < v["media_s"] < v["lenta_s"]:
        problemas.append("vigia: as cadências devem crescer (rapida_s < media_s < lenta_s)")
    if c["modo_inicial"] == "proteger":
        if not c["administradores"]["ips"]:
            problemas.append("administradores.ips: modo_inicial proteger exige ao menos um IP de administrador")
        if c["telegram"]["id_dono"] is None:
            problemas.append("telegram.id_dono: modo_inicial proteger exige o Telegram configurado")
    if c["backup"]["ferramenta"] != "nenhuma" and not c["backup"]["repositorio"]:
        problemas.append("backup.repositorio: obrigatório quando backup.ferramenta não é nenhuma")
    for i, pasta in enumerate(c["web"]["pastas_upload"]):
        limpa = pasta.rstrip("/")
        if limpa.count("/") < 2 or any(limpa == p or limpa.startswith(p + "/") for p in PASTAS_PROIBIDAS):
            problemas.append(f"web.pastas_upload[{i}]: pasta de sistema ou rasa demais não pode ser pasta de upload")
    if c["dados"]["pasta"].rstrip("/").count("/") < 2:
        problemas.append("dados.pasta: use uma pasta própria, como /var/lib/guardiao")


def validar(dados) -> Config:
    """Confere um config já lido e devolve o `Config` com os padrões preenchidos.

    Levanta ConfigInvalida com todos os problemas encontrados.
    """
    problemas: list[str] = []
    normal = _secao(dados, ESPEC, "", problemas)
    if not problemas:
        _regras_cruzadas(normal, problemas)
    if problemas:
        raise ConfigInvalida(problemas)
    return _montar(normal, Config)


def _montar(valor, classe=Secao):
    if isinstance(valor, dict):
        return classe((chave, _montar(item)) for chave, item in valor.items())
    return Lista(_montar(item) for item in valor) if isinstance(valor, list) else valor


def padrao() -> Config:
    """O config só com os padrões: o que vale quando o arquivo é `{}`."""
    return validar({})


def carregar(caminho) -> Config:
    """Lê e valida o arquivo de config. JSON com chave repetida, NaN ou infinito é recusado."""
    try:
        bruto = Path(caminho).read_bytes()
    except OSError as e:
        raise ConfigInvalida(f"não foi possível ler {caminho}: {e.strerror or 'erro'}") from None
    if len(bruto) > TAMANHO_MAX:
        raise ConfigInvalida(f"{caminho} passa de {TAMANHO_MAX} bytes")
    try:
        dados = json_estrito(bruto.decode("utf-8"))
    except UnicodeDecodeError:
        raise ConfigInvalida(f"{caminho} não está em UTF-8") from None
    except ContratoInvalido as e:
        raise ConfigInvalida(f"{caminho}: {e}") from None
    return validar(dados)


def chaves(espec=None, prefixo: str = "") -> dict:
    """Todas as folhas de `ESPEC` por caminho (`ssh.limiar_falhas`), para documentação e testes."""
    saida = {}
    for chave, sub in (ESPEC if espec is None else espec).items():
        if "tipo" in sub:
            saida[prefixo + chave] = sub
        else:
            saida.update(chaves(sub, f"{prefixo}{chave}."))
    return saida
