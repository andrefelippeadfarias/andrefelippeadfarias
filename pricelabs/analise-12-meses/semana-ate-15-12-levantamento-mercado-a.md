# Concorrência nas noites de semana, 30/11 a 07/12 — Recanto e Villa

Medido em 30/11/2026, ~15h10-15h30 BRT. Nada foi gravado.

## Leitura principal

1. **O Recanto já está abaixo da mediana do mercado de hoje a quinta, e mesmo assim não vende.** De D0 a D3 a Booking mostra as suítes a R$ 394-486 (lista), cerca de 0,31-0,33 do enviado, e não os 0,585 que a skill usa. O Beds24 tem o mesmo preço do PriceLabs (price1 lido às 15h03), então o desconto extra de ~47% está na Booking.
2. **O piso do dono (R$ 500 no Genius 3) está furado na prática de 30/11 a 03/12.** No Recanto o Genius 3 sai por ~R$ 275-340 (estimativa); a reserva real do Moinhos em 01/12 a R$ 351 confirma a ordem de grandeza. Na Villa, a King Spa 2 em 01/12 sai por ~R$ 384 (estimativa).
3. **A partir de D6 o Recanto volta ao fator cheio e fica caro.** Domingo 06/12: R$ 1.077-1.309 por noite, contra R$ 704 (Casa Redonda) e R$ 876 (Geada) com hidro. Quem olha com antecedência vê 2,4 vezes o preço de última hora.
4. **Segunda e quarta o Recanto quase some da busca de 1 noite** (mínimo de 2 noites): 30/11 e 02/12 só aparece a Panorâmica II; 07/12 não aparece. Os 8 concorrentes aparecem para 1 noite em todos os dias medidos, salvo quando esgotados.
5. **Villa: em 03/12 e 07/12 só existem as duas tarifas que o dono vai tirar** (432138662 e 419782010). Sem elas, se a tarifa base voltar a 0,637, a King Spa 7 pula de R$ 639-659 para ~R$ 999-1.094 (estimativa). A decisão 4 precisa vir com a redução do enviado no mesmo dia.
6. **O mercado de semana é fraco para todos:** 20-26% de ocupação (PriceLabs). Recanto e Villa estão na mesma faixa.

## Método e limites

- **Booking:** 18 chamadas, 2 adultos, BRL, sem login. 1 busca geral com filtro de hidromassagem, 7 buscas por nome com café (8 concorrentes + as nossas) e 10 `room_search` (5 Recanto, 5 Villa).
- **Amostra pequena:** 7-8 concorrentes por noite (Casa Redonda, Geada, DOM, Lavandas, Matsubara, Ascona, Murano, L.A.H.). Os percentis são indicativos.
- **Preço com hidro dos concorrentes é estimativa:** menor quarto com café × razão do quarto com hidro.
  - Casa Redonda 1,467 e DOM 1,577: medidas em 15/12 (`concorrencia-e-growth.md`).
  - Geada 1,181, Lavandas 1,522, Ascona 1,345, Murano 1,111, L.A.H. 1,179: `concorrentes.json`.
  - Matsubara 1,252: padrão.
- **Mercado em dois blocos:** barato (R$ 325-550) e premium (R$ 1.060-1.360). O p65 cai no vão entre eles e é instável.
- **Busca geral com filtro (01/12):** devolveu só 10 propriedades, com hidro como comodidade do hotel e não do quarto. Mediana dos 9 outros: R$ 627. Não serve para percentil de quarto.
- **Lista × página do Recanto:** a página de quartos mostra 13,3% a mais que a lista (R$ 470,96 contra R$ 415,55). Provável taxa incluída no total, não confirmada. Na Villa os dois valores são iguais. Comparei tudo pelo preço de lista.
- **Genius 3:** não medido (sem login). Estimado como público × 0,70 no Recanto (0,41 ÷ 0,585) e × 0,832 na Villa (0,53 ÷ 0,637).
- **Beds24:** minha leitura deu 401. Usei a leitura das 15h03 em `(rascunho da sessão) inv/cal_350362.json` e `(rascunho da sessão) inv/cal_350364.json`.

## 1. Mercado por estadia (por noite, com café)

Menor quarto de cada hotel na busca por nome; "esg." = não apareceu.

| Hotel (nota) | 30/11 seg | 01/12 ter | 02/12 qua | 03/12 qui | 06/12 dom | 07/12 seg | 06→09 (3 n) |
|---|---|---|---|---|---|---|---|
| Ascona (8,9) | 219 | 241 | 241 | 241 | 241 | 241 | 241 |
| Matsubara | 270 | 260 | 270 | 276 | 397 | 406 | 371 |
| DOM (9,3) | 347 | 347 | 347 | 347 | esg. | 347 | 442 |
| Geada (9,6) | esg. | esg. | esg. | 356 | 742 | 356 | 376 |
| Casa Redonda (9,2) | 360 | 360 | 360 | 360 | 480 | 360 | 400 |
| Lavandas (9,7) | 696 | 696 | 696 | 696 | 696 | 696 | 696 |
| Murano (9,7) | 959 | 1.092 | 1.092 | 1.092 | 1.092 | 1.092 | 1.092 |
| L.A.H. (9,8) | 1.050 | 1.050 | 1.050 | 1.050 | 1.150 | 1.150 | 1.150 |
| **Com vaga** | 7 de 8 | 7 de 8 | 7 de 8 | 8 de 8 | 7 de 8 | 8 de 8 | 8 de 8 |
| **Recanto (lista, café)** | 486 | 416 | 481 | 476 | 1.003 | não aparece | 895 |
| **Villa (menor quarto)** | 370 (Balcony) | 462 (King Spa 2) | 462 (quarto não identificado) | 532 (Balcony) | 437 (Balcony) | 525 (Balcony) | 533 (Balcony) |

Quarto com hidro, estimado (R$ por noite):

| Estadia | n | p25 | p50 | p65 | p75 | p90 | Recanto (percentil) | King Spa da Villa (percentil) | Balcony (percentil) |
|---|---|---|---|---|---|---|---|---|---|
| 30/11 | 7 | 433 | 548 | 1.008 | 1.062 | 1.134 | 486 (29) | esgotada | 370 (29) |
| 01/12 | 7 | 427 | 548 | 1.008 | 1.137 | 1.223 | 416 (29) | 462 (29) | 517 (29) |
| 02/12 | 7 | 433 | 548 | 1.008 | 1.137 | 1.223 | 481 (29) | não medida | não medida |
| 03/12 | 8 | 402 | 538 | 829 | 1.098 | 1.221 | 476 (38) | 605 (62) | 532 (50) |
| 06/12 | 7 | 600 | 876 | 1.041 | 1.137 | 1.270 | 1.003 (57) | não medida | 437 (14) |
| 07/12 | 8 | 487 | 538 | 829 | 1.098 | 1.256 | fora da busca | 659 (62) | 525 (38) |
| 06→09 | 8 | 459 | 642 | 897 | 1.098 | 1.256 | 895 (62) | 671 (50) | 533 (38) |

## 2. Nossos preços por quarto

**Recanto** (página de quartos, total com encargos; R$ por noite):

| Estadia | Quarto (livres) | Sem café | Com café | Café + estacionamento | Enviado | Fator sem café / com café |
|---|---|---|---|---|---|---|
| 30/11 (D0) | Panorâmica II (1) | 522 | 550 | 568 | 1.495 | 0,349 / 0,368 |
| 01/12 (D1) | Moinhos (6) | 446 | 471 | 486 | 1.279 | 0,349 / 0,368 |
| 01/12 (D1) | Panorâmica I (5) | 449 | 474 | 489 | 1.288 | 0,349 / 0,368 |
| 02/12 (D2) | Panorâmica II (2) | 516 | 545 | 562 | 1.479 | 0,349 / 0,368 |
| 06/12 (D6) | Moinhos (4) | 1.077 | 1.137 | 1.173 | 1.630 | 0,661 / 0,698 |
| 06/12 (D6) | Panorâmica I (3) | 1.086 | 1.146 | 1.182 | 1.643 | 0,661 / 0,698 |
| 06/12 (D6) | Afrodite (1) | 1.309 | 1.381 | 1.425 | 1.980 | 0,661 / 0,698 |
| 06/12 (D6) | Panorâmica II (2) | 1.083 | 1.143 | 1.179 | 1.638 | 0,661 / 0,698 |
| 06→09 | Moinhos (4) | 961 | 1.015 | 1.047 | 4.363 (soma) | 0,661 |
| 06→09 | Panorâmica I (3) | 1.034 | 1.091 | 1.126 | 4.692 | 0,661 |
| 06→09 | Afrodite (1) | 1.247 | 1.316 | 1.358 | 5.660 | 0,661 |
| 06→09 | Panorâmica II (2) | 995 | 1.050 | 1.083 | 4.516 | 0,661 |

- **30/11 e 02/12:** Moinhos e Panorâmica I não aparecem para 1 noite (mínimo 2).
- **03/12:** só o preço de lista, R$ 476 com café (= Moinhos R$ 1.466 × 0,325).
- **Fator de lista:** 0,308 sem café e 0,325 com café de D0 a D3; 0,616 com café em D6.
- **Planos de tarifa na Booking:** 332484307 em 30/11 e 01/12; 378605968 e 447653867 de 02/12 em diante. O desconto de última hora aparece nos dois primeiros.

**Villa, fator público medido por quarto** (página de quartos, com café; tarifa mais barata | tarifa seguinte):

| Estadia | King Spa 7 (40 m²) | King Spa 2 (31 m²) | Balcony | Planos |
|---|---|---|---|---|
| 30/11 (D0) | esgotada (lote suspeito) | esgotada | R$ 370 ÷ 1.308 = **0,283** | 447656299 |
| 01/12 | R$ 593 ÷ 1.391 = **0,426** \| R$ 886 = 0,637 | R$ 462 ÷ 1.346 = **0,343** \| R$ 725 = 0,539 | R$ 517 ÷ 1.206 = **0,429** \| R$ 768 = 0,637 | 447656299 |
| 03/12 | R$ 639 ÷ 1.569 = **0,407** \| R$ 739 = 0,471 | R$ 605 ÷ 1.549 = **0,390** \| R$ 677 = 0,437 | R$ 532 ÷ 1.384 = **0,385** \| R$ 616 = 0,445 | 432138662 \| 419782010 |
| 06/12 | não medida (1 livre) | esgotada | R$ 437 ÷ 686 = 0,637 (lista) | — |
| 07/12 | R$ 659 ÷ 1.717 = **0,384** \| R$ 762 = 0,444 | esgotada | R$ 525 ÷ 1.486 = **0,353** \| R$ 667 = 0,449 | 432138662 \| 419782010 |
| 06→09 | R$ 671/noite ÷ 4.751 = **0,424** \| 0,481 | esgotada | R$ 533/noite ÷ 3.493 = **0,457** \| 0,573 | 432138662 \| 419782010 |

- **Faixa do fator público da Villa em dia de semana:** 0,28 a 0,46, contra 0,637 nominal.
- **Regra G furada em 01/12:** a Balcony (R$ 517, sem banheira) está 12% acima da King Spa 2 (R$ 462).
- **Balcony × vizinha:** a R$ 517-532 custa o mesmo que a suíte com hidro da Casa Redonda (R$ 528, nota 9,2). Está 0 de 6 vendida em todas as noites de semana.

## 3. Público para ficar no p50 e no p65

| Alvo (1 noite, seg-qui) | Público | Recanto: enviado no fator nominal (0,616 com café) | Recanto: enviado no fator de hoje (0,325) | Genius 3 Recanto (est.) | Villa: enviado a 0,637 | Villa: enviado a ~0,42 (medido) | Genius 3 Villa (est.) |
|---|---|---|---|---|---|---|---|
| p50 | R$ 538-548 | R$ 873-890 | R$ 1.656-1.686 | R$ 377-384 | R$ 845-860 | R$ 1.281-1.305 | R$ 448-456 |
| p65 | R$ 829-1.008 | R$ 1.346-1.637 | R$ 2.552-3.103 | R$ 581-706 | R$ 1.302-1.583 | R$ 1.975-2.401 | R$ 690-839 |
| Domingo 06/12, p50 | R$ 876 | R$ 1.423 | — | R$ 614 | R$ 1.376 | R$ 2.087 | R$ 729 |
| Domingo 06/12, p65 | R$ 1.041 | R$ 1.690 | — | R$ 729 | R$ 1.635 | R$ 2.479 | R$ 866 |
| 06→09, p50 | R$ 642 | R$ 1.042 | — | R$ 449 | R$ 1.008 | R$ 1.529 | R$ 534 |
| 06→09, p65 | R$ 897 | R$ 1.456 | — | R$ 628 | R$ 1.408 | R$ 2.135 | R$ 746 |

**Contra o piso do dono:**
- **p50 de segunda a quinta fica abaixo do piso nas duas pousadas** (Genius 3 de R$ 377-456, menos que R$ 500). O enviado nominal de R$ 845-890 fica abaixo dos pisos de R$ 1.220 (Recanto) e R$ 943 (Villa).
- **No piso, o público nominal é ~R$ 714 sem café / R$ 751 com café no Recanto e R$ 601 na Villa.** Isso cai logo acima do bloco barato (percentil ~57-62 da amostra): acima de Casa Redonda e DOM (R$ 528-548) e abaixo de Lavandas (R$ 1.060).
- **p65 fica acima do piso** em todos os casos.
- **Domingo:** p50 e p65 ficam acima do piso. O Recanto enviado hoje (R$ 1.630-1.643) está entre os dois.
- **06→09:** o p50 fica abaixo do piso no Recanto (Genius 3 R$ 449) e acima na Villa (R$ 534).
- **Hoje, de D0 a D3,** os enviados do Recanto (R$ 1.279-1.495) já mostram público abaixo do p50 por causa do desconto da Booking. Baixar mais o enviado nessas noites afunda o Genius 3 ainda mais abaixo do piso.

## 4. Ocupação do mercado (PriceLabs, vizinhança, listagens de 1 quarto, fonte Airbnb)

| Noite | Entorno do Recanto (139) | Final do ano passado | Mediana reservada | Entorno da Villa (193) | Mediana reservada | Recanto (vendidas/16) | Villa (vendidas/15) |
|---|---|---|---|---|---|---|---|
| 30/11 | 26% | 26% | R$ 548 | 31% | R$ 411 | 4 (25%) | 8 (inclui lote suspeito) |
| 01/12 | 24% | 28% | R$ 642 | 23% | R$ 450 | 5 (31%) | 3 (20%) |
| 02/12 | 22% | 18% | R$ 595 | 24% | R$ 409 | 2 (13%) | 3 (20%) |
| 03/12 | 20% | 16% | R$ 673 | 22% | R$ 456 | 3 (19%) | 3 (20%) |
| 06/12 | 13% | 30% | R$ 345 | 21% | R$ 411 | 6 (38%) | 9 (lote suspeito) |
| 07/12 | 19% | 27% | R$ 506 | 22% | R$ 503 | 4 (25%) | 7 (King Spa 7 suspeita) |

- O mercado reserva a R$ 410-670 nessas noites. O p50 da vizinhança (1 quarto) é R$ 440-545 e o p75 é R$ 550-710.
- Domingo 06/12 está atrasado no mercado (13% agora, 30% no fim do ano passado): ainda há demanda por vir.
- Nossas vendidas vêm de `rec_<Q>.json` (10:54).

## 5. O que os concorrentes que vendem fazem

- **Aceitam 1 noite todo dia.** Os 8 aparecem em todas as buscas de 1 noite, salvo esgotados. Nós exigimos 2 noites em segunda e quarta.
- **Preço fixo e baixo de segunda a quinta.** Casa Redonda R$ 360, DOM R$ 347, Lavandas R$ 696, Murano R$ 1.092 e Ascona R$ 241 repetem o mesmo valor em todas as noites. Não fazem liquidação de última hora; o preço de D0 é o mesmo de D7.
- **Sobem só no domingo.** Casa Redonda +33% (R$ 480), Geada +109% (R$ 742), Matsubara +45% (R$ 397), L.A.H. +10%.
- **Quem esgota é o barato com nota alta.** Geada (9,6; R$ 356) esgotou 30/11 a 02/12; DOM (9,3; R$ 347) esgotou o domingo 06/12.
- **Quarto de entrada sem hidro como isca.** O quarto com hidro custa 18% a 58% a mais (R$ 420-548). No Recanto todas têm hidro; na Villa a "isca" (Balcony) custa o mesmo que a King Spa.
- **3 noites (06→09):** Casa Redonda R$ 400 por noite (soma exata das diárias, sem desconto), Geada R$ 376, DOM R$ 442. Recanto R$ 961-1.034; King Spa 7 da Villa R$ 671.
- **Café incluído em todas as tarifas deles.** A menor tarifa do Recanto é sem café.

## 6. Pontos para a decisão

- **Recanto, D0-D3:** o desconto de ~47% é novo em tamanho (o registro tinha 0,556 até 7 dias). O dono precisa conferir na extranet qual promoção está ativa; a skill não mexe em promoção. Com ele, o piso de R$ 500 só se cumpre com enviado de ~R$ 2.300 (estimativa: 500 ÷ 0,70 ÷ 0,308).
- **Recanto, 06-10/12:** é onde o preço está fora do mercado (percentil 57-62, nota 8,4 contra 9,2-9,6 dos vizinhos baratos). O piso permite descer o público até ~R$ 714-751.
- **Villa:** combinar o dia da retirada dos planos 432138662 e 419782010. Para manter a King Spa em R$ 640-660 no fator 0,637, o enviado seria ~R$ 1.005-1.035 (acima do piso de R$ 943; Genius 3 ~R$ 533-549, estimativa).
- **Balcony:** para competir com o quarto de entrada dos vizinhos (R$ 347-360), o público teria de ficar em ~R$ 360-420. Em 30/11 já está a R$ 370 e seguia sem venda às 15h.
- **Mínimo de 2 noites em segunda e quarta** tira o Recanto da busca de 1 noite. É regra do dono (04/11); só ele libera.
