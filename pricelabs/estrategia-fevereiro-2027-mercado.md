# Estratégia de fevereiro de 2027 só pelo mercado: Moinhos e Mansão a R$ 50 mil cada

**Pedido do dono (11/12/2026):** "faz uma análise da melhor proposta que podemos ter para conseguir fazer as duas pousadas chegarem nos meus objetivos, independente de trava, independente de outros quesitos, analisando apenas o mercado, de como o mercado está se comportando e de todas as oportunidades que conseguiríamos agariar com a suíte mansão e a suíte moinhos."

**Como foi feito:**
- O Haiku leu o mercado do PriceLabs e fez 20 buscas na Booking.
- A busca dos melhores preços é uma simulação de probabilidade (Monte Carlo) que roda por script, sem custo de IA: `pricelabs/otimizacao-fev-2027.py`.
- A análise e a decisão ficaram com o Opus.
- Os pisos do dono, a Regra G, a regra dos 80% e o mínimo dos anúncios foram ignorados, como pedido. Nada foi gravado.
- "Faturamento" = o que o hóspede paga (Booking: Recanto 0,47 a 0,55 do enviado; Villa 0,44 a 0,52).

## 1. Como o mercado de fevereiro se comporta

| | Semana | Sex e sáb | Carnaval (05-09/02) |
|---|---|---|---|
| Ocupação final do mercado em fev/2026 (PriceLabs) | ~18% | ~33% | ~81% |
| Já vendido para fev/2027 hoje | 6% | 4% | 10% |
| Preço na vitrine (PriceLabs): p25 / mediana / p75 | R$ 458 / 625 / 844 | R$ 519 / 713 / 965 | R$ 555 / 853 / 1.042 |
| Booking, com hidro: p25 / mediana | R$ 276-290 / 382-436 | R$ 508-675 / 690-793 | R$ 1.068 / 1.089 |
| Moinhos hoje na vitrine | R$ 691 | R$ 900 | R$ 1.103 |
| Mansão hoje na vitrine | R$ 527 | R$ 760 | R$ 1.244 |

**Leitura:**
1. **O Carnaval é a única demanda forte do mês** (81% de ocupação no ano passado), e cerca de 88% dela ainda não comprou. A janela está aberta agora.
2. **Fim de semana tem demanda média e compra perto da data** (metade nos últimos 7 dias, pela nossa curva de vendas).
3. **Dia de semana tem demanda fraca** (18%) e se decide em cima da hora (55% na véspera). Preço sozinho tem limite: não existe tanto hóspede querendo vir.
4. **Estamos acima da mediana em quase tudo.** Fora do Carnaval, a Moinhos fica 10% a 26% acima. A Mansão fica 46% acima no Carnaval, mas na média em dia de semana e um pouco acima no fim de semana.

## 2. Melhor preço sem travas (busca em 20 mil cenários por combinação)

| Suíte | Preço ótimo na vitrine (semana / sex-sáb / Carnaval) | Chance de R$ 50 mil, só com preço | Faturamento provável |
|---|---|---|---|
| **Moinhos** | **R$ 400 / R$ 600 / R$ 1.000** | **78%** | R$ 60 mil (~103 diárias) |
| **Mansão** | R$ 400 / R$ 500 / R$ 1.100 | **~0%** | R$ 27 mil (~51 diárias) |

- **Moinhos:** com o preço certo, o mercado já entrega a meta. O ganho está em descer na semana até a faixa das hidro boas (R$ 400) e no fim de semana a R$ 600 (abaixo da mediana de R$ 713).
- **Mansão:** o preço não resolve. Mesmo com 100% de ocupação a preço de mercado, o teto do mês é de R$ 68 a 78 mil. Para R$ 50 mil, ela precisaria de cerca de 70% de ocupação num mês em que o mercado faz 18% na semana. O que falta é **demanda nova**, não desconto.

**Mansão: chance de R$ 50 mil conforme a demanda que trouxermos a mais**

| Demanda extra | Chance | Mediana |
|---|---|---|
| +10% a 40% (ações leves) | 3% | R$ 33 mil |
| +40% a 60% | 10% | R$ 38 mil |
| +60% a 100% | 22% | R$ 43 mil |
| Dobrar a demanda (+100% a 150%) | **38%** | R$ 47 mil |

Moinhos com as ações leves: chance de **93%**, mediana de R$ 70 mil.

## 3. A estratégia (em 3 fases, pela janela de compra do mercado)

### Fase 1: agora até 31/12, vender o Carnaval (metade da meta está aqui)
- **Moinhos a R$ 1.000 na vitrine** (entre a mediana e o p75) e **Mansão a R$ 1.100-1.250**, vendidas como **pacote de 4 noites (05→09)** "Carnaval sem bloquinho, na serra".
  - Esse posicionamento vende o refúgio de quem quer fugir da folia.
  - Escada: +8% a partir da 3ª venda e +15% a partir da 5ª.
- **Oferta antecipada** na Booking (Early 2027 ou Oferta de Antecipação, 10% a 15%) até 31/12. Ela coloca as duas suítes nas listas de ofertas.
- **Pré-venda direta** para a base de hóspedes (WhatsApp e e-mail), com um brinde em vez de desconto (fondue, vinho, late checkout). A reserva direta entra 100%.
- **Marco:** 50% das diárias de Carnaval vendidas até 31/12.
  - Moinhos: 18 diárias, cerca de R$ 15 mil.
  - Mansão: 15 diárias, cerca de R$ 13 mil.

### Fase 2: janeiro, encher os fins de semana de fevereiro
- **Moinhos a R$ 600** e **Mansão a R$ 550**, ambas como o "a partir de" de cada pousada na Booking. Elas aparecem nas faixas de filtro de preço e nas listas ordenadas por preço, que hoje não alcançamos.
- A escada sobe com as vendas; a última unidade fica no preço de hoje.
- Tarifa mobile e "Getaway Deal" da Booking nos fins de semana.
- Anúncio no Instagram e no Facebook para casais da capital e do interior de SP (até 250 km): "Fevereiro na serra a partir de R$ 600".
- Links de reserva grátis do Google Hotels para levar busca ao site, onde a reserva direta entra 100%.

### Fase 3: dias de semana, vender em cima da hora e criar demanda nova
- **Moinhos a R$ 400** e **Mansão a R$ 350-400** de domingo a quinta. **Oferta de última hora** a partir de D-7, porque é quando o mercado compra a semana.
- **Estadia longa** (a maior oportunidade da Mansão): "semana na serra" de domingo a sexta, 5 noites por cerca de R$ 1.500-1.750, e "mês de fevereiro em home office", no Airbnb mensal e na venda direta.
  - Público: casais em trabalho remoto e aposentados.
  - Conta: 3 unidades × 3 semanas × 5 noites = 45 diárias, cerca de R$ 13 mil de demanda que hoje não existe.
- **Day use da Moinhos** (banheira, das 10h às 18h, R$ 250-300) para turistas e moradores em dia de semana: receita extra sem usar a noite.
- **Mini lua de mel e aniversários** de domingo a terça, com decoração (receita extra no pacote).

### Ações de vitrine que valem para o mês todo
- **Villa:** colocar "banheira de hidromassagem" nas comodidades (as King Spa têm), porque hoje ela não aparece nesse filtro. Fotos fortes da varanda da Mansão.
- **Recanto:** o anúncio 7562933 aparece **sem nota** nas buscas, o que derruba a conversão. Vale pedir à Booking a junção das avaliações do anúncio antigo e um mutirão de avaliações com os hóspedes de dezembro.
- **Estadia mínima de 1 noite** em todos os dias de semana e **fim de semana de 2 noites com saída aberta no domingo.**
- **Preço direto igual ao da Booking, com valor agregado** (brinde, late checkout), para não quebrar a paridade de tarifa.

## 4. Resultado esperado e chance de sucesso

| Suíte | Só preço de mercado | Preço + Fases 1 a 3 (demanda +40% a +100%) | Meta realista |
|---|---|---|---|
| **Moinhos** | 78% (mediana R$ 60 mil) | 93% ou mais (mediana R$ 70 mil) | **R$ 50 mil com folga** |
| **Mansão** | ~0% (R$ 27 mil) | 10% a 22% (R$ 38-43 mil); 38% se dobrar a demanda | **R$ 40 mil provável; R$ 50 mil só com estadia longa e venda direta fortes** |

**De onde vem a meta, em faturamento:**

| Origem | Moinhos | Mansão |
|---|---|---|
| Carnaval | ~R$ 24 mil (80% a R$ 1.000) | ~R$ 24 mil (90% a R$ 1.244) |
| Fins de semana | ~R$ 18 mil (85% a R$ 600) | ~R$ 12 mil (85% a R$ 550) |
| Dias de semana | ~R$ 12 mil (30% a R$ 400) | ~R$ 13 mil (estadias longas) + R$ 2-3 mil avulsas |
| **Total** | **R$ 54 mil** | **R$ 51-52 mil** |

## 5. Riscos
- **Canibalização no Recanto:** com a Moinhos a R$ 400-600, parte de quem compraria as Panorâmicas desce para ela. A estimativa líquida ainda é positiva (+R$ 1,6 mil a 4,4 mil no mês), e a escada fecha a diferença conforme a Moinhos vende.
- **Imagem de preço:** boutique a R$ 400 em dia de semana. A mitigação é tratar como oferta de última hora e estadia longa, não como preço de tabela.
- **Ofertas da Booking** baixam o valor pago (10% a 15%). Por isso entram só como gatilho de visibilidade, com prazo.
- **O modelo depende** da ocupação de partida e da elasticidade sorteadas. A cada semana, a simulação roda de novo com as vendas reais e o preço é corrigido.

## 6. Acompanhamento semanal (carteira de faturamento de fevereiro)

| Até | Moinhos | Mansão |
|---|---|---|
| 31/12 | R$ 15 mil | R$ 13 mil |
| 15/01 | R$ 25 mil | R$ 22 mil |
| 31/01 | R$ 38 mil | R$ 32 mil |
| 15/02 | R$ 46 mil | R$ 42 mil |
| 28/02 | R$ 50 mil+ | R$ 50 mil (meta) / R$ 40 mil (realista) |
