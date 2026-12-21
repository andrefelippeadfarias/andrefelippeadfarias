# Plano de faturamento máximo (21/12/2026)

Pedido do dono (21/12, ~20h, literal): "Revise todo nosso plano e faça termos uma lotação ideal com um faturamento máximo . Para que tenhamos sempre uma boa performance de precificação e lotação priorizando faturamento do padrão do nosso hotel. Revise tudo que estamos fazendo e verifique qual será o melhor caminho para nossa precificação ."

Página: https://claude.ai/artifact/1KDTSAC6TWjLkPSqkfuiEE

**Situação:** aprovado pelo dono em 21/12 ~20:15 ("Aplicar plano todo") e gravado no mesmo dia (`registro-de-mudancas.md`, 21/12 20:22). Regras em `regras.md` 3 e 4i; acompanhamento no painel de receita.

## Base
- Reservas do PriceLabs com estadia de 01/09/2026 em diante (2.507; 1.452 com estadia de 01/10 a 20/12, sem as 247 importadas em 28/08 e 09/09).
- Neste relatório, `check_out` é a última noite dormida e `no_of_days` é o número de noites. Airbnb: receita + comissão. A reserva 97759999 (R$ 35.030 por 1 noite) entrou como R$ 350,30.
- Mercado: Booking, 21/12, filtro de hidro, 9 hotéis por data (os primeiros da lista; o padrão varia).

## Diagnóstico
1. **Receita:** R$ 318 mil por 30 dias (01/11 a 20/12). Recanto: semana 39% a R$ 502, domingo 64% a R$ 664, fds 88% a R$ 727. Villa: 56% a R$ 413, 69% a R$ 470, 73% a R$ 713.
2. **Fim de semana:** a última semana vende mais barato. Recanto R$ 723-737 com 7 dias ou mais, R$ 615-656 na última semana; Villa R$ 752 contra R$ 580-605.
3. **Janeiro (03 a 30/01) contra a curva própria:** Recanto fds 6 de 25 esperadas e semana 29 de 47; Villa semana 46 de 33 e fds 23 de 23.
4. **Mercado:** Réveillon 30→01 mediana R$ 2.548 (Recanto R$ 5.716, Villa R$ 4.112); 30→03 mediana R$ 3.518 (R$ 9.458 e R$ 7.608); fds de 15 e 29/01 mediana R$ 612 por noite (Moinhos R$ 729, King Spa R$ 661, Panorâmicas ~R$ 1.037). A âncora desses fds, de 19/11, marca R$ 1.127-1.157.
5. **Réveillon do Recanto:** nenhuma venda desde outubro; 8 pacotes livres.
6. **Cancelamento:** 42% das reservas (51% na Booking do Recanto). Cancelamentos nos últimos 3 dias que deixaram quarto vazio: R$ 32 mil a R$ 52 mil por mês.
7. **Moinhos a R$ 763:** 14-17/12 29% a R$ 369 (R$ 106 por suíte, contra R$ 110 antes); 20-22/12 86% a R$ 433 (R$ 371, contra R$ 169 nos domingos a terças anteriores). A procura de Natal pesa no segundo.
8. **Anúncio do Recanto (7562933) sem nota nem estrelas;** 226 avaliações, 8,4 e 5 estrelas no antigo (15459723). Villa sem hidromassagem na lista de comodidades.

## Regras propostas
1. Receita por suíte primeiro; desconto precisa se pagar (10% pede 11% mais noites, 20% pede 25%, 30% pede 43%).
2. Abrir perto do mercado, com prêmio de 10% a 45% conforme a suíte, e subir a cada venda.
3. Fim de semana no ritmo da curva não recebe corte nos últimos 7 dias.
4. Moinhos e Mansão fazem volume na semana; Panorâmicas, King Spa e Afrodite seguram o padrão.
5. O termômetro passa a ser a curva própria, no lugar das metas de 70/50/35/25/15%.
6. Mercado medido toda segunda para os próximos fins de semana.

## Curva própria (% vendido, sem feriado, 15/10 a 20/12)
| | D60 | D45 | D30 | D21 | D14 | D7 | D3 | D1 | Final |
|---|---|---|---|---|---|---|---|---|---|
| Recanto semana | 5 | 10 | 16 | 21 | 25 | 32 | 34 | 40 | 43 |
| Recanto domingo | 6 | 16 | 24 | 25 | 35 | 49 | 52 | 66 | 72 |
| Recanto fds | 8 | 15 | 18 | 29 | 43 | 57 | 75 | 85 | 88 |
| Villa semana | 1 | 5 | 11 | 15 | 25 | 36 | 46 | 56 | 60 |
| Villa domingo | 6 | 8 | 20 | 30 | 39 | 46 | 55 | 56 | 71 |
| Villa fds | 2 | 6 | 17 | 28 | 38 | 49 | 67 | 74 | 77 |

## Preços propostos (enviados) e o que cada um muda
| Período | Hoje | Proposta | Ordem que muda |
|---|---|---|---|
| Réveillon do Recanto 30-31/12 | ~R$ 4.970 | R$ 3.130, +5% por pacote, revisão em 26/12 | `dono-2026-12-12-reveillon-ultimos-10-dias` (hoje proíbe descida) |
| Recanto 01-02/01 | ~R$ 3.253 | R$ 1.908 (piso de feriado) | a mesma |
| Réveillon da Villa | ~R$ 4.990 | segurar; rever em 26/12 | nenhuma |
| Panorâmicas, fds de jan e fev fora de feriado | R$ 1.612 a 1.781 | R$ 1.400 e R$ 1.500 já; degraus aprovados em 10/12 | `dono-2026-12-10-recanto-fds-janeiro` (gatilho D7) e extensão a fevereiro |
| King Spa 7, semana de janeiro | R$ 1.021 a 1.465 | +5% a +8% nas noites à frente da curva | nenhuma (motor) |
| Moinhos, semana de janeiro | R$ 696 | manter o teste; decidir em 10/01 contra R$ 110 por suíte | nenhuma |
| Moinhos, Natal 25-26/12 | R$ 1.517 | R$ 1.736 | nenhuma (escada; confirmar) |

## Alvo por tipo de noite
Recanto: semana 50% a R$ 510, domingo 72% a R$ 660, fds 90% a R$ 770. Villa: 60% a R$ 435, 75% a R$ 485, 82% a R$ 715. Soma ~R$ 370 mil por mês, ~66% de ocupação. A meta mínima do dono para janeiro (R$ 650 mil) pediria 100% a R$ 676; janeiro de 2026 fez R$ 333 mil.

## Quanto vale (estimativa)
Cancelamento R$ 10-26 mil/mês; Mansão R$ 8-15 mil/mês; fds sem liquidação R$ 5-9 mil/mês; venda direta R$ 5-6 mil/mês (comissão de 17% estimada); Réveillon do Recanto R$ 12-24 mil, uma vez.
