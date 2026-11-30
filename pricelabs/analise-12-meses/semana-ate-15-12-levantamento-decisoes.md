# Decisões do relatório Fable (30/11) e o que dá para fazer já nas noites de semana até 15/12

Nada foi gravado: só leitura. Fontes:
- REL = `/home/user/andrefelippeadfarias/pricelabs/analise-12-meses/relatorio-2026-11-30.md`
- ORD = `/home/user/andrefelippeadfarias/.claude/skills/gestao-receita-pousadas/dados/ordens_dono.json`
- PEN = `.../dados/pendencias.json`; QJ = `.../dados/quartos.json`; REG = `.../references/regras.md`
- CAL = calendários de 30/11 10:54 BRT em `(rascunho da sessão) c3011/rec_<Q>.json`
- PLANO = `plano_pace.md` e `plano_pace.json` na mesma pasta (motor de hoje, 13:54)
- REGM = `/home/user/andrefelippeadfarias/pricelabs/registro-de-mudancas.md`

## Resumo

- O relatório tem 39 decisões (0 a 38). Aprovadas hoje: 1, 2, 4 e 9. Nenhuma delas vende noite de semana até 15/12; são de Natal, Réveillon e promoções da Villa.
- O que mexe nas noites de semana até 15/12 ainda espera o seu "sim": **13, 5, 6(a), 11, 10, 12 e 34**.
- Sozinha, a skill **não consegue baixar** o dia de semana hoje:
  - o preço já está na mediana do mercado (faixa F2 da sua ordem de 04/11);
  - abaixo da mediana é a decisão 13;
  - a Regra I não vale para suíte com banheira nesses dias (piso de R$ 500);
  - o PriceLabs só aceita gravar no Moinhos.
- Estoque livre de domingo a quinta, 30/11 a 15/12 (CAL): Recanto 158 de 192 unidades-noite (82%); Villa 113 de 180 (63%, com reservas de lote suspeito dentro do vendido).
- Folga até o piso (enviado médio das noites com vaga, CAL): Moinhos 15%; Panorâmica I, Panorâmica II e Afrodite 18%; King Spa 7 36%; King Spa 2 35%.

---

## 1. Quais decisões vamos aplicar

### (A) Aprovadas hoje ("4 sim, 1 sim, 2 sim, 9 sim", ~14:10 BRT)

| Nº | Decisão | Ordem (ORD) | O que falta | Quando |
|---|---|---|---|---|
| 1 | Natal flexível: 23→26, 24→26 e 25→27 com mínimo de 2 noites; o 23→25 e o preço ficam | `dono-2026-11-30-natal-flexivel` | (a) O validador lista as estadias que passam a caber sem pedido (22→25, 24→27 e outras). (b) Seu ok para cada uma, ou uma trava. (c) Gravar no Beds24 (máxima de 23-24/12 de 2 para 3; chegada aberta em 24 e 25/12) e no PriceLabs (estadia por data nos 7 quartos; chegada e saída da Afrodite). | Esta semana (REL 5.7: 01-07/12). A parte do PriceLabs depende de ele voltar a aceitar os 6 quartos. Efeito de R$ 14-18 mil (est., REL). |
| 2 | Réveillon 29→01, versão simples | `dono-2026-11-30-reveillon-29-01` | (a) O script do Réveillon e o validador passam a contar o pacote 29→01. (b) Seu ok para o 27→30, que passa a caber, ou uma trava. (c) Máxima de 29/12 de 2 para 3 no Beds24 e em `quartos.json`. O 29→03 **não** foi aprovado. | Esta semana; limite 21/12. R$ 8-10 mil (est., REL). |
| 4 | Você tira da extranet da Villa as promoções e os planos que não criou (432138662 e 419782010); a skill mede o fator e repõe o enviado no mesmo dia | `dono-2026-11-30-promocoes-villa` | (a) Você faz e avisa o dia. (b) A skill mede 3 noites por tipo na Booking. (c) A skill repõe o enviado. | Esta semana. **Atenção:** o passo (c) grava nos 3 quartos da Villa, que o PriceLabs recusa hoje. Combine o dia só com a gravação de volta, ou faça a reposição pela tela. |
| 9 | Natal do Recanto em dois passos, só descendo | `dono-2026-11-30-natal-recanto-dois-passos` | **09/12:** se houver menos de 8 de 16 vendidas na noite, Moinhos 2.450, Panorâmicas 2.900, Afrodite 3.335. **16/12:** ao piso de feriado nas noites com vaga (Moinhos e Panorâmica II 1.905; Panorâmica I 2.000; Afrodite 2.300). | 09/12 e 16/12 (PEN `decisoes-2026-11-30-execucao`). Hoje só o Moinhos aceitaria a gravação. |
| 0 | Token do Beds24 | — | Na prática resolvido: GET 200 hoje (REGM, 30/11 ~14:10). Falta conferir o `beds24.py` na próxima rotina. Gravação ainda não testada. | Próxima rotina. |

### (B) O que a skill aplica sozinha (sem novo "sim")

| Tipo | Item (id do achado, REL 2.3) | Situação |
|---|---|---|
| Preço | Mínimo do anúncio do Moinhos 1.216 → 1.220 (ordem `dono-2026-11-09-minimo-piso-semana`) | **Feito hoje**, 10:53 (REGM). |
| Preço | Motor diário no Moinhos (único que grava); os outros 6 ficam em fila | Em curso. |
| Preço | Panorâmica II nunca acima da Panorâmica I: arredondar o teto para baixo (R16, E6) | Na 1ª gravação aceita, a partir de 03/12. |
| Preço | Regravar a estadia da King Spa 7 na sexta 04/12 (E12); soltar o teto das esgotadas de 04-05/12 (E7) | Com Beds24 e PriceLabs gravando. |
| Preço | Refazer a âncora de mercado: é de 19/11, tem 11 dias e o limite é 10 (C8). Hoje todo passo sai pela metade ("âncora fraca", PLANO) | Esta semana. |
| Preço | Régua comparável em 04/12 (E9); fatores públicos em 3 noites por tipo (R5) | 04/12 e 1ª segunda com busca. |
| Código | Trava da Regra G: a Balcony nunca sobe em D0 e sobe no máximo um passo por rodada; suíte em preço de proteção não serve de âncora (C1) | Antes de religar a Regra G. A parte de regra é a decisão 15. |
| Código | Reserva de lote suspeito não conta como venda para subir preço nem para a regra dos 80% (C4) | Dezembro. Até lá, as noites de lote ficam fora do motor à mão. |
| Código | Freio de salto em D0-D7 (C2); itens de confirmação da Balcony (C5); apagar e regravar amarrados (C6); `marcar-envio` na rotina leve (C7); idade das regras (C10, C11) | Dezembro; C7 já. |
| Operação | Fila de gravação em disco; D0-D7 primeiro; plano retomável depois de reinício (O1, O5, O6) | Já e dezembro. |
| Operação | Fila única de perguntas, até 3 por dia (R7); aviso nos documentos antigos (R11); checagem de saúde em toda rotina (O13) | Já. |

### (C) Pendentes do seu "sim"

**C1. As que mexem nas noites de semana até 15/12**

| Nº | Decisão | Recomendação | Efeito nas noites de dom-qui até 15/12 |
|---|---|---|---|
| **13** | De D3 a D0, com a suíte atrás da curva, descer abaixo da mediana até o piso de R$ 500 no Genius 3 | **Sim, hoje** | É a única alavanca de preço do Recanto. Vale já para 30/11 a 03/12; cada noite seguinte entra ao chegar a D3. No Moinhos: 1.490, 1.279, 1.466 e 1.466 → 1.220. |
| **5** | Escada só sobe noite no ritmo ou à frente | **Sim, hoje** | O plano de hoje tem 27 subidas (PLANO). Dentro do escopo estão King Spa 7 em 01, 02, 06, 08, 13 e 15/12, King Spa 2 em 01, 02 e 15/12 e Balcony em 01, 02 e 15/12. Parte delas é puxada por reserva de lote suspeito. |
| **6(a)** | Tabela mínima do direto para a recepção: dom-qui 10% abaixo do público da Booking, nunca abaixo do Genius 3 nem de R$ 500 | **Sim, agora** | É o único canal que não depende do PriceLabs nem da Booking da Villa. Também para as vendas vis: Panorâmica I a R$ 500 em 29/11 e King Spa 7 a R$ 450 em 22/12. As ondas à base, 6(b), só depois da segurança. |
| **11** | Você ou a recepção conferem os 5 lotes e a Balcony de 24/12 | **Sim, esta semana** | Destrava a Villa em 30/11-02/12 e 07-08/12 (King Spa 7), 06/12 e 13-16/12. Se forem falsas, a recepção cancela e as unidades voltam à venda: a King Spa 7 aparece com 7/7 em 30/11 e 14/12 e 6/7 em 06 e 13/12; a King Spa 2 com 2/2 em 06, 07, 13 e 14/12 (CAL). |
| **10** | Senha, duas etapas, limpeza de usuários e chamado na Booking da Villa | **Sim, esta semana** | Condição para confiar na ocupação da Villa e para as ondas do direto. |
| **12** | Liberar só as ferramentas mínimas de gravação | **Sim** | Sem isso a gravação para em pedido de aprovação que ninguém vê (O2). Com isso, mudar base ou mínimo do anúncio passa a pedir o seu ok na hora. |
| **34** | Villa: marcar Jacuzzi, Wi-Fi, aquecimento e "só adultos" | **Sim, hoje** | A Villa não aparece no filtro de hidromassagem (PEN `booking-villa-hidro`, desde 06/10). No dia de semana ela já está barata na vitrine; falta ser achada. |
| 15 | Regra G: (a) trava de subida; (b) base da Balcony; (c) leitura dos 80% | Sim para as três | (a) evita a Balcony vazia subir em D0-D3. (b) é de março a novembro. |
| 33 | Recanto: café em todas as tarifas, endereço, comodidades, nomes dos quartos | Sim | A página mostra 13% a 23% acima da busca (08/12: Moinhos R$ 840 sem café e R$ 887 com café; REL 2.4). |
| 32 | Check-out às 12h | Sim | Conversão; sem efeito de preço. |
| 23 | Moinhos 11-12/12 a 1.920 se em 04/12 seguir abaixo de 3 de 7 | Sim para a Moinhos; Villa só depois da 4 | É fim de semana (contexto). Hoje está em 1/7 a R$ 2.135 (CAL). Ajuda as estadias de quinta a domingo. |
| 22 | Fator público do Recanto 0,60 se a medição confirmar | Sim | Só conta; não sobe noite atrás da curva. Nada a fazer antes de medir. |
| 21 | Estadia de 1 noite de domingo a quinta | Sim, como teste | **Vale só para janeiro e fevereiro.** Para dezembro precisa de pergunta nova (seção 2.4). |
| 24 | Dia útil de janeiro e fevereiro mais barato | Recanto sim, depois da régua de 04/12 | Fora do período; não mexe até 15/12. |
| 35, 36, 37 | Fusão dos anúncios antigos; tarifa não reembolsável nos picos; débito automático do PriceLabs | Sim | 35 e 36 não mexem até 15/12. A 37 evita parar a operação por fatura, como em 16/11. |

**C2. As demais pendentes (não mexem nas noites até 15/12)**

| Nº | Assunto | Recomendação |
|---|---|---|
| 3 | 01-02/01 pela tabela da EDJ | Sim, condicionado à medição do 01→03 e à decisão 4 |
| 8 | Medir o Réveillon por R$ 188,4 mil | Sim |
| 14 | Plano de março a novembro | Sim; números até 31/12 |
| 16 | Encerrar o teste da King Spa 7 (vence 07/12) | Sim |
| 17 | Noite reaberta por cancelamento em D0-D2 desce à reta da escada | Sim. Ajuda no dia de semana quando houver cancelamento |
| 18 | Tiradentes | Sim para a estadia; preço em 06/04 |
| 19, 20 | Carnaval; Corpus Christi | Sim |
| 26 a 30 | Eventos, feriadões, Páscoa, junho, degraus de alta | Sim; 27 de vez em D-120 |
| 38 | Metas | Sim |

### (D) O que não vamos aplicar agora

| Item | Por quê |
|---|---|
| 7 — Visibility Booster nas festas | Leva o líquido abaixo de R$ 800 nas noites no piso (REL). |
| 25 — Baixar a King Spa 7 de março a novembro | Vai contra as suas ordens de 02 e 04/11; decidir com a 14, com a régua e o fator limpo. |
| 18 — Preço do Tiradentes abaixo do piso de feriado | Decidir em 06/04. |
| 31 — Mídia paga | Só com site e paridade corrigidos. |
| 2 — Versão 29→03 (5 noites) | Não aprovada; fica a máxima de 4 noites. |
| 9 — Descer direto ao piso | Trocada pelos dois passos. |
| 23 e 24, parte da Villa | Só depois de tirar as promoções (decisão 4). |
| Balcony mais barata que a Regra G | Você recusou em 09/11 e 16/11 (REL 5.1). |
| 7 achados descartados (R1, R6, R15, C3, E2, E7, E10) | Não se confirmaram na verificação (REL 2.2). |
| Base, mínimo ou máximo do anúncio para corrigir preço | REG §4, sua regra de 14/10: correção só em percentual por data. |

---

## 2. O que as regras permitem já, de domingo a quinta, até 15/12

### 2.1 Fotografia (CAL, 30/11 10:54)

Enviado em R$ e vendidas/unidades.

| Noite | D | Est. mín. | Moinhos | Panor. I | Panor. II | Afrodite | King Spa 7 | King Spa 2 | Balcony |
|---|---|---|---|---|---|---|---|---|---|
| 30/11 seg | D0 | 2 | 1.490 (1/7) | 1.510 (1/6) | 1.495 (1/2)* | 2.960 (1/1) | 1.465 (7/7) L | 1.460 (1/2) | 1.308 (0/6) |
| 01/12 ter | D1 | 1 | 1.279 (1/7) | 1.288 (1/6) | 2.862 (2/2) | 2.860 (1/1) | 1.391 (3/7) L | 1.346 (0/2) | 1.206 (0/6) |
| 02/12 qua | D2 | 2 | 1.466 (0/7) | 1.480 (1/6) | 1.479 (0/2)* | 3.200 (1/1) | 1.421 (3/7) L | 1.422 (0/2) | 1.270 (0/6) |
| 03/12 qui | D3 | 1 | 1.466 (0/7) | 1.613 (1/6) | 1.638 (1/2) | 3.200 (1/1) | 1.569 (2/7) | 1.549 (1/2) | 1.384 (0/6) |
| 06/12 dom | D6 | 1 | 1.630 (3/7) | 1.643 (3/6) | 1.638 (0/2) | 1.980 (0/1) | 1.658 (6/7) L | 1.161 (2/2) L | 686 (1/6) L |
| 07/12 seg | D7 | 2 | 1.466 (2/7) | 1.643 (2/6) | 1.542 (0/2) | 1.980 (0/1) | 1.717 (5/7) L | 3.099 (2/2) | 1.486 (0/6) |
| 08/12 ter | D8 | 1 | 1.267 (0/7) | 1.406 (2/6) | 1.336 (0/2) | 1.700 (0/1) | 1.376 (3/7) L | 1.562 (1/2) | 1.321 (0/6) |
| 09/12 qua | D9 | 2 | 1.466 (0/7) | 1.480 (0/6) | 1.479 (0/2) | 1.780 (0/1) | 1.732 (4/7) | 1.689 (0/2) | 1.460 (0/6) |
| 10/12 qui | D10 | 1 | 1.466 (0/7) | 1.613 (1/6) | 1.526 (0/2) | 1.940 (0/1) | 1.569 (3/7) | 1.549 (0/2) | 1.384 (1/6) |
| 13/12 dom | D13 | 1 | 1.466 (0/7) | 1.480 (2/6) | 1.479 (0/2) | 3.200 (1/1) | 1.169 (6/7) L | 1.168 (2/2) L | 1.016 (0/6) L |
| 14/12 seg | D14 | 2 | 1.466 (1/7) | 1.480 (1/6) | 1.479 (0/2) | 3.200 (1/1) | 1.110 (7/7) L | 1.105 (2/2) L | 965 (0/6) L |
| 15/12 ter | D15 | 1 | 1.267 (1/7) | 1.273 (0/6) | 1.272 (0/2) | 1.540 (0/1) | 1.110 (5/7) L | 1.105 (0/2) L | 965 (0/6) L |

- `*` = estadia de 1 noite já aberta por janela (ordem `dono-2026-11-16-vender-janelas`).
- `L` = noite com reserva de lote suspeito; a ocupação pode ser falsa e a noite está fora do motor.
- **Recanto hoje:** 1.466 enviados dão cerca de R$ 858 públicos (× 0,585) e R$ 601 no Genius 3 (× 0,41). É a mediana comparável (p50 a p51, PLANO).
- **Villa hoje:** o público medido em dia de semana é 0,38 a 0,54 do enviado. Exemplo: a Balcony de 01/12 aparece a R$ 526 com R$ 1.206 enviados (PEN `villa-booking-razao-0436-20261123`).

### 2.2 Até onde dá para descer (piso por quarto)

| Quarto | Piso enviado | Público no piso (est.) | Genius 3 no piso | Origem | Regra I (D0-D3) |
|---|---|---|---|---|---|
| Moinhos | **1.220** | ~R$ 714 (× 0,585) | **R$ 500** (× 0,41) | Piso do dono de 14 e 20/10; igual ao mínimo do anúncio (QJ) | Não desce abaixo do piso |
| Panorâmica I | **1.220** | ~R$ 714 | **R$ 500** | Idem; nunca abaixo do Moinhos | Não desce |
| Panorâmica II | **1.220** | ~R$ 714 | **R$ 500** | Idem; entre o Moinhos e a Panorâmica I | Fora da Regra I |
| Afrodite | **1.500** | ~R$ 878 | ~R$ 615 | Mínimo do anúncio; 20% acima da mais cara das outras de dom-qui (suas ordens de 22 e 27/10) | Fora da Regra I |
| King Spa 7 | **944** | R$ 392-510 (× 0,415 a 0,54, medido com a promoção suspeita) | R$ 500 **nominal** (× 0,53) | Piso do dono | Não desce |
| King Spa 2 | **944** | R$ 392-510 | R$ 500 nominal | Idem | Não desce |
| Balcony | Sem piso de R$ 500. Regra G: 85,5% a 90% da suíte com banheira livre mais barata (com as King Spa em 944: **807 a 850**) | R$ 335-460 (est.) | — | Ordem de 07/10, mantida em 09/11 | Até **R$ 630** (70% de 900), mas presa à Regra G |

- **Villa:** com a promoção suspeita ativa, o piso nominal de 944 já aparece abaixo de R$ 500 públicos em parte das noites (REL 2.4: R$ 420-510). Descer as King Spa antes da decisão 4 fura o seu piso na vitrine real.
- **Para garantir R$ 500 públicos com o fator 0,415**, o enviado teria de ser cerca de 1.205 (est.).
- **Texto desatualizado:** o REG (linha 80) ainda cita R$ 794 como limite da Regra I no Recanto. Vale 1.220 (fator 0,41; REG linha 43 e QJ).

### 2.3 O que a skill pode fazer sozinha hoje

| Alavanca | Pode sozinha? | Detalhe |
|---|---|---|
| Descer até a mediana do mercado (faixa F2) | Sim, mas **já está lá** | O Recanto está em p50-p51; o motor marca "=" em 30/11-02/12 (PLANO). Não há descida a fazer. |
| Descer abaixo da mediana até 1.220 ou 944 | **Não** | É a decisão 13. A sua ordem de faixa pede F2 (p50) no dia de semana. |
| Regra I em D0-D3 nas suítes com banheira | **Não** | O piso de R$ 500 vale também para a Regra I. |
| Regra I na Balcony | Só dentro da Regra G | A Balcony só desce se as King Spa descerem, ou pela regra dos 80%. Hoje a regra dos 80% é acionada por reserva de lote; por isso o item do motor "Balcony 30/11 a 686" não deve ser gravado. |
| Escada para baixo | Só por cancelamento | Desce pela mesma reta. Com unidade vazia, o preço fica na mediana. |
| Escada para cima em noite atrás | Faria, pela ordem `dono-2026-11-01-subir-com-reservas` | Parar isso é a decisão 5. D0 nunca sobe. |
| Estadia de 1 noite | Só domingo, terça e quinta; noite órfã; janela | Ordem `dono-2026-11-04-estadia-dia-chegada`: segunda e quarta com 2 noites, e "última hora não libera". |
| Mínimo do anúncio | Não serve de alavanca | Já está no piso. Regra por data com piso igual ao teto prevalece sobre ele. |
| Base do anúncio | **Não** | Move todas as noites dos 12 meses, feriados incluídos, porque os pisos são percentuais da base. Só com ordem expressa (14/10). |
| Gravar no PriceLabs | Só o Moinhos | Tem 75 das 158 unidades-noite livres do Recanto. |
| Preço no Beds24 | **Não** | A skill não grava preço no Beds24. Só estadia e inventário, dentro das ordens. |
| Descontos, Genius, ofertas e promoções da extranet | **Nunca** | REG §1: só você. |

### 2.4 O que precisa do seu "sim"

| Pedido | O que libera | Números |
|---|---|---|
| **Decisão 13** | Moinhos de 30/11 a 03/12 ao piso; os outros quartos quando gravarem | 1.490 → 1.220 (6 livres), 1.279 → 1.220 (6), 1.466 → 1.220 (7) e 1.466 → 1.220 (7). Público de R$ 872, 748, 858 e 858 para ~R$ 714. Genius 3 de R$ 611, 524, 601 e 601 para R$ 500. A queda maior é de 18%, dentro do passo de 20% de D0-D3. |
| **Decisão 5** | Segurar as subidas em noite atrás da curva | Evita, por exemplo, King Spa 2 em 01/12 de 1.346 para 1.452 com 0/2 (PLANO). |
| **Decisão 6(a)** | Recepção e WhatsApp vendem pela tabela | Recanto no piso: Booking pública ~R$ 714; direto 10% abaixo = ~R$ 643 (est.), acima dos R$ 500. |
| **Pergunta nova (não está no relatório):** aplicar a 13 desde D7, não só D3 | As noites de 06-10/12 desceriam já, não em 03-07/12 | Sem esse "sim", cada noite só desce a 3 dias da data. |
| **Pergunta nova:** 1 noite também com chegada na segunda e na quarta até 15/12 (a decisão 21 antecipada) | Chegadas de 1 noite em 30/11, 02, 07, 09 e 14/12 | Livres nessas noites: Recanto 12, 14, 12, 16 e 13; Villa 7, 12, 8, 11 e 6 (CAL). Muda a ordem de 04/11. |
| Abaixo de R$ 500 no Genius 3 | Qualquer preço abaixo de 1.220 ou 944 enviados | Limite de segurança: só você muda. **Não recomendo**: o Recanto ainda tem 15% a 18% de folga, e a Villa já está abaixo na vitrine real. |
| Decisões 4, 10 e 11 (ações suas) | Villa de volta ao motor com fator limpo | Sem elas a skill não mexe nas noites de lote. |

### 2.5 Como contornar a recusa do PriceLabs nos 6 quartos

Situação: Panorâmica I, Afrodite, Panorâmica II, King Spa 7, Balcony e King Spa 2 respondem "Pricing data for this date isn't available yet". O último envio deles é de 29/11 às 13:12 UTC. O teste das 13:53 foi recusado de novo (REGM; PEN `pricelabs-sem-dado-6-quartos-20261130`).

| Caminho | Quem | Como | Limite |
|---|---|---|---|
| 1. Tentar de novo na próxima rotina | Skill | Um teste de gravação por rotina, sem gastar recálculo à toa (3 por quarto em 24 h) | Se a atualização da madrugada de 01/12 rodar, pode voltar sozinho. |
| 2. Tela do PriceLabs | Você | Abrir cada um dos 6 anúncios, atualizar o anúncio (a mensagem de erro pede isso), lançar o ajuste por data e dar "Sync Now" | Mudança pela tela congela a noite por 7 dias para a skill. Avise, para eu registrar. |
| 3. Chamado no suporte do PriceLabs | Você | Citar os 6 anúncios (350362___722806, 722807, 722808; 350364___722813, 722814, 722815), a mensagem de erro e o último envio | REL: abrir se a recusa passar de 24 h, ou seja, amanhã às 10:54. Recomendo abrir já. |
| 4. Moinhos primeiro | Skill | Com o "sim" da 13: recálculo, validador, gravação e Sync Now | Único quarto que grava. Manter o Moinhos igual ou abaixo da Panorâmica I (fica: 1.220 contra 1.288-1.643). |
| 5. Venda direta com tabela | Você e a recepção | Decisão 6(a): preço do dia e mínimo por quarto, lançado no Beds24 no mesmo dia | Não depende do PriceLabs. Ondas à base só depois da segurança. |
| 6. Beds24 | — | A skill **não** grava preço lá. Um ajuste manual seu seria sobrescrito no próximo envio do PriceLabs | Serve só para estadia e inventário, dentro das ordens. |
| 7. Base ou mínimo do anúncio | — | **Não usar** | Regra de 14/10; a base move os 12 meses inteiros. |

### 2.6 Ordem sugerida para hoje e amanhã

1. Você responde **13, 5 e 6(a)**, e as duas perguntas novas, se quiser (13 desde D7; 1 noite na segunda e na quarta até 15/12).
2. A skill grava o Moinhos de 30/11 a 03/12 no piso e dá Sync Now.
3. Você marca a **hidromassagem na Villa (34)** e abre o **chamado no PriceLabs**.
4. Você ou a recepção conferem os **lotes (11)** e fecham a **segurança (10)**. Depois combinamos o dia de **tirar as promoções (4)**, com a gravação da Villa de volta.
5. A recepção recebe a tabela do direto para as noites de 01 a 15/12.

Sem as respostas, vale a opção conservadora: o Recanto fica na mediana, a Villa fica como está, e as noites de lote ficam fora do motor.