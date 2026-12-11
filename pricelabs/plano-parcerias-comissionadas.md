# Plano de parcerias comissionadas: agências de turismo, empresas e profissionais de casamento

Preparado em 11/12/2026 a pedido do dono: "Descreva o plano para agências de turismo, empresas especializadas em casamentos e profissionais especializados em casamentos que podemos fazer parcerias para fazer reservas em nossos hotéis e serem comissionados."

**Como foi feito:**
- quatro pesquisas: dados internos do repositório, agências e regras do setor, empresas de casamento, profissionais de casamento;
- checagem cética de cada achado da web: dos 75, 22 confirmados, 52 incertos e 1 refutado;
- dois desenhos independentes (um pelo lado da receita e do risco, outro pelo lado do parceiro e da operação);
- uma crítica que achou 17 problemas, todos tratados abaixo.

Os números de mercado trazem a fonte. O que não foi confirmado está marcado **(a confirmar)**.

**Status:** é uma proposta. Nada foi gravado nem combinado com ninguém. Começa depois das suas decisões da seção 0.

---

## 0. Resumo e decisões que só você toma

**A ideia em 5 linhas:**
1. Hoje 60% da receita vem da Booking, e agências e operadoras são só 1,3% (Recanto) e 1,8% (Villa) (histórico de 2024).
2. A Booking deixa cerca de R$ 60 a R$ 67 de cada R$ 100 do preço público. Um parceiro com 10% de comissão deixa R$ 90 (seção 1).
3. **O parceiro vende pelo preço de balcão do dia**, o mesmo que a Booking mostra, sem desconto. O argumento dele é o atendimento e um benefício (espumante, late checkout, decoração), nunca preço menor.
4. **O foco é o que falta vender:** noites de domingo a quinta na baixa temporada, a Mansão e os grupos. Casamentos entram com bloqueio de sexta a domingo (cabe na regra do sábado fechado) e com os produtos de casal (noite de núpcias, suíte da noiva, lua de mel).
5. **Começa pequeno:** de 3 a 5 parceiros ativos em 90 dias e no máximo 8 no 1º semestre, para caber na recepção. A skill faz a tabela de preços, as contas e o relatório de comissões.

**Decisões (responda no chat, por número):**

| # | Decisão | Minha recomendação |
|---|---|---|
| D1 | Tabela de comissões | Seção 2.2: 10% para agências, cerimoniais e venues (12% em noite verde); 8% em dinheiro ou 12% em crédito de hospedagem para profissionais; NET de 85% para pacote de agência; teto de 15% |
| D2 | Preço do parceiro | Preço de balcão do dia (igual ao público da Booking, sem login), sem desconto, com benefício. Pisos do dono valem como hoje. Abaixo disso, só com ordem sua por escrito (como os grupos de fevereiro) |
| D3 | Bloqueio de casamento em fim de semana | Caso a caso, sexta→domingo. A skill mostra a ocupação prevista; liberação das suítes não vendidas em D-30, sem custo para os noivos |
| D4 | Sinal e cancelamento das reservas de parceiro | Sinal de 30% por Pix; cancelamento grátis até [15] dias antes; depois disso, o sinal fica. Grupos e blocos com regra própria no contrato |
| D5 | Contador e advogado | Contador: nota da comissão (PJ e MEI), pessoa física (RPA ou crédito) e ISS. Advogado: contrato-modelo, direito de arrependimento (CDC art. 49) e Cadastur da pousada |
| D6 | Quem confere e paga | A skill faz o relatório no dia 1º; você confere e paga por Pix até o dia 10 |

---

## 1. Por que vale: quanto fica no bolso por canal

Por R$ 100 do **preço público da Booking** (o mesmo preço de balcão que o parceiro cota):

| Canal | Recanto | Villa | De onde vem |
|---|---|---|---|
| Booking hoje | ~R$ 67 | ~R$ 60 | líquido ÷ preço público: 0,42 ÷ 0,63 (Recanto) e 0,39 ÷ 0,65 (Villa), em `quartos.json`; a Booking vende com Genius e ofertas obrigatórias e fica com 15% a 18% |
| Booking, no melhor caso (sem desconto nenhum) | R$ 82 a R$ 85 | R$ 82 a R$ 85 | só a comissão de 15% a 18%. O programa Preferred subiu para 18% em 2026 ([Brasilturis](https://brasilturis.com.br/2026/06/24/entidades-acionam-cade-contra-aumento-de-comissao-da-booking-com/)) |
| Parceiro com 10% | R$ 90 | R$ 90 | |
| Parceiro com 12% (noite verde) | R$ 88 | R$ 88 | |
| Profissional com 8% | R$ 92 | R$ 92 | |
| Pacote de agência (NET 85%) | R$ 85 | R$ 85 | |

**Leitura:** mesmo no caso mais favorável à Booking, o parceiro deixa mais. Numa diária de R$ 700 de balcão, a reserva que viria pela Booking e vem pelo parceiro (10%) deixa **R$ 163 a mais no Recanto e R$ 210 a mais na Villa**. Numa noite que ficaria vazia, deixa os R$ 630 inteiros, menos café e limpeza.

**Cuidado com o número:**
- Os fatores da Booking foram medidos em outubro, antes do Genius 1 (03/12). A skill recalcula com as reservas de dezembro antes de fechar a D1.
- Ainda falta saber se os 13,3% de taxa da página do Recanto ficam com a pousada (pendência sua na extranet).
- Para o parceiro, comunique só o percentual da comissão, nunca o líquido da Booking.

**Paridade:** em 2018, o CADE fechou acordo com Booking, Decolar e Expedia. As plataformas deixaram de impedir que o hotel ofereça condição melhor em canal offline (balcão, agências) ([CADE](https://www.gov.br/cade/en/matters/news/booking-decolar-and-expedia-reach-cease-and-desist-agreement-with-cade)). Mesmo assim, o plano **não** baixa preço: o parceiro vende pelo preço do dia. A tabela do parceiro é fechada e nunca vai ao site, ao Google nem a post aberto.

---

## 2. Regras do programa

### 2.1 Preço (D2)

- **Tarifa do parceiro = preço de balcão do dia:** o preço total que a Booking mostra sem login para a mesma suíte, noite e número de pessoas.
  - Toda segunda, a skill gera a **tabela do parceiro** para os próximos 60 dias, por suíte e noite: preço, zona (2.3), estadia mínima, sábado fechado e piso.
  - A recepção só copia o preço da tabela.
- **Pisos do dono, como hoje:** suíte com banheira a R$ 500 de domingo a quinta e R$ 850 de sexta e sábado, no preço final; piso de feriado. A Mansão segue a Regra G.
- **Sem desconto.** O parceiro oferece um benefício que nós bancamos: espumante na chegada, late checkout [até 14h] quando houver vaga, ou banheira preparada na 1ª noite.
- **Exceções que já existem:**
  - grupos de fevereiro (Moinhos R$ 320, Mansão R$ 280) e as ofertas da ordem de 11/12;
  - fora isso, tarifa abaixo do balcão só com ordem sua.

### 2.2 Comissão (D1)

| Parceiro | Como ganha | Quanto |
|---|---|---|
| Agência de turismo (lazer, lua de mel, receptivo local, concierge de hotel) | comissão sobre a hospedagem | **10%**; **12%** em noite verde |
| Agência com pacote (hospedagem + passeios, transfer etc.) | tarifa NET embutida no pacote, nunca vendida como diária solta | **NET = 85% do balcão** |
| Grupo (4+ suítes, 3+ noites, domingo a quinta) | tarifa de grupo fechada, por proposta | sem comissão por cima; a agência põe a margem dela |
| Assessoria, cerimonial e venue | comissão sobre noivos, família e convidados lançados com o código dele | **10%**; **12%** em noite verde |
| Profissional (fotógrafo, celebrante, maquiagem, decoração, música, loja de noiva) | dinheiro ou crédito | **8%** em dinheiro (com nota) **ou 12% em crédito de hospedagem** em noite verde, válido por 12 meses |

**Regras gerais:**
- **Teto:** 15%, sempre abaixo da Booking.
- **Sem bônus por volume** até ter 2 trimestres de dados.
- **Base da comissão:** só as diárias pagas (hospedagem com café). Não entram extras, taxas, day use nem benefícios.
- **Por que crédito para o profissional:** resolve a pessoa física sem nota e custa pouco, porque a noite verde quase sempre fica vazia.

### 2.3 Zonas do calendário (a skill marca na tabela)

| Zona | Noites | Regra |
|---|---|---|
| **Verde** | Domingo a quinta de baixa e muito baixa, pelo `sazonalidade.json`: 25/01-04/02, 10/02-17/03, abril, maio, agosto, setembro, outubro e novembro de 2027, fora de feriado | comissão +2 pontos; aceita grupo e bloqueio; crédito de profissional |
| **Normal** | O resto, menos a vermelha | comissão padrão |
| **Vermelha** | Natal, Réveillon, Carnaval, julho (Festival de Inverno), feriados prolongados e noite com 80% ou mais vendido | só pelo preço do dia, sem bloqueio, sem crédito e sem grupo; comissão padrão |

A vermelha não fecha para parceiro: mesmo cheia, uma reserva de parceiro deixa mais que a da Booking. Ela só não aceita bloqueio, porque bloqueio tira a flexibilidade do preço dinâmico.

### 2.4 Quem leva a comissão (atribuição)

1. Só **reserva direta lançada pela recepção no Beds24 com o código do parceiro** nas observações (ex.: `PARC-AG-01`).
2. O pedido do parceiro precisa chegar no WhatsApp da recepção **antes** de qualquer reserva do mesmo hóspede. Dois parceiros com o mesmo hóspede: vale o primeiro pedido.
3. **Reserva da Booking, do Airbnb ou da Expedia nunca comissiona**, mesmo indicada. Reserva que o hóspede já tem na Booking não é cancelada para refazer pelo parceiro.
4. A estadia do próprio parceiro e da família dele não comissiona.
5. Código fora da lista: a skill marca no relatório e não há comissão até você validar.
6. Tabela vazada (preço do parceiro em público) ou revenda como diária solta: o parceiro perde as comissões pendentes e é suspenso.

---

## 3. Segmentos: quem é, o que ganha, o que vende

| Segmento | O que ganha | O que vende | Argumento |
|---|---|---|---|
| **Agências de lazer e lua de mel** (SP capital, Vale do Paraíba, interior) | 10% a 12% | casal de fim de semana, lua de mel de domingo a quinta, aniversário | suíte com banheira e vista, a 3 horas de SP |
| **Receptivos locais** (passeios e transfer em Capivari) | 10% a 12% | turista que já está chegando e ainda não tem hospedagem | comissão no dia, resposta em 1 dia útil |
| **Agências de grupos, terceira idade e excursões** | tarifa de grupo | grupos de domingo a quinta, sobretudo na Mansão | meio de semana tranquilo, preço fechado |
| **Corporativo** (RH, eventos, incentivo) | tarifa de grupo | offsite, treinamento, prêmio de equipe | já tem proposta pronta para fevereiro |
| **Concierges e hotéis maiores sem suíte com hidro** | 10% | o hóspede que eles não conseguem atender (lotação, pedido de hidro) | ficam bem com o cliente e ganham |
| **Assessorias e cerimoniais** (atuam em Campos) | 10% a 12% | bloqueio de convidados, suíte da noiva, noite de núpcias, padrinhos e família | resolvem a hospedagem dos convidados sem trabalho e sem multa |
| **Venues sem hospedagem** (casas e espaços de festa) | 10% a 12% | hospedagem dos noivos e convidados | completam o pacote da casa |
| **Fotógrafos** (casamento, ensaio, pedido) | 8% ou crédito | pedido de casamento, ensaio pré-wedding, lua de mel | cenário pronto (banheira, vista) e permuta de conteúdo |
| **Celebrantes, maquiagem e cabelo, decoração, música, lojas de noiva** | 8% ou crédito | suíte da noiva, noite de núpcias, bodas | indicam um lugar especial e ganham com isso |

---

## 4. Produtos para casamento e casais

| Produto | O que inclui | Suíte sugerida | Quando |
|---|---|---|---|
| **Noite de núpcias** | diária do dia + decoração, espumante, café no quarto, late checkout | Afrodite (Recanto) ou King Spa (Villa) | qualquer noite; sábado sem entrada nem saída (é a noite do meio de sexta→domingo) |
| **Suíte da noiva** (sexta→domingo) | a noiva se arruma na suíte no sábado (maquiagem, fotos de making-of) e volta para a noite de núpcias | Afrodite ou Moinhos | fim de semana do casamento |
| **Bloqueio para convidados** | até N suítes guardadas para os convidados até D-30, com o código do cerimonial; as não vendidas voltam à venda | Villa (Mansão para convidados) + Recanto (noivos, padrinhos) | sexta→domingo (D3) |
| **Antes e depois do casamento** | noites de domingo a quinta para família de fora e para os noivos descansarem | Mansão e Moinhos | semana do casamento, zona verde |
| **Lua de mel na serra** | 3 a 5 noites de domingo a quinta com benefício (jantar parceiro, massagem no quarto) | King Spa, Moinhos | zona verde |
| **Pedido de casamento** | suíte decorada + espumante + fotógrafo parceiro (pago à parte, direto a ele) | Afrodite, King Spa | qualquer noite livre |
| **Ensaio pré-wedding** | fotógrafo usa a suíte e o jardim em noite verde, em troca de fotos para o nosso Instagram (permuta com nota dos dois lados) | qualquer suíte livre | zona verde, dia útil |
| **Bodas e aniversário** | o mesmo da noite de núpcias; a recepção lembra os casais todo ano | Afrodite | ano todo |

**Fase 2 (depois de 90 dias):**
- **Vale-presente de hospedagem:** valor de face (R$ 1.000 valem R$ 1.000 em qualquer diária do dia), validade de 12 meses, nota fiscal na venda, sem uso em zona vermelha.
- **Cota de lua de mel:** um PDF para os noivos porem na lista de presentes deles (ex.: Lejour, que cobra 3,89% por presente, [Fast Shop](https://site.fastshop.com.br/lista-de-casamento)). O dinheiro vai aos noivos e eles reservam conosco.
- **Elopement e mini wedding na pousada:** só se houver espaço e alvará (a confirmar com você).

**Mercado (confirmado):**
- **Tamanho:** casamentos movimentaram ~R$ 31,7 bilhões em 2025, com 476 mil cerimônias e gasto médio de R$ 66 mil ([Gazeta SP](https://www.gazetasp.com.br/economia/casamentos-devem-movimentar-valor-bilionario-com-quase-500-mil-festas/)).
- **Mês mais procurado:** setembro foi o mês mais procurado em 2026, segundo o iCasei ([O Hoje](https://ohoje.com/2026/09/14/setembro-supera-maio-como-mes-mais-procurado-para-casamentos-no-brasil/)).
- **Lua de mel:** 73% a 84% dos casais viajam ([Tupi](https://www.tupi.fm/?p=1826155); [Casamentos.com.br](https://www.casamentos.com.br/artigos/como-sobreviver-organizacao-casamento-tradicoes-curiosidades-informe-setor-nupcial-brasil--c11071)).
- **Venues na cidade:** o Grande Hotel Campos do Jordão recebe casamentos de 30 a 250 convidados, com salões a partir de R$ 30 mil ([Casamentos.com.br](https://www.casamentos.com.br/hotel-casamento/grande-hotel-campos-do-jordao--e112615)). Casamentos grandes na cidade transbordam convidados para pousadas.

---

## 5. Fluxo da reserva, passo a passo

| # | Quem | O quê |
|---|---|---|
| 1 | Parceiro | Manda no WhatsApp da recepção: código, datas, suíte desejada e número de pessoas. Não precisa mandar CPF |
| 2 | Recepção | Consulta a tabela do parceiro (preço, zona, estadia mínima, sábado) e responde em até 1 dia útil |
| 3 | Cliente | Confirma e paga o sinal de 30% por Pix à pousada (D4). A agência pode pagar em nome do cliente |
| 4 | Recepção | Lança no Beds24 como reserva direta, com o valor real e o código exato nas observações. Bloqueio de casamento: fecha as unidades e anota a data de liberação |
| 5 | Skill | Na rotina, confere o código e o valor contra a tabela. Avisa código desconhecido, valor fora da tabela e bloqueio chegando em D-35 e D-30 |
| 6 | Recepção | Check-in e check-out normais. O benefício do parceiro é anotado na reserva |
| 7 | Skill | No dia 1º, relatório de comissões das estadias encerradas no mês: ID da reserva no Beds24, código, datas, noites, valor, zona, % e comissão. **Sem nome de hóspede** |
| 8 | Dono | Confere, aprova e paga por Pix até o dia 10, contra a nota do parceiro (PJ ou MEI) ou lança o crédito do profissional |

**Comissão não é paga** em cancelamento, no-show ou estadia não realizada. Em estadia encurtada, é proporcional às noites pagas.

**Códigos:**
- Formato: `PARC-AG-01` (agência), `PARC-CE-01` (cerimonial), `PARC-VN-01` (venue), `PARC-PR-01` (profissional).
- Bloqueio de casamento: `PARC-CE-01-BLOCO-20270918`.
- A lista dos códigos válidos fica no arquivo de parceiros que você guarda, fora do repositório.

**Ajuste na skill antes de começar:**
- Hoje, o alerta de "reserva abaixo do planejado" compara a reserva direta com o preço enviado ao PriceLabs (o price1). Com isso, toda reserva de parceiro cairia como alerta.
- O ajuste: o alerta passa a reconhecer os códigos `PARC-` e a comparar com a tabela do parceiro.

---

## 6. Contrato, nota fiscal e lei (para o advogado e o contador revisarem)

**Cláusulas mínimas do contrato de parceria:**
1. **Objeto:** indicação e intermediação de hospedagem. Sem exclusividade e sem vínculo de emprego.
2. **Preço:** tabela confidencial, válida por 30 dias e identificada com o código do parceiro. Proibido publicar preço, vender como diária solta ou anunciar a pousada com preço abaixo do balcão.
3. **Comissão:** percentual, base, prazo (até o dia 10) e documento (NFS-e ou crédito). Nada em cancelamento ou no-show.
4. **Atribuição:** as regras da seção 2.4.
5. **Cliente:** política de cancelamento, sinal e o aviso de direito de arrependimento em venda à distância (CDC art. 49; o advogado diz como se aplica à hospedagem).
6. **Transparência:** o parceiro não esconde do cliente que é indicação comissionada. Nada de "BV oculto": se o casal perguntar, ele diz.
7. **Dados (LGPD):** cada parte trata só o mínimo para a reserva. O parceiro apaga os dados do hóspede 30 dias depois do check-out. Na LGPD, controlador decide e operador executa ([Lei 13.709](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709compilado.htm)).
8. **Rescisão:** a qualquer momento, com aviso de 30 dias. Comissões de estadias já reservadas são pagas se a estadia ocorrer em até 90 dias. Quebra de confidencialidade ou de paridade: rescisão imediata e perda das pendentes.

**Lei:**
- **Cadastur:** obrigatório para agências de turismo e meios de hospedagem; é gratuito e vale 2 anos ([gov.br](https://www.gov.br/pt-br/servicos/cadastrar-prestadora-de-servico-turistico)). Só presta ou intermedeia serviço turístico quem é cadastrado, e há multa para quem não é (Lei 11.771/2008, arts. 22 e 41, [Planalto](https://www.planalto.gov.br/ccivil_03/_ato2007-2010/2008/lei/l11771compilado.htm)).
  - **Agência parceira:** só com Cadastur ativo e CNPJ.
  - **Cerimonial, venue e profissional:** CNPJ ou MEI (Cadastur não é obrigatório para eles).
  - **Pousadas:** confira se o cadastro das duas está ativo antes de começar.
- **Responsabilidade:** pelo CDC, quem participa do serviço responde junto perante o hóspede ([CDC, arts. 7º e 14](https://www.planalto.gov.br/ccivil_03/leis/l8078compilado.htm)).
  - O trecho da Lei 14.978/2024 que tratava da responsabilidade solidária das agências foi vetado.
  - Há proposta de medida provisória sobre o tema (2025) sem confirmação de que saiu. O advogado confere.
- **Pacote com serviço de terceiros** (fotógrafo, decoração, transfer): quem vende é o parceiro; a pousada vende só a hospedagem, a não ser que o contador e o advogado digam outra coisa.

**Nota fiscal (a confirmar com o contador):**
- **Agência:** emite NFS-e pela intermediação, sobre a comissão. O ISS é municipal.
- **Profissional:** com MEI ou CNPJ, emite nota. Pessoa física sem nota: crédito de hospedagem; RPA só se o contador indicar (tem retenção de INSS e IR).
- **Permuta** (ensaio por hospedagem): nota dos dois lados.

---

## 7. Recrutamento

**Ordem de prioridade (o que mais traz diária para menos trabalho):**
1. 2 agências de grupos ou terceira idade, mais 2 receptivos locais;
2. 2 ou 3 cerimoniais que atuam em Campos do Jordão;
3. 1 ou 2 venues sem hospedagem suficiente;
4. 2 fotógrafos (pedido de casamento e ensaio).

**Onde achar:**
- **Casamentos.com.br, filtrado por Campos do Jordão:** cerimonialistas, casas de festa e fotógrafos. Primeiros nomes do diretório, a confirmar:
  - cerimoniais: Casar em Campos ([link](https://www.casamentos.com.br/cerimonialista/casar-em-campos--e426499)) e Destino Casamentos CJ ([link](https://www.casamentos.com.br/cerimonialista/destino-casamentos-cj--e471642));
  - casa de festa sem hospedagem própria: Casa do Papai, até 80 convidados ([link](https://www.casamentos.com.br/casa-para-casamento/casa-do-papai-campos-do-jordao--e470750)).
- **O nosso cadastro no mesmo portal:** cadastrar as pousadas como fornecedor de lua de mel e noite de núpcias. Há plano gratuito (a confirmar).
- **Receptivos locais:** visita em Capivari, com o kit na mão.
- **Agências:** Cadastur (também serve para conferir se a agência está ativa), indicação de hóspedes antigos e associações do setor.
- **Hotéis grandes da cidade:** concierge e recepção, para o transbordo.

**Abordagem em 3 toques:**
1. WhatsApp curto (abaixo).
2. Envio do kit, só depois de um "sim".
3. Visita ou fam tour.

A tabela de preços só vai **depois do contrato assinado**.

**Fam tour:**
- Uma noite de domingo a quinta na zona verde (ex.: ter 26/01/2027), com 3 suítes em cada pousada.
- Para 4 a 6 parceiros: hospedagem, café e um jantar parceiro.
- Custa só o café e a limpeza de noites que ficariam vazias.

**Feiras (ano 1, como visitante; expor só no ano 2):**
- Salão CasaNoivas, 14 a 16/05/2027 em São Paulo (a confirmar, [Visite SP](https://visitesaopaulo.com/evento/salao-casanoivas-2027-2027/)).
- ABAV Expo 2027 no Rio, sede até 2032; data a confirmar ([Brasilturis](https://brasilturis.com.br/2026/10/01/abav-expo-rio-de-janeiro-ate-2032/)).
- Festuris, 06 a 09/11/2027 em Gramado ([site oficial](https://en.festurisgramado.com)).

**Mensagens prontas** (colchetes para completar):

Agência:
> Olá, [nome]! Aqui é [seu nome], da Pousada Recanto dos Moinhos e da Villa Dolce Amore, em Campos do Jordão: 31 suítes para casais, quase todas com banheira de hidromassagem.
> Estamos abrindo um programa de parceria com agências: comissão de 10% (12% nas noites de domingo a quinta da baixa temporada), pagamento todo mês até o dia 10 e resposta em 1 dia útil. Seu cliente paga o mesmo preço da Booking e ganha um mimo nosso na chegada.
> Posso te mandar o material?

Cerimonial ou venue:
> Olá, [nome]! Aqui é [seu nome], do Recanto dos Moinhos e da Villa Dolce Amore, em Campos do Jordão.
> Para os seus casamentos na serra, cuidamos da hospedagem: bloqueio de suítes para os convidados sem custo para os noivos (o que não vender volta para nós 30 dias antes), suíte da noiva e noite de núpcias com decoração. Você recebe 10% de comissão sobre as hospedagens que vierem com o seu código.
> Podemos marcar uma visita?

Profissional:
> Olá, [nome]! Aqui é [seu nome], do Recanto dos Moinhos e da Villa Dolce Amore, em Campos do Jordão. Suítes com banheira de hidromassagem e vista, cenário pronto para pedido de casamento, ensaio e noite de núpcias.
> Quem você indicar e reservar com o seu código rende a você 8% em dinheiro ou 12% em crédito de hospedagem para usar aqui. Também topamos ensaio em troca de fotos, em dia de semana.
> Quer conhecer?

**Kit do parceiro** (a skill redige; você aprova):
- ficha das suítes com fotos;
- produtos da seção 4;
- política de sinal e cancelamento;
- código do parceiro;
- as 3 mensagens acima;
- contrato-modelo (depois da revisão do advogado).

---

## 8. Cronograma de 90 dias

| Quando | O quê | Quem |
|---|---|---|
| 14 a 18/12 | Decisões D1 a D6; contador e advogado; Villa na Booking com hidromassagem nas comodidades (tarefa B de fevereiro) | você |
| 14 a 18/12 | Tabela do parceiro, kit, contrato-rascunho, lista de 30 alvos, ajuste do alerta para os códigos `PARC-` | skill |
| 21/12 a 03/01 | **Sem abordagem** (alta temporada); só ajustes no material | — |
| 04 a 15/01 | 1º lote: 10 alvos da ordem de prioridade (WhatsApp, kit, visita aos receptivos) | você e recepção |
| 18 a 29/01 | Reuniões e contratos; fam tour (ter 26/01); cadastro no Casamentos.com.br | você |
| Fevereiro | Primeiras reservas; grupos de fevereiro (proposta já pronta); 2º lote de 10 alvos | recepção e você |
| 01 a 10/03 | 1º relatório e 1º pagamento de comissões (estadias de fevereiro) | skill e você |
| ~15/03 | Revisão de 90 dias: parceiros ativos, diárias, custo; ajuste da tabela de comissão; decisão da fase 2 (link do motor, vale-presente, CasaNoivas) | você e skill |

**Fase 2 — link rastreado do motor de reservas:**
- O Beds24 grava um texto de referência na reserva quando o link do motor tem o parâmetro `referer` ([wiki](https://wiki.beds24.com)).
- Com um link por parceiro, o cliente reserva sozinho, 24 horas.
- **Só entra depois de você conferir** que o motor mostra o preço de balcão, nunca um preço menor.

---

## 9. Metas, indicadores e cenários

**Metas:**
- 3 a 5 parceiros com pelo menos 1 reserva em 90 dias; 8 no semestre.
- Parceiros chegando a 5% da receita em 12 meses (hoje são 1,3% a 1,8%).
- Custo médio de comissão de no máximo 12%.
- Metade ou mais das diárias de parceiro em noites verdes.

**Indicadores** (no relatório mensal da skill):
- **Por parceiro:** pedidos, reservas, diárias, receita, comissão, % em noite verde e cancelamentos.
- **Total:**
  - participação na receita;
  - ocupação de bloqueios (vendidas ÷ guardadas);
  - "indicação perdida": hóspede indicado que reservou pela Booking, sem comissão.
- **Corte:** parceiro sem reserva em 2 trimestres sai da lista. Custo médio acima de 15%: revisar.

**Cenários por mês, depois da rampa (premissas, não previsão):**

| Cenário | Premissa | Diárias/mês | Receita (R$ 700 por diária) | Comissão (~11%) | A mais que a mesma venda pela Booking | Se a noite ficaria vazia |
|---|---|---|---|---|---|---|
| Conservador | 3 parceiros × 2 reservas × 2 noites | 12 | R$ 8.400 | ~R$ 920 | R$ 1.900 a R$ 2.400 | até ~R$ 7.500 |
| Base | 6 × 3 × 2 | 36 | R$ 25.200 | ~R$ 2.800 | R$ 5.600 a R$ 7.300 | até ~R$ 22.400 |
| Otimista | 10 × 3 × 2,5 + 1 bloco de casamento por trimestre | ~80 | ~R$ 56.000 | ~R$ 6.200 | R$ 12.500 a R$ 16.200 | até ~R$ 49.800 |

**Como ler os cenários:**
- **Diária de R$ 700:** é uma premissa conservadora para o preço de balcão médio.
- **Ganho por diária:** +R$ 156 a +R$ 203 quando a venda sairia da Booking (líquido do parceiro de R$ 623, contra R$ 467 a R$ 420 na Booking).
- **Ganho real:** fica entre as duas colunas finais, conforme a parte das diárias que é venda nova. A skill mede isso pela zona: noite verde vendida tende a ser venda nova.
- **Casamento:** entra só no cenário otimista, porque não há histórico de casamentos no repositório.

---

## 10. Riscos e como evitar

| Risco | Como evitar |
|---|---|
| Tabela vaza e vira preço público | Tabela só depois do contrato, com o código do parceiro, válida por 30 dias; sanção no contrato; como o preço é o do balcão, um vazamento não fura a Booking |
| Parceiro "rouba" venda que viria direto (site, WhatsApp) | Comissão só com pedido registrado antes; hóspede antigo que volta sozinho não comissiona |
| Fraude no código | Lista fechada de códigos; a skill marca código desconhecido e valor fora da tabela; você confere antes de pagar |
| Recepção sobrecarregada | No máximo 8 parceiros no semestre; a skill faz a tabela e o relatório; prazo de resposta de 1 dia útil |
| Bloqueio de casamento encalha suítes | Bloqueio sem custo com liberação em D-30; só sexta→domingo e caso a caso no fim de semana (D3); aviso da skill em D-35 e D-30 |
| Comissão escondida ("BV") e reputação | Cláusula de transparência; comissão igual para todos do mesmo tipo |
| Imposto e encargo da comissão | Tabela do contador antes do 1º pagamento; crédito de hospedagem para pessoa física |
| Dados pessoais | Relatórios só com o ID da reserva; lista de parceiros fora do repositório; prazo de exclusão no contrato |
| Booking reagir a canal paralelo | O parceiro vende pelo mesmo preço público; desde o acordo do CADE de 2018, as plataformas não podem impedir condição melhor em canal offline |

---

## 11. Quem faz o quê

| Papel | Faz |
|---|---|
| **Você (dono)** | Decide D1 a D6; contrato e contador; abordagem e reuniões; confere e paga as comissões; aprova exceções de preço e bloqueios de fim de semana |
| **Recepção** | Atende o parceiro no WhatsApp; cota pela tabela; lança no Beds24 com o código; faz e libera os bloqueios; anota o benefício |
| **Skill** | Tabela do parceiro semanal (60 dias, zonas, estadia, piso); conferência de código e valor nas rotinas; avisos de bloqueio; relatório mensal de comissões; lista de alvos; rascunhos de kit, proposta e contrato; recálculo dos fatores da Booking. Não fala com parceiros, não cria nem cancela reserva e não mexe na extranet. Bloqueio no Beds24 fica com a recepção enquanto a credencial de escrita não existir |

---

## Fontes conferidas

- Booking Preferred em 18% e representação no CADE (2026): https://brasilturis.com.br/2026/06/24/entidades-acionam-cade-contra-aumento-de-comissao-da-booking-com/
- Acordo do CADE sobre paridade (2018): https://www.gov.br/cade/en/matters/news/booking-decolar-and-expedia-reach-cease-and-desist-agreement-with-cade
- Cadastur: https://www.gov.br/pt-br/servicos/cadastrar-prestadora-de-servico-turistico
- Lei 11.771/2008: https://www.planalto.gov.br/ccivil_03/_ato2007-2010/2008/lei/l11771compilado.htm
- CDC: https://www.planalto.gov.br/ccivil_03/leis/l8078compilado.htm
- LGPD: https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709compilado.htm
- Beds24, parâmetro `referer`: https://wiki.beds24.com
- Mercado de casamentos 2025: https://www.gazetasp.com.br/economia/casamentos-devem-movimentar-valor-bilionario-com-quase-500-mil-festas/
- Setembro, mês mais procurado (iCasei): https://ohoje.com/2026/09/14/setembro-supera-maio-como-mes-mais-procurado-para-casamentos-no-brasil/
- Lua de mel: https://www.tupi.fm/?p=1826155 e https://www.casamentos.com.br/artigos/como-sobreviver-organizacao-casamento-tradicoes-curiosidades-informe-setor-nupcial-brasil--c11071
- Grande Hotel Campos do Jordão (venue): https://www.casamentos.com.br/hotel-casamento/grande-hotel-campos-do-jordao--e112615
- Taxa da lista Lejour: https://site.fastshop.com.br/lista-de-casamento
- ABAV Expo no Rio até 2032: https://brasilturis.com.br/2026/10/01/abav-expo-rio-de-janeiro-ate-2032/
- Festuris 2027: https://en.festurisgramado.com
- Internos: `dados/quartos.json` (fatores e pisos), `dados/historico_proprio.json` (mix de canais de 2024), `dados/sazonalidade.json` (zonas), `references/regras.md`, `pricelabs/materiais-fevereiro-2027.md`, `pricelabs/analise-12-meses/semana-ate-15-12-levantamento-venda-direta.md`.
