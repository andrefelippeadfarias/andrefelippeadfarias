# Concorrência nas noites de semana de 08 a 15/12 — Recanto dos Moinhos e Villa Dolce Amore

Medido em 30/11/2026, ~15h BRT, só leitura. Booking: 18 chamadas, 2 adultos, 1 quarto, BRL. PriceLabs: `get_listing_neighborhood_market` do listing 350362___722805. Nossos enviados e ocupação: calendários das 10:54 em `(rascunho da sessão) c3011/rec_<Q>.json`.

## 1. O que muda decisão (5 achados)

1. **Recanto não vende 1 noite com entrada em 09/12 (qua) e 14/12 (seg) na Booking.** `room_search` 09→10/12 voltou sem nenhum quarto; 09→11 e 10→11 voltaram com os 4 tipos. Causa: estadia mínima 2 nessas noites (`ov_Q7.json`, `ov_Double.json`: min_stay 2 em 07, 09, 11, 12, 14 e 16/12). O mercado está em 8-17% de ocupação nessas noites e nós recusamos a reserva de 1 noite.
2. **Na Villa, o fator público real do plano legítimo é 0,637 também em dia de semana.** O "0,38-0,54" vem só dos dois planos que o dono vai tirar (432138662 e 419782010), que têm preço próprio e não acompanham o enviado. Medido em 8 pontos (seção 5).
3. **Tirar os planos sem baixar o enviado encarece a Villa de 15% a 63%.** Em 10/12: King Spa 7 de R$ 695 para R$ 999 (+44%), King Spa 2 de R$ 605 para R$ 987 (+63%), Balcony de R$ 549 para R$ 882 (+61%). Em 15/12: +15% a +18%. Como o PriceLabs recusa gravar por data nos 3 quartos da Villa, a decisão 4 precisa de um caminho para baixar o enviado antes (tela do PriceLabs pelo dono, ou base/mínimo do anúncio).
4. **Os dois planos suspeitos vendem 1 noite onde o mínimo é 2.** Em 09→10/12 a Villa aparece só com eles; o plano legítimo (445484962) some. Eles furam a estadia mínima além do preço.
5. **O piso de R$ 500 no Genius 3 já deixa o Recanto acima do p65 dos comparáveis diretos** em todas as noites, menos domingo 13/12. Casa Redonda, Geada e DOM estão em R$ 417-435 por noite com hidro (estimado), contra R$ 741-858 nossos na vitrine. Descer de 1.466 para o piso (1.220) baixa o público de R$ 858 para R$ 714 (−17%), mas não muda nossa posição nesta amostra.

## 2. Tabela por estadia — concorrentes (Booking, café incluído)

Amostra: Casa Redonda, Geada, DOM, Lavandas, Matsubara, Ascona, L.A.H., Champet; Murano a partir de 10/12. Casa Regaleira não voltou.
- "Menor quarto" = preço do cartão da busca, medido.
- "Com hidro" = menor quarto × `r_hidro` de `pricelabs/pesquisa-booking/concorrentes.json` (calibração de 19/11; DOM e Matsubara sem medida, usei o padrão 1,252). **É estimativa.**
- A busca devolve no máximo 10 hotéis e o filtro de hidro é do hotel, não do quarto; por isso n = 8-9. A amostra é pequena.

| Estadia | n | Menor quarto p25 / p50 / p75 / p90 | Com hidro (est.) p25 / p50 / p65 / p75 / p90 | Observação |
|---|---|---|---|---|
| 08→09 (ter) | 8 | 338 / 358 / 523 / 832 | 410 / 428 / 502 / 682 / 1.148 | |
| 09→10 (qua) | 8 | 338 / 358 / 523 / 832 | 410 / 428 / 502 / 682 / 1.148 | preços idênticos a 08 |
| 10→11 (qui) | 9 | 347 / 360 / 696 / 1.104 | 417 / 435 / 657 / 1.060 / 1.242 | entra Murano (1.092) |
| 13→14 (dom) | 8 | 426 / 588 / 830 / 1.275 | 514 / 716 / 977 / 1.098 / 1.451 | DOM sem vaga para 1 noite; Geada 742 (era 356); L.A.H. 1.701; Casa Redonda 480 |
| 14→15 (seg) | 9 | 347 / 360 / 696 / 1.058 | 417 / 435 / 657 / 1.060 / 1.218 | |
| 15→16 (ter) | 9 | 347 / 360 / 696 / 1.058 | 417 / 435 / 657 / 1.060 / 1.218 | |
| 13→16 (3 noites, por noite) | 9 | 399 / 466 / 696 / 1.127 | 464 / 556 / 690 / 1.060 / 1.270 | |

Por hotel, menor quarto com café por noite (08-10 e 14-15): Ascona 254; Matsubara 309 (319 em 14/12); DOM 347; Geada 356; Casa Redonda 360; Champet 466; Lavandas 696; Murano 1.092; L.A.H. 1.150 (1.050 em 14-15).
Com hidro estimado: Ascona 342; Matsubara 387; Casa Redonda 417; Geada 420; DOM 435; Champet 556; Lavandas 1.060; Murano 1.214; L.A.H. 1.238-1.356.

Conferência com filtro de hidromassagem (08→09, 10 primeiros da cidade, menor preço de qualquer plano): 166 / 263 / 290 / 309 / 480 / 520 / 554 / 627 / 696 / **741 (Recanto)**. Mediana ≈ R$ 500; o Recanto é o mais caro dos 10.

## 3. Nossas pousadas — vagas e preços medidos

### Recanto (id Booking 7562933)

Fatores sobre o enviado, iguais nos 4 quartos (medidos em 08, 10, 09→11 e 13→16):
- **0,585** — cartão da busca, menor preço (08/12: 741,20 ÷ 1.267). Confirma o fator conhecido.
- **0,663** — lista de tarifas, sem café, cancelamento grátis.
- **0,700** — com café, não reembolsável.
- **0,722** — com café, cancelamento grátis.
- A lista de tarifas fica ~11,8% acima do cartão da busca; não identifiquei o desconto que explica (hipótese: tarifa de celular ou promoção segmentada). Com café no nível da vitrine seria ≈ 0,637 (estimativa).

| Noite | Vagas (livres/16) | Moinhos enviado | Vitrine 0,585 | Sem café 0,663 | Com café flex 0,722 | Genius 3 (× 0,41) |
|---|---|---|---|---|---|---|
| 08 (ter) | 14 | 1.267 | 741 (medido) | 840 (medido) | 915 (medido) | 519 |
| 09 (qua) | 16 | 1.466 | 858 | 972 (só em 2 noites) | 1.058 | 601 |
| 10 (qui) | 15 | 1.466 | 858 | 972 (medido) | 1.058 (medido) | 601 |
| 13 (dom) | 13 | 1.466 | 858 | 972 | 1.058 | 601 |
| 14 (seg) | 13 | 1.466 | 858 | 972 | 1.058 | 601 |
| 15 (ter) | 15 | 1.267 | 741 | 840 | 915 | 519 |
| 13→16, por noite | — | 1.400 | 819 | 928 (medido: 2.783,94) | 1.010 (medido: 3.031,39) | 574 |

Outros quartos em 10/12 (sem café / com café flex, medidos):
- Panorâmica I (enviado 1.613): 1.069 / 1.164.
- Panorâmica II (1.526): 1.012 / 1.102.
- Afrodite (1.940): 1.286 / 1.401.

Em 13→16: Panorâmica I 2.806 / 3.056 e Panorâmica II 2.804 / 3.054 (totais de 3 noites); Afrodite fora (vendida em 13-14).
Noites-quarto livres nas 6 noites: **86 de 96**.

### Villa (id Booking 14824789)

| Noite | Vagas (livres/15) | King Spa 7: env. → plano 432 / plano 419 / legítimo | King Spa 2 | Balcony |
|---|---|---|---|---|
| 08 (ter) | 11 | 1.376 → não medido | 1.562 → não medido | 1.321 → 549 (cartão da busca) |
| 09 (qua) | 11 | 1.732 → 695 / 762 / não aparece | 1.689 → 605 / 715 / — | 1.460 → 549 / 667 / — |
| 10 (qui) | 11 | 1.569 → 695 / 762 / 999 | 1.549 → 605 / 715 / 987 | 1.384 → 549 / 667 / 882 |
| 13 (dom) | 7 (suspeita) | 1.169 → não medido | lotado (lote suspeito) | 1.016 → 597 |
| 14 (seg) | 6 (suspeita) | lotado (lote suspeito) | lotado (lote suspeito) | 965 → 540 |
| 15 (ter) | 10 (suspeita) | 1.110 → 601 / 856 / 707 | 1.105 → 605 / 802 / 704 | 965 → 525 / 749 / 615 |
| 13→16, total | — | sem vaga | sem vaga | 2.946 → 1.662 / 2.246 / 1.877 |

Todas as tarifas da Villa vêm com café. Noites-quarto livres nas 6 noites: **56 de 90**, mas 13-15/12 estão nos lotes suspeitos e a ocupação pode ser falsa.

## 4. Percentil de cada pousada (contra "com hidro, estimado")

| Estadia | Recanto Moinhos, vitrine | Villa King Spa, plano 432 | Villa King Spa, legítimo | Villa Balcony, plano 432 (contra menor quarto) |
|---|---|---|---|---|
| 08 | 741 → p75 | — | — | 549 → p75 |
| 09 | 858 → p75 | 605 → p75 | — | 549 → p75 |
| 10 | 858 → p67 | 605 → p67 | 987 → p67 | 549 → p67 (legítimo 882 → p78) |
| 13 | 858 → p50 | — | — | 597 → p50 |
| 14 | 858 → p67 | — | — | 540 → p67 |
| 15 | 741 → p67 | 601 → p67 | 704 → p67 | 525 → p67 (legítimo 615 → p67) |
| 13→16 | 819 → p67 | — | — | 554 → p67 (legítimo 626 → p67) |

A amostra tem um buraco entre ~R$ 560 e ~R$ 1.060: 5 a 6 hotéis abaixo, 3 acima. Qualquer preço nosso entre 560 e 1.060 dá o mesmo percentil, então baixar dentro dessa faixa não muda a posição. Só ganha posição quem chega perto de R$ 420-560.

## 5. Fator público medido da Villa por quarto (público ÷ enviado)

| Quarto | Plano legítimo 445484962 | Plano 432138662 | Plano 419782010 |
|---|---|---|---|
| King Spa 7 | **0,637** (10/12: 999,45 ÷ 1.569; 15/12: 707,07 ÷ 1.110) | 0,40 (09) · 0,44 (10) · 0,54 (15) | 0,44 (09) · 0,49 (10) · 0,77 (15) |
| King Spa 2 | **0,637** (10/12: 986,71 ÷ 1.549; 15/12: 703,89 ÷ 1.105) | 0,36 (09) · 0,39 (10) · 0,55 (15) | 0,42 (09) · 0,46 (10) · 0,73 (15) |
| Balcony | **0,637** (10/12, 15/12 e 13→16: 1.876,60 ÷ 2.946) | 0,42 (08) · 0,38 (09) · 0,40 (10) · 0,59 (13) · 0,56 (14) · 0,54 (15) | 0,46 (09) · 0,48 (10) · 0,78 (15) |

- O plano 432 tem valores quase fixos: King Spa 2 em R$ 604,56 em 09, 10 e 15/12; Balcony em R$ 548,68 em 08, 09 e 10/12; King Spa 7 em R$ 695,37 em 09 e 10/12.
- Em 15/12 o plano 419 fica acima do legítimo; em 09-10/12 fica abaixo.
- O Genius 3 sobre esses planos não foi medido (a ferramenta mostra preço sem login).

## 6. Público para p50 / p65, com enviado e Genius 3

Alvo = percentil "com hidro, estimado". Enviado = alvo ÷ 0,637 (Villa medido; Recanto com café na vitrine, estimado). Genius 3 nominal: Recanto enviado × 0,41; Villa enviado × 0,53.

| Estadia | Alvo p50 → enviado → G3 Recanto / G3 Villa | Alvo p65 → enviado → G3 Recanto / G3 Villa |
|---|---|---|
| 08, 09 | 428 → 672 → 276 / 356 | 502 → 788 → 323 / 418 |
| 10, 14, 15 | 435 → 683 → 280 / 362 | 657 → 1.031 → 423 / 546 |
| 13 (dom) | 716 → 1.124 → 461 / 596 | 977 → 1.534 → 629 / 813 |
| 13→16, por noite | 556 → 873 → 358 / 463 | 690 → 1.083 → 444 / 574 |

**Comparação com o piso (R$ 500 no Genius 3):**
- **Recanto (piso ≈ 1.220 enviado → vitrine R$ 714):** p50 e p65 ficam abaixo do piso em todas as noites, menos o p65 de domingo 13/12 (1.534, acima do enviado atual de 1.466). O máximo dentro do piso é levar as noites de 1.466 para 1.220 (−16,8%): 09, 10, 13 e 14 no Moinhos; 08 e 15 já estão em 1.267, 3,7% acima do piso. Panorâmica I está em 1.273-1.613, Panorâmica II em 1.272-1.526, Afrodite em 1.540-1.940.
- **Villa, suítes com banheira (piso ≈ 943 enviado → público legítimo R$ 601):** o p50 fica abaixo do piso em todas as noites, menos domingo 13/12. O p65 cabe no piso em 10, 14 e 15/12 (enviado 1.031) e em 13→16 (1.083), contra 1.105-1.569 hoje. King Spa 7 e King Spa 2 de 13 a 15/12 já estão em 1.105-1.169.
- **Coincidência a conferir:** em 15/12 o plano 432 vende a King Spa 7 a R$ 601 e a King Spa 2 a R$ 605, que é o público do piso (943 × 0,637 = 601). Se o Genius 3 incidir sobre esse plano (não medido), o hóspede paga ≈ R$ 500 ou menos.
- **Balcony (Regra G, sem piso):** legítimo hoje em R$ 615 (15/12) e R$ 882 (10/12). Para ficar no nível em que vende hoje pelo plano 432 (≈ R$ 549), o enviado seria ≈ 860.

## 7. Leitura de demanda

- **Calendário (`dados/sazonalidade.json`):** 22/11 a 17/12, dom-qui, nível "muito baixa", faixa-alvo "baixo", estadia mínima 1, antecedência 7 dias. Natal FLMA tem programação de sexta a domingo até 20/12. Férias escolares começam em 19/12, fora da janela. Nenhum feriado registrado entre 08 e 15/12.
- **Domingo 13/12 é a única noite com sinal de demanda:** DOM sem vaga para 1 noite, Geada esgotou o quarto barato (356 → 742), L.A.H. subiu de 1.150 para 1.701, Casa Redonda de 360 para 480. Não baixaria 13/12 na mesma medida das outras.
- **Ocupação do mercado (PriceLabs, fonte Airbnb, 350 anúncios vizinhos; categorias "−1" com 144 e "1" com 139 anúncios, rótulos do próprio retorno):**

| Noite | Ocupação hoje (cat −1 / cat 1) | Mesma data, ano passado (final) | Mesma antecedência, ano passado | Novas reservas |
|---|---|---|---|---|
| 08 | 16,4% / 18% | 17,1% / 25% | 8,6% / 10% | 2,6% / 10% |
| 09 | 14,7% / 8% | 13,2% / 24,1% | 6,6% / 12,1% | 1,7% / 1% |
| 10 | 17,1% / 8% | 18,5% / 23,3% | 10,8% / 15% | 0,9% / 1% |
| 13 | 18,8% / 12,1% | 24,3% / 31% | 15,7% / 8,6% | 3,4% / 2,8% |
| 14 | 17,9% / 9,3% | 13,8% / 31,7% | 10,8% / 6,7% | 1,7% / 0,9% |
| 15 | 14,5% / 8,4% | 23,3% / 20,4% | 9,6% / 5,6% | 1,7% / 0,9% |

- O mercado deve fechar essas noites em ~15-30% (estimativa pelo ano passado). O ritmo está à frente do ano passado na categoria −1, mas a base é mínima.
- Preço de mercado no mesmo retorno (Airbnb, tipos diferentes dos nossos): p50 R$ 447-506, p75 R$ 756, p90 R$ 950-1.000; mediana do que foi reservado R$ 556-728.
- **Nós contra o mercado:** Recanto com 0% a 19% de ocupação (08: 2/16; 09: 0/16; 10: 1/16; 13 e 14: 3/16; 15: 1/16), abaixo ou no nível do mercado. Villa com 27% em 08-10 (4/15) e 33-60% em 13-15, estes últimos dentro dos lotes suspeitos.
- **Conclusão:** demanda rasa e concorrência direta com hidro a R$ 420-560. Com 86 noites-quarto livres no Recanto, as alavancas por ordem de efeito são: (1) liberar 1 noite em 09 e 14/12; (2) levar as noites de 1.466 ao piso de 1.220, menos domingo 13; (3) venda direta com tabela, porque na Booking o piso não chega ao p65; (4) na Villa, coordenar a retirada dos planos com a queda do enviado para ≈ 1.031-1.092 nas suítes com banheira.

## 8. Limites desta medição

- Amostra de 8-9 comparáveis nomeados; `r_hidro` é estimativa de 19/11, não medi quarto a quarto dos concorrentes hoje.
- Genius 3 não foi medido (preços sem login); usei os fatores nominais 0,41 e 0,53.
- Recanto 14→15 e 15→16 e Villa 08, 13 e 14 não tiveram `room_search` próprio: valores vêm do fator medido, do cartão da busca e da decomposição de 13→16.
- Nada foi gravado em PriceLabs, Beds24, Booking ou no repositório.