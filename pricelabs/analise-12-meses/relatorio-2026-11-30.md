# Validação e plano de 12 meses — Recanto dos Moinhos e Villa Dolce Amore (30/11/2026)

Prezado, segue o relatório final. Nada foi gravado, reservado nem alterado: tudo aqui é leitura, medição e proposta.

**Como ler as fontes**
- REG = `pricelabs/registro-de-mudancas.md`
- EDJ = `pricelabs/estrategia-dez-jan/estrategia.md` (27/11)
- P12 = `references/plano-12-meses.md`
- MET = `dados/metas_faturamento.json` (versão de 21/10)
- PEN = `dados/pendencias.json`; ORD = `dados/ordens_dono.json`
- CAL = calendários de hoje, 10:54 BRT (`(rascunho da sessão, 30/11 10:54) rec_<Q>.json`)
- BK = buscas na Booking de 30/11, sem login, 2 adultos
- PL = mercado do PriceLabs em 30/11 (vizinhança Airbnb, não hotéis)
- "est." = estimativa; "não reconferido" = número de um auditor que eu não refiz

---

## 1. Resumo executivo

- **O que está certo:** a governança. Toda exceção tem ordem sua com validade, nada grava sem validador, e o registro traz antes, depois e como desfazer. Os pacotes de Natal, Réveillon e Carnaval estão com a estadia certa no PriceLabs.
- **Pisos:** cumpridos no preço enviado nominal em todas as noites conferidas de dezembro a março. **Não estão verificados na vitrine real**: os fatores medidos são menores que os usados na conta em dia útil e festas da Villa e no Carnaval do Recanto (2.4).
- **O que falhou foi a execução, não a estratégia:** sem Beds24 desde 24/11, nenhuma gravação por data desde 27/11, e a Booking da Villa invadida há 27 dias, com 5 lotes suspeitos sem resposta.
- **Validação:** 53 achados passaram por verificação adversarial. 46 confirmados (quase sempre com gravidade ou correção ajustada) e 7 descartados.
- **Metas × projeção** (R$ mil; MET, P12:134-144, EDJ §2.2):
  - Novembro/26: fecha hoje; o realizado não foi apurado (precisa do Beds24 ou do Report Builder). Meta: 370 mínimo / 345 realista.
  - Dezembro: provável de 352 (Recanto 166, Villa 186; est. de 27/11, não refeita, inclui os lotes suspeitos), contra realista de 522 e mínimo seu de 650. Sem os lotes, a Villa cai cerca de 36 (est. de 27/11, antes do 5º lote).
  - Janeiro: provável de 307 (Recanto 177, Villa 130; est. de 27/11), contra realista de 398 e mínimo de 650.
  - Fevereiro a novembro/27: sem projeção; só há o vendido de hoje (tabela 4.2b).
  - Realista abaixo do seu mínimo: nas duas pousadas em dezembro a março, junho (por pouco), agosto e outubro; só no Recanto em abril e setembro. Acima em maio e julho.
- **As 5 ações mais importantes:**
  1. Você recadastra o token do Beds24 antes de 21/12. Sem ele as decisões 1 e 2 e a escada do Réveillon não rodam.
  2. Você fecha a segurança da Booking da Villa, confere os 5 lotes e tira as promoções e planos que não criou (432138662 e 419782010). A skill mede e repõe o preço no mesmo dia.
  3. Você responde as decisões 1 (R$ 14-18 mil, est.), 2 na versão simples (R$ 8-10 mil, est.) e 9 (até R$ 39 mil, est., em parte sobreposta à 1). Não se somam.
  4. A skill corrige a Regra G da Balcony e passa a gravar D0-D7 primeiro, com o plano salvo em disco para retomar depois de reinício.
  5. Você libera a tabela mínima da venda direta e o pacote de anúncio e reputação (hidromassagem marcada na Villa, check-out às 12h, café em todas as tarifas, pedido de avaliação).

---

## 2. Validação do que estamos fazendo

### 2.1 O que funciona
- **Ordens e limites:** cada exceção exige `ordem_id` com seu texto literal, e o validador barra ordem vencida (ORD; `regras.md`:287). Limites de segurança curtos e claros (`regras.md`:11-16).
- **Três preços em toda conversa** (enviado, público, Genius 3), comparando público com público (`estrategia.md`:24-30).
- **Testes:** 523 passam em cerca de 7 segundos. A suíte verde não cobre os defeitos do motor listados em 2.3.
- **Julgamento certo nos casos críticos:** a Balcony de R$ 686 para R$ 2.464 foi barrada à mão (REG:6999); os itens puxados pelo 5º lote foram retirados (REG:7018).
- **Plano B detectou** o 5º lote e as reservas abaixo do piso sem o Beds24 (REG:7001-7015).
- **Preços no enviado nominal:** nenhuma noite abaixo dos pisos (semana R$ 1.220 no Recanto e R$ 943 na Villa; feriado R$ 1.905, R$ 2.052 e R$ 1.510 na Balcony). Estadia correta em 845 de 847 quarto-noites conferidos. Afrodite sempre acima das demais.
- **Cota de recálculo com trava** evitou insistir no erro de hoje (`cota_recalculo.py`).

**Ocupação por janela contra as suas metas** (`regras.md` §3; CAL; noites de 01/12 em diante; sem Afrodite, que vem sem ocupação no calendário, `mu_occupancy` = -1; bruto, com os lotes suspeitos, que não consigo separar sem o Beds24):

| Janela | Meta | Recanto | Villa (3 tipos) | Villa sem Balcony |
|---|---|---|---|---|
| 7 dias | 70% | 43 de 105 (41%) | 43 de 105 (41%) | 36 de 63 (57%) |
| 15 dias | 50% | 59 de 225 (26%) | 95 de 225 (42%) | 83 de 135 (61%) |
| 30 dias | 35% | 86 de 450 (19%) | 150 de 450 (33%) | 130 de 270 (48%) |
| 45 dias | 25% | 110 de 675 (16%) | 197 de 675 (29%) | 170 de 405 (42%) |
| 60 dias | 15% | 121 de 900 (13%) | 203 de 900 (23%) | 176 de 540 (33%) |

O Recanto está abaixo da meta em todas as janelas. A Villa passa de 30 dias em diante, mas com os lotes dentro.

### 2.2 Achados descartados (7 de 53)

| Id | O que dizia | Por que caiu | Resíduo útil |
|---|---|---|---|
| R1 | O piso de D7 a D0 sobe o preço perto da data | O código já usa o menor dos dois pisos (`pace.py`:974-980) | Corrigir o texto da EDJ:153-159 e :191-194 |
| R6 | Metas inalcançáveis travam regras | Situação conhecida, já levada a você (decisão 8); os três níveis já existem em MET | Rever a gravação do "modo por faturamento" |
| R15 | Mínimo do anúncio acima da base faz a noite "cair no mínimo" quando a gravação falha | É o seu "sim" de 09/11; gravação recusada mantém a regra anterior | Conferir o mínimo se o fator 0,41 mudar |
| C3 | Noite reaberta fica presa no preço de proteção | É intencional (`regras.md`:227, :276) | Virou a decisão 17 |
| E2 | Villa 01-02/01 sem caminho de venda | A Booking vende 01→03 por 2 noites a R$ 1.498-1.856 por noite (BK) | O problema real é o preço abaixo do alvo (decisões 3 e 4) |
| E7 | Noites quase cheias presas abaixo do recomendado | Piso = teto é desenho do plano; os degraus já estavam gravados | Soltar o teto das esgotadas de 04-05/12 |
| E10 | Natal da Villa 50-70% acima da mediana | Medido: R$ 1.347 a R$ 1.706 por noite em 25→27/12, na mediana | Não baixar; tirar a promoção e repor no mesmo dia |

### 2.3 Achados confirmados, por gravidade
Achados sobre o mesmo problema estão juntos.

| Id | Achado | Evidência | Correção | Quem faz | Prazo |
|---|---|---|---|---|---|
| **ALTA** | | | | | |
| O3, R4 | Sem Beds24 há 6 dias. O token não existe em nenhum ambiente. Sem inventário, vigia, overbooking nem restrições | REG:6928-6939; `get_environment` de 30/11; EDJ:750-756 | Recadastrar o token (host beds24.com, cabeçalho `token`) pelo formulário seguro, nunca no chat. Depois, `beds24.py teste` vira a 1ª etapa de toda rotina | Dono; depois skill | Já; limite 21/12 |
| O4, E4 | Booking da Villa invadida há 27 dias; 5 lotes suspeitos; noites fora do motor desde 17/11; sem registro de senha trocada nem chamado. Anomalia nova: Balcony com 4 de 6 em 24/12 e 0 de 6 em 23 e 25/12, com mínimo de 2 noites (a estadia não fecha: lote ou furo de restrição) | PEN `booking-invadida-2026-11-03`; REG:6843, :6905, :7015; CAL | Senha, duas etapas, limpeza de usuários. Conferir cada lote na extranet e a noite de 24/12 na lista de reservas. Reserva com check-in confirmado sai do filtro. Gravar só a proteção das esgotadas | Dono e recepção; skill | Esta semana |
| C1, R3, O9, E5 | Regra G quebrada: Balcony vazia vai de R$ 686 a R$ 2.464 em D0, D1 e D3 e o validador aprova. Hoje: sábado 12/12 a R$ 1.041 com 3 de 6, contra R$ 2.045 na sexta (as 9 suítes com banheira esgotadas) | `pace.py`:1597, :1648-1666; `rev_c/repro.py`; REG:6999; CAL | Trava: em D0 nunca sobe; nas demais noites, no máximo um passo por rodada. Suíte em proteção não ancora. Testes de 28/11 e de D0. Texto único da regra | Skill; leitura dos 80% com o dono | Antes de religar a Regra G |
| C2 | Sem freio para salto de preço em D0-D7 (só aviso, desligado para quase tudo) | `validar_plano.py`:669-673 | Erro só para subida com 0 vendidas e para subida em D0 com unidade livre. Rodar antes em modo aviso | Skill | Dezembro |
| C4 | O motor conta reserva de lote suspeito como venda: sobe a King Spa 7 de R$ 1.110 para R$ 3.087 e derruba a Balcony para R$ 686 em 13-16/12 | `rev_c/plano.json` | `reservas_suspeitas.json` pelo critério "3 ou mais no mesmo minuto"; desconta só do que sobe preço e da regra dos 80% | Skill | Dezembro |
| O5, O6 | Nenhuma gravação desde 27/11; 6 quartos recusados; sem fila de pendentes; 20 recálculos em 28-29/11 sem gravar | REG:6997-6998, :7014, :7019; `recalculos.json` | Fila em disco com validade curta. Nova tentativa só na rotina seguinte. Recusa por 24 h: chamado ao PriceLabs | Skill; dono abre o chamado | Já |
| O1, R12 | Reinícios derrubam as rotinas (35 a 40 de cerca de 110, est. do auditor, não reconferido) | REG:5108, :6727, :6883, :6939, :6997; `aprendizados.md`:401-537 | Plano validado em disco com marcador de "gravado". D0-D7 logo após o motor. Refatoração só depois de 03/01 | Skill; a causa é do serviço | Dezembro |
| O2 | Gravações param em pedido de aprovação que ninguém vê; só 5 ferramentas de leitura liberadas | `.claude/settings.json`; REG:6748, :6997 | Liberar o mínimo (decisão 12). A skill não edita permissões | Dono | Esta semana |
| R8, O7, E3 | O piso de R$ 500 não é garantido: Moinhos 01/12 a R$ 351 (27% do enviado), King Spa 7 22/12 direta a R$ 450, Panorâmica I 11-12/12 direta a R$ 1.643 nas 2 noites | REG:7002-7003; `aprendizados.md`:593 | Tabela mínima do direto. Você confere qual tarifa gerou os R$ 351 (pode ser líquido ou parcial). Alerta em reais. Não recalibrar o fator por uma reserva | Dono; skill | Esta semana |
| O8, R10 | Dias de semana de dezembro quase vazios (01-03/12: 38 de 45 livres no Recanto, 36 de 45 na Villa). A escada sobe noite atrás da curva (27 passos hoje) | CAL; `pace.out`; PEN `escada-nao-sobe-atras-20261123` | É ordem sua (`dono-2026-11-01-subir-com-reservas`). Decisões 5 e 13 | Dono decide | Esta semana |
| **MÉDIA** | | | | | |
| R5, C9, O10 | Fatores públicos não fecham (2.4). 42 passos sem chegada ao canal confirmada | `quartos.json`:403-410; REG:7025; `passos.json` | Medir 3 noites por tipo. Recanto a 0,60 se confirmar. Na Villa, não embutir o fator da promoção | Skill; dono tira a promoção | 1ª segunda com busca |
| R2, E11, E1 | De 01/03 em diante não há régua nem ordem; o piso de R$ 850 volta; Balcony igual ou acima da King Spa mais barata em 186 de 275 noites de março a novembro | ORD (`ate` 28/02); CAL; BK 02→03/03 | Régua de março a julho até 31/12 e ordem "plano mar-nov". Corrigir a base da Balcony. Varredura da Regra G em 12 meses | Skill mede; dono ordena | 31/12 |
| C5 | O plano do motor é reprovado pelo próprio validador com 8 de 9 na Villa (43 itens recortados à mão para 11) | PEN `motor-balcony-80-confirmacao-20261112` | O motor emite o item de confirmação da Balcony; teste | Skill | Dezembro |
| C6, O14 | Apagar e regravar são dois planos sem amarração (10 noites hoje) | `pace.py`:1318-1325; `fatiar_payload.py`:46-71 | Validar juntos; gravar o par em sequência; preferir sobrescrever | Skill | Dezembro |
| C7 | 37 passos sem marca de envio travam a cadência | `passos.json`; `pace.py`:457-458 | `marcar-envio` também na rotina leve e no plano B | Skill | Já |
| R7, O12 | 9 decisões pendentes desde 27/11; perguntas em 5 documentos | EDJ:787-882; PEN | Fila única; até 3 perguntas por dia; sem resposta vale a opção conservadora | Skill | Já |
| R11 | Documentos de estratégia parados em 21-30/10 | `estrategia.md`:1, :33, :54, :68; P12:1-3, :170, :339 | Aviso no topo agora; reescrita depois das suas respostas | Skill | Janeiro |
| R14 | Picos de 2027 incoerentes: King Spa 7 a R$ 5.000 em 28-29/05 (0 de 7); domingo 24/01 mais caro que sexta e sábado | CAL | Decisão 20; conferir 24/01; feriados de 2028 até 15/12 | Skill | 15/12 e 27/03 |
| E9 | Moinhos: sexta e sábado iguais ou mais baratos que a quinta em janeiro (R$ 1.595 contra R$ 1.654) | CAL | Refazer a régua (vence em 04/12); decisão 24 | Skill; dono | 04/12 |
| O13 | Operação parou por fatura (16/11), limite de uso e mudança manual não vista por 2 dias | REG:5238, :5265, :4868 | Checagem de saúde em toda rotina; débito automático | Skill; dono | Dezembro |
| **BAIXA** | | | | | |
| R9 | Preço = piso = teto de dezembro a fevereiro (desenho documentado); teste da King Spa 7 vence em 07/12 sem rodar | CAL; `regras.md`:272, :278 | Escrever o porquê; decisão 16 | Skill; dono | 07/12 |
| R16, E6 | Panorâmica II acima da Panorâmica I em 41 noites de dezembro a março (89 no ano) | CAL | Arredondar o teto para baixo; regravar a partir de 03/12 | Skill | 1ª gravação |
| E8 | Réveillon: estado parado desde 17/11. Em 30/12 há mais unidades livres que em 31/12: 5 a mais no Recanto e 5 a mais na Villa (6 livres contra 1). O Recanto já aparece a R$ 3.242-3.422 por noite na página | `reveillon_250k.json`; CAL; BK | Não subir o máximo. Oferecer 29→31 no direto | Skill e recepção | Já |
| E12 | King Spa 7 na sexta 04/12 com mínimo 1. A Villa vende 2 noites em 01→03/01 e em 09→11/07 com regra de 3, e 1 noite em 13 e 20/07 com regra de 2 | CAL; BK | Regravar 04/12. Auditar restrições no Beds24 | Skill | Com o token |
| R13, O11 | Pendências com campos inconsistentes: 101 abertas, 61 suas, 5 em urgência 0; 5º lote sem responsável | PEN | Padronizar campos, teste de esquema, rever os 24 itens de outubro | Skill | Dezembro |
| C8 | Âncora de mercado de 19/11 (11 dias; limite 10) | `ancora_mercado.json`; `pace.py`:1018 | Refazer antes de gravar proteções | Skill | Esta semana |
| C10, C11 | Regras lidas sem conferência de idade; mescla do recálculo não confere se ficou salvo | `pace.py`:1384-1393; `mesclar_recalculo.py`:29-58 | Recusar regras anteriores à última gravação; copiar mínimo e máximo | Skill | Dezembro |

### 2.4 Números que hoje não fecham
- **Recanto, público ÷ enviado:** 0,585 na lista de busca; 0,66 a 0,72 na página de quartos (08/12: Moinhos R$ 840 sem café e R$ 887 com café); 0,495 nas datas de fevereiro; 0,54 a 0,65 em agosto e setembro. Quem abre a página paga 13% a 23% a mais do que viu na busca.
- **Villa, público ÷ enviado:** 0,60 a 0,64 no fim de semana comum; 0,415 em 08/12 e 0,54 em 15/12 (dia útil, medidos hoje); 0,36 a 0,44 no Natal e no Réveillon; 0,507 nas King Spa em junho; 0,44 a 0,46 pelo plano 419782010 em outubro.
- **Genius 3 da Villa:** o fator do contexto (0,53) dá valor acima do público medido, o que é impossível. Neste relatório ele é nominal.
- **Onde o medido indica piso furado ou em risco:**
  - Villa em dia útil com a promoção (13-16/12; março; agosto a novembro): público estimado de R$ 420 a R$ 510.
  - Natal e Réveillon da Villa: vendidos a 36-44% do enviado.
  - Carnaval do Recanto: diária recebida perto de R$ 690 (est.), contra R$ 800 líquidos.
- **Como resolver:** auditoria sua na extranet, um PDF ou busca logada por tipo de noite, e o Beds24 de volta.

---

## 3. Concorrência

### 3.1 Mapa
Fim de semana 11→13/12, quarto com hidro, público por noite (BK de 30/11).

| Faixa | Quem | Leitura |
|---|---|---|
| R$ 2.000+ · nota 9,1-9,8 | L.A.H., Villa Casato, Secreto | luxo com piscina, spa e restaurante |
| R$ 1.500-1.800 · nota 9,3-9,7 | Champet, DOM, Villa Capivary, Murano | boutique com lazer ou no Capivari |
| R$ 1.416-1.763 · nota 8,4 | **Recanto** | preço do grupo acima, com nota 0,9 a 1,3 ponto menor |
| R$ 930-1.200 · nota 8,9-9,7 | Matsubara, Ascona, Lavandas | Capivari a pé |
| R$ 983 (média de R$ 2.045 na sexta e R$ 1.041 no sábado) · nota 8,3, sem banheira | **Balcony da Villa** | mais cara que a hidro com varanda da Casa Redonda (R$ 780) |
| R$ 690-780 · nota 9,2-9,6 | Casa Redonda, Geada | melhor custo-benefício com hidro |

Na terça o mercado com hidro se comprime em R$ 528-630. A King Spa da Villa fica em R$ 601-605. O Recanto fica em R$ 837-912.

### 3.2 Duas réguas, dois retratos
- **Régua comparável** (sua ordem `dono-2026-11-18-suites-comparaveis`: só suíte com banheira e café): dezembro com mediana de R$ 918 na semana e R$ 1.432 no fim de semana; terça 12/01 com mediana de R$ 1.048 (n = 24) (`ancora_mercado.json`, buscas de 19/11). Por ela o Recanto está no p45-p50. Ela só existe até 27/02.
- **Busca ampla com filtro de hidro** (menor tarifa do hotel, que pode ser quarto sem banheira): mediana de R$ 528 na terça e R$ 745-863 no fim de semana de dezembro. Por ela o Recanto está no p69 a p89.
- **Leitura:** a sua ordem manda decidir preço pela régua comparável; a busca ampla mostra o que o hóspede vê ao lado. A ocupação dá o veredito: 04-05/12 lotou a R$ 1.361 (26 de 30), mas os dias de semana estão em 11-17% e o 11-12/12 em 8 de 30 a 11 dias.

### 3.3 Onde ganhamos
- **Produto:** hidro e vista em todas as suítes do Recanto (`mercado.md`:24).
- **Cancelamento:** grátis até 1 a 2 dias antes; nos concorrentes medidos em 11→13/12, grátis até 03-05/12 (6 a 8 dias antes) ou não reembolsável (BK).
- **Villa na terça:** King Spa de 40 m² a R$ 601.
- **Nichos:** aceitamos pet; a Villa já é 18+ e não comunica.
- **Réveillon curto:** vendemos 2 a 3 noites; DOM, Casa Redonda, Chateau, Lavandas e Secreto só vendiam 29/12→02/01 (levantamento de 27/11).
- **Preço dinâmico:** em julho os concorrentes ainda estão com tabela fixa.

### 3.4 Onde perdemos
- **Nota:** 8,4 e 8,3, contra 8,9 a 9,8. No Google, 4,1 e 4,0 contra 4,5 a 5,0 (`mercado.md`:136).
- **Localização:** cerca de 2,4 e 2,6 km do Capivari (est. por coordenadas).
- **Anúncio da Villa:** sem "Jacuzzi", Wi-Fi e aquecimento; fora do filtro de hidro em 6 de 7 buscas (BK).
- **Anúncio do Recanto** (`accommodations_details` de 30/11): endereço antigo; "quadra de tênis", "boliche" e "arco e flecha" na lista (confirmar se existem); nomes de quarto genéricos; tarifa sem café como menor preço.
- **Check-out:** 11h, contra 12h do mercado.
- **Canal direto:** em 06/10 o site estava 50% a 89% mais caro que a Booking (`mercado.md`:125). Não remedido.
- **Tendência (inferência):** a oferta boutique com hidro e nota alta cresce (Champet, Murano, Charmê).

---

## 4. Os 12 meses, mês a mês

### 4.1 Convenções
- **Referências:** Recanto = Moinhos; Villa = King Spa 7. Os outros quartos estão na tabela 4.4.
- **Balcony:** 10% abaixo da suíte com banheira livre mais barata da Villa (ordem `dono-2026-10-07-regra-g`). De março a novembro essa âncora é a King Spa 2, que está abaixo da King Spa 7.
- **Contas do Recanto:** público = enviado × 0,585; Genius 3 = enviado × 0,41 (domingo a quinta) e × 0,425 (sexta, sábado e feriado).
- **Contas da Villa:** público = enviado × 0,637 (fim de semana e feriado) e × 0,38 a 0,44 (dia útil, com a promoção suspeita); Genius 3 = enviado × 0,53 e × 0,575, nominal (2.4).
- **"Manter"** = está no calendário de hoje (valor típico do mês em CAL). **"Proposta dN"** = só entra com o seu sim na decisão N da seção 7.
- **Concorrência** = p25-p50-p90 do público por noite na **busca ampla** (menor tarifa de hotéis com filtro de hidro; não é a régua comparável da sua ordem de 18/11). A régua comparável aparece onde existe (dezembro a fevereiro).
- **Estadia mínima padrão** (ordem `dono-2026-11-04-estadia-dia-chegada`): chegada de domingo, terça e quinta com 1 noite; demais dias com 2.

### 4.2a Demanda, concorrência, estadia e ação

| Mês | Demanda e eventos | Busca ampla (p25-p50-p90) · régua comparável (p50) | Estadia mínima | Ação principal |
|---|---|---|---|---|
| Dez/26 | Semana muito baixa até 17/12. Natal na sexta: mercado em 41,7% e 31,5% em 25-26/12, o dobro do ano passado. Réveillon em 48-56% | Semana 340-528-1.190 · 918. Fds 600-820-1.771 · 1.432. Natal 731-1.080-2.220 · 1.605. Réveillon 1.202-1.750-2.783 · 2.123 (n = 35 a 49) | Padrão; Natal 2 (hoje só 23→25); Réveillon 2 a 4 desde 30/12 | Token, lotes, decisões 1, 2 e 9. Sem desconto no Réveillon antes de 20/12 |
| Jan/27 | Férias de verão, média-baixa, mês mais chuvoso. Mercado em 11% (fechou em 36-45%). Aniversário de SP 22-24/01 | Semana 325-384-1.198 (n = 7) · 1.048. Fds 630-710-1.450 (n = 16) · 1.127-1.157. SP 655-716-1.100 · 1.051 | Padrão; SP 2. Proposta d21: 1 noite de domingo a quinta | Decisão 24 (dia útil) e inversão sexta/sábado contra quinta |
| Fev/27 | Carnaval 05-09/02. Depois, o vale. Mercado em 4-6% | Carnaval 809-1.062-2.286 (n = 7) · 1.290. Fds pós 602-631-1.409. Semana não medida · 927 | Carnaval 3; padrão no resto | Decisão 19: subir o Carnaval do Recanto e achar o desconto extra de fevereiro |
| Mar/27 | Vale do ano. INDOMIT 18-20/03. Páscoa 25-27/03 | Fds 601-770-1.382 (n = 8). Páscoa 812-997-2.011 (n = 15). Comparável não medida | Padrão; Páscoa 2 | Ordem "plano mar-nov" até 31/12 (d14). Balcony (d15) |
| Abr/27 | Outono. Tiradentes na quarta | Fds 733-959-1.810. Tiradentes 392-630-1.614 (n = 8). Comparável não medida | Padrão; Tiradentes 2 (proposta d18: 1) | Tiradentes com 1 noite. Confirmar o Festival em 04/04 |
| Mai/27 | Pré-temporada. Corpus Christi 26-29/05 (em 2026: 95-98%) | Fds 922-1.012-1.725. 1º de maio 933-1.234-1.865. Corpus Christi 1.277-1.335-1.994 (n = 12). Comparável não medida | Padrão; Corpus Christi 3 | Decisão 20: teto na King Spa 7 em 28-29/05 |
| Jun/27 | Alta. Namorados no sábado 12/06 (em 2026: 83-87%). Recesso de 24/06 a confirmar | Semana 420-520-1.179. Fds 780-1.145-1.569. Namorados 924-1.089-1.607 (n = 13-14). Comparável não medida | Padrão; Namorados 2 | Decisão 29 (descida do dia útil em datas marcadas). Pacote de Namorados |
| Jul/27 | Pico do ano. 9 de Julho (em 2026: 96%). Festival com datas estimadas. Mercado em 3-5%; **nós em 0,2% (Recanto) e 1,1% (Villa)** | Semana 809-1.028-1.494. Fds 1.344-1.415-1.882. 9 de Julho 1.318-1.405-1.781 (n = 8). Comparável não medida | 9 de Julho 3; fds 2; semana 2 em 11-26/07 | Não baixar. Revisão em 11/03 (D-120) para as duas pousadas e gatilho em 09/05 (d30). Corrigir a estadia da Villa na Booking |
| Ago/27 | Queda depois do inverno. Dia dos Pais 06-08/08. Mercado fez 34-43% | Fds 628-761-1.324 (n = 11). Semana: Airbnb p50 de cerca de R$ 645 (PL) | Padrão | Mês de maior risco: descida logo após o Festival, base de inverno, Google só em dia útil |
| Set/27 | 7 de Setembro na terça. CBQ 15-18/09 e L'Étape 24-25/09, confirmados | 7/9: busca ampla 655-1.022-1.568 (n = 10); por quarto com hidro 1.577-1.848-2.870 (n = 6, só Lavandas e L.A.H.) | 7/9 com 3 nas 4 noites | Decisão 26: regra de evento |
| Out/27 | 12/10 na terça. Oktoberfest estimada. Finados 29/10-01/11 | 12/10 620-1.070-1.547 (n = 11). Finados n = 1 (Lavandas R$ 883) | Feriadão 3 em sexta e sábado, 2 em domingo e segunda | Auditar o plano 419782010 |
| Nov/27 | Proclamação 12-14/11. Consciência Negra no sábado, sem ponte | Proclamação 752-1.132-1.387 (n = 9). 19-21/11 n = 1 (Lavandas R$ 1.089) | Proclamação 2 | Registrar a meta. Medir de novo em D-120 |

### 4.2b Metas por pousada e vendido hoje
Metas em R$ mil (MET `por_pousada` de novembro a abril; P12:134-144 de maio a outubro, estimativa a confirmar). Vendido = suítes-noite em CAL, sem Afrodite (15 unidades por pousada), bruto com os lotes.

| Mês | Recanto: mínimo / base / realista / máximo | Villa: mínimo / base / realista / máximo | Vendido Recanto | Vendido Villa | Provável |
|---|---|---|---|---|---|
| Nov/26 | 220 / 145 / 183 / 215 | 150 / 130 / 162 / 195 | não apurado | não apurado | fechar em 01/12 |
| Dez/26 | 350 / 211 / 265 / 312 | 300 / 206 / 257 / 308 | 95 de 465 (20,4%) | 164 de 465 (35,3%) | 166 + 186 = 352 (est. 27/11) |
| Jan/27 | 350 / 163 / 206 / 242 | 300 / 154 / 192 / 231 | 28 de 465 (6,0%) | 43 de 465 (9,2%) | 177 + 130 = 307 (est. 27/11) |
| Fev/27 | 220 / 113 / 142 / 167 | 150 / 103 / 129 / 154 | 19 de 420 (4,5%) | 13 de 420 (3,1%) | sem projeção |
| Mar/27 | 220 / 107 / 135 / 159 | 150 / 102 / 127 / 153 | 9 de 465 | 14 de 465 | sem projeção |
| Abr/27 | 220 / 165 / 208 / 245 | 150 / 154 / 193 / 231 | 0 de 450 | 9 de 450 | sem projeção |
| Mai/27 | 220 / — / 299 / — | 150 / — / 247 / — | 16 de 465 | 6 de 465 | sem projeção |
| Jun/27 | 350 / — / 347 / — | 300 / — / 287 / — | 12 de 450 | 9 de 450 | sem projeção |
| Jul/27 | 350 / — / 447 / — | 300 / — / 370 / — | 1 de 465 | 5 de 465 | sem projeção |
| Ago/27 | 350 / — / 234 / — | 300 / — / 194 / — | 3 de 465 | 0 de 465 | sem projeção |
| Set/27 | 220 / — / 217 / — | 150 / — / 180 / — | 2 de 450 | 1 de 450 | sem projeção |
| Out/27 | 220 / — / 178 / — | 150 / — / 147 / — | 3 de 465 | 1 de 465 | sem projeção |
| Nov/27 | sem meta registrada | sem meta registrada | 0 de 450 | 0 de 450 | sem projeção |

- **Março e abril, duas leituras no mesmo arquivo:** o bloco `meses` dá R$ 323,7 mil e R$ 396,8 mil; `por_pousada` soma R$ 262,1 mil e R$ 400,8 mil. Adotei `por_pousada`, a mesma da tabela do plano de 12 meses. A diferença de março (R$ 62 mil) parece ser o efeito da Páscoa, contado só em `meses` (hipótese). Fica como pendência do arquivo de metas (decisão 38).
- **Receita vendida** (EDJ §2.1, 27/11): dezembro R$ 57,7 mil no Recanto e R$ 113,3 mil na Villa (cerca de R$ 85,9 mil sem os lotes, est.); janeiro R$ 26,1 mil e R$ 31,5 mil. Não foi refeita hoje: precisa do Beds24.

**Metas por feriado** (MET `feriados`, piso / base / meta em R$ mil; vendido de hoje em CAL, sem Afrodite):

| Feriado | Piso / base / meta | Vendido Recanto | Vendido Villa |
|---|---|---|---|
| Festas 18/12-02/01 | 237 / 322 / 395 | — | — |
| Natal 24-26/12 | 55,4 / 76,1 / 94,1 | 3 de 45 | 7 de 45 |
| Réveillon 29/12-02/01 | 115,0 / 156,9 / 188,4 | 21 de 75 | 31 de 75 (com lotes) |
| Aniversário de SP 22-24/01 | 33,6 / 47,4 / 60,1 | 3 de 45 | 1 de 45 |
| Carnaval 05-09/02 | 101,4 / 122,4 / 150,1 | 12 de 75 | 6 de 75 |
| Páscoa 25-27/03 | 55,8 / 70,3 / 87,0 | 0 de 45 | 5 de 45 |
| Tiradentes 20-21/04 | 21,6 / 28,2 / 35,4 | 0 de 30 | 2 de 30 |
| Corpus Christi, Namorados, 9 de Julho, 7/9, 12/10, Finados, Proclamação | sem meta registrada | 4 de 60; 5 de 30; 0 nos demais | 1 de 60; 6 de 30; 0 nos demais |

### 4.3 Preço recomendado em três valores

**Dez/26**

| Pousada | Tipo de noite | Enviado | Público (conta) | Genius 3 (conta) | Situação |
|---|---|---|---|---|---|
| Recanto | Dia útil (até 22/12) | 1.267 | × 0,585 = 741 | × 0,41 = 519 | manter |
| Recanto | Fds 11-12/12 | 2.135 | × 0,585 = 1.249 | × 0,425 = 907 | manter |
| Recanto | Fds 18-19/12 | 1.619 | × 0,585 = 947 | × 0,425 = 688 | manter |
| Recanto | Natal 23-24/12 | 2.803 | × 0,585 = 1.640 | × 0,425 = 1.191 | manter até 09/12 |
| Recanto | Natal 25-26/12 | 2.264 | × 0,585 = 1.324 | × 0,425 = 962 | manter |
| Recanto | Réveillon 30-31/12 | 4.974 | × 0,585 = 2.910 | × 0,425 = 2.114 | manter |
| Villa | Dia útil | 1.376 | × 0,38 a 0,44 = 523 a 605 | × 0,53 = 729 | manter |
| Villa | Fds 18-19/12 | 2.161 | × 0,637 = 1.377 | × 0,575 = 1.243 | manter |
| Villa | Natal 25-26/12 | 3.863 | × 0,637 = 2.461 | × 0,575 = 2.221 | manter |
| Villa | Réveillon 30-31/12 | 4.988 | × 0,637 = 3.177 | × 0,575 = 2.868 | manter |

- **Festas da Villa:** a conta com 0,637 é a vitrine sem a promoção. Com ela, o medido é R$ 1.706 por noite no Natal (25→27/12) e R$ 1.978 no Réveillon. Por isso tirar a promoção e repor o enviado têm de ser no mesmo dia (decisão 4).
- **Réveillon do Recanto:** a página de quartos mostrou R$ 3.242-3.422 por noite, acima da conta pela busca.
- **Propostas d23:** Moinhos 11-12/12, se em 04/12 seguir abaixo de 3 de 7: 1.920 (× 0,585 = 1.123; × 0,425 = 816). King Spa 7 18-19/12 (3 de 30 na Villa): 1.700 (× 0,637 = 1.083; × 0,575 = 978).
- **Proposta d9:** Natal do Recanto em dois passos (valores na decisão).
- **Metas:** Natal 55,4 / 76,1 / 94,1; Réveillon 115,0 / 156,9 / 188,4.

**Jan/27**

| Pousada | Tipo de noite | Enviado | Público (conta) | Genius 3 (conta) | Situação |
|---|---|---|---|---|---|
| Recanto | Dia útil | 1.654 | × 0,585 = 968 | × 0,41 = 678 | manter (plano de 09/11) |
| Recanto | Fim de semana | 1.595 | × 0,585 = 933 | × 0,425 = 678 | manter |
| Recanto | 01-02/01 | 4.375 | × 0,585 = 2.559 | × 0,425 = 1.859 | proposta d3: 3.333 (× 0,585 = 1.950; × 0,425 = 1.417) |
| Recanto | Aniversário de SP | 1.912 | × 0,585 = 1.119 | × 0,425 = 813 | manter (piso de feriado) |
| Villa | Dia útil | 1.598 | × 0,38 a 0,44 = 607 a 703 | × 0,53 = 847 | manter |
| Villa | Fim de semana | 1.998 | × 0,637 = 1.273 | × 0,575 = 1.149 | manter |
| Villa | 01-02/01 | 4.988 | × 0,637 = 3.177 | × 0,575 = 2.868 | proposta d3: 2.747 (× 0,637 = 1.750; × 0,575 = 1.580), só sem a promoção |
| Villa | Aniversário de SP | 2.057 | × 0,637 = 1.310 | × 0,575 = 1.183 | manter (piso de feriado) |

- **Dia útil do Recanto:** medido R$ 958 em 12/01. Pela régua comparável (mediana de R$ 1.048, 19/11) está abaixo da mediana; pela busca ampla (mediana de R$ 384, n = 7) está no topo. Com 6% vendido, proponho descer (d24): 1.400 (× 0,585 = 819; × 0,41 = 574) e, a 21 dias com menos de 25% vendido, o piso de 1.220 (× 0,41 = 500).
- **Dia útil da Villa (d24):** 1.250 (× 0,53 = 662), só depois de a promoção sair. Com ela, 1.250 × 0,38 = 475, abaixo do seu piso. Enquanto ela existir, o enviado não desce de cerca de 1.320 (500 ÷ 0,38).
- **Fim de semana da Villa (d24):** 1.700 (× 0,637 = 1.083; × 0,575 = 978). Fonte: BK de 08→10/01, n = 16, alvo perto do p75-p90 da busca ampla (929-1.450); est.
- **Domingo 24/01** no máximo igual à sexta (hoje 2.135 contra 1.912).
- **Meta:** Aniversário de SP 33,6 / 47,4 / 60,1.

**Fev/27**

| Pousada | Tipo de noite | Enviado | Público (conta) | Genius 3 (conta) | Situação |
|---|---|---|---|---|---|
| Recanto | Dia útil | 1.478 | × 0,585 = 865 | × 0,41 = 606 | manter; proposta d24: 1.300 (760; 533) |
| Recanto | Fim de semana | 1.560 | × 0,585 = 913 | × 0,425 = 663 | manter |
| Recanto | Carnaval 05-09/02 | 1.912 | × 0,585 = 1.119 | × 0,425 = 813 | proposta d19: 2.250 (× 0,585 = 1.316; × 0,425 = 956) |
| Villa | Dia útil | 1.436 | × 0,38 a 0,44 = 546 a 632 | × 0,53 = 761 | manter |
| Villa | Fim de semana | 1.894 | × 0,637 = 1.206 | × 0,575 = 1.089 | manter |
| Villa | Carnaval | 2.057 | × 0,637 = 1.310 | × 0,575 = 1.183 | manter até 30% vendido; depois +5% por degrau |

- **Vitrine medida em fevereiro é menor:** fator 0,495 no Recanto e 0,517 na Villa. O Carnaval do Recanto aparece a R$ 946 por noite. Sem achar esse desconto extra, a diária recebida da Moinhos fica perto de R$ 690 (est.), abaixo dos R$ 800.
- **Meta:** Carnaval 101,4 / 122,4 / 150,1.

**Mar/27**

| Pousada | Tipo de noite | Enviado | Público (conta) | Genius 3 (conta) | Situação |
|---|---|---|---|---|---|
| Recanto | Dia útil | 1.232 | × 0,585 = 721 | × 0,41 = 505 | manter (piso) |
| Recanto | Fim de semana | 2.018 | × 0,585 = 1.181 | × 0,425 = 858 | como está, se o piso de R$ 850 voltar; proposta d14: 1.700 (995; 723) |
| Recanto | Páscoa 25-27/03 | 2.381 | × 0,585 = 1.393 | × 0,425 = 1.012 | manter (piso registrado de R$ 1.000 líquidos) |
| Villa | Dia útil | 1.140 | × 0,38 a 0,44 = 433 a 502 | × 0,53 = 604 | manter; alerta de piso |
| Villa | Fim de semana | 2.220 | × 0,637 = 1.414 | × 0,575 = 1.277 | manter; a estudar (d25) |
| Villa | Páscoa | 3.152 | × 0,637 = 2.008 | × 0,575 = 1.812 | manter; a estudar (d25) |

- **Dia útil da Villa:** medido hoje em 02→03/03, a King Spa 2 aparece a R$ 501-520, colada no piso antes de qualquer Genius.
- **A estudar (d25), est.:** King Spa 7 no fim de semana a 1.650 (1.051; 949) e na Páscoa a 2.350 (1.497; 1.351). Fonte: BK de 12→14/03 (n = 8) e 25→28/03 (n = 15), alvo entre p75 e p90 da busca ampla.
- **Páscoa:** medir em 09/02 e 05/03 (d28).
- **Meta:** Páscoa 55,8 / 70,3 / 87,0.

**Abr/27**

| Pousada | Tipo de noite | Enviado | Público (conta) | Genius 3 (conta) | Situação |
|---|---|---|---|---|---|
| Recanto | Dia útil | 1.232 | × 0,585 = 721 | × 0,41 = 505 | manter |
| Recanto | Fim de semana | 2.018 | × 0,585 = 1.181 | × 0,425 = 858 | manter |
| Recanto | Tiradentes 20-21/04 | 1.912 | × 0,585 = 1.119 | × 0,425 = 813 | manter; d18 |
| Villa | Dia útil | 1.263 | × 0,38 a 0,44 = 480 a 556 | × 0,53 = 669 | manter; alerta de piso |
| Villa | Fim de semana | 2.319 | × 0,637 = 1.477 | × 0,575 = 1.333 | manter; a estudar (d25): 1.650 |
| Villa | Tiradentes | 2.057 | × 0,637 = 1.310 | × 0,575 = 1.183 | manter |

- **Tiradentes:** 5 de 8 concorrentes cobram preço de dia útil (R$ 330-787). Alternativa só com o seu sim (d18): Recanto a 1.500 (878; 638), abaixo do piso de feriado.
- **Meta:** Tiradentes 21,6 / 28,2 / 35,4.

**Mai/27**

| Pousada | Tipo de noite | Enviado | Público (conta) | Genius 3 (conta) | Situação |
|---|---|---|---|---|---|
| Recanto | Dia útil | 1.232 | × 0,585 = 721 | × 0,41 = 505 | manter |
| Recanto | Fim de semana | 2.045 | × 0,585 = 1.196 | × 0,425 = 869 | manter |
| Recanto | Corpus Christi 28-29/05 | 2.719 | × 0,585 = 1.591 | × 0,425 = 1.156 | manter; com 50% vendido, subir a 3.050-3.400 |
| Villa | Dia útil | 1.511 | × 0,38 a 0,44 = 574 a 665 | × 0,53 = 801 | manter |
| Villa | Fim de semana | 2.543 | × 0,637 = 1.620 | × 0,575 = 1.462 | manter; a estudar (d25): 1.900 |
| Villa | Corpus Christi 28-29/05 | 5.000 | × 0,637 = 3.185 | × 0,575 = 2.875 | proposta d20: 3.750 (2.389; 2.156) |

- Quarta e quinta do Corpus Christi: Moinhos 2.381 e King Spa 7 2.627.
- Com o fator medido nas King Spa em junho (0,507), 3.750 dá cerca de R$ 1.900 públicos, entre o p75 e o p90 (BK de 27→30/05, n = 12). King Spa 2 de 4.291 para 3.300-3.500. Balcony mantém 2.836.
- Sem meta de feriado registrada.

**Jun/27**

| Pousada | Tipo de noite | Enviado | Público (conta) | Genius 3 (conta) | Situação |
|---|---|---|---|---|---|
| Recanto | Dia útil | 1.543 | × 0,585 = 903 | × 0,41 = 633 | manter até D45; proposta d29: 1.350 (790; 554) |
| Recanto | Fim de semana | 2.650 | × 0,585 = 1.550 | × 0,425 = 1.126 | manter até D60; proposta d29: 2.450 (1.433; 1.041) |
| Recanto | Namorados 11-12/06 | 2.716 | × 0,585 = 1.589 | × 0,425 = 1.154 | manter; escada de alta (d30) |
| Villa | Dia útil | 1.960 | × 0,38 a 0,44 = 745 a 862 | × 0,53 = 1.039 | manter até D45; proposta d29: 1.500 (570 a 660; 795) |
| Villa | Fim de semana | 3.313 | × 0,637 = 2.110 | × 0,575 = 1.905 | manter até D60; proposta d29: 2.750 (1.752; 1.581) |
| Villa | Namorados | 3.635 | × 0,637 = 2.315 | × 0,575 = 2.090 | manter (medido R$ 1.841, fator 0,507) |

- **Balcony em dia útil:** está em 2.005, acima da King Spa 2 (1.682) e com 0 vendidas. Pela Regra G: 0,9 × 1.682 = 1.514 (× 0,49 medido = 742 públicos; × 0,53 = 802). Corrigir já (d15). Quando a King Spa 2 descer, a Balcony acompanha a 0,9.
- **Namorados:** já temos Moinhos 2 de 7 e King Spa 7 3 de 7 (a conferir contra os lotes).

**Jul/27**

| Pousada | Tipo de noite | Enviado | Público (conta) | Genius 3 (conta) | Situação |
|---|---|---|---|---|---|
| Recanto | Dia útil | 1.817 | × 0,585 = 1.063 | × 0,41 = 745 | manter |
| Recanto | Fim de semana | 2.527 | × 0,585 = 1.478 | × 0,425 = 1.074 | manter |
| Recanto | 9 de Julho 09-10/07 | 2.801 | × 0,585 = 1.639 | × 0,425 = 1.190 | manter; degraus de alta (d30) |
| Villa | Dia útil | 2.216 | × 0,38 a 0,44 = 842 a 975 | × 0,53 = 1.174 | manter |
| Villa | Fim de semana | 3.434 | × 0,637 = 2.187 | × 0,575 = 1.975 | manter; gatilho em 09/05 |
| Villa | 9 de Julho | 3.839 | × 0,637 = 2.445 | × 0,575 = 2.207 | manter (medido R$ 2.060, fator 0,537) |

- **Dia útil da Villa:** o fator medido em julho foi cerca de 0,60 (R$ 1.138-1.203). A promoção de semana não aparece nessas datas.
- **Sem desconto antes de D-10.** Estamos atrás do mercado (0,2% e 1,1% contra 3-5%), com base pequena demais para mexer em preço: primeiro conferir visibilidade e estadia.

**Ago/27**

| Pousada | Tipo de noite | Enviado | Público (conta) | Genius 3 (conta) | Situação |
|---|---|---|---|---|---|
| Recanto | Dia útil | 1.274 | × 0,585 = 745 | × 0,41 = 522 | manter |
| Recanto | Fim de semana | 2.204 | × 0,585 = 1.289 | × 0,425 = 937 | manter |
| Villa | Dia útil | 1.584 | × 0,38 a 0,44 = 602 a 697 | × 0,53 = 840 | manter; a estudar (d25) |
| Villa | Fim de semana | 2.722 | × 0,637 = 1.734 | × 0,575 = 1.565 | manter; a estudar (d25) |

A estudar (d25), est.: Villa a 1.150 no dia útil (só sem a promoção: × 0,53 = 610) e 1.750 no fim de semana (1.115; 1.006). Fonte: BK de 06→08/08 (n = 11, p75-p90 de 1.157-1.324) e PL.

**Set/27**

| Pousada | Tipo de noite | Enviado | Público (conta) | Genius 3 (conta) | Situação |
|---|---|---|---|---|---|
| Recanto | Dia útil | 1.232 | × 0,585 = 721 | × 0,41 = 505 | manter |
| Recanto | CBQ, quarta e quinta 15-16/09 | 1.232 | × 0,585 = 721 | × 0,41 = 505 | proposta d26: 1.950 (× 0,585 = 1.141; × 0,41 = 800) |
| Recanto | CBQ, sexta e sábado 17-18/09 | 2.006 | × 0,585 = 1.174 | × 0,425 = 853 | manter no mínimo isso |
| Recanto | Fim de semana | 2.029 | × 0,585 = 1.187 | × 0,425 = 862 | manter |
| Recanto | L'Étape 24-25/09 | 2.052 | × 0,585 = 1.200 | × 0,425 = 872 | proposta d26: 2.381 (1.393; 1.012) |
| Recanto | 7 de Setembro, 4 noites | 2.381 | × 0,585 = 1.393 | × 0,425 = 1.012 | manter (piso registrado de R$ 1.000 líquidos); d27 |
| Villa | Dia útil | 1.476 | × 0,38 a 0,44 = 561 a 649 | × 0,53 = 782 | manter |
| Villa | Fim de semana | 2.359 | × 0,637 = 1.503 | × 0,575 = 1.356 | manter; a estudar (d25): 1.750 |
| Villa | 7 de Setembro, sexta e sábado | 2.806 | × 0,637 = 1.787 | × 0,575 = 1.613 | manter; d27 |
| Villa | 7 de Setembro, domingo e segunda | 2.575 | × 0,637 = 1.640 | × 0,575 = 1.481 | manter; d27 |

**Out/27**

| Pousada | Tipo de noite | Enviado | Público (conta) | Genius 3 (conta) | Situação |
|---|---|---|---|---|---|
| Recanto | Dia útil | 1.357 | × 0,585 = 794 | × 0,41 = 556 | manter |
| Recanto | Fim de semana | 2.072 | × 0,585 = 1.212 | × 0,425 = 881 | manter |
| Recanto | 12/10 e Finados, 4 noites | 2.381 | × 0,585 = 1.393 | × 0,425 = 1.012 | manter; d27 |
| Villa | Dia útil | 1.611 | × 0,38 a 0,44 = 612 a 709 | × 0,53 = 854 | manter |
| Villa | Fim de semana | 2.248 | × 0,637 = 1.432 | × 0,575 = 1.293 | manter; a estudar (d25): 1.750 |
| Villa | 12/10 e Finados | 2.593 e 2.575 | × 0,637 = 1.652 e 1.640 | × 0,575 = 1.491 e 1.481 | manter; d27 |

Enquanto o plano 419782010 existir, a King Spa aparece a R$ 1.120-1.195 nessas datas, seja qual for o enviado.

**Nov/27**

| Pousada | Tipo de noite | Enviado | Público (conta) | Genius 3 (conta) | Situação |
|---|---|---|---|---|---|
| Recanto | Dia útil | 1.289 | × 0,585 = 754 | × 0,41 = 528 | manter |
| Recanto | Fim de semana | 2.022 | × 0,585 = 1.183 | × 0,425 = 859 | manter |
| Recanto | Proclamação 12-14/11 | 2.381 | × 0,585 = 1.393 | × 0,425 = 1.012 | manter; d27 |
| Villa | Dia útil | 1.504 | × 0,38 a 0,44 = 572 a 662 | × 0,53 = 797 | manter |
| Villa | Fim de semana | 2.220 | × 0,637 = 1.414 | × 0,575 = 1.277 | manter; a estudar (d25): 1.750 |
| Villa | Proclamação | 2.701 (sex-sáb) e 2.575 (dom) | × 0,637 = 1.721 e 1.640 | × 0,575 = 1.553 e 1.481 | manter; d27 |

**Feriadões de setembro a novembro: qual piso vale (d27).** O calendário está no piso registrado de R$ 1.000 líquidos (`quartos.json`, `piso_real`): Moinhos 2.381, King Spa 7 2.575, King Spa 2 2.565. O contexto fala em R$ 800 líquidos. Se você confirmar R$ 800 para esses feriadões, a proposta coerente para as 4 noites e os 3 quartos da Villa é:
- King Spa 7 e King Spa 2: 2.052 (× 0,637 = 1.307; × 0,575 = 1.180) nas 4 noites, com o domingo nunca acima do sábado.
- Balcony: 0,9 × 2.052 = 1.847 (× 0,637 = 1.177; × 0,575 = 1.062).
- Recanto, domingo e segunda de ponte: 2.000 (1.170; 850); sexta e sábado ficam em 2.381.
- Fonte: BK de 03→07/09 e 08→12/10 (busca ampla p75 de 1.260-1.267); est. Sem o seu sim, fica tudo como está.

**Ressalvas de março a novembro**
- Amostras de 8 a 15 hotéis, a 3 a 12 meses, com tarifa de tabela, e pela busca ampla. A régua comparável desses meses não foi medida.
- Cada feriado pede nova medição em D-120, D-45, D-21 e D-7 antes de qualquer corte.
- Enquanto a promoção da Villa existir, nenhuma proposta de dia útil da Villa abaixo de cerca de 1.320 enviados entra.

### 4.4 Os 7 quartos, mês a mês
Mediana do enviado em CAL, dia útil / sexta e sábado (inclui as noites de feriado no dia da semana em que caem).

| Mês | Moinhos | Panorâmica I | Panorâmica II | Afrodite | King Spa 7 | King Spa 2 | Balcony |
|---|---|---|---|---|---|---|---|
| Dez/26 | 1.490 / 2.200 | 1.613 / 2.464 | 1.622 / 2.353 | 2.200 / 2.840 | 1.658 / 2.508 | 1.689 / 2.451 | 1.422 / 1.988 |
| Jan/27 | 1.654 / 1.654 | 1.658 / 1.998 | 1.670 / 1.924 | 2.020 / 2.300 | 1.598 / 1.998 | 1.600 / 2.057 | 1.435 / 1.791 |
| Fev/27 | 1.478 / 1.560 | 1.480 / 1.909 | 1.479 / 1.828 | 1.780 / 2.200 | 1.436 / 1.894 | 1.435 / 1.892 | 1.283 / 1.702 |
| Mar/27 | 1.232 / 2.018 | 1.228 / 2.220 | 1.240 / 2.046 | 1.548 / 3.000 | 1.140 / 2.220 | 979 / 1.905 | 1.201 / 1.905 |
| Abr/27 | 1.232 / 2.018 | 1.295 / 2.253 | 1.320 / 2.242 | 1.750 / 3.044 | 1.263 / 2.319 | 1.083 / 1.990 | 1.342 / 1.905 |
| Mai/27 | 1.232 / 2.045 | 1.511 / 2.639 | 1.510 / 2.417 | 2.041 / 3.475 | 1.511 / 2.543 | 1.296 / 2.182 | 1.550 / 1.905 |
| Jun/27 | 1.543 / 2.650 | 1.943 / 3.404 | 1.860 / 2.973 | 2.625 / 4.600 | 1.960 / 3.313 | 1.682 / 2.843 | 2.005 / 2.004 |
| Jul/27 | 1.817 / 2.527 | 2.245 / 3.433 | 2.067 / 2.830 | 3.033 / 4.640 | 2.216 / 3.434 | 1.901 / 2.947 | 2.200 / 2.200 |
| Ago/27 | 1.274 / 2.204 | 1.603 / 2.787 | 1.542 / 2.345 | 2.167 / 3.766 | 1.584 / 2.722 | 1.359 / 2.336 | 1.624 / 1.905 |
| Set/27 | 1.232 / 2.029 | 1.536 / 2.571 | 1.590 / 2.162 | 2.075 / 3.474 | 1.476 / 2.359 | 1.267 / 2.024 | 1.465 / 1.905 |
| Out/27 | 1.357 / 2.072 | 1.683 / 2.744 | 1.558 / 2.146 | 2.274 / 3.708 | 1.611 / 2.248 | 1.382 / 1.929 | 1.540 / 1.905 |
| Nov/27 | 1.289 / 2.022 | 1.594 / 2.412 | 1.526 / 2.132 | 2.154 / 3.258 | 1.504 / 2.220 | 1.290 / 1.905 | 1.584 / 1.905 |

- **Balcony:** de março a novembro fica acima da King Spa 2 em todos os dias úteis e empata ou quase em vários fins de semana (março e novembro: 1.905 = 1.905). Pela Regra G deveria estar em 0,9 × King Spa 2: por exemplo, março em 881 no dia útil e 1.715 no fim de semana.
- **King Spa 2 abaixo da King Spa 7** de março a novembro (13% a 15%): é ela a âncora da Balcony.
- **Recanto:** Panorâmica II acima da Panorâmica I nos dias úteis de dezembro, janeiro, março, abril e setembro (R16/E6).

---

## 5. Plano para atingir as metas

### 5.1 Preço e receita
- **Não perseguir o mínimo por preço alto.** Onde o realista fica abaixo do seu mínimo, a alavanca é ocupação de domingo a quinta e venda direta.
- **Curva certa:** dia útil perto do piso de R$ 500 no Genius 3 e picos protegidos. Dois pontos fora da curva hoje:
  - janeiro: dia útil do Recanto a R$ 968 de vitrine (1.654 × 0,585; medido R$ 958), com 6% vendido; está abaixo da mediana comparável (R$ 1.048) e no topo da busca ampla (R$ 384);
  - Carnaval: preço travado no piso, abaixo do que o mercado pede.
- **Escada de alta por ocupação nos picos**; descida em datas marcadas nos vales. Sem desconto antes de D-10 em festas e julho. As duas exceções que proponho (Natal do Recanto, d9; Páscoa, d28) antecipam essa regra e estão marcadas.
- **Villa:** com nota 8,3 não se sustenta acima do Recanto nem dos hotéis de nota 9,3 a 9,7. Isso vai contra o sentido das suas ordens de 02/11 e 04/11 para os fins de semana da Villa (faixas altas; não reconferi o texto literal), por isso está como "a estudar" (d25), depois da régua comparável.
- **Balcony:** 10% abaixo da suíte com banheira livre mais barata (ordem de 07/10). Não proponho Balcony mais barata que isso: você recusou em 09/11 e 16/11.
- **Fatores:** um por pousada e tipo de noite, medido em pelo menos 3 noites, com data (d22).

### 5.2 Canais e distribuição
- **Promoções e ofertas:** a skill é proibida de mexer em descontos de OTA e ofertas da Booking (`regras.md` §1). Tudo aqui é ação sua, e só sobre o que você não criou (planos 432138662 e 419782010 e promoções estranhas). As ofertas obrigatórias ficam.
- **Booking, Villa:** marcar Jacuzzi, Wi-Fi, aquecimento e "só adultos"; conferir por que a estadia de 3 noites não chega ao canal.
- **Booking, Recanto:** endereço e comodidades; nomes dos quartos; café em todas as tarifas; diferença de 13% a 23% entre busca e página; por que não aparece em 02→04/01 e em 06→09/02.
- **Fusão dos anúncios antigos:** pedir ao suporte (Recanto 9,3 com 1.138 avaliações; Villa 8,5 com 283; `mercado.md`:102).
- **Tarifa não reembolsável e cancelamento mais curto nos picos** (d36): em 2024 a Booking teve 42% (Recanto) e 50% (Villa) de reservas sem valor (P12:78). Altera o §1, por isso é decisão sua.
- **Airbnb, Expedia e Decolar:** corrigir títulos e tarifas erradas (`mercado.md`:106-124), em janeiro e fevereiro.

### 5.3 Venda direta
- **Tabela mínima permanente para a recepção** (decisão 6a): domingo a quinta, 10% abaixo do público, nunca abaixo do Genius 3 nem de R$ 500; sexta, sábado e festas, preço público com benefício.
- **Site nunca acima da Booking**, com pagamento garantido: 42% a 48% das reservas do site cancelam (P12:29).
- **WhatsApp Business** com catálogo e link de pagamento; meta de resposta em 5 minutos, das 8h às 22h (hipótese a testar).
- **CRM:** capturar contato no check-in; cupom de retorno de 10% a 15% de domingo a quinta (est.); lista para os vales.
- **Ondas à base** só depois de a conta da Villa estar segura.

### 5.4 Produtos e pacotes
Benefício, nunca preço público menor.

| Pacote | Data | Abrir venda | Formato |
|---|---|---|---|
| Natal e Réveillon | 23-27/12; 29/12-03/01 | já | 2 a 3 noites, ceia de parceiro, saída tardia |
| Aniversário e pedido de casamento | ano todo | jan/27 | decoração e espumante |
| Carnaval sem folia | 05-09/02 | dez/26 | 4 ou 5 noites, fondue, saída tardia |
| 3 noites em dia útil (casais 50+) | jan a mai; set a nov | jan/27 | fondue ou jantar de parceiro |
| Páscoa | 25-27/03 | jan/27 | quinta a domingo |
| Corpus Christi | 26-29/05 | 27/03 | mínimo de 3 noites |
| Namorados | 11-12/06 | 12/03 | 2 noites fixas; R$ 250 a R$ 400 acima da tarifa comum (est., a custear) |
| Julho e 9 de Julho | 03/07-01/08 | abr/27 | feriadão de 3 noites |

Lacunas a ocupar: hidro romântica de R$ 700 a R$ 1.000 no fim de semana; só adultos a preço médio (Villa); casal com pet; lareira elétrica na Afrodite e na King Spa 2 (custo a cotar, d31).

### 5.5 Marketing e growth hacking
- **Reputação é a alavanca de 12 meses:** check-out às 12h; QR do Google e WhatsApp 24 h depois; responder 100% em 48 h; ler as 50 piores avaliações de cada casa.
  - Meta: 8,7 a 8,8 até nov/2027. Conta (est., peso igual por avaliação): Villa (231 × 8,3 + n × 9,5) ÷ (231 + n) = 8,8 → n ≈ 165. Recanto (194 × 8,4 + n × 9,5) ÷ (194 + n) = 8,8 → n ≈ 111. As 194 do Recanto são do cadastro de 19/11.
- **Google:** Perfil da Empresa completo e links gratuitos no Google Hotels.
- **Instagram:** 3 Reels por semana e 1 microinfluenciador de casal por mês em permuta de domingo a quinta (hipótese; d31).
- **Mídia paga:** só depois de site e paridade corrigidos, a partir de março. Limite: custo por reserva abaixo da comissão da Booking (18%, referência do estudo de concorrência; d31).
- **Parcerias:** 5 a 8 parceiros com comissão ou permuta.

### 5.6 Operação, segurança e robustez da automação
- **Segurança:** token só nos segredos do ambiente; senha, duas etapas e limpeza de usuários na extranet; chamado na Booking; mudança pela tela sem autor conhecido vira alerta de segurança.
- **Modo degradado escrito em `regras.md`:** o que para e o que continua sem o Beds24; critério de lote (3 ou mais reservas no mesmo minuto); o que a recepção confere à mão (overbooking e chegadas).
- **Rotina retomável:** plano validado em disco com validade curta; D0-D7 primeiro, um quarto por chamada; fila de gravação; releitura das regras antes de cada fatia.
- **Checagem de saúde no início de toda rotina:** Beds24 responde? Último envio com menos de 26 h? Recálculo liberado? Mudança que não veio da API? Fila vazia?
- **Código:** C1, C2, C4, C5, C6 e C7 com testes, antes de religar a Regra G e a regra dos 80%.
- **Documentos:** aviso no topo agora; `estrategia.md` v3.0 e plano de 12 meses v2.0 em janeiro.

### 5.7 Calendário de execução

| Quando | O que fazer |
|---|---|
| 01/12 | Fechar novembro por pousada e recalibrar o índice (MET `acompanhamento`), assim que houver Beds24 ou Report Builder |
| 01-07/12 | Token. Segurança e lotes da Villa. Decisões 1, 2 e 9. Regravar os planos pendentes quando o PriceLabs aceitar. Régua em 04/12. Regra G e trava de D0-D7. Hidro marcada na Villa. Tabela do direto. Teste da King Spa 7 em 07/12 |
| 08-20/12 | 09/12: D14 do Natal. 11/12: D7 do fds 18-19/12. 13-15/12: D14 de 27-29/12. Feriados de 2028 até 15/12. 16/12: D7 do Natal. Sem desconto no Réveillon antes de 20/12. Carnaval: subir o Recanto e achar o desconto de fevereiro |
| 21-31/12 | Marcos do Réveillon (pedem o Beds24). Régua comparável de março a julho e ordem "plano mar-nov" até 31/12. Noites soltas de 30/12 no direto |
| Jan/27 | Dia útil (d24). Site e pagamento garantido. 50 piores avaliações. Abrir a Páscoa. Régua de fevereiro em 26/01. Reescrita dos documentos. Comando único de rotina |
| Fev/27 | Carnaval em escada. 09/02: Páscoa. Google Hotels. Expedia e Decolar. Cupom de retorno |
| Mar/27 | 05/03: Páscoa (d28). 11/03: revisão D-120 de julho nas duas pousadas. 12/03: venda de Namorados. 27/03: Corpus Christi. Mídia paga, se a paridade estiver certa |
| Abr/27 | 04/04: confirmar o Festival. 06/04: Tiradentes. 12/04: Namorados. Medir de novo o 9 de Julho |
| Mai/27 | 01/05: vale-presente. 06/05: estadia do Corpus Christi. 09/05: gatilho dos sábados de julho |
| Jun/27 | Dia útil em D45 e D14. 17/06: exceções de estadia do 9 de Julho. Confirmar o recesso de 24/06 |
| Jul/27 | Degraus de alta. Recepção sem venda abaixo do Genius 3 do dia. 20/07 a 04/08: 7 de Setembro |
| Ago/27 | Descida depois do Festival. Base de inverno. Google pago só em dia útil. 24/08 a 08/09: 12/10 |
| Set-Nov/27 | CBQ e L'Étape. 14-29/09: Finados. Meta de novembro. Balanço dos 12 meses e da nota |

### 5.8 KPIs semanais
Toda segunda:
1. Receita vendida por mês de estadia e por pousada contra base, realista e mínimo, com e sem os lotes.
2. Ocupação por janela (7, 15, 30, 45 e 60 dias) contra 70/50/35/25/15%, por pousada e sem a Balcony.
3. Suítes-noite de dia útil que venceram vazias acima do piso.
4. Noites atrás da curva que a escada subiu.
5. Público ÷ enviado e Genius 3 ÷ enviado medidos, por pousada e tipo de noite.
6. Reservas abaixo de R$ 500 na semana ou abaixo do Genius 3 do dia, por canal.
7. Participação do direto e cancelamento por canal.
8. Rotinas previstas × rodadas × gravadas; fila de gravação; passos sem chegada confirmada.
9. Nota da Booking e do Google, avaliações novas e respostas em 48 h.
10. Decisões suas abertas há mais de 72 h, com o valor em jogo.
11. Posição pela régua comparável e contra Casa Redonda, Geada, DOM e Lavandas.
12. Vendido por feriado contra piso, base e meta do arquivo.

---

## 6. Riscos e contingência

| Risco | Efeito | Contingência |
|---|---|---|
| Token do Beds24 não volta até 21/12 | Réveillon sem marcos; decisões 1 e 2 paradas; overbooking sem detecção | Recepção confere overbooking e chegadas; contagem de pacotes pela lista do PriceLabs; aviso diário |
| Lotes da Villa falsos | Cerca de 24% da receita de dezembro da Villa (EDJ:742) não existe; suítes bloqueadas | Conferência por check-in; ao cancelar, rodar o pace na mesma rodada |
| Lotes reais, tratados como falsos | Esgotadas sem proteção | Gravar já a proteção das esgotadas |
| Promoção da Villa sai sem repor o enviado | Vitrine sobe 55% a 66% e a venda para | Tudo no mesmo dia |
| Promoção fica | Natal e Réveillon a 36-44% do enviado; piso de R$ 500 em risco | Alerta em reais; não subir o enviado para compensar; não baixar o dia útil da Villa |
| PriceLabs segue recusando gravação | Preço congelado | Nova tentativa na rotina seguinte; chamado em 24 h; você lança pela tela as poucas noites de D0-D7 |
| Reinícios do serviço | Rotinas perdidas | Estado em disco; D0-D7 primeiro; permissões mínimas |
| Regra G dispara de novo | Balcony a 3,6 vezes o preço em D0 ou D1 | Item fora do plano até a trava e os testes entrarem |
| Recanto caro para a nota | 11-12/12 e janeiro lentos | Gatilhos de D7 e D14; valor agregado no direto; reputação |
| Metas mínimas acima do realista | Pressão por preço alto no dia útil | Só o realista aciona regra (d8 e d38) |
| Datas incertas (Festival, recesso de 24/06, Oktoberfest) | Preço de evento em data errada | Só precificar depois de confirmado |
| Cancelamentos (20% das reservas de novembro, segundo o levantamento de mercado; não reconferido) e venda direta abaixo da tabela | Diária média corroída | Não reembolsável nos picos; tabela do direto |
| Amostras pequenas e fatores incertos | Percentis e Genius 3 da Villa com erro de até 20% (est.) | Medir em cada marco; PDF ou busca logada |
| Novo lote falso em julho | Inventário de pico bloqueado | Duas etapas; vigia de lote pela lista do PriceLabs |

---

## 7. Decisões do dono

Responda sim ou não. A minha recomendação vem em cada item.

**Antes de tudo**
- **0. Token do Beds24:** você recadastra no ambiente "PriceLabs" (host beds24.com, cabeçalho `token`), pelo formulário seguro, até 21/12? **Sim, hoje.**

**As 9 decisões de 27/11, atualizadas**
1. **Natal flexível:** abrir 23→26, 24→26 e 25→27 com mínimo de 2 noites, mantendo o 23→25 e o preço? Muda a ordem `dono-2026-11-03-festas-pacotes`. Passam a caber sem terem sido pedidas: 22→25 e 24→27 (e outras que o validador listar; preciso do seu ok para cada uma). **Sim.** O mercado tem 41,7% e 31,5% em 25-26/12 e nós 3 de 60. Efeito de R$ 14 a 18 mil (est., EDJ:796). Depende do item 0.
2. **Réveillon a partir de 29/12:** abrir só o 29→01? Muda `festas-pacotes`, a máxima de 29/12 em `quartos.json` e a ordem do Réveillon. Ainda abre estadias como 27→30 (preciso do seu ok). **Sim, a versão simples.** R$ 8 a 10 mil (est., EDJ:814). O Recanto tem 0 de 45 em 27-29/12. Depende do item 0.
3. **01-02/01:** trocar o alvo da ordem `dono-2026-11-16-reveillon-250k` pelo da tabela 3.7 da EDJ? Moinhos 3.333 (× 0,585 = 1.950; × 0,425 = 1.417); Panorâmica II 3.419; Panorâmica I 3.504; Afrodite 4.034; King Spa 7 2.747 (× 0,637 = 1.750; × 0,575 = 1.580), King Spa 2 2.669 e Balcony 2.402, só sem a promoção. **Sim, condicionado à medição do 01→03 pela régua comparável, que ainda não foi feita.** Atualização: a Villa já vende 01→03 por 2 noites a R$ 1.498-1.856 por noite, abaixo do alvo; o preço dela depende do item 4. R$ 10 a 15 mil (est., EDJ).
4. **Promoções da Villa:** você tira na extranet as promoções e os planos 432138662 e 419782010 que não criou, num dia combinado, para a skill medir e repor o enviado no mesmo dia? As suas ofertas obrigatórias ficam. **Sim, esta semana.**
5. **Escada só em noite no ritmo ou à frente?** Muda a ordem `dono-2026-11-01-subir-com-reservas`. **Sim.** O plano de hoje repetiu 27 subidas, inclusive com 0 vendidas em D1.
6. **Venda direta:** (a) tabela mínima permanente da recepção; (b) ondas à base depois da segurança; (c) "mais uma noite" por no mínimo R$ 1.000, sem o 30→04? **Sim para (a) agora; (b) depois da segurança; (c) só no 01→04.**
7. **Visibility Booster no Recanto nas festas?** **Não por agora.** Leva o líquido abaixo de R$ 800 nas noites no piso; efeito de R$ 5 a 7 mil (est.).
8. **Medir o Réveillon pela meta realista do arquivo (R$ 188,4 mil; base R$ 156,9 mil), no lugar dos R$ 250 mil?** Muda `reveillon-250k`. **Sim.** Faltariam R$ 2.618 por diária mesmo vendendo 100% (EDJ:127-128).
9. **Natal do Recanto:** descer antes de D7? Isso antecipa a regra "sem desconto antes de D10" e muda as ordens `dono-2026-11-09-plano-nov-fev` e `dono-2026-11-19-precificacao-dez-fev`.
   - Versão de 27/11 (direto ao piso de feriado): Moinhos e Panorâmica II 1.905 (× 0,585 = 1.114; × 0,425 = 810), Panorâmica I 2.000 (1.170; 850), Afrodite 2.300 (1.346; 978). Efeito de até R$ 39 mil (est., com 70% de ocupação; EDJ:877).
   - Versão que recomendo, em dois passos: em 09/12, se houver menos de 8 de 16 por noite, Moinhos 2.450 (1.433; 1.041), Panorâmicas 2.900 (1.697; 1.233), Afrodite 3.335 (15% acima da Panorâmica I); em 16/12 (D7), ao piso. **Sim, em dois passos.** O efeito dessa versão não foi recalculado.

**Segurança e operação**
10. Você troca a senha, ativa as duas etapas, limpa os usuários e abre chamado na Booking da Villa esta semana? **Sim.**
11. Lotes: você ou a recepção conferem os 5 lotes e a Balcony de 24/12? E aceita a regra "reserva de lote com check-in confirmado volta ao motor; lote sem resposta só volta com o seu ok"? **Sim.**
12. Você libera nas permissões só as ferramentas mínimas de gravação (regra por data, recálculo, scripts da skill), sem base, mínimo e máximo do anúncio? **Sim.** É uma restrição temporária à autonomia do `regras.md` §2, enquanto a conta da Booking estiver invadida; rever quando a segurança fechar. Mudança de base (como a da Balcony, d15b) passa a pedir aprovação sua na hora, ou você faz pela tela.

**Regras de preço**
13. Em dia útil, de D3 a D0, com a suíte atrás da curva, posso descer abaixo da mediana comparável até o seu piso de R$ 500 no Genius 3 (Moinhos de cerca de R$ 601 para R$ 500)? **Sim.**
14. "Plano mar-nov 2027": depois da régua comparável medida até 31/12, estender as posições do plano de 09/11 e manter suspenso o piso de R$ 850 nos fins de semana de março, exceto no INDOMIT (Moinhos a 1.700: 995 públicos, 723 no Genius 3)? **Sim. Trago os números antes.**
15. Regra G: (a) em D0 a Balcony nunca sobe e nas demais noites sobe no máximo um passo por rodada; (b) corrigir a base da Balcony no anúncio, para ela voltar a 10% abaixo da King Spa 2 de março a novembro; (c) a leitura dos 80% fica como está até eu mostrar casos? **Sim para as três.**
16. Teste de flutuação da King Spa 7, que vence em 07/12: encerrar? **Sim.**
17. Noite reaberta por cancelamento em D0-D2: descer do preço de proteção para a reta da escada da ocupação atual? **Sim.**
18. Tiradentes: estadia mínima de 1 noite? E preço abaixo do piso de feriado (Recanto a 1.500)? **Sim para a estadia. Não para o preço por enquanto; decidir em 06/04.**
19. Carnaval: subir o Recanto em 2 passos de até 10% (Moinhos a 2.250) e você conferir o desconto extra de 14-16% de fevereiro? **Sim.**
20. Corpus Christi: King Spa 7 de 5.000 para 3.600-3.900 e King Spa 2 para 3.300-3.500 em 28-29/05? **Sim.**
21. Estadia de 1 noite de domingo a quinta em janeiro e fevereiro (muda a ordem `dono-2026-11-04-estadia-dia-chegada`), fora o Carnaval? **Sim, como teste até 28/02.**
22. Fator do Recanto: se a próxima medição confirmar 0,58, passar para 0,60 sem subir noites atrás da curva? **Sim.**
23. Ajustes pontuais de dezembro: Moinhos 11-12/12 a 1.920 se em 04/12 seguir abaixo de 3 de 7 (muda `dono-2026-11-03-recanto-fds-hidro-1211`); King Spa 7 18-19/12 de 2.161 para 1.700 (muda `dono-2026-11-02-villa-fds-hidro-1218`)? **Sim para a Moinhos. Para a Villa, só depois do item 4.**
24. Dia útil de janeiro e fevereiro: Recanto de 1.654 para 1.400 e de 1.478 para 1.300, com o piso de 1.220 a 21 dias; Villa a 1.250 e fim de semana de janeiro a 1.700 (mudam as ordens de 09/11 e 19/11)? **Sim para o Recanto, depois da régua de 04/12. Villa só depois do item 4.**
25. Villa de março a novembro: baixar a King Spa 7 para perto do p75 (fim de semana 1.650-1.900; dia útil 1.150), contra o sentido das suas ordens de 02/11 e 04/11? **Não agora.** Decidir junto com a 14, com a régua comparável e o fator limpo.
26. Regra de evento: CBQ com quarta e quinta 15-16/09 a 1.950 e sexta e sábado no mínimo em 2.006; L'Étape 24-25/09 a 2.381 (hoje 2.052)? **Sim.**
27. Feriadões de setembro a novembro e Páscoa: vale o piso de R$ 1.000 líquidos (como está: Moinhos 2.381, King Spa 2.575) ou R$ 800 (King Spa 2.052, Balcony 1.847, domingo e segunda do Recanto a 2.000)? **Manter R$ 1.000 em sexta e sábado; R$ 800 em domingo e segunda de ponte.** Decidir de vez em D-120.
28. Páscoa: se em 05/03 (D20) estiver abaixo de 40%, descer ao p75 do dia, antes de D7? **Sim, uma vez, com medição nova.**
29. Junho: descidas em datas marcadas (fim de semana em D60; dia útil em D45 e D14, até o piso)? **Sim.**
30. Degraus de alta nos picos (Namorados e julho: +8% a 30% vendido, +15% a 60%, +25% a 80%, limitado ao p90 do dia) e gatilho de 09/05 para a King Spa 7 (2.900-3.100 se atrás do mercado)? **Sim.** Os percentuais são hipótese minha, a calibrar.
31. Investimentos: mídia paga a partir de março, microinfluenciador em permuta e cotação de lareira elétrica? **Sim para a permuta e a cotação; mídia paga só com site e paridade corrigidos.**

**Produto, canais e metas**
32. Check-out às 12h nas duas pousadas? **Sim.**
33. Recanto: café em todas as tarifas, endereço, comodidades e nomes dos quartos na Booking? **Sim.** Antes, confirme se quadra de tênis, boliche e arco e flecha existem.
34. Villa: marcar Jacuzzi, Wi-Fi, aquecimento e "só adultos"? **Sim, hoje.**
35. Pedir à Booking a fusão com os anúncios antigos? **Sim.**
36. Tarifa não reembolsável e cancelamento grátis mais curto nas festas, Corpus Christi, Namorados e julho (altera o `regras.md` §1; ação sua na extranet)? **Sim.**
37. Débito automático da fatura do PriceLabs? **Sim.**
38. Metas: confirmar as de maio a outubro; registrar a de novembro/2027 e as dos feriados sem meta (Corpus Christi, Namorados, 9 de Julho, 7/9, 12/10, Finados, Proclamação); reconciliar março e abril; e aceitar que só a meta realista aciona regra, ficando o seu mínimo como ambição? **Sim.**

**O que falta medir e como**
- **Fechamento de novembro e receita de dezembro:** Beds24 ou Report Builder do PriceLabs.
- **Genius 3 real:** PDF seu ou busca logada, por tipo de noite.
- **Régua comparável de 01→03/01 e de março em diante:** varredura por suíte com banheira e café (prazo 31/12).
- **Dia útil de fevereiro, março e maio:** nova busca.
- **Natal 25→27/12 e 27-29/12, por concorrente:** busca de segunda.
- **Ocupação sem os lotes:** lista de reservas conferida pela recepção.
- **Paridade do site:** não medida desde 06/10.
- **Texto das avaliações:** só na extranet.

Fico à disposição para transformar cada "sim" em ordem registrada e executar na primeira rotina que gravar.