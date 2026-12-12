# Recanto dos Moinhos: o que está atrapalhando a performance (12/12/2026)

Pedido do dono: "Vamos ficar com um enforque na recanto verifique quais as estratégias que estão atrapalhando em nossa performance".

Só leitura: nada foi gravado no PriceLabs, no Beds24 nem na Booking.

**Fontes:**
- Beds24: reservas feitas desde 28/09, lidas às 17:03 UTC, e inventário de 13/12 a 07/02, lido às 15:01 UTC.
- PriceLabs: recálculo das 11:00 UTC dos 7 quartos.
- Âncora de mercado com hidro: `dados/ancora_mercado.json`.
- Booking: conector oficial, busca de 15→16/12 por coordenadas e por nome, às ~17:10 UTC.

## 1. O sintoma

**Diárias vendidas pela Booking, por semana em que a reserva entrou (sem canceladas):**

| Período | Recanto (16 unidades) | Villa (15 unidades) |
|---|---|---|
| 28/09 a 01/11 (5 semanas) | 49, 63, 84, 10, 65 → **média 54** | 33, 41, 40, 46, 32 → **média 38** |
| 02/11 a 13/12 (6 semanas) | 21, 42, 37, 17, 23, 26 → **média 28 (−49%)** | 57, 82, 64, 23, 39, 28 → **média 49 (+27%)** |

- **Volume:** em novembro, o Recanto fez 163 reservas (119 ativas, 204 diárias) e a Villa 295 (210 ativas, 365 diárias).
- **Antecedência média:** Recanto 9 a 10 dias; Villa 23 a 24 dias. O Recanto vive de última hora.

**Ocupação já vendida (Beds24), Recanto × Villa:**

| Noites | Recanto | Villa | Mercado (PriceLabs) |
|---|---|---|---|
| Dias de semana de dezembro | 19% | 29% | 17-24% |
| Fins de semana de dezembro | 56% | 40% | — |
| Natal 23-26/12 | **12%** | 18% | 36% |
| Réveillon 29-31/12 | 31% | 51% | 41% |
| Dias de semana de janeiro | 9% | 13% | — |
| Fins de semana de janeiro | **3%** | 14% | — |
| Fevereiro (semana / fds) | 5% / 9% | 7% / 17% | — |

## 2. O que está atrapalhando (da maior para a menor causa)

### 1º O Recanto vende na Booking por um anúncio sem nota

**Evidências:**
- Desde 28/10, o Beds24 alimenta o anúncio **7562933** ("Recanto dos Moinhos - Boutique Hotel").
- Na busca de hoje, esse anúncio aparece **sem nota, sem número de avaliações e sem estrelas**.
- O anúncio antigo **15459723** (226 avaliações, nota 8,4, 5 estrelas) saiu da busca.
- Pelo nome "Pousada Recanto dos Moinhos", a Booking não acha nada.
- Os comparáveis com hidro têm nota mediana de 9,2 a 9,4. A Villa, com nota 8,3, cresceu no mesmo período em que o Recanto caiu.

**Ressalva honesta:**
- Na mesma semana de 02/11 também mudaram outras coisas: terminaram as ordens de preço baixo de outubro (R$ 300 a R$ 450 de público), entrou a régua com hidro (03/11) e mudaram as regras de sábado e de estadia (02 e 04/11).
- As regras de sábado e de estadia valem igual para as duas pousadas e a Villa cresceu. O que é só do Recanto é o anúncio sem nota e o fim do preço baixo de outubro.

**O que fazer (dono):** é a pendência `booking-listagem-duplicada-recanto`, aberta desde 25/10 e agora a mais importante.
- Pedir ao suporte da Booking (Partner Hub) que transfira as avaliações do 15459723 para o 7562933, ou religar o Beds24 no 15459723 e fechar o 7562933.
- Conferir também a classificação de estrelas, que não aparece.
- Enquanto isso, pedir avaliação a todo hóspede que sair.

### 2º O piso do fim de semana, convertido pelos descontos do Recanto, deixa o público mais caro que o da Villa

**Como o piso funciona:**
- O piso de R$ 850 (fds) e o de R$ 500 (semana) valem para o hóspede mais descontado, o Genius 1.
- No Recanto, o fator vitrine ÷ enviado em uso é 0,478 / 0,461; na Villa, 0,647 / 0,596.

**Efeito:**

| | Recanto | Villa |
|---|---|---|
| Piso enviado de fim de semana | R$ 1.778 | R$ 1.314 |
| Público na busca (card) | ~R$ 1.067 | ~R$ 850 |
| Na página do hotel | ~R$ 1.209 (com os 13,3% à parte) | ~R$ 850 |

- Nos próximos 60 dias, Moinhos, Panorâmica I e Panorâmica II estão **no piso em 9 de 13 noites de fim de semana**.
- Nos dias de semana o piso quase não prende: 3 de 38 noites.

**Por que a diferença:** pelos fatores, o hóspede Genius 1 do Recanto paga ~0,80 do público (15/12: ~R$ 502 contra R$ 625 no card). É ~11% de desconto além dos 10% do Genius 1. Na Villa a razão é ~0,92.

**O que fazer (dono):**
- Conferir em Promoções/Genius do Recanto qual desconto extra está somado (tarifa mobile, oferta, país).
- Se for retirado, a skill recalibra o fator e o piso enviado desce. O público de fds cai ~11% e o Genius continua pagando R$ 850.
- Alternativa: o dono decide se, no Recanto, o piso de R$ 850 vale sobre o público até a nota voltar. A skill não muda limites.

### 3º Taxa de 13,3% cobrada à parte, só no Recanto

**Evidência:** na busca, a Moinhos de 15/12 sai a R$ 625. Ao abrir a página, aparece ~R$ 708. A surpresa derruba a conversão, e a Booking ranqueia por conversão. A Villa e os 11 concorrentes conferidos mostram um preço só.

**O que fazer (dono):** embutir a taxa no preço. É a P7 do plano de janeiro, ainda sem decisão. No mesmo dia, a skill sobe os enviados 13,3%: o hóspede paga o mesmo e vê um preço só.

### 4º Natal em pacote fechado (só 23→25)

**Evidências:**
- O pacote do Natal (dono, 03/11) libera só a entrada em 23/12 com estadia máxima de 2 noites. A noite de 24/12 fica fechada para entrada e saída.
- Quem procura chegar na véspera (24→26), ou ficar 23→26, não encontra o Recanto.
- O Recanto está com 12% do Natal vendido, contra 36% do mercado. Isso apesar do preço de 24-26/12 estar abaixo da mediana com hidro (0,82 a 0,96 do p50) antes da descida de hoje.

**O que fazer (dono):** abrir a entrada em 24/12 (24→26, 2 noites) e aceitar 23→26 (máximo 3 noites). A skill aplica no Beds24 quando houver credencial de escrita; até lá, o caminho é a tela.

### 5º Sábado fechado e estadia 2 em segunda, quarta, sexta e sábado (efeito menor)

As regras valem para as duas pousadas, então não explicam sozinhas a diferença.

**Evidências:**
- 1 noite é 36% das estadias do Recanto, contra 50% na Villa.
- A Moinhos de hoje (12/12) só vendeu depois da abertura manual.

**O que fazer (dono):** teste de 4 semanas só no Recanto. Abrir a saída de sábado (sexta de 1 noite) a partir de D3, quando o sábado ainda tiver 3 ou mais unidades livres.

### 6º Airbnb: Moinhos com +R$ 120 por noite (pequeno)

Desde 05/12, o Recanto está a 62% do enviado no Airbnb (certo), mas a Moinhos segue com +R$ 120 por noite (pendência `airbnb-repasse`).

**O que fazer (dono):** retirar o acréscimo no painel do Airbnb.

## 3. O que NÃO está atrapalhando

- **Preço frente ao mercado com hidro:**
  - Nos dias de semana, o card do Recanto está a ~0,78 do p50 com hidro (15 noites com âncora); nos fins de semana, de 0,83 a 0,88.
  - Pela régua de hidro o Recanto não está caro. Ele perde na vitrine (sem nota, taxa à parte), não no preço do quarto.
- **Genius 1 (03/12):** as vendas do Recanto na Booking não caíram depois da troca. Foram 17, 23 e 26 diárias nas semanas de 23/11, 30/11 e 07/12.
- **Sugestão do PriceLabs:** o "preço sem personalização" sai ~metade do nosso (Moinhos 1,8×), porque o PriceLabs lê o mercado geral, não o de hidro. Não é sinal para cortar.

## 4. O que não recomendo

Cortar mais o preço do Recanto agora. Sem nota e com a taxa à parte, o desconto vira receita perdida sem resolver a conversão. Os degraus de janeiro (a partir de D7) e de fevereiro já estão programados.

**A ordem certa:** anúncio com nota → preço único (taxa embutida) → desconto extra conferido → restrições do Natal.
