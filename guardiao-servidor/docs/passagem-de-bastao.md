# Guardião do Servidor: passagem de bastão

Estado em 11/12/2026, versão 1.2.0. Este documento é para quem vai **continuar o projeto daqui em diante**: desenvolver, testar, empacotar e acompanhar o servidor. Ele diz o que é o projeto, onde está cada coisa, como se trabalha nele, o que está pronto, o que foi decidido pelo dono e o que falta fazer, em ordem de prioridade.

Não há segredo neste documento, nem endereço de servidor, nem nome de site. Quem opera o servidor já tem esses dados.

## 1. O que é

Um "guardião" que roda dentro de um servidor Linux (Ubuntu ou Debian) e faz três coisas: confere as proteções do servidor (checklist), vigia portas, processos, logins, arquivos e registros (vigia), e bloqueia ameaças sozinho (ações), avisando o dono pelo Telegram. Há também um painel no navegador.

**Princípio central.** O código faz o trabalho de forma previsível. O modelo de IA (um modelo pequeno do Ollama, na mesma máquina) só responde perguntas fechadas, com uma letra.

1. A IA nunca escolhe nem digita comando. Todo comando é fixo no código, sem shell, com parâmetros validados.
2. A IA nunca devolve IP, PID nem caminho. O alvo de qualquer ação vem do código.
3. A IA pode agravar um caso em no máximo um degrau. Nunca absolve o que uma regra condenou.
4. Se a IA falhar, demorar ou responder fora do formato, vale a regra fixa. O Guardião funciona sem IA.
5. Texto escrito por terceiros (linha de comando, linha de log, nome de arquivo, agente do navegador) é "hostil": só vai em campo marcado como hostil, nunca no diário, e passa por detecção de injeção antes de chegar à IA.
6. Toda ação de rede tem prazo no kernel e se desfaz sozinha. Há listas de "nunca bloquear", tetos por hora e disjuntor.

O desenho completo e os motivos estão em `docs/projeto.md`. Leia esse arquivo antes de mudar qualquer regra de segurança.

## 2. Onde está tudo

| O quê | Onde |
|---|---|
| Código, testes e documentos | pasta `guardiao-servidor/` do repositório do dono no GitHub (privado) |
| Ramo de trabalho | `ccr-78b9b493-vtovvk` (cerca de 120 commits, confira com `git log`; tudo o que está descrito aqui está nele) |
| Pull request | nº 3, em rascunho; a descrição resume o histórico |
| Versão | `1.2.0`, em `guardiao/__init__.py` |
| Pacote entregue ao dono em 11/12 | `guardiao-servidor-1.2.0.tar.gz`, SHA-256 `835eef786daaaa746ceb6d228670b08f19411350300a0eb6a00b178feafb9378`, 1.426.820 bytes |
| Roteiro entregue junto | `ROTEIRO-ATUALIZACAO-1.2.md` (é o `docs/atualizacao-1.2.md` com a seção 8 preenchida) |

O pacote é a árvore inteira de `guardiao-servidor/` naquele commit: código, testes, documentos e scripts. Quem tem o pacote tem o projeto todo, menos o histórico do git. Este documento foi escrito depois do pacote e não está dentro dele: está no ramo.

O código é do dono do servidor e não tem licença declarada. Não publique. A outra pasta do repositório (`automacao-pricelabs/`) é de outro projeto do dono e nunca entra em pacote.

No servidor instalado: programa em `/opt/guardiao`, config em `/etc/guardiao/config.json`, segredos em `/etc/guardiao/segredos` (só root), dados em `/var/lib/guardiao`, painel em `127.0.0.1:8787` com a pasta de troca `/run/guardiao-painel`.

Para operar o servidor, o guia é `docs/operacao.md` (seção 5: "Mudei o config, e agora?" e "O guardião caiu"). Reiniciar: `sudo systemctl restart guardiao`. Registros: `sudo journalctl -u guardiao -n 50`. Situação: `sudo guardiao status`. Desinstalar: `instalacao/desinstalar.sh` e `instalacao/LEIA.md`. As ferramentas externas que o Guardião usa no servidor, e o que cada uma faz de verdade, estão em `docs/fatos-verificados.md` e na seção 6 de `docs/projeto.md`.

## 3. Mapa do código

```
guardiao-servidor/
  README.md                 para o dono leigo: o que faz, o que nunca faz, aviso honesto, comandos
  config.exemplo.json       exemplo completo do config
  guardiao/
    principal.py            Ambiente (relógio, sorteio, pastas, pedidos)
    tempo.py                instantes em UTC e durações; com principal.py e painel/servidor.py, os únicos lugares que leem o relógio
    segredos.py             token do Telegram e endereço do aviso de queda (arquivo do root, modo 0600; nunca impressos)
    cli.py, __main__.py     os 25 comandos (python3 -m guardiao --help)
    laco.py                 o ciclo do vigia: coleta, detecta, decide, age, avisa, publica para o painel
    comandos.py             comandos do dono (parar, modo, desfazer, aprovar base, aplicar config...)
    config.py               especificação declarativa do config, com faixas rígidas e padrões
    modelos.py              contratos de dados (Fato, Fotografia, Evento, Acao, Decisao, Resultado) e leitura dos catálogos
    estado.py               estado atômico e diário encadeado por hash
    sistema.py              ÚNICO lugar com subprocess e sinais (tabelas fixas de leituras e de efeitos)
    rede.py                 ÚNICO lugar com rede (Telegram, Ollama em loopback, listas)
    higiene.py              saneamento de texto, IPs, caminhos, máscaras de senha, detecção de injeção de prompt
    politica.py             a trava final de toda ação (nunca bloquear, tetos, disjuntor, modo)
    roteiros.py             evento -> decisão (gravidade final, passos, ações), funções puras
    fotografia.py           junta os fatos de um ciclo
    ia.py                   listas fixas e funções puras das defesas contra ataques com IA
    iscas_ia.py             comando iscas-ia (chaves de IA falsas vigiadas)
    catalogo/               fatos.json, detectores.json, verificacoes.json, acoes.json, perguntas.json, casos_de_ouro/
    coletores/              14 coletores: leem o sistema pelo Leitor e produzem fatos
    adaptadores/            12 adaptadores de ferramentas prontas (auditd, lynis, crowdsec, wp-cli, yara-x...)
    checklist/              106 verificações em 16 categorias (um módulo por categoria)
    vigia/                  linha_de_base.py, correlacao.py (memória e silêncio de repetição), contexto.py, detectores/
    cerebro/                cliente do Ollama, perguntas fechadas, fila, avaliação do modelo
    acoes/                  firewall (nftables), processos, arquivos (quarentena), evidências, desfazer
    alertas/                telegram.py, mensagens.py, relatorio.py
    painel/                 processo web separado e sem poderes (servidor, api, autenticação, conversa, formulário, tela estática)
  schemas/                  JSON Schema dos contratos
  instalacao/               instalar.sh, desinstalar.sh, gerar_config.py, unidades do systemd, regras do auditd, ajuste do Ollama
  teste-vps/                scripts numerados para servidor real (retrato, instalar, conferir, ensaio, ataques de mentira, atualizar, Ollama local, empacotar)
  tests/                    bateria unittest (2.936 testes), simuladores, amostras; tests/e2e/ tem o teste do painel no navegador
  docs/                     ver a seção 4
```

Os catálogos JSON são a fonte da verdade. Há testes de costura um para um: todo item de catálogo tem função, e toda função tem item. Ao criar um detector, uma verificação, um tipo de fato ou uma chave de config, comece pelo catálogo e pelo schema.

Caminho de um detector novo: item em `catalogo/detectores.json`; função no módulo do grupo em `guardiao/vigia/detectores/` (grupo novo entra em `_GRUPOS`, no `__init__.py` da pasta); teste do grupo em `tests/`; frase e rótulos em `alertas/mensagens.py`; orientação ao dono em `docs/operacao.md`, seção 1. O passo a passo está em `docs/guia-do-construtor.md`, seção 3.

## 4. Mapa dos documentos

| Arquivo | Para quê |
|---|---|
| `docs/projeto.md` | o desenho aprovado: princípios, camadas, travas, ferramentas, riscos, anexos |
| `docs/contratos.md`, `docs/fase2.md`, `docs/fase3.md`, `docs/infra.md` | contratos entre módulos, assinaturas, simuladores |
| `docs/guia-do-construtor.md` | como escrever coletor, verificação, detector, ação e teste. Atenção: o guia é da 1.0; não cita o grupo DIA, `guardiao/ia.py` nem as exceções de arquitetura do painel. Para essas partes, a fonte é `tests/test_arquitetura.py` |
| `docs/fatos-verificados.md` | o que as ferramentas externas fazem de verdade (conferido na fonte) |
| `docs/operacao.md` | guia do dono: comandos, alertas, config, emergência; a seção 9 trata das defesas de IA |
| `docs/ameacas.md` | o que é coberto, o que não é, limites conhecidos |
| `docs/ataques-com-ia.md` | estudo de 63 tipos de ataque com IA, com fontes, e o que entrou no programa |
| `docs/painel.md`, `docs/painel-acesso.md` | desenho e contratos do painel; como instalar e abrir (túnel SSH) |
| `docs/teste-vps.md` | roteiro da instalação e do teste da 1.0 num servidor real |
| `docs/atualizacao-1.2.md` | roteiro da atualização da 1.0 para a 1.2 num servidor já instalado |
| `tests/e2e/LEIA.md`, `instalacao/LEIA.md` | teste do painel no navegador; notas do instalador |

## 5. Como se trabalha no projeto

**Requisitos.** Python 3.10 a 3.13, só biblioteca padrão. Identificadores em português sem acento. Todo módulo começa com `from __future__ import annotations`. Testes com `unittest`.

**Rodar a bateria inteira** (de dentro de `guardiao-servidor/`, nas duas pontas de versão):

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests -t .
PYTHONDONTWRITEBYTECODE=1 python3.10 -B -m unittest discover -s tests -t .
```

Hoje: `Ran 2936 tests`, `OK`, nas duas. Leva cerca de um minuto e meio. Alguns testes só rodam como root e outros se pulam conforme a máquina. Os testes que tocam firewall ou processo de verdade rodam em rede isolada (`unshare -n`) ou em processos filhos próprios.

**Teste do painel no navegador:** `tests/e2e/LEIA.md` (Playwright, modo demonstração). O número de passos depende das telas e dos tamanhos; na última rodada foram 32, sem falhas. Esse resultado não fica registrado no repositório.

**Regras de arquitetura**, cobradas por `tests/test_arquitetura.py` lendo o código por AST:

- `subprocess` e sinais só em `sistema.py`;
- rede só em `rede.py` (e `painel/servidor.py`, o servidor web do painel; `sistema.py` pode usar `socket` só para avisar o systemd);
- relógio e sorteio só em `principal.py`, `tempo.py` e `painel/servidor.py`;
- nunca `shell=True`, `eval`, `exec`, `pickle`, `os.system`, `importlib`;
- classe de teste que toca processo, sinal ou rede de verdade declara `REAL = True`.

A lista completa (inclusive o que é proibido por ser de Python 3.11 em diante) está em `tests/test_arquitetura.py` e na seção 0 de `docs/guia-do-construtor.md`.

**Outros testes que mordem com frequência:**

- `tests/test_comandos_citados.py`: todo comando `guardiao ...` citado em documento tem de existir;
- `tests/test_contratos.py`: schema, validador, exemplo e formulário do painel têm de concordar;
- `tests/test_teste_vps.py` e `tests/test_instalacao.py`: os scripts de `teste-vps/` e o instalador são testados com substitutos (variáveis `GT_*`), em pasta temporária.

**Nunca rode `instalacao/instalar.sh` de verdade numa máquina de desenvolvimento.** Ele cria conta, unidades do systemd e mexe em `/opt`, `/etc` e `/var/lib`.

**Método usado até aqui, e que deu resultado:**

1. escrever o contrato antes (catálogo, schema, frases fixas);
2. construir com roteiro numerado e detalhado;
3. mandar verificar por revisores independentes que ATACAM o que foi feito, com reprodução rodada de verdade (nunca suposição);
4. cada achado vira teste de regressão que falha antes do conserto;
5. rodar a bateria inteira nas duas versões;
6. só então empacotar.

Texto para o dono: português do Brasil, frases curtas, sem jargão. Documento não promete o que o código não faz.

**Montar um pacote para entrega** (da raiz do repositório, com a árvore limpa e tudo registrado):

```sh
git archive --format=tar.gz --prefix=guardiao-servidor/ -o guardiao-servidor-X.Y.Z.tar.gz HEAD:guardiao-servidor
sha256sum guardiao-servidor-X.Y.Z.tar.gz
```

Grave o pacote fora da árvore do repositório. Depois: extrair numa pasta vazia, rodar a bateria inteira de dentro do pacote extraído, e gerar a cópia de entrega do roteiro (`ROTEIRO-ATUALIZACAO-1.2.md`, também fora do repositório) trocando os três marcadores da seção 8 de `docs/atualizacao-1.2.md` (`@@ARQUIVO@@`, `@@SHA256@@`, `@@TESTES@@`) pelo nome do arquivo, pela soma e pelo total de testes. Confira que nenhum dos três marcadores sobrou na cópia. A cópia de dentro do pacote fica com os marcadores, de propósito: o roteiro manda parar se os vir. Entregue ao dono o pacote, a soma e a cópia do roteiro.

## 6. Números de hoje

- 62 detectores em 14 grupos: DAC acesso, DPO portas, DCO contas, DCH chaves e SSH, DPE persistência, DAR arquivos, DPR processos, DIN integridade, DWE web, DIJ injeção de prompt, DAU auditd, DFE ferramentas, DDO Docker, DIA ataques com IA.
- 106 verificações em 16 categorias: ATU, SSH, FW, POR, CON, ARQ, KER, LOG, INT, PER, WEB, DOC, TLS, BKP, GUA, IA.
- 81 tipos de fato, 14 coletores, 12 adaptadores, 13 tipos de ação, 4 perguntas fechadas (P-00 a P-03), 25 comandos.
- 2.936 testes. Cerca de 31,8 mil linhas de Python no programa, 37,6 mil nos testes e 5,8 mil na tela do painel.

## 7. O que está pronto, por versão

**1.0 (base).** Coletores, adaptadores, checklist, vigia, cérebro, roteiros, política, ações, alertas, laço, linha de comando, instalador e documentos. Passou por auditoria adversarial em várias rodadas (45 caminhos de ataque, dado hostil de ponta a ponta). Foi instalada num servidor real em modo observar e observada por 24 horas.

**1.1 (painel no navegador).** Processo separado, sem poderes, só em `127.0.0.1`, com senha, sessão e proteção contra pedido forjado. Mostra o que o Guardião vigia, com sinais vitais por segundo; permite configurar por formulário e conversar por um quadro flutuante. Tudo o que afrouxa a proteção só vale depois de confirmado por outro canal (código no Telegram do dono ou `sudo guardiao painel-confirmar`). Verificado com cerca de 170 ataques; 20 achados corrigidos.

**1.2 (defesas contra ataques com IA e atualização de servidor).**

- 12 detectores DIA, 6 verificações IA, comando `iscas-ia`, seção `ia` no config, quadro "IA no servidor" no painel. Duas rodadas de verificação (cerca de 640 ataques); 24 achados corrigidos.
- Atualização de servidor já instalado: `teste-vps/8-atualizar.sh` (só em modo observar; cópia de antes; confere o config com o programa novo antes de mexer; compara firewall, portas, contêineres, config e linha de base), `8b-conferir-atualizacao.sh` (só leitura) e `8c-ollama-local.sh` (Ollama só em `127.0.0.1`, com confirmação e com desfazer). Três rodadas de revisão com ensaio do zero.
- Provado em simulação: os dados gravados pela 1.0 (estado, diário, memória, linha de base, config) carregam na 1.2 sem perda e sem mudar o modo.

**O que NÃO está provado em servidor real:** o painel, as defesas da 1.2, o script de atualização, o Ollama só local, as iscas, o Telegram de ponta a ponta e um modelo do Ollama aprovado nas perguntas. O instalador da 1.2 nunca rodou de verdade; só com substitutos de teste.

## 8. Situação do servidor de teste

- Versão 1.0.0 instalada em modo **observar**, com todas as perguntas do instalador respondidas "não" (sem kit, sem ajuste do Ollama).
- Linha de base aprovada pelo dono. Firewall igual antes e depois; a tabela do Guardião não existe em observar. O ensaio do firewall foi dispensado pelo dono.
- Modelo `qwen3:4b` avaliado: 73%, 72% e 88% nas perguntas P-01, P-02 e P-03. O limiar é 90%, então nenhuma foi liberada e o cérebro só responde a P-00 (prontidão). O Guardião está funcionando só com as regras fixas.
- Achado do servidor real, já corrigido: o instalador registrava o IP da sessão SSH como administrador mesmo com a resposta "não".
- Um laboratório isolado (namespaces e uma máquina virtual) provou, com a 1.0: bloqueio real de porta nova com tráfego de verdade e reversão; congelar, retomar e encerrar processo; 8 de 8 testes de nftables; detecção e bloqueio pelo serviço completo em 17 a 38 segundos em máquina virtual emulada.

## 9. Decisões do dono que valem

1. O servidor fica em modo **observar**. Ligar a proteção (`modo proteger`) é decisão dele, mais adiante.
2. Nada no firewall por enquanto. O ensaio do firewall não foi feito.
3. O **Ollama passa a ser usado só de forma local** (`127.0.0.1`). O caminho é o `8c-ollama-local.sh`, que muda só o endereço. O ajuste completo do instalador (dois núcleos, uma pergunta por vez, um modelo na memória) vai além do que ele pediu e continua recebendo "não".
4. Ele quer o painel.
5. Senha, token e chave nunca vão para conversa, relatório nem pacote. A senha do painel só ele digita.
6. Ficaram "para depois", por decisão dele: trocar o token do Telegram (pode ter sido visto por terceiros durante o teste), retirar a chave SSH temporária criada para o acompanhamento do teste, o ensaio do firewall.
7. Quem constrói segue roteiro detalhado e passa por revisão independente; ele acompanha por relatórios em linguagem simples.

## 10. O que falta fazer, em ordem

**A ordem combinada com o dono:** primeiro a atualização do servidor (item A), com a hora combinada com ele; depois as novas baterias de teste com a 1.2.0; na segunda-feira, a análise de tudo (seção 12); e só então os consertos do item B, num pacote novo. Avaliar outro modelo (item D) só depois do Ollama só local. O dono recebe relatórios em linguagem simples, na conversa que ele abrir.

### A. Atualizar o servidor para a 1.2.0

Seguir `ROTEIRO-ATUALIZACAO-1.2.md` ao pé da letra. Pontos que não podem ser esquecidos:

- combinar a hora com o dono: depois de trocar o programa, o alerta crítico "Código, config ou unidade do guardião alterados" se repete a cada 15 minutos até a linha de base nova ser aprovada; por isso todas as mudanças vêm antes e a aprovação é uma só, no fim;
- o Ollama só local é aplicado só com o "sim" do dono diante da lista de quem usa; programa em contêiner deixa de alcançar o Ollama;
- nunca usar `--sim` no instalador; nunca responder "sim" ao ajuste completo do Ollama; não isolar o servidor durante a atualização mesmo que um alerta sugira.

### B. Pedidos do relatório do laboratório isolado (ainda NÃO tratados)

Nada disto entrou na 1.2.0. São o primeiro trabalho da próxima versão.

**A análise completa do dossiê foi feita em 14/12 e está em `docs/analise-laboratorio-2026-12-14.md`**: cada afirmação conferida contra as saídas brutas, a causa de cada defeito reproduzida nas versões 1.0.0 e 1.2.0, e o conserto com o teste de aceite (seção 4 daquele documento). Comece por ela. As notas abaixo são o resumo anterior à análise.

O relatório e o dossiê do laboratório (`guardiao-bateria-isolada-2026-12-11.zip`, com o `RELATORIO-CLAUDE.md` e os programas de reprodução) NÃO estão no repositório: estão com o dono e com quem rodou o laboratório. Tenha os dois em mãos antes de começar. Testes que cobrem cada trecho hoje: `tests/test_politica.py` e `tests/test_politica_propriedade.py` (itens 1 e 5), `tests/test_vigia_correlacao.py` (item 2), `tests/test_detectores_din.py` (item 3) e `tests/test_detectores_dpe.py` (item 4).

1. **Porta da linha de base que mudou de alcance (DPO-02).** O detector vê o serviço que era local e virou público e pede o fechamento; a política nega com o motivo `porta_da_base` (`guardiao/politica.py`, função `_regra_portas`; o conjunto `portas_base` guarda só protocolo e porta, sem o alcance). O desenho original promete fechar "serviço que virou público". Caminho provável: a proteção da linha de base valer só para a porta aprovada já com alcance público. Preservar SSH, serviços essenciais e acesso local. Critério de aceite do laboratório: repetir a mudança de alcance com tráfego do cliente e de controle.
2. **Alertas repetidos.** Em 24 horas no servidor real: DPE-02 408 eventos (17 impressões), DIN-05 94 (uma impressão), DAR-01 25, DCH-01 24, DIN-08 23, DWE-02 15. Hoje o mesmo evento volta depois de 1 hora (15 minutos se crítico), para sempre, enquanto a situação durar (`guardiao/vigia/correlacao.py`: `SILENCIO_S`, `SILENCIO_CRITICO_S`, função `filtrar`). A 1.2 só alongou o silêncio de seis detectores DIA (`SILENCIO_POR_DETECTOR`). Falta o desenho geral: silêncio crescente para situação que persiste (por exemplo 1 h, 6 h, 24 h; crítico 15 min, 1 h, 6 h, 24 h), com regra clara de resolução e reincidência (o evento some quando o detector pôde avaliar e não o emitiu; se voltar, avisa de novo), sem deixar um evento crítico novo calado. Documentar quando há novo aviso. Lembrar que os detectores têm cadências diferentes (10 s, 60 s, 15 min, diária, noturna).
3. **"O servidor reiniciou" 23 vezes sem reinício (DIN-08).** Causa confirmada em 11/12 com experimento (sem conserto ainda): `guardiao/fotografia.py` (`boot_id`) grava na memória do vigia o identificador do boot sem hífens; o fato `maquina` (`guardiao/coletores/maquina.py`) traz o texto cru, com hífens; `detectar_din_08` (`guardiao/vigia/detectores/din.py`) compara os dois e acha diferença em todo ciclo. O silêncio de 1 hora deixa passar cerca de 23 avisos por dia. O fato `reinicio` do coletor `diario_sistema` normaliza os dois lados e não é a causa. Os testes passam porque o teste do DIN-08 monta o fato e a memória à mão, com valores sem hífens, sem passar pelo coletor. Escreva o teste de regressão com o coletor e um identificador com hífens antes de consertar. Em modo proteger esse detector também pede `recriar_tabela`.
4. **DPE-02 com 17 unidades persistentes.** Causa provável achada na análise de 14/12 e reproduzida: o detector compara `exec_start`, que é campo hostil, com uma linha de base gravada sem campos hostis; toda unidade com comando parece alterada para sempre. Falta confirmar no pacote das 24 horas. Os campos comparados são `tipo`, `caminho`, `origem`, `exec_start`, `habilitada`, `sha256` e `usuario` (`guardiao/vigia/detectores/dpe.py`). Suspeitas: unidades transitórias (por exemplo as que o Docker cria por contêiner) ou unidades criadas depois da aprovação.
5. **Bloqueio por origem com prova de tráfego.** No laboratório a política recusou porque as faixas de endereço reservadas para documentação são tratadas como protegidas. Usar, só dentro do namespace isolado e sem rota, uma origem elegível; não mudar as exceções de produção para o teste passar. Medir também a expiração natural do bloqueio e a entrega no Telegram de verdade.
6. **Regressão depois das mudanças:** repetir DPO-01, DPO-02, DAC-01, os três casos de processo, a suíte de nftables e os controles da política, com versão, hora, casos pulados e motivo de cada recusa.

### C. Pendências menores conhecidas

- `schemas/diario.schema.json` não descreve os registros de `eventos.jsonl` (`evento` e `decisao`); já era assim na 1.0.
- "Quem usa a IA local" (`cliente_ia`) não enxerga programa dentro de contêiner: o servidor só vê as conexões do próprio sistema. O `8c-ollama-local.sh` contorna lendo o registro do Ollama.
- DIA-12 não vê o caso de baixar num passo e executar em outro; outros detectores cobrem parte (programa em pasta temporária, conta de site rodando shell).
- Os detectores por nome (ferramenta, agente, serviço de IA) são dribláveis por quem renomeia o programa. Está declarado em `docs/ameacas.md`.
- O painel tem um risco residual declarado: um programa dentro do servidor pode ocupar as 32 conexões e deixá-lo sem responder enquanto insistir. Não afeta o vigia.
- Depois de aprovada a linha de base, qualquer mudança no config (criar iscas, aceitar um serviço) faz o alerta crítico do próprio Guardião voltar até nova aprovação. O silêncio crescente do item B.2 reduz o incômodo; uma aprovação mais simples para mudança feita pelo próprio dono é ideia em aberto.

### D. Com o dono, quando ele decidir

- Avaliar outro modelo do Ollama (`sudo guardiao avaliar-modelo`): o atual não atingiu o limiar em nenhuma pergunta. Os casos de teste ficam em `guardiao/catalogo/casos_de_ouro/` (veja o `LEIA.md` da pasta) e o procedimento de troca está na seção 5 de `docs/operacao.md`.
- Trocar o token do Telegram e retirar a chave SSH temporária do teste.
- Ensaio do firewall (`sudo guardiao ensaio --confirmar`) e, só depois de alguns dias limpos em observar, `sudo guardiao modo proteger`.
- Corrigir os achados reais que o checklist apontar no servidor (são dele, não do programa).

### E. Ideias do desenho original ainda não feitas

Estão na seção 13 de `docs/projeto.md`: ações com confirmação pelo Telegram (travar usuário, remover chave SSH, parar serviço), adaptadores opcionais (Trivy, OpenSCAP, testssl.sh, AIDE, Falco e outros), verificações próprias de nginx, Apache e PHP, perguntas P-04 a P-06, saída de dados anômala.

## 11. Armadilhas que já morderam

1. **O instalador lia o IP da sessão por conta própria.** Corrigido; lição: o que o dono responde "não" não pode ser decidido de novo por outro pedaço do código.
2. **O instalador não copiava a pasta `instalacao/` para `/opt/guardiao`**, e os documentos mandavam rodar um script de lá. Achado só ao ler o instalador linha a linha. Lição: todo comando citado em documento precisa existir no servidor instalado, não só no pacote.
3. **Mudar algo vigiado depois de aprovar a linha de base faz o Guardião alarmar contra si mesmo.** Programa, config, unidades, conta nova, dados do Ollama. Sempre planejar: todas as mudanças, depois uma aprovação.
4. **Isca nunca pode ser lida pelo próprio Guardião.** O coletor de chaves pula as iscas antes de qualquer leitura, com o caminho normalizado; o config recusa caminho de isca com barra dobrada, `/./` ou barra no fim.
5. **Lista de nomes dá alarme falso com facilidade.** Casar pelo programa (executável, script ou pacote), nunca por pedaço de caminho ou palavra solta da linha de comando. Caminho comum de site não é sondagem.
6. **Rótulo com a palavra "segredo" seguida de dois pontos é mascarado como senha** no alerta. Há teste para os rótulos dos detectores DIA.
7. **`--sim` no instalador quer dizer "responder sim a tudo"**, não "simular". Nunca usar em servidor com Ollama em uso.
8. **Teste que depende de porta fixa falha em servidor real** se a porta estiver ocupada. Os testes sorteiam porta livre.
9. **Agente que edita arquivo inteiro por script pode apagar o trabalho de outro.** Em trabalho paralelo: arquivos separados por agente e edições pequenas.
10. **Resumo não é prova.** Todo relato foi conferido rodando a bateria e lendo o código antes de entregar; mais de uma vez o relato dizia "pronto" e havia defeito.

## 12. Compromisso em aberto

Está combinada com o dono, para **segunda-feira, 14/12/2026, às 12h de Brasília**, depois da atualização do servidor e das novas baterias, a análise completa de tudo o que ele mandou e vai mandar: o dossiê do laboratório isolado (recebido em 11/12; só a integridade foi conferida e o relatório principal foi lido), o pacote final do teste de 24 horas da 1.0 (ainda não entregue) e os resultados das novas baterias com a 1.2.0. O produto esperado é um relatório em linguagem simples (o que passou, o que falhou, o que foi consertado, o que falta provar, recomendação dos próximos passos) e, se houver consertos, pacote novo com roteiro.
