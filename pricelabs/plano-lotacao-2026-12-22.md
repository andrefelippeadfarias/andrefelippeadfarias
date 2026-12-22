# Plano de lotação (22/12/2026)

Pedido do dono (22/12, ~11h, literal): "Entendi. Então vamos dar uma melhorada para a gente conseguir performar melhor nossa lotação, para ficar dentro do escopo. Faz uma análise de todo o mercado e cria um plano para a gente poder manter sempre nossos hotéis dentro desse escopo planejado, baseado na nossa lotação. E vamos dar uma atenção especial aqui para o dia 23, 24, para que a gente consiga aumentar o índice de reservas nessas datas agora de dezembro. E vamos deixar o nosso preço do Réveillon para tentarmos vender nas duas pousadas ao menos R$150 mil juntas, apenas no período do Réveillon, do dia 30 ao dia 3."

Página: https://claude.ai/artifact/9TrC1PTCHeoZB4DVCifHrF

## Base
- Beds24 às 10:54 e 11:00 (disponibilidade, estadia, chegada e saída) e reservas do PriceLabs às 08:03.
- Mercado: ocupação e preço por noite do PriceLabs (208 anúncios de até 2 quartos no bairro, 22/12) e Booking (filtro de hidro, 9 estadias em faixas de preço; depois 5 estadias com 50 resultados cada).
- Três revisores independentes. Corrigiram a mediana de 01→03/01 (lista cortada), a conta de casa cheia, a causa do fechamento das Mansões e a regra de corte.

## Diagnóstico
| Prazo | Mercado | Recanto (índice) | Villa (índice) |
|---|---|---|---|
| D1-D2 (23 e 24/12) | 53% | 16% (0,29) | 50% (0,94) |
| D3-D7 | 43% | 38% (0,88) | 23% (0,53) |
| D8-D15 | 41% | 23% (0,57) | 35% (0,84) |
| D16-D30 | 13% | 10% (0,83) | 20% (1,55) |
| D31-D60 | 9% | 6% (0,62) | 11% (1,24) |

1. **Natal:** só o 23→25 cabe. Nenhuma das duas pousadas aparece em 23→24, 24→25 e 24→26. O Recanto custa R$ 589 por noite em 23→25, contra mediana de R$ 945 (49 hotéis com hidro). Das livres, 19 de 22 (23/12) e 19 de 20 (24/12) já vendem no 23→25: abrir traz busca, não suíte.
2. **Réveillon:** 21 livres em 30/12, mas só 11 em 31/12; 10 suítes de 30/12 ficam presas. Mansão com 3 suítes fechadas à mão em 31/12 desde 20/12. Preço por noite: Recanto R$ 1.799 e Villa R$ 2.056 a 2.094, contra p50 R$ 1.598 e p75 R$ 2.575 (25 hotéis). Em 01→03, Recanto R$ 1.097 contra p50 R$ 1.117 (37 hotéis).
3. **Janeiro:** o mercado está entre 9% e 16% vendido. A Villa está à frente; o Recanto vende menos com preço abaixo da mediana (12/01: R$ 406 contra R$ 612; 15→17/01: R$ 729 contra R$ 888). É conversão, não preço.

## Réveillon: conta da meta (valor da reserva, antes da comissão)
Reservado ~R$ 53 mil. Vendável aos preços de hoje: R$ 103 mil (R$ 113 mil com as 3 Mansões). Casa cheia: R$ 156 mil ou R$ 166 mil. Estimativa: R$ 75, 90 e 106 mil (baixa, central, alta). R$ 150 mil pede vender 94% do que está livre, ou 86% com as Mansões. A receita esperada é quase plana entre R$ 1.300 e R$ 2.100 por noite: o preço fica. As chances de venda e a elasticidade do modelo são hipóteses.

## Decisões
- **Mantidos:** todos os preços de Natal e Réveillon. Nada foi gravado por este plano.
- **Tela do Beds24, já aprovado em 30/11 e 02/11:** máxima 3 em 23, 24 e 29/12; 24/12 aberto; 26/12 None.
- **1 diária em 23 e 24/12:** liberada pelo dono às 11:18 ("Pode liberar 1 diária em 23 e 24/12") e gravada às 11:20-11:24. No Beds24, 24/12 passa a pedir None no lugar de No Check-out.
- **Pergunta ao dono:** motivo dos fechamentos de 26/12 e da Mansão em 31/12.
- **Descartado:** baixar 01-02/01 no Recanto (já na mediana) e na Villa (ganho de ~R$ 0,7 mil, incerto, contra a ordem de não descer); abrir a chegada em 31/12 agora (não cria suíte; rever em 28/12).

## Regra permanente
`references/regras.md` 4j e `scripts/escopo_lotacao.py`.
