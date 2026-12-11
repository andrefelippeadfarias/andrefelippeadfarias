# Estudo: fevereiro de 2027, vender primeiro as suítes de entrada (Moinhos e Mansão)

**Pedido do dono (11/12/2026):** "Vendermos as suítes mais baratas primeiro. Na Recanto a Moinhos. Na Villa a Mansão, mas pensando nela no máximo 20% do valor da panorâmica II. A ideia é conseguir ao menos nessas suítes 50 mil reais em cada hotel com o valor mais baixo para depois começarmos a subir o valor. Vamos fazer um estudo para que essa ação seja efetiva antes de implementar qualquer coisa."

**Situação:** estudo apenas; nada foi gravado. Feito pela escala de modelos:
- Haiku: 20 buscas na Booking.
- Scripts: contas sobre o calendário e o inventário lidos hoje.
- Opus: análise e recomendação.

## 1. Onde estamos (leitura de 11/12)

**Vendas de fevereiro até agora (Beds24)**

| Suíte | Vendidas / capacidade em fev |
|---|---|
| Moinhos | 5 / 196 |
| Mansão (Balcony) | 5 / 168 |
| Panorâmica I (Recanto) | 9 / 168 |
| King Spa 7 | 6 / 196 |
| King Spa 2 | 7 / 56 |

**Preço enviado hoje (R$)**

| Suíte | Semana | Sex e sáb | Carnaval (05-09/02) |
|---|---|---|---|
| Moinhos | 1.202 | 1.565 | 1.918 |
| Panorâmica I | 1.210 | 1.778 | 2.047 |
| Panorâmica II (Recanto) | 1.204 | 1.781 | 2.020 |
| Mansão | 786 | 1.135 | 1.857 |
| King Spa 7 | 917 | 1.323 | 2.060 |
| King Spa 2 (Panorâmica II da Villa) | 1.018 | 1.342 | 2.063-2.099 |

**Ocupação dos próximos 30 dias (PriceLabs)**

| Suíte | Ocupação |
|---|---|
| Moinhos | 18% |
| Panorâmica I | 31% |
| Panorâmica II | 27% |
| Afrodite | 43% |
| King Spa 7 | 51% |
| King Spa 2 | 48% |
| Mansão | 11% |

**O que isso mostra:**
- **A Moinhos não é a mais barata de fato.** Em dia de semana ela custa o mesmo que as Panorâmicas (R$ 1.202 contra R$ 1.210 e R$ 1.204). O hóspede não tem motivo para escolhê-la primeiro, e é por isso que ela vende menos que a Panorâmica I.
- **A Mansão já é a mais barata da Villa,** 23% abaixo da King Spa 2 em dia de semana, mas é a suíte que menos vende.

## 2. Mercado de fevereiro (Booking, 20 buscas)

Preço por noite, 2 adultos, amostra das 10 primeiras de cada busca.

| Estadia | Concorrentes, mediana | Com hidro, p25 / mediana | Recanto na vitrine | Villa na vitrine |
|---|---|---|---|---|
| Ter 02→03/02 | R$ 314 | R$ 276 / R$ 382 | R$ 691 | R$ 538 |
| Qua 17→18/02 | R$ 332 | R$ 290 / R$ 436 | indisponível (estadia 2) | R$ 651 |
| Sex-dom 12→14/02 | R$ 682 | R$ 508 / R$ 690 | R$ 900 | R$ 768 |
| Sex-dom 26→28/02 | R$ 682 | R$ 675 / R$ 793 | R$ 900 | R$ 768 |
| Carnaval 05→08/02 | R$ 1.074 | R$ 1.068 / R$ 1.089 | R$ 1.103 | R$ 1.227 |

- Vitrine sobre o enviado: Recanto 0,575 (em todas as datas); Villa 0,66 a 0,68 (Mansão).
- A amostra mistura categorias: os hidro mais baratos (R$ 194 a R$ 330) são pousadas simples. Nosso nível compete na mediana para cima.
- A Villa não aparece no filtro "banheira de hidromassagem": o anúncio dela não lista hidro nas comodidades.
- A Villa aparece para 1 noite numa quarta (17/02) e numa segunda (14/12), mesmo com estadia mínima 2 no Beds24. A restrição pode não estar chegando à Booking (pendência `booking-villa-1412-estadia`).

## 3. Proposta: preço de entrada e escada de subida

**Pisos que já valem (só o dono muda):**
- Suítes com banheira em dia de semana: R$ 500 no Genius 1, ou R$ 1.085 enviados.
- Feriado: R$ 1.000 que entram por diária.
- Mansão: mínimo do anúncio de R$ 690.

| Suíte | Noite | Entrada (enviado) | Vitrine aprox. | Faturamento aprox. por diária | Hoje |
|---|---|---|---|---|---|
| Moinhos | semana (dom a qui) | **R$ 1.085** (o piso) | R$ 624 | R$ 532 | R$ 1.202 (−10%) |
| Moinhos | sex e sáb | **R$ 1.250** | R$ 719 | R$ 612 | R$ 1.565 (−20%; 30% abaixo da Panorâmica I) |
| Moinhos | Carnaval (pacote de 3) | **R$ 1.918** (mantém) | R$ 1.103 | R$ 940 | igual |
| Mansão | semana | **R$ 814** (80% da King Spa 2) | R$ 545 | R$ 374 | R$ 786 (+3,6%: hoje já está 23% abaixo) |
| Mansão | sex e sáb | **R$ 1.074** (80% da King Spa 2) | R$ 720 | R$ 494 | R$ 1.135 (−5%) |
| Mansão | Carnaval | **R$ 1.857** (mantém; o piso de feriado não deixa ir aos R$ 1.650 de 80%) | R$ 1.244 | R$ 854 | igual |

- **Faturamento** é o que o hóspede paga (o que entra no Beds24). Pela Booking, isso dá 0,49 do enviado no Recanto e 0,46 na Villa, conforme a medição de outubro. Com o Genius 1, pode ficar até cerca de 12% acima. Reserva direta entra 100%.
- **Escada de subida, por noite** (vale para a Moinhos com 7 unidades e para a Mansão com 6):
  - até 2 vendidas: preço de entrada;
  - a partir da 3ª venda: +8%;
  - a partir da 5ª: +15%;
  - a última unidade: no preço de hoje.
- **Limites da Mansão:** nunca abaixo de 80% da King Spa 2 e nunca acima de 90% da King Spa livre mais barata (Regra G).
- **Estadia, opcional:** 1 noite na segunda e na quarta para a Moinhos e a Mansão em fevereiro, como no plano de janeiro (P6b), para abrir a venda de 1 noite em dia de semana.

## 4. A meta de R$ 50 mil por hotel: o que precisa vender

| Cenário | Ocupação (semana / sex-sáb / Carnaval) | Moinhos: diárias e faturamento | Mansão: diárias e faturamento |
|---|---|---|---|
| Conservador | 15% / 45% / 60% | 58 (30%), R$ 41-43 mil | 49 (29%), R$ 29-30 mil |
| **Base** | 25% / 60% / 80% | 83 (42%), **R$ 58-60 mil** | 72 (43%), **R$ 41-43 mil** |
| Otimista | 40% / 80% / 95% | 115 (59%), R$ 77-81 mil | 98 (58%), R$ 54-56 mil |

O primeiro valor de cada faixa é sem a escada; o segundo, com ela.

**Moinhos: viável.**
- Com o Carnaval a 80% (R$ 26,3 mil), faltam cerca de 42 diárias fora do Carnaval, de 161 possíveis.
- Para comparar: o Recanto inteiro fez 195 diárias em fevereiro de 2026.

**Mansão: difícil no preço da regra dos 80%.**
- Com o Carnaval a 80% (R$ 20,5 mil), faltam cerca de 71 diárias fora do Carnaval, de 138 possíveis (51%).
- Hoje ela vende cerca de 10% das noites.
- Sem venda direta ou campanha, o mais provável fica em R$ 35 a 43 mil.

## 5. Por que deve funcionar (e o que fazer junto)

1. **Vitrine mais barata atrai mais cliques.** A Booking mostra o preço "a partir de" da suíte livre mais barata. Com a Moinhos na entrada, o Recanto cai de R$ 691 para cerca de R$ 624 na semana e de R$ 900 para R$ 719 no fim de semana. Isso o leva para faixas de filtro e de ordenação por preço onde hoje não aparece.
2. **Degrau claro entre as suítes.** As Panorâmicas viram o "upgrade". Quando a Moinhos enche, a escada sobe e empurra a demanda para elas: a lógica das classes de tarifa das companhias aéreas.
3. **A Mansão precisa de visibilidade, além do preço:**
   - colocar hidromassagem nas comodidades da Villa na extranet, porque as King Spa têm banheira;
   - campanha direta (WhatsApp, Instagram, base de hóspedes) "Mansão a partir de R$ X em fevereiro", em que a reserva direta entra 100%;
   - conferir a estadia mínima na Booking.
4. **O Carnaval segura metade da meta.** Ele vende com 30 a 60 dias de antecedência, então o preço de entrada precisa estar valendo já na próxima semana.

## 6. Riscos

- **Canibalização:** parte de quem pagaria pela Panorâmica I passa a comprar a Moinhos (−10% na semana, −30% no fim de semana). Com a Panorâmica I a 9 de 168 em fevereiro, a perda é pequena perto do volume, e a escada fecha a diferença conforme a Moinhos vende.
- **Mansão em dia de semana:** pelo limite de 80% ela sobe R$ 28. Se a regra for "até 20% abaixo, podendo ser menos", ela fica nos R$ 786 de hoje.
- **A amostra da Booking é pequena** (10 por busca). A medição semanal corrige o rumo.

## 7. Acompanhamento (se aprovado)

| Até | Moinhos (faturamento na carteira de fev) | Mansão |
|---|---|---|
| 31/12 | R$ 15 mil | R$ 12 mil |
| 15/01 | R$ 28 mil | R$ 22 mil |
| 31/01 | R$ 40 mil | R$ 32 mil |
| 28/02 | R$ 50 mil | R$ 50 mil (meta) / R$ 40 mil (base) |

- A conferência é semanal na revisão de segunda.
- Se a carteira ficar mais de 20% atrás do marco, o preço não desce abaixo do piso. Entram a campanha direta e a estadia de 1 noite.

## 8. O que o dono precisa decidir antes de implementar

1. **"No máximo 20% do valor da Panorâmica II":** a Mansão fica a 80% da King Spa 2 (até 20% mais barata, nunca menos que isso)? Ou pode ficar mais barata, como hoje na semana (77%)?
2. **"50 mil":** é faturamento (o que o hóspede paga) ou o líquido depois da comissão da Booking? No líquido, a meta precisa de cerca de 18% a mais de vendas.
3. **Preços de entrada e escada** da seção 3. Isso inclui:
   - liberar a Moinhos abaixo do piso da sua ordem de faixas de 04/11 (F2 em dia de semana: R$ 1.220 enviados);
   - trocar a Regra G da Mansão pela regra dos 80% da King Spa 2 em fevereiro.
4. **Estadia de 1 noite** na segunda e na quarta para as duas suítes (opcional).
5. **Ações na extranet:** hidromassagem nas comodidades da Villa e conferência da estadia mínima.

## 9. Adendo (11/12, pedido do dono): Moinhos alinhada ao mercado, com probabilidade de sucesso

**Proposta do dono para a Moinhos:**
- Dia de semana no valor do mercado.
- Sexta e sábado começando em R$ 600 a diária.
- Carnaval com mínimo de R$ 1.000 a diária.

Valores lidos como preço na vitrine da Booking. Em enviado, com o fator 0,575 medido em fevereiro, ficam R$ 1.087, R$ 1.043 e R$ 1.739.

**Mercado de fevereiro (PriceLabs, lido pelo Haiku em 11/12), preço por noite na vitrine:**

| Noite | p25 | Mediana | p75 | Ocupação final de fev/2026 | Vendido hoje para fev/2027 |
|---|---|---|---|---|---|
| Semana | R$ 458 | R$ 625 | R$ 844 | ~18% | 6% |
| Sex e sáb | R$ 519 | R$ 713 | R$ 965 | ~33% | 4% |
| Carnaval | R$ 555 | R$ 853 | R$ 1.042 | ~81% | 10% |

- A mediana da semana (R$ 625) é praticamente o piso atual da Moinhos (R$ 1.085 enviados ≈ R$ 624 na vitrine).
- O mercado vende fevereiro em cima da hora.

**Modelo de probabilidade** (Monte Carlo, 20 mil sorteios; script em `pricelabs/simulacao-fev-2027.py`):
- A ocupação final de cada tipo de noite no preço de hoje é sorteada de uma Beta. Médias para a Moinhos: semana 17%, sex-sáb 42%, Carnaval 65%. A calibração veio do mercado de fevereiro de 2026, do Recanto em fevereiro de 2026 (43%) e do ritmo atual da Moinhos.
- A elasticidade ao preço é sorteada entre −0,8 e −2,5 (Carnaval: −0,5 a −1,5).
- Cada noite vende por sorteio binomial nas unidades livres.
- O faturamento é o enviado × 0,47 a 0,55, com a escada (+8% a partir da 3ª venda e +15% a partir da 5ª).

**Moinhos, ponto de partida central:**

| Cenário | Chance de chegar a R$ 50 mil | Mediana (p10 a p90) |
|---|---|---|
| Hoje, sem mudança | 44% | R$ 48 mil (35 a 64 mil) |
| Proposta anterior (1.085 / 1.250 / 1.918) | 63% | R$ 54 mil (39 a 72 mil) |
| **Proposta do dono (625 / 600 / 1.000 na vitrine)** | **68%** | **R$ 56 mil (41 a 73 mil)** |
| Proposta do dono, com Carnaval mantido em R$ 1.103 | 67% | R$ 55 mil (40 a 72 mil) |

**Sensibilidade ao ponto de partida (chance de R$ 50 mil):**

| Ponto de partida (semana / sex-sáb / Carnaval) | Hoje | Proposta do dono |
|---|---|---|
| Pessimista (10% / 30% / 50%) | 8% | 20% |
| Central | 44% | 69% |
| Otimista (25% / 55% / 80%) | 88% | 97% |

Ponderando 25%, 50% e 25%, a chance fica em cerca de 64% com a proposta do dono, contra cerca de 46% sem mudança.

**Efeito no hotel:**
- A proposta traz cerca de 20 diárias a mais na Moinhos.
- Se 20% a 40% delas viessem das Panorâmicas, o ganho líquido do Recanto ficaria entre R$ 1,6 mil e R$ 4,4 mil (o ganho na Moinhos é de cerca de R$ 7,3 mil).

**Mansão:** R$ 50 mil tem chance perto de 0% em qualquer cenário de preço (mediana de R$ 23 a 26 mil). Chance de chegar a R$ 30 mil:

| Cenário | Chance de R$ 30 mil |
|---|---|
| Hoje | 16% |
| 80% da King Spa 2 | 20% |
| Mesmos valores da Moinhos (quebra a regra dos 80%) | 27% |

Para R$ 50 mil a Mansão precisa de cerca do dobro da demanda, o que exige venda direta e campanha, não só preço.

**Pendências para implementar a proposta do dono:**
- **Sex e sáb a R$ 600 na vitrine (R$ 1.043 enviados):** fica abaixo do mínimo do anúncio da Moinhos (R$ 1.085). O dono precisa liberar esse valor para fevereiro; o padrão de qualidade de R$ 1.000 do plano de 09/11 é respeitado.
- **Dia de semana:** o valor do mercado coincide com o piso atual; não precisa liberar nada.
- **Carnaval a R$ 1.000 na vitrine:** quase não muda a chance (68% contra 67%) e reduz a margem. Pode começar em R$ 1.000 e deixar a escada subir.
