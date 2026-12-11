"""Checklist DOC: API e grupo do Docker."""
from __future__ import annotations

from guardiao import higiene
from guardiao.checklist import fabricas as fb

_ERROS = (KeyError, TypeError, ValueError, AttributeError, IndexError)
DOCKERD = frozenset({"dockerd", "docker-proxy"})


def _protegido(id_, esperado, corpo):
    def verificar(foto, cfg, base):
        try:
            return corpo(foto, cfg, base)
        except _ERROS:
            return fb.resultado(id_, "erro", esperado=esperado, detalhe=fb.FORA_DO_ESPERADO)
    return verificar


def _sem_docker(id_, foto, esperado):
    """Resultado quando o Docker não está em condição de ser conferido; None se está ok."""
    fato = foto.um("docker")
    if fato is None:
        return fb.resultado(id_, "erro", esperado=esperado, detalhe=fb.AUSENTE)
    estado = fato.dados["estado"]
    if estado in ("ausente", "desligado"):
        return fb.resultado(id_, "nao_se_aplica", f"docker {estado}", esperado)
    if estado == "erro":
        return fb.resultado(id_, "erro", esperado=esperado, detalhe="consulta ao docker falhou")
    return None


ESPERADO_DOC_01 = "dockerd sem escuta TCP e /var/run/docker.sock 0660 root:docker"


def _doc_01(foto, cfg, base):
    falta = fb.sem_dado("DOC-01", foto, "docker")
    if falta:
        return fb.resultado("DOC-01", "erro", esperado=ESPERADO_DOC_01, detalhe=falta.detalhe)
    parado = _sem_docker("DOC-01", foto, ESPERADO_DOC_01)
    if parado:
        return parado
    d = foto.um("docker").dados
    if d["api_tcp"] is None or d["soquete_modo"] is None:
        return fb.resultado("DOC-01", "erro", esperado=ESPERADO_DOC_01, detalhe=fb.SEM_SABER)
    problemas = []
    if d["api_tcp"]:
        problemas.append("API em TCP")
    for f in foto.de("escuta"):
        nome = str(f.dados["exe"] or "").rsplit("/", 1)[-1]
        if nome == "dockerd" and f.dados["alcance"] in higiene.ALCANCES_PUBLICOS:
            problemas.append(f"dockerd escuta em {f.chave}")
    if int(d["soquete_modo"], 8) & 0o007:
        problemas.append(f"soquete {d['soquete_modo']}")
    if problemas:
        return fb.resultado("DOC-01", "falhou", "; ".join(problemas[:fb.MAX_DESCRITOS]), ESPERADO_DOC_01)
    return fb.resultado("DOC-01", "passou", f"sem API TCP, soquete {d['soquete_modo']}", ESPERADO_DOC_01)


verificar_doc_01 = _protegido("DOC-01", ESPERADO_DOC_01, _doc_01)

ESPERADO_DOC_02 = "grupo docker só com contas de administradores.usuarios"


def _doc_02(foto, cfg, base):
    falta = fb.sem_dado("DOC-02", foto, "grupo_privilegiado")
    if falta:
        return fb.resultado("DOC-02", "erro", esperado=ESPERADO_DOC_02, detalhe=falta.detalhe)
    if foto.coletado("docker"):
        parado = _sem_docker("DOC-02", foto, ESPERADO_DOC_02)
        if parado and parado.veredito == "nao_se_aplica":
            return parado
    fato = foto.um("grupo_privilegiado", "docker")
    if fato is None:
        return fb.resultado("DOC-02", "nao_se_aplica", "grupo docker não existe", ESPERADO_DOC_02)
    conhecidos = set(cfg["administradores"]["usuarios"])
    estranhos = [m for m in fato.dados["membros"] if m not in conhecidos]
    if estranhos:
        return fb.resultado("DOC-02", "falhou", f"{', '.join(estranhos[:fb.MAX_DESCRITOS])} "
                            f"({len(estranhos)} fora da lista)", ESPERADO_DOC_02)
    return fb.resultado("DOC-02", "passou", f"{len(fato.dados['membros'])} membros conhecidos", ESPERADO_DOC_02)


verificar_doc_02 = _protegido("DOC-02", ESPERADO_DOC_02, _doc_02)

VERIFICACOES = {
    "DOC-01": verificar_doc_01,
    "DOC-02": verificar_doc_02,
}

CORRECOES = {
    "DOC-01": {
        "motivo": "Quem alcança a API do Docker manda no servidor inteiro, como root. Ela não pode ficar na "
                  "rede, e o soquete local só pode ser aberto pelo root e pelo grupo docker.",
        "passos": [
            "Veja se o Docker escuta em TCP: sudo ss -ltnp | grep dockerd",
            "Tire o TCP da configuração: sudo nano /etc/docker/daemon.json e apague a entrada \"tcp://...\" "
            "de \"hosts\"; confira também sudo systemctl cat docker | grep -- '-H tcp'",
            "Se houver -H tcp no serviço, crie um ajuste: sudo systemctl edit docker e deixe só "
            "[Service] / ExecStart= / ExecStart=/usr/bin/dockerd -H fd:// --containerd=/run/containerd/containerd.sock",
            "Feche o soquete: sudo chown root:docker /var/run/docker.sock && sudo chmod 0660 /var/run/docker.sock",
            "Aplique: sudo systemctl daemon-reload && sudo systemctl restart docker",
            "Confira depois: sudo ss -ltnp | grep dockerd (não deve mostrar nada) e "
            "stat -c '%a %U:%G' /var/run/docker.sock (deve dar 660 root:docker)",
        ],
        "aviso": "",
    },
    "DOC-02": {
        "motivo": "Estar no grupo docker equivale a ser root. Só administradores conhecidos devem estar nele.",
        "passos": [
            "Veja quem está no grupo: getent group docker",
            "Tire quem não deveria estar: sudo gpasswd -d NOME-DA-CONTA docker",
            "Se a conta é de administrador, acrescente-a em administradores.usuarios no config do guardião: "
            "sudo nano /etc/guardiao/config.json",
            "Confira depois: getent group docker",
        ],
        "aviso": "Antes de tirar uma conta do grupo, confirme que não é a sua nem a de um serviço em uso. "
                 "Mantenha uma sessão aberta e teste em outra antes de sair.",
    },
}
