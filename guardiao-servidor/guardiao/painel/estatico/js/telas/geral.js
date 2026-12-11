// Visão geral: estado, sinais vitais ao vivo, últimas 24 horas, contadores, o que está em vigor
// e a linha do tempo de eventos e ações.

import { el, icone, limpar, texto, selo, pastilha, cartao, par, botao, esqueleto } from '../dom.js';
import * as formato from '../formato.js';
import * as graficos from '../graficos.js';

export const GRAVIDADES = ['info', 'baixa', 'media', 'alta', 'critica'];
const COR_GRAVIDADE = { info: 'texto-2', baixa: 'neutro', media: 'aviso', alta: 'grave', critica: 'critico' };
export const BORDA_GRAVIDADE = { info: 'neutro', baixa: 'neutro', media: 'aviso', alta: 'grave', critica: 'critico' };
export const REGISTRO = {
  faria: ['Faria', 'neutro'], feito: ['Feito', 'acento'], negado: ['Negado', 'aviso'], falhou: ['Falhou', 'critico'],
  desfeito: ['Desfeito', 'neutro'], expirado: ['Venceu', 'neutro'], intencao: ['Intenção', 'neutro'],
  reaplicado: ['Reaplicado', 'acento'], incerto: ['Incerto', 'aviso'], divergente: ['Divergente', 'aviso'],
  modo: ['Modo', 'acento'], config: ['Config', 'acento'], painel: ['Painel', 'neutro'],
  base_aprovada: ['Base aprovada', 'ok'],
};
const PONTOS_5MIN = 300;
const MAX_LINHA_TEMPO = 30;

/** Resumo curto de uma entidade ou alvo: "IP 198.51.100.7", "processo 4021 /tmp/x". */
export function resumoAlvo(alvo) {
  if (!alvo || typeof alvo !== 'object') return '';
  if (alvo.ip) return `IP ${alvo.ip}`;
  if (alvo.pid !== undefined) return `processo ${alvo.pid}${alvo.exe ? ` ${alvo.exe}` : ''}`;
  if (alvo.usuario) return `usuário ${alvo.usuario}`;
  if (alvo.caminho) return String(alvo.caminho);
  return Object.entries(alvo).filter(([k]) => k !== 'tipo' && k !== 'inicio').slice(0, 2)
    .map(([k, v]) => `${k} ${typeof v === 'object' ? JSON.stringify(v) : v}`).join(' · ');
}

function ultimos(lista, n) {
  return lista.length > n ? lista.slice(lista.length - n) : lista;
}

function legenda(itens) {
  return el('div', { classe: 'vital-legenda' }, itens.map(([cor, rotulo]) => el('span', { classe: 'legenda-item' }, [
    el('span', { classe: `legenda-cor legenda-${cor}` }), el('span', { texto: rotulo }),
  ])));
}

// -- sinais vitais ------------------------------------------------------------------------
const VITAIS = [
  {
    id: 'cpu', titulo: 'Processador', icone: 'processador',
    series: (p) => [{ valores: p.map((x) => x.cpu), cor: 'acento' }],
    max: 100,
    formato: (v) => formato.porcentagem(v),
    numero: (u) => formato.porcentagem(u.cpu),
    sub: (u) => {
      const partes = [];
      if (Array.isArray(u.nucleos)) partes.push(formato.plural(u.nucleos.length, 'núcleo', 'núcleos'));
      if (Array.isArray(u.carga)) partes.push(`carga ${formato.numero(u.carga[0], 2)}`);
      if (Number.isFinite(u.tarefas)) partes.push(`${formato.numero(u.tarefas, 0)} tarefas`);
      return partes.join(' · ');
    },
  },
  {
    id: 'mem', titulo: 'Memória', icone: 'memoria',
    series: (p) => [{ valores: p.map((x) => (x.mem && x.mem.total_kb ? (x.mem.usada_kb / x.mem.total_kb) * 100 : null)), cor: 'ok' }],
    max: 100,
    formato: (v) => formato.porcentagem(v),
    numero: (u) => (u.mem && u.mem.total_kb ? formato.porcentagem((u.mem.usada_kb / u.mem.total_kb) * 100) : '—'),
    sub: (u) => (u.mem ? `${formato.bytes(u.mem.usada_kb * 1024)} de ${formato.bytes(u.mem.total_kb * 1024)}` : ''),
  },
  {
    id: 'rede', titulo: 'Rede', icone: 'rede',
    series: (p) => [
      { valores: p.map((x) => (x.rede ? x.rede.rx_bps : null)), cor: 'acento' },
      { valores: p.map((x) => (x.rede ? x.rede.tx_bps : null)), cor: 'aviso' },
    ],
    formato: (v) => formato.taxa(v),
    numero: (u) => (u.rede ? `↓ ${formato.taxa(u.rede.rx_bps)}` : '—'),
    sub: (u) => (u.rede ? `↑ ${formato.taxa(u.rede.tx_bps)} saindo` : ''),
    legenda: [['acento', 'entrada'], ['aviso', 'saída']],
  },
  {
    id: 'disco', titulo: 'Disco', icone: 'disco',
    series: (p) => [
      { valores: p.map((x) => (x.disco ? x.disco.leitura_bps : null)), cor: 'acento' },
      { valores: p.map((x) => (x.disco ? x.disco.escrita_bps : null)), cor: 'ok' },
    ],
    formato: (v) => formato.taxa(v),
    numero: (u) => (u.disco ? formato.taxa(u.disco.escrita_bps) : '—'),
    sub: (u) => (u.disco ? `escrita · leitura ${formato.taxa(u.disco.leitura_bps)}` : ''),
    legenda: [['acento', 'leitura'], ['ok', 'escrita']],
  },
  {
    id: 'tcp', titulo: 'Conexões TCP', icone: 'porta',
    series: (p) => [
      { valores: p.map((x) => (x.tcp ? x.tcp.estabelecidas : null)), cor: 'acento' },
      { valores: p.map((x) => (x.tcp ? (x.tcp.entrando_s || 0) + (x.tcp.saindo_s || 0) : null)), cor: 'aviso' },
    ],
    formato: (v) => formato.numero(v, 1),
    numero: (u) => (u.tcp ? formato.numero(u.tcp.estabelecidas, 0) : '—'),
    sub: (u) => (u.tcp ? `estabelecidas · ${formato.numero((u.tcp.entrando_s || 0) + (u.tcp.saindo_s || 0))} novas/s` : ''),
    legenda: [['acento', 'estabelecidas'], ['aviso', 'novas por segundo']],
  },
];

// -- montagem -----------------------------------------------------------------------------
let partes = null;

function montarVitais(alvo) {
  const quadros = {};
  for (const v of VITAIS) {
    const numero = el('div', { classe: 'vital-numero', texto: '—' });
    const sub = el('div', { classe: 'vital-sub', texto: '' });
    const canvas = el('canvas', { classe: 'grafico', atributos: { role: 'img', 'aria-label': `${v.titulo}: últimos 5 minutos` } });
    const c = cartao({ titulo: v.titulo, icone: v.icone, extra: el('span', { classe: 'cartao-meta', texto: '5 min' }) });
    c.corpo.append(numero, sub, canvas);
    if (v.legenda) c.corpo.append(legenda(v.legenda));
    alvo.append(c.cartao);
    quadros[v.id] = { numero, sub, canvas };
  }
  return quadros;
}

function desenharVitais(estado) {
  const pontos = ultimos(estado.vitais, PONTOS_5MIN);
  const ultimo = pontos.length ? pontos[pontos.length - 1] : null;
  for (const v of VITAIS) {
    const q = partes.vitais[v.id];
    if (!ultimo) {
      texto(q.numero, '—');
      texto(q.sub, 'esperando os sinais vitais…');
      continue;
    }
    texto(q.numero, v.numero(ultimo));
    texto(q.sub, v.sub(ultimo));
    graficos.linha(q.canvas, v.series(pontos), { max: v.max, formato: v.formato, pontos: PONTOS_5MIN });
  }
}

function desenharEstado(d, alvo) {
  limpar(alvo);
  const g = d.guardiao;
  const modo = g.parado ? 'parado' : g.modo;
  const lista = el('dl');
  const linhaModo = el('span', {}, [selo(modo, formato.NOME_MODO[modo] || modo)]);
  if (g.modo_guardado && g.modo_guardado !== g.modo) {
    linhaModo.append(el('span', { classe: 'pequeno texto-2', texto: ` guardado: ${g.modo_guardado}` }));
  }
  lista.append(par('Modo', linhaModo));

  const falta = Array.isArray(g.falta_para_proteger) ? g.falta_para_proteger : [];
  const disj = g.disjuntor || {};
  lista.append(par('Disjuntor', disj.aberto
    ? el('span', {}, [pastilha('critico', 'aberto'), el('span', { classe: 'pequeno', texto: disj.motivo || '' })])
    : pastilha('ok', 'fechado')));
  const lb = g.linha_de_base || {};
  const base = el('span', {}, [lb.aprovada_em ? el('span', { texto: `aprovada ${formato.data(lb.aprovada_em)}` })
    : pastilha('aviso', 'não aprovada')]);
  if (lb.ha_proposta) base.append(pastilha('acento', 'proposta à espera'));
  lista.append(par('Linha de base', base));
  const tg = g.telegram || {};
  lista.append(par('Telegram', !tg.configurado ? pastilha('aviso', 'não configurado')
    : (tg.testado_em ? el('span', {}, [pastilha('ok', 'ok'), el('span', { classe: 'pequeno texto-2', texto: `testado ${formato.data(tg.testado_em)}` })])
      : pastilha('aviso', 'sem teste'))));
  const c = d.cerebro || {};
  let ia;
  if (!c.ligado) ia = pastilha('neutro', 'desligada');
  else if (c.disponivel) ia = el('span', {}, [pastilha('ok', 'pronta'), el('span', { classe: 'pequeno mono', texto: c.modelo || '' })]);
  else ia = el('span', {}, [pastilha('aviso', 'indisponível'), el('span', { classe: 'pequeno', texto: c.motivo || '' })]);
  lista.append(par('IA local', ia));
  if (g.ciclo) {
    lista.append(par('Ciclo', el('span', { classe: 'mono pequeno', texto: `nº ${g.ciclo.numero} · ${g.ciclo.duracao_ms} ms` })));
  }
  alvo.append(el('div', { classe: 'subtitulo', texto: 'O que falta para proteger' }));
  if (falta.length) {
    alvo.append(el('ul', { classe: 'lista-falta' }, falta.map((f) => el('li', { texto: f }))));
  } else {
    alvo.append(el('p', {}, pastilha('ok', 'Nada. Tudo pronto para o modo proteger.', { icone: 'escudo' })));
  }
  alvo.append(lista);
}

// -- veredito: uma frase, para quem não é técnico ----------------------------------------
/** Idade do instantâneo em segundos agora, ou null se não há instantâneo. */
function idadeAgora(estado) {
  if (!estado.instantaneo || !estado.idade || !Number.isFinite(estado.idade.idade_s)) {
    return estado.instantaneo ? 0 : null;
  }
  return estado.idade.idade_s + Math.max(0, (Date.now() - estado.idade.recebido_ms) / 1000);
}

/** {tipo, icone, frase, sub, botao}. As regras seguem a ordem do pedido do dono. */
export function veredito(estado) {
  const d = estado.instantaneo;
  const idade = idadeAgora(estado);
  if (!d && !estado.instantaneoAusente && estado.ligado !== false) {
    return { tipo: 'neutro', icone: 'relogio', frase: 'Lendo o estado do Guardião…' };
  }
  if (!d || !d.guardiao || idade === null || idade > 30) {
    const n = idade === null ? null : Math.round(idade);
    return { tipo: 'neutro', icone: 'relogio',
      frase: n === null ? 'Sem sinal do Guardião: ele ainda não publicou nada.' : `Sem sinal do Guardião há ${n} s.` };
  }
  const g = d.guardiao;
  const sub = g.modo === 'observar' && !g.parado ? 'Modo observar: o Guardião só anota o que faria.' : null;
  if (g.parado || g.modo === 'parado') {
    return { tipo: 'critico', icone: 'alerta', frase: 'O Guardião está parado. Nada está sendo vigiado.' };
  }
  const disj = g.disjuntor || {};
  if (disj.aberto || g.modo === 'contencao') {
    const motivo = typeof disj.motivo === 'string' && disj.motivo ? disj.motivo : 'não informado';
    return { tipo: 'critico', icone: 'alerta', frase: `O Guardião está em contenção: só desfaz ações. Motivo: ${motivo}.`, sub };
  }
  const ev = (d.contagens && d.contagens.eventos_24h) || {};
  const criticos = Number(ev.critica) || 0;
  const altos = Number(ev.alta) || 0;
  if (criticos > 0) {
    return { tipo: 'critico', icone: 'alerta', sub, botao: true,
      frase: `Atenção: ${formato.plural(criticos, 'evento crítico', 'eventos críticos')} nas últimas 24 horas.` };
  }
  if (altos > 0) {
    return { tipo: 'grave', icone: 'alerta', sub, botao: true,
      frase: `${formato.plural(altos, 'evento', 'eventos')} de gravidade alta nas últimas 24 horas.` };
  }
  const falhas = g.ciclo && g.ciclo.falhas && typeof g.ciclo.falhas === 'object' ? Object.keys(g.ciclo.falhas).length : 0;
  const erros = d.erros_de_coleta && typeof d.erros_de_coleta === 'object' ? Object.keys(d.erros_de_coleta).length : 0;
  if (falhas + erros > 0) {
    return { tipo: 'aviso', icone: 'alerta', sub,
      frase: `O Guardião está rodando, mas com ${formato.plural(falhas + erros, 'coleta', 'coletas')} com erro.` };
  }
  return { tipo: 'ok', icone: 'escudo', frase: 'Tudo certo. Nenhum evento grave nas últimas 24 horas.', sub };
}

function desenharVeredito(estado) {
  const v = veredito(estado);
  const chave = JSON.stringify(v);
  if (partes.vereditoChave === chave) return;
  partes.vereditoChave = chave;
  const caixa = partes.veredito;
  caixa.className = `veredito veredito-${v.tipo}`;
  limpar(caixa);
  caixa.append(
    el('div', { classe: 'veredito-icone' }, icone(v.icone)),
    el('div', { classe: 'veredito-texto' }, [
      el('p', { classe: 'veredito-frase', texto: v.frase }),
      v.sub ? el('p', { classe: 'veredito-sub', texto: v.sub }) : null,
    ]),
    v.botao ? botao({ texto: 'Ver eventos', tipo: 'secundario', icone: 'lista', aoClicar: () => partes.ctx.ir('eventos') }) : null,
  );
}

function contador(valor, rotulo, borda) {
  return el('div', { classe: `contador borda-${borda}` }, [
    el('div', { classe: 'contador-valor', texto: formato.numero(Number(valor) || 0, 0) }),
    el('div', { classe: 'contador-rotulo', texto: rotulo }),
  ]);
}

function desenharContadores(d, alvo) {
  limpar(alvo);
  const c = d.contagens || {};
  const ev = c.eventos_24h || {};
  const ac = c.acoes_24h || {};
  alvo.append(
    el('div', { classe: 'subtitulo', texto: 'Eventos nas últimas 24 h' }),
    el('div', { classe: 'contadores' }, GRAVIDADES.slice().reverse().map((g) => contador(ev[g], formato.NOME_GRAVIDADE[g], BORDA_GRAVIDADE[g]))),
    el('div', { classe: 'subtitulo', texto: 'Ações nas últimas 24 h' }),
    el('div', { classe: 'contadores' }, [
      contador(ac.faria, 'faria (só observando)', 'neutro'),
      contador(ac.feito, 'feitas', 'acento'),
      contador(ac.negado, 'negadas', 'aviso'),
      contador(c.bloqueios, 'bloqueios em vigor', 'grave'),
      contador(c.valendo, 'ações em vigor', 'acento'),
    ]),
  );
}

function desenhar24h(d) {
  const ref = formato.emMs(d.gerado_em);
  const fim = formato.emMs(d.series && d.series.fim);
  const rotulos = [];
  const pilhas = GRAVIDADES.map((g) => ({ rotulo: g, cor: COR_GRAVIDADE[g], valores: new Array(24).fill(0) }));
  const ssh = new Array(24).fill(0);
  for (let i = 0; i < 24; i += 1) rotulos.push(`${formato.hora(ref - (24 - i) * 3600000).slice(0, 2)}h`);
  const balde = (t) => {
    const idx = 23 - Math.floor((ref - t) / 3600000);
    return idx > 23 ? 23 : idx;
  };
  for (const e of d.eventos || []) {
    const i = balde(formato.emMs(e.quando));
    const g = GRAVIDADES.indexOf(e.gravidade);
    if (i >= 0 && g >= 0) pilhas[g].valores[i] += 1;
  }
  const falhas = (d.series && d.series.dados && d.series.dados.ssh_falhas) || [];
  if (Number.isFinite(fim)) {
    falhas.forEach((v, j) => {
      const i = balde(fim - (falhas.length - 1 - j) * 60000);
      if (i >= 0) ssh[i] += Number(v) || 0;
    });
  }
  graficos.barras(partes.canvas24, { rotulos, pilhas, linha: { valores: ssh, cor: 'acento', rotulo: 'falhas de SSH' } });
  const total = ssh.reduce((a, b) => a + b, 0);
  texto(partes.meta24, `${formato.plural(total, 'falha', 'falhas')} de SSH`);
}

function desenharVigor(d, alvo) {
  limpar(alvo);
  partes.prazos = [];
  const lista = Array.isArray(d.valendo) ? d.valendo : [];
  if (!lista.length) {
    alvo.append(el('p', { classe: 'vazio', texto: 'Nenhuma ação em vigor agora.' }));
    return;
  }
  const ul = el('ul', { classe: 'lista-vigor' });
  for (const v of lista) {
    const prazo = el('span', { classe: 'prazo', texto: formato.regressiva(v.expira_em) });
    if (v.expira_em) partes.prazos.push({ no: prazo, expira: v.expira_em });
    ul.append(el('li', { classe: 'item-vigor borda-grave' }, [
      el('div', { classe: 'item-corpo' }, [
        el('div', { classe: 'item-titulo', texto: v.titulo }),
        el('div', { classe: 'item-detalhe mono', texto: resumoAlvo(v.alvo) }),
        el('div', { classe: 'item-detalhe', texto: `desde ${formato.data(v.desde)}` }),
      ]),
      el('div', { classe: 'item-lado' }, v.expira_em ? ['vence', el('br'), prazo] : 'sem prazo'),
    ]));
  }
  alvo.append(ul);
}

function itensDaLinhaDoTempo(d) {
  const itens = [];
  for (const e of d.eventos || []) {
    itens.push({
      chave: `e:${e.id}`, t: formato.emMs(e.quando), borda: BORDA_GRAVIDADE[e.gravidade] || 'neutro',
      titulo: e.titulo, rotulo: formato.NOME_GRAVIDADE[e.gravidade] || e.gravidade, tipoSelo: e.gravidade,
      detalhe: [e.detector, resumoAlvo(e.entidade)].filter(Boolean).join(' · '),
    });
  }
  for (const a of d.acoes || []) {
    const [rotulo, cor] = REGISTRO[a.registro] || [a.registro, 'neutro'];
    itens.push({
      chave: `a:${a.seq}`, t: formato.emMs(a.ts), borda: cor, titulo: a.titulo, rotulo: `Ação: ${rotulo}`, tipoSelo: cor,
      detalhe: [resumoAlvo(a.alvo), a.motivo].filter(Boolean).join(' · '),
    });
  }
  itens.sort((x, y) => y.t - x.t);
  return itens.slice(0, MAX_LINHA_TEMPO);
}

function desenharLinhaDoTempo(d) {
  const ul = partes.linhaTempo;
  const itens = itensDaLinhaDoTempo(d);
  const vistos = new Set(itens.map((i) => i.chave));
  for (const [chave, no] of partes.nosTempo) {
    if (!vistos.has(chave)) {
      no.li.remove();
      partes.nosTempo.delete(chave);
    }
  }
  let anterior = null;
  for (const item of itens) {
    let no = partes.nosTempo.get(item.chave);
    if (!no) {
      const idade = el('span', { texto: formato.idade(item.t) });
      const li = el('li', { classe: `item-tempo borda-${item.borda}` }, [
        el('div', { classe: 'item-corpo' }, [
          el('div', { classe: 'item-titulo' }, [selo(item.tipoSelo, item.rotulo), ' ', el('span', { texto: item.titulo })]),
          el('div', { classe: 'item-detalhe', texto: item.detalhe }),
        ]),
        el('div', { classe: 'item-lado' }, [idade, el('br'), el('span', { texto: formato.data(item.t) })]),
      ]);
      no = { li, idade, t: item.t };
      partes.nosTempo.set(item.chave, no);
    }
    if (anterior === null) {
      if (ul.firstChild !== no.li) ul.prepend(no.li);
    } else if (anterior.nextSibling !== no.li) {
      anterior.after(no.li);
    }
    anterior = no.li;
  }
  partes.vazioTempo.hidden = itens.length > 0;
}

function desenharInstantaneo(estado) {
  const d = estado.instantaneo;
  if (!d || !d.guardiao) return;
  if (partes.seq === d.sequencia) return;
  partes.seq = d.sequencia;
  desenharEstado(d, partes.estado);
  desenharContadores(d, partes.contadores);
  desenhar24h(d);
  desenharVigor(d, partes.vigor);
  desenharLinhaDoTempo(d);
  const maquina = d.fatos && d.fatos.maquina && d.fatos.maquina.itens && d.fatos.maquina.itens[0];
  texto(partes.subtitulo, maquina ? `${maquina.dados.hostname || ''} · ${maquina.dados.distro_nome || ''}` : '');
}

export default {
  id: 'geral',
  titulo: 'Visão geral',
  curto: 'Geral',
  icone: 'escudo',

  montar(raiz, ctx) {
    const subtitulo = el('p', { classe: 'mono' });
    const vered = el('section', { classe: 'veredito veredito-neutro', atributos: { 'aria-live': 'polite', 'aria-label': 'Resumo' } });
    raiz.append(vered);
    raiz.append(el('div', { classe: 'cabecalho-tela' }, [el('h1', { texto: 'Visão geral' }), subtitulo]));

    const cEstado = cartao({ titulo: 'Estado do Guardião', icone: 'escudo', classe: 'col-4' });
    const cCont = cartao({ titulo: 'Contadores', icone: 'lista', classe: 'col-8' });
    cEstado.corpo.append(esqueleto(5));
    cCont.corpo.append(esqueleto(4));

    const gradeVitais = el('div', { classe: 'grade-vitais col-12', atributos: { role: 'group', 'aria-label': 'Sinais vitais ao vivo' } });

    const meta24 = el('span', { classe: 'cartao-meta' });
    const c24 = cartao({ titulo: 'Últimas 24 horas', icone: 'relogio', classe: 'col-8', extra: meta24 });
    const canvas24 = el('canvas', { classe: 'grafico grafico-alto', atributos: { role: 'img',
      'aria-label': 'Eventos por hora e gravidade nas últimas 24 horas, com as falhas de SSH' } });
    c24.corpo.append(canvas24, legenda([['critico', 'crítica'], ['grave', 'alta'], ['aviso', 'média'], ['neutro', 'baixa'],
      ['acento', 'falhas de SSH (linha, escala à direita)']]));

    const cVigor = cartao({ titulo: 'Em vigor agora', icone: 'cadeado', classe: 'col-4' });
    cVigor.corpo.append(esqueleto(3));

    const linhaTempo = el('ul', { classe: 'linha-tempo', atributos: { 'aria-live': 'polite', 'aria-relevant': 'additions',
      'aria-label': 'Linha do tempo' } });
    const vazioTempo = el('p', { classe: 'vazio', texto: 'Nada aconteceu ainda.', atributos: { hidden: true } });
    const cTempo = cartao({ titulo: 'Linha do tempo', icone: 'pulso', classe: 'col-12',
      extra: el('span', { classe: 'quadro-estado' }, [el('span', { classe: 'ponto-vivo' }), 'ao vivo']) });
    cTempo.corpo.append(linhaTempo, vazioTempo);

    raiz.append(el('div', { classe: 'grade' }, [cEstado.cartao, cCont.cartao, gradeVitais, c24.cartao, cVigor.cartao,
      cTempo.cartao]));

    partes = {
      subtitulo, estado: cEstado.corpo, contadores: cCont.corpo, canvas24, meta24, vigor: cVigor.corpo,
      linhaTempo, vazioTempo, nosTempo: new Map(), prazos: [], seq: null, vitais: null,
      veredito: vered, vereditoChave: null, ctx,
    };
    partes.vitais = montarVitais(gradeVitais);

    ctx.aCadaSegundo(() => {
      if (!partes) return;
      desenharVeredito(partes.ctx.estado);
      for (const p of partes.prazos) texto(p.no, formato.regressiva(p.expira));
      for (const no of partes.nosTempo.values()) texto(no.idade, formato.idade(no.t));
    });
    desenharVitais(ctx.estado);
    desenharInstantaneo(ctx.estado);
    desenharVeredito(ctx.estado);
  },

  atualizar(ctx) {
    if (!partes) return;
    if (ctx.mudou.includes('vitais')) desenharVitais(ctx.estado);
    if (ctx.mudou.includes('instantaneo')) desenharInstantaneo(ctx.estado);
    partes.ctx = ctx;
    desenharVeredito(ctx.estado);
  },

  desmontar() {
    partes = null;
  },
};
