# Contratos da Fase 2 (módulos em paralelo)

Este arquivo fecha as interfaces entre os módulos construídos ao mesmo tempo. **Onde ele
divergir de `guia-do-construtor.md` ou do Anexo C de `projeto.md`, vale este.** A forma dos
dados continua em `contratos.md` e nos catálogos; a infraestrutura, em `infra.md`.

## 1. Regras de convivência

1. Cada construtor só cria e edita os arquivos da SUA lista. Nunca edita: `guardiao/sistema.py`,
   `rede.py`, `estado.py`, `principal.py`, `modelos.py`, `config.py`, `tempo.py`, `higiene.py`,
   `segredos.py`, `guardiao/catalogo/*.json`, `schemas/`, `tests/base.py`, `tests/simulador_*.py`,
   `tests/test_contratos.py`, `tests/test_arquitetura.py`, `tests/amostras/reais/`, nenhum
   `__init__.py`, `docs/`. Precisa de algo neles? Escreva o pedido no campo `pendencias` do
   relatório, com o texto exato, e contorne.
2. Não use git (nem `add`, nem `commit`, nem `stash`, nem `checkout`). O orquestrador registra.
3. Rode só os SEUS testes (`python3 -m unittest tests.test_<seu_arquivo>`) e, no fim,
   `tests.test_arquitetura`. Falha em arquivo de outro construtor não é sua: ignore.
4. Feche um módulo com o teste dele passando antes de abrir o próximo. Se você for
   interrompido, o que está em disco tem de estar inteiro.
5. Ao começar, olhe se seus arquivos já existem (retomada). Se existem, leia, rode o teste e
   continue de onde parou. Não recomece.
6. Só biblioteca padrão; compatível com Python 3.10; identificadores em português sem acento;
   `from __future__ import annotations` logo depois da docstring; comentário só onde o porquê
   não é óbvio. Nada de relógio próprio: use o `agora` recebido (ou `amb.relogio()`).
7. Texto controlado por terceiros (campos `hostil` do fato) nunca entra em `Resultado`,
   `Evento.resumo`, `Evento.entidade`, motivo de erro, diário nem nome de arquivo. Só em
   `Evento.hostil`.
8. Meta: 90% de cobertura no seu módulo
   (`python3 -m coverage run --branch --source=guardiao -m unittest tests.test_<seu> && python3 -m coverage report -m --include='guardiao/<seu caminho>*'`).

## 2. Coletores e adaptadores

```python
from guardiao.coletores.comum import Coleta, motivo

TIPOS = ("tipo_a", "tipo_b")          # todos os tipos de catalogo/fatos.json cujo "coletor" é este módulo

def coletar(leitor, cfg, agora, tipos=None, memoria=None, rede=None) -> Coleta:
    c = Coleta(TIPOS, tipos, agora)
    if c.quer("tipo_a"):
        s = leitor.rodar("nome_de_LEITURAS")
        if motivo(s):
            c.erro("tipo_a", motivo(s))          # tipo não coletado; os outros seguem
        else:
            c.fato("tipo_a", chave, dados)       # valida pelo catálogo; fora do contrato é descartado e contado
    return c
```

- `tipos`: subconjunto pedido (None = todos). Não rode comando de tipo não pedido (`c.quer`).
- `rede`: a `Rede` do ambiente (`amb.rede`), só para os módulos sem comando que falam com a
  rede (`ollama`, `reputacao`, `batimento`). Os outros ignoram. `rede=None` nesses módulos vira
  `c.erro(tipo, "rede indisponível")`. `RedeErro` vira erro do tipo, com `e.tipo` no motivo.
- Log grande se lê aos pedaços: `leitor.ler(caminho, max_bytes, inicio=deslocamento)`.
- Nenhuma exceção sai de `coletar` por causa do servidor (comando falhou, arquivo sumiu,
  saída estranha): tudo vira `c.erro(tipo, motivo curto)` ou fato descartado. Envolva cada
  tipo em seu próprio `try/except (OSError, ValueError, KeyError, IndexError)`.
- Tipo de natureza `estado`: a lista é sempre completa. Se não deu para ler tudo, é `erro`.
- Tipo de natureza `evento`: só o que é novo desde a coleta anterior. A posição de leitura
  (cursor do journald, inode e deslocamento do arquivo, instante da última linha) fica em
  `memoria`, um `dict` comum que quem chama guarda e devolve na próxima vez. O módulo lê e
  escreve só chaves suas, com valores JSON simples. `memoria=None` vale `{}`.
- Ferramenta opcional ausente não é erro: o fato de estado da ferramenta sai com o campo de
  presença falso (veja os campos no catálogo) e os tipos dependentes saem coletados e vazios.
- Chave do fato: o nome natural quando existe (usuário, caminho seguro, `proto:porta`); senão
  `modelos.chave_de(...)`. Caminho sempre por `higiene.caminho_seguro`. IP por
  `higiene.ip_canonico`.
- Analisadores (`_analisar_x(texto) -> ...`) são funções puras separadas da coleta, cada uma
  com teste sobre as amostras de `tests/amostras/reais/` (comando de cada arquivo em
  `INDICE.md`). Leia `docs/fatos-verificados.md` antes: as ferramentas têm pegadinhas.
- Teste: `self.sim.programar(leitura, texto, codigo=..., args=...)`, `self.sim.arquivo(caminho, texto)`,
  depois `c = modulo.coletar(self.amb.leitor, self.cfg, self.agora)`; confira `c.fatos`,
  `c.erros`, `c.coletados`. Sempre teste: saída real, ferramenta ausente, código de erro,
  saída vazia, saída truncada ou malformada, e que `tipos=(...)` não roda comando a mais
  (`self.sim.comandos(nome)`).

## 3. Checklist

```python
def verificar_ssh_01(foto, cfg, base) -> modelos.Resultado: ...
VERIFICACOES = {"SSH-01": verificar_ssh_01, ...}
CORRECOES = {"SSH-01": {"motivo": "por que importa, 1 a 2 frases",
                        "passos": ["comando ou ação 1", "comando ou ação 2"],
                        "aviso": "" }}   # aviso não vazio quando o passo pode trancar o dono para fora
```

- Função pura. `base` é o dicionário `fatos` da linha de base aprovada (`{tipo: {chave: dados}}`)
  ou None. `cfg` é a config validada.
- Vereditos: tipo não coletado (`not foto.coletado(tipo)`) dá `erro`; ferramenta opcional
  ausente dá `nao_se_aplica`; nunca `passou` sem ter visto o dado. `usa_base` sem base
  aprovada dá `erro` com detalhe "sem linha de base aprovada".
- Gravidade, título e campos de cada item vêm de `catalogo/verificacoes.json`
  (`modelos.do_catalogo("verificacoes", id)`). Uma função por id, mesmo quando sai de fábrica.
- `guardiao/checklist/fabricas.py` tem as fábricas (`campo_igual`, `campo_em`, `campo_max`,
  `todos`, `nenhum`, ...) e `resultado(id, veredito, encontrado, esperado, detalhe="")`.
- `passos` é para um leigo copiar e colar no Ubuntu/Debian: comandos completos, com `sudo`.
  Nenhum passo é executado pelo guardião.

## 4. Vigia e detectores

```python
from guardiao.vigia.contexto import Contexto

def detectar_dac_01(foto, cfg, agora, ctx) -> list[modelos.Evento]: ...
DETECTORES = {"DAC-01": detectar_dac_01, ...}
```

- Função pura. `ctx` é um `Contexto` (leia `guardiao/vigia/contexto.py`): `ctx.novos`,
  `ctx.mudados`, `ctx.na_base`, `ctx.tem_base`, `ctx.antes`, `ctx.eventos`, `ctx.memoria`.
- Detector com `usa_base` verdadeiro e `absoluta` falso: sem `ctx.tem_base(tipo)` devolve `[]`.
  Detector `absoluta` verdadeiro nunca depende da base para emitir.
- Tipo não coletado nesta fotografia (`not foto.coletado(tipo)`): devolve `[]` para a parte
  que dependia dele. Nunca conclua "sumiu" de tipo não coletado.
- Rajada no tempo (força bruta, erros web): `tempo.rajadas` sobre `ctx.eventos(foto, tipo)`.
- O detector pode emitir o mesmo evento em ciclos seguidos; quem não repete é
  `vigia/correlacao.py`, pela `impressao`.
- `Evento.entidade` na forma de `modelos.ENTIDADES`. `Evento.resumo` leva tudo que as ações
  precisam (campo `alvos` do catálogo: `resumo.<campo>`). `Evento.hostil` leva os textos do
  invasor que o cérebro vai julgar, com o nome do campo de origem.
- `Evento.fatos`: até 20 `fato.ref`.

Campos combinados entre detectores e roteiros (o roteiro lê exatamente estes nomes):

| Detectores | `resumo` | `hostil` |
|---|---|---|
| DPR-01 a DPR-06, DAU-01, DAU-02 | `exe` (caminho seguro do executável; omitido se ilegível), `uid` (int), `sinais` (lista com valores de `pasta_temporaria`, `apagado`, `memoria`, `falso_kernel`, `socket`, `minerador`, `pai_web`, `saida_ativa`), `ip_remoto` (IP público de uma conexão de saída do processo; omitido se não há) | `cmdline` |
| DAC-07 | `sessao`, `usuario`, `ip_origem` (omitido se a sessão é local) | — |
| DAC-01, DAC-03, DWE-02 | `falhas` (int), `janela_s` (int) | — |
| DPE-01, DPE-02 | `origem` (arquivo ou unidade) | `comando` (linha do cron ou `ExecStart`) |
| DWE-01, DFE-04, DFE-05 | o que o detector tiver de seguro (tamanho, regras) | `amostra` (primeiros 1.500 bytes), quando o fato traz |
| DFE-01 | `origem` = `"crowdsec"` | — |

Em DFE-05 a amostra é só contexto: o evento já nasce crítico pela regra (assinatura de webshell) e evento crítico não vai à pergunta.

P-01 julga `hostil["cmdline"]` ou `hostil["comando"]`; P-03 julga `hostil["amostra"]`. Campo omitido
no `resumo` faz `modelos.montar_alvo` recusar a ação que dependia dele: é o comportamento certo.

`vigia/linha_de_base.py`: `criar(foto, agora) -> dict` (forma de `schemas/linha-de-base.schema.json`,
`aprovada_em` nulo), `aprovar(base, agora) -> dict`, `diferencas(base, foto) -> dict`,
`integra(base) -> bool` (confere `impressao`), `fatos_aprovados(base) -> dict | None`
(None se não aprovada ou adulterada). Só fatos de natureza `estado`, sempre `sem_hostis`.

`vigia/correlacao.py`: `montar_contexto(base, memoria_vigia, cfg, agora) -> Contexto`,
`avancar(memoria_vigia, foto, cfg, agora) -> None` (guarda `anterior`, acrescenta eventos ao
`historico`, descarta o que saiu da janela, aprende `ips_admin`), `filtrar(eventos, memoria_vigia, cfg, agora) -> list`
(tira o evento de `impressao` já emitida dentro do período de silêncio; gravidade que
subiu passa). `memoria_vigia` é um `dict` JSON que quem chama persiste.

## 5. Cérebro

```python
cerebro = Cerebro(amb)                       # guardiao/cerebro/ollama.py
resposta = cerebro.perguntar("P-01", "texto hostil", alto_impacto=False)   # modelos.Resposta | None
```

- `None` quer dizer "vale a regra fixa": cérebro desligado, modelo não aprovado, impressão
  digital diferente, orçamento estourado, injeção detectada no dado, resposta inválida depois
  das novas tentativas, Ollama fora do ar.
- `guardiao/cerebro/perguntas.py`: monta o prompt de cada pergunta de `catalogo/perguntas.json`
  (instrução e exemplos fixos primeiro, dado marcado por `higiene.marcar_dado` por último) e
  valida a resposta (`{"r": "<letra>"}` exato, letra da lista).
- `guardiao/cerebro/fila.py`: `Fila(cfg, relogio)`, segura para duas threads:
  `pedir(evento_id, pergunta_id, dado, alto_impacto) -> bool`, `proxima() -> pedido | None`,
  `entregar(pedido, resposta)`, `prontas() -> list[(evento_id, pergunta_id, resposta)]`.
  Orçamento por hora, tamanho máximo, cache pelo hash do pedido.
- `guardiao/cerebro/avaliacao.py`: `avaliar(cerebro, casos) -> dict` por pergunta
  (acerto, falso "malicioso", injeções resistidas, aprovado sim/não pelos limiares do config).
- Toda chamada de rede por `amb.rede.pedir("ollama_...")`. Nos testes, `self.transporte.responder(...)`.

## 6. Roteiros e política

```python
decisao = roteiros.decidir(evento, cfg, agora, respostas=None, anteriores=0)   # modelos.Decisao, função pura
pedidos = roteiros.perguntas_para(evento, cfg)      # [(pergunta_id, dado_hostil, alto_impacto)]
parecer = politica.avaliar(acao, situacao)          # modelos.Parecer, função pura
```

- `respostas`: `{pergunta_id: modelos.Resposta}` já recebidas (vazio = só a regra). O laço
  chama `decidir` na hora (sem respostas) e de novo quando o cérebro responde.
- `anteriores`: quantas vezes esta mesma ação já foi feita sobre este alvo (escolhe o degrau
  de `escalada` do catálogo de ações).
- As ações saem de `modelos.nova_acao(tipo, modelos.montar_alvo(evento, tipo), parametros, evento.id, origem, evento.quando)`.
- `politica.Situacao` (dataclass congelada): `cfg`, `modo`, `agora`, `admins` (redes),
  `proprios` (IPs do servidor), `essenciais` (gateway, DNS, Telegram, metadados), `feitas_na_hora`
  (`{tipo: quantidade}`), `foto` (ou None), `portas_base` (`{"tcp:80", ...}` da linha de base).
- Toda negação do Anexo F de `projeto.md` tem regra com nome próprio em `Parecer.regra`.

## 7. Ações

```python
def executar(amb, acao) -> str      # "feito" | "falhou" | "incerto" | "divergente" | "faria"
def desfazer(amb, acao) -> str      # "desfeito" | "falhou" | "incerto" | "divergente" | "faria"
ACOES = {"bloquear_ip": (executar_bloqueio, desfazer_bloqueio), "alertar": (enviar, None), ...}
```

- Sequência fixa do guia (§4): intenção no diário, efeito por `principal.efeitos_do_modo(amb, VALIDADORES)`,
  conferência pelo `Leitor`, registro. `EfeitoNegado` vira registro `faria`.
- `guardiao/acoes/firewall.py` tem `validar_script(texto) -> bool` (gramática fechada de linhas;
  o `Efeitos` só roda o script se o validador devolver exatamente `True`) e
  `VALIDADORES = {"nft_aplicar": validar_script, "nft_desfazer": validar_script}`.
- `guardiao/acoes/vigentes.py`: `vigentes(registros, agora) -> list[dict]`, função pura sobre os
  registros do diário (`amb.diario.ultimos(n)`): ações com último registro `feito` ou `reaplicado`,
  sem `desfeito` nem `expirado` depois, e ainda dentro do prazo (`parametros.duracao`, quando há).
  Cada item: `{"acao": dict, "feito_em": instante, "expira_em": instante | None, "restam_s": int | None}`.
  É a única fonte de "o que está valendo": o firewall a usa para recriar a tabela e o executor,
  para desfazer, conciliar e reaplicar.
- `alertar` não manda mensagem pelo executor: a ação passa pela política e fica no diário; quem
  monta o texto (com o evento e a decisão na mão) e envia é o laço principal, por `alertas`.
- Comandos do dono viram pedidos de `principal.COMANDOS`: `parar`, `retomar`, `modo`, `desfazer`
  (id da ação), `desbloquear` (IP), `soltar_tudo`, `isolar` (minutos), `encerrar` (id da ação de
  congelamento: encerra o processo congelado), `aprovar_base`, `testar_alerta`, `ensaio`.
- `guardiao/acoes/executor.py`: `Executor(amb, acoes)` com `aplicar(acao) -> str`,
  `desfazer(id_acao) -> str`, `conciliar() -> list`, `reaplicar(evento_id) -> str` (recria a tabela
  com o tempo restante e grava `reaplicado` para cada ação de rede valendo), `ativas() -> list`. Dois `falhou` seguidos acionam
  `principal.acionar_disjuntor`. `acoes` é o dicionário `ACOES` já juntado (injetado).

## 8. Alertas

- `guardiao/alertas/mensagens.py`: `texto(aviso, evento, decisao, resultados, cfg) -> str` por modelo
  fixo; texto do invasor só por `higiene.rotular`; `higiene.mascarar_segredos` em tudo.
- `guardiao/alertas/telegram.py`: `enviar(amb, texto, urgente=False) -> bool`;
  `receber(amb, memoria) -> list[dict]` (só o dono, conversa privada, expressão exata, mensagem
  com até 120 s; devolve `{"comando", "argumentos"}` da lista fechada, ou `{"resposta": texto}`
  para os de leitura); o token vem de `segredos.ler_segredo` e só sai por `amb.rede.pedir(..., segredo=...)`.
- `guardiao/alertas/relatorio.py`: `resumo_diario(amb, resultados, eventos, acoes, agora) -> str`.

## 9. Memória entre ciclos

> **Mudou na Fase 3:** a memória mora em `memoria.json` (não em `estado.json`) e se lê por
> `amb.memoria()`. Veja a seção 1 de `fase3.md`. O formato por dono continua o descrito aqui.

`estado.json` ganha a chave `memoria`, um dicionário por dono: `{"<coletor ou adaptador>": {...},
"vigia": {...}, "telegram": {...}}`. A integração carrega, entrega a cada módulo só o dicionário
dele e salva no fim do ciclo. Convenções já fixadas:

- `memoria["reputacao"]`: `{"v4": [redes], "v6": [redes], "baixado_em": instante}` (lista
  Spamhaus DROP já validada por `higiene.rede_canonica`). `acoes/firewall.py` lê daqui, por
  `amb.estado()`, para montar os conjuntos `reputacao4` e `reputacao6`.
- `memoria["vigia"]`: o `memoria_vigia` de `vigia/correlacao.py`.
- `memoria["telegram"]`: `{"ultimo_id": n}` do `getUpdates`.
