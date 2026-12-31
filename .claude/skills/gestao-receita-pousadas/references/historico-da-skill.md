# Histórico da Skill

Cada mudança feita na própria Skill (regras, parâmetros, scripts, fluxo) entra aqui: data, o que mudou, por quê (evidência) e como desfazer. A entrada mais nova fica em cima.

## 31/12/2026 (~17:45 BRT): estratégia "Ritmo" de janeiro (ordem `dono-2026-12-31-ritmo-janeiro`)
- Pedido: "Vamos aplicar o plano na íntegra." (`pricelabs/estrategia-ritmo-janeiro-2026-12-31.md`).
- `quartos.json`: `lista_dono.ritmo` ligado (com `teste`: metas e datas de decisão) e `estadia_por_dia_chegada.por_periodo` (1 noite de domingo a quinta, 03 a 31/01 menos 22 a 24/01), lido por `comum.estadia_do_dia`. A escala de 30/12 ficou só em 22 a 24/01.
- `curva_propria.json` → `minimo_mes.por_mes`: janeiro em R$ 200 mil por pousada (dono, 31/12); `plano_vigor.minimo_do_mes` é a leitura única.
- `acompanhar_meta.py`: bloco "Teste do ritmo" (noites brutas por dia, quinzena contra 60%, os dois limites de decisão). Painel cita a estratégia nova.
- Nenhum limite de segurança mudou. Desfazer: apagar `ritmo` e `por_periodo` e gravar `dados/ritmo_antes.json`.

## 30/12/2026 (~16:10 BRT): escala de lotação de janeiro, 50% a 75% da lista (ordem `dono-2026-12-30-escala-50-75`)
- Pedido: "Vamos colocar ali o valor de 50% da nossa lista de concorrentes, né? Daquela escala de preço, e vamos subindo de acordo com a lotação até chegar a 75% passo a passo."
- `lista_dono.py`: `escala_da_noite`, `alvo_escala` e `fator_preco` (nessas noites o enviado sai do fator da tela). `quartos.json` → `escala_lotacao`; vence `tabela_meta` e a base; sem o bloco, tudo volta ao que era. King Spa 2 de 09/01 saiu de `mantidas`.
- Leitura nova das suítes dos 19 hotéis em 11 estadias de janeiro (209 buscas, sem falha), com os domingos e 31/01, que eram estimados ou não tinham leitura.
- Painel, `acompanhar_meta.py` e regras citam a escala. Nenhum limite de segurança mudou.
- Desfazer: apagar `escala_lotacao` e gravar os preços de `dados/escala_50_75_antes.json`.

## 28/12/2026 (~21:30 BRT): tabela da meta de janeiro (ordem `dono-2026-12-28-tabela-meta`)
- Pedido: "vamos aplicar todos as mudanças que precisamos para atingir nossos objetivos. Acompanhe durante uma semana para verificarmos se será possível atingir o objetivo com os números atuais e proponha as alterações para chegarmos lá."
- `lista_dono.py`: `tabela_da_noite` e `alvo_tabela` (preço médio por suíte × venda da noite); nos últimos 3 dias a tabela só segura; suíte esgotada não empurra as livres. `quartos.json` → `tabela_meta`. Sem o bloco, tudo volta ao que era.
- Novos: `scripts/acompanhar_meta.py` (medição diária, `dados/acompanhamento_meta.json`, só totais) e `dados/tabela_meta_antes.json`.
- Painel: linha "Preço de 03/01 a 31/01, pela tabela que você aprovou"; preço ao hóspede passa a usar o fator medido por suíte e noite (`lista_dono.fator`) no lugar de 0,63 e 0,65, que davam o Recanto ~9% acima e a Villa ~8% abaixo da tela; textos da regra antiga saíram.
- Duas revisões independentes antes de gravar (142 itens recalculados; rotinas de 7 dias simuladas) corrigiram: cancelamento que não baixava o preço, vaivém em 40% nos últimos 3 dias, suíte esgotada empurrando as livres e o 24/01 sem ordem.
- Nenhum limite de segurança mudou. Desfazer: tirar `tabela_meta` e gravar os preços de `tabela_meta_antes.json`.

## 24/12/2026 (~01:20 BRT): escopo de 2 anos sobre a lista (ordem `dono-2026-12-24-escopo-2-anos`)
- Pedido: "Agora faça os ajustes com o escopo que te ensinei para os próximos 2 anos" e "Tudo conforme o planejado".
- Leitura: 18 dos 19 hotéis em 47 estadias de 22/01 a 26/12/2027 (Booking não tem preço deles para o Réveillon 2027/28 nem para 2028) e a suíte com banheira em 5 estadias. Novo `dados/lista_dono_sazonal.json`.
- `lista_dono.py`: `horizonte`, `regua_sazonal`, `fundo_do_dia`, `premio_afrodite`, passo de 10% depois de 60 dias, `--fundo`, comando `registrar`; pisos de R$ 500 e R$ 850 da vitrine; ordem do Recanto vale mesmo dentro da tolerância; teto de +20% depois de 120 dias sem inverter suítes. 25 testes.
- `rotina.py`: a lista roda D1 a D60 todo dia, até D720 às segundas e, na leve, em qualquer noite com venda. `ordens.py`: `precos_enviados_em` lê os preços do arquivo gravado. `plano_vigor.py` respeita `pela_lista`.
- Quatro revisões independentes antes de gravar. Mudaram o plano: fevereiro inteiro na base; em vez de dobrar o preço de março e abril de uma vez, passo de 10% e rampa; Natal e Réveillon 2027/28 mantidos; Afrodite com o prêmio dela; Mansão flutuando; as trocas de horizonte passaram a acontecer na rotina.
- Nenhum limite de segurança mudou. Desfazer: `preco_antes` de cada item no plano (commit deste dia) e tirar `horizontes` de `parametros.lista_dono`.

## 24/12/2026 (~00:45 BRT): base dos concorrentes, agressivo (ordem `dono-2026-12-24-base-agressiva`)
- Pedido: "mude nossa base de preço para a base da nossa concorrência, planejada pelo dono" e "vamos ser agressivos para poder vender todas as suítes". Evidência: nenhuma venda de Natal nas ~4 h com o preço na mediana, contra 3 de 24/12 nas 2,5 h anteriores.
- `lista_dono.py`: `nivel()` deu lugar a `alvo_publico()` (base de 10% → mediana entre 30% e 70% vendido; D0 a D3 na base); a noite de hoje entra, só para baixo; `abaixo_do_minimo` usa a ordem de entrada de 18/12; a ordem do Recanto vale depois do piso; na leve, quem não vendeu não muda. 18 testes.
- `quartos.json` → `parametros.lista_dono.base` e `abaixo_do_minimo`. Nenhum limite de segurança mudou.
- Desfazer: `base.percentil` 50 com `base.nivel` = `nivel`, e regravar o plano.

## 23/12/2026 (~20:45 BRT): mesmo patamar dos concorrentes (ordem `dono-2026-12-23-mesmo-patamar`)
- Pedido: "Verifique os valores pois estamos muito abaixo do mercado. Temos que estar no mesmo valor que nossos concorrentes. Verifique o valor deles das suítes com banheira".
- `lista_dono.py`: alvo = mediana × `nivel` × escada de vendas (sai o percentil por suíte, a entrada e o recuo); preço medido vence a estimativa (`medidos`); `--sem-limite`, `--so-subir`; esgotada entra como proteção. 16 testes.
- `lista_dono_precos.json`: 209 leituras de quarto em 11 estadias. Nenhum limite de segurança mudou.

## 23/12/2026 (~18:45 BRT): preço pela lista de concorrentes do dono (ordem `dono-2026-12-23-lista-concorrentes`)
- Pedido: "Vamos sempre trabalhar nessa lista de concorrentes. Salve em nossa Skill [...] Refaça toda a precifocacao para os próximos 30 dias".
- Novos: `dados/concorrentes_dono.json` (19 hotéis), `dados/lista_dono_precos.json` (leituras), `dados/lista_dono_plano_gravado.json`, `scripts/lista_dono.py`, `scripts/test_lista_dono.py` (11 testes), `references/lista-dono.md`; `regras.md` 4k; `quartos.json` → `parametros.lista_dono`.
- `rotina.py`: seção "Preço pela lista do dono" na completa (D1 a D30) e na leve (só noites com movimento). `suite_entrada` ignora as noites em `pela_lista`.
- `ancora_mercado.substitui`: noite lida na lista do dono não sai para outra busca enquanto a leitura estiver no prazo.
- Ordens antigas cederam as noites da lista (`noites_fora`, `noites`, `substituida_em_parte`): lotar, Moinhos 763, 29/12 sem descida, Réveillon do Recanto (01-02/01), semana e fins de semana de janeiro, suíte de entrada.
- Nenhum limite de segurança mudou.

## 16/11/2026 (~18:00 BRT): Réveillon 2026/27 — quarta verificação (as correções da terceira)

Correções no código, nos testes, na documentação e nos textos da ordem `dono-2026-11-16-reveillon-250k` (só ela; nenhum parâmetro aprovado mudou). Nenhuma API chamada. O plano de hoje refeito com os mesmos insumos dá os mesmos 16 itens, os mesmos percentuais e os mesmos pedidos byte a byte; `pace.py` não mudou.

- **PriceLabs da exceção pulada (achados 1 e 12, médios):** a trava `vizinha_esgotada` só protegia o Beds24; o PriceLabs (item 8) é gravado antes do editar-lote (item 10), e a abertura pulada deixava a Afrodite com a entrada do sábado (ou a saída da quinta) aberta e a estadia 2 em 02/01 no PriceLabs, que o envio leva ao Beds24. O `orfas` passou a ler a exceção aplicada também pela regra do PriceLabs (`excecao_no_pricelabs`) e gera os itens que fecham; o `SKILL.md` 4d (item 10) manda reler as regras e refazer os itens 3 a 10.
- **Fechar contra abrir no `aplicar-config` (achado 11, médio):** fechar uma exceção entra na config com os itens dela conferidos no Beds24, mesmo sem o PriceLabs conferido e com erro em outro item (a recusa manda regravar o PriceLabs); abrir pede o lote sem erro e tudo conferido. A rotina leve com `URGENTE` faz os itens 4 a 10.
- **Identidade do resumo do Beds24 (achados 13 e 6.1, médio):** o `editar-lote --aplicar` devolve `gravado_em` e `lote` (a chave e o estado de cada item: conferido, no_alvo, pulado, com_erro, incerto, nao_enviado); o `aplicar-config` confere item a item e pelo dia (o resumo da primeira tentativa aplicava uma decisão nova que nunca foi ao Beds24). A simulação do editar-lote não mudou (o hash de antes segue igual).
- **Editar-lote que falha depois do POST (achado 15):** a releitura que falha sai no resumo (`erros`, `parou_no_bloco`, itens `incerto`), não só no stderr; o `aplicar-config` recusa o resumo vazio ou inválido sem traceback.
- **Resposta do PriceLabs (achados 6.2 e 16):** a resposta do `update_listing_date_overrides` traz em `data.overrides` o ECO do pedido (conferido na resposta gravada em 08/11: sem a estadia que ficou na regra) e a releitura em `verification.overrides_after_update`; o `--pricelabs` usa só a releitura e recusa o próprio pedido (`payload_<Q>.json`).
- **Portão (achados 2, 3 e 7):** o ok do dono para 01→04/01→05 é conferido também no `orfas --portao` e no `aplicar-config` (na ordem e na prova da decisão); o CLI `aplicar-config` recusa `--hoje` fora do relógio sem `--replay`; o portão de uma pousada fica de fora só por item do PORTÃO não conferido (o item pulado das exceções tira só a exceção do quarto); a recusa do dono com o portão já aberto imprime `URGENTE` e a linha "portão JÁ ABERTO; condições de hoje" (antes, "portão FECHADO (já aberto)").
- **Balcony na regra dos 80% (achado 9, médio):** o ramo dos 80% da `regra_g` ganhou a mesma saída do ramo normal (o piso no % inteiro quando cabe nos 90% + a folga do % inteiro); o validador decide "a Regra G cabe no piso" na grade do % inteiro. Varredura: 0 ERRO da Balcony em 3 × 3.630 cenários (antes 444) e 0 em 11.568 fora dos 80%.
- **Tolerância do calendário (achado 10):** o par da ordem do Recanto com um lado vindo do `--precos` (arredondado ao real) ganha R$ 0,50 de tolerância.
- **Testes isolados da operação (achado 14, médio):** `scripts/config_de_teste.py` dá a config de antes da operação do Réveillon (sem os `*_por_quarto` e com o `max` dos 6 quartos em R$ 5.000), em memória e num quartos.json temporário para os testes de linha de comando (`comum.ARQ_QUARTOS` e `reveillon_250k.ARQ_QUARTOS`); usada em `test_reveillon_250k`, `test_scripts` e `test_calendario_sabado`. A suíte passa com uma cópia do quartos.json com o máximo de R$ 6.000 e exceções aplicadas.
- **Documentação (achados 4, 5, 17 e 18):** `regras.md` 4g (a folga de 1% da base só na Balcony; a Balcony no validador; a exceção pelo PriceLabs; a R3-13 "a confirmar com o dono no próximo relatório"; recusa depois de aberto; abertura às 16:35 BRT); `SKILL.md` 4d (itens 2, 3, 4, 8 e 10, a rotina leve com `URGENTE` e o ok do dono já respondido); a docstring do `_restricoes_de`; os textos de `piso_periodo` e `execucao_skill` na ordem.
- **Testes:** 12 novos (`TestR4`, 10, e `test_beds24_rodada.TestResumoItemAItem`, 2) e os de `aplicar-config` ajustados ao resumo item a item. Suíte: 450 testes OK.
- **Como desfazer:** reverter este commit nos scripts, nos testes, na documentação e nos textos da ordem.

## 16/11/2026 (~17:00 BRT): Réveillon 2026/27 — terceira verificação independente (achados R3-01 a R3-15)

Correções no código e na ordem `dono-2026-11-16-reveillon-250k` (só ela) depois dos preços do Recanto gravados (efb00f8). Nenhuma API chamada; o comportamento dos preços já gravados não muda: o plano de hoje refeito com os mesmos insumos da gravação dá os mesmos 16 itens e os mesmos percentuais (Moinhos +324/+273, Panorâmica I +237/+207, Afrodite +235/+191, Panorâmica II +213/+180) e os mesmos pedidos, byte a byte; `pace.py` não mudou.

- **Validador (`validar_plano.py`):**
  - R3-01: item com só `check_in` ou só `check_out` numa noite com máscara da ordem é ERRO, e a máscara é avaliada como o payload a manda (o lado ausente vira 1111111). Antes, a sexta 01/01 da Afrodite, a saída do sábado 02/01 e a da quinta 31/12 abriam com 0 erro.
  - R3-02: Balcony nas 4 noites. ERRO abaixo de min(piso do período, 85,5% da suíte com banheira livre mais barata) menos a folga do % inteiro, e abaixo do piso quando os 90% da suíte cabem nele; aviso só quando os 90% ficam abaixo do piso. A suíte vem do item, do calendário de `--precos` ou, sem os dois, do piso do período dela. Antes, R$ 1.500 passava.
  - R3-04: anúncio com exceção do dono só com ordem registrada, vigente e do quarto; pela ordem do Réveillon, só o `max` dos 6 quartos, em R$ 6.000 a partir de 23/11, ou a volta a R$ 5.000.
  - R3-05: `apagar` numa noite da ordem é ERRO, cite ou não a ordem.
  - R3-09: o piso do período vale no % inteiro da base, arredondado para cima. Antes, a folga de 1% da base + R$ 1 deixava passar um ponto abaixo. O teste "+155" testava +154 e foi corrigido. O piso nunca passa do teto da noite: com o fator do fim de semana abaixo de ~0,42, o piso fica no pedido de 09/11 e o arredondamento para cima levava o plano acima do pedido (o validador barrava pelo teto). Isso foi corrigido no plano (`preco_bruto`) e no validador.
  - R3-10: ordem do Recanto por noite (`restricoes.coerencia_recanto`), no valor enviado do item ou, sem item, do calendário de `--precos`: Moinhos ≤ Panorâmica II ≤ Panorâmica I (R$ 1 de tolerância por degrau) e Afrodite ≥ 1,15 × Panorâmica I.
  - R3-03 (prova): o portão no validador também exige o ok do dono.
- **`reveillon_250k.py`:**
  - R3-03: **4ª condição do portão** (da skill, não do dono). O portão só abre com o ok do dono para 01→04 e 01→05 registrado em `execucao_skill.ok_01_04_05` (resposta "aceita", texto literal e data). Sem o ok: "falta: ok do dono para 01→04/01→05". O implementador deixou o campo pendente (null); no mesmo commit (a0819fe) a resposta do dono foi registrada (abaixo).
  - R3-08: a receita da linha de alarme sai do `--reservas` (receita de hospedagem rateada por noite, como o `beds24.py livro`; hoje R$ 46.580,68, igual ao livro). A partir de 23/11, sem receita, a escada fica parada, com aviso.
  - R3-14: regra por data sem estadia faz o item levar a estadia da noite (a da config do quarto quando o portão ou a exceção 2 estão aplicados). Na Afrodite sem a máscara ligada, o item leva a máscara do pacote. Regra com `lead_time_expiry` numa das 4 noites para o plano com ERRO.
  - R3-11: o `orfas` recebe `--portao` (a decisão do portão da mesma rotina; o portão roda antes). O `aplicar-config` aplica as exceções antes do portão.
  - R3-13: as exceções só abrem (e só ficam abertas) com 29/12 (ou 03/01) com vaga para todas as noites soltas do quarto. Fechar porque 29/12 ou 03/01 esgotou sai como `URGENTE`.
  - R3-07: o lote que abre uma exceção leva a trava `vizinha_esgotada`.
  - R3-06 e R3-12: o `orfas --aplicar-config` saiu. O `aplicar-config` exige `--resumo-beds24` (o JSON do `editar-lote --aplicar`, sem erro e com os itens da decisão) e `--pricelabs Q=<resposta ou releitura>` (a estadia e a máscara gravadas). O quarto com item pulado ou não conferido fica fora da config; no portão, fica fora a pousada inteira.
  - R3-15: `portao --nao-avaliar` grava a saída e o lote vazios (rotina sem o envio e o público do dia). O quarto de referência do público é o mais barato livre nas 4 noites (o 30→03) ou o de `--publico <pousada>=<R$>@<quarto>`, com a média das duas noites do fim de semana.
- **`beds24.py`:** o `editar-lote` relê também a noite da trava `vizinha_esgotada` e pula o item, relatado em `pulados`, quando ela reabriu. `CAMPOS_ITEM_LOTE_UNICO` e o `calendario_12m.CAMPOS_ITEM_LOTE` passaram a incluir a trava.
- **Ordem (`ordens_dono.json`, só a do Réveillon):** novos `restricoes.coerencia_recanto`, `restricoes.portao.exige_ok_dono`, notas de `apagar` e das máscaras e `piso_periodo.folga_reais`/`balcony` reescritos. Em `execucao_skill`: `ok_01_04_05` (pendente, com o modo de registrar), `excecoes_abrem`, `receita_alarme` e `config_depois_de_gravar`.
- **Documentação:** `SKILL.md` 4d foi reescrito. O portão vem antes das noites soltas, com `--nao-avaliar` na rotina leve e a urgência da exceção que fecha; o item 10 ganhou o conflito entre lotes, os itens pulados e o `aplicar-config` com o resumo e as respostas; há um item novo sobre como registrar o ok do dono. Também mudaram `regras.md` 4g e `ferramentas.md`.
- **Testes:** 20 testes novos (`TestR3Validador`, `TestR3Plano`, `TestR3PortaoEExcecoes` e 3 em `test_beds24_rodada.TestTravaVizinhaEsgotada`) e 3 ajustados (o +155; a Balcony a R$ 3.500, agora ERRO; o anúncio de `test_scripts` com `ordem_id`). Todos falhavam com o código de antes. Os testes que abrem o portão usam uma cópia da ordem com um ok fictício de teste. O `test_reveillon_250k` e o `test_scripts` partem da config de antes do portão: o portão do Recanto foi aberto na config real às 16:35 BRT, e 9 testes do HEAD dependiam do `quartos.json` vivo. Suíte: 438 testes OK.
- **Resposta do dono:** ele respondeu o item (b) às ~16:20 BRT de 16/11 ("Pode de 1 a 4 e de 1 a 5, sem problema."; pendência, commit 836ec77), e a resposta foi registrada no mesmo commit desta mudança (a0819fe) em `execucao_skill.ok_01_04_05` ("aceita", texto literal, "2026-11-16 16:20 BRT"). O portão do Recanto abriu às 16:35 BRT (registro corrigido em f2f83ff).
- **Como desfazer:** reverter este commit nos scripts, nos testes, na documentação e na ordem.

## 16/11/2026 (~14:00 BRT): Réveillon 2026/27 e fim de semana 01→03/01 (dono: "Pode fazer"; ordem `dono-2026-11-16-reveillon-250k`)

- Dono 16/11 ~13:15 BRT, resposta às decisões de `pricelabs/reveillon-2026-meta-250k.md`: "Pode fazer" (itens 2, 3, 5 e 6 da mensagem: 01→03 pelo portão, preços, máximo de R$ 6.000, exceções das noites soltas). `regras.md` 4g e linha em 6b.
- Ordem nova `preco_por_data` (7 quartos, 30/12 a 02/01) com todos os parâmetros; o motor de pace deixa as 28 suítes-noite "fora do motor" (simulação com a coleta de 16/11: nenhum outro item muda nos 60 dias). As F5 de 04/11 dessas noites e a escada de 01/11 ganharam `noites_fora` e `substituida_em_parte`; o plano de 09/11, a restrição de 03/11 e os sábados de 02/11 só a nota (`substituida_em_parte`).
- Novo: `scripts/reveillon_250k.py` (`plano`, `portao`, `orfas`, `payloads`, `registrar`, `vigia-maximo`, `estado`), `dados/reveillon_250k.json` (linha de base do Beds24 de 16/11 e estado) e `scripts/test_reveillon_250k.py`. `estrategia_faixas` também usa o máximo da noite.
- `quartos.json`: `parametros.maximo_anuncio_por_noite` (R$ 5.000 fora de 30/12 a 02/01); o `max` dos 6 quartos fica em 5.000 até o `update_listing_data` ser gravado e conferido (revisão abaixo). `comum.maximo_da_noite` passa a valer em `pace.teto_anuncio`/`limitar_ao_maximo`/proteção/`ajustar_tetos`, em `faixas_dono` e no validador (piso acima do máximo da noite).
- `calendario_12m.classificar_beds24`: aceita valor por quarto (`override_por_data_por_quarto`, `estadia_minima_por_data_por_quarto`, `estadia_maxima_por_data_por_quarto`, motivo próprio) acima do geral, para o portão por pousada e as exceções por quarto; `comum.data_de_pacote` conta essas datas. Config ainda sem as chaves (só no portão).
- **Revisão independente (16/11, ~15:00 BRT), correções antes de gravar:**
  - Fim de semana nunca acima do pedido de 09/11: o enviado (público ÷ fator) é cortado no pedido, com aviso; com o fator abaixo de ~0,51 a Moinhos passava (5.091 com 0,50). O validador barra pela ordem (`restricoes.teto_enviado`).
  - A ordem não libera mais `fixo` nem `estadia` (deixavam passar estadia 1 em 30 e 31/12 e preço fixo); `restricoes` no validador (`validar_restricoes_ordem`): estadia ≥ 2 nas 4 noites e ≥ 3 em 01 e 02/01 até o portão, sábado 02/01 sem saída sempre, entrada no sábado só pela exceção 2 e sexta 01/01 só pelo portão, cada uma com a prova no item (`portao_0103`; `excecao_noite_solta` + `orfa_prova`) ou com a config do quarto já aplicada.
  - Máximo de R$ 6.000: execução adiada (sobe só quando a escada precisar e não antes de 23/11: as noites de 19 a 22/11 têm teto manual do dono em `percent_max` sobre o máximo, que iria de R$ 5.500 a R$ 6.600). Os 6 `payload_anuncio` de 16/11 foram descartados; `quartos.json` voltou a 5.000 e só o `registrar` passa a 6.000. `pace.ajustar_tetos` não solta o teto quando o máximo da noite é menor que o do anúncio (teto explícito de R$ 5.000, sem apagar a regra; com o anúncio em 5.000 nada muda: simulação de 16/11 igual, 154 itens; com 6.000, também 154 iguais e nenhum item sem teto). `topo_mercado` e `escada_reservas` usam o máximo da noite. `vigia-maximo` lê os 12 meses (`--precos` do get_listing_prices), `--antes` (noite encostada no teto ou com o algoritmo acima de R$ 5.000 e sem teto por data) e bloqueia com `percent_max` em noite futura ou noite congelada.
  - `registrar` funde no estado em disco só o que o plano decide (escada, degraus, pacotes, bônus e as flags da rodada): antes, rodar depois do `portao --aplicar-config` desfazia o portão aberto. `portao --aplicar-config` relê o estado do disco.
  - Item de preço sem estadia nem máscara (a API mescla; `estadia_vigente` para o validador): copiar da regra desfazia o portão e as exceções gravados na mesma rotina. Novo `juntar` (plano + órfãs + portão num arquivo só; o validador barra duplicado só dentro de um arquivo); `payloads` aceita vários planos e recusa sobrescrever.
  - Noite passada não gera item (em 31/12 o plano travava a gravação inteira com "data no passado"); D0 sem regra por data não grava; portão e exceções sem noite passada (exceção 1 só até 29/12, 2 até 02/01).
  - Pisos em cadeia e coerência que não baixa abaixo do piso (com 4 degraus, a Moinhos ia a R$ 4.046,85, abaixo do piso de R$ 4.051,35): piso da Panorâmica II no Réveillon 4.070 (+156), como na proposta; Balcony no piso do período quando cabe na folga da Regra G.
  - Marco de 21/12 da proposta (+5% uma vez com 10 dos 12 pacotes do Réveillon) implementado (`marco_21_12`, estado `bonus_marco`).
  - Pacotes contados pela diferença por reserva contra a leitura de 16/11 (`linha_base.cobertura_reservas`, hash do id, sem dado de hóspede): estendida, encurtada e trocada de quarto contam; leitura incompleta é recusada; sem leitura, nada conta.
  - `portao --envio` por quarto (vale o mais antigo da pousada). Divisão da linha de descida por pousada marcada como interpretação da skill; "01→04 e 01→05" passou de "efeito aceito" a efeito colateral a relatar ao dono.
  - Testes: `test_reveillon_250k.py` com 57 (suíte 398 OK).
- **Segunda revisão independente (16/11, ~17:00 BRT), correções antes de gravar:**
  - Descida com histórico por marco (`degraus.<pousada>.<bloco>.marcos` no estado): cada marco (D7, D5, D3, D1) é avaliado uma vez, na primeira rodada em ou depois dele; fora dos marcos, sobe um degrau por dia só fora da linha vigente. Antes, com venda parcial, dava 1 degrau onde a regra pedia 3 ou 4 e subia com o bloco ainda abaixo da linha. O `registrar` roda em toda rotina.
  - Com degrau, o preço é o alvo do degrau (alvo × 0,95^k, sem a escada), como na proposta ("o maior valor entre o piso do período e o alvo do degrau"); antes ficava ~6% acima do alvo quando a pousada vendeu cedo e parou.
  - Piso do período do fim de semana em público (alvo público × 0,95^4 ÷ fator, nunca acima do pedido); antes, com o alvo cortado no pedido, o piso saía do pedido × 0,95^4 e o público ficava abaixo do piso aprovado.
  - Portão: a condição 2 compara o público também com o alvo público da ordem (antes, com o fim de semana cortado no pedido, abria 12% abaixo do alvo); price1 conferido só nos quartos com vaga; não abre na rotina em que o preço do fim de semana da pousada muda (`portao --plano`, `juntar` e validador); `--mostrar` só imprime e o lote sai só da pousada que passou (antes gravava o lote que abre o 01→03 com o portão fechado); o `portao --aplicar-config` saiu e entrou `aplicar-config --portao --orfas`, que aplica a decisão gravada (antes reavaliava depois do `registrar` e deixava a config sem o patch: a auditoria fechava o 01→03 de novo).
  - Validador: as travas da ordem valem para todo item das 4 noites nos 7 quartos, cite ou não a ordem; preço ou apagar nessas noites sem citar a ordem é ERRO (`restricoes.preco_so_pela_ordem`); piso do período e teto do Réveillon da Afrodite (8.000) conferidos; fim de semana da Villa com a promoção ativa no enviado de antes; a prova das exceções diz o quarto e as noites; o estado da ordem vem de `dados/reveillon_250k.json` com as flags da rodada do plano. `concorrencia_hidro_vista` e `ordem_recanto` pulam as noites com ordem por data.
  - Exceções das noites soltas fecham também quando a estadia aprovada não cabe (29/12 esgotada ou passada; 03/01 esgotada), por causa da regra de dia órfão do PriceLabs.
  - Afrodite em noite sem regra por data: o item leva a máscara do pacote (antes ficaria na do anúncio, abrindo a sexta 01/01 e a 31/12). `payloads` grava `conferir_gravacao.json` (estadia e máscara da regra a conferir na resposta da gravação).
  - Ordem: decisões de execução e interpretações da skill em `execucao_skill` (máximo adiado, marco de 21/12, como a parte da pousada é contada, marcos da descida, portão, exceções); `restricoes` com `piso_periodo`, `villa_com_promocao`, teto da Afrodite no Réveillon e as noites da prova das exceções. Pendência do dono com os itens (c) e (d).
  - Testes: `test_reveillon_250k.py` com 77; `test_scripts` mantém a ordem do Réveillon no escopo real dela. Suíte 418 OK.
- Testes: `test_plano_motor` (2) e `test_scripts::test_gerar_ordens_por_faixa` ajustados: supunham mínimo da Moinhos ≤ R$ 1.000 (passo 2 do mínimo do anúncio, 16/11: 1.058) e máximo do anúncio = máximo da noite.
- Como desfazer: pedir "Volte às regras anteriores do Réveillon" (`como_desfazer` da ordem).

## 12/11/2026 (~13:00 BRT): a proteção da noite esgotada não baixa o piso da escada (revisão independente)

- `pace.protecao_esgotada`: ao soltar o teto de uma noite esgotada, o piso vigente da escada ou do plano do dono acima do piso de proteção (p90 da âncora, pisos do dono) fica; só o piso = teto da Regra J antiga (ou sem regra por data conhecida) desce ao p90, como antes. Motivo: a rotina das 12:05 baixou o piso da King Spa 7 de 23/11 de R$ 1.569 para R$ 947 ao esgotar (regras.md 4d: "a proteção só SOBE o piso"). O motivo gravado cita a origem real do piso. Teste em `test_scripts.py` (test_protecao_esgotada_e_ajuste_de_tetos); 341 OK. As 4 noites da King Spa 7 (22, 23, 24 e 29/11) foram regravadas com o piso da escada às 13:00.
- Pendência aberta: o motor não gera item quando a Balcony já está no mercado pela regra dos 80%, e o validador acusa Regra G falsa quando o mesmo plano mexe na King Spa da noite (`motor-balcony-80-confirmacao-20261112`); por ora, item de confirmação só na validação.

## 10/11/2026 — Plano do dono de novembro a fevereiro no motor (ordem `dono-2026-11-09-plano-nov-fev`)
- Dono 09/11 ~23:35 BRT: "Pode aplicar tudo, com exceção da questão do balcone [...]". Decisões 1, 2, 3, 5, 6, 7 aprovadas; a 4 recusada e trocada pela regra dos 80% da Balcony (`regras.md` 4f).
- Novo: `scripts/plano_dono.py` (regras puras), `dados/regua_dono.json` (régua por noite de 09-10/11), `test_plano_dono.py`, `test_plano_motor.py`.
- `pace.py`: ramo do plano no laço por noite (depois de manual, preço por data e bloqueio; antes da esgotada), `plano_da_noite`, `item_do_plano`, `balcony_no_mercado`, R2 em `pisos_enviados` (sem os R$ 850 em sexta e sábado do período), piso de mercado de dia de semana de D7 a D0, coerência que não reajusta as noites do plano. Sem a ordem no arquivo, nada disso vale.
- `validar_plano.py`: a ordem do plano só serve de exceção nas noites do plano, no piso de mercado de D7 a D0 e na Balcony com 8/9 provados por `--precos`; nada de `abaixo_piso` genérico.
- `calendario_12m.py`, `ordem_recanto.py`, `faixas_dono.py`, `concorrencia_hidro_vista.py`: alinhados ao plano (exigências, faixa da Afrodite, sem ordem de faixa nas noites do plano, sem item nas noites do plano).
- Revisão: mapa do código (2 leitores), implementação, 2 revisores independentes (fidelidade com dry-run e verificador próprio; regressões contra o HEAD), 12 achados corrigidos; 341 testes OK.

## 09/11/2026 (~11:40-13:00 BRT): decisões do dono sobre mínimo, flutuação e Balcony ("1. Sim / 2 Sim / 3. Sim")
- **Por quê:** respostas às 3 perguntas da análise de mínimo, base e máximo do PriceLabs (09/11 10:17 BRT).
- **O que mudou:**
  - Ordens `dono-2026-11-09-minimo-piso-semana`, `dono-2026-11-09-sombra-flutuacao-vk7` e `dono-2026-11-09-balcony-personalizacao` em `dados/ordens_dono.json`; regras.md 6a; pendências `minimo-piso-semana-passos` e `sombra-flutuacao-teste-vk7` (16/11).
  - `quartos.json`: `referencia_semanal` atualizada para 09/11 (estava em 12/10) e `min` de Q7 920, Double 1035, Q2 977, VK2 944 (passo 1 gravado no PriceLabs).
  - PriceLabs: Balcony com sazonalidade, demanda, última hora e ocupação iguais ao grupo (antes: aggressive / aggressive / aggressive / tabela até −35%).
  - `scripts/sombra_flutuacao.py` (novo, com `test_sombra_flutuacao.py`): foto diária do preço gravado × preço solto estimado; `resumo` para a revisão de 16/11. SKILL.md 4 (revisão semanal: passos do mínimo e resumo da sombra) e 4d (registrar a foto de 10/11 a 16/11).
- **Revisão independente do `sombra_flutuacao.py` (09/11 tarde):** 12 achados confirmados e corrigidos, com nova revisão: vendas do próprio dia (subcomando `fechar` com o inventário do Beds24 das 16:53 e 19:53), piso das suítes = máx(piso do dono, mínimo do anúncio) (Afrodite R$ 1.500), festas fora da comparação, `--gravados` com a hora de cada plano e o valor que o PriceLabs cobra (percent_base), junção por quarto, `--hoje` conferido com o relógio, calibração por quarto (medida com 3+ noites, indicativa com 1-2) sem as noites com ajuste nosso, VK7 só dias de semana na manchete. 44 testes no arquivo novo.
- **Testes antigos com os mínimos de outubro:** o passo 1 do mínimo (quartos.json) derrubou 6 testes de `test_scripts.py` que usam o arquivo real com preços de outubro; o teste fixa agora os mínimos de antes (Q7 800, Double 900, Q2 850, VK2 879), como já fazia com os fatores. 310 OK.
- **Como desfazer:** mínimo: `update_listing_data` com Q7 800, Double 900, Q2 850, VK2 879 (e `quartos.json`); Balcony: `update_customizations` com as 4 chaves de `pricelabs/personalizacoes-balcony-antes-2026-11-09.json`; sombra: apagar o passo do SKILL.md (o script não grava nada no PriceLabs).

## 07/11/2026 (noite): passo 1 do plano de redução de chamadas (só texto, vale desde 08/11)
- **Por quê:** dono, 06/11: "preciso que melhore essa forma de comunicar as coisas lá para diminuirmos a quantidade de chamadas que temos que fazer". Plano em `pricelabs/plano-reducao-chamadas.md`, aprovado pelo dono em 06/11 ("Perfeito"). Passo 1: tirar as leituras repetidas e as chamadas sem uso (estimativa: 16 chamadas por dia).
- **O que mudou:**
  - (a) `SKILL.md` 4b: uma leitura do inventário de 12 meses do Beds24 (`inventario --de <hoje − 1> --ate <hoje + 367> --json <rascunho>/inv.json`) antes da auditoria; `auditar`, `plano`, `plano --so-estadia` e a conferência de D0 a D60 da rotina completa usam esse arquivo (`--inventario`). Antes, o `auditar` e o `plano` sem `--inventario` liam o Beds24 ao vivo de novo.
  - (b) `.claude/workflows/coleta-pricelabs.js`: o `get_pms_reservations` saiu do contexto da coleta e `bookings` saiu do `CONTEXTO_SCHEMA` (conferido com grep: nenhum script lê `contexto.bookings` nem `contexto.logs`; o `pace.py` lê só `contexto.sync`). Ele fica como plano B no `SKILL.md` ("Quando algo falhar": Beds24 sem resposta, com "vigia sem Beds24" no topo). As reservas da rotina completa vêm do `beds24.py movimento`. O `desde` da coleta passa a servir só aos logs.
  - (c) Leitura única de status: o `get_listing_data` (1 na coleta das 07:53, 1 às 10:53), sem `get_listings` antes. **Correção do plano:** conferido em 07/11, o `get_listings` não traz `last_date_pushed` nem `last_refreshed_at` (o `pace.py marcar-envio --coleta` precisa do `last_date_pushed`), então o `get_listing_data` ficou. O prompt da coleta (`READONLY` e tarefa do contexto) pede para não chamar o `get_listings`. O passo 7 da rotina completa usa o `last_date_pushed` da coleta, sem nova leitura.
  - (d) Recálculo em série, 1 tentativa por quarto por rotina, parar com 400 ou 429, nunca recalcular um quarto só para a coerência (vale o calendário de até 6 h ou o `--aceitar-velho`), e o detalhar (`parse_reasons_json`) fora do fluxo do motor: `SKILL.md` (orçamento, motor na rotina leve, passo 4, passo 7, "Quando algo falhar"), `regras.md` (orçamento de recálculo, 4c), `ferramentas.md` (tabela do PriceLabs).
  - (e) Rotinas leves: vendas só pelo movimento do Beds24 (saiu a diferença de ocupação do calendário do PriceLabs, que podia virar 7 `get_listing_prices`); às 13:53, 16:53 e 19:53, sem reserva, cancelamento ou alerta, nenhuma chamada ao PriceLabs nem à Booking; `get_user_logs` às 10:53 e antes de qualquer gravação, desde o início da rodada anterior menos 15 min.
  - (f) Às 10:53, a vitrine e a segurança usam as mesmas 2 buscas na Booking, na data alterada: o Recanto por coordenadas (pelo nome cai no id 15459723) e a Villa por `hotel_names` (`SKILL.md`, `regras.md` 6a, 28/10).
  - (g) Não aplicado: levar o `mercado_diario` para a segunda precisa do OK do dono (ordem de 20/10); fica em "Precisa do dono" no plano.
- **Como desfazer:** reverter `SKILL.md`, `references/ferramentas.md`, `references/regras.md` e `.claude/workflows/coleta-pricelabs.js` pelo git (a coleta volta a ler o `get_pms_reservations` e o `contexto.bookings`).

## 07/11/2026 (noite): passo 2 do plano de redução de chamadas, em sombra em 08/11
- **Por quê:** plano de 06/11 aprovado pelo dono, passo 2: uma leitura de cada tipo por rotina e um lote de gravação por rodada no Beds24 (estimativa: 25 chamadas por dia). Entra em sombra por um dia: os comandos atuais continuam decidindo e gravando, o novo roda ao lado, e a troca só vem depois de um dia inteiro de acordo e nunca antes de 10/11 (2 dias medidos do passo 1).
- **O que mudou (arquivo: função):**
  - `scripts/beds24.py`: comando `rodada` (1 GET `/bookings` com `modifiedFrom`, todos os status e `includeInvoiceItems`; `movimento_de`, `vigia_seguranca.classificar` e `reservas_abaixo.avaliar` na memória; JSON sem nomes pela lista branca `sem_nomes`; 1 nova tentativa depois de 10 s; saída 3 = "vigia sem Beds24"); `inventario --precos` (`includePrices`, `price1` por noite); `reservas --json` com a resposta crua sem nomes ({de, ate, lido_em, data}); `janelas` e `comparar` com `--reservas` (`ler_reservas_arquivo`: confere o tipo do arquivo, a janela e a idade de até 3 h); `editar-lote` com vários `--plano` (`juntar_planos`, ERRO em conflito entre planos); token de escrita guardado em `/root/.beds24/token_escrita` (0600, `expiresIn` − 5 min; 401 troca e tenta 1 vez); `_get`/`_post` pela camada `_abrir`, com espera pelo crédito de 5 min e 429 tentado 1 vez (cabeçalhos reais `X-Five-Min-Limit-*` e `X-Request-Cost`, e os da spec). A espera e o token guardado já valem nos comandos atuais.
  - `scripts/vigia_seguranca.py` e `scripts/reservas_abaixo.py`: `--arquivo` (só o `rodada --json`, desde ≤ `--desde` ≤ `lido_em`); `reservas_abaixo.py --inventario` (price1 do arquivo, GET só da noite que falta).
  - `scripts/concorrencia_hidro_vista.py`: `--reservas` (não vai junto com `--sem-beds24`).
  - `scripts/calendario_12m.py`: `--lote-unico` (passo 2(d)): `lote_beds24` e `lote_unico` juntam num arquivo os itens do `--plano-beds24` e do `--lotes-estadia`, cada mudança uma vez, o urgente (hoje a hoje + 14) primeiro.
  - Testes: `scripts/test_beds24_rodada.py` (novo) e os de `--lote-unico` em `scripts/test_calendario_sabado.py`; `test_scripts.py` segue igual.
  - Documentos: `SKILL.md` ("Em sombra a partir de 08/11" e citações nos passos), `ferramentas.md` ("Comandos em sombra (08/11)").
- **Como desfazer:** não usar os comandos e flags novos (sem eles, a saída e as chamadas são as de antes, conferido byte a byte com o Beds24 falso); para tirar a espera do crédito e o token guardado, reverter `beds24.py` pelo git e apagar `/root/.beds24/token_escrita`.

## 07/11/2026 (noite): travas do recálculo do PriceLabs (`cota_recalculo.py`), valem desde 08/11
- **Por quê:** "Travas que entram junto" do plano de 06/11, aprovado pelo dono. Limites oficiais: 3 recálculos por quarto em 24 h e 10 por conta por minuto; a tentativa que falha também conta (Balcony em 06/11: 1 recálculo e 2 falhas "Beds24 temporarily unavailable", depois 429). Entra já, sem sombra, porque só acrescenta uma trava antes de cada `refresh_listing_pricing`.
- **O que mudou:**
  - `scripts/cota_recalculo.py` (novo): `registrar` (tentativa em `dados/recalculos.json`, UTC com segundos, `--id-ms` do resultado MCP ou `--em` com fuso; gravação atômica com trava), `pode` (sai 0 ou 1: 3 em 24 h por quarto, 10 por minuto na conta, 429 da conta no último minuto, falha ou 429 do quarto na rodada; aviso quando a 3ª tentativa deixa sem vaga a rotina das 07:53) e `ver` (tabela por quarto e linha da conta). Testes em `scripts/test_cota_recalculo.py`.
  - `SKILL.md` ("Recálculo: travas" e os passos que recalculam), `regras.md` (orçamento de recálculo), `ferramentas.md` (tabela do PriceLabs e "Comandos em sombra (08/11)").
- **Como desfazer:** tirar as linhas do `cota_recalculo.py` do `SKILL.md`; o `dados/recalculos.json` pode ficar (só o script o lê).

## 07/11/2026 (noite): sábado de hoje com a sexta já passada vira sábado órfão (correção da regra do dono de 02/11)
- **Por quê:** em 07/11 (sábado), Panorâmica II, Panorâmica I e Balcony seguiam com o sábado fechado e estadia 2: o inventário do Beds24 não traz noite passada, então a sexta (que já não vende) não aparecia como esgotada, e o sábado órfão da ordem `dono-2026-11-02-sabado-orfao` ("sexta esgotada com sábado livre: `noCheckOut` e estadia 1") não saía. É correção de regra do dono: vale já, sem sombra.
- **O que mudou (arquivo: função):**
  - `scripts/calendario_12m.py`: `sabado_com_sexta_passada` (só o sábado que é hoje), `Ocupacao.prova_sexta_passada` (prova com `anterior_passada` = a sexta; o que a fonte não traz fica null), `classificar_beds24` com `hoje` e `lido_em` (troca para `noCheckOut` com o motivo "sexta DD/MM já passou", `orfas_estadia` com `orfa` e `orfa_prova`), `lote_sabado_orfao_hoje` (estadia 1 no lote do Beds24, com `min_stay_antes` e `pricelabs_tambem`), `comparar` com `hoje` (também com `--so-estadia`), `montar_plano`, `prova_sabado_orfao` com `hoje` opcional.
  - `scripts/validar_plano.py`: `checar_prova_orfa` com `noite` (a prova com `anterior_passada` só vale no sábado órfão de hoje, com a sexta = a véspera); com a sexta passada, o `--precos` da sexta não desmente o sábado.
  - Testes em `scripts/test_calendario_sabado.py` (dados sintéticos do caso de 07/11).
  - Documentos: `SKILL.md` 4b ("Sábado de hoje"), `ferramentas.md` (calendário de 12 meses). `regras.md` (Regra H) com a frase do sábado de hoje (conferência final de 07/11).
- **Conferência final (07/11):** o `pace.ajustar_tetos` recebe `hoje` e o repassa ao `prova_sabado_orfao` (o sábado de hoje regravado pelo pace mantém a estadia 1); o teste do caminho do pace deixou de ser pulado. Também: `editar-lote` com vários `--plano` não repete item igual (`repetidos_ignorados`); `rateDescription` cortado em 120 caracteres no JSON sem nomes; a troca do passo 2 nunca antes de 10/11; `mercado.md` com o Recanto por coordenadas; testes por `unittest discover`.
- **Como desfazer:** reverter `calendario_12m.py`, `validar_plano.py` e `pace.py` (com `test_calendario_sabado.py`) pelo git, juntos: o `pace.py` passa `hoje` ao `prova_sabado_orfao` e daria TypeError com o `calendario_12m.py` antigo. O sábado de hoje volta a depender da sexta no inventário.

## 05/11/2026 (~12:05 BRT): saída de sexta da Afrodite aberta e órfãs de feriado (decisão do dono)
- **Por quê:** dono, 05/11: "Isso, pode abrir Afrodite, saída de sexta. As faixas por dia, eu acho que está dentro do escopo por enquanto. As noites órfãs do feriado, a gente pode abrir." Respostas às pendências `afrodite-saida-sexta-dia-chegada` (a saída de sexta fechada deixava a quarta da Afrodite com 4 noites efetivas e a diária de quinta sem venda) e `pricelabs-orphan-days-feriado`. Faixas por dia: nada muda. Ordem `dono-2026-11-05-afrodite-sexta-orfas-feriado` (tipo "regra").
- **O que mudou (arquivo: função):**
  - `scripts/comum.py`: `orfa_permitida` (a órfã cabe na noite: nunca em pacote nem, no sábado, no sábado de festa; em feriado só com `orfa_em_feriado` / `orfas.em_feriado`), `sexta_reaberta` (override de sexta tirado pelo dono, fora de pacote), `mascara_valida`, `abrir_dia`; docstring de `aguardando_dono`.
  - `scripts/validar_plano.py`: `noite_orfa_decide` (novo; a noite órfã pela seguinte vale também em feriado e véspera, fora de pacote e sábado), `orfa_seguinte`, `estadia_alvo`, `estadia_planejada` (no feriado só a órfã decide: desce a 1; o resto fica com a estadia do feriado); `Validador.validar_data` (órfã e sábado órfão provados passam em feriado; pacote e sábado de festa barrados; `manter_reason` vale em item sem preço, piso nem teto); `validar_chegada_saida` (fechar de novo a saída de sexta da Afrodite só com ordem do dono mais nova que a de 05/11); `ordens_regra_estadia` (a ordem de 05/11 também não vira exceção "dono" genérica); `montar_payload` (sem reason no item só de estadia e/ou chegada/saída com `manter_reason`).
  - `scripts/calendario_12m.py`: `comparar` (órfã de feriado com item `orfa` e prova, também com `--so-estadia`; sábado órfão e dia isolado de feriado como informação; sexta da Afrodite com `check_out` por data fechando a sexta ganha item `check_out` com a sexta em 1, `check_in` e reason mantidos); `prova_sabado_orfao` (feriado); `classificar_beds24` (sexta da Afrodite com restrição de chegada/saída volta a `none` com `pricelabs_tambem`; sábado órfão de feriado em `orfas_estadia` e fora de `sabados_estadia_abaixo`; a órfã de feriado no lote só de estadia, com o nome do feriado); `lote_estadia_dia_chegada` e `montar_plano` (motivos); rótulo do resumo do Beds24.
  - `scripts/pace.py`: `ajustar_tetos` (o `check_out` herdado que fecha a sexta da Afrodite volta com a sexta em 1; a órfã de feriado pela `estadia_da_noite`).
  - `dados/quartos.json`: `regra_h_beds24.sexta_override_por_quarto` sem a Afrodite (nota datada), `sexta_reaberta_por_quarto` {"Afrodite": "noCheckOut"}, `sexta_reaberta_ordem_id`, `sexta_reaberta_nota`; `orfas.em_feriado` e `em_feriado_ordem_id`; `estadia_por_dia_chegada.orfa_em_feriado`, `orfa_em_feriado_ordem_id`, `orfa_em_feriado_nota`; `aguardando_dono` apagada.
  - `dados/ordens_dono.json`: ordem nova; `substituida_em_parte` nas ordens de 01/11 da Afrodite (parte "saída de sexta fechada").
  - `dados/pendencias.json`: `afrodite-saida-sexta-dia-chegada`, `pricelabs-orphan-days-feriado` e `afrodite-quinta-orfa-feriado` resolvidas.
  - Documentos: `regras.md` (Regra A, Regra H, 6a, 6b), `SKILL.md`, `ferramentas.md`, `aprendizados.md`.
  - Testes: `TestDecisoes0511AfroditeSextaOrfasFeriado` (7 testes: dados e ordem, órfã de feriado no plano, no lote e no validador, pace, sábado órfão de feriado, dia isolado de feriado, sexta da Afrodite no PriceLabs, no validador e no pace) e ajustes de 9 testes que fixavam o comportamento antigo (157 OK).
- **Escolha de implementação:** no feriado a órfã só desce; quando a noite seguinte reabre, a volta à estadia do feriado fica com o plano completo (`calendario_12m.py plano` sem `--so-estadia`, que já sobe feriado até a exigida), não com o plano só de estadia nem com o lote do Beds24, para não desfazer uma liberação de 1 noite em feriado dada pelo dono.
- **Como desfazer:** reverter os scripts pelo git; `orfa_em_feriado` e `orfas.em_feriado` false voltam a órfã a "fora de feriado"; pôr {"Afrodite": "noCheckOut"} de volta em `sexta_override_por_quarto` (com ordem nova do dono) fecha de novo a saída de sexta.

## 05/11/2026 (madrugada): correções da revisão adversarial da estadia pelo dia de chegada
- **Por quê:** a revisão da implementação da ordem do dono de 04/11 ("Abriremos apenas para uma diária. A diária de domingo, a diária de terça e a diária de quinta. Todas as outras deverão ser com no mínimo 2 dias"; "Sim, mantém feriados e pacotes; libera órfã; começa amanhã") achou: o plano do PriceLabs decidia a órfã pelo recálculo e o lote do Beds24 pelo inventário (um subia o que o outro descia); o plano comparava com o `min_stay` do recálculo e não com a estadia efetiva (Balcony 04/02/2027 com efetiva 3 ficava sem item, o lote descia a 1); segunda, quarta e sexta ficavam no padrão "PriceLabs Recommended", que muda sozinho; o `manter_reason` valia em toda data com regra, até nas só de estadia; o período da sazonalidade do próprio Aniversário de SP segurava o domingo 24/01 em 2 mesmo fora do feriado; o `pace.ajustar_tetos` regravava sábado com 1; a ordem da regra servia de exceção "dono" genérica; a gravação de 12 meses ia numa chamada só; a Afrodite (saída de sexta fechada) não cabe na quarta com 2.
- **O que mudou (arquivo: função):**
  - `scripts/calendario_12m.py`: `Ocupacao` (fonte única da noite livre/esgotada: inventário do Beds24 quando houver, `numAvail` > 0 / <= 0; recálculo só sem ele) usada por `comparar`, `classificar_beds24`, `estadia_da_noite` e `prova_sabado_orfao`; o dia isolado e o dia órfão exigem a própria noite livre; a prova da órfã sai do Beds24 (`orfa_prova` com `fonte` "beds24", `unidades`, `noite_numAvail`, `seguinte_numAvail`, `lido_em`); `ler_inventario` (hora da leitura pelo arquivo ou `--inventario-lido-em`), `ler_inventario_beds24` (a leitura ao vivo vem antes do plano); `ler_efetiva` e `--efetiva QUARTO=<get_listing_prices>` (vence o `min_stay` do recálculo; ERRO com arquivo de outro anúncio); estadia explícita (`tipo_estadia` "explícita") em toda segunda, quarta e sexta e na temporada com 2 sem estadia na regra por data (com `--regras`); `regra_tem_preco` (o `manter_reason` só com preço, piso, teto, base, chegada/saída ou reason da Regra J); `montar_plano` cita a temporada (`nome_temporada`) e a fonte da prova; `lotes_estadia` (por pousada, `<pousada>_urgente` de hoje a D14 e `<pousada>_<quarto>`); quartas da Afrodite como informação "aguardando o dono".
  - `scripts/validar_plano.py`: `periodo_temporada`/`estadia_temporada_dia` (o período que se sobrepõe a feriado de `quartos.json` não é temporada); `regra_do_dia_decide`, `orfa_seguinte`, `estadia_alvo`, `estadia_planejada` com `quarto` (aguardando o dono); `checar_prova_orfa` (Beds24 com a data da leitura de hoje ou ontem, ou recálculo; vizinha "seguinte" ou "anterior"); sábado órfão provado (`orfa` "sábado" + `orfa_prova`) aceito com qualquer `ordem_id`, com `regra_h_beds24.orfas.ativa`; pela ordem de 02/11 só com `excecao` "dono" (sem ela nem prova, ERRO); `ordens_regra_estadia` (a ordem da regra não vale como exceção "dono" fora da estadia: preço fixo, Regra I, chegada/saída, piso de feriado); `libera_estadia` devolve o motivo ("não libera 'estadia'", "é anterior à regra de 04/11", "própria regra"); `--fatias PASTA` e `--max-datas`.
  - `scripts/fatiar_payload.py` (novo): `fatiar` (até 70 datas por quarto e chamada; D0 e D1 em chamadas próprias; apagar antes; depois D0, D1 e o resto, quarto a quarto) e `gravar_fatias` (um arquivo por chamada e `fatias.json`).
  - `scripts/beds24.py`: `editar_lote` pula e relata o item cujo `minStay` lido na hora difere do `min_stay_antes`, grava em blocos de até 100 faixas por POST (`--max-faixas`), relê e confere cada bloco e para no bloco com erro de gravação.
  - `scripts/pace.py`: `ajustar_tetos` no sábado regrava 2 (ou a do feriado) quando a herdada é menor ou nenhuma, salvo o sábado órfão provado, que mantém 1 com `orfa` "sábado" e prova.
  - `scripts/comum.py`: `aguardando_dono`.
  - `dados/quartos.json`: `estadia_por_dia_chegada.aguardando_dono` = {"Afrodite": ["qua"], "motivo": ...} (pendência, não ordem nova).
  - `dados/pendencias.json`: `afrodite-saida-sexta-dia-chegada`, `pricelabs-orphan-days-feriado`, `nove-de-julho-quarta-0707`, `overbooking-beds24-vk2-double-nov`.
  - Documentos: `regras.md` (Regra A: o que a ordem libera, fonte única, efetiva, explícita, pendência da Afrodite, gravação segura; Regra H: sábado órfão provado; 6b), `SKILL.md` (rotina completa com `--regras`, `--efetiva`, `--inventario` e gravação em fatias; rotina leve com o inventário lido na hora).
  - Testes: `TestRevisao0511Estadia` (12 testes, um por correção) e ajustes de 4 testes (150 OK).
- **Como desfazer:** reverter os scripts pelo git; apagar `aguardando_dono` volta as quartas da Afrodite à regra; sem `--efetiva` e sem `--inventario` o plano volta ao recálculo (com a leitura ao vivo do Beds24 ligada, o inventário entra; use `--sem-beds24` para o comportamento antigo).

## 05/11/2026: estadia mínima pelo dia de chegada (dono, 04/11 21:00 BRT)
- **Por quê:** dono, 04/11: "Vamos ajustar aqui uma estratégia que eu sempre usei. Abriremos apenas para uma diária. A diária de domingo, a diária de terça e a diária de quinta. Todas as outras deverão ser com no mínimo 2 dias." Perguntado sobre feriados e pacotes, órfã e última hora, e início: "Sim, mantém feriados e pacotes; libera órfã; começa amanhã".
- **A regra:** domingo, terça e quinta 1 noite; segunda, quarta e sexta 2; sábado 2 e fechado (Regra H). Feriados, vésperas e pacotes com a estadia própria, inclusive na noite órfã; temporada acima do dia vale (pico de julho 2). Noite órfã (livre com a noite seguinte esgotada no quarto) com 1. Última hora não libera. Nos 7 quartos, desde as noites de 05/11, em 12 meses, no Beds24 e no PriceLabs por data.
- **Achados da fase de entendimento que o código resolve:**
  - (a) `classificar_beds24` devolvia segunda e quarta a 1 (`semana_estadia_acima`) e não auditava a sexta;
  - (b) `validar_plano.estadia_exigida` não tinha regra por dia;
  - (c) `calendario_12m.comparar`: item com piso faltando levava max(exigida, efetiva) e desfazia a órfã;
  - (d) `_cheia` e `ler_recalculo.dia_isolado` usavam só `mu_occupancy`, que vem "-1" na Afrodite (1 unidade);
  - (e) `pace.ajustar_tetos` herdava o `min_stay` da regra apagada (Panorâmica II, sexta 06/11, regravada com 1 em 04/11);
  - (f) a exceção "dono" de feriado e sábado no validador aceitava qualquer ordem válida, mesmo sem liberar estadia;
  - (g) a ordem nova tem de ser tipo "regra" (acompanhamento, manual ou preço por data tirariam as noites do motor ou das faixas).
- **O que mudou:**
  - `dados/quartos.json`: `parametros.estadia_por_dia_chegada` (`por_dia` dom 1, seg 2, ter 1, qua 2, qui 1, sex 2, sáb 2; `desde` 05/11; `orfa_noite_seguinte`; `ordem_id`); nota em `regra_a_janela_dias` (fora de uso).
  - `dados/ordens_dono.json`: ordem `dono-2026-11-04-estadia-dia-chegada` (tipo "regra"; libera `beds24_inventario` e `estadia_1_orfa`; **não** libera `estadia`: corrigido na revisão abaixo, o texto anterior dizia que liberava).
  - `scripts/comum.py`: `regra_dia_chegada`, `estadia_do_dia` e `estadia_pacote`.
  - `scripts/validar_plano.py`: `estadia_exigida` por dia de chegada (pacote, feriado, dia, temporada acima); `estadia_alvo` e `orfa_seguinte` (1 na noite órfã, com `orfa` "seguinte" e `orfa_prova`, conferida contra `--precos`); ERRO para estadia abaixo ou acima da do dia sem órfã provada nem ordem que libere `estadia`; a exceção `regra_h` de última hora sai; a exceção "dono" em feriado e sábado só com ordem que libere `estadia`; aviso ao apagar a substituição de qualquer dia com estadia.
  - `scripts/calendario_12m.py`: órfã pela noite seguinte (`estadia_da_noite`; o inventário do Beds24 é lido até `--ate` + 1); `classificar_beds24` devolve `estadia_dia_chegada` (segunda, quarta e sexta 2; domingo, terça e quinta 1; órfã 1; feriado e pacote fora); a sexta órfã sai de `orfas_estadia` (fica só o sábado órfão de 02/11); `comparar` não regrava a estadia exigida na noite órfã com 1; dia isolado entre noites esgotadas fica como informação.
  - Lote do Beds24 por pousada: leva o `min_stay` da estadia do dia e da órfã, com `pricelabs_tambem` (a mesma estadia vai ao PriceLabs por data, senão o envio desfaz o Beds24).
  - `scripts/pace.py`: `ajustar_tetos` recebe os calendários e, na noite da regra do dia (fora de feriado, pacote e sábado), põe a estadia da regra (ou 1 na órfã), não a herdada da regra apagada.
  - `_cheia` da Afrodite: esgotada por `num_bookings` (`comum.vendidas_total`), não por `mu_occupancy`.
  - Testes novos da regra do dia, da órfã, do lote e do `ajustar_tetos`.
  - Documentos: `regras.md` (Regra A reescrita; Regra H com a órfã geral e o fim do sábado de última hora; 6a; 6b com a linha nova e os trechos substituídos), `SKILL.md` (auditoria do Beds24, estadia de 60 dias, plano de 12 meses, gatilho da rotina leve em qualquer noite de D0 a D7), `ferramentas.md`, `aprendizados.md`, `estrategia.md` (D2 decidida), `plano-12-meses.md` e `dados/pendencias.json`.
- **Tamanho:** 684 quarto-noites no Beds24 e ~654 no PriceLabs por data, quase todas segunda, quarta e sexta de 1 para 2; 72 noites de feriado e pacote protegidas.
- **Pendências para o dono:** feriadões de 2027 com estadia 3 no Beds24 contra 2 nas regras (7 de Setembro, 12 de Outubro e Finados) e Tiradentes 20-21/04 (a skill não reduz estadia de feriado sozinha); estadia mínima por dia da semana na tela do PriceLabs, no grupo Recanto dos Moinhos, como rede de segurança, e a decisão sobre o "orphan days", que hoje solta noite de feriado.
- **Como desfazer:** `parametros.estadia_por_dia_chegada.ativa` = false (o validador volta a exigir só sábado 2 e feriados); apagar a ordem `dono-2026-11-04-estadia-dia-chegada`; reverter os scripts pelo git; regravar a estadia de antes no Beds24 e no PriceLabs com um lote reverso, a partir do inventário lido antes da gravação.

## 04/11/2026 11:50 BRT: faixas do dono por tipo de noite viram regra permanente (dono)
- **Por quê:** dono, 04/11: "Para feriados, vamos aplicar o F5 e baixar gradualmente caso a lotação esteja abaixo da expectativa 7 dias antes. Para Natal, aplicar F5, Réveillon F5, inverno e final de semana F5. Para dias de semana, vamos aplicar F2 e fins de semana do mês de dezembro e os últimos dois de novembro, vamos aplicar F3."
- **O que mudou:**
  - `dados/faixas_dono_regra.json`: a regra (tipos, faixa, leituras, acompanhamento substituído).
  - `scripts/faixas_dono.py ordens`: uma ordem `alvo_por_data` por noite e pousada, de D2 a D60, nos 7 quartos (Afrodite e Balcony pelo fator da tabela, `fator_quarto`; Balcony limitada a 90% das King Spa); piso suspenso por ordem anterior com `abaixo_piso` vale (sem o mínimo do anúncio); ordem mais nova do dono vence; acompanhamento só por lista.
  - `scripts/pace.py`: `degrau_atras_da_ordem` (descida gradual em D7/D5/D3/D1, também com 70% ou mais vendido), `limite_volta_degrau` (volta à faixa no passo da antecedência), `teto_anuncio` e `limitar_ao_maximo` (piso efetivo nunca acima do máximo do anúncio, em cadeia no Recanto), Regra G com piso de ordem acima de 90% da King Spa livre.
  - `scripts/ordens.py`: `noites_fora` por quarto.
  - `scripts/validar_plano.py`: ERRO para piso efetivo acima do máximo do anúncio.
  - `regras.md` 4e e 6b; `SKILL.md` (passo da rotina completa); pendência do gatilho semanal fechada (superada).
  - Testes novos (123 OK).
- **Revisões independentes:** a 1ª (2 revisores) achou o piso acima de R$ 5.000 no Natal/Réveillon por arredondamento, a Afrodite presa abaixo da F5, a Balcony fora da F5 dos feriados, o degrau que não descia com 70% vendido e voltava de uma vez, a King Spa 7 presa no mínimo do anúncio, o gatilho da F2 divergente da página e o acompanhamento do Aniversário de SP perdendo noites. Tudo corrigido antes de gravar.
- **Como desfazer:** apagar as ordens `dono-2026-11-04-faixa-*` de `dados/ordens_dono.json` e as anotações "passaram às ordens dono-2026-11-04-faixa" (`noites_fora`) das ordens antigas (cópia em `pricelabs/pace/ordens_dono_antes_faixas_2026-11-04.json`); reverter os scripts pelo git.

## 04/11/2026 10:45 BRT: régua de faixas F1 a F5 por hotel e tipo de noite (dono)
- **Por quê:** dono, 04/11: "Crie uma tabela para cada hotel ... para que eu possa sempre orientar em qual faixa vamos flutuar."
- **O que mudou:**
  - `scripts/faixas_dono.py`: medição por tipo de noite (mediana por mês), pisos por noite com exceções, posição de hoje, calendário e página.
  - Também `scripts/faixas_pagina.html`, `dados/faixas_dono.json` e `dados/faixas_dono_tipos.json`.
  - `regras.md` 4e: faixas e tradução "faixa N" em ordem `alvo_por_data` pelos pisos.
  - SKILL.md: linha dos arquivos.
  - Testes `TestFaixasDono`.
  - Varreduras brutas em `pricelabs/pesquisa-booking/faixas-2026-11/`.
- **Como desfazer:** apagar esses arquivos e a seção 4e; nada foi gravado no PriceLabs nem no Beds24.

## 04/11/2026 08:20 BRT: proteção da noite esgotada não fica abaixo do piso da ordem por data
- **Por quê:** rotina de 04/11. Com a Panorâmica II de volta ao motor, a proteção das noites esgotadas de 08-12/11 iria a R$ 1.220 (p90 da âncora geral de dia de semana, R$ 446-590 públicos), abaixo do piso da régua com hidro dessas noites (R$ 1.409-1.624; dono 03/11, "Aplique a regua com Hidro"). King Spa 2 12/12: R$ 1.479 contra R$ 2.059 da régua da Villa.
- **O que mudou:** `pace.py` (chamada de `protecao_esgotada`): o piso extra passa a incluir `pisos_enviados[quarto]` da ordem `alvo_por_data` da noite, só com `max` (o piso baixo das ordens de base do mercado não muda nada). Teste em `test_protecao_esgotada_e_ajuste_de_tetos`.
- **Como desfazer:** tirar o bloco "04/11 (Panorâmica II 08-12/11 ...)" em `pace.py` e o trecho correspondente do teste.

## 03/11/2026 16:30 BRT: Booking fechada pelo limite do canal no Beds24 (dono)
- **Por quê:** dono, 03/11: "Vamos fechar as disponibilidades dos 2 hoteis . Tanto recanto e villa dolce amore na booking apensa s." (extranet invadida).
- **O que mudou:** `beds24.py`: `corpo_edicao(..., canais_max={"booking": 0|None})` grava `channels.booking.maxBookings` (o 0 vai como texto "0", porque a API ignora o 0 numérico); `inventario` lê `canais_max`; `editar_lote` aceita e confere `canais_max`. Teste `TestBeds24LimiteCanal`; 117 OK. Gravado nos 7 quartos de 03/11/2026 a 02/11/2028 e conferido.
- **Como desfazer:** `editar-lote` com `canais_max` {"booking": null} no mesmo período.

## 03/11/2026 14:30 BRT: vigilância de segurança (dono: Booking invadida)
- **Por quê:** dono, 03/11: "A nossa bokking .com foi invadida ." e "Precisamos proteger nossas propriedades".
- **O que mudou:** `scripts/vigia_seguranca.py` (somente leitura no Beds24: origem desconhecida, rajada de 3+ cancelamentos do mesmo canal em 3 h, reserva sem valor; saída sem nomes de hóspedes); `quartos.json` → `parametros.seguranca` (origens conhecidas, limites, id e endereço das duas propriedades na Booking, faixa da razão Booking ÷ enviado); `SKILL.md` (vigilância em toda rotina e conferência das propriedades na Booking às 10:53); pendência `booking-invadida-2026-11-03`. Teste `TestVigiaSeguranca`.
- **Primeira rodada (01 a 03/11):** 123 reservas lidas; 1 alerta: 3 cancelamentos da Booking em 3 h em 03/11 (08:53 a 11:37 BRT).
- **Como desfazer:** tirar o passo do `SKILL.md` (o script só lê).

## 03/11/2026 12:00 BRT: Panorâmica II de volta ao motor (dono: "ela deve flutuar como o planejado")
- **Por quê:** a Q2 estava fora do motor desde 30/10 por uma "tarifa fixa" na Booking (50067466) vista em 2 reservas de 21/10. As reservas da Booking da Q2 no Beds24 mostram preço do dia nas demais tarifas (60962482, 50068135), inclusive em 30/10 e 03/11. O dono pediu que ela flutue como o planejado.
- **O que mudou:** `quartos.json` (Q2 sem `fora_do_motor`; `motor_nota`), `pendencias.json` (q2-tarifa-booking-fixa resolvida), ordem `dono-2026-11-03-q2-flutua`, `SKILL.md`, `regras.md`, `estrategia.md`, `plano-12-meses.md`. O código de `fora_do_motor` fica (vale para outro quarto no futuro). Testes 115 OK.
- **Como desfazer:** devolver `"fora_do_motor": true` à Q2 em `quartos.json` (só com o dono).

## 03/11/2026 10:50 BRT: gatilho de 7 dias e régua com hidro nos dias de semana de novembro (dono: "1. Sim 2. Aplique a regua com Hidro . 3. Sim")
- **Por quê:** o dono aprovou a descida ao p50 a 7 dias sem venda nova e pediu a régua com hidro também nos dias de semana de novembro da Recanto (estava perto do p25 pela ordem de 01/11 de forçar reservas).
- **O que mudou:**
  - `pace.py`: `piso_atras_da_ordem` (ordem `alvo_por_data` com `piso_atras` e `gatilho_dias`): a até `gatilho_dias` da noite e sem venda acima de `vendidas_base`, o piso da ordem desce ao `piso_atras`, nunca abaixo do piso padrão sem `abaixo_piso`; vale na escada e na coerência da Panorâmica II. Teste `test_gatilho_d7_sem_venda_nova`; 115 OK.
  - `ordens_dono.json`: 16 ordens `dono-2026-11-03-recanto-semana-hidro-MMDD` (sem `abaixo_piso`; `gatilho_dias` 9 em 11 e 12/11); as 8 de fim de semana ganharam `piso_atras` e `gatilho_dias` 7; as 16 noites saíram da `dono-2026-11-01-recanto-base-mercado` e 08/11 da `dono-2026-10-26-genius-300`.
- **Pendência de código (antes de 08/11):** o gatilho é por noite. Quando uma noite da semana chega aos 7 dias antes das outras, ela desce ao p50 e as noites com menos vendas da mesma semana seguem no p65 (inversão de 2-3 dias). Caminho proposto: ao disparar o gatilho, as noites da mesma semana com menos vendidas ganham piso no máximo igual ao dela.
- **Como desfazer:** tirar `piso_atras`/`gatilho_dias` das ordens (o código só age com eles) e pedir ao dono para voltar a Recanto dos dias de semana à base do mercado.

## 03/11/2026 07:30 BRT: pacotes fechados de Natal e Ano Novo (dono)
- **Por quê:** dono: "Natal de 23 a 25 ... apenas tenhamos reservas nessas datas. Ano Novo ... de 30 a 01 prefixado. Podendo o hóspede estender até o dia 03 apenas."
- **O que mudou:**
  - `beds24.py`: lê e grava `maxStay` (estadia máxima, 1 a 30; recusa mínima acima da máxima), no `editar` (`--max-stay`) e no `editar-lote` (`max_stay`, relido e conferido).
  - `calendario_12m.classificar_beds24`: `regra_h_beds24.override_por_data` (chegada/saída por data em todos os quartos, acima do sábado e da sexta da Afrodite), `estadia_minima_por_data` e `estadia_maxima_por_data` (saem em `estadia_por_data`; o lote leva `min_stay` com `pricelabs_tambem` e `max_stay` só no Beds24).
  - `quartos.json`: feriados Natal 23-24/12 e Réveillon 30/12-02/01 (25-26 e 29/12 seguem com o piso de feriado em entradas próprias); 02/01 sai de `sabados_excecao`.
  - `ordens_dono.json`: ordem `dono-2026-11-03-festas-pacotes`; a ordem dos sábados de festa fica só com 26/12.
  - Testes: `test_pacotes_festas_beds24`, `test_beds24_estadia_maxima_no_corpo`, `test_validador_pacotes_festas_pricelabs` e 2 ajustados; 113 OK.
- **Como desfazer:** tirar as três chaves por data de `regra_h_beds24`, voltar os feriados de Natal (24-26/12, 2 noites) e Réveillon (29/12-02/01, 3 noites) e regravar o Beds24 (estadia máxima 7) e o PriceLabs.

## 02/11/2026 09:00 BRT: conferência do recálculo com a folga do percentual inteiro (rotina das 07:53, segunda)
- **Por quê:** o payload grava piso e teto em percent_base inteiro e arredonda o piso para cima; o erro chega a 1% da base do quarto. Na conferência da Villa, King Spa 7 03/11 (plano R$ 744, gravado −49% = R$ 755) e King Spa 2 05/11 (R$ 789 → R$ 800) saíram "❌ diferente" com a regra certa.
- **O que mudou:** `ler_recalculo.py`: `tolerancia_percentual(valor, base)` = 1% do maior entre o valor e a base do quarto + R$ 1 (nunca menos que 1,5% do valor), no piso e no teto. Teste `test_tolerancia_do_percentual_inteiro_usa_a_base` (R$ 11 acima passa; R$ 40 continua ❌); 110 OK.
- **Correção de datas:** as duas entradas de 22:30 e 23:20 abaixo eram de 01/11 (estavam com 02/11).
- **Como desfazer:** reverter o commit.

## 02/11/2026 07:50 BRT: sexta da Afrodite com saída fechada na auditoria do Beds24
- **Por quê:** o alinhamento de 01/11 gravou `check_out` 1111100 nas sextas da Afrodite no PriceLabs (abre a sexta; a sexta é o 5º caractere de segunda a domingo) e o envio levou ao Beds24 a saída de sexta liberada nas 52 sextas.
- **O que mudou:** `quartos.json` → `regra_h_beds24.sexta_override_por_quarto` (Afrodite: noCheckOut); `calendario_12m.classificar_beds24` devolve a sexta fora do alvo com `pricelabs_tambem`. Teste `test_sexta_da_afrodite_com_saida_fechada`.
- **Como desfazer:** tirar `sexta_override_por_quarto` e regravar as sextas.

## 01/11/2026 21:25: sábados fechados para entrada e saída, sempre (dono, 02/11)
- **Por quê:** dono: "Preciso que mantenha todos os sábados fechados sempre, tanto para a entrada quanto para a saída."
- **O que mudou:** `quartos.json` → `regra_h_beds24.sabado_override` = noCheckInOrCheckOut (nota nova); `calendario_12m.classificar_beds24` lista `sabados_fora_da_regra` (qualquer override diferente do alvo) e o lote fecha o sábado; `validar_plano.validar_chegada_saida` dá erro em item que abra entrada ou saída no sábado (sem excecao dono). Testes `test_beds24_sabados_fechados_365` e `test_validador_chegada_saida` reescritos (101 OK). Ordem `dono-2026-11-02-sabados-fechados`.
- **Como desfazer:** tirar `sabado_override` de `quartos.json` (volta a Regra H de 01/11) e regravar os sábados pelo `--plano-beds24`.

## 01/11/2026 20:20: topo da rampa da escada (rotina das 19:53 e "Sim" de dezembro)
- **Por quê:** a King Spa 7 de 05/11 vendeu (2→3/7) e não subiu: com ordem piso_por_data na noite, o topo da rampa (piso padrão) saía igual ao piso da ordem. E o dono aprovou a Villa das festas "perto da mediana, com a escada subindo a cada venda", o que pede um topo acima do piso padrão.
- **O que mudou:** `pace.py`, caminho da escada: `piso_pad = max(piso com as ordens sem alvo, pisos_enviados padrão do dono, topo_enviados[quarto] da ordem)`. Teste `test_escada_topo_da_rampa` (falha no código anterior; 101 OK). Ordens novas com `topo_enviados` (Villa 21-23/12 e 27-28/12) e a de gatilhos (tipo `acompanhamento`).
- **Como desfazer:** reverter o commit e tirar `topo_enviados` das ordens.

## 01/11/2026 19:15: segunda revisão independente (das correções de 18:40)
- **Por quê:** verificação adversarial das correções (3 lentes + verificação de cada achado, 12 agentes, cenários com o estado real das 21:03 UTC). Confirmados: (a) com `--noites`, a Regra G ainda varria as 60 noites da Balcony e, com o calendário da manhã da King Spa (anterior às descidas das 18:03), desfaria 18-19 descidas da Balcony e a poria acima da King Spa; (b) o plano registrava o ledger antes de validar e gravar (plano barrado ou refeito deixava passo fantasma); (c) a Panorâmica I esgotada (preço velho de calendário) puxava a Panorâmica II para baixo da Moinhos; (d) a trava da escada prendia a Panorâmica II na Moinhos em noite forte (−50% em 14/11 e 22/11 na simulação); (e) o degrau de uma reserva de 2,9% (R$ 755 → 777) ficava na tolerância de 3% pelo arredondamento do percent_base e a reserva não subia a noite.
- **O que mudou (`pace.py`):** `preco_no_vigente` (preço do calendário velho dentro do piso/teto das `--regras` vigentes); coerência só nas noites do filtro na rotina leve; o `plano` não grava mais o ledger (sempre `registrar --plano` depois de gravar; `--sem-registro` virou padrão); Panorâmica II só com as suítes livres, sem descer na noite forte com escada (só corta acima da Panorâmica I), e a trava de teto da escada não vale quando a coerência informa teto; degrau da escada comparado pelo valor efetivo. 3 testes novos, que falham no código anterior (100 OK). Plano real em sombra: idêntico. Achados baixos também corrigidos: o ledger guarda o `total` da contagem (rodada com só parte dos quartos não libera passo), `--noites` sem valor = nenhuma noite, `registrar` recusa o payload do validador; SKILL.md sem a frase "as rotinas leves não dão passo novo". Fica como era: com a escada desligada, a Panorâmica II volta à saída antiga da ordem (piso padrão).
- **SKILL.md:** rotina leve com `--regras` de todos os quartos passados, coerência só nas noites com venda, `--aceitar-velho` só para item de coerência sem saldo de recálculo, registro depois da gravação; rotina completa idem.
- **Como desfazer:** reverter o commit.

## 01/11/2026 18:40: revisão independente da escada de vendas (6 achados corrigidos)
- **Por quê:** revisão adversarial (3 revisores, cenários com config, ordens e âncora reais) da escada de 01/11.
- **O que mudou (`pace.py`):** (1) a Panorâmica II não sai mais da ordem quando o Recanto vende bem (saltava para o piso padrão de R$ 1.220/2.000, acima das outras duas): piso na Moinhos e teto pelo percentil da escada, sempre entre as duas; (2) o ledger só recebe o que é gravado: `--noites` (rotina leve: passo só nas noites com venda nova, os outros calendários servem à coerência), `--sem-registro` e o comando `registrar --plano`; (3) `sincronizar_pace`: depois da coerência o passo registrado é o valor final (a Panorâmica I subida pela Moinhos não vira "desce"); (4) `escada_vendas.ativa` desligada desliga a escada, a trava de teto e a liberação por venda; (5) nas suítes de 1-2 unidades a contagem da cadência é a da pousada (a mesma da reta), com `base` no ledger; (6) o teste `test_curva_status_alvo_passo` voltou a existir. A liberação da cadência por "ordem criada hoje" já tinha sido limitada a uma vez por noite (`criada_em`, 18:05). Testes novos: Panorâmica II sem salto (falha no código anterior), escada desligada, filtro e registro, sincronização e base da contagem (97 OK).
- **SKILL.md:** rotina leve com todos os calendários da pousada e `--noites`; plano gravado inteiro (ou `--sem-registro` + `registrar`).
- **Como desfazer:** reverter o commit; nenhum preço gravado mudou por causa destas correções.

## 01/11/2026 18:05: ordem só para baixar e ordem nova uma vez por noite (dono: "1 . Sim / 2. Sim")
- **Por quê:** a ordem da Consciência Negra (p75) subiria noites que estavam abaixo do p75 (Balcony 19-21/11, Moinhos e Panorâmica II 19/11) e as noites com passo do motor de manhã ficariam presas na cadência até amanhã; mas liberar a cadência para toda ordem criada hoje daria mais um passo a cada nova rodada do dia.
- **O que mudou:** `pace.py`: `so_desce` na ordem (a ordem nunca sobe a noite) e `ordem_nova_sem_passo` (a ordem criada hoje passa pela cadência só se a noite não teve passo depois de `criada_em`). `ordens_dono.json`: `criada_em` nas 3 ordens novas. Teste `test_ordem_so_desce_e_ordem_nova_uma_vez` (92 OK).
- **Como desfazer:** tirar `so_desce`/`criada_em` das ordens; sem `criada_em` vale a cadência normal.

## 01/11/2026 11:30: Beds24 com leitura do inventário e edição (dono)
- **Por quê:** dono: "Guarde esse token para acessar o beds24 e verificar sempre o inventário e editar sempre que precisar". O token enviado no chat foi recusado pelo Beds24 (apagado; nada no repositório). O painel do Beds24 só gera long life token de leitura; escrita só por código de convite.
- **O que mudou:** `scripts/beds24.py`: `inventario` (GET /inventory/rooms/calendar: numAvail, minStay, override) e `editar` (POST, simulação por padrão, `--aplicar` grava e relê; só disponibilidade, estadia mínima e chegada/saída; trava preço e valores fora do intervalo); credencial de escrita por `BEDS24_INVITE_CODE` → refresh token em /root/.beds24 (600) ou `BEDS24_REFRESH_TOKEN`. Testes `TestBeds24Edicao`. `SKILL.md`: inventário em toda rotina. Ordem `dono-2026-11-01-beds24-edicao`.
- **Como desfazer:** apagar a ordem e os comandos `inventario`/`editar`; a skill volta a só ler reservas.

## 01/11/2026 23:20 BRT: revisão independente das mudanças de 22:30 (19 agentes, 13 achados confirmados, todos corrigidos)
- `calendario_12m.comparar`: sábado órfão com estadia 1 (sexta esgotada, sábado livre, fora de feriado, ordem vigente) vira `info`. Antes o plano de 12 meses devolvia a estadia 2, e os dois lados se desfaziam a cada rotina.
- `calendario_12m.main`: o Beds24 é auditado desde hoje, porque o lado órfão muda de D0 a D3. O PriceLabs segue de hoje + 4.
- O lote leva `pricelabs_tambem` da Afrodite e o motivo do item. O motivo-base desatualizado ("chegada no sábado liberada") foi trocado. O console mostra o que vai também ao PriceLabs.
- Sábado de feriado com estadia 1 continua em `sabados_estadia_abaixo` mesmo com a sexta esgotada.
- `ordens.ordem_valida`:
  - ordem com `noites` só vale nessas noites;
  - ordem de acompanhamento não libera exceção.
- `validar_plano`:
  - só ordem com `libera` "sabado_aberto"/"sabado_aberto_orfao" abre o sábado;
  - a estadia 1 da ordem do órfão vale só na noite órfã e fora de feriado.
- `pace.coerencia`: o teto da Panorâmica II pela escada também usa `vendidas_base`. Antes ia a ~R$ 1.616-1.956 sem reserva nova.
- `vendidas_base` saiu da Panorâmica I e da King Spa 7 de 13-14/11, que estavam acima da reta. Com a base, a noite fraca iria direto ao p50 (King Spa 7 a R$ 1.272, -52%).
- O teste do cancelamento abaixo da base ficou estrito.
- Testes novos:
  - `test_revisao_0211_sabado_orfao_no_plano_12m_e_feriado`;
  - `test_revisao_0211_validador_ordens_do_sabado`;
  - `test_revisao_0211_panoramica_ii_com_vendidas_base`.
- 108 testes OK. Refutados 3: a ordem nova não abre estadia de feriado; o piso da reta segue a ocupação total (de propósito); a proteção da régua usa o `n` real.

## 01/11/2026 22:30 BRT: propostas de fins de semana e feriados aprovadas (dono: "Pode fazer")
- `calendario_12m.classificar_beds24`: o alvo do sábado deixa de ser sempre `noCheckInOrCheckOut`. `regra_h_beds24.sabados_excecao` (26/12 e 02/01: `none`) e `regra_h_beds24.orfas` (sábado esgotado com sexta livre → `noCheckIn`; sexta esgotada com sábado livre → `noCheckOut`, quarto a quarto; o lado esgotado reaberto volta a fechar). Lista nova `orfas_estadia` (noite órfã com estadia acima de 1, fora de feriado) para o PriceLabs por data; sábado órfão com estadia 1 não é falta; Afrodite sai com `pricelabs_tambem`. `auditar_beds24` lê também a sexta anterior ao primeiro dia; o lote leva o motivo do item.
- `validar_plano.validar_chegada_saida`: com `ordem_id` da ordem do sábado órfão, abrir o sábado exige `orfa` ("sexta" abre só a saída; "sábado" só a entrada).
- `ordens.vendidas_base_escada` e `pace.plano`: ordem com `vendidas_base` faz a escada da ordem de base do mercado partir do p50 e contar só as reservas depois da troca da régua (sem isso, a régua nova levaria a reta ao percentil da ocupação existente: Moinhos 14/11 a ~R$ 1.804 sem reserva nova).
- `ancora_mercado.substitui`: noite com `ordem_id` (régua do dono) só sai para busca com amostra do mesmo tamanho ou maior.
- Dados: âncora 13-14/11 e 27-28/11 (varredura de 01/11, 62-65 hotéis; o valor antigo fica em `antes`); 4 ordens novas (`dono-2026-11-02-sabado-orfao`, `-festas-sabado-aberto`, `-nov-fds-regua-lista`, `-aniv-sp-gatilho`); `quartos.json` `regra_h_beds24.orfas` e `sabados_excecao`.
- Testes: `test_beds24_sabado_orfao_e_festas`, `test_validador_sabado_orfao`, `test_escada_vendidas_base`, `test_ancora_noite_do_dono_nao_cai_para_amostra_menor`; `test_beds24_sabados_fechados_365` ajustado (26/12 e 02/01 abertos). 105 testes OK.

## 01/11/2026 18:00: escada de vendas no motor de pace (dono: "aumentando o valor gradualmente ... as reservas forem entrando")
- `pace.py`: `percentil_com_vendas` (percentil alvo sobe com a ocupação da noite até `p_topo` 90) e `piso_com_vendas` (reta do piso da ordem ao piso padrão); `par_pace.escada_vendas` (`quartos.json` → `parametros.pace.escada_vendas`, ligada).
- Ordem `alvo_por_data` com `escada_vendas` (base do mercado do Recanto): a noite não sai mais da ordem de uma vez; sobe pela reta, no máximo `pmax(D)` por passo, com teto no degrau; noite fraca desce direto à reta (cancelamento); noite que vende bem nunca desce. A coerência trava o teto no degrau quando outra regra sobe o piso numa noite da escada.
- `cadencia_permite(..., vendidas)`: venda nova desde o último passo libera outro passo para cima no mesmo dia (cancelamento, outro para baixo); o ledger guarda `vendidas`.
- SKILL.md (rotina leve): passo para cima na hora em toda noite com reserva nova. regras.md 6b.
- Testes: `test_escada_vendas_percentil_e_cadencia`, `test_escada_vendas_na_base_do_mercado`; os testes antigos do motor rodam com a escada desligada. 91 OK.
- Executado 18:00: 27 passos de subida (Moinhos 17 noites, Panorâmica I 10), 14 da Panorâmica II pela ordem do Recanto, 4 proteções de noite esgotada (Panorâmica I 05 e 07/11, King Spa 2 06 e 07/11). Revisão adversarial do código rodando.

## 01/11/2026 17:35: estadia e chegada/saída nos dois lados (PriceLabs e Beds24)
- SKILL.md (inventário do Beds24) e regras.md (Regra A no Beds24): o envio do PriceLabs sobrescreve a estadia mínima de todos os quartos e a chegada/saída da Afrodite no Beds24; toda mudança dessas vai também ao PriceLabs por data.
- Executado: 389 regras por data no PriceLabs (estadia 1 em 285 quarto-noites; chegada liberada em 104 sextas e sábados da Afrodite, saída fechada), conferidas na resposta da API; 367 itens regravados no Beds24 e conferidos.

## 01/11/2026 17:05: ordem do dono libera a Regra G por data
- `validar_plano.validar_balcony`: Balcony mais de 5% abaixo do alvo da Regra G vira aviso (não erro) quando uma ordem do dono que cobre a noite traz `regra_g` em `libera` (dono 01/11: "Pode baixar a Balcony de 08 e 09/11"). Acima da suíte com banheira segue erro. O motor já não mexe em noite com `preco_por_data`.
- `beds24.editar_lote`: conferência de numAvail pelo valor líquido (`num_avail_esperado`); `calendario_12m.classificar_beds24` com `semana_estadia_acima` (dom-qui fora de feriado pela estadia do calendário).
- Testes: `test_regra_g_balcony` (ordem que libera), `test_conferencia_num_avail_liquido`, `test_beds24_semana_estadia_pelo_calendario`. 90 OK.

## 01/11/2026 12:25: revisão de 365 dias (dono: "revise tudo para os próximos 365 dias")
- Regra H no Beds24: `quartos.json` → `parametros.regra_h_beds24` (troca do sábado: noCheckIn → none, noCheckInOrCheckOut → noCheckOut; estadia de sábado 2) substitui `regra_h_restricao` (21/10, sábado com chegada fechada).
- `calendario_12m.py`: `classificar_beds24` e `plano_beds24_sabados` (`--plano-beds24`, lote do `beds24.py editar-lote`); auditoria do Beds24 pelo `beds24.inventario` (estadia e override); ordens do dono (`piso_por_data`/`alvo_por_data`) e dia órfão saem como `info`, sem item; `--restricoes-pricelabs` e o padrão de chegada/saída do PriceLabs saíram.
- `validar_plano.py`: chegada fechada no sábado é erro (Regra H de 01/11); saída fechada no sábado é permitida.
- Executado: 179 quarto-sábados de 2027 com a chegada liberada no Beds24; `bloqueios_villa.json` vazio (05/11 reaberta).
- Testes: `test_beds24_regra_h_sabado_liberado_365`, `test_calendario_ordem_do_dono_e_dia_orfao_viram_informacao`; `test_validador_chegada_saida` com a regra nova. 88 OK.

## 01/11/2026 07:10: ordem `alvo_por_data` (dono: Recanto na base do mercado)
- **Por quê:** pedido do dono "Estamos saindo muitos dias sem reserva na Recanto. Vamos baixar o valor para a base do mercado para forçar as reservas".
- **O que mudou:**
  - `scripts/ordens.py`: `alvo_da_ordem()`; `piso_da_ordem` aceita também `alvo_por_data` (o piso da ordem substitui os pisos padrão).
  - `scripts/pace.py`: com a ordem, a noite fraca do quarto usa o percentil da ordem (p50), desce direto ao alvo (`passo_livre`) com piso = teto; noite que vende bem (`ocupacao_max` 70%, ou à frente com `frente_ocupacao` 50%) fica com o motor; coerência: a Panorâmica II também na base com a ordem e a regra "Panorâmica I não fica abaixo da Moinhos" roda antes da Panorâmica II.
  - `dados/ordens_dono.json`: ordem `dono-2026-11-01-recanto-base-mercado` (Q7, Double, Q2; 25 noites de novembro; pisos = limites de segurança).
  - Teste `test_ordem_alvo_por_data_base_do_mercado`; 84 OK.
  - Docs: `regras.md` (6b e 4d), `aprendizados.md` (01/11).
- **Revisão independente (07:40):** `pace.noite_fraca()` e `pace.sem_alvo()`: o piso e a base da ordem só valem na noite fraca (também para a Panorâmica II na coerência); teste de regressão (noite 5/7 a D1 não desce abaixo do piso do dono).
- **Resultado:** 64 noites gravadas (registro de 01/11 07:10) e 3 correções (registro de 01/11 07:40).
- **Como desfazer:** apagar a ordem em `ordens_dono.json` (o motor volta aos pisos do dono no plano seguinte) e regravar as noites (pedir ao Claude).

## 31/10/2026 08:40: ajustes do motor na primeira rotina das 07:53 com ele ligado
- **Por quê:** as buscas de concorrentes do dia vieram sem a mediana dos hotéis com hidro (a mediana geral ficou 9% a 34% abaixo) e, ao rodar o plano de novo com as regras gravadas às 05:29, a proteção repropunha baixar pisos de noites vendidas e "soltar" tetos que só diferiam pelo arredondamento; a Balcony de 04/11 virava um passo sem efeito.
- **O que mudou:**
  - `scripts/ancora_mercado.py`: `substitui()` — busca sem mediana com hidro medida não troca a medida enquanto ela tiver até `pace.idade_max_dias` (10) dias; medida nova sempre entra.
  - `scripts/pace.py`: `protecao_esgotada` só sobe o piso, lê piso/teto da regra vigente quando o calendário não traz e compara o teto com folga de 1% da base; `sem_efeito()` tira do plano e do ledger o item igual ao vigente.
  - `scripts/comum.py`: `vendidas_total` aceita `multi_unit_occupancy` (calendário da coleta).
  - Testes novos: âncora (medida x geral), proteção só sobe e regra vigente, `sem_efeito`, ocupação da coleta.
  - Docs: `regras.md` (âncora, proteção, item sem efeito), `aprendizados.md` (31/10).
- **Revisão independente (09:00, 3 revisores + verificação):** 3 falhas confirmadas e corrigidas: `pace.vigente()` (piso/teto vigentes da regra quando o calendário não traz, usado no passo de descida, na proteção e em `sem_efeito`; sem nenhum dos dois a proteção não grava); `coerencia` varre a Regra G nas 60 noites (com `bloqueios`) e aplica no feriado só o lado de cima, sem passar do piso de feriado; faixa sem item = a do validador (85,5% a 90% + 1% da base). `validar_plano.validar_balcony` avisa Balcony acima de 90% também no feriado. Relatório do motor gerado depois de `sem_efeito`. Teste novo `test_revisao_rotina_3110_coleta_resumida_e_regra_g_em_todas_as_noites`; 83 OK.
- **Resultado:** âncora sem mudança; 8 passos novos gravados (registro de 31/10 08:40) e 6 noites da Balcony na Regra G (registro de 31/10 09:10); conferência da gravação de 05:29 completa (123/123).
- **Como desfazer:** reverter o commit; a âncora volta a aceitar a busca mais nova mesmo sem hidro medida.

## 31/10/2026 01:00: motor de pace LIGADO (dono: "Pode ligar o motor de pace ... Vamos vender.")
- **O quê:**
  - `quartos.json`: `parametros.motor.modo` = "ligado", `regra_j_ativa` = false, `ordem` dono-2026-10-31-ligar-motor; `pace.protecao_percentil` 90.
  - `ordens_dono.json`: escada (26/10) e Regra J (27/10) com `ate` 30/10 (encerradas); ordens de 25/10 ("público ~R$ 450") e 26/10 ("R$ 300 no Genius 3") de `preco_por_data` para `piso_por_data` com `pisos_enviados` e `noites` (02-05/11 e 08/11; fds 06-07/11 da Moinhos e da Panorâmica I numa ordem separada); ordem nova dono-2026-10-31-ligar-motor.
  - `ordens.py`: `piso_da_ordem` (tipo piso_por_data; o menor se houver mais de uma).
  - `pace.py`: `piso_com_ordem` (o piso da ordem substitui os pisos padrão, nunca abaixo de `limite_seguranca`); `protecao_esgotada` (p90, nunca abaixo dos pisos PADRÃO, `piso_extra`/`teto_regra`); `regra_afrodite` (mais cara das outras +20%/+5%; faixa de fds R$ 1.600-1.800 públicos até 95 dias, no motor e na proteção); descida com teto vigente leva o teto junto; `ajustar_tetos` (teto livre = sem max_price; regra com teto ou validade vai para o plano `_apagar`, gravado antes, e o item herda min_stay); `ler_regras` e `--regras` (obrigatório fora da sombra); coerência com a Panorâmica II, sem puxar a Panorâmica I pela última unidade da Moinhos, sem item quando a regra já está cumprida, Balcony dentro da faixa da Regra G (85,5% a 90%); ledger só com itens de pace.
  - Testes novos: `test_protecao_esgotada_e_ajuste_de_tetos`, `test_piso_da_ordem_teto_vigente_e_ultima_unidade`, `test_coerencia_ultima_unidade_e_panoramica_2`, `test_protecao_ignora_piso_de_venda_e_respeita_afrodite` (78 OK).
  - Docs: `regras.md` (versão 31/10, precedência, Regra J encerrada, 4d "Ligado em 31/10", 6a), `estrategia.md` (motor ligado, D3 decidida), `SKILL.md` (escada e Regra J encerradas; passo 4d em modo ligado; rotina leve), `pendencias.json` (D3 resolvida; D1 com proposta de R$ 350 no Genius 3 de D0 a D3; D2 no Beds24; Balcony R$ 600 não aplicado: abaixo do limite de segurança e sem efeito com a Regra G).
- **Revisão independente antes de gravar** (workflow de 3 lentes + verificação, 11 agentes): 4 achados graves confirmados e corrigidos: `regra_afrodite` toda noite no motor; Panorâmica II com o próprio piso na coerência; subida com teto no alvo; ledger registrado na gravação. Junto: `efetivo()` (valor que o PriceLabs aplica em percentual inteiro) na coerência; Balcony escolhida em percentual inteiro dentro da faixa da Regra G; coerência cita a ordem por data que cobre a noite; `validar_plano.py` exige `abaixo_piso` em `libera` da ordem citada. Teste `test_revisao_3110_afrodite_toda_noite_q2_no_piso_e_libera` (79 OK).
- **Primeira gravação:** 31/10 05:26-05:29 BRT, 23 regras apagadas e 123 noites gravadas (registro de 31/10).
- **Por quê:** ordem do dono (D3). Os ajustes vieram da primeira rodada real: as noites de 02 a 08/11 estavam fora do motor e presas no piso = teto da escada; a proteção usava o piso de venda (Afrodite de 08/11 iria a R$ 937); a coerência criava item que baixava o piso vigente da Afrodite; a Balcony descia abaixo do que a Regra G permite.
- **Como desfazer:** `motor.modo` = "sombra" (o motor só relata) e `regra_j_ativa` = true; as ordens de 25 e 26/10 voltam a `preco_por_data` em `ordens_dono.json`; os preços gravados se desfazem pela tabela do registro de 31/10.

## 30/10/2026 19:30: reformulação da estratégia (v2.0), ordens do dono com validade, âncora de mercado e motor de pace em sombra
- **O quê (pedido do dono: "Melhore nossas estratégias ... maior valor de estadia porém ... os 2 hotéis lotados ... melhore nossa skill"):**
  - `dados/ordens_dono.json` (novo) e `scripts/ordens.py` (novo): ordens literais do dono com id, quartos, período, tipo (`preco_por_data`, `regra`, `manual`) e o que liberam. `validar_plano.py`: `excecao: "dono"` exige `ordem_id` vigente (ERRO sem ele); noite congelada por mudança manual dá ERRO. `escada_reservas.py`, `topo_mercado.py` e `ordem_recanto.py` passam o `ordem_id` da ordem que implementam.
  - `scripts/ancora_mercado.py` (novo) e `dados/ancora_mercado.json` (novo): percentis p25/p50/p75/p90/máx do preço público por noite dos hotéis com hidro (30 noites com busca própria em 30/10; `por_tipo` por mês para as demais).
  - `scripts/pace.py` (novo): curvas por tipo de noite, status, percentil-alvo por pousada, passo proporcional limitado por antecedência, pisos do dono como trava ("presa no piso"), "à frente nunca desce", "D0 nunca sobe", cadência com `dados/passos.json`, coerência (Panorâmica II, Afrodite, Balcony), modo sombra. Sombra de 30/10 em `pricelabs/pace-sombra/2026-10-30.md`.
  - `quartos.json` (versão 2026-10-30T23): `parametros.fator_publico` (Recanto 0,63; Villa 0,65), `parametros.pace`, `parametros.motor` (modo sombra, `regra_j_ativa`), `regra_j.fator_publico` atualizado, Queen 2 `fora_do_motor`, `afrodite_fds_horizonte_dias` 95.
  - `ordem_recanto.py`: teto de fim de semana da Afrodite só até hoje + 95 dias (`horizonte_teto_fds`; `faixa_afrodite(..., teto_ate)`); no PriceLabs, os 50 tetos de 2027 gravados às 11:41 BRT foram apagados e os pisos regravados às 19:22 BRT (sábados com `min_stay` 2).
  - `pace.py`: `novo` da linha do relatório usa o mesmo arredondamento do item (teto para baixo, piso para cima).
  - Docs: `estrategia.md` v2.0 (reescrita), `regras.md` (versão 30/10, precedência no topo, seção 4d, 6a), `SKILL.md` (arquivos, rotina leve, pedido do dono, passo 4d, relatório 3b, revisão semanal), `aprendizados.md`, `pendencias.json` (D1, D2, D3, Natal na Booking, Balcony R$ 600, Beds24 token).
  - Testes: `TestOrdensDono`, `TestAncoraMercado`, `TestPace`, horizonte da Afrodite em `test_afrodite_fim_de_semana_e_feriado`; 74 testes OK.
- **Por quê:** diagnóstico de 30 dias (ocupação 53% contra 34% do mercado, diária média 16% abaixo, 80% a 96% dos dias no piso, regras sobrepostas e dominadas pelos pisos; detalhes em `estrategia.md` seção 2 e `aprendizados.md` 30/10). Painel de 3 desenhos independentes com juízes; síntese = uma régua, uma curva, um passo, pisos como trava explícita.
- **Como desfazer:** `parametros.motor.modo` já é "sombra" (nada gravado pelo motor); para voltar o validador ao comportamento antigo, remova a checagem de `ordem_id` em `validar_plano.validar_data` (não recomendado: a trava "preço fixo só com ordem do dono" deixa de ser verificável). Tetos da Afrodite em 2027: `ordem_recanto.py plano` com `afrodite_fds_horizonte_dias` 366 regrava.

## 08/10/2026 10:20: padrão de qualidade de R$ 1.000 em sexta, sábado e feriado
- **O quê:**
  - `quartos.json`: `limites_seguranca.padrao_qualidade_diaria` = 1000 (só o dono muda) e lista `excecoes_mercado`.
  - `validar_plano.py`: ERRO quando o piso, preço ou teto de sexta, sábado ou feriado de suíte com banheira fica abaixo do padrão sem o campo `mercado` (texto com número, mínimo de 20 caracteres); aviso quando tem o campo ou a ordem do dono; ERRO se o padrão estiver ausente ou zerado; teto sozinho também passa pela checagem.
  - `percentual.py`: piso mínimo por data (sexta e sábado das suítes com banheira = padrão).
  - 26 testes (eram 20).
  - `regras.md`: bloco "Padrão de qualidade" com critérios de exceção de mercado, base ainda sem confirmação do dono, piso de fim de semana do PriceLabs, Regras F, G e I, seções 1, 4b, 5, 6 e 7. `SKILL.md`: passo 4, limites e relatório. `aprendizados.md` e `ferramentas.md`.
- **Por quê:** decisão do dono (08/10): "devem sempre ser a partir de 100 reais" (lido como R$ 1.000, único número plausível: R$ 100 fica abaixo de qualquer mínimo de quarto), "mas de olho no mercado" e "sempre trabalhe com percentuais". Três revisores independentes conferiram a mudança; os achados que procederam (teto sozinho, texto de mercado sem número, parâmetro editável pela Skill, `percentual.py` sem o piso, critérios de exceção vagos, feriado esgotado fora da varredura) foram corrigidos no mesmo dia.
- **Como desfazer:** o dono edita `limites_seguranca.padrao_qualidade_diaria` (a Skill não pode zerar: o validador barra) e a Skill volta os pisos das 16 datas ao mínimo do quarto.

## 08/10/2026 08:20: conferência da estadia mínima de sábados e feriados
- **O quê:** `SKILL.md` passo 4 passou a conferir a estadia mínima de sábados e feriados em todos os quartos. `aprendizados.md` ganhou 5 fatos: vitrine ÷ enviado, percentual de dia útil que sobe com as vendas, blocos semanais da Balcony, estadia mínima da Queen 7 e mercado de 08/10. `quartos.json` ganhou a nota de demanda de 08/10 (versão 2026-10-08T08).
- **Por quê:** a Queen (7) tinha sábados de 07/11 a 28/11 e os feriados de novembro com 1 noite sem regra por data; corrigido nesta rotina.
- **Como desfazer:** tirar a linha nova do passo 4.

## 07/10/2026 20:05: varredura de feriado depois de mudar a base
- **O quê:** `SKILL.md` passo 4: a varredura de feriado inclui as noites sem regra por data e roda de novo sempre que a base de um quarto mudar. `aprendizados.md`: 2 fatos novos (efeito da base no feriado e o envio extra das 17:01).
- **Por quê:** a base −15% da Queen (7) deixou 13–14/11 em R$ 1.838 (cerca de R$ 772 reais), abaixo do limite de segurança. O erro foi achado na conferência das 19:53 e corrigido.
- **Como desfazer:** tirar a frase nova do passo 4 (não recomendado).

## 07/10/2026 12:45: Regra G nova (Balcony 10% abaixo) e varredura de feriados
- **O quê:**
  - `regras.md`: Regra G reescrita (Balcony 10% abaixo da suíte com banheira mais barata e livre).
  - `quartos.json`: `parametros.regra_g_desconto` = 0.10.
  - `validar_plano.py`: erro se a Balcony ficar acima da suíte ou mais de 5% abaixo do alvo; teste novo, 20 OK.
  - `SKILL.md` passo 4: varrer as noites de feriado contra o limite de segurança.
- **Por quê:** decisão do dono (07/10, "diferença de 10% para a que não tem banheira") e 6 noites de feriado achadas abaixo do limite de segurança.
- **Como desfazer:** voltar a Regra G para "nunca abaixo da suíte com banheira mais barata e livre" e remover o parâmetro.

## 07/10/2026 12:30: estratégia por pousada e por suíte, pela demanda
- **O quê:**
  - `regras.md` seção 4b: classificação alta/média/baixa e o que fazer em cada nível.
  - `quartos.json`: campo `demanda` por quarto; base da Queen 7 em 1173 e da Queen (2) em 1870.
  - `SKILL.md` passo 4: classificar a demanda antes de aplicar as regras.
  - `percentual.py`: ignora o percentual antigo da data e aceita `escala` (mudança de base).
- **Por quê:** pedido do dono em 07/10, 11:46.
- **Como desfazer:** base da Queen 7 em 1380 e da Queen (2) em 1700; remover a seção 4b e o campo `demanda`.

## 07/10/2026 08:20: piso do feriado de 12/10 em R$ 800 para todos os quartos
- **O quê:** `quartos.json`: N. S. Aparecida com `piso_real` 800 (era 1000), sem piso por quarto. `percentual.py`: no feriado, o piso é o alvo. O teste do piso de feriado ficou independente do valor.
- **Por quê:** 24 h sem venda de feriado, a 2 dias, com 19 de 31 unidades livres na sexta. Recanto 13% acima da mediana com hidro da Booking (R$ 2.710 contra R$ 2.400 em 2 noites). A regra manda ficar de 10% a 25% abaixo. O limite de segurança de R$ 800 reais foi respeitado.
- **Como desfazer:** `piso_real` 1000 e as datas de 09 e 10/10 do Recanto de volta para os pisos de R$ 2.390, R$ 2.950 e R$ 3.190.

## 07/10/2026 08:15: preço por data sempre em percentual
- **O quê:**
  - `regras.md`: nova forma de gravar o preço (percentual com piso; fixo só com ordem do dono) e Regras I, F e C reescritas para percentual.
  - `validar_plano.py`: barra preço fixo sem `excecao: "dono"`. Com percentual, as travas (segurança, Regra I, feriado, Regra G) olham o piso (`min_price`). Aceita `max_price`.
  - `ler_recalculo.py`: no percentual, confere se o preço ficou dentro de piso e teto; avisa Regra G.
  - Script novo `percentual.py`: percentual por bloco de suavização.
  - Testes: 20, todos OK.
  - `SKILL.md` (passo 4) e `ferramentas.md` atualizados.
- **Por quê:** pedido do dono em 07/10, para o PriceLabs flutuar os preços: "Faça assim sempre".
- **Como medimos o PriceLabs:** o percentual entra depois dos ajustes de ocupação e antes da suavização. A suavização tira a média do bloco (domingo a quinta e sexta e sábado; Balcony, a semana inteira) e pula datas esgotadas. O `min_price` da data substitui o piso de fim de semana.
- **Como desfazer:** reverter o commit. Os preços no PriceLabs têm um "como desfazer" no registro de 07/10.

## 06/10/2026 19:58: envio aos canais depois do recálculo
- **O quê:** `SKILL.md` (passo 7) passa a mandar conferir o `last_date_pushed` depois de gravar e a pedir o "Sync Now" ao dono quando a mudança vier depois do envio diário e mexer em D0 a D3 ou for um corte grande. `ferramentas.md` e `aprendizados.md` corrigidos: o envio extra perto de 1 h depois do recálculo não é garantido.
- **Por quê:** as mudanças da Villa das 16:10 não tinham sido enviadas às 19:56 (último envio às 08:49), e a Booking mostrava os preços antigos.
- **Como desfazer:** remover a linha nova do passo 7 do `SKILL.md`.

## 06/10/2026 16:20: Villa agressiva e piso de feriado por quarto
- **O quê:**
  - `quartos.json`: mínimos da Villa em 850, 765 e 765.
  - Feriado de 12/10 com `piso_real_por_quarto` (Villa a R$ 800).
  - `validar_plano.py` passa a ler o piso por quarto, com teste novo (15 testes OK).
- **Por quê:** pedido do dono de estratégia agressiva para a Villa em 3 semanas.
- **Como desfazer:** voltar os mínimos para 1000, 900 e 900 no PriceLabs e no `quartos.json`, e remover `piso_real_por_quarto`.

## 06/10/2026 14:05: esclarecimento da Regra F
- **O quê:** a saída da escada (50% vendido) não vale para preços definidos por decisão do dono. Nesses preços, a Skill segura até 70% de ocupação e depois sobe no máximo 10% por rodada.
- **Por quê:** a Double em 16, 17 e 18/10 chegou a 50% horas depois do corte pedido pelo dono para lotar. Voltar ao algoritmo levaria a Double de R$ 1.400 para cerca de R$ 2.600 e desfaria a decisão dele.
- **Como desfazer:** remover o item novo da Regra F em `regras.md`.

## 06/10/2026: v1, criação
- **O quê:** a Skill nasceu a partir do registro de 25/09 a 06/10 e desta conversa. As regras foram consolidadas em `regras.md`; os dados de máquina, em `dados/quartos.json`. Também foram criados os scripts (ocupação, validação e conferência do recálculo) e o workflow de coleta. A ampliação de `.claude/settings.json` (liberar gravação no PriceLabs, Booking, git e scripts) foi bloqueada pela proteção da sessão: fica para o dono fazer. A rotina `trig_01BMLPUb6e9LDw1Xx1oYy3iT` passou a chamar a Skill.
- **Decisões do dono:** autonomia total, aprendizado automático e rotinas nesta conversa.
- **Limites de segurança:** preço nunca abaixo de 70% do mínimo de referência; base e mínimo com no máximo ±15% por semana; feriado nunca abaixo de R$ 800 de valor real.
- **Como desfazer:** reverter o commit da criação. A rotina volta ao texto antigo, salvo em `historico-da-skill.md` (seção "Texto antigo da rotina").

### Texto antigo da rotina (até 06/10)
Rotina "Agenda PriceLabs (5x ao dia)", `trig_01BMLPUb6e9LDw1Xx1oYy3iT`, cron `CRON_TZ=America/Sao_Paulo 53 7,10,13,16,19 * * *`. Início do texto antigo, para restaurar se preciso:

```text
Hora da ANÁLISE E AGENDA DIÁRIA do PriceLabs (rotina "Agenda diária PriceLabs", pedida pelo usuário). Responda em português do Brasil, cordial e direta, como gestora de receita e growth hacker da Pousada Recanto dos Moinhos e da Villa Dolce Amore.

## Regra de ouro: só leitura
- Use só ferramentas de LEITURA do conector PriceLabs (get_*). Não chame update_*, delete_*, accept_nudge, refresh_listing_pricing, map/unmap_listings, set_neighborhood_data_source nem update_customizations.
- Não faça commit nem push nesta análise.
- Só aplique uma mudança se o usuário responder aprovando aquele item (ex.: "aprovo 1 e 3"). Aí aplique só o aprovado, registre em pricelabs/registro-de-mudancas.md (antes, depois e como desfazer), faça commit e push na branch claude/pricelabs-hotel-occupancy-ku6zn5.
- Economize tokens: poucas chamadas, sem reler arquivos grandes.
- Se as ferramentas do PriceLabs não estiverem disponíveis (procure com ToolSearch "PriceLabs"), diga isso em uma linha e peça para reconectar o conector em claude.ai. Não invente números.

(Seguiam: tabela dos 7 quartos, metas, regras de negócio, passos 1 a 6 e o formato da resposta em 6 itens; o formato foi mantido no SKILL.md.)
```

## 09/10/2026, 14:20 — Lista de reservas atrasa
- **Motivo:** a Queen 7 em 11/10 vendeu por R$ 949 às 21:01 de 08/10 e a lista de reservas só mostrou a venda às 10:59 de 09/10; três coletas seguidas diziam "sem reservas novas".
- **Mudança:** `SKILL.md` (rotina leve e passo 2: `desde` = 2 dias antes de hoje, comparar por ID e pelo calendário), `ferramentas.md` e `aprendizados.md`.

## 10/10/2026, 08:00 — Regras por data com validade (`lead_time_expiry`)
- **Motivo:** auditoria independente (3 revisores) achou que a regra "Véspera de feriado" de 11/10 e 19/11 (validade de 3 dias) vencia a 3 dias da noite e carregava para o PriceLabs a validade junto com qualquer piso gravado em cima. A correção das 08:02 de 09/10 (Queen 7) e a da VK7 das 16:57 nunca valeram; a conferência passou porque o preço de noite esgotada parecia certo.
- **Mudança:** `ler_recalculo.py` marca ❌ "regra por data INATIVA" quando `dso_flag` não é 1 ou o `min_price` recalculado difere do gravado (teste novo `TestRecalculo`, 27 testes ok; reproduz o caso da VK7). `SKILL.md` (passos 6 e 7), `regras.md` (seção 4, feriados) e `aprendizados.md`. Dados: 11/10 e 19/11 recriadas sem validade nos 7 quartos; pisos de segurança em Finados (Queen 7, VK2, Queen 2) e Consciência Negra (Queen 7, VK2).

## 13/10/2026, 13:10 — Calendário velho, VK7 em demanda alta, Regra I e Regra G esclarecidas
- **Motivo:** a coleta das 07:53 usou calendários de 19 a 22 h para Double, Queen 2, VK7 e Balcony (eles só recalculam no envio da tarde). A VK7 estava com 53% em 7 dias e na verdade 74%; a Balcony tinha 3 de 6 vendidas em 16 e 17/10 e estava esgotada. A Regra I da VK7 (R$ 700 em 13 a 15/10) foi gravada com esse calendário e desfeita 3 horas depois. Uma auditoria independente (2 revisores) aprovou o plano corrigido com ajustes, todos incorporados.
- **Mudança:**
  - `scripts/mesclar_recalculo.py` novo (lista os quartos com recálculo velho e junta o recálculo novo no arquivo da coleta) e teste `TestMesclar` (28 testes ok); `SKILL.md` passo 2 e `ferramentas.md`.
  - `regras.md`: Regra I (data com mais de 70% vendida não é cortada e sobe 10% por rodada pelo piso, sem apagar o percentual; em demanda alta só a última unidade), Regra G (Balcony esgotada com piso e teto; referência VK7 quando a VK2 esgota; alvo não vai abaixo de R$ 765) e perfil da Villa (4b).
  - `quartos.json` (versão 2026-10-13T13): VK7 de média para **alta** (7d 73,5%, 15d 51,4%, 30d 44,8%; margem de 1,4 ponto no 15d).
- **Como desfazer:** voltar `demanda` da VK7 para "media" e apagar os bullets novos de `regras.md`.

## 13/10/2026, 17:10 — Rotina leve recalcula os quartos com calendário velho
- **Motivo:** a coleta das 16:53 saiu idêntica à das 13:53 e o recálculo manual mostrou 8 noites vendidas e 1 cancelamento na Queen 7 (e vendas na Double e na Balcony). Uma rodada leve "sem mudança" era só calendário parado.
- **Mudança:** `SKILL.md` (rotina leve): rodar `mesclar_recalculo.py --velhos --horas 2`, recalcular os quartos listados com unidade livre de D0 a D14 e mesclar antes de decidir. `aprendizados.md` e `quartos.json` (nota de demanda).
- **Como desfazer:** apagar o bullet novo da rotina leve no `SKILL.md`.

## 13/10/2026, 22:10 — `mesclar_recalculo.py` e a Afrodite
- **Motivo:** o merge marcava a Afrodite (unidade única, `mu_occupancy` "-1" no recálculo) como 0% vendida e tirava a Afrodite do total do hotel.
- **Mudança:** no merge, unidade única passa a contar como vendida quando `num_bookings` é maior que 0; teste novo em `TestMesclar` (28 testes ok).
- **Como desfazer:** voltar `mesclar_recalculo.py` ao commit a3d14b7.

## 14/10/2026, 02:20 — Faixas de preço de mercado, sazonalidade 2026-2027 e flutuação percentual (pedido do dono, 13/10)
- **Motivo:** o dono pediu para qualificar os preços em cinco faixas (muito baixo a muito alto), prever a sazonalidade de cada época, feriado e dia, flutuar em percentual para ficar dentro das metas e usar a IA para pesquisar a concorrência inteira.
- **Mudança:**
  - `dados/sazonalidade.json` (novo): 77 períodos de 14/10/2026 a 31/12/2027 com nível, faixa alvo, estadia e antecedência, 55 feriados e eventos, regras gerais e mercado mês a mês; `scripts/sazonalidade.py` (consulta e validação). Pesquisa pelo workflow `sazonalidade-campos` (5 agentes: feriados, eventos, estações, PriceLabs, síntese).
  - `dados/mercado_faixas.json` (novo): cortes dos quintis por data e por conjunto (geral, pares do Recanto, pares da Villa), da varredura `varredura-concorrencia` (16 de 38 agentes; o resto fica para a retomada).
  - `scripts/faixas_de_preco.py`: `mercado` (calibra os cortes) e `quartos` (classifica cada noite dos 7 quartos e sugere o passo percentual pela regra de flutuação; respeita Queen 2 sem desconto e o mínimo do quarto). 35 testes ok.
  - `quartos.json`: 12 feriados de 2027. `regras.md` 4c, `mercado.md`, `SKILL.md` (passo 4 e revisão semanal), `.claude/workflows/varredura-concorrencia.js` e `sazonalidade-campos.js`.
- **Como desfazer:** apagar a seção 4c de `regras.md` e os dois arquivos novos em `dados/`; a rotina volta a decidir só pelas Regras A a I.

## 14/10/2026, 08:30 — Consolidação (pedido do dono: "consolide tudo que sabemos e aprendemos e ajuste a skill")
- **Motivo:** três revisores da estratégia e cinco auditores da skill (91 achados, só leitura) apontaram contradições, trechos vencidos, aprendizados fora do código e lacunas de procedimento.
- **Mudança (texto):** `regras.md` reescrito nos pontos: saída da escada zera o percentual e não apaga; gatilho de subida único (meta + 10 pontos por janela; os 67% e 70% caem como gatilho de subida); um passo por noite por dia; Regra I com valores derivados e Balcony R$ 630; 4b com critério numérico e histerese de duas rotinas completas; 4b como complemento da 4c; Regra A não reduz estadia de feriado sozinha; Regra G com piso e teto em D0 a D7 e mínimo da Balcony a R$ 690 (a gravar); Regra H com dia órfão; feriados em tabela atemporal de pisos; §5 vira "mediana só para exceção e relatório"; §6 dividida em permanentes e por data (vencidas apagadas); §7 e pendências em `dados/pendencias.json` (novo, lista única). `estrategia.md` 1.2 alinhada; `SKILL.md` com orçamento de recálculo, lista não importada antes das 11:00, varredura em duas rodadas, limites e pendências só por referência; `mercado.md` e `ferramentas.md` sem datas vencidas; `aprendizados.md` com 18 princípios consolidados e a leitura correta do caso VK2 13/10.
- **Mudança (dados):** `quartos.json` Recanto `fator_vitrine` 0,59 (fds 0,61), notas de piso em Finados e Consciência Negra, Natal e Réveillon como exceção da regra de fim de semana, `estadia_minima` 3 em Finados; `sazonalidade.json` `regras_gerais` → `notas_de_pesquisa`, Villa 8,1.
- **Mudança (código, 40 testes ok):** `validar_plano.py` exige calendário mesclado para a Regra I e barra noite esgotada, data acima de 70% (fora de D0), demanda alta com mais de uma livre, estadia abaixo da exigida em feriado e sábado, duplicatas, Queen 2 sem preço anterior, teto da Balcony acima da suíte, calendário velho (`--horas`, `--aceitar-velho`) e plano de outro dia (`--hoje`); avisa passo acima de 15%, Balcony esgotada sem teto e exceção de mercado vencida. `faixas_de_preco.py` recebe a classe de demanda, ignora cortes com mais de 14 dias para descer, usa a ocupação da pousada em quartos de 1 e 2 unidades, calcula o preço alvo (topo/base) e usa hoje em BRT. `mesclar_recalculo.py` falha quando o recálculo vem vazio e grava `last_refreshed_at`. `ler_recalculo.py` marca dia órfão e confere itens "apagar". `comum.hoje_brt`/`ler_instante`. Workflow `varredura-concorrencia` com `args.rodada`/`conjuntos`.
- **Como desfazer:** `git revert` dos commits de 14/10 da consolidação; os dados de `pendencias.json` voltam para `regras.md` §7.


## 14/10/2026, 11:40 — Primeira rotina completa com a flutuação 4c; mínimo da Balcony R$ 690; classes de demanda
- **Mudança (dados):** `quartos.json` Balcony `min` 765 → **690** (decisão de 14/10, Regra G; `referencia_semanal` segue 765 até a revisão de 19/10 para o ±15% ser medido contra o começo da semana); VK7 `demanda` "alta" confirmada na rotina completa (candidata desde 13/10); notas de classe em Double (alta), Queen 7 (média), VK2 (candidata a alta) e Balcony (baixa). `pendencias.json`: 6 itens da Skill fechados (balcony-min-690, refazer-13-14-11, natal-reveillon-pisos, q7-dias-uteis-25-29-10, recanto-23-24-10, recanto-06-07-11) e 3 abertos (vk2-candidata-alta, push-q7-afrodite-vk2-1410, balcony-24-26-12-min-stay).
- **Como a rotina rodou (para repetir):** 1 recálculo por quarto com `parse_reasons_json: true` serviu para medir e detalhar; `faixas_de_preco.py quartos --dias 60` deu os passos; os cortes passaram por `percentual.py` com o **bloco inteiro** nos alvos (datas do bloco sem alvo entram com o preço atual, porque o cálculo assume 0% nelas); subidas só pelo piso; Balcony com piso e teto por data; nas datas em que a Balcony e a suíte entram juntas no plano, o piso da suíte é o próprio alvo (o validador compara piso com piso). Plano de 270 itens montado por script na pasta de rascunho (`montar_plano_1410.py`, base para `faixas --alvos` / `percentual --plano`).
- **Aprendizados novos:** janela móvel de 24 h do recálculo; envio das 09:52 não garantido; remanejamento no Beds24 no calendário; vitrine do Recanto 0,63 em dia útil (`aprendizados.md`).
- **Como desfazer:** `update_listing_data` Balcony `min` 765; `git revert` do commit da rotina de 14/10.

## 14/10/2026, 16:10 — Metas de faturamento por temporada e por feriado (pedido do dono)
- **Mudança (dados):** `dados/metas_faturamento.json` (novo): metas por mês de out/2026 a abr/2027, por temporada (alta dez–jan; baixa nov, fev e mar) e por 8 feriados, em três cenários (piso, base, meta), com a calibração (set/2026 R$ 324.612; índice de RevPAR contra o mercado 1,48 Recanto / 1,25 Villa) e a fonte. Documento para o dono em `pricelabs/metas-de-faturamento-2026-2027.md`.
- **Mudança (texto):** `estrategia.md` 1.3 (faturamento como métrica de resultado; ocupação segue como métrica de ritmo); `SKILL.md` (revisão semanal compara livro × meta; dia 1 fecha o mês e recalibra; item 8 do relatório); `regras.md` 6a (decisão de 14/10).
- **Achado importante:** o PriceLabs só tem dados dos nossos anúncios desde 27/08/2026 (nada antes); o histórico de 2025 fica só no Beds24 e na Booking. A previsão usa o mercado do ano passado (vizinhanças) × nosso índice medido em set/out.
- **Como desfazer:** apagar `metas_faturamento.json` e reverter o commit.

## 14/10/2026, 17:30 — Metas de faturamento, versão 2 (3 revisores de IA: 25 achados, 6 erros corrigidos)
- **Mudança (código):** `scripts/metas_faturamento.py` (novo): gera `dados/metas_faturamento.json` e `pricelabs/metas-de-faturamento-2026-2027.md` a partir de insumos declarados (mercado do ano passado, set/2026 realizado, livro por mês de estadia, vendido por feriado). Correções dos revisores: índice numa base só (mesmo mês do mesmo ano: set 1,48/1,25; 1 a 14/10 1,25), livro por mês de estadia do Report Builder (nov R$ 97.762, não R$ 142.741), Páscoa pelo efeito líquido da tabela de feriados, outubro = livro + última hora declarada, feriados = vendido + (alvo − vendido) × diária ≥ piso da skill, teto de 95% no Recanto, temporadas alinhadas à sazonalidade (alta = festas 18/12 a 2/1), regra de feriado a 7 dias igual à da skill (50%, decisão do dono, Réveillon fora).
- **Mudança (dados):** `quartos.json` Natal 24 a 26/12 (2 noites) e Réveillon 29/12 a 2/1 (3 noites), alinhados à sazonalidade; Aniversário de SP e Tiradentes com piso R$ 800 reais (feriados fracos; regra permite). Atenção: as noites 26/12, 29/12 e 2/1 passam a exigir piso de feriado nas próximas rotinas (hoje os preços naturais já estão acima).
- **Como desfazer:** reverter o commit; os feriados voltam às janelas anteriores.

## 14/10/2026, 18:30 — Metas do dono por pousada e modo por faturamento
- **Decisão do dono (14/10):** baixa temporada Villa R$ 150 mil e Recanto R$ 220 mil; alta temporada Villa ≥ R$ 300 mil e Recanto ≥ R$ 350 mil (lidas como faturamento mensal por pousada; alta = dezembro e inverno). Pedido: ajustar a estratégia para mínimo, realista e máximo.
- **Mudança (código, 41 testes ok):** `faixas_de_preco.demanda_efetiva` (o modo por faturamento da pousada sobrepõe a classe do quarto: volume = baixa, preco = alta); `metas_faturamento.py` ganha `DONO`, `por_pousada()` (mínimo do dono, realista, máximo, hoje) e a seção 6 do documento.
- **Mudança (dados e texto):** `quartos.json` → `modo` (Recanto e Villa em "padrão"); `metas_faturamento.json` com `metas_dono` e `por_pousada`; `regras.md` 4c (modo por faturamento) e 6a; `estrategia.md` 1 e 2; `SKILL.md` revisão semanal grava o modo.
- **Como desfazer:** `modo` em "padrão" nas duas pousadas e reverter o commit.

## 14/10/2026, 17:30 — Piso e teto por data em percentual da base (regra do dono)
- **Decisão do dono (14/10):** "Trabalhe sempre com percentuais nunca com valores absolutos no pricelabs."
- **Medição:** `percent_base` é variação sobre a base do anúncio (King Spa 2: −39 → R$ 775; 61 → R$ 2.045). A base de conhecimento do PriceLabs dizia "fração da base" e errou; o piloto errado da Queen 7 15/10 foi corrigido em 34 minutos, antes de qualquer envio.
- **Mudança (código, 45 testes ok):** `validar_plano.py` (piso_pct, teto_pct, em_reais, teto_efetivo; payload sem "fixed"; travas com o valor efetivo do percentual); `pisos_percentual.py` novo (gerar e conferir a conversão das regras antigas; corrigido o caso do piso 0%); `ler_recalculo.py` com tolerância de 1,5% no piso.
- **Mudança (PriceLabs):** 332 de 343 regras por data dos 7 quartos convertidas (410 campos), conferidas antes × depois e por um verificador independente por quarto.
- **Mudança (texto):** `regras.md` (forma de gravar e 6a), `SKILL.md` passo 6, `estrategia.md`, `ferramentas.md`, `aprendizados.md`.
- **Como desfazer:** reverter os commits; as regras no PriceLabs voltam a reais com `pisos_percentual.py` invertido (o estado de antes dos 7 quartos está em `pricelabs/snapshot-regras-por-data-2026-10-14.json`).

## 14/10/2026, 18:00 — Janeiro é alta temporada (dono)
- **Decisão do dono:** "Sim janeiro é alta."
- **Mudança:** `metas_faturamento.py` (`DONO.meses_alta` com 2027-01; temporadas: alta = dezembro e janeiro, festas como linha de detalhe, baixa = novembro, fevereiro e março; leitura de janeiro calculada na seção 6), `metas_faturamento.json` e o documento regenerados; `regras.md` 6a.
- **Sem mudança:** `sazonalidade.json` (nível de demanda por noite) e travas.
- **Como desfazer:** tirar 2027-01 de `meses_alta` e regenerar.

## 14/10/2026, 18:20 — Metas mantidas e trava de lotação (dono)
- **Decisão do dono:** "Sim . Esse é o objetivo . Vamos trabalhar para isso . Porém devemos sempre ficar de olho na lotação ."
- **Mudança (texto):** `regras.md` 4c (trava de lotação) e 6a; `estrategia.md`; `SKILL.md` (revisão semanal e rotina completa); documento de metas (seção 6) regenerado.
- **Como desfazer:** apagar o item "Trava de lotação" de `regras.md` 4c.

## 14/10/2026, 20:00 — Piso de dia de semana das suítes com banheira: R$ 500 no preço final (dono)
- **Decisão do dono:** "Vamos ajustar os valores das suítes com banheira para dia de semana, no mínimo de R$500. Preço final nas plataformas. Ajuste isso percentualmente para podermos termos a flutuação de preço natural do Price Labs."
- **Mudança (código, 46 testes):** `validar_plano.py` (`piso_semana_enviado`, `piso_vitrine_semana`: ERRO de domingo a quinta fora de feriado nas suítes com banheira abaixo de R$ 500 ÷ fator de vitrine; vale para a Regra I); testes da Regra I passam a usar a Balcony.
- **Mudança (dados):** `limites_seguranca.piso_vitrine_semana_suites` 500 (só o dono muda); `parametros.fator_vitrine_semana` Recanto 0,63 e Villa 0,53 (medição); mínimo do anúncio VK7 944 e King Spa 2 879.
- **Mudança (texto):** `regras.md` 4 (regra nova), Regra I e 6a.
- **Como desfazer:** zerar `piso_vitrine_semana_suites` só com ordem do dono; as regras por data voltam pelo snapshot da rodada.

## 14/10/2026, 20:45 — Piso de fim de semana das suítes com banheira: R$ 850 no preço final (dono)
- **Decisão do dono:** "Para o fim de semana a diária. Mínima pra sweet, com banheira, deve ser na faixa de R$ 850,00".
- **Mudança (código, 46 testes):** `validar_plano.piso_vitrine_semana(fds=True)` em sexta e sábado fora de feriado; testes do padrão de qualidade atualizados.
- **Mudança (dados):** `limites_seguranca.piso_vitrine_fds_suites` 850; `parametros.fator_vitrine_fds` Recanto 0,61 e Villa 0,66; pendência do padrão de qualidade fechada.
- **Como desfazer:** só com ordem do dono; as regras por data têm o valor de antes no registro.

## 14/10/2026, 21:10 — Correções só em percentual (dono)
- **Decisão do dono:** "Lembre-se tem ser correções percentuais".
- **Mudança (PriceLabs):** mínimo do anúncio da VK7 (944 → 850) e da King Spa 2 (879 → 765) voltou ao valor de antes; o piso de R$ 500 no preço final das noites de domingo a quinta sem regra por data foi para 168 pisos por data em percentual (VK7 90, King Spa 2 78) até 30/04/2027.
- **Mudança (código):** `validar_plano.validar_anuncio` dá ERRO para mudar base, mínimo ou máximo do anúncio sem `excecao: "dono"`; teste atualizado; `regras.md` (forma de gravar, piso de semana, 6a) e documento de metas (modo preço sobe pisos por data, não a base).
- **Como desfazer:** só com ordem do dono.

## 19/10/2026, 11:30 — Revisão semanal
- **Modo por faturamento:** Recanto e Villa seguem em **padrão**. Outubro no dia 19 (ritmo esperado 70%): Recanto R$ 139 mil entre o realista (R$ 99 mil) e a meta do dono (R$ 154 mil); Villa R$ 102 mil entre R$ 92 mil e R$ 105 mil. Trava de lotação: Recanto na meta só em 30 dias (35%), Villa em nenhuma das três janelas.
- **Fatores de valor real:** `fator_real` não mudou (Recanto 0,42, Villa 0,39). Proxy desta semana (valor real por diária ÷ preço do calendário, reservas de 12 a 19/10): Booking Recanto mediana 0,67 (p25 0,56), Airbnb Recanto 0,31; Booking Villa mediana 0,82, Airbnb Villa 0,32. O piso fica pelo pior caso (Airbnb). A proposta de subir o Recanto a 0,45 não foi aceita.
- **Fator de vitrine da Villa:** não medido nesta revisão (sem busca de dia de semana para VK7 e King Spa 2); fica para a semana de 26/10.
- **Pendência encerrada:** base da Double e da VK7 +5%: por ordem do dono de 14/10, base só muda com ordem expressa dele.
- **Varredura de concorrência (rodada 2):** não rodada nesta sessão (a Skill manda rodá-la em sessão à parte).

## 19/10/2026, 12:00 — Livro do mês com as reservas sem valor (dono)
- **Decisão do dono:** "Sim" (à pergunta: passar a reportar como número principal a leitura com as reservas sem `rental_revenue` incluídas pelo `total_cost`).
- **Mudança (texto e dados):** `regras.md` 4c ("Como medir o livro") e 6a; `metas_faturamento.json` → `faturamento`; `quartos.json` → `modo_decisao` refeito com o número principal (Recanto R$ 152 mil, Villa R$ 117 mil em outubro; modo segue padrão nas duas, a Villa pela trava de lotação); pendência `faturamento-script` atualizada.
- **Como desfazer:** voltar o item "Como medir o livro" para só `rental_revenue`.

## 19/10/2026, 14:30 — Leitura direta do Beds24 (dono)
- **Pedido do dono:** verificar de onde vêm os valores das reservas e ler o Beds24 direto pela API, com o consolidado executivo do Beds24 de 19/10 como referência.
- **Mudança (código, 48 testes):** `scripts/beds24.py` (API V2, só leitura, sem dados de hóspedes; `teste`, `reservas`, `janelas`) e 2 testes.
- **Mudança (texto):** `regras.md` 4c (noites por `no_of_days`; Beds24 como fonte preferida do faturamento e da ocupação real); `ferramentas.md`; `pricelabs/beds24-acesso-direto.md`; pendências `beds24-token` (dono) e `beds24-integrar` (Skill).
- **Correção:** livro do mês recalculado com `no_of_days` (outubro R$ 257 mil, não R$ 269 mil); modo segue padrão nas duas pousadas.
- **Como desfazer:** apagar `scripts/beds24.py` e o item da fonte preferida em `regras.md`.

## 19/10/2026, 17:00 — Beds24 como fonte das reservas, da ocupação real e do faturamento (dono)
- **Decisão do dono:** "Faça tudo que precisar para sermos o mais precisos possíveis e atingirmos nossos objetivos."
- **Mudança (código, 50 testes):** `beds24.py` ganhou `livro`, `movimento` e `comparar` (overbooking, bloqueio sem reserva e venda que o PriceLabs não viu); `roomQty` e `lineTotal` conferidos no apiV2.yaml.
- **Mudança (texto):** `SKILL.md` (rotina leve pelo `movimento`; Meça com `janelas` e `comparar`; faturamento pelo `livro`); `regras.md` 6a (ocupação real = Confirmado + Novo); pendências novas do dono (overbooking da King Spa 2 em 24/10, repasse do Airbnb, bloqueio da Balcony em 24/10) e atualização do bloqueio da Villa em 5–7/11.
- **Como desfazer:** voltar os três trechos do `SKILL.md` para o PriceLabs.

## 19/10/2026, 17:05 UTC (14:05 BRT) — Referência hidro+vista a até 3 km do Capivari (dono)
- **Pedido do dono:** "vamos tentar nos aproximar mais dos Hotéis que tem Banheira de Hidromassagem e Vista para as Montanhas na Booking . e estão as menos de 3 km do Centro do Capivari . Faça essa busca para criar o plano de ajuste de preços."
- **Mudança (texto):** `regras.md` seção 5 (régua nova: mediana da classe A, -15% no máximo por rodada pelo teto, +10% pelo piso, travas) e 6a; `mercado.md` (12 hotéis classe A, medianas, como refazer); `SKILL.md` (passo Decida e revisão de segunda); `ferramentas.md`.
- **Mudança (dados e código, 52 testes):** `dados/concorrentes_hidro_vista.json`; `scripts/concorrencia_hidro_vista.py` (plano automático); `validar_plano.py` barra teto abaixo do preço atual na Queen (2) e teto abaixo do piso vigente da data; `ler_recalculo.py` confere item só de piso ou só de teto (antes passava como "—"); a coleta passa a trazer `min_price` e `max_price` do dia; `test_scripts.py` com o `unittest.main()` no fim (8 testes não rodavam com `python3 test_scripts.py`).
- **Como desfazer:** voltar a seção 5 de `regras.md` ao texto anterior e apagar o script e o arquivo de dados.

## 19/10/2026, 18:05 UTC (15:05 BRT) — Referência pelo quarto com hidro (dono: "aplique os filtros dentro da Booking")
- **Mudança (texto):** `regras.md` seção 5: o alvo é a mediana do quarto com hidro, medida pela escada de preço mínimo; período sem escada não gera corte. `mercado.md`: o método da escada, os quartos com hidro de cada hotel e as medianas novas.
- **Mudança (dados):** `dados/concorrentes_hidro_vista.json` com `mediana_a` do quarto com hidro, `mediana_mais_barato`, `quartos_hidro` e `metodo_preco`; o período de 21/10, sem escada, saiu.
- **Como desfazer:** voltar `mediana_a` ao quarto mais barato (não recomendado).

## 20/10/2026, 10:45 UTC — Pisos para o hóspede Genius 3 (dono: "Serve para todo o piso")
- **Mudança (dados):** `quartos.json` → `fator_vitrine_semana` Recanto 0,63 → 0,41; `fator_vitrine_fds` Recanto 0,61 → 0,425 e Villa 0,66 → 0,575 (PDFs do dono de 20/10).
- **Mudança (texto):** `regras.md` (pisos de semana e de fim de semana; 6a).
- **Mudança (PriceLabs):** 418 pisos por data até 30/04/2027 (Q7 166, Q2 122, Double 114, Afrodite 8, VK7 4, VK2 4); validador 0 erro.
- **Como desfazer:** voltar os fatores e regravar os pisos com o validador.

## 20/10/2026, 13:00 UTC — Skill booking-hotel-research adotada (dono: "vamos usar essa Skill")
- **Origem:** pacote enviado pelo dono. Lido por inteiro antes de usar: o script `plan_matrix.py` usa só a biblioteca padrão, não acessa a rede e só cria arquivos novos. Instalado em `.claude/skills/booking-hotel-research/` sem mudanças.
- **Integração:** cadastro `pricelabs/pesquisa-booking/brief.json` (23 hotéis, 10 estadias); 1ª rodada `rodada-2026-10-20` (230 combinações, 41 capturas dos 3 PDFs do dono, `resumo.md`); `base_booking_pdf.py --rodada`; `SKILL.md` (revisão de segunda); `ferramentas.md`.
- **Fontes:** só o PDF do dono e o conector oficial. Sem navegador automático, como a própria skill pede quando há bloqueio.

## 20/10/2026, 14:00 UTC — Cadastro de 77 concorrentes do perfil e busca diária (dono)
- **Pedido do dono:** "vamos buscar ao menos 50 hotéis que estão no nosso perfil, banheira, vista, café da manhã, a 3 km do centro. Diariamente quando formos fazer a busca de valores. Para usar essa base para fazermos ajustes mais dentro do mercado. Vamos incorporar ele em nossa skill".
- **Cadastro** (`pricelabs/pesquisa-booking/concorrentes.json`): 77 hotéis, 39 de classe A (vista confirmada) e 38 de classe B (vista não confirmada).
  - Origem: os links dos 3 PDFs do dono (80 hotéis; saem 5 a mais de 3 km, 1 não encontrado e os nossos 2) mais a classe A da varredura do conector.
  - Hidro no quarto e café: confirmados pelos filtros do PDF.
- **Código:** `scripts/mercado_diario.py` (`planejar` e `consolidar`) e 1 teste; `references/mercado-diario.md` (roteiro do agente); `SKILL.md` (passo diário antes de Decida); `regras.md` seção 5 (base diária).

## 21/10/2026, 12:30 UTC — Levantamento diário de reservas abaixo do planejado (dono)
- **Pedido do dono:** "Faça diariamente esse levantamento para não termos reservas abaixo do que planejamos" e "Considere o valor de desconto nas plataformas".
- **Código:** `scripts/reservas_abaixo.py`. Esperado = price1 do Beds24 × `fator_canal` (Booking: Recanto 0,49, Villa 0,46; Airbnb: 0,41 e 0,31; direto 1,0); alerta abaixo de 70%. Em `quartos.json` → `parametros`: `fator_canal` e `alerta_reserva`.
- **Rotina:** passo em toda rotina, leve e completa (`SKILL.md`), com o resultado no topo do relatório. Nomes de hóspedes só na tela, para o dono.
- **1º levantamento (desde 19/10):** 8 reservas graves, de 17% a 45% do esperado (5 manuais na VK7, 2 da Q2 na Booking e 1 direta da Afrodite), e 3 leves (63% a 66%), feitas antes da alta dos pisos.


## 21/10/2026 — desempenho_mes.py (pedido do dono)
- Novo `scripts/desempenho_mes.py`: reservas feitas no mês (por pousada, canal, quarto, semana e mês da estadia), cancelamentos do mês e estadias do mês contra o mínimo do dono, com a diária necessária nas noites livres. Sem nomes. Entra na revisão semanal; relatório em `pricelabs/desempenho/`.
- Cancelamento sem `cancelTime` (35 de 80 em outubro) usa a data da última alteração.

## 21/10/2026 — Painel semanal (pedido do dono)
- Painel "Desempenho Semanal das Pousadas" (https://claude.ai/artifact/HzGExqdFhYp3CnTe6pvWBf) e `scripts/painel_semanal.py`, que gera os 5 arquivos do painel a partir do Beds24. Atualizado toda segunda na revisão semanal (SKILL.md, modo 4; ferramentas.md, "Painel semanal").

## 21/10/2026 — Plano de 12 meses e histórico próprio (pedidos do dono)
- `references/plano-12-meses.md` (nov/26 a out/27): diagnóstico, histórico de 2024, metas, 5 pilares (preço e estadia, canais, direto, demanda de dia útil, reputação), calendário de execução e governança. Pesquisa de mercado com fontes na seção 11.
- `dados/historico_proprio.json`: totais das planilhas do sistema anterior (2024 e jan-mar/2026), sem dados de hóspedes.
- `dados/metas_faturamento.json`: maio a outubro de 2027 estimados pelo mesmo método, com o mínimo pela temporada do dono (jun-ago = alta), a confirmar.
- `regras.md` §6a: decisão do dono de 21/10 (preço sempre ancorado no mercado como um todo).
- 12 pendências novas do plano em `dados/pendencias.json`.

## 21/10/2026 — Calendário de 12 meses e monitoramento (pedido do dono)
- `scripts/calendario_12m.py` (`plano` e `auditar`): pisos do dono e de feriado e estadia mínima por noite, horizonte rolante de 12 meses, a partir do recálculo do PriceLabs; auditoria das restrições de sábado no Beds24.
- `validar_plano.py`: aceita `check_in`/`check_out` (7 caracteres, só sábado fechado pela Regra H, ou `excecao: "dono"`) e põe no payload.
- `quartos.json` → `parametros.regra_h_restricao` (padrão do Beds24 por quarto).
- SKILL.md passo 4b: auditoria do calendário em toda rotina completa.
- 2 testes novos (59 no total).

## 21/10/2026 — Revisão quinzenal dos 12 meses (pedido do dono)
- `scripts/revisao_12m.py` (`devida` e `rodar`): 13 meses por pousada, com vendido contra o mínimo, entrada em 15 dias, ocupação vendida contra o mercado (PriceLabs), diária e preço médio das suítes; fotografias em `dados/revisao_12m.json`. SKILL.md passo 4c; 1ª revisão (base) em 21/10, a próxima vence em 05/11. 1 teste novo (60 no total).

## 21/10/2026 — Ordem de preço do Recanto (pedido do dono)
- `scripts/ordem_recanto.py`: a Panorâmica II (Queen 2) fica entre a Moinhos (Queen 7) e a Panorâmica I (Double) noite a noite (piso e teto em percent_base). Passo 4b2 do SKILL.md; regras.md seção da Queen (2) reescrita (sai o "sem desconto"; `fator_real` de 0,34 para 0,42). A concorrência hidro+vista deixa de mexer na Queen (2). 1 teste novo.

## 22/10/2026 — Afrodite a mais cara do Recanto (pedido do dono)
- `ordem_recanto.py` passa a garantir também a Afrodite pelo menos 5% acima da mais cara das outras três (piso por data) e usa tolerância de 1% da base (o percentual inteiro do PriceLabs dá degraus de cerca de R$ 19 na Queen 2). regras.md: seção "Suíte Afrodite"; quartos.json: `acima_de` e `premio_minimo`; SKILL.md 4b2. 1 teste novo.

## 23/10/2026 — Ordem do dono libera sábado de 1 noite no validador
- `validar_plano.py`: um item com excecao "dono" passa a liberar o sábado de 1 noite fora de feriado. A política de não vender sábado sozinho é do dono; antes, só a excecao "regra_h" liberava, e um item não podia levar as duas. Teste novo em `test_sabado_sozinho`. Uso: Moinhos 24/10 (dono, 23/10).

## 26/10/2026 — Exceção do dono ao limite de segurança, por quarto e período
- `validar_plano.py`: `piso_absoluto(q, d)` lê `limites_seguranca.excecoes_dono` em `quartos.json` (quarto, de, até, limite, ordem citada) e usa esse limite dentro do período; fora dele volta 70% do mínimo de referência. Só o dono abre exceção. Uso: Afrodite R$ 800 de 26/10 a 08/11 (dono, 26/10: "Seguir a ordem"). Teste novo `test_limite_seguranca_com_excecao_do_dono` (61 testes OK).

## 26/10/2026 — Escada de subida por reserva (pedido do dono)
- `scripts/escada_reservas.py` (novo): `passo` sobe 7% por reserva o enviado de um quarto numa noite, até o teto de alto padrão (pisos do dono no Genius 3; Balcony 90% da VK2); a noite de hoje não sobe; com reservas negativas, desce. `ordem` refaz Moinhos ≤ Panorâmica II ≤ Panorâmica I < Afrodite (+5%). `quartos.json` → `parametros.escada`. SKILL.md (rotina leve) e regras.md (6b e decisões). Teste novo `test_escada_por_reserva` (62 testes OK).

## 27/10/2026 — Beds24 pelo segredo de rede do ambiente
- `beds24.py`: sem BEDS24_TOKEN, BEDS24_REFRESH_TOKEN nem arquivo, chama a API sem o cabeçalho `token` e conta com o segredo de rede do ambiente (Network secrets: cabeçalho `token`, sem prefixo, site beds24.com), que o proxy injeta. 401/403 nesse modo dá a mensagem de como cadastrar. `test_sem_credencial` cobre os dois modos.

## 27/10/2026 — Regra J: lotação e overbooking no topo do mercado (pedido do dono)
- `scripts/topo_mercado.py` (novo): `plano` acha suíte esgotada, overbooking pela lista de reservas e pousada lotada (≥ 90%) e põe piso = teto no topo do mercado (`maximo_a` da classe A, ou o maior preço da coleta, ou o atual × 1,5) ÷ fator público da Booking; `restaurar` devolve o preço de antes quando a noite reabre. `comum.vendidas_total` e `comum.esgotado` (novos). `ordem_recanto.py`: suíte esgotada sai da ordem. `validar_plano.py`: Balcony esgotada sai da Regra G; saiu o aviso "Balcony esgotada sem teto". `quartos.json` → `parametros.regra_j`; `concorrentes_hidro_vista.json` → `maximo_a` nos 5 feriados. regras.md (Regra J e 6a), SKILL.md (rotina leve). Teste novo `test_regra_j_topo_do_mercado` (63 testes OK).

## 27/10/2026 — Afrodite reposicionada (dono: "Pode ser")
- `ordem_recanto.py`: o prêmio da Afrodite sobre a mais cara das outras depende da noite (`premio_afrodite`): 20% de domingo a quinta fora de feriado (`premio_minimo_semana`), 5% em sexta, sábado e feriado. `faixa_fds_afrodite`: em sexta e sábado fora de feriado, acima de `parametros.afrodite_fds_publico[1]` ÷ fator público põe teto (e piso na ponta de baixo da faixa), sem ficar abaixo da ordem. O piso aberto pelo dono em `limites_seguranca.excecoes_dono` também vale no piso da Afrodite (antes o piso da regra subia as noites de R$ 800 para R$ 1.500).
- `escada_reservas.ordem`: prêmio padrão de 20% (passe 0,05 em fds e feriado).
- `quartos.json`: `Afrodite.premio_minimo_semana` 0,2 e `parametros.afrodite_fds_publico` [1600, 1800].
- Testes: `test_afrodite_mais_cara` (20%), `test_afrodite_respeita_excecao_do_dono`, `test_afrodite_fim_de_semana_e_feriado`; 65 testes OK.

## 28/10/2026 — Regra J sem acúmulo
- `topo_mercado.py plano` aceita `--regras Q7=<overrides.json> ...` (no fim da linha, depois dos recálculos): a noite que já tem a Regra J usa o "antes R$ X" do motivo como base do "sem dado × 1,5", e o motivo novo guarda o mesmo preço de antes. Sem isso o multiplicador se acumulava a cada rodada. `ler_regras` serve ao `plano` e ao `restaurar`. Teste em `test_regra_j_topo_do_mercado`.

## 28/10/2026 — Escada proporcional ao topo do mercado (dono)
- `escada_reservas.py`: `alvo` (média dos `escada.top_n` maiores preços do quarto com hidro da classe A ÷ fator público; feriado pelo `topo_a` do período, fora dele pela referência mais próxima do mesmo tipo), `proporcional` (reta até o alvo pelas unidades vendidas), `piso_dono` (piso do cancelamento), `lotes` (3+ reservas no mesmo minuto), `plano` (diferença entre dois recálculos → itens, com a ordem do Recanto e a Regra G em `acompanhar`; Balcony com teto da Regra G). O degrau fixo de 7% fica só sem dado de mercado.
- `concorrentes_hidro_vista.json`: `topo_a` e `topo_a_hoteis` nos 5 feriados; `referencias_topo` (semana 03/11 e 24/11, fds 06-08/11 e 27-29/11; 4 agentes, conector oficial, escada de preço mínimo).
- `quartos.json`: `escada.top_n` 3, `escada.piso_genius` (R$ 300 até 08/11), `nota_proporcional`.
- Teste `test_escada_proporcional_ao_topo`; 66 OK.

## 03/11/2026 — Escada com base de vendas na reta e teto da Afrodite na coerência (revisão independente)
- `pace.py`: a reta da escada (`piso_com_vendas`) usa `oc_esc`, a mesma ocupação depois de `vendidas_base` que já movia o percentil. Antes, uma noite que entrava numa ordem nova com vendas antigas subia um passo por dia até a reta sem reserva nova.
- `pace.py` (coerência): a Afrodite em sexta e sábado dentro do horizonte da faixa recebe o teto da faixa (`regra_afrodite`) junto com o piso. Antes, `ajustar_tetos` apagava o teto e o PriceLabs levava a Afrodite ao preço do algoritmo.
- Teste `test_escada_reta_usa_vendidas_base`; 114 OK.
- Ordens `dono-2026-11-03-recanto-fds-hidro-MMDD` (8) com `vendidas_base`; a `-1106` foi apagada e a sexta 06/11 volta às ordens de 25/10 e 01/11.
- Pendências de código: a proteção da noite esgotada ignora o piso das ordens `alvo_por_data`; a busca diária não acha o Recanto por nome (só pelas coordenadas).

## 03/12/2026 — Genius 1 no lugar do Genius 3 (pedido do dono)
- Dono: "Agora vamos fazer a revisão nos preços, pois liberei apenas o desconto para Genius 1, para conseguirmos ter um preço mais equilibrado e controlado. Refaça todas as estratégias de agora até o final de fevereiro." Ordem `dono-2026-12-03-genius-1`.
- `parametros.fator_vitrine_semana`: Recanto 0,41 → 0,461; Villa 0,53 → 0,596. `fator_vitrine_fds`: 0,425 → 0,478; 0,575 → 0,647 (cascata 0,90 ÷ 0,80 = 1,125; a confirmar com PDF do dono logado como Genius).
- Pisos enviados das suítes com banheira (R$ 500/850 no preço final, valores do dono sem mudança): Recanto R$ 1.220 → R$ 1.085 (semana) e R$ 2.000 → R$ 1.778 (fds); Villa R$ 944 → R$ 839 e R$ 1.478 → R$ 1.314.
- Mínimo do anúncio no piso novo de dia de semana (Moinhos, Panorâmica I e II R$ 1.085; King Spa 7 e 2 R$ 839). Relatório: o 3º preço passa a ser o Genius 1.
- Não mudam: fator público (preço sem login), âncora de mercado, plano de 09/11, ordens de preço por data, padrão de qualidade de R$ 1.000 enviados e o piso de feriado em valor real (`fator_real`, medido nas reservas; a revisão semanal recalibra).

## 08/12/2026 — Plano de 24 meses (pedido do dono)
- Dono: "Faça o planejamento dos próximos 365 dias. Na verdade, faça de 2 anos [...] Compare nossos concorrentes, verifique as estratégias, índice de lotação [...]".
- Novo `references/plano-24-meses.md` (versão 3, depois de duas rodadas de revisão independente) e `dados/plano_24_meses.json`; linha nova na tabela de arquivos do SKILL.md. Dados e scripts em `pricelabs/plano-24-meses/`.
- Não muda regra. Cadastro de 2028 em `quartos.json`/`sazonalidade.json` e mudanças de personalização só depois do ok do dono (seções 5 e 8 do plano).

## 11/12/2026 — Testes de volta ao verde depois da base nova (pedido do dono)
- **Problema:** 83 testes falhavam em 4 suítes (`test_aplique_tudo` 34 + 2 erros, `test_reveillon_250k` 37, `test_scripts` 9, `test_sombra_flutuacao` 1). Os testes liam o `quartos.json` e o `ordens_dono.json` reais, e a operação mudou os dois: bases do dono em 08/12 e da Panorâmica II em 10/12, ordem do Réveillon alterada pela P1 de 10/12 e ordens novas de 05 a 10/12. A ordem de lotar de 05/12 tirou a Balcony de 14/12 do motor e já quebrava 9 testes do `test_aplique_tudo` desde então.
- **Correção (só testes; nenhuma regra nem asserção mudou):** `config_de_teste.py` fixa as bases de 07/12 (`BASES_FIXAS`, também na referência semanal), deixa de fora as ordens registradas a partir de 05/12 19:00 BRT (`CORTE_DEZ`), devolve a ordem do Réveillon a antes da P1 (pelo "antes" de `alteracoes`) e o Natal do Recanto a antes do passo aplicado, e ganhou `ordens_em_arquivo()` para os testes de linha de comando. `test_reveillon_250k` e `test_aplique_tudo` passam a carregar as ordens pela config de teste (o `test_aplique_tudo` roda toda a suíte com os dois arquivos fixos); `test_sombra_flutuacao` e `TestPisosPercentual` usam a config de teste em vez da real.
- **Resultado:** 11 suítes, 613 testes, todas verdes.

## 11/12/2026 — Escala de modelos (pedido do dono)
Dono, 11/12 ~14:30 BRT: "Use os modelos mais baratos para fazer as pesquisas e buscas, fazer todas as leituras. Vamos usar os modelos melhores de acordo com a necessidade. Vamos criar uma escala para uso de cada modelo disponível."
- `SKILL.md`: seção "Escala de modelos". Níveis: 1 Haiku (leituras e buscas), 2 Sonnet (síntese e análise), 3 Opus (decidir, validar, gravar), 4 Fable (só com pedido). A regra "sem fluxos multiagentes" passa a admitir o leitor barato.
- `.claude/agents/leitor-dados.md`: agente Haiku de esforço baixo, só com ferramentas de leitura (PriceLabs `get_*` e busca da Booking); salva cada resposta intacta no rascunho com `cp`. O tipo carrega só em sessão nova; até lá, `general-purpose` com `model: haiku` e as mesmas instruções (testado em 11/12: 368 regras da King Spa 2 copiadas e conferidas).
- Workflows: `coleta-pricelabs` (7 quartos, contexto, mercado, concorrentes, eventos) e `varredura-concorrencia` (datas, cobertura, PriceLabs) com `model: 'haiku'`; `sazonalidade-campos` com pesquisa no Haiku e síntese no Sonnet. Sintaxe conferida com `node --check`.
- Referência: a coleta de 11/12 (10 agentes no modelo da sessão) gastou cerca de 1,07 milhão de tokens; a de 12/12, já no Haiku, entra em `aprendizados.md` para comparar.

## 18/12/2026 — Revisão diária por horizonte (pedido do dono)
Dono, 18/12 ~08:55 BRT: "Vamos fazer sempre uma revisão dos nossos valores de acordo com o planejado . Devemos fazer isso diariamente [...] 7 dias (Urgente) 15 Dias (Atenção) 30 dias (Observação) 60 dias (Analisar e Estudar) 120 dias (Acompanhar o Mercado de forma mediana) 360 dias (Precificar de acordo com nossa realidade atual) 720 dias (Valores de Base de Mercado para a Categoria)". No plano: "Todos os horizontes", "Leve diária, funda periódica (Recomendado)", "Painel online diário"; plano aprovado.
- `scripts/revisao_horizontes.py` (novo) e `scripts/test_revisao_horizontes.py` (17 testes). Mede os 7 horizontes por pousada e monta o alinhamento de 61 a 720 dias ao plano de 24 meses. A noite distante flutua: o alinhamento move piso e teto, sem fixar preço; a noite fixa anda o passo de até 10%. As suítes de referência (Moinhos, Panorâmicas, King Spa) seguem o plano; Afrodite e Mansão seguem a relação com as outras (ordem do Recanto, Regra G com a trava). Noite vendida não recebe passo da revisão funda. Ficam fora: ordens por data, congeladas, feriados, pacotes e esgotadas.
- `regras.md` 4h e 6a; ordem `dono-2026-12-18-revisao-horizontes`; `SKILL.md` (passo da rotina completa, relatório e economia de tokens); `ferramentas.md` (painel).
- Rodada a seco de 18/12, validada sem gravar: na revisão diária, 38 noites (Moinhos acima da Panorâmica II em maio, junho, julho, novembro e dezembro de 2027, com o PriceLabs flutuando acima de piso de +14%); na funda de segunda, 133; com todas, 788. 0 erros no validador.
- `test_scripts.py`: o teste do limite de feriado usava o `quartos.json` real como "sem exceção"; desde 17/12 ele tem as do Natal. Agora usa uma cópia sem exceções.

## 18/12/2026 — Rotina única (pedido do dono)
Dono, 18/12: "faça uma integração de tudo que já fizemos até agora para que tudo funcione de forma única, síncrona e perfeita".
- `scripts/rotina.py` (novo; `montar`, `preparar` e `leve`) e `scripts/test_rotina.py` (7 testes). Encadeia os scripts de sempre sobre a mesma fotografia dos dados e entrega o resumo, o plano do dia validado e as fatias. Não grava nada.
- `.claude/workflows/coleta-pricelabs.js`: com `args.pasta`, o leitor barato (`leitor-dados`) salva as respostas cruas do PriceLabs (`cal_<Q>.json` de hoje a hoje + 720, `ov_<Q>.json`) e devolve só o resumo. Os números deixam de ser copiados por agente, e o mesmo calendário serve a D0-D60 e à revisão de 720 dias. Sem `pasta`, o formato antigo continua.
- `calendario_12m.calcular_janelas` passa as ordens recebidas ao `classificar_beds24`. Antes ele relia o arquivo de ordens, e a janela era calculada com um conjunto de ordens e classificada com outro.
- Testes isolados das ordens reais: `test_a_beds24_segunda_quarta_sexta_e_desce_terca` (`ordens={}`) e `test_trava_e_pacote_na_prova` (corrigido pela mudança acima). Suíte inteira verde: 640 testes.
- Primeira rodada a seco do `preparar` com os dados de 18/12: 14 passos ✅, 8 s, plano de 39 itens validado (0 erros). Ele achou sozinho 3 movimentos novos do Beds24 que o PriceLabs ainda não via.

## 18/12/2026 — Suíte de entrada com gatilho de 30% da pousada
- Pedido do dono: suítes de entrada (Moinhos e Mansão) com preço competitivo até a pousada chegar a 30% da capacidade na noite; depois, valores normais. Teste em janeiro; se der certo, o ano todo.
- `scripts/rotina.py`: `suite_entrada()` e `suite_entrada_md()`; a rotina leve e a completa listam as noites que precisam trocar de estado (entrada ↔ normal) pela lotação do Beds24. Ordem com o campo `entrada` ({quarto: {limiar, sem, fds}}), estado normal pelas `noites_fora`. 4 testes em `test_rotina.py`.
- Aviso da vigia sobre "reserva sem valor" passou a citar a pendência do token do Beds24.

## 18/12/2026 — Painel de receita mês a mês (pedido do dono)
- Pedido do dono: "Vamos fazer essa pagina com mais dados, colocar nossos concorrentes. Indices sobre o mercado. Fazer analise de datas especiais, feriados nacionais e regionais que possam influenciar nos valores das estadias. Tudo mês a mês de forma dinamica e intuitiva com gráficos e analises completas. [...] Estilo PowerBI com AI".
- O painel de horizontes virou o "Painel de receita": 6 abas, filtro de mês e pousada, 25 meses (dez/2026 a dez/2028).
- Novos scripts em `scripts/painel_receita/` (`montar_painel.py`, `analises_ia.py`, `index.html`); como atualizar em `references/ferramentas.md`, "Painel de receita".
- Concorrentes: 35 buscas da Booking (3 km do Capivari, hidromassagem e café) com as 10 primeiras propriedades; índice = nosso menor quarto ÷ mediana delas.
- Análises da IA: texto por mês e pousada a partir dos números, com sinal só nos meses perto da data (curva de venda 70/50/35/15% em 7/15/30/60 dias).

## 19/12/2026 — Painel de receita duas vezes por dia (pedido do dono)
- Dono: "Atualize nosso painel de receita 2 x ao dia".
- Novo `scripts/painel_receita/atualizar.py` (inventário do Beds24 de 730 dias, reservas do PriceLabs, `montar_painel.py`, `analises_ia.py` e lista do que mudou). Roda nas rotinas das 07:53 e das 19:53 (`SKILL.md`, "Rotina única"; `references/ferramentas.md`, "Painel de receita").
- A pesquisa de concorrentes da Booking passou do rascunho para `dados/painel_concorrentes/`, para sobreviver ao reinício do contêiner.
- Primeira atualização às 15:56 de 19/12.

## 21/12/2026 — Plano de faturamento em vigor e painel inteiro duas vezes por dia (pedidos do dono)
- Dono: "Revise todo nosso plano e faça termos uma lotação ideal com um faturamento máximo ...", "Aplicar plano todo" e "mantenha o nosso painel atualizado e de acordo com o plano ao menos 2x ao dia .".
- `dados/curva_propria.json` (novo): curva própria de vendas por pousada e tipo de noite (0 a 74 dias), alvo por tipo e meta do mês. Substitui as metas de 70/50/35/25/15% no `ocupacao.py`, no `revisao_horizontes.py` e nas análises do painel. As curvas do motor (`parametros.pace.curvas`) não mudaram.
- `scripts/plano_vigor.py` (novo): escada por pacote, degraus por lotação, agenda das ordens e fim de semana protegido. O `rotina.py` mostra a seção nas rotinas completa e leve, e o `preparar` tira do plano do dia os cortes de sexta e sábado no ritmo.
- Motivo da agenda: em 21/12 dois gatilhos com data (noites 27 e 28/12 e a medição do Réveillon) passaram sem aviso.
- `revisao_horizontes.py`: até 60 dias mede a pousada inteira, com a Mansão; o alvo da noite com ordem do dono é o preço aprovado nela.
- Painel: `plano_painel.py` (quadro "Plano em vigor"), metas do plano, coluna e linha da curva própria, aba Horizontes também às 19:53 pelo Beds24 (`atualizar.py`). O prompt da tarefa agendada foi atualizado.
- Testes: o commit das ordens (ba04c69) tinha deixado 48 testes do Réveillon vermelhos, porque liam a ordem real sem as `noites_fora`; a cópia dos testes agora as tira.

## 21/12/2026 — Mínimo da alta temporada (dono: "ao menos 250 na villa e 300 na recanto")
- `dados/curva_propria.json` → `minimo_alta`; `metas_faturamento.json` e `metas_faturamento.py` com os valores novos (as tabelas de 14/10 em `por_pousada` ficam como estavam na época).
- Painel: a meta do mês de alta é a maior entre o mínimo do dono, o alvo por tipo de noite e o plano de 24 meses; novo indicador "falta render por noite" contra "hoje rende"; linha da próxima alta no quadro "Plano em vigor".

## 22/12/2026 — Escopo de lotação contra o mercado (dono: "manter sempre nossos hotéis dentro desse escopo planejado")
- `scripts/escopo_lotacao.py` (novo, 12 testes) e `dados/mercado_ocupacao.json`: índice contra o mercado, noites travadas pelas estadias do Beds24, preço contra a mediana e a ação da noite. O `rotina.py` mostra a seção nas rotinas completa e leve e lê `mercado_bairro.json`, que a `coleta-pricelabs` passa a copiar da resposta do PriceLabs.
- Motivo: o Natal ficou desde 03/11 com uma só estadia à venda (23→25). A flexibilização aprovada em 30/11 nunca chegou ao Beds24, e nenhum relatório mostrava isso como causa da baixa lotação.
- A primeira versão da regra cortava por preço acima da mediana sem olhar a curva, as ordens nem o fim de semana protegido; a revisão independente corrigiu antes de valer.
