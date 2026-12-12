# Plano para lotar o Recanto (e a Villa), 12/12/2026

Pedido do dono: "Vamos lá, vamos lotar então nosso hotel então. Preciso que essas pousadas, a Recanto principalmente, aumente o índice de lotação dela para a gente fazer um faturamento razoável."

**Como foi feito:**
- Workflow com 7 agentes: leitor barato, 3 desenhos independentes, juiz e 2 verificadores adversariais (regras e contas).
- Os desenhos foram "volume primeiro", "receita protegida" e "alavancas sem preço".
- Venceu o desenho "alavancas sem preço + preço mínimo necessário" (7,5). Ele foi enxertado com a elasticidade e as regras de parada do "receita protegida" (6,5).
- Base de dados: inventário do Beds24 lido às 17:30 UTC, PriceLabs, âncora com hidro e mercado do PriceLabs. Pacote em `lotar1212/pacote.json` no rascunho da sessão.
- Diagnóstico: `pricelabs/analise-recanto-2026-12-12.md`.

## A. Feito hoje pela skill (dentro dos pisos e das ordens)

Ordem `dono-2026-12-12-lotar`. Gravado às 15:30 BRT e conferido na resposta do PriceLabs (19 datas, estadias intactas).

| Noites | Quarto | Antes | Agora | Por quê |
|---|---|---|---|---|
| 16-17/12 (qua, qui) | Moinhos | R$ 1.317 / 1.297 | **R$ 1.088** (card ~R$ 624, Genius 1 ~R$ 502) | Recanto 2/16, mercado 18% |
| 16-17/12 | Panorâmica II | R$ 1.323 / 1.303 | **R$ 1.094** | piso do dono |
| 16-17/12 | Panorâmica I | R$ 1.324 / 1.303 | **R$ 1.096** | piso, Panorâmica I ≥ Panorâmica II |
| 16-17/12 | Afrodite | R$ 1.646 / 1.630 | **R$ 1.512** (mínimo do anúncio) | segue a mais cara |
| 27-28/12 (dom, seg) | Moinhos / Panorâmica II / Panorâmica I | R$ 1.393 / 1.403 / 1.396 | **R$ 1.259 / 1.264 / 1.272** (−10%) | Recanto 1-2/16, mercado 25-28%; card da Moinhos ~R$ 723 = 0,83 do p25 com hidro |
| 13-15/12 | Panorâmica I | R$ 1.086 | R$ 1.096 | coerência: a Panorâmica II estava R$ 8 acima |
| 20/12 (dom) | King Spa 7 | R$ 1.342 | **R$ 1.087** (card ~R$ 707) | Villa 3/15, mercado 28% |
| 20/12 | Mansão | faixa R$ 1.152-1.205 | faixa **R$ 931-978** | Regra G em faixa |

### Gatilhos já combinados (a skill aplica nas rotinas, ainda dentro dos pisos)

Sobe com venda nova, um degrau por rotina: com 8-9 vendidas, +8%; com 10-11, +16%; com 12 ou mais, volta ao preço de antes. Cancelamento desce pela mesma escada.

1. **27-28/12:** no D7 (20 e 21/12), com 3 ou menos de 16 vendidas, mais um degrau de até −10% por rotina, até o piso (1.088 / 1.094 / 1.096).
2. **Moinhos de 20, 21 e 22/12:** no D-6 (14, 15 e 16/12), se a Moinhos ainda tiver 5 ou mais de 7 livres, só ela vai ao piso de R$ 1.088. Hoje está a R$ 1.212-1.345.
3. **Dias de semana de janeiro e fevereiro do Recanto:** a 14 dias da noite, com 3 ou menos de 16 vendidas, Moinhos, Panorâmicas e Afrodite vão ao piso. Ficam de fora os feriados e as ordens por data. Em fevereiro, a Moinhos segue a ordem de 11/12.
   - **Atenção:** em 11/12 o senhor disse "janeiro não muda". Este gatilho fica dentro dos seus pisos e vale pelo pedido de lotar de hoje. Se preferir manter janeiro como estava, é só dizer.
4. **Villa, dias de semana de janeiro e fevereiro:** a 21 dias, com 2 ou menos de 15 vendidas, King Spa 7 a no máximo R$ 964, nunca com card abaixo do da Moinhos; Mansão pela Regra G. Ficam de fora a P3 de 10/12 e a Mansão de fevereiro.

## B. Decisões do senhor (abaixo do piso: só com um "sim")

| # | Pergunta | Números | Recomendo |
|---|---|---|---|
| B1 | Moinhos nos dias de semana de dezembro a **R$ 763** (como a sua ordem de 07/12)? | **Preço:** card ~R$ 438, Genius 1 ~R$ 352.<br>**Quando:** já em 14-17/12; em 20-22 e 27-28/12, no D-3 com 4 ou mais livres.<br>**Escada:** 0-2 vendidas R$ 763, 3-4 R$ 830, 5-6 R$ 887; a última unidade volta a R$ 1.088.<br>**Equilíbrio:** +43% de unidades.<br>**Parada:** 7 dias sem venda volta ao piso. | **Sim** |
| B2 | Escada dos fins de semana de fevereiro igual à de janeiro? | **Noites:** 12-13, 19-20 e 26-27/02, com gatilho 7 dias antes da sexta.<br>**Com 0-7 vendidas:** Moinhos R$ 1.250, Panorâmica II R$ 1.403, Panorâmica I R$ 1.500, Afrodite R$ 1.725; depois +8%, +16% e o preço de antes.<br>**Estimativa:** +18 diárias, ~R$ 10 mil líquidos. | **Sim** |
| B3 | Antecipar o gatilho dos fins de semana de janeiro de 7 para **14 dias**? | **Valores:** os mesmos da ordem de 10/12.<br>**Novos gatilhos:** 25/12, 01/01 e 15/01. O Recanto vende com 9-10 dias de antecedência. | **Sim** |
| B4 | Estadia de **1 noite** nas chegadas de segunda e quarta do Recanto? | **Noites:** 16, 21 e 28/12; 04 e 06/01; 01, 03, 10, 15, 17, 22 e 24/02.<br>**Execução:** a skill grava pelo PriceLabs. | **Sim** |
| B5 | Moinhos nos dias de semana de **janeiro** a R$ 763, a 7 dias da noite e com 5 ou mais livres? | **Noites:** 20 noites, fora do feriadão de SP.<br>**Escada:** a mesma do B1.<br>**Estimativa:** +30 diárias, ~R$ 9,6 mil líquidos antes da diluição. | Decidir até 26/12, vendo o B1 |
| B6 | Moinhos de 18-19/12 a **R$ 1.355**, se em 16/12 ainda tiver 4 ou mais livres? | **Preço:** card ~R$ 778, Genius 1 ~R$ 648.<br>**Restante:** as Panorâmicas e a Afrodite estão vendendo e ficam. | Sim, com a condição |
| B8 | Villa nos fins de semana de janeiro e fevereiro abaixo do piso? | **Quando:** no D7, com 0-2 de 15 vendidas, só onde a escada do Recanto estiver ativa.<br>**Preço:** King Spa 7 R$ 1.181, King Spa 2 R$ 1.252.<br>**Fora:** a King Spa 2 em 15-16/01 (P3 de 10/12, R$ 1.720). | Sim |
| B9 | Teste de sábado no Recanto? | **Noites:** sextas 08 e 15/01, de 1 noite, no D3, se o sábado tiver 3 ou mais livres.<br>**Execução:** a saída de sábado aberta no Beds24 é feita pelo senhor.<br>**Fora:** 18-19/12, fim de semana forte. | Opcional |

O Natal da Villa (antigo B7) saiu da lista. O motor e a faixa F5 já descem essas noites, com a trava de R$ 2.051 (R$ 800 líquidos).

**Se tudo for sim:** +60 a +90 diárias até 28/02, ou R$ 70 a 100 mil enviados (R$ 28 a 40 mil líquidos). A maior incerteza é quanto o preço vende com o anúncio sem nota.

## C. O que só o senhor faz na tela (maior efeito primeiro)

1. **Beds24: Natal flexível, aprovado em 30/11 e ainda não feito.** São 28 itens.
   - **24/12:** de "sem entrada e sem saída" para "sem saída".
   - **23, 24 e 29/12:** estadia máxima 3.
   - **Efeito:** abre 23→26, 24→26 e 25→27. O Recanto tem 12% do Natal vendido contra 34-50% do mercado, e o preço já está no piso de segurança.
2. **Booking, Partner Hub:** abrir um chamado para transferir as 226 avaliações (nota 8,4) do anúncio 15459723 para o 7562933, ou religar o Beds24 no 15459723. Pedir também a classificação de estrelas. Pedir avaliação a todo hóspede que sair.
3. **Booking, Impostos e taxas:** passar os 13,3% para "incluído no preço". No mesmo dia a skill sobe os enviados do Recanto em 13,3% e recalcula todos os fatores e pisos.
4. **Booking, Promoções do Recanto:** listar o que está ativo além do Genius 1 e retirar só o que o senhor não criou. As ofertas de fevereiro da Moinhos, aprovadas em 11/12, ficam. Mandar um print; a skill mede o fator antes de mudar qualquer piso.
5. **Beds24:** criar o código de escrita de inventário (pelas configurações de segurança, nunca no chat). A skill passa a fazer sozinha o Natal, os sábados e as estadias máximas.
6. **WhatsApp e Instagram:** oferta "Meio de semana na serra" para a lista de clientes. Moinhos a R$ 650 por noite com café em 14-17/12; R$ 500 se o B1 for sim. Depois em 20-22/12, 27-28/12 e 03-07/01, nunca no Natal nem no Réveillon.
7. **Airbnb:** tirar o +R$ 120 por noite da Moinhos.

## O que fica como está

- **12/12:** o Recanto está lotado.
- **13-15/12:** já no piso.
- **18-19/12:** fim de semana forte, com 9 de 16 vendidas.
- **20-22/12 (Panorâmicas):** à frente do mercado.
- **Natal do Recanto 23-26/12:** no piso de segurança.
- **Réveillon:** segurar e subir.
- **Feriadão de SP e Carnaval:** no piso de segurança.
- **Ordens por data da Villa (18-19, 21-23 e 27-28/12) e P3 de janeiro.**
- **Fins de semana de janeiro do Recanto:** pela ordem de 10/12.
- **Fevereiro da Moinhos e da Mansão:** pela ordem de 11/12.

## Metas (vendido no Beds24)

- **Recanto, dias de semana de 13 a 22/12:** de 24% para 35%.
- **16-17/12:** de 2 para 6 de 16 por noite.
- **27-28/12:** de 1-2 para 6 de 16.
- **Natal:** 30%, se o item 1 do C for feito.
- **Fins de semana de janeiro:** 8 ou mais de 16 até a sexta.
- **Dias de semana de janeiro:** de 9% para 20%.
- **Booking do Recanto:** de 28 para 40 ou mais diárias por semana, se os itens 2 e 3 do C forem feitos.
