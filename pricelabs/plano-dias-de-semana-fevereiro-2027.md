# Plano: dias de semana de fevereiro de 2027 a 100% (Moinhos e Mansão)

**Dono (11/12/2026):** "Janeiro estamos em alta temporada, pois é férias e Campos enche esse período. Vamos focar apenas em Fevereiro. Vamos fazer de tudo para a Moinhos e a Mansão venderem 100% para dias de semana e conseguirmos chegar ao melhor resultado possível nesse mês, pois as reservas de final de semana conseguimos grande maioria 30 dias antes da estadia até a última hora."

**Situação:** plano e estudo; nada foi gravado. Janeiro fica como está. Fins de semana e Carnaval seguem o fluxo normal, com a escada de subida.

**Como foi feito:**
- O Haiku fez 28 buscas na Booking e leu o mercado do PriceLabs.
- A simulação de probabilidade (Monte Carlo) roda por script: `pricelabs/simulacao-semana-fev-2027.py` e `pricelabs/simulacao-semana-fev-2027-extensoes.py`.
- A análise ficou com o Opus.

## 1. O tamanho do desafio

**Noites de semana:** 17 (fora do Carnaval).

| Dias | Noites | Bloco |
|---|---|---|
| 01-04/02 (seg-qui) | 4 | B1 |
| 10-11/02 (qua-qui, pós-Carnaval) | 2 | B2 |
| 14-18/02 (dom-qui) | 5 | B3 |
| 21-25/02 (dom-qui) | 5 | B4 |
| 28/02 (dom) | 1 | B5 |

**Capacidade:** Moinhos 7 × 17 = **119 diárias**; Mansão 6 × 17 = **102 diárias**.

**Mercado em dia de semana:**
- Ocupação final no ano passado: cerca de 18%. A maior parte compra em cima da hora (55% na véspera).
- Mediana por noite na Booking: geral R$ 313-334; com hidro R$ 382-513.
- **Quase ninguém dá desconto para estadia longa:** o preço por noite é o mesmo para 1, 4 ou 5 noites.

**Conclusão:** só com diária avulsa nas OTAs não existe demanda para encher a semana. Os 100% dependem de trazer hóspedes de fora desse fluxo.

## 2. As 7 frentes (da que mais enche para a que menos)

1. **Grupos e empresas.** Cada grupo fecha um bloco inteiro: na Moinhos, até 35 diárias de 4-5 noites (29% da meta).
   - Público: offsites e treinamentos de empresas de SP, retiros (yoga, casais, igrejas), terceira idade via agências, equipes de produção.
   - Blocos B1, B3 e B4.
   - Tarifa B2B por suíte e noite, com café: **Moinhos R$ 320** e **Mansão R$ 280**, mínimo de 4 suítes × 3 noites.
2. **"Semana na serra", de domingo a sexta (5 noites).** É a frente mais importante da Mansão.
   - Moinhos R$ 1.750 (R$ 350 por noite); Mansão R$ 1.500 (R$ 300 por noite).
   - Na Booking, como tarifa de estadia longa: aparece mais barata em quem busca 4 ou 5 noites, e ninguém mais faz isso.
   - Também na venda direta e no Airbnb semanal.
   - "Fevereiro em home office": só os dias úteis do mês na Mansão por cerca de R$ 4.250.
3. **Diária avulsa de última hora**, de 7 dias antes até a véspera:
   - vitrine de **Moinhos R$ 400** e **Mansão R$ 350**;
   - escada: +8% a partir da 3ª venda e +15% a partir da 5ª.
4. **"Estique o Carnaval" (10 e 11/02).** Para quem já está hospedado no Carnaval, quarta e quinta por R$ 250 por noite na Moinhos e R$ 220 na Mansão. Oferta por WhatsApp antes da chegada e no check-in.
5. **"Domingo estendido" (14, 21 e 28/02).** Para quem está no sábado, fica o domingo por R$ 250 ou R$ 220, com late checkout na segunda.
6. **Visibilidade:**
   - Booking: tarifa mobile e oferta de última hora com prazo;
   - Villa: colocar "banheira de hidromassagem" nas comodidades;
   - Recanto: recuperar as avaliações, porque o anúncio 7562933 aparece sem nota;
   - links grátis do Google Hotels e anúncios "dias úteis na serra" para SP e interior.
7. **Day use da banheira da Moinhos** (R$ 250-300, das 10h às 18h). É receita extra sem ocupar a noite e não entra na ocupação.

## 3. Resultado esperado nos dias de semana (20 mil sorteios por cenário)

**Moinhos (119 diárias)**

| Cenário | Ocupação (mediana) | ≥ 70% | ≥ 85% | ≥ 95% | Faturamento da semana |
|---|---|---|---|---|---|
| Hoje (só OTA, preço atual) | 15% | 0% | 0% | 0% | R$ 11 mil |
| Só OTA com preço baixo | 38% | 17% | 5% | 0% | R$ 15 mil |
| + estadia longa | 50% | 22% | 9% | 0% | R$ 20 mil |
| + grupos | 61% | 35% | 14% | 0% | R$ 24 mil |
| + visibilidade + extensões | 72% | 54% | 29% | 3% | R$ 28 mil |
| **+ grupos fortes (fechar 1 a 2 blocos)** | **81%** | **70%** | **40%** | **9%** | **R$ 31 mil** |

**Mansão (102 diárias)**

| Cenário | Ocupação (mediana) | ≥ 70% | ≥ 85% | ≥ 95% | Faturamento da semana |
|---|---|---|---|---|---|
| Hoje (só OTA, preço atual) | 8% | 0% | 0% | 0% | R$ 3 mil |
| Só OTA com preço baixo | 15% | 2% | 0% | 0% | R$ 4 mil |
| + estadia longa | 39% | 6% | 1% | 0% | R$ 11 mil |
| + grupos | 51% | 17% | 3% | 0% | R$ 15 mil |
| + visibilidade + extensões | 60% | 30% | 10% | 1% | R$ 17 mil |
| **+ grupos fortes** | **71%** | **51%** | **21%** | **4%** | **R$ 20 mil** |

**100% em todas as noites** tem chance abaixo de 10% na Moinhos e abaixo de 5% na Mansão: o mercado não tem essa demanda em dia de semana. O melhor alcançável, com todas as frentes, fica em cerca de **80% na Moinhos e 70% na Mansão**. Cada grupo fechado é o que mais aproxima dos 100%.

## 4. Resultado do mês (dias de semana + fins de semana a R$ 600 / R$ 550 + Carnaval a R$ 1.000 / R$ 1.244)

| Suíte | Chance de R$ 50 mil | Chance de R$ 60 mil | Faturamento provável do mês |
|---|---|---|---|
| **Moinhos** | **99%** | 92% a 96% | **R$ 78-80 mil** (p10 R$ 62 mil, p90 R$ 91 mil) |
| **Mansão** | **24% a 34%** | 3% a 6% | **R$ 44-46 mil** (p10 R$ 32 mil, p90 R$ 57 mil) |

**Mansão:** a chance de R$ 50 mil sobe com cada bloco fechado com grupo ou estadia longa. Um bloco a mais (30 diárias × R$ 280) soma cerca de R$ 8 mil.

## 5. Quem faz o quê

| Ação | Quem |
|---|---|
| Preço de última hora, escada, estadia de 1 noite em todo dia de semana de fevereiro, Moinhos e Mansão | Skill (PriceLabs e Beds24), com o ok do dono |
| Tarifa de estadia longa na Booking (plano de tarifas no Beds24 ou na extranet) | Dono, com a Skill configurando o que der pelo Beds24 |
| Proposta B2B (PDF e texto de e-mail), lista de alvos, ofertas "Estique o Carnaval" e "Domingo estendido" (WhatsApp) | Skill redige; recepção e dono enviam |
| Comodidade de hidromassagem da Villa, avaliações do Recanto, ofertas da Booking | Dono (extranet) |
| Acompanhamento semanal: a simulação roda de novo com as vendas reais | Skill, na revisão de segunda |

## 6. O que precisa ser liberado (hoje é trava)

1. **Vitrine de dia de semana:** Moinhos R$ 400 (o piso atual é R$ 500 no Genius 1, cerca de R$ 624 na vitrine) e Mansão R$ 350 (cerca de 51% da King Spa 2, contra a regra dos 80%). Só em fevereiro e só nessas duas suítes.
2. **Estadia mínima de 1 noite** em todos os dias de semana de fevereiro nas duas suítes.
3. **Ofertas da Booking** (última hora, mobile, estadia longa) só nessas duas suítes em fevereiro. Hoje são proibidas para a Skill.
4. **Tarifas especiais:** B2B, estadia longa e extensões abaixo do piso.
