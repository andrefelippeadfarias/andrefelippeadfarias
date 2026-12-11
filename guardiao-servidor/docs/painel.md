# Painel do Guardião (versão 1.1): desenho e contratos

O painel é a tela do Guardião no navegador. Mostra tudo o que ele vigia, com dados ao vivo, deixa o dono mudar as configurações por formulários e tem uma conversa flutuante com o Guardião.

Este documento é a fonte única para quem constrói o painel. O que está aqui manda; o módulo `guardiao/painel/contrato.py` traz as mesmas constantes e o conferidor do instantâneo, e o arquivo `tests/amostras/painel/instantaneo.exemplo.json` é o exemplo oficial.

## 1. O que o dono pediu

1. Todas as informações e dados visíveis no navegador.
2. Todas as configurações feitas pelo navegador, de forma visual.
3. Uma conversa flutuante com a IA que protege o sistema: um ícone que, clicado, abre a conversa.
4. Um painel completo, com todos os pontos de monitoramento, atualizado de segundo em segundo, com gráficos.

## 2. Regras que o painel não pode quebrar

O Guardião é um programa de segurança que roda como root. Um painel web malfeito seria a porta de entrada mais fácil do servidor. Por isso:

1. **O vigia continua sendo o único que decide e o único que grava.** O painel só lê o que o vigia publica e só deixa pedidos numa fila. Os pedidos são de uma lista fechada (`COMANDOS_DO_PAINEL`), e o vigia confere cada um como se viesse de um desconhecido.
2. **O painel é outro processo, sem poderes.** Roda com a conta `guardiao-painel`, sem capacidades, sem ler `/etc/guardiao` nem `/var/lib/guardiao`. Se o painel for invadido, o invasor ganha só o que o painel pode pedir.
3. **O painel só escuta em `127.0.0.1`.** O endereço é fixo no código, não é configurável. O acesso de fora é por túnel SSH (um atalho pronto para Windows) ou por um proxy com HTTPS que o dono já tenha. A unidade do systemd reforça com `IPAddressDeny=any` e `IPAddressAllow=localhost`.
4. **Entrar exige senha**, mesmo em loopback: um site do próprio servidor com falha (SSRF) alcança `127.0.0.1`. Não existe senha de fábrica.
5. **Texto do invasor nunca vira código.** Nome de processo, linha de comando, usuário tentado, URL e caminho chegam ao navegador como texto e são postos na tela só com `textContent`. A política de segurança de conteúdo (CSP) proíbe script e estilo embutidos. Um teste varre o JavaScript atrás de `innerHTML` e parentes.
6. **Mudança de configuração pede uma segunda confirmação pelo Telegram** (quando o Telegram está ligado). Quem roubar a sessão do painel não consegue, sozinho, pôr o próprio IP na lista de administradores.
7. **A IA da conversa não executa nada.** Ela ajuda a entender a pergunta e a explicar a resposta. Os dados vêm do Guardião, e toda ação pedida pela conversa aparece com um botão "Confirmar", igual às outras telas.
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
                    │   fala com o Ollama em 127.0.0.1:11434 (só a conversa)
                    └───────────────────────────────────────────┘
```

| Pasta ou arquivo | Dono e modo | Quem grava | Quem lê |
|---|---|---|---|
| `/run/guardiao-painel/` | `root:guardiao-painel` 0750 | instalador (tmpfiles.d) | os dois |
| `…/saida/` e tudo dentro | `root:guardiao-painel` 0750, arquivos 0640 | vigia | painel |
| `…/pedidos/` | `guardiao-painel:guardiao-painel` 0700 | painel | vigia (root) |
| `/var/lib/guardiao-painel/senha.json` | `root:guardiao-painel` 0640 | `guardiao painel-senha` | painel |

`/run` é memória (tmpfs): publicar o instantâneo a cada 10 segundos não gasta o disco. Depois de um reinício do servidor a pasta renasce vazia.

Arquivos gravados pelo vigia em `saida/`: escrita atômica (arquivo temporário e `os.replace`), modo 0640, grupo copiado da própria pasta (`st_gid` de `saida/`).

## 4. O instantâneo (`saida/instantaneo.json`)

Tudo o que o painel mostra do Guardião sai daqui. O vigia monta e grava no fim de cada ciclo. O conferidor é `contrato.conferir_instantaneo(d)`; o vigia só grava um instantâneo sem problemas e o painel recusa um que não confira.

Regras de texto: toda string passa por `higiene.limpar` (sem caracteres de controle nem invisíveis). Campo hostil passa antes por `higiene.mascarar_segredos` e é cortado em 400 caracteres. Tamanho total até 4 MiB.

| Chave | Conteúdo |
|---|---|
| `versao` | `1` |
| `gerado_em` | instante UTC (`AAAA-MM-DDTHH:MM:SSZ`) |
| `sequencia` | número que cresce a cada publicação |
| `guardiao` | `versao`, `modo` (o efetivo), `modo_guardado`, `parado`, `falta_para_proteger` (lista de textos), `disjuntor` {`aberto`, `desde`, `motivo`}, `linha_de_base` {`aprovada_em`, `ha_proposta`}, `telegram` {`configurado`, `testado_em`}, `ensaio_feito_em`, `partida_em`, `ciclo` {`numero`, `inicio`, `duracao_ms`, `cadencias`, `falhas`}, `proprio` {`pid`, `rss_kb`, `cpu_s`} |
| `cerebro` | `ligado`, `disponivel`, `motivo`, `modelo`, `avaliado_em`, `liberadas`, `fila`, `usado_na_hora`, `orcamento_hora`, `contas` |
| `contagens` | `eventos_24h` (por gravidade), `acoes_24h` (por registro), `valendo`, `bloqueios`, `aguardando_cerebro` |
| `eventos` | até 300, do mais novo para o mais velho: `id`, `detector`, `titulo`, `quando`, `gravidade`, `entidade`, `resumo`, `hostil` (campo → texto limpo), `decisao` (`null` ou {`gravidade_final`, `origem`, `acoes`, `aviso`}) |
| `acoes` | até 300 registros do diário, do mais novo para o mais velho: `seq`, `ts`, `registro`, `tipo`, `titulo`, `alvo`, `id`, `motivo`, `origem`, `evento` |
| `valendo` | ações em vigor: `id`, `tipo`, `titulo`, `alvo`, `desde`, `expira_em`, `evento` |
| `fatos` | por tipo de fato: {`quando`, `total`, `itens`: [{`chave`, `dados`, `hostis`}]}. `itens` é cortado (400 processos, 300 escutas, 300 conexões, 200 nos demais); `total` diz quantos havia |
| `erros_de_coleta` | tipo → motivo |
| `series` | contagens por minuto das últimas 24 h: `passo_s` (60), `fim` (instante do último ponto), `dados` (nome → lista de inteiros, todas do mesmo tamanho, até 1440). Nomes: `ssh_falhas`, `ssh_entradas`, `eventos`, `eventos_graves`, `acoes`, `bloqueios`, `web_erros`, `perguntas_cerebro` |
| `checklist` | `quando`, `resumo` (por veredito), `resultados`: [{`id`, `veredito`, `gravidade`, `encontrado`, `esperado`, `detalhe`}] |
| `base` | `aprovada_em`, `contagem` (tipo → itens na base), `diferencas` (`null` ou {`total`, `por_tipo`}) |
| `noturna` | `quando`, `erros` |
| `config`, `config_sha` | o config em vigor (não contém segredo: tokens ficam em arquivos à parte) e o SHA-256 da forma canônica dele |
| `pendencias` | mudanças à espera de confirmação: `tipo` (`config`), `id_pedido`, `criada_em`, `expira_em`, `mudancas` (caminhos) |

Os tipos de fato vêm de `guardiao/catalogo/fatos.json` (77 tipos). O painel mostra os de natureza `estado`; os de natureza `evento` (falha de SSH, entrada por SSH, uso de sudo) entram pelas `series` e pelos `eventos`.

`saida/config.json` é uma cópia de `config` e `config_sha`, publicada na partida do vigia e a cada mudança, para o painel saber a porta antes de existir o primeiro instantâneo.

## 5. Pedidos do painel ao vigia

Um arquivo por pedido em `pedidos/<id>.json`, com `id` de 32 hexadecimais sorteado pelo painel:

```json
{"id": "9f…32 hex", "comando": "desbloquear", "argumentos": {"ip": "203.0.113.9"}, "quando": "2026-12-11T12:00:00Z"}
```

`COMANDOS_DO_PAINEL`: `parar`, `retomar`, `modo`, `desfazer`, `desbloquear`, `soltar_tudo`, `isolar`, `encerrar`, `aprovar_base`, `testar_alerta`, `propor_base`, `rodar_checklist`, `config_aplicar` e `aviso_painel` (este só leva `{"tipo": "entrada" | "trava"}` e serve para o vigia avisar o dono pelo Telegram). Ficam de fora, só pela linha de comando: `ensaio`, `registrar_avaliacao`, a senha do painel e o token do Telegram.

Como o vigia lê a fila (ele é root lendo uma pasta de outra conta):

1. Lista os nomes; só aceita `[0-9a-f]{32}\.json`. O resto é apagado.
2. Abre com `O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK` e confere **no descritor** (`fstat`): arquivo regular, um só vínculo, dono igual à conta do painel (o dono da pasta `pedidos/`), até 300 KiB.
3. Lê, apaga o arquivo e só então interpreta: JSON estrito, chaves exatas, `comando` na lista, `id` igual ao nome.
4. No máximo 20 pedidos por ciclo e 240 por hora. Passou disso: apaga sem atender e registra uma vez no diário.
5. A origem gravada no diário é `painel`.

Resposta em `saida/respostas/<id>.json`:

```json
{"id": "9f…", "comando": "desbloquear", "quando": "…Z", "estado": "atendido", "texto": "desbloqueado: 203.0.113.9"}
```

`estado`: `atendido`, `recusado`, `aguardando_confirmacao` ou `expirado`. O vigia guarda até 200 respostas, por até 1 hora. O texto de resposta também vai ao Telegram, como já acontece com os pedidos da linha de comando.

### Mudança de configuração

1. O painel envia `config_aplicar` com `{"config": {…config inteiro…}, "base_sha": "…"}`.
2. O vigia confere: `base_sha` igual ao do config em vigor; `config.validar` aceita; nenhuma chave de `SOMENTE_CLI` mudou (`dados.pasta`, `telegram.arquivo_token`, `backup.arquivo_senha`, `batimento.arquivo_url`, `painel.ligado`, `painel.porta`, `painel.pasta_troca`, `painel.arquivo_senha`, `painel.confirmar_pelo_telegram`).
3. Se o Telegram está configurado e `painel.confirmar_pelo_telegram` é `true`: o vigia guarda a mudança em memória, responde `aguardando_confirmacao` e manda ao dono a lista dos itens que mudam, com a frase `/confirmar 123456` (código de 6 dígitos, vale 10 minutos, uma pendência por vez). Só a mensagem do dono no Telegram aplica.
4. Ao aplicar: guarda `config.json.antes-<data>` (as 10 últimas), grava o config novo (atômico, 0600), registra no diário (registro `config`, com os caminhos alterados), avisa pelo Telegram e encerra o laço com código 0. O systemd o religa em 5 segundos, já com o config novo. Os bloqueios em vigor continuam no kernel e são conciliados na partida, como em qualquer reinício.

## 6. O processo do painel

Entrada: `python3 -E -s -B -m guardiao.painel --troca /run/guardiao-painel --senha /var/lib/guardiao-painel/senha.json`. Opção `--demonstracao` para rodar com dados de mentira (testes, capturas de tela e apresentação): escuta só em loopback, mostra uma faixa "DEMONSTRAÇÃO" e não grava pedido nenhum.

| Módulo | Papel |
|---|---|
| `contrato.py` | constantes, lista de comandos, conferidor do instantâneo |
| `troca.py` | lado do vigia: publicar, consumir pedidos, responder. Lado do painel: ler, deixar pedido |
| `instantaneo.py`, `series.py` | lado do vigia: montar o instantâneo e as séries por minuto |
| `autenticacao.py` | senha (scrypt), sessões, anti-CSRF, limite de tentativas |
| `vitais.py` | sinais vitais do servidor a cada segundo, lidos de `/proc` |
| `api.py` | as rotas, como funções puras: recebem o pedido já interpretado e devolvem a resposta |
| `servidor.py` | o servidor HTTP, as threads e o relógio. É o único módulo do painel que importa `http`, `socket`, `threading`, `time` e `secrets` |
| `conversa.py` | a conversa: entender a pergunta, responder com os dados, pedir explicação à IA |
| `formulario.py` | a descrição dos formulários de configuração e a conferência das mudanças |
| `demonstracao.py` | gerador de dados de mentira |
| `estatico/` | a tela: `index.html`, `painel.css`, `js/*.js` |

### Sinais vitais (de segundo em segundo)

O painel lê `/proc` a cada segundo e guarda 15 minutos em memória (900 pontos), mais 24 horas resumidas por minuto. Um ponto:

```json
{"t": 1797000000, "cpu": 12.5, "nucleos": [10.0, 15.0], "mem": {"total_kb": 8000000, "usada_kb": 3100000, "disponivel_kb": 4900000, "swap_usada_kb": 0},
 "carga": [0.42, 0.38, 0.35], "rede": {"rx_bps": 18200, "tx_bps": 91000}, "disco": {"leitura_bps": 0, "escrita_bps": 40960},
 "tcp": {"estabelecidas": 41, "entrando_s": 3.0, "saindo_s": 1.0, "falhas_s": 0.0, "resets_s": 0.0}, "processos": 212}
```

Fontes: `/proc/stat`, `/proc/meminfo`, `/proc/loadavg`, `/proc/net/dev` (sem `lo`), `/proc/diskstats` (discos inteiros), `/proc/net/snmp` (linha `Tcp:`), contagem das pastas numéricas de `/proc`.

Os dados do Guardião chegam no ritmo real dele: 10 segundos para portas, processos e registros; 1 minuto para sessões, contas e agendamentos; 15 minutos para o resto. A tela mostra sempre "atualizado há N s" e conta de segundo em segundo os prazos que estão correndo (bloqueios, congelamentos, confirmações).

### Rotas

Todas respondem JSON, com `Cache-Control: no-store`. `GET` exige sessão. `POST` exige sessão e o cabeçalho `X-Guardiao-CSRF`. Corpo de até 300 KiB.

| Rota | O que faz |
|---|---|
| `GET /` e `GET /estatico/…` | a tela (arquivos fixos, lista fechada de extensões, sem sair da pasta) |
| `GET /api/sessao` | `{autenticado, csrf, versao, demonstracao, senha_definida, reforcada_s}` (não exige sessão) |
| `POST /api/entrar` `{senha}` | abre a sessão (não exige CSRF; exige `Origin` certo) |
| `POST /api/sair` | fecha a sessão |
| `POST /api/reforcar` `{senha}` | "sessão reforçada" por 5 minutos, exigida pelos comandos que mudam algo |
| `GET /api/pulso?seq=N` | chamada a cada segundo: `{agora, seq, vitais: [pontos novos], instantaneo: {sequencia, idade_s}, respostas: [...], sessao_s}` |
| `GET /api/instantaneo` | o instantâneo inteiro; `ETag` com a sequência, `304` se não mudou; compactado com gzip |
| `GET /api/vitais?janela=15min\|24h` | o histórico dos sinais vitais |
| `GET /api/catalogo` | títulos e textos dos detectores, das verificações (com os passos de correção), das ações e dos tipos de fato; a descrição dos formulários; as sugestões da conversa |
| `POST /api/comando` `{comando, argumentos}` | deixa um pedido; devolve `{id}`. A resposta chega pelo `pulso` |
| `POST /api/config/conferir` `{mudancas}` | valida sem gravar: `{ok, problemas, diferencas, base_sha}` |
| `POST /api/config/aplicar` `{mudancas, base_sha}` | deixa o pedido `config_aplicar` |
| `POST /api/conversa` `{mensagem}` | `{id, resposta, explicacao}` |
| `GET /api/conversa/ID` | a explicação da IA, quando ficar pronta |

Sem sessão reforçada, `POST /api/comando` só aceita `testar_alerta`, `propor_base` e `rodar_checklist`.

### Segurança do servidor HTTP

- Cabeçalhos em toda resposta: `Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; font-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY`, `Cross-Origin-Opener-Policy: same-origin`.
- `Host` tem de ser `127.0.0.1:porta`, `localhost:porta` ou um nome de `painel.nomes` (para quem usa proxy). Outro valor: 421. Isso barra o ataque de troca de DNS (rebinding).
- `POST` com `Origin` presente e diferente do `Host`: 403.
- Senha: `hashlib.scrypt` (n=2^15, r=8, p=1, sal de 16 bytes), comparação em tempo constante, mínimo de 12 caracteres. Arquivo `senha.json`: `{"versao": 1, "algoritmo": "scrypt", "n": 32768, "r": 8, "p": 1, "sal": "hex", "resumo": "hex"}`.
- Tentativas de entrada: 5 erradas em 15 minutos travam a entrada por 15 minutos (contagem global, porque atrás do túnel todo mundo é `127.0.0.1`). Cada entrada com sucesso e cada trava viram um pedido `aviso_painel`, e o vigia avisa o dono pelo Telegram (no máximo um aviso de cada tipo por minuto).
- Sessão: cookie `guardiao_sessao` de 256 bits, `HttpOnly`, `SameSite=Strict`, `Path=/`, e `Secure` quando `painel.https` é `true`. Vale `painel.sessao_min` minutos sem uso (30) e no máximo 12 horas. Até 5 sessões ao mesmo tempo. Sessões só em memória.
- Limites: 32 conexões ao mesmo tempo, 15 segundos para receber o pedido, cabeçalhos até 16 KiB, 20 pedidos por segundo por sessão.
- Erros nunca mostram traceback nem caminho.

## 7. A conversa

A conversa responde com os dados do instantâneo. O caminho de uma mensagem (até 500 caracteres):

1. **Comandos exatos**, com a mesma gramática do Telegram (`/status`, `/desbloquear IP`, `/isolar MIN`, `/liberar ID`…).
2. **Catálogo de intenções** (`guardiao/catalogo/conversa.json`, cerca de 45): cada intenção tem exemplos de frases e palavras-chave. A escolha é por pontuação de palavras em comum, sem acento e sem maiúsculas. É código, não IA.
3. **Empate ou dúvida**: se a IA local responde, vai uma pergunta fechada, no mesmo molde das perguntas do vigia: "Qual destas opções é o pedido? A… B… C… D nenhuma". Resposta de uma letra, conferida no Python.
4. **A resposta** é montada por código a partir do instantâneo: `{intencao, titulo, linhas, tabela, acao_proposta, sugestoes}`. Chega na hora.
5. **Explicação da IA** (opcional, `painel.conversa.explicar`): a IA local recebe a pergunta do dono e os fatos da resposta **sem os campos hostis** e escreve até 600 caracteres. Chega depois (de 5 a 60 segundos em servidor sem placa de vídeo) e aparece com o rótulo "Explicação da IA local (pode conter erro)".

Sem IA (Ollama parado ou sem resposta) a conversa funciona igual, sem os passos 3 e 5. Quando nada casa, a resposta é "Não entendi" com sugestões clicáveis; a conversa não inventa resposta fora do catálogo.

`acao_proposta` é `{comando, argumentos, texto}`. A tela mostra o texto e um botão "Confirmar", que segue o caminho normal de `POST /api/comando`.

A conversa usa o Ollama direto do processo do painel, pela rota `ollama_gerar` de `guardiao/rede.py`, com orçamento próprio (`painel.conversa.orcamento_hora`, 60) e uma chamada por vez. O instalador põe a conta do painel em `ollama.uids_extras`, para a regra de firewall da porta 11434 deixá-la passar.

## 8. A tela

Uma página só, com rotas por `#`. Em português. Tema escuro de sala de controle, com tema claro à escolha. Funciona em celular.

| Tela | Conteúdo |
|---|---|
| Entrar | senha; aviso quando a senha ainda não foi definida |
| Visão geral | modo e o que falta para proteger; sinais vitais ao vivo (processador, memória, rede, disco, conexões) com gráficos; eventos das últimas 24 h por gravidade; ações em vigor com contagem regressiva; linha do tempo ao vivo de eventos e ações |
| Ao vivo | um quadro por ponto de monitoramento: portas em escuta, conexões de saída, processos, sessões e entradas, contas e chaves, agendamentos, arquivos críticos e uploads, firewall e bloqueios, Docker, bancos, certificados e backup, atualizações, ferramentas (auditd, CrowdSec, fail2ban, Lynis, YARA-X, wp-cli), Ollama |
| Eventos | lista com filtro por gravidade, detector e texto; detalhe com o texto do invasor rotulado |
| Ações | diário das ações; desfazer, desbloquear, soltar tudo, isolar |
| Checklist | as 100 verificações por categoria, com o passo a passo de correção; rodar de novo |
| Linha de base | o que é normal neste servidor; diferenças; criar proposta e aprovar |
| Configurações | formulários por assunto, com ajuda em cada campo; conferir, ver o antes e depois, aplicar |
| Sistema | saúde do próprio Guardião, IA local, ferramentas, versão |
| Conversa | botão flutuante no canto inferior direito, em todas as telas; abre um painel de conversa |

Barra superior: selo do modo, "ciclo há N s", estado da ligação com o servidor e o botão de emergência "Soltar tudo".

## 9. Instalação e acesso

- O instalador pergunta "Instalar o painel no navegador?". Se sim: cria a conta `guardiao-painel`, as pastas (com `tmpfiles.d` para `/run/guardiao-painel`), a unidade `guardiao-painel.service`, liga `painel.ligado` e põe a conta em `ollama.uids_extras`.
- O dono define a senha: `sudo guardiao painel-senha`.
- Acesso recomendado, sem abrir porta nenhuma: no Windows, o arquivo `abrir-painel.bat` faz o túnel (`ssh -N -L 8787:127.0.0.1:8787 root@SERVIDOR`) e abre `http://localhost:8787`.
- Quem preferir endereço próprio com HTTPS usa o proxy que já tem; o guia traz o trecho de nginx e o aviso de pôr `painel.https` e `painel.nomes`.

Seção nova do config:

```json
"painel": {
  "ligado": false, "porta": 8787, "pasta_troca": "/run/guardiao-painel",
  "arquivo_senha": "/var/lib/guardiao-painel/senha.json",
  "sessao_min": 30, "https": false, "nomes": [],
  "confirmar_pelo_telegram": true,
  "conversa": {"ligada": true, "explicar": true, "orcamento_hora": 60}
}
```

## 10. O que fica de fora desta versão

- Segundo fator por aplicativo (TOTP) na entrada do painel.
- Vários usuários com permissões diferentes.
- Token do Telegram, senha do painel, ensaio do firewall e avaliação do modelo pelo navegador (continuam na linha de comando, de propósito).
- Histórico de mais de 24 horas nos gráficos.
- Conversa com IA de fora do servidor.

## 11. Riscos que o painel acrescenta

1. Mais um programa escutando no servidor, ainda que só em loopback e sem poderes.
2. Quem souber a senha do painel pode pausar o Guardião e desbloquear IPs. O dono é avisado pelo Telegram a cada entrada e a cada comando.
3. A explicação da IA local pode estar errada. Ela nunca decide nada.
4. Com o painel ligado, o config em vigor (sem segredos) fica legível para a conta `guardiao-painel`.
