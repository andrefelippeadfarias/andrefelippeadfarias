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
2. **Base da lista, agressivo (dono, 24/12 ~00:15, ordem `dono-2026-12-24-base-agressiva`).** Entrada = **10% mais baratos** da lista (`base.percentil`) × nível da suíte (`base.nivel`): Moinhos 0,97; Panorâmica II 1,00; Panorâmica I 1,03; Afrodite 1,30; King Spa 2 1,12; King Spa 7 1,25; Mansão 1,00. Suíte com banheira contra suíte com banheira; Mansão contra os quartos sem banheira.
3. **Vendas levam o preço da base à mediana.** Venda = metade a suíte, metade a pousada. Até 30% fica na base; de 30% a 70% anda em linha reta até a mediana × `nivel` (Moinhos 0,95 a Afrodite 1,12); acima disso, até +20% (`escada`). **De D0 a D3 não anda: fica na base** (`nivel_ultima_hora`), para vender o que sobrou. Suíte esgotada mantém o preço de proteção, só para cima.
4. **Limites por rodada:** D1 a D3 +15%, D4 a D7 +20%, queda de até 25%; de D8 em diante, +60%. A noite de hoje só desce. Diferença abaixo de 3% não grava. `--sem-limite` só em reajuste pedido pelo dono; `--so-subir` não baixa preço.
5. **Limites do dono valem acima da lista:** mínimo do anúncio, R$ 800 líquidos no feriado, valores do Natal (só com a ordem do Natal), ordem do Recanto, Mansão até 90% da King Spa livre mais barata. Abaixo do mínimo do anúncio só com a ordem de entrada de janeiro (18/12), nos dias de semana (`abaixo_do_minimo`): Moinhos até R$ 696 e Mansão até R$ 524 enviados.
6. **Mantidas:** Réveillon (30/12 a 02/01). O Recanto já está na base da lista (em 30→01, 2 dos 9 hotéis com vaga são mais baratos).
7. **Fator público:** o que o hóspede vê ÷ o enviado, medido na Booking (`fator_publico`, `fator_por_data`). Meça de novo a cada releitura. **Villa:** a tarifa antiga 432138662 trava as King Spa num teto abaixo da certa (445484962, que segue o PriceLabs): semana de janeiro em R$ 805 a 878 e fim de semana em R$ 1.449, medidos antes e depois do envio de 23/12. Enquanto ela existir, subir no PriceLabs não muda a tela da Booking nessas noites. Só o dono tira (pendência `villa-tarifas-fixas-2312`). Para calcular o fator da Villa, use a tarifa 445484962, não a mais barata.

## Rotina
- **Completa:** leia a lista, rode `lista_dono.py ancora --de <amanhã> --ate <última noite lida>`, inclua em `noites` da ordem as noites novas lidas, e o `rotina.py preparar` traz "Preço pela lista do dono" com `plano_lista.json` validado. Grave uma chamada por vez, recalcule e envie D1 a D7.
- **Leve:** o `rotina.py leve` muda só o quarto e a noite com venda ou cancelamento depois da última gravação (`gravado_em`); quem vendeu sobe até o preço da suíte de cima do Recanto, sem empurrar as que não venderam. Não rode o plano inteiro duas vezes no dia: o limite de subida é por rodada.
- **Depois de gravar:** atualize `dados/lista_dono_plano_gravado.json` e, nas noites de Natal, `precos_enviados` da ordem do Natal.
- O motor de pace não mexe nas noites da ordem. Nas outras, ele usa a âncora, que vem desta lista enquanto a leitura tiver até 10 dias.
