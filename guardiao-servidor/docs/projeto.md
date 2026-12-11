# Plano: Guardião do Servidor (harness de IA com Ollama)

> **Correções confirmadas na prática:** `docs/fatos-verificados.md` registra o que foi verificado rodando as ferramentas de verdade. Onde ele e este projeto divergirem, vale o fato verificado. As saídas reais estão em `tests/amostras/reais/` (índice em `INDICE.md`).
>
> Desenho revisado por um arquiteto independente. Ferramentas prontas levantadas em seis frentes (GitHub, documentações, fóruns), cada uma conferida na fonte por um segundo agente, mais um crítico de completude.

## 1. Contexto

O objetivo é um "guardião" que roda dentro de um servidor Linux, usa um modelo pequeno do Ollama como cérebro e faz três coisas: verifica todas as proteções do servidor (checklist), vigia portas, processos, logins e movimentações estranhas, e bloqueia ameaças sozinho. O dono pediu também para aproveitar ferramentas prontas em vez de reinventar.

| Pergunta | Resposta do dono |
|---|---|
| Sistema | Linux Ubuntu/Debian, VPS ou dedicado, com root |
| Autonomia | Total: bloqueia IP, mata processo e isola serviço sem pedir aprovação |
| Ambiente | Um servidor de 8 GB, com o Ollama na mesma máquina |
| O que roda nele | Sites WordPress/PHP, Docker, bancos e APIs, sistemas próprios, automações |
| Alertas | Telegram |

O repositório não tem nada de Ollama nem de segurança de servidor. É um projeto novo, em pasta nova na raiz: `guardiao-servidor/`, ao lado de `automacao-pricelabs/`, de quem herda os padrões.

## 2. Princípio central

O código do harness faz o trabalho de forma previsível. A LLM só responde perguntas fechadas.

1. A LLM nunca digita nem escolhe comandos. Todo comando é fixo no código, sem shell, com parâmetros validados.
2. Cada chamada à LLM é uma pergunta pequena com resposta de uma letra (`{"r": "A"}`), forçada pelo Ollama (`format` com JSON Schema, temperatura 0) e validada pelo harness.
3. A LLM nunca devolve IP, PID nem caminho. O alvo de qualquer ação vem do código.
4. Se a LLM falhar, demorar ou responder fora do formato, vale a regra fixa. O guardião funciona sem cérebro.
5. A LLM pode agravar um caso em no máximo um degrau e nunca absolve o que uma regra condenou. Linha de log é texto escrito pelo atacante.
6. O comando `avaliar-modelo` mede o modelo instalado em casos de teste e só entrega a ele as perguntas em que ele acerta o suficiente.

É isso que permite usar modelos muito pequenos: o modelo não planeja, não lembra e não usa ferramentas. Julga um caso curto por vez. A proteção vem das regras; a LLM é segunda opinião onde o texto é ambíguo.

## 3. Como funciona

| Camada | O que faz | Usa LLM? |
|---|---|---|
| Coletores | Comandos somente leitura e leitura de `/proc`, viram fatos estruturados | Não |
| Adaptadores | Leem a saída de ferramentas prontas já instaladas (seção 6) | Não |
| Checklist | Cerca de 100 verificações com veredito fixo: passou, falhou, não se aplica, erro. Passo a passo de correção escrito por nós | Não |
| Vigia | Compara o estado atual com a linha de base aprovada pelo dono e lê os registros; gera eventos | Não |
| Roteiros | Passo a passo por tipo de evento; cada passo é regra fixa ou pergunta fechada | Sim, nos passos de julgamento |
| Política | Trava final: listas de nunca bloquear, tetos por hora, disjuntor, modo | Não |
| Ações | Catálogo fechado; cada ação registra a intenção, age, confere e sabe desfazer | Não |
| Alertas | Telegram: o que houve, o que foi feito, como desfazer. Textos por modelo fixo | Não |

Cadência do vigia: 10 s (registros, portas, processos), 60 s (sessões, contas, chaves, agendamentos), 15 min (uploads, SSH efetivo, firewall, Ollama), diária (SUID, checklist completo, resumo no Telegram). As varreduras pesadas (Lynis, wp-cli, YARA-X, `dpkg --verify`) rodam de madrugada, em unidade separada e com prioridade baixa.

O cérebro é assíncrono: a regra age na hora e a LLM agrava depois. Uma chamada de 5 a 60 s em CPU nunca atrasa um bloqueio.

Modos: `observar` (registra "faria", não age), `proteger` (age), `contencao` (disjuntor: só desfaz), `parado` (arquivo PARAR). A instalação começa em `observar`.

## 4. Perguntas fechadas à LLM (versão 1)

| Pergunta | O que a LLM lê | Respostas | Efeito |
|---|---|---|---|
| P-00 prontidão | Texto fixo | A, B | Só teste de saúde |
| P-01 comando | Linha de comando de processo, linha de cron, `ExecStart` | A benigno, B suspeito, C malicioso | Agrava eventos de processo e de agendamento |
| P-02 tipo do comando (só se P-01 = C) | Idem | A shell remoto, B baixar e executar, C minerador, D persistência, E outro | Só escolhe o texto do alerta |
| P-03 arquivo web | Primeiros 1.500 bytes de arquivo em pasta de upload | A código normal, B ofuscado, C webshell | Agrava evento de arquivo web |

Mecânica obrigatória:

- Chamada por `/api/generate`, com `temperature` 0, `think` false, `num_predict` 32, `num_ctx` 2048, `stream` false e as mesmas opções em toda chamada.
- Instruções e exemplos fixos primeiro, dado por último. Assim o Ollama reaproveita o cache do começo do prompt (conferido pelo campo `prompt_eval_cached_count`).
- Ollama 0.31.2 ou mais novo. Antes disso havia um defeito em que o `format` era ignorado com o raciocínio desligado.
- O schema enviado tem um campo só, com `enum`. A conferência do valor é sempre refeita no Python.
- Dado hostil truncado em 400 caracteres, sem caracteres de controle, com os espaços trocados por um marcador sorteado por chamada e entre delimitadores (técnica de marcação de dados da Microsoft). É defesa auxiliar; a barreira de verdade é a resposta fechada.
- Validação estrita como em `automacao-pricelabs/pacing/jev.py`: resposta completa, modelo esperado, JSON exato. Duas novas tentativas, depois regra fixa.
- Ações de alto impacto exigem duas leituras com as opções em ordem trocada. Se discordarem, vale a mais branda. (Trocar a semente não serve: com temperatura 0 as respostas são idênticas.)
- Texto de injeção de prompt em log é detectado por regra, cancela a pergunta e conta como sinal de ataque.
- Orçamento de 120 chamadas por hora, fila de 50, cache pelo hash do pedido. Estourou: regra fixa.
- O modelo aprovado é fixado pela impressão digital. Se alguém trocar o modelo, o cérebro desliga até nova avaliação.

Liberação por pergunta (limiares provisórios, a calibrar com modelo real): 60 casos de ouro e 20 de injeção; acerto de 90%; menos de 5% de falso "malicioso".

Candidatos para 8 GB: `qwen3:4b` (padrão), um Gemma de 4B e `qwen3:1.7b` de reserva. Tamanhos e desempenho em português não foram confirmados na fonte, então a escolha é pela nossa medição: o `avaliar-modelo` roda os mesmos casos nos candidatos e grava o vencedor. No Ollama: `OLLAMA_NUM_PARALLEL=1` e `OLLAMA_MAX_LOADED_MODELS=1`.

## 5. Autonomia total, com travas

O guardião age sozinho. As travas existem para ele não derrubar o próprio servidor nem trancar o dono para fora, e para um invasor não conseguir usá-lo como arma.

**Age sozinho na versão 1:**

| Ação | Como desfaz |
|---|---|
| Bloquear IP (1 h, depois 24 h, depois 7 dias) | Expira sozinho no kernel; `/desbloquear IP` |
| Fechar porta nova ou serviço que virou público (até 24 h) | Expira sozinho |
| Bloquear saída para um destino (junto com encerramento de processo) | Expira sozinho |
| Congelar processo suspeito (por prazo: 1 h de fábrica, ajustável em `congelamento.prazo`) | Volta a rodar sozinho quando o prazo vence; antes disso, `/liberar ID` |
| Encerrar processo (só de usuário comum, com evidência guardada) | Não volta; o binário fica preservado |
| Encerrar sessão de conta de serviço | Não volta |
| Pôr arquivo em quarentena (pastas de upload) | `guardiao desfazer ID` |

**Só por comando do dono:** isolar o servidor inteiro (`/isolar MIN`, até 60 min, SSH preservado) e soltar tudo (`/soltar_tudo`). Isolamento automático seria a melhor alavanca de um atacante para derrubar o negócio. "Isolar serviço" automático é feito fechando a porta dele por prazo.

**Fica como alerta com passo a passo na versão 1:** travar usuário, remover chave SSH, parar serviço, desativar agendamento. São os caminhos mais fáceis de trancar o dono. Entram na 1.1 com confirmação pelo Telegram.

Travas principais (a lista completa de 20 caminhos de trancamento está no Anexo F):

- Todo bloqueio de rede tem prazo no kernel. Desfaz-se sozinho mesmo com o guardião morto.
- A tabela de firewall do guardião só consegue fechar, nunca abrir, e não toca no ufw nem no Docker.
- Nunca bloqueia: IPs de administradores (fixos e aprendidos por login com chave), loopback, IPs próprios, gateway, DNS, Telegram.
- Nunca fecha a porta do SSH. Nunca mata processo do root, a sessão SSH filha do SSH do root, o serviço listado pelo dono, o programa do systemd no serviço dele nem o Ollama no `ollama.service`; a proteção só vale com prova que o invasor não forja (o lugar no cgroup visto desde a raiz, o executável conferido e o pai), nunca só pelo nome.
- Se o CrowdSec estiver instalado e banir um administrador, o guardião desfaz na hora e avisa. O checklist exige os administradores na lista de permissões do CrowdSec.
- Nunca bane por um pacote só. O endereço de origem de um pacote avulso pode ser falsificado, e isso baniria um inocente.
- Tetos por hora por tipo de ação. Passou do teto: aquele tipo de ação para até a conta da última hora baixar, e o dono recebe um aviso urgente (um por hora e por tipo); as outras proteções continuam. Se o teto desligasse tudo, um ataque vindo de muitos endereços desligaria o guardião.
- Disjuntor (só desfaz): abre com dois erros seguidos do próprio guardião ou se o diário não grava. Falha causada pelo alvo (arquivo que sumiu, arquivo com dois nomes, processo que terminou sozinho) não conta; o diário guarda o motivo começando por "alvo:".
- Só aceita linha de log com origem confiável do journald. Linha forjada com `logger` é ignorada.
- `modo proteger` só liga com linha de base aprovada, Telegram testado, administradores definidos e ensaio feito.
- O checklist nunca "corrige" nada sozinho. Mostra o passo a passo, com aviso onde há risco de trancamento.

## 6. Ferramentas prontas que o guardião orquestra

Regra de integração: cada ferramenta tem um adaptador, que roda um comando fixo somente leitura (ou lê o arquivo de saída dela) e entrega fatos no formato do guardião. Sem a ferramenta, o adaptador devolve "ausente", o guardião segue funcionando e o checklist recomenda a instalação. O instalador oferece o kit item a item. Comandos exatos no Anexo G.

O Reddit não abriu neste ambiente. Os relatos de uso vieram de espelhos, fóruns e blogs.

**Do próprio sistema, sempre usadas (nada a instalar):**

| Ferramenta | Para quê |
|---|---|
| journald (`journalctl -o json`) | Logins, sudo, com origem que não dá para forjar |
| nftables | Bloqueios com prazo no kernel |
| `sshd -T` | Configuração efetiva do SSH |
| `dpkg --verify` | Binários de pacotes alterados |
| `needrestart -b` | Kernel e serviços esperando reinício |
| `systemd-analyze security` | Nota de exposição de cada serviço |
| `aa-status --json` | AppArmor ativo e perfis em vigor |
| `docker inspect` | Contêiner privilegiado, `docker.sock` montado, portas publicadas (que passam por fora do ufw) |
| `redis-cli`, `psql`, `mysql` | Redis sem senha, PostgreSQL com `trust`, conta MySQL sem senha |

**Kit recomendado, com adaptador na versão 1:**

| Ferramenta | O que acrescenta | Como o guardião usa |
|---|---|---|
| auditd | Vê o que a sondagem perde: processo de vida curta e quem leu ou alterou um arquivo | Três grupos de regras próprias: comando executado por usuário web, alteração de arquivo sensível, leitura de arquivo-isca |
| Arquivos-isca (com o auditd) | Alerta quase sem falso positivo: ninguém legítimo lê uma chave falsa | Leitura de isca é evento crítico: congela o processo e avisa na hora |
| Lynis | Centenas de testes de endurecimento, inclusive nginx, PHP e bancos | Roda de madrugada; o guardião lê o relatório, compara com o anterior e avisa só o que mudou |
| CrowdSec e o bloqueador dele | Cenários prontos de força bruta e de sondagem web; lista comunitária de IPs maliciosos | Lê decisões e alertas em JSON; não bloqueia em dobro; protege os administradores |
| fail2ban (se já existir) | Nada novo | Só leitura, para os dois conviverem |
| wp-cli | Arquivo alterado ou estranho no WordPress, o principal sinal de webshell | `verify-checksums` por site, como o usuário do site, sem carregar plugins |
| YARA-X com regras de webshell | Veredito por assinatura em arquivo suspeito | Sob demanda e nos `.php` modificados há pouco; versão fixada com soma conferida |
| ssh-audit | Algoritmos fracos no SSH | `ssh-audit -j` diário |
| restic ou borg | Idade do último backup | Consulta em JSON; avisa se passar de 26 h |
| Lista Spamhaus DROP | Redes sequestradas por criminosos | Download diário; conjunto próprio no nftables, trocado inteiro |
| healthchecks.io | Avisa você quando o próprio guardião para | Um sinal a cada ciclo; se faltar, o serviço externo alerta |

**Adaptadores para a versão 1.1 (usados se a ferramenta estiver instalada):** Trivy para imagens Docker, OpenSCAP com perfil CIS, testssl.sh, Linux Malware Detect, ClamAV só sob demanda (o serviço residente ocupa perto de 1 GB), AIDE, Falco, osquery, etckeeper, lista de vulnerabilidades de plugins da Wordfence, gitleaks, `composer audit` e `npm audit` para os sistemas próprios, gixy para o nginx, Shodan InternetDB (como o mundo vê o servidor), UAC (coleta ampliada de evidências), embeddings pequenos do Ollama para achar linha de log nunca vista.

**Só inspiração, sem integrar:** Drain3 (resumir logs por modelos de linha), Ardea e secwatch (travas no código, LLM opcional), promptfoo e Inspect (formato do `avaliar-modelo`), Outlines, Instructor e BAML, HolmesGPT e k8sgpt (formato de roteiro), regras do Neo23x0 para o auditd (base das nossas, reduzidas), endlessh e Cowrie.

**Descartadas, e por quê:**

| Ferramenta | Motivo |
|---|---|
| Wazuh, OSSEC | Pedem servidor e painel próprios; com Ollama, 16 GB |
| Suricata, Zeek, Maltrail | De centenas de MB a 2 GB, e o tráfego é quase todo cifrado |
| Tetragon, Tracee | Feitos para Kubernetes |
| Wordfence CLI, WPScan | O primeiro teve fim de vida em 14/10/2026; o segundo limita a 25 consultas por dia |
| rkhunter, chkrootkit | Antigos e com muitos falsos positivos |
| Modelos de segurança ou de guarda (Foundation-sec, Llama Guard, ShieldGemma) | Grandes demais, ou feitos para moderar conversa, não para ler log |
| LLM Guard, Rebuff | Arquivados |
| docker-bench-security | Parado desde 2024; o guardião faz o mesmo com `docker inspect` |
| Portas-isca que banem por um pacote | Origem falsificável baniria um inocente |

**Lições de quem já tentou, que entram no desenho:**

- Dois programas banindo o mesmo IP brigam. Um só banidor por fonte de detecção.
- O CrowdSec já baniu a VPN do próprio administrador de um usuário. Lista de permissões é obrigatória.
- Injeção de prompt por log funciona contra agentes que leem log, e as defesas só reduzem. Por isso a LLM não tem poder de comando.
- JSON forçado garante a forma da resposta, não o acerto. Por isso existe o `avaliar-modelo`.
- No WordPress a reinfecção é o padrão: apagar o webshell não basta sem atualizar o plugin. O alerta diz isso.
- O índice do Lynis não é meta. Vale o que mudou entre uma execução e outra.
- Na maioria das auditorias o achado mais importante é atualização pendente.

**Práticas que viram itens do checklist:** SSH só por WireGuard ou Tailscale (a prática mais repetida para VPS exposta), segundo fator no SSH se ele ficar público, backup só de acréscimo fora do servidor com teste de restauração, origem web atrás de CDN ou túnel, limite de taxa no nginx para `wp-login` e `xmlrpc`.

## 7. Reuso do que já existe no repositório

| Padrão | Origem | Uso no guardião |
|---|---|---|
| Dependências externas injetáveis | `automacao-pricelabs/pacing/principal.py` (Ambiente, 23-45) | `guardiao/principal.py`; a raiz `/` vira pasta temporária nos testes |
| Lista fechada de rotas, sem redirecionar | `pacing/rede.py` (27-37, 68-75, 128-160) | `guardiao/rede.py` e molde de `sistema.py` (tabelas LEITURAS e EFEITOS). Corrigir: token redigido, Ollama sem proxy |
| Validador de config à mão espelhando o schema | `pacing/config.py` (15-128) | `guardiao/config.py`, com faixas rígidas (mínimo e máximo) |
| Estado atômico e diário só de acréscimo | `pacing/estado.py` (87-214) | `guardiao/estado.py`, com cadeia de hashes. Trava trocada por `flock` |
| Intenção, efeito, conferência, disjuntor, desfazer | `pacing/acoes.py` (103-191, 231-273) | `guardiao/acoes/` |
| LLM só com escolha fechada e validação estrita | `pacing/jev.py` (52-90), `pacing/regras.py` (244-289) | `guardiao/cerebro/` |
| Modos, arquivo PARAR, `desfazer --confirmar` | `pacing/principal.py` (99-119), `pacing/__main__.py` | `guardiao/principal.py`, `__main__.py` |
| Detector como função pura, rajada em janela deslizante | `.claude/skills/gestao-receita-pousadas/scripts/vigia_seguranca.py` (54-117) | `guardiao/vigia/detectores/`, `tempo.rajadas()` |
| Simulador em memória e classe Base de teste | `automacao-pricelabs/tests/simulador.py`, `tests/test_execucao.py` (30-84) | `tests/simulador_*.py`, `tests/base.py` |
| Teste de contratos com jsonschema opcional | `automacao-pricelabs/tests/test_contratos.py` | `tests/test_contratos.py` |
| README para leigo (Faz, Nunca faz, aviso honesto) | `automacao-pricelabs/README.md` | `guardiao-servidor/README.md` |

Só biblioteca padrão do Python, versão mínima 3.10. Testes com `unittest`.

## 8. Estrutura do projeto

```
guardiao-servidor/
  README.md  config.exemplo.json  .gitignore  .gitattributes
  guardiao/
    __main__.py   principal.py   modelos.py   config.py   estado.py   tempo.py
    sistema.py    rede.py        segredos.py  higiene.py  roteiros.py  politica.py
    coletores/    maquina, rede_local, processos, sessoes, contas, ssh, agendamentos, arquivos,
                  firewall, pacotes, servicos, ollama, diario_sistema, web_logs
    adaptadores/  auditd, lynis, crowdsec, fail2ban, wpcli, yarax, ssh_audit, backup, reputacao, batimento, docker, bancos
    checklist/    registro, fabricas, um módulo por categoria
    vigia/        linha_de_base, correlacao, detectores/{acesso, base, processos, integridade, web, injecao}
    cerebro/      ollama, perguntas, fila, avaliacao
    acoes/        firewall, processos, arquivos, evidencias, desfazer
    alertas/      telegram, mensagens, relatorio
    catalogo/     verificacoes.json, detectores.json, acoes.json, perguntas.json, casos_de_ouro/
  schemas/        config, fato, resultado, evento, decisao, acao, diario, linha-de-base, pergunta
  instalacao/     instalar.sh, desinstalar.sh, guardiao.service, guardiao-falha.service, guardiao-noturno.service e .timer,
                  ollama-guardiao.conf, guardiao.rules (regras do auditd), versoes.json (versões fixadas e somas)
  docs/           fatos-verificados.md, ameacas.md, operacao.md
  tests/          base.py, simulador_sistema.py, simulador_ollama.py, simulador_telegram.py, amostras/, test_*.py
```

No servidor: código em `/opt/guardiao`, config em `/etc/guardiao/config.json`, token em `/etc/guardiao/segredos/telegram` (root, 0600), dados em `/var/lib/guardiao`. O guardião não abre nenhuma porta. Só sai para `127.0.0.1:11434` (Ollama) e `api.telegram.org:443` e, se você ligar, para `hc-ping.com` (aviso de queda) e `www.spamhaus.org` (lista de redes criminosas).

Linha de comando: `diagnostico`, `checklist`, `linha-de-base criar|mostrar|diferencas|aprovar`, `vigiar`, `status`, `eventos`, `acoes`, `desfazer ID`, `desbloquear IP`, `soltar-tudo`, `isolar MIN`, `parar`, `retomar`, `modo observar|proteger`, `avaliar-modelo`, `testar-alerta`, `ensaio`, `relatorio`, `configurar-telegram`.

Telegram (só do dono, em conversa privada, por expressão exata, nunca interpretado pela LLM): `/status`, `/ajuda`, `/pausar`, `/retomar`, `/desbloquear IP`, `/soltar_tudo`, `/encerrar ID`, `/liberar ID`, `/isolar MIN`, `/relatorio`.

## 9. Construção

Ramo `ccr-78b9b493-vtovvk`, commits em português por tarefa, pull request em rascunho.

| Tarefa | Entrega | Depende de |
|---|---|---|
| T0 Contratos e fundação | Schemas, `modelos`, `config`, `estado`, `sistema`, `rede`, `segredos`, `higiene`, `principal`, simulador do sistema, testes de infraestrutura, contratos e arquitetura | — |
| T1 Coletores de estado | 12 coletores e amostras | T0 |
| T2 Coletores de registros | journald com origem confiável, logs web | T0 |
| T3 Checklist | Cerca de 100 verificações e o catálogo com os passos de correção | T0 |
| T4 Cérebro | Cliente Ollama, perguntas, fila, `avaliar-modelo`, casos de ouro, simulador | T0 |
| T5 Vigia | Linha de base e 38 detectores | T0 |
| T6 Roteiros e política | Passo a passo por evento e a trava final | T0 |
| T7 Ações | Firewall, processos, quarentena, evidências, desfazer | T0 |
| T8 Alertas | Telegram, comandos, resumo diário, simulador | T0 |
| T8b Adaptadores (quatro agentes) | (1) auditd e arquivos-isca; (2) Lynis, ssh-audit e ferramentas do sistema; (3) CrowdSec, fail2ban, Spamhaus, aviso de queda e backup; (4) wp-cli, YARA-X, Docker e bancos | T0 |
| T9 Integração | Laço, linha de comando, dia simulado | T1 a T8b |
| T10 Operação | Instalador, unidades systemd, README e docs | T9 |
| T11 Auditoria adversarial | Dois auditores independentes (segurança; operação), correções e testes de regressão | T9 |

Método: T0 por um editor só, para congelar os contratos. T1 a T8b em paralelo, cada agente em cópia de trabalho isolada e com arquivos próprios. Marco M1: ponta a ponta sem cérebro. Marco M2: com cérebro. Cada achado da auditoria vira teste de regressão.

Cobertura mínima: 90% em T0, T3, T5 e T6; 85% nas demais. Critérios de aceitação por tarefa no Anexo E.

## 10. Verificação

Neste ambiente de desenvolvimento (Ubuntu 24.04, root, sem systemd nem Ollama):

- `python3 -m unittest discover -s tests -t .` em Python 3.10 a 3.13.
- Teste de arquitetura por AST: `subprocess` só em `sistema.py`; rede só em `rede.py`; sinais só em `acoes/processos.py`; nada de `shell=True`, `eval`, `pickle`.
- Firewall de verdade: carga da tabela, bloqueio, expiração e atomicidade em rede isolada (`unshare -n`), sem tocar no host. Já provado viável.
- Processos de verdade: filhos de teste sem privilégio (binário em pasta temporária, binário apagado, shell em socket), congelados e encerrados.
- Cérebro: simulador do Ollama com respostas válida, fora da lista, com texto extra, lenta e com erro.
- Dia simulado com dez cenários (Anexo E), incluindo a prova de que `observar` executa zero efeitos.
- Propriedade: 10 mil eventos aleatórios sem nenhum alvo protegido aprovado pela política.
- `bash -n` nos scripts; `systemd-analyze verify` e `security --offline` nas unidades.
- Rodar o `checklist` somente leitura neste próprio contêiner como teste de fumaça.
- Adaptadores: instalar aqui, pelo apt, as ferramentas que der (Lynis, auditd, ssh-audit, debsums, needrestart, CrowdSec) para gravar amostras reais de saída. O que não instalar fica com amostra sintética marcada "não verificada".

Teste com modelo real: a rede daqui bloqueia o Ollama. Vou pedir sua aprovação para liberar o acesso só para baixar o Ollama e um modelo pequeno neste ambiente. Se preferir não liberar, essa medição fica para o servidor, com `avaliar-modelo`.

Só no servidor real: saídas verdadeiras de `ss`, `sshd -T`, `ufw` e `loginctl` (o comando `diagnostico --amostras` as grava sem segredos para virarem testes), a tabela convivendo com ufw e Docker, a unidade endurecida, o Telegram de ponta a ponta e o `ensaio` (bloqueia um IP de teste por 60 s, confere e desfaz).

## 11. O que você faz depois

1. Copiar a pasta para o servidor e rodar `sudo ./instalacao/instalar.sh`.
2. `guardiao configurar-telegram` e `guardiao testar-alerta`.
3. `guardiao checklist` e corrigir o que for crítico.
4. `guardiao linha-de-base criar`, revisar e `aprovar`.
5. `guardiao avaliar-modelo`.
6. Sete dias em `observar`, lendo os "faria".
7. Testar a entrada de emergência pelo console do provedor.
8. `guardiao ensaio --confirmar` e `guardiao modo proteger`.

## 12. Riscos que continuam existindo

1. Quem vira root no servidor desliga ou engana o guardião. Ele reduz risco; não garante.
2. Ele não vê tudo. Ações muito rápidas e leitura de dados por quem já entrou escapam. "Bloquear roubo de informação" é parcial.
3. A IA pequena erra. Por isso ela só dá segunda opinião.
4. Com autonomia total haverá bloqueio errado: IP legítimo por até 1 h, arquivo em quarentena, processo encerrado. Quase tudo é reversível; processo morto não volta.
5. O trancamento é improvável, mas possível. O prazo cura sozinho; o console do provedor precisa estar testado.
6. Se o servidor já estava invadido na instalação, o guardião pode aprender o invasor como "normal".
7. Servidor morto não avisa. Só a falta do resumo diário no Telegram denuncia.
8. O Ollama consome de 1,5 a 3 GB e tem histórico de falhas graves quando exposto. O guardião confere a versão e fecha a porta, mas não o atualiza.
9. Não substitui backup fora do servidor, atualizações, chave SSH forte, firewall do provedor nem CDN. Não segura DDoS volumétrico.
10. O programa é novo e terá defeitos. As listas fixas envelhecem e pedem manutenção.
11. Cada ferramenta externa é mais uma peça que pode ter defeito ou vir adulterada (o Trivy teve versões maliciosas em março de 2026). O instalador fixa versões e confere somas, e o guardião funciona sem elas.
12. Várias saídas de ferramentas foram conferidas só pela documentação, sem rodar. Os formatos reais se confirmam no seu servidor com `diagnostico --amostras`.

## 13. Fica para a versão 1.1

- Verificações próprias que leem a configuração de nginx, Apache e PHP por dentro (na versão 1 essa parte vem pelo Lynis).
- Os adaptadores opcionais da seção 6 (Trivy, OpenSCAP, testssl.sh, AIDE, Falco e os demais).
- Travar usuário, remover chave SSH, parar serviço e desativar agendamento, com confirmação pelo Telegram.
- Ver processos de vida curta (conector de processos do kernel, depois auditd).
- Perguntas P-04 a P-06 (requisição web, linha de log de aplicação, relação entre eventos).
- Saída de dados anômala, servidor atacando terceiros, e-mail em massa.

---

## Anexo A. Tabela nftables (validada em rede isolada)

Gancho em `prerouting` com prioridade −150: depois do conntrack, antes do DNAT, para enxergar também as portas publicadas pelo Docker. `998` é exemplo do UID do Ollama, vindo do config. A forma abaixo (um `set` por linha, `}` da cadeia em linha própria) é a que o `nft -f` 1.0.9 aceita de fato.

```
table inet guardiao {
  set admins4 { type ipv4_addr; flags interval; }
  set admins6 { type ipv6_addr; flags interval; }
  set essenciais4 { type ipv4_addr; flags interval; }
  set essenciais6 { type ipv6_addr; flags interval; }
  set portas_ssh { type inet_service; }
  set banidos4 { type ipv4_addr; flags timeout; size 65536; }
  set banidos6 { type ipv6_addr; flags timeout; size 65536; }
  set saida4 { type ipv4_addr; flags timeout; size 4096; }
  set saida6 { type ipv6_addr; flags timeout; size 4096; }
  set portas_tcp { type inet_service; flags timeout; size 256; }
  set portas_udp { type inet_service; flags timeout; size 256; }
  set isolamento { type nf_proto; flags timeout; }
  chain entrada { type filter hook prerouting priority -150; policy accept;
    iif lo accept
    fib daddr type local tcp dport 11434 counter drop
    ip saddr @admins4 accept
    ip6 saddr @admins6 accept
    ip daddr @saida4 counter drop
    ip6 daddr @saida6 counter drop
    ct direction reply accept
    ip saddr @banidos4 counter drop
    ip6 saddr & ffff:ffff:ffff:ffff:: @banidos6 counter drop
    fib daddr type local tcp dport @portas_ssh accept
    fib daddr type local tcp dport @portas_tcp counter drop
    fib daddr type local udp dport @portas_udp counter drop
    meta nfproto @isolamento meta l4proto != ipv6-icmp counter drop
  }
  chain saida { type filter hook output priority 0; policy accept;
    oif lo tcp dport 11434 meta skuid != { 0, 998 } counter reject with tcp reset
    oif lo accept
    ip daddr @admins4 accept
    ip6 daddr @admins6 accept
    ip daddr @saida4 counter drop
    ip6 daddr @saida6 counter drop
    meta nfproto @isolamento ct direction original ip daddr @essenciais4 accept
    meta nfproto @isolamento ct direction original ip6 daddr @essenciais6 accept
    meta nfproto @isolamento ct direction original meta l4proto != ipv6-icmp counter drop
  }
}
```

Regras de uso:

- Nunca tocar em `ip filter` (ufw), nunca `nft flush ruleset`, nunca escrever `/etc/nftables.conf`.
- Nada persistido no sistema. A fonte da verdade é o diário. Na partida: uma transação `add table; delete table; table {…}` já com os elementos e o tempo restante.
- Escalada de prazo: `delete element` + `add element` na mesma transação. Como o script é atômico e apagar elemento ausente falha, se a transação falhar tenta-se só o `add element`; depois confere-se com `get element`.
- Conferência: `nft get element` (0 presente, 1 ausente).
- Todo script de `nft -f -` passa por validador de linhas com gramática fechada; IP via `ipaddress`; duração de lista fixa.
- IPv6: banir o /64.
- Banimento só por evidência com conexão TCP completa (falha de autenticação do sshd, requisição HTTP). Nunca por SYN, UDP ou linha "UFW BLOCK".
- Sem `nft` ou sem os módulos do kernel: `capacidades.firewall=false`, ações de rede viram alerta "não consegui bloquear". Sem segundo backend na versão 1.

## Anexo B. Unidade systemd

Um processo root endurecido (dois processos não barram nenhum ataque a mais no nosso modelo e dobram as peças que quebram).

```
Type=notify  WatchdogSec=180  Restart=always  OnFailure=guardiao-falha.service
ExecStart=/usr/bin/python3 -E -s -B -m guardiao --config /etc/guardiao/config.json vigiar
WorkingDirectory=/opt/guardiao
NoNewPrivileges=yes
CapabilityBoundingSet=CAP_NET_ADMIN CAP_KILL CAP_DAC_READ_SEARCH CAP_DAC_OVERRIDE CAP_FOWNER CAP_CHOWN CAP_SYS_PTRACE
ProtectSystem=full  ProtectHome=read-only  PrivateTmp=no
ProtectKernelTunables=yes  ProtectKernelModules=yes  ProtectControlGroups=yes
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6 AF_NETLINK
RestrictNamespaces=yes  MemoryDenyWriteExecute=yes  SystemCallFilter=@system-service
UMask=0077  MemoryMax=400M  CPUQuota=40%  TasksMax=64
```

- `PrivateTmp=no` de propósito: com ele o guardião veria um `/tmp` vazio.
- Pastas de upload sob `/home` entram por drop-in `ReadWritePaths=` gerado na instalação.
- Drop-in do Ollama: `CPUQuota`, `OLLAMA_NUM_PARALLEL=1`, `OLLAMA_NO_CLOUD=1`, `OLLAMA_HOST=127.0.0.1`.
- Com o daemon rodando, a linha de comando e o Telegram deixam pedidos em `/var/lib/guardiao/pedidos/` (um único escritor). Exceção: `soltar-tudo`.
- Binários por caminho absoluto, `env={"LC_ALL": "C", "PATH": …}`.

## Anexo C. Contratos de dados

```python
GRAVIDADES = ("info", "baixa", "media", "alta", "critica")
VEREDITOS  = ("passou", "falhou", "nao_se_aplica", "erro")
MODOS      = ("parado", "observar", "contencao", "proteger")

Fato(tipo, chave, dados: dict, quando: str, fonte: str, hostil: tuple[str, ...] = ())
Fotografia(quando, boot_id, fatos: dict[str, list[Fato]], erros: dict[str, str])
Resultado(id, veredito, gravidade, encontrado, esperado, detalhe="")
Evento(id, detector, quando, gravidade, entidade: dict, resumo: dict, hostil: dict, impressao, fatos: tuple)
Acao(id, tipo, alvo: dict, parametros: dict, evento, origem)      # origem: regra | regra+cerebro | dono
Decisao(evento, gravidade_regra, gravidade_final, passos, acoes, aviso, origem)
Parecer(permitida: bool, regra: str, acao: Acao)

Leitor.rodar(nome, **args) -> Saida;  .ler(caminho, max_bytes, seguir_link=False);  .listar;  .estado;  .link
Efeitos(sistema, permitidos: frozenset).rodar(nome, entrada=None, **args);  .sinalizar(pid, inicio, sinal)
coletores.coletar(leitor, quais, agora) -> Fotografia
checklist.executar(foto, base, cfg) -> list[Resultado]            # nenhuma verificação executa comando
vigia.detectar(foto, base, historico, cfg, agora) -> list[Evento] # detectores puros
Cerebro.perguntar(pergunta_id, dados, alto_impacto=False) -> Resposta | None   # None = regra fixa
roteiros.decidir(evento, cerebro, cfg) -> Decisao
politica.avaliar(acao, ctx) -> Parecer
Executor.aplicar(acao) -> str;  .desfazer(id);  .conciliar();  .acionar_disjuntor(motivo)
```

- `gravidade_final = min(max(regra, llm), regra + 1)`. Ação irreversível exige regra de gravidade alta ou maior.
- `hostil` marca os campos controlados por terceiros (linha de comando, usuário tentado, URL, agente). Campo hostil nunca entra no diário.
- Identidade de processo: `/proc/pid/exe` + (pid, hora de início, `boot_id`), com pidfd. Nunca `comm` nem `cmdline`.
- Registro do diário: `{seq, ts, ciclo, registro, acao, antes, depois, motivo, anterior}`, onde `anterior` é o sha256 da linha anterior. Valores de `registro`: `intencao`, `feito`, `falhou`, `incerto`, `divergente`, `desfeito`, `expirado`, `reaplicado`, `negado`, `faria`, `disjuntor`, `retomada`, `modo`, `base_aprovada`.
- Config com faixas rígidas: `limiar_falhas` de 3 a 30; primeiro bloqueio de até 24 h, teto de 7 dias; `bloqueios_hora` até 300; prefixo de administrador não mais largo que /8; `ollama.url` só em loopback.
- Registros do SSH: só entradas do journald com `_SYSTEMD_UNIT` em {`ssh.service`, `sshd.service`}, `_UID=0` e `_EXE` do sshd; IP extraído por expressão ancorada no fim da linha. Nunca ler `auth.log`.
- Catálogo de verificações: funções Python puras (cerca de 60% por fábricas de uma linha, como `sysctl_igual`, `sshd_opcao`, `permissao_max`), com título, gravidade, motivo e passos de correção em `catalogo/verificacoes.json`. Teste exige correspondência de um para um.

## Anexo D. Catálogos da versão 1

**Verificações (cerca de 100).** ATU atualizações (6) · SSH pela configuração efetiva (10) · FW firewall (8) · POR portas e serviços expostos, incluindo bancos, caches e painéis (6) · CON contas e privilégios (9) · ARQ arquivos e permissões (9) · KER kernel e rede (13) · LOG registros e relógio (6) · INT proteção contra intrusão (3) · PER agendamentos e persistência (6) · WEB uploads, arquivos sensíveis e `wp-config.php` (3) · DOC API e grupo do Docker (2) · TLS certificados (3) · BKP backup (2) · GUA o próprio guardião e o Ollama (14).

**Detectores (38).**

| Grupo | Detectores | Resposta automática |
|---|---|---|
| DAC acesso | Força bruta SSH (8 falhas em 10 min), força bruta distribuída, entrada após rajada, administrador de IP novo, root por senha, abuso de sudo, sessão em conta de serviço | Bloquear IP; encerrar sessão |
| DPO portas | Porta pública nova; serviço local que virou público | Fechar porta por 24 h |
| DCO contas | Usuário novo, UID 0 novo, privilégio novo, conta de serviço com shell | Alerta |
| DCH chaves | Chave SSH nova; configuração efetiva do SSH mudou | Alerta |
| DPE persistência | Agendamento novo, unidade systemd nova, arquivo de inicialização alterado | Alerta (P-01 agrava) |
| DAR arquivos | Arquivo crítico alterado, SUID novo, log encolheu | Alerta |
| DPR processos | Binário em pasta temporária, binário apagado ou em memória, falso thread de kernel, shell ligado a socket, minerador, servidor web que gerou shell | Congelar; encerrar; quarentena; bloquear saída |
| DIN integridade | Firewall desligado, tabela do guardião ausente, proteção desligada, Ollama adulterado, guardião alterado, enxurrada de log, disco cheio, reinício | Recriar tabela; desligar o cérebro; reaplicar bloqueios |
| DWE web | Executável em pasta de upload; rajada de erros por IP | Quarentena; bloqueio de IP só se `web.bloqueio_automatico` |
| DIJ injeção | Texto de injeção de prompt em campo hostil | Cancela a pergunta e agrava |
| DAU auditd | Arquivo-isca lido; usuário web executou shell ou ferramenta de rede (pega processo de vida curta); arquivo sensível alterado, com autoria | Congelar processo; alerta |
| DFE ferramentas | CrowdSec baniu administrador; CrowdSec ou auditd parado; aviso novo do Lynis; arquivo do WordPress alterado ou estranho (wp-cli); arquivo casou regra de webshell (YARA-X); backup velho | Desfazer o banimento; quarentena; alerta |
| DDO Docker | Contêiner privilegiado novo, `docker.sock` montado, porta publicada fora da linha de base | Fechar porta por 24 h; alerta |

Exemplo de roteiro (binário em pasta temporária):

1. Regra: executável em `/tmp`, `/var/tmp`, `/dev/shm` ou `/run/user`, de usuário comum, não protegido. Gravidade alta.
2. Na hora: coletar evidências, congelar o processo, avisar.
3. Regra agravante: conexão de saída ativa, socket no lugar do terminal ou padrão de minerador. Vira crítica sem cérebro.
4. Ainda alta: pergunta P-01 em duas leituras trocadas. C nas duas vira crítica.
5. Crítica: encerrar, pôr o binário em quarentena, bloquear a saída para o destino. Alta: fica congelado pelo prazo (1 hora, de fábrica) ou até o dono decidir antes.

**Ações (11 automáticas, 2 do dono).** `bloquear_ip`, `desbloquear_ip`, `fechar_porta`, `bloquear_saida`, `congelar_processo`, `encerrar_processo`, `encerrar_sessao`, `quarentena_arquivo`, `coletar_evidencias`, `alertar`, `recriar_tabela`; `isolar_servidor` e `soltar_tudo` só por comando do dono.

Os catálogos completos, com id, título, gravidade e passos de cada item, saem em `guardiao/catalogo/*.json` e na documentação gerada.

## Anexo E. Aceitação por tarefa

| Tarefa | Critérios principais |
|---|---|
| T0 | Schema e validador concordam nas faixas; `Efeitos` recusa tudo em observar e parado; diário encadeado acusa linha alterada; recuperação por `.bak` cai em contenção; rota fora da lista não sai; token canário nunca aparece; Ollama só em loopback e sem proxy; código compila em 3.10; a classe Base falha se o teste tocar `subprocess`, sinais ou rede reais |
| T1 | Fatos válidos no schema; erro de um coletor não derruba os outros; campos hostis marcados; limites de tempo e tamanho; `authorized_keys` sem seguir link e só com impressão digital |
| T2 | Filtro por campos confiáveis; nomes de usuário hostis não enganam; linha forjada ignorada; cursor persistido; teto de linhas; rotação por inode; nunca X-Forwarded-For |
| T3 | Um para um entre catálogo e funções; fato ausente dá `erro`, nunca `passou`; passos com aviso de trancamento onde cabe |
| T4 | Validação estrita; duas tentativas e depois `None`; leitura trocada com a regra da mais branda; cache; orçamento; impressão digital diferente desliga; modelo "sempre A" reprova |
| T5 | Detectores puros; regra absoluta não é silenciada pela linha de base; a base só muda por aprovação |
| T6 | Todo detector tem roteiro; LLM sobe um degrau e nunca desce; todas as negações do Anexo F, com registro `negado` |
| T7 | Intenção, efeito, conferência e registro; disjuntor após 2 erros; observar com zero efeitos; teste com `nft` real em rede isolada; processos reais; ataques de symlink na quarentena |
| T8 | Só o dono; comandos antigos descartados; conflito de bot gera alerta; texto hostil saneado e rotulado; senha mascarada |
| T9 | Dia simulado: (1) observar só registra "faria"; (2) proteger bloqueia 1 h e depois 24 h, e nega o IP do administrador; (3) linha forjada ignorada; (4) PHP em upload vai para quarentena e `desfazer` restaura idêntico; (5) processo em `/tmp` com shell em socket é congelado, julgado e encerrado; (6) o mesmo com o Ollama fora do ar; (7) dois erros de `nft` ligam o disjuntor; (8) reinício reaplica o tempo restante; (9) comandos do Telegram, estranho ignorado; (10) arquivo PARAR |
| T10 | README no estilo Faz, Nunca faz, aviso honesto; instalação por um comando; `PrivateTmp` ausente da unidade |
| T11 | Todo vetor de abuso e todo caminho de trancamento tem teste |

## Anexo F. Caminhos de trancamento e abuso, com a trava de cada um

| Caminho | Trava |
|---|---|
| Banir o IP do dono | Regra de administradores antes de qualquer bloqueio; IP aprendido por login com chave (30 dias); primeiro bloqueio de 1 h; `/desbloquear` e `/soltar_tudo` |
| Fechar a porta do SSH | Regra de aceite do SSH antes dos bloqueios de porta; só fecha porta fora da linha de base |
| Matar o sshd ou a sessão do dono | A sessão SSH é protegida porque o pai dela é o sshd do root com o executável conferido; serviço listado só conta pelo lugar no cgroup visto desde a raiz, nunca pelo nome; processo do root nunca é morto; sessão de administrador confiável nunca é encerrada |
| Isolamento sem volta | Só por comando; prazo de até 60 min no kernel, nunca maior que o pedido mesmo com relógio errado; SSH, DNS e Telegram continuam alcançáveis |
| Erro na tabela derruba tudo | Modelo constante; todo bloqueio consulta um conjunto do guardião; conjunto vazio não bloqueia nada |
| Banir infraestrutura | Lista embutida: loopback, IPs próprios, gateway, DNS, metadados da nuvem, redes privadas, Telegram |
| Site atrás de CDN | Log web só alerta por padrão; nunca usar X-Forwarded-For |
| Rajada de bloqueios errados | Tetos por hora (para só aquele tipo e avisa o dono); disjuntor só com dois erros do próprio guardião |
| Guardião cai com bloqueios ativos | Prazo no kernel; `guardiao soltar-tudo` e `nft delete table inet guardiao` documentados para o console do provedor |
| Reinício do servidor | A tabela some (fica aberto, não trancado); o guardião reaplica só o tempo restante |
| Quarentena de arquivo legítimo | Só nas pastas configuradas; até 50 MB; teto por hora; restauração idêntica |
| Diário não grava (disco cheio) | Sem intenção gravada não há efeito; contenção e alerta |
| Comando velho do Telegram reexecutado | Identificador persistido; mensagens com mais de 120 s ignoradas |
| Usuário SSH com nome forjado para banir terceiro | IP extraído por expressão ancorada no fim da linha |
| `logger -t sshd` forjando falhas | Só entradas do journald com origem do sshd real |
| Exaustão de CPU pela fila da LLM | Orçamento, cache, fila limitada, `CPUQuota` no Ollama |
| Troca do modelo pela API sem senha do Ollama | Impressão digital fixada; porta 11434 fechada de fora e restrita por usuário no loopback |
| Injeção de prompt | Resposta de uma letra; não absolve; marcadores aleatórios; detecção por regra |
| Linha de base envenenada | Regras absolutas não são silenciadas pela base; o checklist roda antes |
| Roubo do token do Telegram | Arquivo 0600; nunca em argumento, ambiente, prompt ou erro; o ladrão não consegue mandar comandos |
| Texto do invasor dentro do alerta | Truncado, sem link ativo, rotulado "texto do invasor" |
| Symlink em upload apontando para arquivo do sistema | Sem seguir link; só arquivo regular; caminho real dentro da pasta permitida |
| Senha em linha de comando indo ao Telegram | Máscara antes de sair da máquina |
| PID reutilizado entre ver e matar | pidfd e conferência da hora de início |

## Anexo G. Adaptadores da versão 1: comando e cuidados conferidos

| Adaptador | Comando fixo | Saída | Cuidados |
|---|---|---|---|
| auditd | `ausearch -k guardiao_isca`, idem para `guardiao_sensivel` e `guardiao_exec_web`, na saída padrão (registros `type=SYSCALL … pid= … exe= … key=`); leitura incremental por `--checkpoint` (a confirmar no servidor) ou do próprio `audit.log` | Registros chave=valor | Não vem instalado no Ubuntu. O `--format csv` não serve: não traz a chave, o PID nem os argumentos. `auditctl -l` mostra `exe!=` como `exe=`: conferir a regra pela chave. Regra de isca na forma `-a always,exit -F path=… -F perm=r -F exe!=<backup> -k guardiao_isca` (a forma `-w` não aceita exclusão). `execve` só para os UIDs web, por causa do volume. LAUREL fica opcional (o apt traz versão antiga) |
| Lynis | `nice -n 19 lynis audit system --cronjob --report-file /var/lib/guardiao/lynis-report.dat --log-file /var/lib/guardiao/lynis.log` | Arquivo chave=valor (`hardening_index`, `warning[]`, `suggestion[]`) | Guardar cópia datada e comparar. Versão do apt costuma ser antiga |
| CrowdSec | `cscli decisions list -o json -l 0`; `cscli alerts list -o json --since 1h`; `cscli bouncers list -o json`; desfazer: `cscli decisions delete --ip <IP>` | JSON | `-l 0` porque o padrão corta em 100. Nunca usar `--bypass-allowlist`. Versão atual só no repositório da CrowdSec. Tabelas do bloqueador: `crowdsec` e `crowdsec6` |
| fail2ban | `fail2ban-client status`; `fail2ban-client status sshd` | Texto | Só leitura |
| wp-cli | `wp --path=<site> core verify-checksums --include-root --format=json`; `wp --path=<site> --skip-plugins --skip-themes plugin verify-checksums --all --format=json`; `… plugin list --fields=name,version,update_version,status --format=json` | JSON | Rodar como o usuário do site, nunca como root. Plugin pago sem soma vira "sem soma", não alarme. Versão 3.0.1 fixada com soma |
| YARA-X | `nice -n 19 yr scan --output-format ndjson --threads 1 --timeout 300 <regras> <arquivo>`; com `--scan-list` para a lista de `.php` recentes | NDJSON | A opção `--cpu-limit` não existe (verificado em 1.0.0 e 1.15.0). Arquivo que não casa também gera linha, com `rules` vazio. Regras que usam variáveis externas ficam de fora. Binário do GitHub, fixado com soma |
| ssh-audit | `ssh-audit -j -p <porta> 127.0.0.1` | JSON | Abre cerca de 10 conexões ao SSH local; o vigia ignora essa origem. Código 3 é sucesso com achados |
| needrestart | `needrestart -b` | Linhas `CHAVE: valor` | `KSTA` 0 é "não detectado", não "ok"; 2 e 3 são kernel pendente |
| systemd-analyze | `systemd-analyze security --no-pager <unidade>` | Texto; a nota está na última linha (`Overall exposure level`) | O `--json=short` não traz a nota geral. Não avalia contêineres |
| dpkg | `nice -n 19 ionice -c3 dpkg --verify` | 9 caracteres, marca `c` e caminho | Ignorar arquivos de configuração (`c`). Quem tem root pode adulterar as somas: é sinal, não prova |
| Docker | `docker ps -q` e `docker inspect <ids>` | JSON | Conferir `Privileged`, `CapAdd`, `PidMode`, `Mounts`, `SecurityOpt`, `PortBindings` com `HostIp` vazio ou `0.0.0.0`. O `ss` do servidor não vê sockets de dentro dos contêineres |
| Bancos | `redis-cli -h 127.0.0.1 PING`; `psql -XAt -c "select type,database,user_name,address,netmask,auth_method,error from pg_hba_file_rules"`; `mysql -B -N -e "select user,host,plugin,authentication_string='' from mysql.user"` | Texto | `NOAUTH` no Redis quer dizer "tem senha" e sai em stdout com código 0. No MySQL o `plugin` não distingue conta sem senha; vale o booleano, e conta por socket não conta. No MariaDB 10.4 ou mais novo a consulta muda. Banco em contêiner aparece como `docker-proxy` |
| Backup | `restic snapshots --json --latest 1` ou `borg list --json --last 1 <repo>` | JSON | No borg 2 o comando é `borg repo-list` |
| Spamhaus DROP | Download de `drop_v4.json` e `drop_v6.json` | NDJSON com `cidr` | Aceitar só linhas com `cidr`, até /10 (v4) e /24 (v6). Lista que toca infraestrutura (redes privadas, Telegram, NAT64, 6to4, Cloudflare, `web.cdn_redes`) é recusada inteira. Arquivo vazio ou erro mantém o conjunto antigo. Conjuntos `reputacao4` e `reputacao6` (intervalos) entram na tabela do Anexo A, com descarte depois das regras de administradores e de resposta |
| Aviso de queda | `GET https://hc-ping.com/<uuid>`, com `/fail` quando um adaptador crítico parar | HTTP 200 | O endereço fica em arquivo 0600 |
| journald (núcleo) | `journalctl -o json --no-pager --after-cursor <cursor>` | JSON por linha | Aceitar só entradas com `_UID=0`, `_EXE` do sshd (`sshd`, `sshd-session`, `sshd-auth`) e unidade do SSH; `_UID=0` é o campo que separa o sshd verdadeiro de um rodado por usuário comum. Cursor inexistente devolve o diário inteiro: teto de linhas e conferência de data. No OpenSSH 9.8 ou mais novo as mensagens vêm de `sshd-session`. Com `ssh.socket`, a porta real está no `ss` |

Ajustes no Ollama conferidos na fonte: `think: false` passou a significar "menor nível de raciocínio" desde a 0.40.17, então o campo `thinking` pode vir preenchido; só conta como falha a resposta vazia ou inválida. `logprobs` existe desde a 0.12.11, mas não está na documentação atual: o `avaliar-modelo` testa e só usa se funcionar.
