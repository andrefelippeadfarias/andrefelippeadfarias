"""Checklist KER: parâmetros de segurança do kernel (sysctl)."""
from __future__ import annotations

from guardiao.checklist import fabricas as fb

_ORDEM = ("erro", "falhou", "passou", "nao_se_aplica")


def _varios(id_, pares, esperado):
    """Junta vários sysctl: `pares` = ((chave, aceitos), ...). Pior veredito vence;
    `nao_se_aplica` só se nenhuma chave existe neste kernel."""
    funcoes = [(chave, fb.sysctl(id_, chave, aceitos, esperado)) for chave, aceitos in pares]

    def verificar(foto, cfg, base):
        res = [(chave, f(foto, cfg, base)) for chave, f in funcoes]
        pior = min((r.veredito for _, r in res), key=_ORDEM.index)
        if pior == "erro":
            detalhe = next(r.detalhe for _, r in res if r.veredito == "erro")
            return fb.resultado(id_, "erro", esperado=esperado, detalhe=detalhe)
        if pior == "nao_se_aplica":
            return fb.resultado(id_, "nao_se_aplica", "chaves ausentes neste kernel", esperado)
        partes = [f"{chave}={r.encontrado}" for chave, r in res if r.veredito != "nao_se_aplica"]
        return fb.resultado(id_, pior, "; ".join(partes), esperado)
    return verificar


verificar_ker_01 = fb.sysctl("KER-01", "kernel.randomize_va_space", ("2",), "2")
verificar_ker_02 = fb.sysctl("KER-02", "kernel.kptr_restrict", ("1", "2"), "1 ou 2")
verificar_ker_03 = fb.sysctl("KER-03", "kernel.dmesg_restrict", ("1",), "1")
verificar_ker_04 = fb.sysctl("KER-04", "kernel.yama.ptrace_scope", ("1", "2", "3"), "1, 2 ou 3")
verificar_ker_05 = fb.sysctl("KER-05", "kernel.unprivileged_bpf_disabled", ("1", "2"), "1 ou 2")
verificar_ker_06 = _varios("KER-06", (("fs.protected_symlinks", ("1",)), ("fs.protected_hardlinks", ("1",))),
                           "fs.protected_symlinks=1 e fs.protected_hardlinks=1")
verificar_ker_07 = fb.sysctl("KER-07", "fs.suid_dumpable", ("0",), "0")
verificar_ker_08 = fb.sysctl("KER-08", "net.ipv4.tcp_syncookies", ("1",), "1")
verificar_ker_09 = _varios("KER-09", (("net.ipv4.conf.all.rp_filter", ("1", "2")),
                                      ("net.ipv4.conf.default.rp_filter", ("1", "2"))),
                           "rp_filter 1 (ou 2) em all e default")
verificar_ker_10 = _varios("KER-10", tuple((c, ("0",)) for c in (
    "net.ipv4.conf.all.accept_redirects", "net.ipv4.conf.default.accept_redirects",
    "net.ipv6.conf.all.accept_redirects", "net.ipv6.conf.default.accept_redirects")),
    "accept_redirects=0 em IPv4 e IPv6, all e default")
verificar_ker_11 = _varios("KER-11", (("net.ipv4.conf.all.send_redirects", ("0",)),
                                      ("net.ipv4.conf.default.send_redirects", ("0",))),
                           "send_redirects=0 em all e default")
verificar_ker_12 = _varios("KER-12", (("net.ipv4.conf.all.accept_source_route", ("0",)),
                                      ("net.ipv6.conf.all.accept_source_route", ("0",))),
                           "accept_source_route=0 em IPv4 e IPv6")

_ESPERADO_13 = "ip_forward=0 e IPv6 forwarding=0 (com Docker, 1 é normal)"
_ker_13_sysctl = _varios("KER-13", (("net.ipv4.ip_forward", ("0",)), ("net.ipv6.conf.all.forwarding", ("0",))),
                         _ESPERADO_13)


def verificar_ker_13(foto, cfg, base):
    if foto.coletado("docker"):
        fato = foto.um("docker")
        d = fato.dados if fato is not None else {}
        if d.get("estado") == "ok" or (d.get("conteineres") or 0) > 0:
            return fb.resultado("KER-13", "nao_se_aplica", "Docker em uso", _ESPERADO_13,
                                "o Docker precisa encaminhar pacotes para os contêineres; ip_forward ligado é esperado")
    res = _ker_13_sysctl(foto, cfg, base)
    if res.veredito == "falhou" and not foto.coletado("docker"):
        return fb.resultado("KER-13", "erro", res.encontrado, _ESPERADO_13,
                            "encaminhamento ligado e docker não coletado: não dá para saber se é o Docker")
    return res


VERIFICACOES = {
    "KER-01": verificar_ker_01, "KER-02": verificar_ker_02, "KER-03": verificar_ker_03,
    "KER-04": verificar_ker_04, "KER-05": verificar_ker_05, "KER-06": verificar_ker_06,
    "KER-07": verificar_ker_07, "KER-08": verificar_ker_08, "KER-09": verificar_ker_09,
    "KER-10": verificar_ker_10, "KER-11": verificar_ker_11, "KER-12": verificar_ker_12,
    "KER-13": verificar_ker_13,
}


def _correcao(motivo, linhas, aviso=""):
    """Passos padrão: grava em /etc/sysctl.d/60-guardiao.conf, aplica e confere."""
    nomes = " ".join(linha.split(" = ")[0] for linha in linhas)
    passos = [f"echo '{linha}' | sudo tee -a /etc/sysctl.d/60-guardiao.conf" for linha in linhas]
    passos += ["sudo sysctl --system", f"sysctl {nomes}"]
    return {"motivo": motivo, "passos": passos, "aviso": aviso}


CORRECOES = {
    "KER-01": _correcao("Embaralhar os endereços de memória dificulta que um ataque acerte o ponto certo "
                        "da memória.", ["kernel.randomize_va_space = 2"]),
    "KER-02": _correcao("Esconder os endereços do kernel tira uma pista que os ataques usam.",
                        ["kernel.kptr_restrict = 1"]),
    "KER-03": _correcao("As mensagens do kernel revelam detalhes da máquina; só o root precisa delas.",
                        ["kernel.dmesg_restrict = 1"]),
    "KER-04": _correcao("Impede que um programa invadido espione a memória de outro (por exemplo, para roubar senhas).",
                        ["kernel.yama.ptrace_scope = 1"]),
    "KER-05": _correcao("O BPF sem privilégio já foi usado em várias falhas para virar root.",
                        ["kernel.unprivileged_bpf_disabled = 1"]),
    "KER-06": _correcao("Protege contra truques com atalhos em pastas como /tmp, usados para enganar programas do root.",
                        ["fs.protected_symlinks = 1", "fs.protected_hardlinks = 1"]),
    "KER-07": _correcao("Um programa SUID que trava não deve deixar um despejo de memória com dados do root.",
                        ["fs.suid_dumpable = 0"]),
    "KER-08": _correcao("Ajuda o servidor a continuar respondendo durante um ataque de inundação de conexões.",
                        ["net.ipv4.tcp_syncookies = 1"]),
    "KER-09": _correcao("Descarta pacotes com endereço de origem falsificado.",
                        ["net.ipv4.conf.all.rp_filter = 1", "net.ipv4.conf.default.rp_filter = 1"]),
    "KER-10": _correcao("Um redirecionamento ICMP falso pode desviar o tráfego do servidor para um invasor.",
                        ["net.ipv4.conf.all.accept_redirects = 0", "net.ipv4.conf.default.accept_redirects = 0",
                         "net.ipv6.conf.all.accept_redirects = 0", "net.ipv6.conf.default.accept_redirects = 0"]),
    "KER-11": _correcao("Um servidor que não é roteador não precisa mandar redirecionamentos.",
                        ["net.ipv4.conf.all.send_redirects = 0", "net.ipv4.conf.default.send_redirects = 0"]),
    "KER-12": _correcao("Pacotes que escolhem a própria rota podem contornar o firewall.",
                        ["net.ipv4.conf.all.accept_source_route = 0", "net.ipv6.conf.all.accept_source_route = 0"]),
    "KER-13": _correcao("Um servidor comum não deve repassar pacotes entre redes. Com Docker isso é necessário: "
                        "nesse caso deixe como está.",
                        ["net.ipv4.ip_forward = 0", "net.ipv6.conf.all.forwarding = 0"],
                        "Não desligue se usa Docker, VPN ou roteamento: os contêineres e a VPN perdem a rede."),
}
