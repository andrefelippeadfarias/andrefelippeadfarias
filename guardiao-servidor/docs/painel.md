# Painel do Guardião (versão 1.1): desenho e contratos

O painel é a tela do Guardião no navegador. Mostra tudo o que ele vigia, com dados ao vivo, deixa o dono mudar as configurações por formulários e tem uma conversa flutuante com o Guardião.

Este documento é a fonte única para quem constrói o painel. O que está aqui manda. O módulo `guardiao/painel/contrato.py` traz as mesmas constantes e o conferidor do instantâneo, e o arquivo `tests/amostras/painel/instantaneo.exemplo.json` é o exemplo oficial. O desenho passou por dois revisores independentes (um no papel de invasor, outro no de quem constrói e opera) antes da construção.

## 1. O que o dono pediu

1. Todas as informações e dados visíveis no navegador.
2. Todas as configurações feitas pelo navegador, de forma visual.
3. Uma conversa flutuante com a IA que protege o sistema: um ícone que, clicado, abre a conversa.
4. Um painel completo, com todos os pontos de monitoramento, atualizado de segundo em segundo, com gráficos.

## 2. Regras que o painel não pode quebrar

O Guardião é um programa de segurança que roda como root. Um painel web malfeito seria a porta de entrada mais fácil do servidor. Por isso:

1. **O vigia continua sendo o único que decide e o único que grava.** O painel só lê o que o vigia publica e só deixa pedidos numa fila. Os pedidos são de uma lista fechada (`COMANDOS_DO_PAINEL`), e o vigia confere cada um como se viesse de um desconhecido.
2. **O painel é outro processo, sem poderes.** Roda com a conta `guardiao-painel`, sem capacidades, sem ler `/etc/guardiao` nem `/var/lib/guardiao`, e sem falar com o Ollama.
3. **O painel mostra e pede; quem confirma é outro canal.** Tudo o que afrouxa a proteção (mudar configuração, aprovar a linha de base, parar, mudar o modo, soltar tudo, isolar, desbloquear, desfazer) só é aplicado depois de uma confirmação que o painel não consegue dar: um código respondido pelo dono no Telegram, ou o comando `sudo guardiao painel-confirmar` no terminal do servidor. Um painel invadido, ou uma sessão roubada, não desliga o Guardião.
4. **O painel só escuta em `127.0.0.1`.** O endereço é fixo no código. O acesso de fora é por túnel SSH ou por um proxy com HTTPS que o dono já tenha. A unidade do systemd reforça com `IPAddressDeny=any` e `IPAddressAllow=localhost`.
5. **Entrar exige senha**, mesmo em loopback: um site do próprio servidor com falha (SSRF) alcança `127.0.0.1`. Não existe senha de fábrica.
6. **Texto do invasor nunca vira código.** Nome de processo, linha de comando, usuário tentado, URL e caminho chegam ao navegador como texto e são postos na tela só com `textContent`. A política de segurança de conteúdo (CSP) proíbe script e estilo embutidos. Um teste varre o JavaScript atrás de `innerHTML` e parentes, e de `href`, `src` e `setAttribute` montados com dado.
7. **A IA da conversa não executa nada.** Os dados da resposta vêm do Guardião, por código. A IA local só escreve uma explicação, pedida ao vigia, que a atende quando não há pergunta de segurança na fila.
8. **Sem painel, nada muda.** `painel.ligado` nasce `false`. Com ele desligado o vigia não publica nada e não olha fila nenhuma.
9. Só biblioteca padrão do Python, 3.10 a 3.13. No navegador: HTML, CSS e JavaScript próprios, sem biblioteca externa e sem buscar nada na internet.

## 3. Peças

```
                    ┌──────────────── servidor ────────────────┐
 navegador do dono  │  guardiao-painel.service   guardiao.service (root, o vigia)
 ───────────────►   │  conta guardiao-painel
 túnel SSH ou proxy │  127.0.0.1:8787            a cada ciclo (10 s):
                    │   lê  /run/guardiao-painel/saida/instantaneo.json   ◄── publica
                    │   lê  /run/guardiao-painel/saida/config.json        ◄── publica
                    │   lê  /run/guardiao-painel/saida/respostas/*.json   ◄── responde
                    │   grava /run/guardiao-painel/pedidos/<id>.json      ──► consome
                    │   lê /proc a cada segundo (sinais vitais)
                    └───────────────────────────────────────────┘
```

| Pasta ou arquivo | Dono e modo | Quem grava | Quem lê |
|---|---|---|---|
| `/run/guardiao-painel/` | `root:guardiao-painel` 0750 | a montagem própria | os dois |
| `…/saida/` e `…/saida/respostas/` | `root:guardiao-painel` 0750, arquivos 0640 | vigia | painel |
| `…/pedidos/` | `guardiao-painel:guardiao-painel` 0700 | painel | vigia (root) |
| `/var/lib/guardiao-painel/senha.json` | `root:guardiao-painel` 0640 | `guardiao painel-senha` | painel |

`/run` é memória (tmpfs): publicar o instantâneo a cada 10 segundos não gasta o disco. A pasta de troca é uma **montagem própria** de 24 MB (`run-guardiao\x2dpainel.mount`: tmpfs com `size=24m,nr_inodes=4096,nosuid,nodev,noexec`), para uma conta do painel invadida não conseguir encher o `/run` do sistema inteiro. O serviço `guardiao-painel-pastas.service` cria as quatro pastas logo depois da montagem, e os dois serviços só sobem depois dele.

**O vigia nunca cria pasta nenhuma aqui.** As quatro pastas nascem pelo `guardiao-painel-pastas.service`. Na partida e a cada ciclo o vigia confere, com `lstat`, que a raiz, `saida/` e `saida/respostas/` são pastas de verdade (não links), do root, com o grupo da conta do painel e sem escrita para o grupo e para os outros; e que `pedidos/` é pasta de verdade cujo dono é a conta do painel. O número da conta vem de `pwd.getpwnam(painel.conta)`, nunca do dono da pasta. Se algo não confere, ele não publica, não lê a fila e diz o motivo em `guardiao status` e `guardiao diagnostico` (linha `Painel: …`). Falha ao publicar nunca derruba o ciclo.

Arquivos gravados pelo vigia em `saida/`: arquivo temporário na mesma pasta, `fchmod` 0640, `fchown` para o grupo da pasta, `os.replace`. Tudo por descritor da pasta (`dir_fd`).

## 4. O instantâneo (`saida/instantaneo.json`)

Tudo o que o painel mostra do Guardião sai daqui. O vigia monta e grava no fim de cada ciclo. O conferidor é `contrato.conferir_instantaneo(d)`; o vigia só grava um instantâneo sem problemas e o painel recusa um que não confira.

Regras de texto: toda string passa por `higiene.limpar` (sem caracteres de controle nem invisíveis). Campo hostil passa antes por `higiene.mascarar_segredos` e é cortado em 200 caracteres. Tamanho total até 4 MiB.

| Chave | Conteúdo | De onde o vigia tira |
|---|---|---|
| `versao` | `1` | |
| `gerado_em` | instante UTC (`AAAA-MM-DDTHH:MM:SSZ`) | `amb.relogio()` |
| `sequencia` | número que cresce a cada publicação | contador em memória |
| `guardiao` | `versao`, `modo` (o efetivo), `modo_guardado`, `parado`, `falta_para_proteger`, `disjuntor` {`aberto`, `desde`, `motivo`}, `linha_de_base` {`aprovada_em`, `ha_proposta`}, `telegram` {`configurado`, `testado_em`}, `ensaio_feito_em`, `partida_em`, `ciclo` {`numero`, `inicio`, `duracao_ms`, `cadencias`, `falhas`}, `proprio` {`pid`, `rss_kb`, `cpu_s`} | estado, `principal.falta_para_proteger`; o laço passa a medir a duração do ciclo com `amb.relogio()`; `rss_kb` de `/proc/self/status` (VmRSS) e `cpu_s` de `os.times()` |
| `cerebro` | `ligado`, `disponivel`, `motivo`, `modelo`, `avaliado_em`, `liberadas`, `fila`, `usado_na_hora`, `orcamento_hora`, `contas` | `Cerebro.disponivel`, `Cerebro.estatisticas`, a fila |
| `contagens` | `eventos_24h` (por gravidade), `acoes_24h` (por registro), `valendo`, `bloqueios`, `aguardando_cerebro` | diário de eventos, diário de ações, `executor.ativas()` |
| `eventos` | até 300, do mais novo para o mais velho: `id`, `detector`, `titulo`, `quando`, `gravidade`, `entidade`, `resumo`, `hostil` (campo → texto), `do_diario`, `decisao` (`null` ou {`gravidade_final`, `origem`, `acoes`, `aviso`}) | um anel em memória guarda os eventos deste período de execução com o texto do invasor. Depois de um reinício os eventos antigos vêm do diário, que não guarda esse texto: `hostil` vem vazio e `do_diario` vem `true` |
| `acoes` | até 300 registros do diário, do mais novo para o mais velho: `seq`, `ts`, `registro`, `tipo`, `titulo`, `alvo`, `id`, `motivo`, `origem`, `evento` | `amb.diario.ultimos` |
| `valendo` | ações em vigor: `id`, `tipo`, `titulo`, `alvo`, `desde`, `expira_em`, `evento` | `executor.ativas()` |
| `fatos` | por tipo de fato de natureza `estado`: {`quando`, `total`, `itens`: [{`chave`, `dados`, `hostis`}]}. `itens` é cortado (400 processos, 300 escutas, 300 conexões, 200 nos demais); `total` diz quantos havia. Em `ollama.variaveis` só os nomes vão, sem os valores | o retrato do laço |
| `erros_de_coleta` | tipo → motivo | o retrato |
| `series` | contagens por minuto das últimas 24 h: `passo_s` (60), `fim`, `dados` (nome → lista de inteiros, todas do mesmo tamanho, até 1440). Nomes: `ssh_falhas`, `ssh_entradas`, `eventos`, `eventos_graves`, `acoes`, `bloqueios`, `web_erros`, `perguntas_cerebro` | contadores em memória, somados a cada ciclo a partir dos fatos de natureza `evento` e dos diários |
| `checklist` | `quando`, `resumo` (por veredito), `resultados`: [{`id`, `veredito`, `gravidade`, `encontrado`, `esperado`, `detalhe`}] | `checklist.json` |
| `base` | `aprovada_em`, `contagem` (tipo → itens na base), `diferencas` (`null` ou {`total`, `por_tipo`}) | a linha de base aprovada e o retrato |
| `noturna` | `quando`, `erros` | `noturna.json` |
| `config`, `config_sha` | o config em vigor (não contém segredo: tokens ficam em arquivos à parte) e o SHA-256 de `modelos.canonico` dele | `amb.cfg` |
| `pendencias` | pedidos à espera de confirmação: `tipo` (o comando), `id_pedido`, `criada_em`, `expira_em`, `mudancas` (linhas curtas que descrevem o pedido). Nunca traz o código | memória do vigia |
| `ia` (1.2, opcional) | `servicos` [{`servico`, `titulo`, `proto`, `porta`, `endereco`, `alcance`, `publico`, `aceito`}] (toda escuta de serviço de IA, pública ou não; `servico` é um nome de `ia.NOMES_DE_SERVICOS`, `proto` é `tcp` ou `udp`, `porta` de 1 a 65535, `alcance` é `loopback`, `privada`, `publica` ou `todas`), `clientes` [{`exe`, `unidade`, `uid`, `conexoes`, `aceito`}] (quem fala com o Ollama local; `conexoes` 1 ou mais), `modelos` [{`nome`, `tamanho`, `carregado`}], `agentes` [{`caminho`, `classe`, `motivos`}] (só arquivos de agente com algum motivo: `texto_invisivel`, `endereco_de_api_trocado`, `comando_de_rede`, `pula_confirmacoes`), `agentes_total`, `chaves` [{`caminho`, `familias`, `exposta_na_web`, `legivel_por_outros`}] (`familias` só com nomes de fornecedor de `ia.FAMILIAS_DE_CHAVE`), `iscas` (iscas de IA em `iscas.arquivos`), `quando`. Cada lista até 50. Só nomes fixos, caminhos e números: nunca linha de comando, conteúdo de arquivo nem valor de chave. Instantâneo antigo sem o bloco continua válido | fatos `escuta`, `processo` (só para reconhecer o serviço), `cliente_ia`, `ollama_modelo`, `arquivo_agente`, `chave_ia`, com `ia.servico_de`, `ia.servico_aceito`, `ia.cliente_aceito` e `ia.e_isca_de_ia`; tipo não coletado vira lista vazia |

`saida/config.json` é uma cópia de `{"config": …, "config_sha": …}`, publicada na partida do vigia, para o painel saber a porta antes do primeiro instantâneo.

## 5. Pedidos do painel ao vigia

Um arquivo por pedido em `pedidos/<id>.json`, com `id` de 32 hexadecimais sorteado pelo painel:

```json
{"id": "9f…32 hex", "comando": "desbloquear", "argumentos": {"ip": "203.0.113.9"}, "quando": "2026-12-11T12:00:00Z"}
```

| Grupo | Comandos | O que o vigia faz |
|---|---|---|
| Com confirmação (`COMANDOS_COM_CONFIRMACAO`) | `config_aplicar`, `aprovar_base`, `parar`, `modo`, `soltar_tudo`, `isolar`, `desbloquear`, `desfazer` | guarda como pendência e só aplica depois de confirmado por outro canal |
| Diretos | `retomar`, `encerrar`, `testar_alerta`, `propor_base`, `rodar_checklist`, `cancelar_pendencia` | atende no ciclo |
| Internos (a tela não pede; só o servidor do painel) | `aviso_painel` (`{"tipo": "entrada" \| "trava"}`), `explicar` (seção 7) | avisa o dono; agenda a explicação |

Ficam de fora, só pela linha de comando: `ensaio`, `registrar_avaliacao`, a senha do painel e o token do Telegram.

Argumentos: `modo` `{"modo": "observar"|"proteger"}`; `desbloquear` `{"ip"}`; `isolar` `{"minutos": 1..60}`; `desfazer` e `encerrar` `{"id": "ac-…"}`; `config_aplicar` `{"config": {…config inteiro…}, "base_sha": "…"}`; os demais, `{}`.

### Como o vigia lê a fila

Ele é root lendo uma pasta de outra conta. Tudo por descritor da pasta `pedidos/` (aberta com `O_DIRECTORY | O_NOFOLLOW`):

1. Lista os nomes. Nome fora de `[0-9a-f]{32}\.json`: tenta apagar (`unlink`; se for pasta, `rmdir`; se não der, ignora).
2. Abre com `O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK` e confere **no descritor** (`fstat`): arquivo regular, um só vínculo, dono igual à conta do painel, até 300 KiB.
3. Lê no máximo 300 KiB + 1 byte, apaga o arquivo e só então interpreta: JSON estrito, chaves exatas, `comando` na lista, `id` igual ao nome.
4. Pedido com `quando` de mais de 2 minutos atrás, ou no futuro, é descartado.
5. No máximo 20 pedidos por ciclo e 240 por hora. Passou disso: apaga sem atender e registra uma vez por hora no diário (registro `painel`). Para uma fila enchida de propósito não gastar a memória do vigia, ele vê no máximo 2.048 nomes e abre no máximo 64 arquivos por ciclo; o resto é apagado sem ler.
6. Ao ligar (partida com `painel.ligado`), o vigia esvazia a fila antes de começar.
7. A origem gravada no diário é `painel`. Os comandos novos só são aceitos com essa origem; `confirmar` e `cancelar` só do Telegram e da linha de comando.

### Resposta

Em `saida/respostas/<id>.json`:

```json
{"id": "9f…", "comando": "desbloquear", "quando": "…Z", "estado": "aguardando_confirmacao", "texto": "Pedido guardado. Confirme pelo Telegram ou rode: sudo guardiao painel-confirmar"}
```

`estado`: `atendido`, `recusado`, `aguardando_confirmacao` ou `expirado`. Quando a pendência é confirmada, cancelada ou vence, o vigia regrava a resposta do mesmo `id`. Ele guarda até 200 respostas, por até 1 hora.

### Confirmação por outro canal

1. Chega um pedido com confirmação. O vigia valida tudo o que dá para validar sem aplicar (para `config_aplicar`: `base_sha` igual ao do config em vigor, `config.validar` aceita, nenhuma chave de `SOMENTE_CLI` mudou). Se não passa: `recusado`.
2. **Uma pendência por vez.** Se já há uma aberta, o pedido novo é `recusado` ("já há um pedido aguardando confirmação"). A aprovação da linha de base vale só para a proposta que estava no disco na hora do pedido: se a proposta for trocada antes da confirmação, nada é aprovado; e com uma aprovação aguardando, `propor_base` é recusado. A pendência some por confirmação, por cancelamento (`/cancelar` no Telegram, `cancelar_pendencia` pelo painel, ou a linha de comando) ou por prazo (10 minutos).
3. O vigia sorteia um código de 6 dígitos, novo a cada pendência, guarda em memória e responde `aguardando_confirmacao`.
4. Se o Telegram está configurado, manda ao dono: o que foi pedido, em linhas curtas (para o config: cada caminho com o valor de antes e o de depois; em lista, **cada item que entra e cada item que sai**, nunca um resumo do tipo "12 itens", e em rede o tamanho dela, como "/8: 16 milhões de endereços"; para a linha de base: a contagem por tipo e as diferenças), e a frase `/confirmar 123456`. O código só viaja pelo Telegram. Mudança que não cabe inteira na mensagem é recusada pelo painel ("mude pela linha de comando").
5. Sem Telegram, ou se o dono preferir: `sudo guardiao painel-confirmar` mostra a pendência no terminal e pergunta "Aplicar? [s/N]".
6. `/confirmar` com o código certo, vindo do dono, aplica. Código errado não aplica e conta: três erros cancelam a pendência.
7. O resultado vai para a resposta do pedido, para o diário e para o Telegram.
8. Tetos contra incômodo: no máximo 6 pendências criadas por hora e um `testar_alerta` do painel a cada 10 minutos. Passou disso, o pedido é `recusado`.

### Aplicar o config

Guarda `config.json.antes-<data>` (as 10 últimas), grava o config novo (atômico, 0600), registra no diário (registro `config`, com a lista de caminhos alterados) e **recarrega dentro do mesmo processo**: o laço termina o ciclo e devolve o código `RECARREGAR`; o comando `vigiar` lê o config de novo, monta outro ambiente e outro laço, e segue. O systemd não reinicia nada, então mudar o config várias vezes não esbarra no limite de partidas da unidade. Se o config recém-gravado não carregar, o vigia devolve a cópia anterior, segue com ela e avisa. No máximo uma aplicação a cada 2 minutos.

Registros novos do diário: `config` e `painel` (entradas no painel, travas, pendências criadas, confirmadas, canceladas e vencidas, pedidos descartados por excesso). Entram em `modelos.REGISTROS` e em `schemas/diario.schema.json`.

## 6. O processo do painel

Entrada: `python3 -E -s -B -m guardiao.painel --troca /run/guardiao-painel --senha /var/lib/guardiao-painel/senha.json`. Com `--demonstracao` roda com dados de mentira (testes, capturas de tela e apresentação): escuta em `127.0.0.1:8788`, mostra uma faixa "DEMONSTRAÇÃO", aceita a senha `demonstracao`, não lê `senha.json` e não grava pedido nenhum.

| Módulo | Papel |
|---|---|
| `contrato.py` | constantes, lista de comandos, conferidor do instantâneo |
| `troca.py` | lado do vigia: conferir as pastas, publicar, ler a fila, responder. Lado do painel: `FonteReal` |
| `instantaneo.py`, `series.py` | lado do vigia: montar o instantâneo e as séries por minuto |
| `pendencias.py` | lado do vigia: a pendência de confirmação e o código |
| `autenticacao.py` | senha (scrypt), sessões, anti-CSRF, atraso crescente nas tentativas |
| `vitais.py` | sinais vitais do servidor a cada segundo, lidos de `/proc` |
| `api.py` | as rotas, como funções puras: recebem o pedido já interpretado e devolvem a resposta |
| `servidor.py` | o servidor HTTP, as threads e o relógio. É o único módulo do painel que importa `http`, `socket`, `time` e `secrets` |
| `conversa.py` | a conversa: entender a pergunta e responder com os dados |
| `formulario.py` | a descrição dos formulários de configuração (rótulos e ajuda em `dados/formulario.json`) e a conferência das mudanças |
| `demonstracao.py` | `FonteDemonstracao`: dados de mentira que mudam com o tempo |
| `estatico/` | a tela: `index.html`, `painel.css`, `js/*.js` |

### A fonte dos dados

`api.py` e `servidor.py` falam com o vigia por um objeto "fonte", com quatro métodos. `troca.FonteReal(pasta_troca, relogio, sorteio)` lê e grava as pastas de verdade; `demonstracao.FonteDemonstracao(relogio, sorteio)` inventa tudo.

| Método | Devolve |
|---|---|
| `instantaneo()` | `(dict, idade_s)` do último instantâneo que conferiu, ou `(None, None)` |
| `config()` | `{"config": …, "config_sha": …}` ou `None` |
| `deixar(comando, argumentos)` | o `id` do pedido gravado (levanta `ErroDeTroca` se não gravou) |
| `respostas(ids)` | as respostas que já existem para esses `ids` |

### Sinais vitais (de segundo em segundo)

O painel lê `/proc` a cada segundo e guarda 15 minutos em memória (900 pontos), mais 24 horas resumidas por minuto. Um ponto:

```json
{"seq": 5021, "t": 1797000011, "cpu": 12.5, "nucleos": [10.0, 15.0],
 "mem": {"total_kb": 8000000, "usada_kb": 3100000, "disponivel_kb": 4900000, "swap_usada_kb": 0},
 "carga": [0.42, 0.38, 0.35], "tarefas": 412,
 "rede": {"rx_bps": 18200, "tx_bps": 91000}, "disco": {"leitura_bps": 0, "escrita_bps": 40960},
 "tcp": {"estabelecidas": 41, "entrando_s": 3.0, "saindo_s": 1.0, "falhas_s": 0.0, "resets_s": 0.0}}
```

Fontes: `/proc/stat`, `/proc/meminfo`, `/proc/loadavg` (carga e o total de tarefas), `/proc/net/dev` (sem `lo`), `/proc/diskstats` (discos inteiros), `/proc/net/snmp` (linha `Tcp:`). A quantidade de processos mostrada na tela vem do instantâneo (`fatos.processo.total`), porque a conta do painel pode não enxergar os processos dos outros. Arquivo de `/proc` que faltar vira `null` no campo, sem derrubar o resto.

Os dados do Guardião chegam no ritmo real dele: 10 segundos para portas, processos e registros; 1 minuto para sessões, contas e agendamentos; 15 minutos para o resto. A tela mostra sempre "atualizado há N s", conta de segundo em segundo os prazos que estão correndo (bloqueios, congelamentos, confirmações) e mostra uma faixa "sem sinal do Guardião" quando o instantâneo tem mais de 30 segundos.

### Rotas

Todas respondem JSON, com `Cache-Control: no-store`. `GET` exige sessão. `POST` exige sessão e o cabeçalho `X-Guardiao-CSRF`. Os formatos estão na seção 12.

| Rota | O que faz |
|---|---|
| `GET /` e `GET /estatico/…` | a tela (arquivos fixos, lista fechada de extensões, sem sair da pasta) |
| `GET /api/sessao` | o estado da sessão (não exige sessão) |
| `POST /api/entrar` `{senha}` | abre a sessão (não exige CSRF; exige `Origin`) |
| `POST /api/sair` | fecha a sessão |
| `POST /api/presente` | o dono mexeu na tela: renova o prazo de inatividade |
| `GET /api/pulso?seq=N` | chamada a cada segundo: sinais vitais novos, idade do instantâneo, respostas de pedidos |
| `GET /api/instantaneo` | o instantâneo inteiro; `ETag` com a sequência, `304` se não mudou; compactado com gzip |
| `GET /api/vitais?janela=15min\|24h` | o histórico dos sinais vitais |
| `GET /api/catalogo` | títulos e textos dos detectores, das verificações (com os passos de correção), das ações e dos tipos de fato; a descrição dos formulários; as sugestões da conversa |
| `POST /api/comando` `{comando, argumentos}` | deixa um pedido; devolve `{id}`. A resposta chega pelo `pulso` |
| `POST /api/config/conferir` `{mudancas}` | valida sem gravar |
| `POST /api/config/aplicar` `{mudancas, base_sha}` | deixa o pedido `config_aplicar` |
| `POST /api/conversa` `{mensagem}` | a resposta da conversa, na hora |
| `GET /api/conversa/ID` | a explicação da IA, quando ficar pronta |

### Segurança do servidor HTTP

- Cabeçalhos em toda resposta: `Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; font-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY`, `Cross-Origin-Opener-Policy: same-origin`.
- `Host` tem de ser `127.0.0.1:porta`, `localhost:porta` ou um nome de `painel.nomes` (para quem usa proxy). Outro valor: 421. Isso barra o ataque de troca de DNS (rebinding).
- `POST` sem `Origin`, ou com `Origin` que não casa com o `Host`: 403.
- Só `GET` e `POST`; o resto, 405. `POST` sem `Content-Length`: 411. `Transfer-Encoding`: 400. Corpo acima de 300 KiB: 413. Linha de pedido e cabeçalhos acima de 16 KiB: 431.
- Caminho: só `/`, `/estatico/<nome>` e `/api/…`. Em `/estatico/` o nome tem de casar com `[a-z0-9_./-]+` sem `..`, sem barra invertida e sem `%`; o arquivo resolvido tem de estar dentro de `estatico/`. Sem listagem de pasta.
- Cada conexão atende um pedido e fecha (`Connection: close`). Tempo de 15 segundos sem receber nada, e um prazo **total** por pedido: 10 segundos para a linha e os cabeçalhos, 10 segundos para o corpo (quem manda um byte de cada vez não segura a vaga por muito tempo). No máximo 32 conexões ao mesmo tempo; a 33ª recebe 503. Risco que fica: um programa dentro do próprio servidor pode ocupar as 32 vagas e renovar a cada prazo, deixando o painel sem responder enquanto insistir. Isso não afeta o vigia, que é outro processo, nem o Telegram.
- Senha: `hashlib.scrypt` (n=2^15, r=8, p=1, sal de 16 bytes), comparação em tempo constante, mínimo de 12 caracteres. Arquivo `senha.json`: `{"versao": 1, "algoritmo": "scrypt", "n": 32768, "r": 8, "p": 1, "sal": "hex", "resumo": "hex"}`.
- Tentativas de entrada: depois de cada senha errada o painel só aceita outra tentativa passado um intervalo que dobra (1, 2, 4, 8, 16 e no máximo 30 segundos). Tentativa feita antes da hora recebe 423 com `espere_s` e não é avaliada. A contagem zera com uma entrada certa ou depois de 15 minutos sem erro. É uma contagem só, porque atrás do túnel todo mundo é `127.0.0.1`, e uma senha é avaliada de cada vez (pedidos simultâneos não furam a espera). Na quinta errada seguida o painel deixa um `aviso_painel` do tipo `trava`; em cada entrada certa, um do tipo `entrada`. O vigia manda ao Telegram no máximo um aviso de cada tipo por minuto.
- Sessão: cookie `guardiao_sessao` de 256 bits, `HttpOnly`, `SameSite=Strict`, `Path=/`, e `Secure` quando `painel.https` é `true`. Vale `painel.sessao_min` minutos sem o dono mexer (30) e no máximo 12 horas. As chamadas automáticas (`pulso`, `instantaneo`, `vitais`, `GET /api/conversa/ID`) não renovam o prazo; as outras renovam. Até 5 sessões ao mesmo tempo. Sessões só em memória. Se `senha.json` mudar, todas as sessões caem.
- No máximo 20 pedidos por segundo por sessão (429).
- Erros nunca mostram traceback nem caminho. O registro do servidor traz só método, rota e código.

Unidade `guardiao-painel.service`: `User=guardiao-painel`, sem capacidades (`CapabilityBoundingSet=` vazio), `NoNewPrivileges`, `ProtectSystem=strict`, `ProtectHome`, `PrivateTmp`, `PrivateDevices`, `ReadWritePaths=/run/guardiao-painel/pedidos`, `RestrictAddressFamilies=AF_INET AF_UNIX`, `IPAddressDeny=any`, `IPAddressAllow=localhost`, `SystemCallFilter=@system-service`, `MemoryMax=150M`, `CPUQuota=20%`, `TasksMax=64`, `Requires=guardiao-painel-pastas.service`, `After=guardiao-painel-pastas.service guardiao.service`. **Sem** `ProcSubset=pid`, **sem** `ProtectProc=invisible` e **sem** `PrivateNetwork`: os sinais vitais precisam de `/proc/stat`, `/proc/meminfo`, `/proc/net/dev` e companhia.

## 7. A conversa

A conversa responde com os dados do instantâneo e dos sinais vitais. O caminho de uma mensagem (até 500 caracteres):

1. **Comandos exatos**, com a mesma gramática do Telegram (`/status`, `/desbloquear IP`, `/isolar MIN`, `/liberar ID`…).
2. **Catálogo de intenções** (`guardiao/painel/dados/conversa.json`): cada intenção tem exemplos de frases e palavras-chave. A escolha é por pontuação de palavras em comum, sem acento e sem maiúsculas. É código, não IA.
3. **Dúvida**: quando duas ou três intenções empatam, a resposta é "Você quis dizer:" com as opções clicáveis. Quando nada casa, "Não entendi" com sugestões. A conversa não inventa resposta fora do catálogo.
4. **A resposta** é montada por código: `{intencao, titulo, linhas, tabela, acao_proposta, opcoes, sugestoes}` (formato na seção 12). Chega na hora.
5. **Explicação da IA** (opcional, `painel.conversa.explicar`): o painel deixa o pedido `explicar` com a pergunta do dono e as linhas da resposta, **sem os campos hostis**. O vigia confere o tamanho (até 4 KiB), procura sinais de injeção (`higiene.parece_injecao`; se achar, não explica), põe o texto entre marcadores e pede ao Ollama um texto de até 600 caracteres. Isso só roda quando a fila de perguntas de segurança está vazia, com prazo de 45 segundos e orçamento próprio (`painel.conversa.orcamento_hora`, 30). Uma pergunta de segurança que chegue no meio de uma explicação espera ela terminar (até 45 segundos); a regra fixa já agiu antes, como sempre. A explicação chega depois (de 5 a 60 segundos em servidor sem placa de vídeo), pode vir em mais de uma linha (a tela respeita as quebras) e aparece **abaixo** das linhas da resposta, com o rótulo "Explicação da IA local (pode conter erro)".

Sem IA (Ollama parado, modelo não disponível ou orçamento gasto) a conversa funciona igual, sem o passo 5.

`acao_proposta` é `{comando, argumentos, texto}`. A tela mostra o texto e um botão "Pedir", que segue o caminho normal de `POST /api/comando`, com a confirmação por outro canal quando for o caso.

Intenções obrigatórias (cada uma com pelo menos seis frases de exemplo):

| Grupo | Intenções |
|---|---|
| Estado | está tudo bem?; em que modo está?; o que falta para proteger?; o Guardião está funcionando?; a IA está funcionando? |
| Acontecimentos | o que aconteceu hoje?; alguém tentou invadir?; eventos graves; último evento; o que o Guardião fez (ou faria)? |
| Bloqueios | quais IPs estão bloqueados?; por que o IP X foi bloqueado?; desbloquear o IP X; o que está em vigor? |
| Rede | quais portas estão abertas?; portas que aceitam conexão de fora; conexões de saída; o firewall está ativo? |
| Acessos | quem entrou no servidor?; tentativas de login com falha; sessões abertas; chaves SSH; usuários do servidor |
| Processos | processos suspeitos; o que está congelado?; por que o servidor está lento? (sinais vitais e os processos que mais usam processador) |
| Persistência | agendamentos; o que mudou em relação à linha de base? |
| Sites e serviços | o site está no ar? (serviços e portas 80 e 443); contêineres; bancos de dados; certificados |
| Manutenção | tem atualização pendente?; o backup rodou?; disco cheio?; o que eu preciso corrigir? (checklist); como corrigir a verificação X? |
| Ações | parar; retomar; mudar o modo; soltar tudo; isolar por N minutos; testar o alerta; rodar o checklist; propor e aprovar a linha de base |
| Ajuda | o que você sabe fazer?; o que é linha de base, modo observar, modo proteger, disjuntor, quarentena, ensaio |
| IA no servidor (1.2) | tem alguma IA exposta?; quem está usando o Ollama?; tem chave de IA vazada? (responde com os números do bloco `ia` e manda para o quadro "IA no servidor" da tela Ao vivo) |

## 8. A tela

Uma página só, com rotas por `#`. Em português. Tema escuro de sala de controle, com tema claro à escolha. Funciona em celular. O sistema visual está na seção 13.

| Tela | Conteúdo |
|---|---|
| Entrar | senha; aviso quando a senha ainda não foi definida |
| Visão geral | modo e o que falta para proteger; sinais vitais ao vivo (processador, memória, rede, disco, conexões) com gráficos; eventos das últimas 24 h por gravidade; ações em vigor com contagem regressiva; linha do tempo ao vivo de eventos e ações |
| Ao vivo | um quadro por ponto de monitoramento: portas em escuta, conexões de saída, processos, sessões e entradas, contas e chaves, agendamentos, arquivos críticos e uploads, firewall e bloqueios, Docker, bancos, certificados e backup, atualizações, ferramentas (auditd, CrowdSec, fail2ban, Lynis, YARA-X, wp-cli), Ollama |
| Eventos | lista com filtro por gravidade, detector e texto; detalhe com o texto do invasor rotulado |
| Ações | diário das ações; desfazer, desbloquear, soltar tudo, isolar |
| Checklist | as 106 verificações por categoria, com o passo a passo de correção; rodar de novo |
| Linha de base | o que é normal neste servidor; diferenças; criar proposta e aprovar |
| Configurações | formulários por assunto, com ajuda em cada campo; conferir, ver o antes e depois, pedir a aplicação |
| Sistema | saúde do próprio Guardião, IA local, ferramentas, versão |
| Conversa | botão flutuante no canto inferior direito, em todas as telas; abre um painel de conversa |

Quadro "IA no servidor" (1.2), na tela Ao vivo: lê o bloco `ia` do instantâneo e tem quatro partes. Serviços de IA em escuta, com a etiqueta "de fora" em laranja (`--grave`) quando o serviço é público e não foi aceito em `ia.servicos_publicos_aceitos`, "aceito" quando foi, e "local" quando só escuta no próprio servidor. Quem está usando a IA local, com "desconhecido" para o programa que não é aceito. Modelos instalados. Alertas de arquivos: chaves de IA expostas na web ou legíveis por outras contas e arquivos de agente com problema, com os motivos em palavras ("texto invisível", "endereço de API trocado", "comando de rede", "pula confirmações"). A linha de resumo diz "Nenhum serviço de IA exposto." quando não há nada de fora, e cada parte vazia tem a sua frase. Instantâneo sem o bloco mostra "Ainda não coletado".

Barra superior: selo do modo, "ciclo há N s", estado da ligação com o servidor, a pendência de confirmação (com contagem regressiva e "Cancelar pedido") e o botão de emergência "Soltar tudo".

Todo pedido com confirmação mostra, na hora, o aviso: "Pedido guardado. Para aplicar, responda ao Guardião no Telegram com o código que ele acabou de mandar. Sem Telegram: rode `sudo guardiao painel-confirmar` no servidor."

## 9. Instalação e acesso

- O instalador pergunta "Instalar o painel no navegador?". Se sim: cria a conta `guardiao-painel` (sem login, sem home), a montagem `/run/guardiao-painel` e o serviço que cria as pastas dela, a pasta `/var/lib/guardiao-painel`, a unidade `guardiao-painel.service`, acrescenta `/run/guardiao-painel` ao `ReadWritePaths` do vigia (e a ordem de partida, por um drop-in) e liga `painel.ligado`.
- O dono define a senha: `sudo guardiao painel-senha`.
- **Acesso por túnel SSH, sem abrir porta nenhuma** (recomendado). O instalador oferece, em pergunta à parte e com "não" de fábrica, criar uma conta só para o túnel (`painel-tunel`): sem senha, sem terminal, com chave própria, e com uma regra do SSH que só deixa essa conta encaminhar para `127.0.0.1:8787` (arquivo `/etc/ssh/sshd_config.d/60-guardiao-painel.conf` com `Match User painel-tunel`, conferido com `sshd -t` antes de recarregar). Quem roubar essa chave chega só à tela de senha do painel. O guia `docs/painel-acesso.md` traz o passo a passo para Windows: copiar a chave, o arquivo `abrir-painel.bat` (faz o túnel e abre `http://localhost:8787`), deixar a janela aberta, e o que fazer se a porta 8787 do computador estiver ocupada.
- Quem preferir endereço próprio com HTTPS usa o proxy que já tem; o guia traz o trecho de nginx e o aviso de pôr `painel.https` e `painel.nomes`.
- A conta nova, a chave nova e a mudança no SSH aparecem para o próprio Guardião como novidades. Em servidor que já tem linha de base aprovada, o dono propõe e aprova a linha de base de novo depois de instalar o painel.

Seção nova do config:

```json
"painel": {
  "ligado": false, "porta": 8787, "conta": "guardiao-painel",
  "pasta_troca": "/run/guardiao-painel", "arquivo_senha": "/var/lib/guardiao-painel/senha.json",
  "sessao_min": 30, "https": false, "nomes": [],
  "conversa": {"ligada": true, "explicar": true, "orcamento_hora": 30}
}
```

`SOMENTE_CLI` (o painel nunca muda): `dados.pasta`, `telegram.id_dono`, `telegram.arquivo_token`, `backup.arquivo_senha`, `batimento.arquivo_url`, `ollama.url`, `ollama.uid`, `ollama.uids_extras`, `painel.ligado`, `painel.porta`, `painel.conta`, `painel.pasta_troca`, `painel.arquivo_senha`. O `telegram.id_dono` está na lista porque é para ele que vão os códigos de confirmação. `painel.https` e `painel.nomes` mudam pelo painel (com confirmação) ou editando o arquivo de config. `painel.nomes` usa uma forma nova do validador, `host` (rótulos de DNS, sem porta, até 253 caracteres).

## 10. O que fica de fora desta versão

- Segundo fator por aplicativo (TOTP) na entrada do painel.
- Vários usuários com permissões diferentes.
- Token do Telegram, senha do painel, ensaio do firewall e avaliação do modelo pelo navegador (continuam na linha de comando, de propósito).
- Histórico de mais de 24 horas nos gráficos.
- Conversa com IA de fora do servidor, e resposta livre da IA fora do catálogo.

## 11. Riscos que o painel acrescenta

1. Mais um programa escutando no servidor, ainda que só em loopback e sem poderes.
2. Quem souber a senha do painel, ou invadir o processo do painel, **vê** tudo o que o painel mostra: o config (sem segredos), as portas, os processos com a linha de comando, os agendamentos, os eventos. O mascaramento de senhas em linhas de comando é por padrões conhecidos e pode deixar passar algo.
2a. Essa pessoa também consegue encher a pasta de troca (24 MB). O painel para de receber dados novos; o vigia segue vigiando e registra no diário.
3. Essa mesma pessoa **pode pedir** sem confirmação: retomar, encerrar um processo que o Guardião já congelou, testar o alerta, rodar o checklist, propor (sem aprovar) uma linha de base, e pedir explicações à IA até o orçamento acabar. Não pode, sem o Telegram do dono ou o terminal de root: mudar configuração, aprovar linha de base, parar, mudar o modo, soltar, isolar, desbloquear nem desfazer.
4. Uma conta qualquer do servidor, ou um site com falha, pode errar a senha de propósito e manter o atraso da entrada em 30 segundos. O dono demora mais para entrar, e é avisado pelo Telegram. O Guardião segue protegendo.
5. A explicação da IA local pode estar errada, e um nome de arquivo ou de usuário escolhido por um invasor pode tentar enganá-la. Ela nunca decide nada e aparece sempre abaixo dos dados.
6. O dono precisa confirmar pelo Telegram (ou pelo terminal) cada ação que afrouxa a proteção. É um passo a mais, de propósito.

## 12. Formatos das rotas

Toda resposta é um objeto JSON. Erro: o código HTTP e `{"erro": "codigo", "mensagem": "texto para o dono"}`.

| HTTP | `erro` | Quando |
|---|---|---|
| 400 | `pedido_invalido` | corpo que não é o JSON esperado, argumento fora da forma, `Transfer-Encoding` |
| 401 | `sem_sessao` | rota que exige sessão, sem sessão válida |
| 401 | `senha_errada` | entrada com senha errada; traz `espere_s` |
| 403 | `csrf` | `POST` sem o cabeçalho `X-Guardiao-CSRF` certo |
| 403 | `origem` | `POST` sem `Origin`, ou com `Origin` diferente do `Host` |
| 403 | `comando_interno` | comando que a tela não pode pedir |
| 404 | `nao_encontrado` | rota ou arquivo que não existe |
| 405 | `metodo` | método errado para a rota |
| 409 | `config_mudou` | `base_sha` diferente do config em vigor |
| 411 | `sem_tamanho` | `POST` sem `Content-Length` |
| 413 | `grande_demais` | corpo acima de 300 KiB |
| 421 | `host` | cabeçalho `Host` fora da lista |
| 423 | `entrada_travada` | tentativa antes da hora; traz `espere_s` |
| 408 | `devagar` | o pedido passou do prazo total (cabeçalhos ou corpo chegando devagar demais) |
| 429 | `devagar` | pedidos demais |
| 431 | `cabecalho_grande` | cabeçalhos acima de 16 KiB |
| 503 | `sem_instantaneo` | o vigia ainda não publicou nada |
| 503 | `senha_nao_definida` | ninguém rodou `guardiao painel-senha` |
| 503 | `cheio` | conexões demais |
| 500 | `erro_interno` | qualquer outra falha (sem detalhe) |

`GET /api/sessao`
```json
{"autenticado": true, "csrf": "…64 hex…", "versao": "1.2.0", "demonstracao": false, "senha_definida": true, "sessao_s": 1740}
```
Sem sessão: `autenticado` falso, `csrf` nulo, `versao` nula (a versão só aparece para quem entrou) e `sessao_s` zero.

`POST /api/entrar` `{"senha": "…"}` → `{"autenticado": true, "csrf": "…"}` e o cookie. `POST /api/sair` → `{"autenticado": false}`. `POST /api/presente` → `{"sessao_s": 1800}`.

`GET /api/pulso?seq=N`
```json
{"agora": "2026-12-11T12:00:11Z", "seq": 5021, "vitais": [{"seq": 5021, "t": 1797000011, "cpu": 12.5}],
 "instantaneo": {"sequencia": 4821, "gerado_em": "2026-12-11T12:00:10Z", "idade_s": 1.2},
 "respostas": [{"id": "…", "comando": "desbloquear", "quando": "…", "estado": "atendido", "texto": "…"}],
 "sessao_s": 1740}
```
`vitais` traz os pontos com `seq` maior que N, no máximo 60 (com `seq=0`, só o último). `instantaneo` é nulo enquanto o vigia não publicou. `respostas` traz as respostas dos pedidos desta sessão; uma resposta é repetida a cada pulso enquanto estiver `aguardando_confirmacao` e entregue uma última vez quando mudar de estado.

`GET /api/vitais?janela=15min` → `{"janela": "15min", "passo_s": 1, "pontos": [ponto, …]}`. Com `janela=24h`, `passo_s` é 60 e cada ponto é a média do minuto.

`GET /api/instantaneo` → o instantâneo, como na seção 4.

`GET /api/catalogo`
```json
{"versao": "1.2.0",
 "detectores": {"DAC-01": {"titulo": "…", "grupo": "DAC", "gravidade": "media", "resposta": "…"}},
 "grupos_de_detectores": {"DAC": "…"},
 "verificacoes": {"SSH-01": {"titulo": "…", "categoria": "SSH", "gravidade": "alta", "motivo": "…", "passos": ["…"], "aviso": "…"}},
 "categorias": {"SSH": "…"},
 "acoes": {"bloquear_ip": {"titulo": "…", "classe": "conter", "reversivel": true, "desfaz": "…"}},
 "fatos": {"escuta": {"descricao": "…", "natureza": "estado", "cadencia": "rapida", "campos": {"porta": "…"}}},
 "cadencias": {"rapida": "a cada 10 s"},
 "comandos": {"desbloquear": {"titulo": "Desbloquear um IP", "confirmacao": true, "argumentos": {"ip": "ip"}}},
 "formulario": {"secoes": [{"id": "ssh", "titulo": "SSH", "descricao": "…", "campos": [
     {"caminho": "ssh.limiar_falhas", "rotulo": "Falhas que contam como força bruta", "ajuda": "…", "tipo": "int",
      "minimo": 3, "maximo": 30, "opcoes": null, "item": null, "somente_cli": false}]}]},
 "conversa": {"ligada": true, "sugestoes": ["Está tudo bem?", "O que aconteceu hoje?"]}}
```
`tipo` de campo do formulário: `int`, `bool`, `enum` (com `opcoes`), `texto`, `lista` (com `item`: a descrição de um item) e `lista_objeto` (com `item`: `{chave: descrição}`). O valor atual de cada campo vem de `instantaneo.config`.

`POST /api/comando` `{"comando": "desbloquear", "argumentos": {"ip": "203.0.113.9"}}` → `{"id": "…32 hex…"}`.

`POST /api/config/conferir` `{"mudancas": {"ssh.limiar_falhas": 10}}`
```json
{"ok": true, "problemas": [], "base_sha": "…",
 "diferencas": [{"caminho": "ssh.limiar_falhas", "rotulo": "Falhas que contam como força bruta", "antes": 8, "depois": 10}]}
```
`mudancas` é caminho → valor novo inteiro (uma lista vai inteira). `POST /api/config/aplicar` `{"mudancas": {…}, "base_sha": "…"}` → `{"id": "…"}`.

`POST /api/conversa` `{"mensagem": "quais portas estão abertas?"}`
```json
{"id": "…32 hex…",
 "resposta": {"intencao": "portas_abertas", "titulo": "Portas em escuta", "linhas": ["Há 4 portas em escuta; 2 aceitam conexão de fora."],
              "tabela": {"colunas": ["Porta", "Programa", "Alcance"], "linhas": [["22", "sshd", "todas"]], "colunas_hostis": []},
              "acao_proposta": null, "opcoes": [], "sugestoes": ["Quais portas são novas?", "O firewall está ativo?"]},
 "explicacao": {"estado": "pendente"}}
```
`opcoes` traz as frases de "Você quis dizer". `explicacao.estado`: `pendente`, `indisponivel` (IA fora do ar ou orçamento gasto) ou `desligada`. `GET /api/conversa/ID` → `{"estado": "pendente"|"pronta"|"falhou", "texto": "…"}`.

## 13. Sistema visual

Assunto: uma torre de vigia para o servidor. Quem usa: o dono, que não é técnico, no computador e no celular. Trabalho único da tela: dizer em um olhar se está tudo bem e, se não está, o que aconteceu e o que foi feito.

- **Cores.** Tema escuro de fábrica, azul-petróleo de noite, com um azul claro de facho de farol como acento. As cores de estado são separadas do acento. Tema claro com o mesmo cuidado. Tudo por variáveis CSS; nenhuma cor escrita fora do bloco de variáveis.

| Variável | Escuro | Claro | Uso |
|---|---|---|---|
| `--fundo` | `#0d1721` | `#f3f6f9` | fundo da página |
| `--quadro` | `#14212f` | `#ffffff` | cartões e barras |
| `--quadro-2` | `#1a2b3d` | `#eef2f6` | linhas alternadas, campos |
| `--linha` | `#27394d` | `#d5dee7` | bordas e grades |
| `--texto` | `#e7eef5` | `#13212f` | texto principal |
| `--texto-2` | `#9db0c3` | `#51657a` | rótulos e legendas |
| `--acento` | `#6fc3ff` | `#0b66c3` | marca, item ativo, botão principal, botão da conversa |
| `--ok` | `#4cc38a` | `#1a8a57` | tudo certo, passou |
| `--aviso` | `#f0b429` | `#a86e12` | atenção, gravidade média |
| `--grave` | `#ff8a4c` | `#c2410c` | gravidade alta |
| `--critico` | `#ff5468` | `#c61e3a` | gravidade crítica, falha |
| `--neutro` | `#8aa0b6` | `#6b7f93` | informação, gravidade baixa |

- **Letras.** Só fontes do sistema (nada baixado): interface em `"Segoe UI Variable", "Segoe UI", system-ui, -apple-system, Roboto, "Helvetica Neue", Arial, sans-serif`; números e dados técnicos em `ui-monospace, "Cascadia Mono", Consolas, "SF Mono", Menlo, monospace` com `font-variant-numeric: tabular-nums`. Escala: 12, 13, 14 (corpo), 16, 20, 28 px.
- **Estrutura.** Barra lateral com as telas (vira barra inferior no celular), barra superior fixa, conteúdo em grade de 12 colunas com espaço de 16 px. Cartões com borda de 1 px, canto de 10 px, sem sombra pesada.
- **Estado na forma.** Selo do modo (OBSERVAR, PROTEGER, CONTENÇÃO, PARADO) com cor e texto; faixa colorida na borda esquerda de cada evento conforme a gravidade; pastilhas para veredito do checklist; ponto pulsando no "ao vivo" (sem animação se o sistema pede movimento reduzido).
- **Gráficos** em `<canvas>`, desenhados à mão: linha com área preenchida, grade fraca, o último ponto destacado com o valor escrito; barras empilhadas por gravidade para as 24 horas; anel para o checklist. Texto dos gráficos nas cores das variáveis. Redesenho só quando chega dado novo.
- **Texto de fora.** Nos eventos, nos uploads suspeitos, na linha de comando aberta de um processo e na conversa, o texto que um invasor pode ter escolhido fica numa caixa própria, com fonte monoespaçada, fundo `--quadro-2`, borda tracejada e rótulo ("texto do invasor" nos eventos; "texto de fora (não confiável)" nos demais). Nas tabelas da tela Ao vivo, onde quase todo nome de programa é normal, ele aparece em linha, monoespaçado e com sublinhado tracejado, com a legenda "Texto tracejado vem do próprio programa e pode ter sido escolhido por um invasor." Nunca vira link, e quebra linha em qualquer ponto para não esticar a tela.
- **Veredito.** A Visão geral começa com uma frase grande que diz se está tudo bem: verde, amarela, laranja, vermelha ou cinza (sem sinal).
- **Celular.** A barra inferior mostra quatro telas e o botão "Mais", que abre as outras.
- **Conversa.** Botão redondo de 56 px no canto inferior direito, cor de acento, com rótulo acessível "Abrir conversa com o Guardião". Aberto: painel de 380 × 560 px ancorado no canto (tela cheia no celular), com cabeçalho, mensagens, sugestões clicáveis e campo de texto. Fecha com Esc e com o botão.
- **Palavras.** Português do Brasil, frases curtas, voz ativa. Botão diz o que faz ("Pedir o desbloqueio deste IP"). Erro diz o que houve e o que fazer.
- **Acessibilidade.** Foco visível em tudo o que é clicável, contraste de pelo menos 4,5:1 no texto, `aria-live="polite"` na linha do tempo e na conversa, tudo operável pelo teclado.
