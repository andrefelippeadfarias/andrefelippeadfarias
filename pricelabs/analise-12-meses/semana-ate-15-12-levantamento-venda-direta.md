# Plano de venda: noites de domingo a quinta até 15/12 (Recanto e Villa)

**Leitura principal:** há 158 diárias livres no Recanto e 113 na Villa nas 12 noites do escopo, e o Recanto está cerca de 50% acima do mercado com hidro em dia de semana. Pacote e mensagem ajudam, mas a alavanca que falta é o preço no piso que o dono já definiu (decisão 13, ainda pendente). Efeito somado estimado: 20 a 38 diárias, R$ 11 a 23 mil brutos em 15 dias (estimativa, premissas na seção 2).

Nada foi gravado: só leitura de arquivos e uma busca na web.

## 1. Onde estão as noites livres

Calendários de hoje 10:54 BRT (`rec_<Q>.json`, vendidas = `mu_occupancy`; Afrodite por `num_bookings`).

| Noite | Recanto livres (de 16) | Villa livres (de 15) | Observação |
|---|---|---|---|
| 30/11 seg | 12 | 7 (6 são Balcony) | King Spa 7 cheia, mas em lote suspeito |
| 01/12 ter | 11 | 12 | |
| 02/12 qua | 14 | 12 | |
| 03/12 qui | 13 | 12 | |
| 06/12 dom | 10 | 6 | Villa em lote |
| 07/12 seg | 12 | 8 | King Spa 7 em lote |
| 08/12 ter | 14 | 11 | King Spa 7 em lote |
| 09/12 qua | 16 | 11 | Recanto com zero vendas |
| 10/12 qui | 15 | 11 | |
| 13/12 dom | 13 | 7 | Villa em lote |
| 14/12 seg | 13 | 6 (só Balcony) | Villa em lote |
| 15/12 ter | 15 | 10 | Villa em lote |
| **Total** | **158 de 192 (18% vendido)** | **113 de 180 (37% vendido)** | |

- **Por quarto, livres:** Moinhos 75 de 84, Panorâmica I 57 de 72, Panorâmica II 20 de 24, Afrodite 6 de 12; King Spa 7 30 de 84, King Spa 2 13 de 24, Balcony 70 de 72.
- **Balcony:** vendeu 2 de 72. É o maior buraco da Villa.
- **Preço do Recanto hoje:** enviado de R$ 1.267 a R$ 1.643 nas suítes de entrada, público de R$ 741 a R$ 961 (× 0,585), Genius 3 de R$ 519 a R$ 674 (× 0,41).
- **Mercado na terça 15/12:** hidro a R$ 528-630 (Casa Redonda nota 9,2 a R$ 528; DOM nota 9,3 a R$ 548), contra R$ 837-912 do Recanto (`concorrencia-e-growth.md`, seções 1 e 2).
- **Villa:** King Spa a R$ 601-605 públicos em 15/12, em linha com o mercado. A Balcony de 01 a 10/12 vai a R$ 1.206-1.486 enviados; em 13-15/12 está a R$ 965 (público medido R$ 525).
- **Anomalias a conferir:** Balcony a R$ 686 enviados em 06/12 (abaixo dos R$ 630 públicos da Regra G só se o fator for menor que 0,92; público estimado R$ 370) e R$ 2.045 em 11/12 contra R$ 1.041 em 12/12.

## 2. Tabela de ações

Efeitos são estimativas. Premissas: Recanto sai de 18% para 25-30% no dom-qui (alvo da `estrategia.md` 3.1), Villa para 40-45%; diária bruta de R$ 550-650 (Booking em novembro: R$ 763 no Recanto e R$ 613 na Villa; direto R$ 839 e R$ 566).

| # | Ação | Quem | Quando | Custo / esforço | Efeito estimado |
|---|---|---|---|---|---|
| 1 | Aprovar a decisão 13 e ampliar de D3 para D7 até 15/12: suítes com banheira descem ao piso (Recanto R$ 1.220-1.262 enviados = público R$ 714-738 = Genius 3 R$ 500-517; Villa R$ 1.099-1.130) | dono (sim ou não) | hoje | zero | maior alavanca: 8 a 14 diárias no Recanto, R$ 5-9 mil |
| 2 | Gravar o preço da ação 1 na Moinhos (único quarto que o PriceLabs aceita por data) | skill | hoje, na rotina de 16:53 ou 19:53, após o sim | zero | 75 diárias livres passam a público R$ 714-738 |
| 3 | Gravar o mesmo nas Panorâmicas, Afrodite, King Spa e Balcony pela tela do PriceLabs (a API recusa 6 quartos) | dono, com lista pronta da skill | hoje ou 01/12 cedo | 20-30 min | sem isso a ação 1 vale só para 7 de 16 suítes |
| 4 | Abrir chamado no suporte do PriceLabs com o erro "Pricing data for this date isn't available yet" nos 6 quartos | dono envia, skill redige | hoje | 10 min | destrava a rotina; sem efeito direto |
| 5 | Balcony de 01 a 10/12 para R$ 989 enviados (tabela-alvo da 3.1), público medido cerca de R$ 534 | dono na tela do PriceLabs | 01/12 | 10 min | 3 a 6 diárias, R$ 1,5-3 mil |
| 6 | Tabela mínima da recepção (seção 3) impressa e fixada; skill manda a tabela do dia na rotina de 07:53 | skill gera, dono entrega, recepção cumpre | hoje à noite; diária até 15/12 | 15 min | evita perdas como R$ 351, R$ 450 e R$ 500 |
| 7 | Onda 1 à base: WhatsApp e e-mail (seção 5), Recanto e Villa separados | dono ou recepção dispara, skill redige | hoje 18h-20h; repique qui 03/12 e dom 06/12 | 1 h por disparo | premissa da `estrategia.md`: 1.500 contatos × 1% = cerca de 15 reservas no ciclo todo; nesta quinzena 5 a 8 diárias, R$ 3-5 mil |
| 8 | Pacotes de semana no direto (seção 4) | recepção vende | de hoje a 15/12 | espumante e saída tardia: R$ 40-60 por estadia | mais noites por reserva; já contado na ação 7 |
| 9 | "Mais uma noite" a quem está hospedado ou chega no fim de semana (domingo 06 e 13/12) | recepção, no check-in e no café de sábado | 04-06/12 e 11-13/12 | zero | 2 a 4 diárias de domingo, R$ 1,2-2,6 mil |
| 10 | Instagram: 1 story por dia e 2 reels na quinzena; Google: 1 post por pousada | dono ou quem cuida das redes | story hoje; reel 01/12 e 08/12 | 30 min por dia | apoio; não medido |
| 11 | Extranet da Booking (seção 6): café na menor tarifa do Recanto; tirar promoções 432138662 e 419782010 da Villa; marcar Jacuzzi e "só adultos" | dono | 01/12 | 30-40 min | Villa entra no filtro de hidro; Recanto deixa de ser o único sem café |
| 12 | Repor o enviado da Villa no mesmo dia da retirada da promoção (decisão 4, já aprovada) | skill mede o fator; se a API seguir recusando, dono grava pela tela | mesmo dia da ação 11 | 20 min | mantém o público da King Spa perto de R$ 600-720 |
| 13 | Estadia mínima de 1 noite em toda noite dom-qui até 15/12 (hoje segunda e quarta pedem 2) | skill propõe; dono diz sim | 01/12 | zero | baixo: janelas de 1 diária tiveram 0 venda de 16 a 21/11 (`estrategia.md` 3.1) |
| 14 | Confirmar os 5 lotes da Villa antes de vender King Spa em 06/12 e 13-16/12 | dono | hoje | 15 min | evita overbooking ou libera até 21 diárias falsas |
| 15 | Parcerias de semana (seção 7) | dono, 3 ligações | 01-02/12 | permuta | apoio ao pacote |
| 16 | Medição de 48 h (seção 8) | skill | qua 02/12, 15h | zero | decide manter, baixar ou parar |

**Total estimado:** Recanto 14 a 24 diárias (R$ 8-15 mil); Villa 6 a 14 diárias (R$ 3-8 mil).

## 3. Tabela mínima da recepção

Regra da decisão 6: balcão = público da Booking do dia menos 10%; nunca abaixo do Genius 3 do dia nem de R$ 500 nas suítes com banheira.

**Recanto (valores de hoje, por noite, com café)**

| Suíte | Noite | Público Booking | Tabela do balcão (−10%) | Mínimo absoluto (Genius 3) |
|---|---|---|---|---|
| Moinhos | terças 01, 08, 15 | R$ 741-748 | R$ 670 | R$ 525 |
| Moinhos | demais dom-qui | R$ 858-872 | R$ 775 | R$ 610 |
| Moinhos | dom 06/12 | R$ 954 | R$ 860 | R$ 670 |
| Panorâmica I | terças | R$ 745-823 | R$ 670-740 | R$ 525-580 |
| Panorâmica I | demais | R$ 866-961 | R$ 780-865 | R$ 610-675 |
| Panorâmica II | terças | R$ 744-782 | R$ 670-705 | R$ 525-550 |
| Panorâmica II | demais | R$ 865-958 | R$ 780-860 | R$ 610-670 |
| Afrodite (livre 06-10 e 15/12) | todas | R$ 901-1.158 | R$ 810-1.040 | R$ 630-810 |

Com a ação 1 aprovada, a linha vira: público R$ 714-738, balcão R$ 645-665, mínimo R$ 500-517 (Afrodite: público R$ 930, balcão R$ 840, mínimo R$ 652).

**Villa (até a promoção sair, o balcão é o público do dia, sem os 10%)**

O Genius 3 nominal (enviado × 0,53) hoje empata com o público medido (× 0,54). Dez por cento abaixo do público furaria o Genius 3.

| Suíte | Noite | Balcão = público medido | Mínimo absoluto |
|---|---|---|---|
| King Spa 7 | 01-03/12 e 08-10/12 | R$ 745-935 | Genius 3 do dia (R$ 729-918), nunca abaixo de R$ 500 |
| King Spa 7 | 13-15/12 | R$ 600-630 | R$ 588-620 |
| King Spa 2 | 01-03/12 e 08-10/12 | R$ 727-912 | R$ 713-895 |
| Balcony | 01-10/12 | R$ 650-800 hoje; R$ 534 se a ação 5 sair | 10% abaixo da King Spa livre mais barata do dia |
| Balcony | 13-15/12 | R$ 521-550 | idem |

- **Mínimo fixo da Balcony:** ela não tem piso de R$ 500; proponho R$ 450 no balcão, a confirmar pelo dono.
- **Depois da retirada da promoção:** a skill refaz a tabela da Villa no mesmo dia.

**Script da recepção**
1. "Antes de dar preço, abro a tabela do dia. Se a data não está na tabela, não dou preço: peço 10 minutos e consulto."
2. "O preço do balcão é o da tabela. Se o hóspede pedir desconto, ofereço benefício: saída às 14h, espumante, decoração. Não ofereço valor."
3. "Abaixo do mínimo absoluto só com um 'sim' por escrito do dono no WhatsApp, e anoto o horário na reserva."
4. "Suíte com banheira nunca sai por menos de R$ 500 a noite, em nenhum caso."
5. "Lanço no Beds24 na hora, com o valor real. Não lanço bloqueio como reserva."
6. "Na Villa, King Spa em 06/12 e de 13 a 16/12: consulto o dono antes de confirmar (reservas em conferência)."

**Os três casos**
- **R$ 351 pela Booking na Moinhos em 01/12:** dá 0,27 do enviado (R$ 1.279), abaixo do Genius 3 (0,41). Não é erro da recepção. O dono abre a reserva na extranet e vê quais descontos somaram.
- **R$ 450 direto na King Spa 7 em 22/12:** abaixo do piso de R$ 500. O passo 4 do script barra.
- **R$ 500 direto na Panorâmica I em 29/11:** no limite do piso e abaixo do Genius 3 do dia. O passo 3 barra.

## 4. Pacotes de semana

Valem só no direto. A diária é a da tabela do dia; o valor extra é o benefício. A skill não grava pacote no PriceLabs.

**Recanto: "3 noites na serra, de domingo a quinta"**
- Moinhos, 3 noites com café: R$ 2.220 hoje (R$ 740 por noite; soma do público 07→10/12 de R$ 2.456 menos 10%). Com a ação 1: R$ 1.940 (R$ 645 por noite).
- Benefício: espumante na chegada, saída às 14h, banheira com vista preparada na primeira noite.
- Versão curta, "Escapada de terça": 1 noite a R$ 670 com café e saída às 14h de quarta (R$ 645 com a ação 1).
- Custo: cerca de R$ 40-60 por estadia (estimativa; o dono confirma o custo do espumante).

**Villa: "Natal dos Sonhos a dois, só para adultos"**
- King Spa, 2 noites entre domingo e quinta: R$ 1.520 em 01→03/12 (R$ 760 por noite, público medido); R$ 1.240 em 13→15/12, após conferir os lotes.
- Balcony, 2 noites: R$ 1.340 hoje; R$ 1.070 se a ação 5 sair.
- Benefício: mesa reservada no restaurante italiano da casa com sobremesa cortesia, saída às 13h, roteiro das luzes do Capivari sem fila.
- Custo: sobremesa, cerca de R$ 20-30 por casal (estimativa).

**"Mais uma noite" (as duas)**
- A quem sai no domingo 06 ou 13/12: ficar a noite de domingo pela tabela do balcão, com saída às 14h de segunda.
- Recanto: R$ 860 em 06/12 e R$ 775 em 13/12 (R$ 645 com a ação 1). Villa: só Balcony ou King Spa já conferida.

## 5. Textos prontos

Os valores são os de hoje. Com a ação 1 aprovada, troque R$ 740 por R$ 645 e R$ 2.220 por R$ 1.940.

**WhatsApp, Recanto**
> Oi! Aqui é do Recanto dos Moinhos, em Campos do Jordão. 🌲
> Dezembro na serra durante a semana é outro passeio: cidade decorada para o Natal, sem fila e sem trânsito.
> Para quem já se hospedou com a gente, abrimos uma condição que não está na Booking:
> • 3 noites de domingo a quinta, suíte com hidro e vista, café incluso: R$ 2.220 o casal (R$ 740 por noite)
> • 1 noite na terça: R$ 670
> • Espumante na chegada e saída às 14h
> Vale para estadias até 15/12, poucas suítes por noite. Cancelamento grátis até a véspera.
> Quer que eu veja a sua data? É só responder aqui.

**WhatsApp, Villa**
> Oi! Aqui é da Villa Dolce Amore, em Campos do Jordão.
> Uma pousada só para adultos, banheira de hidromassagem na suíte e restaurante italiano na casa. Em dezembro, a cidade está toda iluminada para o Natal, e de domingo a quinta você vê tudo sem multidão.
> Condição para quem já é nosso hóspede, direto com a gente:
> • 2 noites de domingo a quinta na suíte King Spa: R$ 1.520 o casal
> • Mesa reservada no restaurante, sobremesa por nossa conta e saída às 13h
> Vale até 15/12. Me diz a data que eu confirmo na hora.

**E-mail, Recanto** — assunto: "Sua hidro com vista, sem fila: 3 noites de semana em dezembro"
> Olá,
> Você já conhece a vista do Recanto dos Moinhos. Em dezembro, Campos do Jordão está decorada para o Natal, e os dias de semana são os mais tranquilos do ano: restaurantes sem espera e estrada livre.
> Até 15/12, quem já se hospedou conosco tem uma condição direta, fora dos sites de reserva:
> – 3 noites de domingo a quinta, suíte com hidromassagem e vista, café da manhã incluso: R$ 2.220 o casal
> – Escapada de terça, 1 noite: R$ 670
> – Espumante na chegada e saída às 14h
> – Aceitamos pet
> Cancelamento grátis até a véspera. Responda este e-mail ou chame no WhatsApp [número].
> Até breve,
> Equipe Recanto dos Moinhos

**E-mail, Villa** — assunto: "Só para adultos: Natal dos Sonhos a dois, de domingo a quinta"
> Olá,
> A Villa Dolce Amore recebe apenas adultos, e em dezembro isso faz diferença: a cidade está em clima de Natal e, durante a semana, é toda de vocês.
> Até 15/12, direto conosco:
> – 2 noites de domingo a quinta na suíte King Spa, com hidromassagem: R$ 1.520 o casal
> – Mesa reservada no nosso restaurante italiano, com sobremesa cortesia
> – Saída às 13h
> Responda este e-mail ou chame no WhatsApp [número] com a sua data.
> Equipe Villa Dolce Amore

**Instagram, stories (3 telas)**
1. Vídeo da banheira com vista: "Terça-feira em Campos do Jordão. Sem fila."
2. "3 noites de domingo a quinta · hidro + vista + café · R$ 740 por noite o casal · até 15/12"
3. Figurinha de link para o WhatsApp: "Chama aqui e fala a data"

Villa: troque a tela 2 por "Só para adultos · King Spa com hidro · 2 noites R$ 1.520 · restaurante italiano na casa".

**Instagram, reel (15-20 s)**
- Roteiro: estrada vazia subindo a serra (3 s) → luzes de Natal do Capivari (4 s) → porta da suíte abrindo (3 s) → banheira enchendo com a vista (5 s) → café da manhã (3 s).
- Texto na tela: "O segredo de dezembro em Campos: vir na terça."
- Legenda: "De domingo a quinta a serra é mais calma, e o Natal já está na rua. Pacote de 3 noites com hidro, vista e café, direto com a gente até 15/12. Link na bio. #camposdojordao #natalemcampos #escapadaromantica #hidromassagem"

**Google, Perfil da Empresa (post tipo "Oferta")**
- Recanto — título: "3 noites de semana com hidro e vista". Texto: "De domingo a quinta, até 15/12: suíte com hidromassagem e vista para a montanha, café da manhã incluso, espumante na chegada e saída às 14h. R$ 740 por noite o casal no pacote de 3 noites. Reserva direta pelo WhatsApp." Botão: "Ligar agora" ou link do WhatsApp. Validade: 30/11 a 15/12.
- Villa — título: "Só para adultos: 2 noites com hidro". Texto: "Pousada exclusiva para adultos em Campos do Jordão. King Spa com hidromassagem, restaurante italiano na casa, sobremesa cortesia e saída às 13h. 2 noites de domingo a quinta por R$ 1.520 o casal, até 15/12. Reserva direta pelo WhatsApp."

## 6. Extranet da Booking (tudo do dono; a skill não mexe em promoção nem oferta, `regras.md` §1)

**Fazer**
- **Café na menor tarifa do Recanto.** Hoje a mais barata é sem café (R$ 837 contra R$ 912 na terça 15/12); todos os concorrentes medidos incluem café. Incluir o café no preço da tarifa mais barata mantém o público e os pisos. Custo: o café de quem hoje compra sem café (valor por casal a informar pelo dono).
- **Tirar as promoções 432138662 e 419782010 da Villa** (decisão 4, aprovada). O público sobe de 0,38-0,54 para cerca de 0,637 do enviado. Sem repor o enviado no mesmo dia, a King Spa de 15/12 iria de R$ 601 para cerca de R$ 707 e perderia a paridade com DOM e Casa Redonda. Líquido por diária sobe na mesma proporção.
- **Marcar Jacuzzi, Wi-Fi, aquecimento e "só adultos" na Villa.** Hoje ela não aparece no filtro de hidro.
- **Conferir a reserva de R$ 351** e listar todos os descontos ativos no Recanto. A busca mostra 0,8824 da tarifa do quarto, desconto ainda não identificado.
- **Segurança da conta da Villa:** verificação em 2 etapas e limpeza de usuários. A `estrategia.md` põe isso como condição antes das ondas; a onda direta não usa a Booking, mas a decisão é do dono.

**Não fazer**
- **Oferta de última hora ou tarifa mobile nova no Recanto agora.** Se somar com o Genius, o Genius 3 cai de 0,41 para cerca de 0,37 do enviado (hipótese de soma, não medida). A R$ 1.267 enviados o hóspede pagaria R$ 468, abaixo do piso de R$ 500. Só caberia em noite com enviado de R$ 1.355 ou mais.
- **Mexer no Genius acima do nível 3** ou nas ofertas que o dono definiu como obrigatórias.
- **Visibility Booster** nessas noites: a comissão extra tira líquido de noites já no piso.
- **Estadia mínima:** não é da extranet. Vem do PriceLabs e do Beds24 (ação 13).

## 7. Parcerias e eventos da primeira quinzena

- **Natal dos Sonhos no Parque Capivari:** cenários, túnel com efeito de neve e decoração desde novembro (Guia da Semana diz 06/11; Gazeta SP diz 30/10). A programação artística é de fim de semana, com alunos e artistas da Fundação Lia Maria Aguiar. Não achei a agenda de dezembro de 2026 nem a do Campos Hall; o dono confirma no site da prefeitura ou da FLMA.
- **Argumento de venda:** durante a semana a decoração está lá e a fila não. O mercado faz 18-28% de ocupação em dom-qui nesse período (`sazonalidade.json`).
- **Parceiros para o pacote (permuta ou comissão; lista do `concorrencia-e-growth.md`):** fondue para 2 com mesa garantida na terça e na quarta; cervejaria com visita em dia de semana; massagem no quarto; fotógrafo de casal para ensaio nas luzes; floricultura para decoração romântica.
- **Corrida Iluminada em 19/12:** fora do escopo, serve para a semana seguinte.

## 8. Como medir em 48 horas (quarta 02/12, 15h)

Base de hoje 10:54, noites dom-qui de 01 a 15/12: Recanto 30 de 176 vendidas; Villa 59 de 165 (com lotes).

| Medida | Fonte (só leitura) | Sinal de que funcionou | Se não |
|---|---|---|---|
| Diárias novas dom-qui até 15/12 | Beds24 GET de reservas criadas desde 30/11 15h; `mu_occupancy` | Recanto +4 ou mais; Villa +2 ou mais (estimativa de ritmo) | conferir se a ação 3 foi gravada; repetir a onda com a "Escapada de terça" |
| Canal das novas | Beds24, campo de canal | pelo menos 2 diretas | revisar horário e lista do disparo |
| Vendas abaixo da tabela | valor da reserva contra a tabela do dia | zero | dono conversa com a recepção no mesmo dia |
| Respostas à onda | contagem no WhatsApp Business | 3% a 5% dos enviados (estimativa) | trocar a primeira linha da mensagem |
| Preço público real | busca na Booking sem login, terça 08/12 e quarta 09/12 | Recanto R$ 714-750; Villa King Spa R$ 600-720 | fator mudou: a skill recalcula |
| Genius 3 abaixo de R$ 500 | reservas Booking novas com banheira | nenhuma | dono revê a soma de descontos |

## Limites desta análise
- Não remedi o preço público na Booking hoje; usei os fatores do `concorrencia-e-growth.md` (30/11).
- A ocupação da Villa em 06/12, 13-16/12, King Spa 7 em 07-08/12 e 30/11-02/12 pode ser falsa.
- O tamanho da base (1.500 contatos) é premissa da `estrategia.md`, não número conferido.
- A soma de oferta mobile com Genius é hipótese.

## Fontes
- `(rascunho da sessão) c3011/rec_<Q>.json` (calendários de 30/11, 10:54 BRT)
- `/home/user/andrefelippeadfarias/pricelabs/analise-12-meses/concorrencia-e-growth.md`
- `/home/user/andrefelippeadfarias/pricelabs/analise-12-meses/relatorio-2026-11-30.md` (decisão 13, linha 580)
- `/home/user/andrefelippeadfarias/pricelabs/estrategia-dez-jan/estrategia.md` (3.1, 4 e decisão 6)
- `/home/user/andrefelippeadfarias/.claude/skills/gestao-receita-pousadas/references/regras.md` (§1, pisos) e `references/plano-12-meses.md` (§1a, antecedência)
- `/home/user/andrefelippeadfarias/.claude/skills/gestao-receita-pousadas/dados/sazonalidade.json`
- Web, 30/11: [Guia da Semana](https://www.guiadasemana.com.br/sao-paulo/na-cidade/evento/natal-turma-da-monica-campos-do-jordao-parque-capivari-2026), [Gazeta SP](https://www.gazetasp.com.br/turismo/natal-2026-cidades-perto-de-sao-paulo-terao-ruas-iluminadas-desfiles-e-cenarios-encantados-para-visitar-em-passeios-de-fim-de-ano/), [Brasilturis](https://brasilturis.com.br/2026/11/12/natal-dos-sonhos-impulsiona-segunda-temporada-turistica-de-campos-do-jordao/), [travel.com.br](https://travel.com.br/novidades/natal-campos-do-jordao-2026/)