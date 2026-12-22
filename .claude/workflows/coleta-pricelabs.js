export const meta = {
  name: 'coleta-pricelabs',
  description: 'Coleta somente leitura para a skill gestao-receita-pousadas: precos e ocupacao dos 7 quartos, logs, envio; no modo completo tambem mercado, concorrentes da Booking e eventos',
  whenToUse: 'Chamado pela skill gestao-receita-pousadas no inicio de uma rotina completa ou de um pedido do dono.',
  phases: [
    { title: 'Coleta', detail: 'quartos, contexto e (modo completo) mercado, concorrentes e eventos em paralelo' },
  ],
}

// args: { hoje: 'AAAA-MM-DD', fim: 'AAAA-MM-DD' (hoje+59), desde: 'AAAA-MM-DD' (logs desde: data UTC do inicio da rodada
//         anterior menos 15 min, em geral ontem),
//         modo: 'rotina' | 'completo', buscas: [{label, checkin, checkout}], eventos: bool, rooms?: [...],
//         pasta?: '<rascunho da rotina>' (rotina única, dono 18/12: o leitor salva as respostas CRUAS do PriceLabs na
//         pasta, cal_<Q>.json de hoje a hoje+720 e ov_<Q>.json; o `rotina.py montar` monta a coleta delas, sem numero
//         copiado por agente) }
const A = args || {}
const HOJE = A.hoje
const FIM = A.fim
const DESDE = A.desde || A.hoje
const MODO = A.modo || 'rotina'
const PASTA = A.pasta || null
const ROOMS = A.rooms || [
  { id: '350362___722805', short: 'Q7', name: 'Queen (7)', units: 7 },
  { id: '350362___722806', short: 'Double', name: 'Double', units: 6 },
  { id: '350362___722807', short: 'Afrodite', name: 'Afrodite (1 unidade)', units: 1 },
  { id: '350362___722808', short: 'Q2', name: 'Queen (2)', units: 2 },
  { id: '350364___722813', short: 'VK7', name: 'Villa King Spa (7)', units: 7 },
  { id: '350364___722814', short: 'Balcony', name: 'Balcony (6)', units: 6 },
  { id: '350364___722815', short: 'VK2', name: 'Villa King Spa (2)', units: 2 },
]

// Escala de modelos (dono, 11/12): leituras e buscas no Haiku (o mais barato); decisão e gravação ficam na sessão.
if (!HOJE || !FIM) throw new Error('args.hoje e args.fim sao obrigatorios')

const READONLY = `REGRA ABSOLUTA: somente leitura. Use apenas ferramentas get_* do PriceLabs e a busca do Booking.com. NUNCA chame update_*, delete_*, refresh_listing_pricing, accept_nudge, update_customizations, map/unmap ou set_*. Carregue as ferramentas MCP com ToolSearch (ex.: "select:mcp__PriceLabs__get_listing_prices"). Se o servidor MCP estiver desconectado, chame ToolSearch de novo (ele espera reconectar) e tente ate 3 vezes. Copie numeros exatamente como vieram; nao invente. NAO chame get_listings: os listing_id e o pms (beds24) ja estao neste pedido (plano de reducao de chamadas, 07/11: o get_listings nao traz last_date_pushed nem last_refreshed_at, entao nao serve de leitura de status).`

const LISTING_SCHEMA = {
  type: 'object',
  properties: {
    listing_id: { type: 'string' },
    last_refreshed_at: { type: 'string' },
    error: { type: 'string' },
    days: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          date: { type: 'string' }, price: { type: 'number' }, user_price: { type: 'number' },
          uncustomized_price: { type: 'number' }, min_stay: { type: 'number' },
          min_price: { type: 'number' }, max_price: { type: 'number' },
          multi_unit_occupancy: { type: 'string' }, booking_status: { type: 'string' },
          unbookable: { type: 'number' }, demand_desc: { type: 'string' },
        },
        required: ['date', 'price', 'user_price', 'min_stay', 'booking_status'],
      },
    },
    overrides: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          date: { type: 'string' }, price: { type: 'string' }, price_type: { type: 'string' },
          min_price: { type: 'number' }, min_stay: { type: 'number' }, reason: { type: 'string' },
        },
        required: ['date'],
      },
    },
  },
  required: ['listing_id', 'days', 'overrides'],
}

// Passo 1 do plano de reducao de chamadas (aprovado pelo dono em 06/11, aplicado em 07/11): o get_pms_reservations
// saiu da coleta (nenhum script le contexto.bookings; as reservas vem do Beds24 direto, beds24.py). Ele fica como
// plano B na sessao, so quando o Beds24 nao responder (SKILL.md, "Quando algo falhar").
const CONTEXTO_SCHEMA = {
  type: 'object',
  properties: {
    logs: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          created_at: { type: 'string' }, action: { type: 'string' }, listing_id: { type: 'string' },
          device_type: { type: 'string' }, via_api: { type: 'boolean' },
        },
        required: ['created_at', 'action'],
      },
    },
    sync: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          listing_id: { type: 'string' }, push_enabled: { type: 'boolean' }, last_date_pushed: { type: 'string' },
          last_refreshed_at: { type: 'string' }, min: { type: 'number' }, base: { type: 'number' }, max: { type: 'number' },
        },
        required: ['listing_id', 'push_enabled', 'last_date_pushed'],
      },
    },
    notes: { type: 'string' },
  },
  required: ['logs', 'sync'],
}

const COMP_SCHEMA = {
  type: 'object',
  properties: {
    searches: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          label: { type: 'string' }, checkin: { type: 'string' }, checkout: { type: 'string' },
          properties_found: { type: 'number' }, availability_note: { type: 'string' },
          price_total_min: { type: 'number' }, price_total_median: { type: 'number' }, price_total_max: { type: 'number' },
          comparables: {
            type: 'array',
            items: {
              type: 'object',
              properties: {
                name: { type: 'string' }, review_score: { type: 'number' }, price_total: { type: 'number' },
                hydro_or_spa: { type: 'string' }, note: { type: 'string' },
              },
              required: ['name', 'price_total'],
            },
          },
          ours: {
            type: 'array',
            items: {
              type: 'object',
              properties: {
                property: { type: 'string' }, available: { type: 'boolean' }, price_total: { type: 'number' },
                rank_note: { type: 'string' },
              },
              required: ['property', 'available'],
            },
          },
        },
        required: ['label', 'checkin', 'checkout', 'comparables', 'ours'],
      },
    },
    notes: { type: 'string' },
  },
  required: ['searches'],
}

const MARKET_SCHEMA = {
  type: 'object',
  properties: {
    days: {
      type: 'array',
      items: {
        type: 'object',
        properties: { date: { type: 'string' }, market_occupancy: { type: 'number' }, market_occupancy_stly: { type: 'number' } },
        required: ['date'],
      },
    },
    notes: { type: 'string' },
  },
  required: ['days'],
}

phase('Coleta')

// Rotina única (dono, 18/12): com `pasta`, o leitor barato salva as respostas cruas e devolve só o resumo; os números
// saem dos arquivos (rotina.py montar). Sem `pasta`, o formato antigo (dias e regras copiados pelo agente).
const RAW_SCHEMA = {
  type: 'object',
  properties: {
    listing_id: { type: 'string' }, last_refreshed_at: { type: 'string' }, error: { type: 'string' },
    arquivo_precos: { type: 'string' }, dias: { type: 'number' }, primeira_data: { type: 'string' }, ultima_data: { type: 'string' },
    arquivo_regras: { type: 'string' }, regras: { type: 'number' },
  },
  required: ['listing_id', 'arquivo_precos', 'arquivo_regras'],
}
const FIM_LONGO = (() => { const d = new Date(HOJE + 'T00:00:00Z'); d.setUTCDate(d.getUTCDate() + 720); return d.toISOString().slice(0, 10) })()

const tarefas = PASTA ? ROOMS.map(r => () => agent(
  `${READONLY}

Tarefa: salvar, SEM MUDAR NADA, as respostas cruas do PriceLabs do quarto "${r.name}" (listing_id "${r.id}", pms "beds24").
1) mcp__PriceLabs__get_listing_prices com listing_id="${r.id}", pms_name="beds24", date_from="${HOJE}", date_to="${FIM_LONGO}". Se vier LISTING_NO_DATA ou erro, tente mais uma vez; se persistir, explique em error.
   A resposta é grande: a ferramenta a salva num arquivo de tool-results. Copie esse arquivo com cp, intacto, para ${PASTA}/cal_${r.short}.json (se vier na conversa, grave o JSON exatamente como veio).
2) mcp__PriceLabs__get_listing_date_overrides com listing_id="${r.id}", pms="beds24", start_date="${HOJE}" (sem end_date). Copie a resposta intacta para ${PASTA}/ov_${r.short}.json da mesma forma.
Confira com python3 que os dois arquivos são JSON válidos. Devolva: listing_id, last_refreshed_at (topo da resposta de preços, em data[0]), arquivo_precos, dias (quantos dias em data[0].data), primeira_data, ultima_data, arquivo_regras e regras (quantas em data.overrides). Não copie números de preço na resposta.`,
  { label: `quarto:${r.short}`, phase: 'Coleta', schema: RAW_SCHEMA, agentType: 'leitor-dados', model: 'haiku', effort: 'low' }
)) : ROOMS.map(r => () => agent(
  `${READONLY}

Tarefa: dados do quarto "${r.name}" (listing_id "${r.id}", pms "beds24") no PriceLabs.
1) mcp__PriceLabs__get_listing_prices com listing_id="${r.id}", pms_name="beds24", date_from="${HOJE}", date_to="${FIM}". Se vier LISTING_NO_DATA ou erro, tente mais uma vez; se persistir, devolva days vazio e explique em error.
2) mcp__PriceLabs__get_listing_date_overrides com listing_id="${r.id}", pms="beds24", start_date="${HOJE}", end_date="${FIM}".
Devolva TODOS os dias de ${HOJE} a ${FIM} com: date, price, user_price, uncustomized_price, min_stay, min_price e max_price (piso e teto vigentes do dia, em reais), multi_unit_occupancy (string "vendidas/total"; vazia se nao existir), booking_status (pode ser vazia), unbookable, demand_desc. Em overrides: date, price (string), price_type, min_price, min_stay e reason (ate 80 caracteres). last_refreshed_at = campo do topo da resposta de precos.`,
  { label: `quarto:${r.short}`, phase: 'Coleta', schema: LISTING_SCHEMA, model: 'haiku', effort: 'low' }
))

tarefas.push(() => agent(
  `${READONLY}

Tarefa: contexto operacional no PriceLabs (pms "beds24"). Sao so 2 chamadas, uma de cada: NAO chame get_pms_reservations (as reservas vem do Beds24 direto) nem get_listings.
A) mcp__PriceLabs__get_user_logs com log_type="listing", start_date="${DESDE}", end_date="${HOJE}", limit=200. Em "logs": created_at, action, listing_id (entity.listing_id), device_type (metadata.device_type) e via_api (true se a action comecar com "api_"). NAO copie e-mails.
B) mcp__PriceLabs__get_listing_data (question qualquer, sem listing_id: 1 chamada traz os 7 quartos); e a unica leitura de status da rotina. Em "sync", para cada um dos 7 quartos: listing_id, push_enabled, last_date_pushed, last_refreshed_at, min, base, max.
Em notes: qualquer erro.`,
  { label: 'contexto', phase: 'Coleta', schema: CONTEXTO_SCHEMA, model: 'haiku', effort: 'low' }
))

const completo = MODO === 'completo'
if (completo) {
  tarefas.push(() => agent(
    `${READONLY}

Tarefa: ocupacao do mercado no PriceLabs. Chame mcp__PriceLabs__get_neighbourhood_data com listing_id="350362___722805" e pms="beds24" (leia o schema; peca ocupacao futura se houver opcao). Os dados podem vir aninhados (data.data...). A resposta passa do limite e a ferramenta a salva num arquivo .txt em tool-results: ${PASTA ? `copie esse arquivo inteiro, sem mudar nada, com Bash "cp <arquivo> ${PASTA}/mercado_bairro.json" (a rotina le a ocupacao diaria dele)` : 'anote o caminho dele em notes'}. Os numeros por data ficam em occupancy.daily (listas paralelas: period, market_occupancy, market_occupancy_stly); com jq ou python, extraia para cada data de ${HOJE} ate 30 dias depois market_occupancy (0 a 100) e market_occupancy_stly. Em notes, o caminho do arquivo copiado.`,
    { label: 'mercado', phase: 'Coleta', schema: MARKET_SCHEMA, model: 'haiku', effort: 'low' }
  ))
  const buscas = (A.buscas || []).map(b => `- "${b.label}": checkin ${b.checkin}, checkout ${b.checkout}`).join('\n')
  if (buscas) {
    tarefas.push(() => agent(
      `${READONLY}

Tarefa: concorrentes na Booking.com para Campos do Jordao (SP), 2 adultos, 1 quarto, BRL, user_country_code "br", user_locale "pt-br". Use mcp__Booking_com__accommodations_search (carregue com ToolSearch).
Buscas:
${buscas}
Para cada busca faca (a) busca geral e (b) busca com facilities HOT_TUB_JACUZZI. Calcule min, mediana e max do preco TOTAL entre os concorrentes distintos (sem os nossos). Liste ate 8 comparaveis do nosso nivel (boutique/romantico, hidro ou spa, nota alta): nome, nota, preco total, hidro/spa. Para os NOSSOS: o Recanto e o anuncio id 7562933 ("Recanto dos Moinhos - Boutique Hotel"; desde o sync do dono de 28/10 e ele que recebe os precos do Beds24, publico ~0,58-0,63 do enviado), achado SO por coordinates {latitude: -22.728453, longitude: -45.556345, radius: 0.3} (em 09/11 a busca por hotel_names tambem devolveu o 7562933; o antigo 15459723 nao aparece mais; se o 15459723 aparecer com preco, informe em notes). A Villa e o id 14824789, por hotel_names "Villa Dolce Amore" com destination "Campos do Jordao, Brazil" (ou coordinates -22.737153, -45.555665, radius 0.3). Diga available (true/false), price_total e posicao/observacao. Resultado "hotel_names_no_availability" significa indisponivel. Em notes, limitacoes.`,
      { label: 'concorrentes', phase: 'Coleta', schema: COMP_SCHEMA, model: 'haiku' }
    ))
  }
  if (A.eventos) {
    tarefas.push(() => agent(
      `Pesquisa na web (WebSearch/WebFetch; carregue com ToolSearch "select:WebSearch,WebFetch"). Contexto: pousadas boutique de casais em Campos do Jordao (SP). Hoje e ${HOJE}. Liste eventos em Campos do Jordao nos proximos 30 dias, feriados e emendas escolares (SP, RJ, MG) e previsao de frio/chuva relevante. Para cada achado: o que, datas, relevancia para hospedagem e fonte (URL). Nao invente; se nao achar, diga.`,
      { label: 'eventos', phase: 'Coleta', model: 'haiku', effort: 'low' }
    ))
  }
}

const res = await parallel(tarefas)
const rooms = {}
const faltando = []
ROOMS.forEach((r, i) => {
  const L = res[i]
  if (PASTA) {
    if (!L || !L.arquivo_precos || !L.dias) { faltando.push(r.short); return }
    rooms[r.short] = { ...L, units: r.units, days: [], overrides: [] }
    return
  }
  if (!L || !L.days || !L.days.length) { faltando.push(r.short); return }
  rooms[r.short] = { ...L, units: r.units }
})
let k = ROOMS.length
const contexto = res[k++] || null
const mercado = completo ? res[k++] || null : null
const concorrentes = completo && (A.buscas || []).length ? res[k++] || null : null
const eventos = completo && A.eventos ? res[k++] || null : null
if (faltando.length) log(`Sem dados: ${faltando.join(', ')}`)
return { hoje: HOJE, fim: FIM, modo: MODO, pasta: PASTA, rooms, faltando, contexto, mercado, concorrentes, eventos }
