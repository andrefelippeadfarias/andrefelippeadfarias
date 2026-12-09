# Guia do construtor

Manual curto para quem vai escrever coletores, verificações, detectores, ações e testes.
**As assinaturas de `coletar`, `verificar_<id>` e `detectar_<id>` e as regras de convivência
da etapa paralela estão em [`docs/fase2.md`](fase2.md); onde este guia divergir, vale `fase2.md`.**
Não repete o que já está documentado: a forma dos dados (Fato, Fotografia, Evento, Acao,
Resultado, config e catálogos) está em [`docs/contratos.md`](contratos.md); a interface de
`sistema.py`, `rede.py`, `estado.py` e dos simuladores, em [`docs/infra.md`](infra.md). O que
as ferramentas fazem de verdade está em [`docs/fatos-verificados.md`](fatos-verificados.md).

Os trechos abaixo formam UM arquivo de teste que roda: copie-os na ordem para
`tests/test_qualquer.py` e rode `python3 -m unittest tests.test_qualquer`. O teste
`tests/test_guia.py` não existe de propósito; cada novo módulo traz o seu.

## 0. Regras que o teste de arquitetura cobra

`tests/test_arquitetura.py` lê todo `.py` de `guardiao/` por AST. Em resumo: todo módulo começa
(depois da docstring) com `from __future__ import annotations` e compila em Python 3.10;
`subprocess` e sinais só em `sistema.py`; `urllib`, `socket`, `http`, `ssl` só em `rede.py`
(`socket` também em `sistema.py`); relógio, sono, aleatório de módulo, `uuid`, `os.urandom` e
`secrets` só em `principal.py` e `tempo.py` (os outros recebem `agora` ou `amb.relogio`); nunca
`shell=True`, `eval`, `exec`, `compile`, `pickle`, `marshal`, `shelve`, `os.system`, `os.popen`,
`__import__`, `importlib`; nada de `tomllib`, `datetime.UTC`, `typing.Self` e outras novidades
de 3.11 em diante. O `Sistema` real fica escondido: `._sistema` e `.executar(` só aparecem em
`sistema.py` e `principal.py` (os outros usam `Leitor` e `Efeitos`).

O mesmo teste lê `tests/test_*.py`: toda classe de teste que CHAMA `subprocess`, `socket`,
`os.kill`, `urlopen`, `http.client`, `Sistema(...)`, `TransporteUrllib(...)` e afins precisa
herdar de `Base`, chamar `barrar_real(self)` no `setUp` (ela ou uma base do mesmo arquivo) ou
declarar `REAL = True`.

## 0.1 Convenções de paralelismo (onde fica cada coisa, como é achada, quem edita o quê)

Vários construtores trabalham ao mesmo tempo. Para ninguém pisar no outro:

| Peça | Arquivo | O que o módulo expõe |
| --- | --- | --- |
| Coletor | `guardiao/coletores/<nome>.py` (nomes de `projeto.md` §8: `maquina`, `ssh`, `firewall`, ...) | `coletar(leitor, cfg, agora, tipos=None, memoria=None, rede=None) -> Coleta` e `TIPOS = ("tipo_a", ...)`, os tipos de `catalogo/fatos.json` que ele produz |
| Adaptador | `guardiao/adaptadores/<nome>.py` (`auditd`, `lynis`, ...) | o mesmo: `coletar(...) -> Coleta` e `TIPOS` |
| Verificação | `guardiao/checklist/<categoria em minúsculas>.py` (`ssh.py`, `fw.py`, `ker.py`, ...: as chaves de `categorias` de `verificacoes.json`) | uma função `verificar_<id em minúsculas, hífen vira sublinhado>(foto, cfg, base)` por item (`SSH-01` -> `verificar_ssh_01`), `VERIFICACOES = {"SSH-01": verificar_ssh_01, ...}` e `CORRECOES` |
| Detector | `guardiao/vigia/detectores/<grupo em minúsculas>.py` (`dac.py`, `dpr.py`, ...: as chaves de `grupos` de `detectores.json`) | `detectar_<id>(foto, cfg, agora, ctx)` (`DAC-01` -> `detectar_dac_01`) e `DETECTORES = {"DAC-01": detectar_dac_01, ...}` |
| Ação | `guardiao/acoes/<arquivo de projeto.md §8>.py` | funções `executar(amb, acao)` / `desfazer(amb, acao)` por tipo, em `ACOES = {"tipo": (executar, desfazer)}` |
| Testes | `tests/test_<pacote>_<nome>.py` (`tests/test_coletores_ssh.py`, `tests/test_detectores_dac.py`) | classes que herdam de `Base` |
| Amostras feitas à mão | `tests/amostras/<pacote>/<nome>/` | nunca em `tests/amostras/reais/` |

Descoberta: lista fechada, nunca varredura de pasta nem import dinâmico (`importlib` é
proibido). O `__init__.py` de cada subpacote importa os módulos pelo nome e junta os
dicionários (`COLETORES = {"ssh": ssh.coletar, ...}`, `VERIFICACOES = {**ssh.VERIFICACOES, ...}`,
`DETECTORES = {**dac.DETECTORES, ...}`). Quem escreve um módulo não edita o `__init__.py`:
a etapa de integração o preenche com todos os nomes da tabela acima, e um teste confere que
todo id do catálogo tem função e que todo `TIPOS` existe em `fatos.json`.

Arquivos de dono único (os outros não editam; pedem pelo relatório da etapa, em
`pendencias`, com o texto exato a acrescentar):

- `guardiao/sistema.py` (`LEITURAS`, `EFEITOS`), `guardiao/rede.py` (`ROTAS`), `docs/infra.md`,
  `tests/test_sistema.py`, `tests/simulador_*.py`, `tests/base.py`: a etapa de infraestrutura.
- `tests/test_contratos.py` (`LEITURAS_DO_COLETOR`, `EFEITOS_DA_ACAO`), `guardiao/catalogo/*.json`,
  `docs/contratos.md`: a etapa de contratos.
- Os `__init__.py` dos subpacotes: a etapa de integração.

Toda leitura do Anexo G já está em `LEITURAS`; se faltar uma, é pedido, não edição.

Cabeçalho do arquivo de exemplo:

```python
from __future__ import annotations

import unittest

from guardiao import modelos, principal, tempo
from guardiao.rede import RedeErro
from guardiao.sistema import EfeitoNegado
from tests.base import Base
```

## 1. Coletor

Função `coletar(leitor, cfg, agora)` que devolve uma lista de `Fato` válidos, montados com
`modelos.novo_fato` (que preenche `fonte` e marca os campos hostis pelo catálogo). Só lê, e só
pelo `Leitor`: `leitor.rodar(nome_de_LEITURAS, **args)` para comandos e `leitor.ler_texto`,
`listar`, `estado` para arquivos. Leia `Saida` na ordem `ausente`, `esgotou`, `truncada`, `ok`.
Erro vira exceção própria do coletor; quem chama a pega e grava em `Fotografia.erros[tipo]`,
e os outros coletores seguem. Tipos e campos de cada fato: `catalogo/fatos.json`.

```python
class ErroColeta(Exception):
    """Falha de um coletor: vira Fotografia.erros[tipo], nunca derruba os outros."""


def coletar(leitor, cfg, agora):
    """Coletor ssh: uma Fato sshd_opcao por opção de `sshd -T`."""
    saida = leitor.rodar("sshd_efetivo")
    if not saida.ok:
        raise ErroColeta("sshd -T falhou" if not saida.ausente else "sshd ausente")
    valores: dict = {}
    for linha in saida.saida.splitlines():
        nome, _, valor = linha.partition(" ")
        if nome:
            valores.setdefault(nome.lower(), []).append(valor)
    quando = tempo.iso(agora)
    return [modelos.novo_fato("sshd_opcao", nome, {"nome": nome, "valor": v[0], "valores": v}, quando)
            for nome, v in sorted(valores.items())]
```

## 2. Verificação do checklist

Função pura sobre a `Fotografia`, que devolve `modelos.Resultado`. Fato ausente ou tipo não
coletado dá veredito `erro`, nunca `passou`. A gravidade vem de `catalogo/verificacoes.json`.
Nunca coloque campo hostil em `encontrado` ou `detalhe`.

```python
def verificar_ssh_01(foto):
    """SSH-01: root não entra por senha. Fato ausente é 'erro', nunca 'passou'."""
    item = modelos.do_catalogo("verificacoes", "SSH-01")
    esperado = "no ou prohibit-password"
    if not foto.coletado("sshd_opcao"):
        return modelos.Resultado("SSH-01", "erro", item["gravidade"], "", esperado, "sshd_opcao não coletado")
    fato = foto.um("sshd_opcao", "permitrootlogin")
    if fato is None:
        return modelos.Resultado("SSH-01", "erro", item["gravidade"], "", esperado, "opção ausente")
    valor = fato.dados["valor"]
    ok = valor in ("no", "prohibit-password", "without-password")
    return modelos.Resultado("SSH-01", "passou" if ok else "falhou", item["gravidade"], valor, esperado)
```

## 3. Detector

Função pura (fotografia, config, instante) que devolve lista de `Evento`, montados com
`modelos.novo_evento` (calcula id e impressão). Sem estado escondido, sem relógio próprio. A
entidade, os fatos e as ações de cada detector estão em `catalogo/detectores.json`.

```python
def detectar_dac_01(foto, cfg, agora):
    """DAC-01: IP com falhas >= ssh.limiar_falhas dentro de ssh.janela_s. Função pura.

    Simplificado: conta pela hora da coleta (`Fato.quando`). O detector de verdade usa
    `tempo.rajadas` sobre o instante de cada falha e trata `bloqueio.primeiro`.
    """
    contagem: dict = {}
    for f in foto.de("ssh_falha"):
        if tempo.idade(f.quando, agora) > cfg["ssh"]["janela_s"]:
            continue  # fora da janela do catálogo: não conta
        contagem.setdefault(f.dados["ip"], []).append(f)
    eventos = []
    for ip, falhas in sorted(contagem.items()):
        if len(falhas) >= cfg["ssh"]["limiar_falhas"]:
            eventos.append(modelos.novo_evento("DAC-01", tempo.iso(agora), "media", {"tipo": "ip", "ip": ip},
                                               {"falhas": len(falhas)}, fatos=tuple(f.ref for f in falhas[:20])))
    return eventos
```

## 4. Ação

Sequência fixa: intenção no diário (`registrar("intencao")`, que levanta `ErroDiario` se não
gravar: sem intenção, sem efeito), efeito só por `principal.efeitos_do_modo(amb, validadores)`,
conferência (ler de volta pelo `Leitor`), registro do resultado (`feito`, `falhou`, `incerto`,
`divergente`). Fora do modo, o `Efeitos` levanta `EfeitoNegado` antes de tocar na máquina: aí o
registro é `faria`. Toda ação com volta sabe desfazer, com efeito de classe `desfazer` (o único
que continua valendo em `contencao`). O mapa ação -> efeitos está em
`tests/test_contratos.py` (`EFEITOS_DA_ACAO`). Script do `nft` só passa com validador
registrado em `validadores`.

```python
def congelar(amb, acao):
    """Intenção no diário, efeito pelo Efeitos do modo, conferência, registro."""
    amb.diario.registrar("intencao", acao=acao.para_dict())
    efeitos = principal.efeitos_do_modo(amb)
    alvo = acao.alvo
    try:
        efeitos.sinalizar(alvo["pid"], alvo["inicio"], "sinal_parar", alvo["boot_id"])
    except EfeitoNegado as e:
        amb.diario.registrar("faria", acao=acao.para_dict(), motivo=e.motivo[:200])
        return "faria"
    amb.diario.registrar("feito", acao=acao.para_dict(), depois={"estado": "parado"})
    return "feito"


def descongelar(amb, acao):
    """Desfazer segue a mesma sequência: intenção, efeito (negado vira 'faria'), conferência, registro."""
    amb.diario.registrar("intencao", acao=acao.para_dict(), motivo="desfazer")
    alvo = acao.alvo
    try:
        principal.efeitos_do_modo(amb).sinalizar(alvo["pid"], alvo["inicio"], "sinal_continuar", alvo["boot_id"])
    except EfeitoNegado as e:
        amb.diario.registrar("faria", acao=acao.para_dict(), motivo=e.motivo[:200])
        return "faria"
    try:  # conferência pelo Leitor: o campo 3 de /proc/<pid>/stat é o estado (T = parado)
        estado = amb.leitor.ler_texto(f"/proc/{alvo['pid']}/stat", 4096).rsplit(")", 1)[-1].split()[0]
    except (OSError, IndexError):
        amb.diario.registrar("incerto", acao=acao.para_dict(), motivo="não deu para ler o processo de volta")
        return "incerto"
    if estado == "T":  # conferência: ainda parado
        amb.diario.registrar("divergente", acao=acao.para_dict(), depois={"estado": estado})
        return "divergente"
    amb.diario.registrar("desfeito", acao=acao.para_dict(), depois={"estado": estado})
    return "desfeito"
```

## 5. Teste herdando de `Base`

`tests/base.py` monta tudo em pasta temporária: `self.sim` (SistemaSimulado), `self.transporte`
(TransporteSimulado), `self.cfg` (config mínima; `CONFIG = {...}` na classe acrescenta chaves),
`self.amb` (Ambiente), `self.agora` e `self.avancar(segundos)`, `self.aleatorio` (semente fixa).
Ajudantes: `self.fato(tipo, chave_=None, **campos)` (campos que faltam ganham valor válido),
`self.fotografia(*fatos, erros=None)`, `self.diario()`, `self.afirmar_zero_efeitos()`,
`self.amostra("reais/...")`. Falha de gravação se simula (pasta no lugar do arquivo, ou
`mock.patch` que levanta `PermissionError`), nunca com `chmod`: como root, permissão não
impede nada e o teste pularia. A trava faz `subprocess.Popen`, `os.kill`, `os.pidfd_open`,
`signal.pidfd_send_signal`, `socket.socket.connect` e `urllib.request.urlopen` levantarem
`AssertionError`; só classes com `REAL = True` ficam livres (e só podem usar coisa inofensiva).

```python
class TestGuia(Base):
    def test_coletor(self):
        self.sim.programar("sshd_efetivo", self.amostra("reais/openssh/sshd-T.txt").decode())
        fatos = coletar(self.amb.leitor, self.cfg, self.agora)
        self.assertTrue(any(f.chave == "permitrootlogin" for f in fatos))
        self.sim.programar("sshd_efetivo", codigo=1)
        with self.assertRaises(ErroColeta):
            coletar(self.amb.leitor, self.cfg, self.agora)

    def test_verificacao(self):
        self.assertEqual(verificar_ssh_01(self.fotografia()).veredito, "erro")
        foto = self.fotografia(self.fato("sshd_opcao", chave_="permitrootlogin", nome="permitrootlogin",
                                         valor="yes", valores=["yes"]))
        self.assertEqual(verificar_ssh_01(foto).veredito, "falhou")

    def test_detector(self):
        falhas = [self.fato("ssh_falha", chave_=f"{i:016x}", ip="203.0.113.9", pid=100 + i) for i in range(8)]
        eventos = detectar_dac_01(self.fotografia(*falhas), self.cfg, self.agora)
        self.assertEqual([e.detector for e in eventos], ["DAC-01"])

    def test_acao_em_observar_so_registra(self):
        self.sim.processo(4242, inicio=99)
        acao = modelos.nova_acao("congelar_processo", {"pid": 4242, "inicio": 99, "boot_id": self.sim.boot_id},
                                 {}, "", "dono", tempo.iso(self.agora))
        self.assertEqual(congelar(self.amb, acao), "faria")
        self.assertEqual([r["registro"] for r in self.diario()], ["intencao", "faria"])
        self.afirmar_zero_efeitos()
```

Para `proteger`, a config precisa de administradores e Telegram, e o estado, de linha de base,
Telegram testado e ensaio (`principal.falta_para_proteger`):

```python
class TestGuiaProteger(Base):
    CONFIG = {"administradores": {"ips": ["198.51.100.0/24"]}, "telegram": {"id_dono": 1}}

    def test_acao_e_desfazer(self):
        est, _ = self.amb.estado()
        for secao, campo in (("linha_de_base", "aprovada_em"), ("telegram", "testado_em"), ("ensaio", "feito_em")):
            est[secao][campo] = tempo.iso(self.agora)
        self.amb.armazem.salvar(est)
        principal.mudar_modo(self.amb, "proteger")
        self.sim.processo(4242, inicio=99)
        acao = modelos.nova_acao("congelar_processo", {"pid": 4242, "inicio": 99, "boot_id": self.sim.boot_id},
                                 {}, "", "dono", tempo.iso(self.agora))
        self.assertEqual(congelar(self.amb, acao), "feito")
        self.assertEqual(self.sim.processos[4242].estado, "parado")
        self.sim.arquivo("/proc/4242/stat", "4242 (php-fpm) S 1 4242 4242 0 -1\n")  # o que o Leitor lerá
        self.assertEqual(descongelar(self.amb, acao), "desfeito")
        self.assertEqual(self.sim.processos[4242].estado, "vivo")
```

## 6. Programar os simuladores

Comando sem resposta programada sai `ausente`; rota sem resposta é serviço fora do ar.
Referência completa em `docs/infra.md`, seção 4.

```python
class TestSimuladores(Base):
    def test_sistema_simulado(self):
        self.sim.programar("nft_elemento_ip", codigo=1)                                    # geral: ausente
        self.sim.programar("nft_elemento_ip", "achou\n", args={"ip": "203.0.113.7"})       # só este IP
        self.sim.arquivo("/etc/ssh/sshd_config", "Port 22\n", modo=0o600)
        leitor = self.amb.leitor
        self.assertTrue(leitor.rodar("nft_elemento_ip", conjunto="banidos4", ip="203.0.113.7").ok)
        self.assertEqual(leitor.rodar("nft_elemento_ip", conjunto="banidos4", ip="198.51.100.1").codigo, 1)
        self.assertEqual(leitor.ler_texto("/etc/ssh/sshd_config", 4096), "Port 22\n")
        self.assertTrue(leitor.rodar("needrestart").ausente)                               # nada programado
        self.assertEqual(len(self.sim.comandos("nft_elemento_ip")), 2)

    def test_transporte_simulado(self):
        self.transporte.responder("ollama_versao", {"version": "0.5.0"})
        self.assertEqual(self.amb.rede.pedir("ollama_versao").dados, {"version": "0.5.0"})
        self.transporte.falhar("spamhaus_v4", "tempo")
        with self.assertRaises(RedeErro) as ctx:
            self.amb.rede.pedir("spamhaus_v4")
        self.assertEqual(ctx.exception.tipo, "tempo")
        self.assertEqual(len(self.transporte.pedidos("ollama_versao")), 1)
```

## 7. Amostras reais

`tests/amostras/reais/` tem saídas verdadeiras das ferramentas; o comando exato, a versão e o
código de saída de cada arquivo estão em `tests/amostras/reais/INDICE.md`. Não edite nada lá.
Todo analisador tem teste sobre elas: `self.sim.programar("sshd_efetivo",
self.amostra("reais/openssh/sshd-T.txt").decode())`, como no teste do coletor acima. O stderr
fica no arquivo de mesmo nome com `.stderr`. Amostra feita à mão (caso de borda) vai em outra
pasta de `tests/amostras/`, nunca em `reais/`.

## 8. Acrescentar um comando em `LEITURAS` (só a etapa de infraestrutura; veja 0.1)

No bloco do domínio em `guardiao/sistema.py` (REDE, SSH, FIREWALL, ...), nunca no fim da
tabela. Todo parâmetro tem `Parametro` de tipo existente (o validador); tipo novo entra em
`VALIDADORES` com teste de recusa:

```
_ler("nome_da_leitura", _bin("ferramenta", *_USR), "argumento-fixo", "{parametro}",
     parametros={"parametro": Parametro("porta")}, codigos_ok=(0, 1), tempo_s=30, max_bytes=2 * MEBI),
```

Depois: capture a saída real em `tests/amostras/reais/`, escreva o argv exato em
`test_comandos_exatos_do_anexo_g` (`tests/test_sistema.py`), acrescente a linha na tabela de
`docs/infra.md` e, se um coletor novo usa a leitura, o nome em `LEITURAS_DO_COLETOR`
(`tests/test_contratos.py`). Passo a passo completo em `docs/infra.md`, seção 5.

## 9. Antes de entregar

```
python3 -m unittest discover -s tests -t .
python3 -m coverage run --branch --source=guardiao -m unittest discover -s tests -t .
python3 -m coverage report -m
```

Rode também em Python 3.10. Meta: 90% de cobertura em cada módulo de `guardiao/`.
