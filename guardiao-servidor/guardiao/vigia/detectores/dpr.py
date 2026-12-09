"""Detectores de processos (DPR): pasta temporária, binário apagado ou em memória, falso thread de kernel,
shell ligado a socket, minerador e shell gerado pelo servidor web.

Todos leem o fato `processo` e cruzam com `conexao_saida` pelo pid. O detector emite também para
processo do root ou protegido: quem nega a ação é a política; o `uid` e `protegido` vão no resumo.
Linha de comando e `comm` são do processo (hostis): só decidem, nunca vão ao resumo; a linha vai
em `hostil["cmdline"]`.
"""
from __future__ import annotations

import json
import posixpath

from guardiao import higiene, modelos, tempo
from guardiao.vigia.detectores import aceitos

_MAX_REFS = 20
SINAIS = ("pasta_temporaria", "apagado", "memoria", "falso_kernel", "socket", "minerador", "pai_web", "saida_ativa")
PASTAS_TEMPORARIAS = ("/tmp/", "/var/tmp/", "/dev/shm/", "/run/user/", "/run/shm/")
# binário apagado nestas pastas costuma ser pacote atualizado com o serviço ainda rodando
PASTAS_DE_PACOTE = ("/usr/", "/bin/", "/sbin/", "/lib/", "/lib64/", "/opt/")
SHELLS = frozenset({"sh", "bash", "dash", "zsh", "ksh", "mksh", "csh", "tcsh", "fish", "ash", "busybox"})
FERRAMENTAS_DE_REDE = frozenset({"nc", "ncat", "netcat", "nc.openbsd", "nc.traditional", "socat", "curl", "wget",
                                 "telnet", "nmap", "ssh"})
SERVIDORES_WEB = ("php-fpm", "apache2", "nginx", "httpd", "lsphp", "php-cgi", "lighttpd", "caddy")
_NIVEIS_ACIMA = 8
PADROES_MINERADOR = ("stratum+tcp", "stratum+ssl", "stratum2+tcp", "xmrig", "minerd", "cpuminer", "--donate-level",
                     "nicehash", "nanopool", "minexmr", "supportxmr", "moneroocean", "2miners", "hashvault",
                     "c3pool", "f2pool", "ethermine", "--cpu-priority", "randomx")


def _gravidade(id_detector: str) -> str:
    return modelos.do_catalogo("detectores", id_detector)["gravidade"]


def _nome_do_exe(dados: dict) -> str:
    """Nome do executável pelo caminho; sem caminho, pelo comm (só para decidir, nunca para exibir)."""
    if dados.get("exe"):
        return posixpath.basename(higiene.caminho_real(dados["exe"])).lower()
    return (dados.get("comm") or "").lower()


def _web(nome: str) -> bool:
    """Servidor web pelo nome do executável ou da unidade (php8.3-fpm, php-fpm8.3, apache2, nginx...)."""
    nome = (nome or "").lower()
    if nome.startswith(SERVIDORES_WEB):
        return True
    return nome.startswith("php") and nome.endswith("-fpm")


def _entre_colchetes(texto) -> bool:
    t = (texto or "").strip()
    return len(t) > 2 and t.startswith("[") and t.endswith("]")


class _Analise:
    """Os sinais de cada processo da fotografia, calculados uma vez por chamada."""

    def __init__(self, foto, cfg):
        self.foto = foto
        self.processos = foto.de("processo")
        self.por_pid = {p.dados["pid"]: p for p in self.processos}
        self.saidas = {}
        for c in foto.de("conexao_saida"):
            self.saidas.setdefault(c.dados["pid"], []).append(c)
        self.usuarios_web = set(cfg["web"]["usuarios_web"])
        self.comandos_aceitos = tuple(cfg["web"].get("comandos_aceitos", ()))
        self.unidades_protegidas = set(cfg["protegidos"]["unidades"])
        self.exes_protegidos = {higiene.caminho_seguro(x) for x in cfg["protegidos"]["executaveis"]}

    def conexoes_publicas(self, p) -> list:
        lista = [c for c in self.saidas.get(p.dados["pid"], ())
                 if c.dados["alcance_remoto"] in higiene.ALCANCES_PUBLICOS
                 and (c.dados["inicio"] is None or c.dados["inicio"] == p.dados["inicio"])]
        return sorted(lista, key=lambda c: (c.dados["ip_remoto"], c.dados["porta_remota"], c.chave))

    def shell(self, d) -> bool:
        return _nome_do_exe(d) in SHELLS

    def ferramenta(self, d) -> bool:
        """Shell ou ferramenta de rede; interpretador só com código na linha. `sh -c` de programa aceito não conta."""
        nome = _nome_do_exe(d)
        cmdline = d.get("cmdline")
        # cmdline vem com os argumentos unidos por espaço (coletores/processos.py)
        if aceitos.comando_aceito(cmdline, self.comandos_aceitos):
            return False
        return nome in SHELLS or nome in FERRAMENTAS_DE_REDE or aceitos.interpretador_suspeito(nome, cmdline)

    def sinais(self, p) -> list:
        d = p.dados
        exe = d.get("exe") or ""
        achados = set()
        if exe.startswith(PASTAS_TEMPORARIAS):
            achados.add("pasta_temporaria")
        if d["exe_apagado"] and not (exe.startswith(PASTAS_DE_PACOTE) and not d["exe_em_memoria"]):
            achados.add("apagado")
        if d["exe_em_memoria"]:
            achados.add("memoria")
        if (_entre_colchetes(d.get("cmdline")) or _entre_colchetes(d.get("comm"))) and (
                not d["thread_de_kernel"] or d.get("exe") or d["ppid"] not in (0, 2)):
            achados.add("falso_kernel")
        if self.shell(d) and d["fd0"] == "socket" and d["fd1"] == "socket":
            achados.add("socket")
        texto = f"{(d.get('cmdline') or '').lower()} {_nome_do_exe(d)}"
        if any(padrao in texto for padrao in PADROES_MINERADOR):
            achados.add("minerador")
        if self.ferramenta(d) and (self.pai_web(d) or self.unidade_web(d)):
            achados.add("pai_web")
        if self.conexoes_publicas(p):
            achados.add("saida_ativa")
        return [s for s in SINAIS if s in achados]

    def pai_web(self, d) -> bool:
        """Algum ancestral (até 8 níveis acima) é processo do servidor web."""
        vistos = {d["pid"]}
        ppid = d["ppid"]
        for _ in range(_NIVEIS_ACIMA):
            pai = self.por_pid.get(ppid)
            if pai is None or pai.dados["pid"] in vistos:
                return False
            if _web(_nome_do_exe(pai.dados)):
                return True
            vistos.add(pai.dados["pid"])
            ppid = pai.dados["ppid"]
        return False

    @staticmethod
    def unidade_web(d) -> bool:
        unidade = d.get("unidade") or ""
        if not unidade.endswith(".service"):
            return False
        return _web(unidade[:-len(".service")])

    def gravidade(self, id_detector: str, p, sinais: list) -> str:
        """DPR-02 com só o binário apagado, fora da conta do site: só alerta (programa do dono atualizado)."""
        if id_detector == "DPR-02" and sinais == ["apagado"] and p.dados.get("usuario") not in self.usuarios_web:
            return "media"
        return _gravidade(id_detector)

    def evento(self, id_detector: str, p, sinais: list, agora, gravidade=None) -> modelos.Evento:
        d = p.dados
        conexoes = self.conexoes_publicas(p)
        resumo = {"uid": d["uid"], "sinais": sinais,
                  "protegido": d.get("unidade") in self.unidades_protegidas or d.get("exe") in self.exes_protegidos,
                  "em_conteiner": d["em_conteiner"]}
        if d.get("exe"):
            resumo["exe"] = d["exe"]
        if conexoes:
            resumo["ip_remoto"] = conexoes[0].dados["ip_remoto"]
            resumo["porta_remota"] = conexoes[0].dados["porta_remota"]
        if d.get("usuario"):
            resumo["usuario"] = higiene.limpar(d["usuario"], 64)
        if d.get("unidade"):
            resumo["unidade"] = higiene.limpar(d["unidade"], 255)
        hostil = {"cmdline": d["cmdline"]} if d.get("cmdline") else {}
        entidade = {"tipo": "processo", "pid": d["pid"], "inicio": d["inicio"], "boot_id": self.foto.boot_id}
        refs = (p.ref, *[c.ref for c in conexoes])[:_MAX_REFS]
        return modelos.novo_evento(id_detector, tempo.iso(agora), gravidade or _gravidade(id_detector), entidade, resumo, hostil,
                                   fatos=refs)


def _detectar(id_detector: str, condicao, foto, cfg, agora) -> list:
    if not foto.coletado("processo"):
        return []
    analise = _Analise(foto, cfg)
    eventos = []
    for p in analise.processos:
        sinais = analise.sinais(p)
        if condicao(analise, p, sinais):
            eventos.append(analise.evento(id_detector, p, sinais, agora, analise.gravidade(id_detector, p, sinais)))
    return sorted(eventos, key=lambda e: (json.dumps(modelos.descongelar(e.entidade), sort_keys=True), e.id))


def detectar_dpr_01(foto, cfg, agora, ctx) -> list:
    """Executável em /tmp, /var/tmp, /dev/shm ou /run/user."""
    return _detectar("DPR-01", lambda a, p, s: "pasta_temporaria" in s, foto, cfg, agora)


def detectar_dpr_02(foto, cfg, agora, ctx) -> list:
    """Executável apagado do disco (fora pacote atualizado) ou que só existe na memória (memfd, /dev/shm)."""
    return _detectar("DPR-02", lambda a, p, s: "apagado" in s or "memoria" in s, foto, cfg, agora)


def detectar_dpr_03(foto, cfg, agora, ctx) -> list:
    """Nome entre colchetes sem ser thread do kernel de verdade (tem executável ou o pai não é o kthreadd)."""
    return _detectar("DPR-03", lambda a, p, s: "falso_kernel" in s, foto, cfg, agora)


def detectar_dpr_04(foto, cfg, agora, ctx) -> list:
    """Shell com entrada e saída padrão ligadas a socket (shell reverso)."""
    return _detectar("DPR-04", lambda a, p, s: "socket" in s, foto, cfg, agora)


def detectar_dpr_05(foto, cfg, agora, ctx) -> list:
    """Padrão conhecido de minerador na linha de comando ou no nome do executável."""
    return _detectar("DPR-05", lambda a, p, s: "minerador" in s, foto, cfg, agora)


def detectar_dpr_06(foto, cfg, agora, ctx) -> list:
    """Shell ou ferramenta de rede descendente do servidor web, ou na unidade do servidor web."""
    return _detectar("DPR-06", lambda a, p, s: "pai_web" in s, foto, cfg, agora)


DETECTORES = {"DPR-01": detectar_dpr_01, "DPR-02": detectar_dpr_02, "DPR-03": detectar_dpr_03,
              "DPR-04": detectar_dpr_04, "DPR-05": detectar_dpr_05, "DPR-06": detectar_dpr_06}
