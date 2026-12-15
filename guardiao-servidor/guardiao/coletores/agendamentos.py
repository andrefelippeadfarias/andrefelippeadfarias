"""Coletor de persistência agendada: `agendamento`, `unidade_systemd` e `arquivo_inicializacao`.

Cron (sistema, cron.d, pastas periódicas, anacron, crontab de cada usuário, inclusive sem shell), at,
unidades do systemd escritas pelo administrador (/etc e /run) mais os temporizadores ativos
de outras pastas, e os arquivos que rodam no login ou na partida. A linha de comando do cron
e o ExecStart são texto de terceiros: só vão no campo hostil. Link nunca é seguido.

O limite de MAX_LINHAS conta só linha útil (comentário e linha vazia não gastam o limite), para que
milhares de linhas "#" não escondam a entrada que vem depois. Fonte que não pôde ser lida por inteiro
(linhas úteis demais; crontab de usuário truncado, com tempo esgotado ou com código recusado) vira um
fato de agendamento "ilegivel: causa", que o DPE-01 avisa como novo, sem apagar os fatos das outras fontes.
"""
from __future__ import annotations

import re

from guardiao import higiene, modelos, sistema, tempo
from guardiao.coletores.comum import Coleta, motivo
from guardiao.coletores.contas import _analisar_passwd

TIPOS = ("agendamento", "unidade_systemd", "arquivo_inicializacao")
MAX_ARQUIVO = 4 * 1024 * 1024
MAX_RESUMO = 64 * 1024 * 1024
MAX_LISTA = 2000
MAX_LINHAS = 5000
_ERROS = (OSError, ValueError, KeyError, IndexError)
_SEM_ARQUIVO = (FileNotFoundError, NotADirectoryError)
_SHELLS_SEM_LOGIN = ("/usr/sbin/nologin", "/sbin/nologin", "/bin/false", "/usr/bin/false", "/bin/sync")
# cron e run-parts só aceitam estes nomes em cron.d e nas pastas periódicas (Debian)
_NOME_CRON = re.compile(r"[A-Za-z0-9_-]+")
_USUARIO = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]{0,31}\$?")
_PERIODICAS = ("hourly", "daily", "weekly", "monthly")
_PASTAS_ADMIN = (("/etc/systemd/system", "etc"), ("/run/systemd/system", "run"))
_PASTAS_PACOTE = (("/usr/lib/systemd/system", "usr"), ("/lib/systemd/system", "usr"))
_SUFIXOS = ("service", "timer", "socket", "path")
_ARQUIVOS_SISTEMA = (("/etc/rc.local", "rc_local"), ("/etc/profile", "shell_sistema"),
                     ("/etc/bash.bashrc", "shell_sistema"), ("/etc/environment", "shell_sistema"),
                     ("/etc/ld.so.preload", "ld_preload"), ("/etc/ssh/sshrc", "ssh_rc"))
_ARQUIVOS_USUARIO = ((".bashrc", "shell_usuario"), (".profile", "shell_usuario"),
                     (".bash_profile", "shell_usuario"), (".ssh/rc", "ssh_rc"))


# -- analisadores (puros) -------------------------------------------------------
def _linhas_uteis(texto: str):
    """(numero, linha) das linhas úteis, até MAX_LINHAS delas; comentário e vazia não contam."""
    entregues = 0
    for numero, linha in enumerate(texto.splitlines(), 1):
        limpa = linha.strip()
        if not limpa or limpa.startswith("#"):
            continue
        if entregues >= MAX_LINHAS:
            return
        entregues += 1
        yield numero, limpa


def _linhas_demais(texto: str) -> bool:
    """O texto tem mais de MAX_LINHAS linhas úteis (o excedente não é analisado)."""
    uteis = 0
    for linha in texto.splitlines():
        limpa = linha.strip()
        if limpa and not limpa.startswith("#"):
            uteis += 1
            if uteis > MAX_LINHAS:
                return True
    return False


def _e_variavel(linha: str) -> bool:
    """`NOME=valor` (ambiente do crontab), e não uma entrada de horário."""
    primeiro = linha.split(None, 1)[0]
    return "=" in primeiro.split("#")[0] and not primeiro[0].isdigit() and primeiro[0] not in "*@"


def _analisar_crontab(texto: str, com_usuario: bool) -> list:
    """[{horario, usuario, comando}] das entradas; `com_usuario` para /etc/crontab e cron.d."""
    entradas = []
    for _, linha in _linhas_uteis(texto):
        if _e_variavel(linha):
            continue
        n_horario = 1 if linha.startswith("@") else 5
        partes = linha.split(None, n_horario + (1 if com_usuario else 0))
        if len(partes) < n_horario + (2 if com_usuario else 1):
            continue
        horario = " ".join(partes[:n_horario])
        usuario = partes[n_horario] if com_usuario else None
        entradas.append({"horario": horario, "usuario": usuario, "comando": partes[-1]})
    return entradas


def _analisar_anacrontab(texto: str) -> list:
    """[{horario, comando}] de `periodo atraso id comando`."""
    entradas = []
    for _, linha in _linhas_uteis(texto):
        if _e_variavel(linha):
            continue
        partes = linha.split(None, 3)
        if len(partes) == 4:
            entradas.append({"horario": f"{partes[0]} {partes[1]}", "id": partes[2], "comando": partes[3]})
    return entradas


def _analisar_atq(texto: str) -> list:
    """[{id, horario, fila, usuario}] de `atq`: `3\tWed Dec  9 12:00:00 2026 a andre`."""
    tarefas = []
    for linha in texto.splitlines():
        partes = linha.split()
        if len(partes) < 8 or not partes[0].isdigit():
            continue
        tarefas.append({"id": partes[0], "horario": " ".join(partes[1:6]), "fila": partes[6], "usuario": partes[7]})
    return tarefas


def _analisar_temporizadores(texto: str) -> dict:
    """{timer: ativo} de `list-timers --all --no-legend`; sem próxima execução conta como inativo."""
    timers = {}
    for linha in texto.splitlines():
        partes = linha.split()
        pos = next((i for i, p in enumerate(partes) if p.endswith(".timer")), None)
        if pos is None:
            continue
        timers[partes[pos]] = pos > 0 and partes[0] not in ("-", "n/a")
    return timers


def _analisar_unidade(texto: str) -> dict:
    """{secao: {chave: [valores]}} de um arquivo de unidade; `Chave=` vazio zera a lista."""
    secoes: dict = {}
    atual = None
    for _, linha in _linhas_uteis(texto):
        if linha.startswith(";"):
            continue
        if linha.startswith("[") and linha.endswith("]"):
            atual = secoes.setdefault(linha[1:-1].strip(), {})
            continue
        if atual is None or "=" not in linha:
            continue
        chave, valor = (p.strip() for p in linha.split("=", 1))
        atual[chave] = (atual.get(chave, []) + [valor]) if valor else []
    return secoes


# -- auxiliares -----------------------------------------------------------------
def _contas_com_shell(leitor) -> list:
    contas = _analisar_passwd(leitor.ler_texto("/etc/passwd", MAX_ARQUIVO))
    return [c for c in contas if c["shell"] not in _SHELLS_SEM_LOGIN and c["home"].startswith("/")]


_SPOOL_CRON = "/var/spool/cron/crontabs"
MAX_DONOS = 200


def _spool_cron(leitor):
    """Nomes válidos no spool do cron, ou None se a pasta não existe ou não pôde ser lida."""
    try:
        if leitor.estado(_SPOOL_CRON).tipo != "pasta":
            return None
        return {n for n in leitor.listar(_SPOOL_CRON, MAX_LISTA) if _USUARIO.fullmatch(n)}
    except (OSError, ValueError, sistema.CaminhoRecusado):
        return None


def _donos_de_crontab(leitor, cfg) -> list:
    """Contas cujo crontab é consultado, inclusive as de shell sem login (www-data roda cron igual)."""
    spool = _spool_cron(leitor)
    # A pasta do spool é a verdade sobre quem tem crontab: se foi lida, só esses nomes viram
    # "crontab -l -u"; a união com passwd e usuarios_web só vale quando a pasta não pôde ser lida.
    if spool is not None:
        nomes = spool
    else:
        nomes = {c["nome"] for c in _analisar_passwd(leitor.ler_texto("/etc/passwd", MAX_ARQUIVO))}
        web = ((cfg or {}).get("web") or {}).get("usuarios_web") or ()
        nomes.update(n for n in web if isinstance(n, str))
    return sorted(n for n in nomes if _USUARIO.fullmatch(n))[:MAX_DONOS]


def _instante(est) -> str:
    return tempo.iso(tempo.de_epoch(est.mtime))


def _listar(leitor, pasta: str) -> list:
    try:
        return leitor.listar(pasta, MAX_LISTA)
    except FileNotFoundError:
        return []
    except NotADirectoryError:
        # pasta trocada por link não pode virar "pasta vazia": a lista ficaria falsa
        if leitor.estado(pasta).tipo == "link":
            raise sistema.CaminhoRecusado(0, "pasta por link") from None
        return []


def _hostil(texto: str) -> str:
    return higiene.truncar(texto, modelos.LIMITE_HOSTIL)


def _texto(texto, limite: int):
    limpo = higiene.limpar(texto, limite) if texto else ""
    return limpo or None


# -- agendamento ----------------------------------------------------------------
def _novo_agendamento(c: Coleta, vistos: set, origem: str, arquivo, usuario, horario, comando=None,
                      sha256=None, extra="") -> None:
    dados = {"origem": origem, "arquivo": higiene.caminho_seguro(arquivo) if arquivo else None,
             "usuario": _texto(usuario, 64), "horario": _texto(horario, 100),
             "comando": _hostil(comando) if comando else None, "sha256": sha256}
    chave = modelos.chave_de(origem, dados["arquivo"], dados["usuario"], dados["horario"],
                             comando if comando else sha256, extra)
    if chave in vistos:
        return
    vistos.add(chave)
    c.fato("agendamento", chave, dados)


def _ilegivel(c: Coleta, vistos: set, origem: str, arquivo, usuario, causa: str) -> None:
    """Marca a fonte que não pôde ser lida por inteiro: a chave nova faz o DPE-01 avisar."""
    _novo_agendamento(c, vistos, origem, arquivo, usuario, "ilegivel: " + causa, extra="ilegivel")


def _crontab(c: Coleta, vistos: set, texto: str, origem: str, arquivo, usuario=None) -> None:
    """Fatos das entradas de um crontab; `usuario` só no crontab de usuário (sem coluna de usuário)."""
    for e in _analisar_crontab(texto, usuario is None):
        _novo_agendamento(c, vistos, origem, arquivo, usuario or e["usuario"], e["horario"], e["comando"])
    if _linhas_demais(texto):
        _ilegivel(c, vistos, origem, arquivo, usuario, "linhas demais")


def _ler_opcional(leitor, caminho: str):
    try:
        return leitor.ler_texto(caminho, MAX_ARQUIVO)
    except _SEM_ARQUIVO:
        return None


def _agendamentos(c: Coleta, leitor, cfg=None) -> None:
    vistos: set = set()
    texto = _ler_opcional(leitor, "/etc/crontab")
    if texto is not None:
        _crontab(c, vistos, texto, "crontab_sistema", "/etc/crontab")
    for nome in _listar(leitor, "/etc/cron.d"):
        if not _NOME_CRON.fullmatch(nome):
            continue
        caminho = f"/etc/cron.d/{nome}"
        if leitor.estado(caminho).tipo != "arquivo":
            continue  # cron também não segue link nem lê pasta aqui
        _crontab(c, vistos, leitor.ler_texto(caminho, MAX_ARQUIVO), "cron_d", caminho)
    for periodo in _PERIODICAS:
        pasta = f"/etc/cron.{periodo}"
        for nome in _listar(leitor, pasta):
            if not _NOME_CRON.fullmatch(nome):
                continue
            caminho = f"{pasta}/{nome}"
            est = leitor.estado(caminho)
            if est.tipo not in ("arquivo", "link"):
                continue
            soma = leitor.resumo(caminho, MAX_RESUMO) if est.tipo == "arquivo" else None
            _novo_agendamento(c, vistos, "cron_periodico", caminho, "root", periodo, sha256=soma)
    texto = _ler_opcional(leitor, "/etc/anacrontab")
    if texto is not None:
        for e in _analisar_anacrontab(texto):
            _novo_agendamento(c, vistos, "anacron", "/etc/anacrontab", "root", e["horario"], e["comando"], extra=e["id"])
        if _linhas_demais(texto):
            _ilegivel(c, vistos, "anacron", "/etc/anacrontab", "root", "linhas demais")
    for nome in _donos_de_crontab(leitor, cfg):
        s = leitor.rodar("crontab_usuario", usuario=nome)
        if s.ausente:
            break  # sem cron instalado não há crontab de usuário
        if motivo(s):
            # um crontab ilegível não pode apagar os fatos das outras fontes
            _ilegivel(c, vistos, "crontab_usuario", None, nome, motivo(s))
            continue
        if s.codigo != 0:
            continue  # "no crontab for ..."
        _crontab(c, vistos, s.saida, "crontab_usuario", None, nome)
    s = leitor.rodar("atq")
    if not s.ausente:
        if motivo(s):
            raise ValueError(f"atq: {motivo(s)}")
        for t in _analisar_atq(s.saida):
            _novo_agendamento(c, vistos, "at", None, t["usuario"], t["horario"], extra=f"{t['id']}/{t['fila']}")


# -- unidade_systemd ------------------------------------------------------------
def _habilitadas(leitor) -> set:
    """Nomes ligados em alguma pasta .wants/.requires de /etc/systemd/system."""
    nomes = set()
    for pasta, _ in _PASTAS_ADMIN[:1]:
        for sub in _listar(leitor, pasta):
            if sub.endswith((".wants", ".requires")) and leitor.estado(f"{pasta}/{sub}").tipo == "pasta":
                nomes.update(_listar(leitor, f"{pasta}/{sub}"))
    return nomes


def _dados_unidade(leitor, caminho: str, origem: str, nome: str, habilitadas: set, ativos: dict):
    sufixo = nome.rsplit(".", 1)[1]
    est = leitor.estado(caminho)
    dados = {"nome": nome, "tipo": sufixo, "caminho": higiene.caminho_seguro(caminho), "origem": origem,
             "habilitada": nome in habilitadas, "exec_start": None, "usuario": None, "dispara": None,
             "modo": f"{est.modo:04o}", "uid": est.uid, "sha256": None, "modificado_em": _instante(est)}
    if sufixo == "timer":
        dados["ativa"] = bool(ativos.get(nome))
    else:
        dados["ativa"] = leitor.existe(f"/run/systemd/units/invocation:{nome}")
    if est.tipo == "link":
        alvo = leitor.link(caminho)
        dados["estado_arquivo"] = "masked" if alvo == "/dev/null" else "linked"
        return dados
    if est.tipo != "arquivo":
        return None
    secoes = _analisar_unidade(leitor.ler_texto(caminho, MAX_ARQUIVO))
    dados["sha256"] = leitor.resumo(caminho, MAX_RESUMO)
    servico = secoes.get("Service", {})
    if servico.get("ExecStart"):
        dados["exec_start"] = _hostil("\n".join(servico["ExecStart"]))
    if servico.get("User"):
        dados["usuario"] = _texto(servico["User"][-1], 64)
    if sufixo != "service":
        secao = secoes.get(sufixo.capitalize(), {})
        alvo = (secao.get("Unit") or secao.get("Service") or [nome.rsplit(".", 1)[0] + ".service"])[-1]
        dados["dispara"] = _texto(alvo, 255)
    if dados["habilitada"]:
        dados["estado_arquivo"] = "enabled"
    else:
        dados["estado_arquivo"] = "disabled" if secoes.get("Install") else "static"
    return dados


def _unidades(c: Coleta, leitor) -> None:
    s = leitor.rodar("systemctl_temporizadores")
    if s.ausente:
        ativos = {}
    elif motivo(s):
        raise ValueError(f"list-timers: {motivo(s)}")
    else:
        ativos = _analisar_temporizadores(s.saida)
    habilitadas = _habilitadas(leitor)
    vistas: set = set()
    for pasta, origem in _PASTAS_ADMIN:
        for nome in _listar(leitor, pasta):
            if nome in vistas or "." not in nome or nome.rsplit(".", 1)[1] not in _SUFIXOS:
                continue
            dados = _dados_unidade(leitor, f"{pasta}/{nome}", origem, nome, habilitadas, ativos)
            if dados is not None:
                vistas.add(nome)
                c.fato("unidade_systemd", nome, dados)
    for nome, ativo in ativos.items():
        if not ativo or nome in vistas:
            continue
        for pasta, origem in _PASTAS_PACOTE:
            if leitor.existe(f"{pasta}/{nome}"):
                dados = _dados_unidade(leitor, f"{pasta}/{nome}", origem, nome, habilitadas, ativos)
                if dados is not None:
                    vistas.add(nome)
                    c.fato("unidade_systemd", nome, dados)
                break


# -- arquivo_inicializacao ------------------------------------------------------
def _arquivo_inicio(c: Coleta, leitor, caminho: str, classe: str, usuario) -> None:
    try:
        est = leitor.estado(caminho)
    except _SEM_ARQUIVO:
        return
    except sistema.CaminhoRecusado:
        # link no caminho até o arquivo (ex.: pasta pessoal por link): não é seguido
        c.descartados["arquivo_inicializacao"] = c.descartados.get("arquivo_inicializacao", 0) + 1
        return
    if est.tipo not in ("arquivo", "link"):
        return
    soma = None
    if est.tipo == "arquivo":
        try:
            soma = leitor.resumo(caminho, MAX_RESUMO)
        except sistema.CaminhoRecusado:
            soma = None  # maior que o limite: fica sem soma, mas fica
    c.fato("arquivo_inicializacao", higiene.caminho_seguro(caminho), {
        "caminho": higiene.caminho_seguro(caminho), "classe": classe, "usuario": usuario, "sha256": soma,
        "tamanho": est.tamanho, "modo": f"{est.modo:04o}", "uid": est.uid,
        "executavel": bool(est.modo & 0o111), "modificado_em": _instante(est)})


def _inicializacao(c: Coleta, leitor) -> None:
    for caminho, classe in _ARQUIVOS_SISTEMA:
        _arquivo_inicio(c, leitor, caminho, classe, None)
    for nome in _listar(leitor, "/etc/profile.d"):
        _arquivo_inicio(c, leitor, f"/etc/profile.d/{nome}", "shell_sistema", None)
    vistas = set()
    for conta in _contas_com_shell(leitor):
        home = conta["home"].rstrip("/") or "/"
        if home == "/" or home in vistas:
            continue
        vistas.add(home)
        for relativo, classe in _ARQUIVOS_USUARIO:
            _arquivo_inicio(c, leitor, f"{home}/{relativo}", classe, _texto(conta["nome"], 64))


def coletar(leitor, cfg, agora, tipos=None, memoria=None, rede=None) -> Coleta:
    c = Coleta(TIPOS, tipos, agora)
    if c.quer("agendamento"):
        try:
            _agendamentos(c, leitor, cfg)
        except _ERROS as e:
            c.erro("agendamento", _motivo_seguro(e, "falha ao ler os agendamentos"))
    if c.quer("unidade_systemd"):
        try:
            _unidades(c, leitor)
        except _ERROS as e:
            c.erro("unidade_systemd", _motivo_seguro(e, "falha ao ler as unidades do systemd"))
    if c.quer("arquivo_inicializacao"):
        try:
            _inicializacao(c, leitor)
        except _ERROS:
            c.erro("arquivo_inicializacao", "falha ao ler os arquivos de inicialização")
    return c


def _motivo_seguro(e: Exception, padrao: str) -> str:
    """Só os motivos montados aqui (de `comum.motivo`) passam; o resto vira o texto padrão."""
    texto = str(e) if type(e) is ValueError else ""
    return texto if texto.startswith(("crontab -l: ", "atq: ", "list-timers: ")) else padrao
