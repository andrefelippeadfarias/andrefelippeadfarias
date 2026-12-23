# Lista de concorrentes do dono (23/12/2026)

Ordem `dono-2026-12-23-lista-concorrentes`: "Vamos sempre trabalhar nessa lista de concorrentes. Salve em nossa Skill essa lista de concorrentes e vamos trabalhar encima dessas lista para fazer nossa precipitação." São 19 hotéis (20 telas da Booking; Dom Alfredo José veio duas vezes), em `dados/concorrentes_dono.json`. **Só o dono inclui ou tira hotel.** Os outros cadastros (`concorrentes.json`, classe A) ficam para pesquisa; preço se decide por esta lista.

## Leitura dos preços
| Quando | O que ler |
|---|---|
| Segunda e quinta, rotina completa | os próximos 30 dias, "a partir de" |
| Outros dias, rotina completa | só as próximas 3 ou 4 estadias |
| Primeira segunda do mês e antes de feriado | também a amostra de suíte com hidro (4 estadias: feriado, semana, fim de semana e a mais cara do período) |

**Estadias:** domingo→segunda, terça→quarta, quinta→sexta e sexta→domingo de cada semana; em feriado, as estadias que vendemos. Segunda e quarta usam a vizinha.

**Quem lê:** agente `leitor-dados` (Haiku), até 4 hotéis por agente na amostra de hidro. Texto:
> SOMENTE LEITURA. Leia `dados/concorrentes_dono.json`. Para cada estadia da lista abaixo, busque os hotéis na Booking por nome (`accommodations_search_headless`, 2 adultos, Campos do Jordão, em 2 grupos) e case pelo **id numérico da Booking** do arquivo. Nunca invente id: hotel que não veio fica fora. Grave em `<arquivo>`: `{"checkin","checkout","grupo","hoteis":[{"id","total","taxas_fora"}]}`, total da estadia em reais. Amostra de hidro: `accommodations_room_search` por id; grave `{"id","checkin","checkout","disponivel","hidro":[{"quarto","total"}],"sem_hidro":[...]}`; hidro só com banheira de hidromassagem **no quarto**.

Confira os ids contra o arquivo antes de juntar (em 23/12 um leitor devolveu ids de 1 a 16 e foi refeito). Junte em `dados/lista_dono_precos.json`: troque as estadias relidas, mantenha as outras e atualize `lido_em`.

## Conta
`scripts/lista_dono.py`:
1. **Régua da noite.** Muitos "a partir de" são de quarto sem hidro. O preço da suíte com hidro de cada hotel = "a partir de" ÷ noites × (com hidro ÷ "a partir de") medido na amostra do mesmo tipo de noite. É estimativa fora das 4 estadias da amostra.
2. **Posição** (`quartos.json` → `parametros.lista_dono`): a suíte entra num percentil da lista. Suítes com hidro contra hidro; Mansão contra quarto sem hidro.

   | Suíte | Posição | Com a pousada abaixo de 30%, em dia de semana |
   |---|---|---|
   | Moinhos | 15% | 10% |
   | Panorâmica II | 20% | |
   | Panorâmica I | 25% | |
   | Afrodite | 45% | |
   | King Spa 2 | 32% | |
   | King Spa 7 | 35% | |
   | Mansão | 40% | 25% |

   Entramos na base da lista porque 17 dos 19 têm nota 9,1 ou mais; a Villa tem 8,4 e o Recanto ainda não tem nota. Reveja quando a nota mudar.
3. **Vendas sobem a posição** até +20 pontos (metade pela suíte, metade pela pousada). Pousada abaixo de 30% a 7 dias: −5 pontos; a 3 dias: −10.
4. **Limites por rodada:** D1 a D3 +15%, D4 a D7 +20%, queda de até 25%; de D8 em diante, +60%. Noite de hoje nunca muda. Diferença abaixo de 3% não grava.
5. **Limites do dono valem acima da lista:** mínimo do anúncio, R$ 800 líquidos no feriado, valores do Natal (só com a ordem do Natal), ordem do Recanto, Mansão até 90% da King Spa livre mais barata. Moinhos e Mansão só ficam abaixo do mínimo onde a ordem da suíte de entrada (18/12) deixa.
6. **Mantidas:** 30 e 31/12 (ordens do Réveillon) e 01-02/01 da Villa. Recanto em 01-02/01: +15% e o próximo degrau com a primeira venda do pacote.

## Rotina
- **Completa:** leia a lista, rode `lista_dono.py ancora --de <amanhã> --ate <última noite lida>`, inclua em `noites` da ordem as noites novas lidas, e o `rotina.py preparar` traz "Preço pela lista do dono" com `plano_lista.json` validado. Grave uma chamada por vez, recalcule e envie D1 a D7.
- **Leve:** o `rotina.py leve` muda só o quarto e a noite com venda ou cancelamento depois da última gravação (`gravado_em`); quem vendeu sobe até o preço da suíte de cima do Recanto, sem empurrar as que não venderam. Não rode o plano inteiro duas vezes no dia: o limite de subida é por rodada.
- **Depois de gravar:** atualize `dados/lista_dono_plano_gravado.json` e, nas noites de Natal, `precos_enviados` da ordem do Natal.
- O motor de pace não mexe nas noites da ordem. Nas outras, ele usa a âncora, que vem desta lista enquanto a leitura tiver até 10 dias.
