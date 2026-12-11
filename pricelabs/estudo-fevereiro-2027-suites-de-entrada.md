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
