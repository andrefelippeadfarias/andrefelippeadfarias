# Contratos da Fase 3 (integração)

Fecha as interfaces dos módulos que juntam tudo: registros fechados, fotografia, laço principal,
comandos do dono e linha de comando. **Onde divergir de `fase2.md`, do guia ou de `projeto.md`,
vale este.** As regras de convivência são as da seção 1 de `fase2.md`.

Duas regras do teste de arquitetura que pegam quem integra:

- O atributo `.executar` só pode aparecer em `sistema.py` e `principal.py`. Para chamar uma função
  chamada `executar` de outro módulo, importe pelo nome (`from guardiao.checklist.registro import
  executar as rodar_itens`). Não crie função pública nova com esse nome.
- Relógio, sono e aleatório só os injetados (`amb.relogio()`, `amb.dormir`, `amb.aleatorio`).

## 1. Arquivos da pasta de dados (`amb.pasta_dados`, em produção `/var/lib/guardiao`)

| Arquivo | Quem escreve | Conteúdo |
|---|---|---|
| `estado.json` | só o laço (ou a linha de comando com a trava na mão) | pequeno: modo, disjuntor, `linha_de_base.aprovada_em`, `telegram.testado_em`, `ensaio.feito_em`, `cerebro`, `executor` |
| `memoria.json` | só o laço | `{"<produtor>": {...}, "vigia": {...}, "telegram": {...}, "laco": {...}}` |
| `diario*` | laço e ações | ações (cadeia de hashes) |
| `eventos*` | só o laço | um segundo `Diario(pasta, ("evento", "decisao"), relogio, nome="eventos")`: `depois=modelos.para_diario(evento ou decisao)` |
| `linha-de-base.proposta.json` | linha de comando | saída de `linha_de_base.criar` |
| `linha-de-base.json` | comando `aprovar_base` | a base aprovada (`linha_de_base.aprovar`) |
| `noturna.json` | `python3 -m guardiao noturno` | fatos das cadências `diaria` e `noturna` |
| `avaliacao.json` | `python3 -m guardiao avaliar-modelo` | resultado de `avaliacao.avaliar`, à espera do comando `registrar_avaliacao` |
| `checklist.json` | laço (uma vez por dia) e `guardiao checklist` não escreve | `{"quando": iso, "resultados": [Resultado.para_dict()]}` |
| `pedidos/`, `PARAR`, `evidencias/`, `quarentena/`, `guardiao.trava` | já existentes | |

Todos os JSON acima, menos os diários, são gravados por `estado.Armazem(pasta, inicial, nome=...)`
(gravação atômica com cópia). `Ambiente` tem `amb.memorias` (o `Armazem` de `memoria.json`) e
`amb.memoria() -> dict` (o que está no disco agora). **A memória não mora mais em `estado.json`**
(isso muda a seção 9 de `fase2.md`): quem lia `amb.estado()[0]["memoria"]` passa a ler `amb.memoria()`.

O laço mantém a memória em RAM e grava: a cada 60 s; na saída limpa; logo depois de atender um
comando do dono ou de `telegram.ultimo_id` mudar; e antes de recriar a tabela do firewall. Na
gravação, `memoria["vigia"]["anterior"]` fica de fora (é grande e se refaz no primeiro ciclo).

## 2. Registros fechados

- `guardiao/checklist/__init__.py`: `VERIFICACOES` e `CORRECOES` (juntam os 15 módulos de categoria,
  por import explícito) e `verificar(foto, base, cfg) -> list[Resultado]`.
- `guardiao/vigia/detectores/__init__.py`: `DETECTORES` (junta os 13 grupos).
- `guardiao/vigia/__init__.py`: `detectar(foto, cfg, agora, ctx) -> tuple[list[Evento], dict]`:
  roda todos os detectores em ordem de id; exceção de um detector não derruba os outros e entra no
  segundo valor como `{id: nome da classe da exceção}`.
- Ações: o registro é `guardiao.acoes.executor.juntar()`.
- `guardiao/fotografia.py`:

```python
PRODUTORES = {"maquina": maquina, ..., "bancos": bancos}     # os 26 coletores e adaptadores, import explícito
def tipos_de(cadencias) -> tuple          # tipos das cadências dadas, sem o tipo "guardiao"
def coletar(amb, tipos, memoria, agora) -> tuple[dict, dict]   # ({tipo: [Fato]}, {tipo: motivo do erro})
def boot_id(leitor) -> str                # /proc/sys/kernel/random/boot_id sem hífens; "" se ilegível
def fato_do_guardiao(amb, retrato, agora) -> modelos.Fato
class Retrato:                            # o último estado conhecido de cada tipo
    def juntar(self, fatos, erros) -> None
    def fotografia(self, agora, boot) -> modelos.Fotografia
    def coletado(self, tipo) -> bool
```

`coletar`: para cada produtor com tipo pedido, chama `modulo.coletar(amb.leitor, amb.cfg, agora,
tipos=<pedidos dele>, memoria=memoria.setdefault(nome, {}), rede=amb.rede)`. Exceção do produtor
vira erro `"falha interna (<Classe>)"` em todos os tipos pedidos dele; os outros produtores seguem.

`Retrato.juntar`: tipo de natureza `estado` coletado troca a lista inteira; tipo com erro sai do
retrato e fica com o motivo em `erros` (volta quando for coletado de novo). Tipo de natureza
`evento`: a fotografia leva só os eventos da ÚLTIMA chamada de `juntar` que coletou aquele tipo
com sucesso, e eles somem na chamada seguinte de `juntar` (evento não se repete).

Assim os detectores sempre veem o estado inteiro (com a idade da cadência de cada tipo) e os
eventos novos uma única vez. `fato_do_guardiao`: `versao` = `guardiao.__version__`; `modo` =
`principal.modo_efetivo`; `firewall_capaz` = `nft_disponivel` do fato `firewall` do retrato (falso
enquanto não houver); `cerebro_ligado` = `cfg ollama.ligado`; `modelo_avaliado` = há
`estado["cerebro"]["avaliado_em"]`; os demais saem de `estado.json`.

## 3. O laço (`guardiao/laco.py`)

```python
class Guardiao:
    def __init__(self, amb, cerebro=None)   # cerebro: injetável nos testes; padrão Cerebro(amb)
    def partida(self) -> None               # uma vez: conciliar, avisar o início pelo Telegram
    def ciclo(self) -> dict                 # um passo completo; devolve um resumo para teste e status
    def atender_cerebro(self) -> bool       # atende UM pedido da fila (fila.atender); a thread chama em laço
    def encerrar(self) -> None              # grava a memória
    def rodar(self, parar) -> int           # produção: trava, partida, thread do cérebro, ciclos até parar.is_set()
    def status(self) -> dict                # dados de mensagens.status
```

Atributos públicos que os comandos e os testes usam: `amb`, `executor`, `fila`, `cerebro`,
`memoria`, `retrato`, `carteiro`, `eventos` (o segundo diário), `aguardando`.

Ordem fixa de `ciclo()`:

1. **Comandos do dono.** `telegram.receber` (se `telegram.id_dono` não é nulo) e
   `amb.pedidos.consumir()`. Cada comando vai a `comandos.atender(...)`; o texto de volta sai pelo
   `carteiro`. Respostas de leitura: `status` → `mensagens.status(self.status())`; `ajuda` e
   `desconhecido` → `mensagens.ajuda()`; `relatorio` → o resumo do dia. `conflito_de_bot` → aviso
   urgente, no máximo um por hora. Erro ao atender um comando nunca derruba o ciclo.
2. **Modo.** `principal.modo_efetivo(amb)`. Mudou desde o ciclo anterior: avisa
   (`mensagens.disjuntor(motivo)` quando entrou em contenção por disjuntor; senão `mensagens.modo`).
   Em `parado` o ciclo termina aqui (nada é coletado).
3. **Coleta.** Cadências devidas (`vigia.rapida_s`, `media_s`, `lenta_s`; no primeiro ciclo, as
   três) → `fotografia.coletar` → `retrato.juntar`. Se `noturna.json` é mais novo que
   `memoria["laco"]["noturna_em"]`, junta os fatos dele também. Por fim junta o fato `guardiao`.
4. **Vigia.** `ctx = correlacao.montar_contexto(base, mem_vigia, cfg, agora)`; `vigia.detectar`;
   `correlacao.filtrar`; `correlacao.avancar`. `base` = `linha_de_base.fatos_aprovados` de
   `linha-de-base.json` (recarregada quando `estado["linha_de_base"]["aprovada_em"]` muda).
5. **Decisão e ação**, evento por evento, do mais grave ao menos grave (seção 4).
6. **Respostas do cérebro**: `fila.prontas()` (seção 4). Espera de mais de 15 min é abandonada.
7. **Manutenção**, só em ciclo de cadência média: `executor.conciliar()`, `carteiro.reenviar()`,
   resumo diário (uma vez por dia local, a partir de `vigia.hora_diaria`, pelo `fuso_utc`: roda o
   checklist sobre o retrato, grava `checklist.json`, manda `relatorio.resumo_diario`).
8. **Memória**: grava se já passaram 60 s ou se algo pediu gravação.

Nenhuma exceção sai de `ciclo()` por causa do servidor ou da rede. `ErroDiario` abre o disjuntor.
Outra exceção inesperada num passo é registrada (só o nome da classe) e o ciclo segue para o
passo seguinte. `rodar` chama `sistema.notificar_systemd("READY=1")` depois da partida e
`"WATCHDOG=1"` depois de cada ciclo, e dorme o que falta para `vigia.rapida_s`.

## 4. Do evento à ação

```
tratar(evento, respostas={}, primeira_vez=True):
  primeira_vez: grava o evento no diário de eventos
  anteriores = executor.anteriores("bloquear_ip", alvo)  quando o detector prevê bloquear_ip e o alvo monta; senão 0
  decisao = roteiros.decidir(evento, cfg, agora, respostas, anteriores); grava no diário de eventos
  para cada acao de decisao.acoes, na ordem:
      já tratada para este evento (mesmo id)            -> pula
      já valendo (mesmo tipo e alvo em executor.ativas) -> pula
      situacao = politica.montar_situacao(cfg, modo, agora, foto, base, mem_vigia,
                                          executor.feitas_na_hora(), executor.evidencias(), os.getpid())
      parecer = politica.avaliar(acao, situacao, decisao)
      negada   -> executor.negar(acao, parecer); resultado "negado"
      permitida-> executor.reaplicar(evento.id) se acao.tipo == "recriar_tabela", senão executor.aplicar(acao)
  houve "alertar" com resultado "feito"  -> carteiro.entregar(mensagens.texto(decisao.aviso, evento, decisao, resultados, cfg), urgente)
  ação de rede com resultado "falhou"    -> carteiro.entregar(mensagens.sem_bloqueio(acao), urgente=True)
  primeira_vez: para cada (pergunta, dado, alto) de roteiros.perguntas_para: fila.pedir(evento.id, ...);
                se alguma entrou, guarda em aguardando[evento.id] o evento, as perguntas pedidas e as ações já tratadas
```

Quando chega a resposta de uma pergunta de um evento em `aguardando`: guarda a resposta (se não
for `None`), pede as de `roteiros.seguinte`, e quando não resta pergunta pendente chama
`tratar(evento, respostas, primeira_vez=False)`. Nessa segunda passada só as ações novas rodam, e
o alerta sai de novo só se a gravidade final subiu ou se alguma ação nova rodou. O `alertar` da
segunda passada tem o mesmo id do primeiro: por isso a regra do alerta olha a gravidade, não o id.

A fotografia entregue à política é a do retrato (estado inteiro). O texto hostil (`Evento.hostil`,
o `dado` das perguntas) só existe em RAM: nunca vai para `memoria.json`, diários ou `estado.json`.

## 5. Comandos do dono (`guardiao/comandos.py`)

```python
def atender(amb, executor, comando, argumentos, origem, foto=None, memoria=None) -> str
```

Lista fechada: `principal.COMANDOS`. Devolve o texto para o dono; nunca levanta exceção (erro vira
texto curto, sem dado hostil). `memoria` é a memória inteira do laço (para a política:
`memoria.get("vigia")`). Toda ação criada aqui tem `origem="dono"`, passa pela política e vai ao
executor.

| Comando | Argumentos | O que faz |
|---|---|---|
| `parar` | — | cria o arquivo PARAR; registro `modo` no diário |
| `retomar` | — | `principal.retomar` |
| `modo` | `{"modo"}` | `principal.mudar_modo`; `ModoRecusado` vira a lista do que falta |
| `desfazer` | `{"id"}` | `executor.desfazer(id)` |
| `desbloquear` | `{"ip"}` | ação `desbloquear_ip` |
| `soltar_tudo` | — | ação `soltar_tudo` |
| `isolar` | `{"minutos"}` | ação `isolar_servidor` |
| `encerrar` | `{"id"}` | `id` de um `congelar_processo` que está valendo: ação `encerrar_processo` com o mesmo alvo e o mesmo evento |
| `aprovar_base` | — | promove `linha-de-base.proposta.json` a `linha-de-base.json` (`linha_de_base.aprovar`), registro `base_aprovada`, marca `estado["linha_de_base"]["aprovada_em"]` |
| `testar_alerta` | — | `telegram.testar`; se deu certo marca `estado["telegram"]["testado_em"]` |
| `ensaio` | — | bloqueia `ENSAIO_IP = "192.0.2.123"` por 1 min com `principal.efeitos_de_ensaio`, confere com o `Leitor`, desfaz, confere de novo; se tudo deu certo marca `estado["ensaio"]["feito_em"]`. Cria a tabela se faltar. Recusado em `parado` e em `contencao` |
| `registrar_avaliacao` | — | lê `avaliacao.json`, chama `avaliacao.gravar(amb, resultado)` |

O ensaio não passa pela política (o IP de ensaio é de documentação e a política o negaria); é a
única exceção, e o alvo é constante. Ele registra `intencao`, `feito` e `desfeito` no diário como
qualquer ação.

## 6. Linha de comando (`python3 -m guardiao [--config CAMINHO] <comando>`)

`guardiao/__main__.py` só interpreta argumentos e chama `guardiao/cli.py`, que tem
`principal(argv, amb=None, saida=None, entrada=None, perguntar=None) -> int` (testável: `amb`, `saida`, `entrada` (texto que não aparece na tela) e `perguntar` (pergunta com resposta visível) injetados).

- Só leitura, sempre direto: `status`, `eventos [-n N]`, `acoes [-n N]`, `relatorio`,
  `checklist [--json]`, `diagnostico [--amostras PASTA]`, `linha-de-base mostrar|diferencas`.
- Escrevem arquivo próprio, direto: `linha-de-base criar` (proposta), `noturno` (`noturna.json`),
  `avaliar-modelo` (`avaliacao.json`, depois o pedido `registrar_avaliacao`), `configurar-telegram`.
- Mudam o guardião: `parar`, `retomar`, `modo observar|proteger`, `desfazer ID`, `desbloquear IP`,
  `soltar-tudo`, `isolar MIN`, `encerrar ID`, `linha-de-base aprovar`, `testar-alerta`,
  `ensaio --confirmar`. Com o laço rodando (a `Trava` está ocupada) deixam um pedido
  (`amb.pedidos.deixar`) e avisam que ele é atendido em até 10 s. Sem o laço, pegam a trava e
  chamam `comandos.atender` na hora. Exceções: `parar` cria o arquivo PARAR direto, sempre; e
  `soltar-tudo`, que é a saída de emergência, executa direto mesmo com o laço rodando.
- `vigiar`: `Guardiao(amb).rodar(parar)`, com SIGTERM e SIGINT ligando `parar`.
- `avisar-falha`: uso do systemd (`guardiao-falha.service`), o dono não digita. Sem trava, sem estado e
  sem diário: manda `mensagens.queda()` pelo Telegram (urgente); 0 enviado, 1 sem Telegram ou falha no envio.

`checklist` e `linha-de-base criar` coletam as cadências `rapida`, `media`, `lenta` e `diaria` com
memória descartável (não gravam `memoria.json`) e juntam `noturna.json` se existir. Saídas em
português, para leigo; `--json` para máquina. Código de saída: 0 certo, 1 há item crítico ou alto
falhando (checklist) ou o comando falhou, 2 uso errado.
