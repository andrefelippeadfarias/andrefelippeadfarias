# Análise do dossiê do laboratório isolado (versão 1.0.0)

Feita em 14/12/2026. O dossiê (`guardiao-bateria-isolada-2026-12-11.zip`, 30 arquivos) foi preparado por quem opera o servidor de teste e não está no repositório. Esta análise é uma leitura independente: cada afirmação do relatório foi conferida contra as saídas brutas, as contas foram refeitas, e cada ponto foi testado contra o código das versões 1.0.0 e 1.2.0.

**Nenhum código foi mudado por causa desta análise.** Os consertos estão especificados na seção 4, prontos para quem for implementar.

## Para o dono (leia só esta parte)

1. **O laboratório trabalhou bem e o relatório é confiável.** Das 36 afirmações conferidas, 27 se confirmaram nas saídas brutas, 6 se confirmaram com uma ressalva pequena e 3 não têm o dado bruto dentro do dossiê. Nenhuma se mostrou falsa.
2. **O que ficou provado na versão 1.0:**
   - o Guardião fecha de verdade uma porta nova, com tráfego real, e reabre quando o bloqueio é desfeito;
   - congela, retoma e encerra processo, e se recusa a agir quando a identidade do processo não confere;
   - as travas funcionam: ele se recusou a bloquear um endereço protegido;
   - o seu servidor não foi afetado durante os ensaios: mesmos contêineres, mesmo firewall, mesmos sites respondendo.
3. **O que a análise achou de errado no programa** (vale também para a 1.2.0 que você recebeu):
   - **"O servidor reiniciou" sem ter reiniciado.** É defeito. O Guardião compara o mesmo identificador escrito de dois jeitos e acha que mudou. No seu servidor isso deu 23 avisos falsos num dia.
   - **"Unidade do systemd nova ou alterada" para serviços que não mudaram.** É defeito. No seu servidor foram 408 avisos num dia, de 17 serviços. Explica dois terços de todos os avisos daquele dia.
   - **Serviço que era só interno e passou a atender para fora.** O Guardião vê e avisa, mas se recusa a fechar a porta. O desenho do projeto promete fechar. É defeito.
   - **A frase "atendido em até 10 segundos"** não é verdade em máquina lenta: na máquina virtual do laboratório levou de 20 a 32 segundos.
4. **O problema dos avisos repetidos é real e grande.** Pelas regras do programa, aquele dia gerou cerca de 612 mensagens, 158 delas com som. Com os dois primeiros defeitos consertados cairia para cerca de 180. Com a regra nova de repetição (avisar, depois em 1 hora, depois em 6, depois uma vez por dia), cairia para cerca de 50.
5. **O que continua sem prova:** o bloqueio de um invasor pelo endereço com tráfego real, o bloqueio que vence sozinho depois do prazo, o Telegram de ponta a ponta, o modelo de IA aprovado, e tudo o que é novo na 1.2.0 (painel, defesas de IA, atualização, Ollama só local).
6. **O que não chegou para esta análise:** o pacote final do teste de 24 horas e os resultados das novas baterias com a 1.2.0.
7. **Recomendação:** manter o servidor em modo observar. Fazer uma versão 1.2.1 pequena com os quatro consertos da seção 4.1, que são simples e de baixo risco, e deixar a regra nova de repetição para a versão seguinte, com mais teste.

## 1. O que foi conferido

| Parte do dossiê | Afirmações | Confirmadas | Com ressalva | Sem dado bruto no dossiê |
|---|---|---|---|---|
| Ensaios de tráfego, política e processos | 13 | 11 | 1 | 1 |
| Máquina virtual, saúde da produção, bateria de detectores | 18 | 14 | 3 | 1 |
| Alertas repetidos em 24 horas | 5 | 2 | 2 | 1 |
| **Total** | **36** | **27** | **6** | **3** |

Ressalvas e lacunas, para o laboratório:

- o "expirou em 0,8 s" do ensaio de firewall é o limite de espera configurado no cliente, não um tempo medido;
- a mediana de 19,19 s é das confirmações no cliente; com três rodadas, é só descritiva (o próprio relatório diz);
- o retrato do ambiente da máquina virtual foi tirado no meio da segunda rodada, por isso mostra uma ação valendo;
- nas amostras do servidor durante a máquina virtual há um buraco de 65 segundos, e a impressão do firewall foi calculada por um método diferente do da série anterior, sem ligação demonstrada entre as duas;
- a janela dos eventos tem 23,8 horas, não 24;
- não há saída bruta para: grupos, `no_new_privs` e namespace de montagem dos processos de teste; a conferência de soma da imagem e do pacote dentro da máquina virtual.

**O que os ensaios provam e o que não provam.** Em todos, o programa de ensaio entrega peças que em produção vêm de outro lugar: a linha de base é montada da primeira coleta, o modo proteger vem da preparação de teste, o relógio é fixo e o transporte de alerta é falso. Os testes de processos e de nftables chamam o executor direto, sem passar pela política. Fica provado o caminho detector, política, executor e kernel. Não fica provado o laço do serviço com a linha de base aprovada de verdade (isso a máquina virtual cobriu para a porta nova), nem o Telegram, nem o vencimento natural do prazo.

## 2. Os alertas das 24 horas, um por um

Contagens do arquivo `contexto-eventos-24h.json`. As contas batem com "uma situação que persiste, repetida pelo silêncio fixo": crítico a cada 15 minutos (96 por dia), não crítico a cada hora (24 por dia, por situação).

| Detector | Eventos | Situações | O que aconteceu | Classe |
|---|---|---|---|---|
| DPE-02 unidade nova ou alterada | 408 | 17 | o detector compara o comando da unidade com uma linha de base que não guarda esse campo: toda unidade com comando parece "alterada" para sempre | **defeito do programa** |
| DIN-05 código ou config do guardião alterados | 94 | 1 | o config foi editado depois de aprovada a linha de base | esperado; falta regra de repetição |
| DAR-01 arquivo crítico alterado | 25 | 2 | a chave SSH temporária (24) e o agendamento de teste (1) | esperado |
| DCH-01 chave SSH nova | 24 | 1 | a chave SSH temporária | esperado |
| DIN-08 o servidor reiniciou | 23 | 1 | identificador do boot comparado em dois formatos | **defeito do programa** |
| DWE-02 rajada de erros de um IP nos sites | 15 | 1 | episódios separados (intervalo médio de 96 minutos): provável varredor | achado do servidor |
| DPR-01 e DPR-02 processos | 8 e 7 | 8 e 7 | um é o ataque de mentira; os outros não dá para separar sem o resumo | falta evidência |
| DIN-06 enxurrada de registros | 7 | 1 | picos de registro, intermitentes | achado do servidor |
| DPE-01 agendamento novo | 1 | 1 | o agendamento de teste | esperado |

Pelas regras do programa, cada um desses eventos vira mensagem na hora: cerca de 612 no dia, 158 com som (os de gravidade alta e crítica). O teto de 30 alertas por hora quase não é atingido. Ressalva: o config só é relido quando o serviço reinicia; sem saber quando o Telegram passou a valer naquele dia, o número de mensagens que chegou de fato pode ser menor.

## 3. Tempo de reação

Os números da máquina virtual foram refeitos e batem: detecção em 16,1, 17,3 e 36,2 segundos; bloqueio confirmado no cliente em 17,4, 19,2 e 37,6 segundos; 691 e 746 sondas de controle respondidas; 125 pacotes descartados.

**Por que 16 a 36 segundos se a leitura é a cada 10?** O ciclo do vigia é síncrono: ele só dorme o que sobra dos 10 segundos. Um ciclo que demora adia o seguinte, e as coletas de 60 segundos e de 15 minutos rodam dentro do mesmo ciclo. Numa máquina emulada e com a cota de 40% de processador, os registros indicam ciclos de 20 a 30 segundos. Não é defeito do desenho. O defeito é o texto que promete prazo fixo (item D4 da seção 4.1).

A versão 1.0 não grava o início e o fim de cada ciclo. A 1.2.0 publica só o último ciclo, no painel, sem histórico (item P2).

## 4. O que fazer no programa

Tudo abaixo foi reproduzido na 1.0.0 e na 1.2.0. Os scripts dos experimentos não estão no repositório; cada item traz o teste de aceite, que deve ser escrito antes do conserto e falhar sem ele.

### 4.1 Consertos pequenos e de baixo risco

**D1. DIN-08 acusa reinício em todo ciclo.**
- Causa: `guardiao/fotografia.py` (`boot_id`) tira os hífens e é esse valor que `correlacao.avancar` grava na memória; `guardiao/coletores/maquina.py` guarda o texto cru, com hífens; `detectar_din_08` (`guardiao/vigia/detectores/din.py`) compara os dois.
- Conserto: em `detectar_din_08`, comparar as formas sem hífens e em minúsculas. Não mexer na memória.
- Aceite: teste em `tests/test_detectores_din.py` que passe pelo coletor `maquina` com um identificador real com hífens. Dois ciclos com o mesmo identificador: nenhum evento. Com identificador diferente no segundo ciclo: um evento.
- Em modo proteger, este evento também pede `recriar_tabela`: hoje seria pedido de hora em hora, sem motivo.

**D2. DPE-02 marca como "alterada" toda unidade com comando.**
- Causa: `guardiao/vigia/linha_de_base.py` (`criar`) grava os fatos sem os campos hostis; `exec_start` é campo hostil de `unidade_systemd`; `_CAMPOS_UNIDADE` em `guardiao/vigia/detectores/dpe.py` inclui `exec_start`. A base nunca tem o campo, então a comparação sempre difere.
- Conserto: tirar `exec_start` de `_CAMPOS_UNIDADE`. O `sha256` do arquivo já denuncia a troca do comando.
- Aceite: teste em `tests/test_detectores_dpe.py` com a base criada por `linha_de_base.criar` a partir do coletor de unidades. Mesmo estado: nenhum evento. Comando trocado no arquivo: um evento com `sha256` na lista do que mudou.
- Revisar os outros detectores que comparam com a base e conferir se algum compara campo hostil.
- Para confirmar que esta é a causa das 17 situações do servidor, falta ver no pacote das 24 horas o campo do que mudou em cada evento.

**D3. DPO-02 nunca consegue fechar a porta.**
- Causa: `guardiao/politica.py`, `montar_situacao`, põe em `portas_base` toda escuta da linha de base, de qualquer alcance; `_regra_portas` nega com `porta_da_base`. O detector só emite DPO-02 quando a porta estava na base sem alcance público. Logo o fechamento é sempre negado. O catálogo e `docs/projeto.md` prometem fechar por 24 horas.
- Conserto: em `montar_situacao`, proteger pela base só a escuta aprovada já com alcance público (`higiene.ALCANCES_PUBLICOS`). Base antiga sem o campo de alcance: manter protegida. `_regra_portas` não muda; a regra do SSH continua antes.
- Aceite, em `tests/test_politica.py`: (1) base só em loopback, fechar: permitido; (2) base pública, fechar: negado por `porta_da_base`; (3) mesma porta na base em loopback e em endereço público: negado; (4) porta do SSH, mesmo só em loopback na base: negado por `porta_ssh`; (5) base sem campo de alcance: negado; (6) porta fora da base: permitido, como hoje; (7) base em rede privada, agora pública: permitido; (8) modo observar e contenção: negado, como hoje.
- Risco: fechar por 24 horas um serviço que o dono abriu ao público de propósito sem aprovar a base de novo. Atenuado pelo alerta, pelo prazo e por poder desfazer.
- Para o laboratório: repetir o DPO-02 com a porta de controle respondendo e o acesso por `127.0.0.1` continuando a responder com a regra ativa. Conferir também, com tráfego, se o fechamento vale para porta publicada pelo Docker.

**D4. A promessa de "até 10 segundos".**
- Onde: `guardiao/cli.py` (`PEDIDO_REGISTRADO`) e `README.md`.
- Conserto: dizer "no próximo ciclo (em geral alguns segundos)". Nos documentos: a leitura é a cada 10 segundos ou ao fim do ciclo anterior, o que demorar mais; em máquina lenta a reação pode passar de 30 segundos; não é prazo garantido.

### 4.2 Decisões de produto, para a versão seguinte

**P1. Silêncio crescente para a situação que persiste** (`guardiao/vigia/correlacao.py`, função `filtrar`).

1. Degraus: não crítico 1 h, 6 h, 24 h e depois 24 h; crítico 15 min, 1 h, 6 h, 24 h e depois 24 h. O `SILENCIO_POR_DETECTOR` da 1.2 vira piso.
2. Guardar por impressão: última emissão (mesmo sentido de hoje, que o DIA-10 lê), gravidade, detector, degrau, desde quando, visto pela última vez e ausente desde quando.
3. `filtrar` recebe também o conjunto de detectores que puderam avaliar neste ciclo (todos os tipos de fato do detector coletados). Detector que não pôde avaliar não diz que a situação acabou.
4. Resolução: a situação conta como resolvida quando o detector avaliou e não a emitiu por um tempo estável (o maior entre 5 minutos e duas vezes a cadência mais lenta dos fatos dele) e em pelo menos dois ciclos avaliados. Se voltar antes disso, o degrau segue. Isso cobre a situação que pisca.
5. Reincidência depois de resolvida: avisa na hora. Se reincidir 3 vezes em 24 horas, começa no segundo degrau.
6. Gravidade que sobe: avisa na hora e recomeça a escada. Gravidade que desce: sem aviso.
7. Limpeza: apagar o registro resolvido e o que não é visto há mais de 7 dias. Nunca apagar pela idade da última emissão.
8. Memória antiga, sem os campos novos: ler como primeiro degrau.
9. Impressão nova sai sempre na hora.

Risco principal: um evento crítico novo com a mesma impressão ficar calado (por exemplo uma segunda edição maliciosa do mesmo arquivo). Atenuar pondo no registro uma assinatura do resumo (o `sha256` no resumo de DIN-05 e DAR-01); se mudar, conta como nova.

Testes obrigatórios em `tests/test_vigia_correlacao.py`: mesma impressão com assinatura diferente é emitida; impressão crítica diferente durante a escada de outra sai na hora; situação que pisca não avisa de novo; detector sem o fato no ciclo não resolve nada; reincidência depois do tempo estável avisa na hora; gravidade que sobe avisa; memória da 1.2 carrega sem erro; o DIA-10 continua vendo só as emissões da última hora; o piso por detector é respeitado.

Simulação sobre os dados das 24 horas: de 612 eventos para cerca de 103; com D1 e D2 também, cerca de 49.

**P2. Histórico de duração dos ciclos.** Guardar as últimas durações (um anel de tamanho fixo) e mostrar a média e o máximo no `status`. Serve ao laboratório para explicar a variação do tempo de reação.

**P3. Teste automático do vencimento natural do prazo.** Em rede isolada, criar um bloqueio com prazo de poucos segundos, esperar, conferir que sumiu do kernel e que a conciliação do executor registra o vencimento. Hoje o teste só confere o prazo gravado.

**P4. Aprovar mudança feita pelo próprio dono.** Editar o config depois de aprovada a linha de base gera o alerta crítico até nova aprovação. Um caminho mais simples de aprovar ajudaria, mas não pode ser fácil a ponto de legitimar uma edição maliciosa: exigir confirmação pelo Telegram do dono ou pelo terminal com root.

## 5. O que cabe ao laboratório

- **Bloqueio por origem (pedido 3).** A recusa do endereço do ensaio é a trava funcionando: as faixas reservadas para documentação são tratadas como protegidas. Para a prova positiva, usar como origem um endereço global qualquer (por exemplo da faixa `11.0.0.0/8`), só dentro do namespace isolado e sem rota. Foi conferido que a política permite o bloqueio de um endereço assim sem mudar nenhuma lista do programa. Registrar o contador do conjunto de banidos, a conexão de controle e a reversão.
- **Latência entre versões (pedido 2).** Repetir no mesmo perfil com a 1.2.0. O medidor pode ler o instantâneo do painel a cada 50 ms para montar a série de duração dos ciclos, enquanto o item P2 não existir.
- **Regressão (pedido 5).** A parte automática já está no pacote: `tests/test_detectores_dpo.py`, `tests/test_detectores_dac.py`, `tests/test_politica.py`, `tests/test_politica_propriedade.py`, `tests/test_acoes_firewall.py`, `tests/test_acoes_firewall_real.py`, `tests/test_acoes_processos.py` e `tests/test_acoes_processos_real.py`. Os testes "real" se pulam sem root ou sem nft: anexar a lista dos pulados.
- **Ponta a ponta de processos.** Falta um processo benigno de verdade lido pelo coletor, o detector gerando o evento, e a política decidindo. Hoje só o executor foi provado.

## 6. O que falta receber

1. O pacote final do teste de 24 horas, com o resumo e a entidade de cada evento: os nomes das 17 unidades do DPE-02 e o campo do que mudou, os arquivos do DAR-01, os processos do DPR-01 e do DPR-02, a distribuição dos eventos por hora.
2. O modo do serviço naquele dia e a hora em que o Telegram passou a valer.
3. Os resultados das novas baterias com a 1.2.0 e a notícia de a atualização do servidor ter sido feita ou não.
4. Da máquina virtual: início e fim de cada ciclo, e a hora em que cada pedido de desfazer foi gravado.
