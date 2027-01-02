# Lista de concorrentes do dono (23/12/2026)

Ordem `dono-2026-12-23-lista-concorrentes`: "Vamos sempre trabalhar nessa lista de concorrentes. Salve em nossa Skill essa lista de concorrentes e vamos trabalhar encima dessas lista para fazer nossa precipitação." São 19 hotéis (20 telas da Booking; Dom Alfredo José veio duas vezes), em `dados/concorrentes_dono.json`. **Só o dono inclui ou tira hotel.** Os outros cadastros (`concorrentes.json`, classe A) ficam para pesquisa; preço se decide por esta lista.

## Leitura dos preços
| Quando | O que ler |
|---|---|
| Segunda e quinta, rotina completa | os próximos 30 dias, "a partir de" |
| Outros dias, rotina completa | só as próximas 3 ou 4 estadias |
| Primeira segunda do mês e antes de feriado | também a amostra de suíte com hidro (4 estadias: feriado, semana, fim de semana e a mais cara do período) |

**Estadias:** domingo→segunda, terça→quarta, quinta→sexta e sexta→domingo de cada semana; em feriado, as estadias que vendemos. Segunda e quarta usam a vizinha.

**Quem lê:** agente `leitor-dados` (Haiku), até 4 hotéis por agente na amostra de hidro. Texto:
> SOMENTE LEITURA. Leia `dados/concorrentes_dono.json`. Para cada estadia da lista abaixo, busque os hotéis na Booking por nome (`accommodations_search_headless`, 2 adultos, Campos do Jordão, em 2 grupos) e case pelo **id numérico da Booking** do arquivo. Nunca invente id: hotel que não veio fica fora. Grave em `<arquivo>`: `{"checkin","checkout","grupo","hoteis":[{"id","total","taxas_fora"}]}`, total da estadia em reais. Amostra de hidro: `accommodations_room_search` por id; grave `{"id","checkin","checkout","disponivel","hidro":[{"quarto","total"}],"sem_hidro":[...]}`; hidro só com banheira de hidromassagem **no quarto**.

**Desde 25/12, sem transcrição:** peça ao leitor só as buscas ("não salve nem transcreva") e rode `python3 scripts/lista_da_leitura.py <agent-*.jsonl do leitor>`; com `--aplicar` ele junta em `dados/lista_dono_precos.json`, e `--reveillon <arquivo>` guarda as buscas sem nome de hotel. A Jardon só vem pelo `nome_busca`.

Confira os ids contra o arquivo antes de juntar (em 23/12 um leitor devolveu ids de 1 a 16 e foi refeito). Junte em `dados/lista_dono_precos.json`: troque as estadias relidas, mantenha as outras e atualize `lido_em`.

## Conta
`scripts/lista_dono.py`:
1. **Régua da noite.** Muitos "a partir de" são de quarto sem hidro. O preço da suíte com hidro de cada hotel = "a partir de" ÷ noites × (com hidro ÷ "a partir de") medido na amostra do mesmo tipo de noite. É estimativa fora das 4 estadias da amostra.
2. **Base da lista, agressivo (dono, 24/12 ~00:15, ordem `dono-2026-12-24-base-agressiva`).** Entrada = **10% mais baratos** da lista (`base.percentil`) × nível da suíte (`base.nivel`): Moinhos 0,97; Panorâmica II 1,00; Panorâmica I 1,03; Afrodite 1,30; King Spa 2 1,12; King Spa 7 1,25; Mansão 1,00. Suíte com banheira contra suíte com banheira; Mansão contra os quartos sem banheira.
3. **Vendas levam o preço da base à mediana.** Venda = metade a suíte, metade a pousada. Até 30% fica na base; de 30% a 70% anda em linha reta até a mediana × `nivel` (Moinhos 0,95 a Afrodite 1,12); acima disso, até +20% (`escada`). **De D0 a D3 não anda: fica na base** (`nivel_ultima_hora`), para vender o que sobrou (nas noites da tabela da meta, item 3b). Suíte esgotada mantém o preço de proteção, só para cima.
   **3-ritmo. Estratégia "Ritmo", 03 a 31/01/2027 menos 22 a 24/01, em vigor desde 31/12 (dono, 31/12 ~16:57: "Vamos aplicar o plano na íntegra"; ordem `dono-2026-12-31-ritmo-janeiro`; `parametros.lista_dono.ritmo`).** Vence a escala (3a), a tabela (3b) e a base (2) nas noites dela e não usa a lista de hotéis. Estudo, tabela e limites em `pricelabs/estrategia-ritmo-janeiro-2026-12-31.md`.

   - Cada suíte tem um preço normal ao hóspede por tipo de noite (semana = domingo a quinta) e quinzena. O vendido da noite (suíte e pousada) é comparado com o que a nossa curva já costuma ter vendido naquela antecedência: metade ou menos, preço de entrada (−15%; −10% na sexta, no sábado e na King Spa 7); no ritmo, normal; 50% acima, +20%; noite 80% vendida, +30%.
   - A mais de 14 dias não desce do normal. Véspera de domingo a quinta com a pousada abaixo de 40%: −20%. Passo de até 10% por revisão da manhã. Venda nova nunca baixa preço; a noite de hoje nunca sobe; noite que reabre vai direto ao preço da regra.
   - **Véspera do Recanto, 03 a 31/01 de domingo a quinta, menos 24/01 (dono, 02/01/2027 ~12:20: "Pode executar."; ordem `dono-2027-01-02-recanto-vespera`; `parametros.lista_dono.vespera`).** No lugar do −20% acima, só no Recanto. Preço na tela da Booking, pelas vendidas da casa (de 16) na rotina das 07:53 da véspera:

     | Vendidas | Moinhos | Panorâmica II | Panorâmica I | Afrodite |
     |---|---|---|---|---|
     | até 5 | 400 | 435 | 470 | 600 |
     | 6 a 9 | 450 | 490 | 530 | 680 |
     | 10 ou mais | não muda | não muda | não muda | não muda |

     Vai direto ao degrau, sem o passo de 10%, e vale até o fim do dia da chegada: não cai de novo, não sobe com venda nem com cancelamento nem com a ordem das suítes. A conta das 07:53 fica guardada em `dados/lista_dono_plano_gravado.json` → `vespera` (vendidas e suítes esgotadas), e todas as rotinas até o fim do dia da chegada obedecem a ela, inclusive a do "não muda": por isso, na véspera, rode o `registrar` mesmo sem item da noite. Suíte que estava esgotada na conta e reabriu, na véspera ou no dia, recebe o degrau da conta (ou o preço da suíte de baixo, o que for maior; nunca acima do preço que tem). Faltando o inventário de alguma das 4 suítes, nada muda e a noite não é decidida: leia de novo. Nunca gravar na noite anterior à véspera (o cancelamento grátis ainda está aberto): o validador recusa o preço a mais de 1 dia da chegada e a data à frente do relógio de Brasília. O preço de longe não muda. Fura os R$ 500 e o mínimo dos anúncios por ordem do dono; o limite de segurança (70% do mínimo de referência) continua. Depois de entrar, conferir a Moinhos na Booking: abaixo de R$ 380, a Booking ligou outro desconto; subir no mesmo dia e avisar. Datas de revisão em `agenda`, na ordem. Acaba em 31/01.
   - Estadia: 1 noite de domingo a quinta (`estadia_por_dia_chegada.por_periodo`). Sexta e sábado com 2 até 7 dias antes; pousada abaixo de 50%: 1 noite (PriceLabs) e sábado aberto (equipe, no Beds24).
   - Desconto extra da Booking na Moinhos (`promo_ultima_hora`): conta só nas chegadas até `ate` (03/01, medido em 01/01). Antes de subir o enviado por causa dele, medir a noite na Booking.
   - 08 e 09/01 (01/01, a 7 dias, as duas pousadas abaixo de 50%): 1 noite em `por_periodo` e sábado 09/01 em `regra_h_beds24.sabados_excecao`. Repetir em 08/01 (15 e 16/01) e 22/01 (29 e 30/01).
   - **22 a 24/01 só no Recanto (dono, 01/01/2027 ~12:33: "Pode aplicar os dois na Recanto"; ordem `dono-2027-01-01-recanto-aniv-sp`).** Blocos de `ritmo` com `quartos`: valem só para eles e herdam do primeiro bloco o que não disserem. 22 e 23/01: Moinhos 880, Panorâmica II 1.010, Panorâmica I 1.080, Afrodite 1.270 ao hóspede, 2 noites; sobe com a venda (até +30%) e **nunca desce** disso. Domingo 24/01: domingo comum (570, 630, 690, 830), 1 noite, com os degraus do Ritmo, nunca abaixo de R$ 500. Motivo: 41 hotéis com banheira cobram o mesmo que no fim de semana anterior; nós cobrávamos 1,86 vez. A Villa segue na escala (3a).
   - 15 e 16/01 só no Recanto (mesma resposta; ordem `dono-2027-01-01-recanto-fds-1501`): 1 noite e sábado 16/01 aberto desde 01/01 (`estadia_minima_por_data_por_quarto` e `sabados_excecao_por_quarto`). Em 08/01 a regra decide só a Villa; se ela também soltar, trocar por `por_periodo` e `sabados_excecao`, como em 08 e 09/01.
   - Medir todo dia: `acompanhar_meta.py medir --desde 2026-12-31T20:45:00Z` (bloco "Teste do ritmo": noites brutas por dia, quinzena contra 60%). Decisão em 06/01 (no Recanto, a leitura da última hora é em 15/01); relatórios em 10 e 17/01.
   - Desfazer: apagar `ritmo` e `por_periodo` e gravar `dados/ritmo_antes.json`.

   **3a. Escala de lotação, 03 a 31/01/2027, desde 31/12 só em 22, 23 e 24/01 e desde 01/01 só na Villa (dono, 30/12 ~15:55: "Vamos colocar ali o valor de 50% da nossa lista de concorrentes, né? Daquela escala de preço, e vamos subindo de acordo com a lotação até chegar a 75% passo a passo"; ordem `dono-2026-12-30-escala-50-75`; `parametros.lista_dono.escala_lotacao`).** Vence a tabela da meta (3b) e a base (2), inclusive em 22 a 24/01.

   | Venda da noite (metade a suíte, metade a pousada) | até 30% | 30% | 40% | 50% | 60% | 70% ou mais |
   |---|---|---|---|---|---|---|
   | Nível da lista (percentil da noite) | 50% | 55% | 60% | 65% | 70% | 75% |

   - Preço ao hóspede = nível × `nivel` da suíte (Moinhos 0,95; Panorâmica II 0,98; Panorâmica I e King Spa 2 1,00; King Spa 7 1,02; Mansão contra os quartos sem banheira). A Afrodite segue o prêmio sobre a Panorâmica I.
   - O enviado sai do fator **da tela** (`fator_tela_por_data`; sem linha nele, `fator_por_data` e `fator_publico`: Recanto 0,575 a 0,583, Villa 0,7056), porque o pedido é o valor que o hóspede vê. O desconto extra do Recanto na Booking (0,54) saiu em 30/12 às 16:54; janeiro foi regravado às 20:08. Se um desconto entrar ou sair, medir duas vezes, atualizar o fator e refazer o plano, senão o preço fica fora do nível.
   - Não desce por estar perto da data. Cancelamento desce o degrau na rodada seguinte. Limites de segurança valem: a Mansão em 22 a 24/01 fica em R$ 1.513 enviados (R$ 800 líquidos).
   - A leitura das suítes dos 19 hotéis precisa ter até 10 dias: reler as 11 estadias de janeiro até 09/01 (`accommodations_room_search` por id, `leitor-dados`).
   - Desfazer: apagar `escala_lotacao` (volta a tabela 3b) e gravar os preços de `dados/escala_50_75_antes.json`.

   **3b. Tabela da meta, 03 a 31/01/2027, substituída em 30/12 pela escala 3a (dono, 28/12 ~21:00: "vamos aplicar todos as mudanças que precisamos para atingir nossos objetivos"; ordem `dono-2026-12-28-tabela-meta`; `parametros.lista_dono.tabela_meta`).** Nessas noites a base da lista dá lugar à tabela aprovada por ele, preço **médio** ao hóspede na Booking:

   | | Moinhos | Panorâmica II | Panorâmica I | Afrodite | King Spa 2 | King Spa 7 | Mansão |
   |---|---|---|---|---|---|---|---|
   | Semana (domingo a quinta) | 710 | 860 | 890 | 1.070 | 810 | 880 | 400 |
   | Sexta e sábado | 990 | 1.180 | 1.250 | 1.440 | 1.000 | 1.260 | 520 |

   - Preço da noite = tabela × (0,9 + 0,2 × venda ÷ lotação esperada), até 1,2. Venda = metade a suíte, metade a pousada; lotação esperada 55% na semana e 95% no fim de semana. Vazia, sai 10% abaixo; na metade do caminho, na média.
   - **De D0 a D3:** pousada com 40% ou mais vendidos segura a tabela (não sobe sem venda nova); abaixo disso, volta à base da lista.
   - Suíte esgotada não empurra as livres na ordem do Recanto. Cancelamento desce na rodada seguinte. Limites por rodada, mínimos, teto de 90% da King Spa e prêmio da Afrodite continuam valendo.
   - Fora dela: Réveillon, 22 a 24/01 (feriado) e fevereiro em diante. Fevereiro só com a tabela que ele aprovar em 05/01.
   - Desfazer: tirar o bloco `tabela_meta`; os preços de antes estão em `dados/tabela_meta_antes.json`.
4. **Horizontes do dono (18/12; ordem `dono-2026-12-24-escopo-2-anos`: "faça os ajustes com o escopo que te ensinei para os próximos 2 anos", "tudo conforme o planejado").** `parametros.lista_dono.horizontes` diz aonde a suíte vai:

   | Noites | Aonde vai | Quando mexe |
   |---|---|---|
   | até 60 dias | base da lista | todo dia |
   | 61 a 120 | mediana (de 90 a 60 dias o alvo desce em linha reta até a base) | toda segunda |
   | 121 a 360 | nossa realidade: 25% do caminho entre a base e a mediana | primeira segunda do mês |
   | 361 a 720 | base da categoria, +5% ao ano | primeira segunda de jan, abr, jul e out |

   Depois de 60 dias: abaixo da base da lista, sobe até ela na hora; dela em diante, **um passo de até 10% por revisão**. Feriado e meses de alta (jan, jun, jul, ago, dez) só sobem. Venda move a suíte em qualquer data, na rotina leve. Depois de 120 dias o PriceLabs pode subir sozinho até +20%, sem passar da suíte de cima nem dos 90% da King Spa. Noite nova que o PriceLabs abre entra na revisão do trimestre (o calendário vai até ~18 meses).
   **Régua das noites não lidas** (`dados/lista_dono_sazonal.json`): suíte de cada hotel medida em 09 e 12/03/2027 × índice do mês ou do evento, medido hotel a hotel contra ele mesmo (meses distantes têm poucos hotéis abertos: percentil direto engana). A suíte com banheira usa 80% da variação do índice (`peso_hidro`). Refaça na primeira segunda de jan, abr, jul e out, com 50 estadias; confira primeiro DOM Hotel e Itália Moderna, que definem a base.
5. **Limites por rodada, até 60 dias:** D1 a D3 +15%, D4 a D7 +20%, queda de até 25%; de D8 em diante, +60%. A noite de hoje só desce. Diferença abaixo de 3% não grava. `--sem-limite` só em reajuste pedido pelo dono; `--so-subir` não baixa preço.
6. **Limites do dono valem acima da lista:** mínimo do anúncio, R$ 500 na semana e R$ 850 no fim de semana (vitrine; este só depois de 28/02/2027), Afrodite 20% acima da Panorâmica I de domingo a quinta (15% em fim de semana e feriado até 28/02, 5% depois), R$ 800 líquidos no feriado, valores do Natal (só com a ordem do Natal), ordem do Recanto, Mansão até 90% da King Spa livre mais barata. Abaixo do mínimo do anúncio só com a ordem de entrada de janeiro (18/12), nos dias de semana (`abaixo_do_minimo`): Moinhos até R$ 696 e Mansão até R$ 524 enviados.
7. **Mantidas:** 20/12/2027 a 02/01/2028 (a lista tem só 3 hotéis abertos; ver na releitura de janeiro) e Réveillon (30/12 a 02/01). O Recanto já está na base da lista (em 30→01, 2 dos 9 hotéis com vaga são mais baratos).
8. **Fator público:** o que o hóspede vê ÷ o enviado, medido na Booking (`fator_publico`, `fator_por_data`). Meça de novo a cada releitura. **Villa:** a tarifa antiga 432138662 trava as King Spa num teto abaixo da certa (445484962, que segue o PriceLabs): semana de janeiro em R$ 805 a 878 e fim de semana em R$ 1.449, medidos antes e depois do envio de 23/12. Enquanto ela existir, subir no PriceLabs não muda a tela da Booking nessas noites. Só o dono tira (pendência `villa-tarifas-fixas-2312`). Para calcular o fator da Villa, use a tarifa 445484962, não a mais barata.
9. **Fator da tela (`fator_tela_por_data`, 29/12):** quando a Booking mostra um desconto que não é nosso, o fator medido vai para `fator_tela_por_data`, com datas, e não para `fator_por_data`. Ele só muda o que se MOSTRA e se MEDE (painel, `acompanhar_meta.py`); o preço enviado continua saindo de `fator`, para não compensar um desconto que o dono pode ter ligado ou pode tirar. Compensar é decisão dele. Quando o desconto sair, apague as linhas. Na rotina completa, meça o fator em 3 estadias (semana, fim de semana e uma longe) contra o `price1` do Beds24; mudança de 3% ou mais vai para o topo do relatório.

## Rotina
- **Completa:** leia a lista, rode `lista_dono.py ancora --de <amanhã> --ate <última noite lida>`, inclua em `noites` da ordem as noites novas lidas, e o `rotina.py preparar` traz "Preço pela lista do dono" com `plano_lista.json` validado (D1 a D60; até D720 às segundas, com o inventário longo). Grave uma chamada por vez, recalcule e envie D1 a D7.
- **Leve:** o `rotina.py leve` muda só o quarto e a noite com venda ou cancelamento depois do inventário do último plano gravado (`lido_em`; sem ele, `gravado_em`); quem vendeu sobe até o preço da suíte de cima do Recanto, sem empurrar as que não venderam. Noite só com cancelamento não sobe, só desce (24/12). Não rode o plano inteiro duas vezes no dia: o limite de subida é por rodada.
  - **Recanto mais rápido (dono, 02/01/2027 ~16:35: "vamos fazer os ajustes de forma mais rapida . para que os preços fiquem mais dinamicos ."; ordem `dono-2027-01-02-recanto-ajuste-rapido`, `lista_dono.reavalia_leve`):** de domingo a quinta, de 2 a 7 dias antes, cada rodada do dia refaz as 4 suítes, mesmo sem movimento novo (`--reavalia`). Suíte sem venda: sobe até o alvo, 10% por rodada, nunca nos 3 últimos dias; desce só se a casa perdeu reserva na noite. Os preços são os do Ritmo; véspera e dia seguem a decisão das 07:53. Fim de semana, feriado e Villa: só quem vendeu.
- **Depois de gravar:** `python3 scripts/lista_dono.py registrar --plano <plano_lista.json>` (plano à parte, só de algumas noites: com `--parcial`, para a rotina seguinte ainda ver as vendas das outras) (atualiza `dados/lista_dono_plano_gravado.json`, que é também o `precos_enviados` da ordem dos 2 anos) e, nas noites de Natal, `precos_enviados` da ordem do Natal.
- **Acompanhar a tabela da meta (até 04/01, na completa):** `python3 scripts/acompanhar_meta.py medir --hoje <hoje> --inventario <inventário com --precos> --reservas <get_pms_reservations> --desde 2026-12-31T20:45:00Z` (hora do ritmo, item 3-ritmo; antes 2026-12-30T19:10:00Z, da escala 3a; até 30/12 era 2026-12-29T00:28:40Z, e a medição de 30/12 no arquivo é o ritmo da tabela, para comparar). Leva ao relatório uma linha por pousada: noites novas por dia contra o necessário, preço das vendas novas contra a tabela e projeção do mês. Em 05/01, relatório de uma semana ao dono: dá ou não dá, o que mudar em janeiro e a tabela de fevereiro.
- O motor de pace não mexe nas noites da ordem. Nas outras, ele usa a âncora, que vem desta lista enquanto a leitura tiver até 10 dias.
