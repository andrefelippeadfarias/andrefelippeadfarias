// Eventos: a lista do instantâneo (até 300), com filtro por gravidade, por detector e por texto,
// e o detalhe de cada evento num painel lateral (tela cheia no celular).
// O texto do invasor (evento.hostil) só aparece no detalhe, sempre na caixaDoInvasor.

import { el, limpar, texto, selo, pastilha, cartao, par, caixaDoInvasor, botao, esqueleto } from '../dom.js';
import * as formato from '../formato.js';
import { GRAVIDADES, BORDA_GRAVIDADE } from './geral.js';

let partes = null;
let pedidoDeDetalhe = null; // id de evento que outra tela pediu para abrir

/** Outra tela (Ações) pede para abrir o detalhe de um evento; depois chame ctx.ir('eventos'). */
export function pedirDetalhe(idEvento) {
  pedidoDeDetalhe = typeof idEvento === 'string' ? idEvento : null;
  if (partes && pedidoDeDetalhe) abrirPorId(pedidoDeDetalhe);
}

/** Resumo curto da entidade: "IP 203.0.113.9", "pid 4021 · /tmp/x", "porta 8081/tcp", um caminho. */
export function resumoEntidade(ent) {
  if (!ent || typeof ent !== 'object') return '';
  const partesTexto = [];
  if (ent.ip) partesTexto.push(`IP ${ent.ip}`);
  if (ent.pid !== undefined && ent.pid !== null) partesTexto.push(`pid ${ent.pid}`);
  if (ent.exe) partesTexto.push(String(ent.exe));
  if (ent.porta !== undefined && ent.porta !== null) partesTexto.push(`porta ${ent.porta}${ent.proto ? `/${ent.proto}` : ''}`);
  if (ent.caminho) partesTexto.push(String(ent.caminho));
  if (ent.usuario) partesTexto.push(`usuário ${ent.usuario}`);
  if (!partesTexto.length) {
    for (const [k, v] of Object.entries(ent)) {
      if (k === 'tipo' || k === 'inicio' || v === null || typeof v === 'object') continue;
      partesTexto.push(`${k} ${v}`);
      if (partesTexto.length >= 2) break;
    }
  }
  return partesTexto.join(' · ');
}

function valorLegivel(v) {
  if (v === null || v === undefined || v === '') return '—';
  if (typeof v === 'boolean') return v ? 'sim' : 'não';
  if (Array.isArray(v)) return v.map((x) => (typeof x === 'object' ? JSON.stringify(x) : String(x))).join(', ');
  if (typeof v === 'object') return JSON.stringify(v);
  return String(v);
}

function tituloDetector(cat, id) {
  const d = cat && cat.detectores && cat.detectores[id];
  return (d && d.titulo) || id;
}

function tituloAcao(cat, tipo) {
  const a = cat && cat.acoes && cat.acoes[tipo];
  return (a && a.titulo) || tipo;
}

function textoDecisao(e, cat, observando) {
  const d = e.decisao;
  if (!d || !Array.isArray(d.acoes) || !d.acoes.length) return 'sem ação';
  const titulos = d.acoes.map((t) => tituloAcao(cat, t)).join(', ');
  return observando ? `faria: ${titulos}` : titulos;
}

// -- filtros -------------------------------------------------------------------------------
function casa(e, filtro, cat, observando) {
  if (filtro.gravidades.size && !filtro.gravidades.has(e.gravidade)) return false;
  if (filtro.detector && e.detector !== filtro.detector) return false;
  if (filtro.texto) {
    const visivel = [e.titulo, e.detector, tituloDetector(cat, e.detector), resumoEntidade(e.entidade),
      textoDecisao(e, cat, observando), formato.NOME_GRAVIDADE[e.gravidade] || e.gravidade].join(' ').toLowerCase();
    if (!visivel.includes(filtro.texto)) return false;
  }
  return true;
}

function desenharFiltros(eventos, cat) {
  const contagem = {};
  for (const g of GRAVIDADES) contagem[g] = 0;
  for (const e of eventos) if (Object.hasOwn(contagem, e.gravidade)) contagem[e.gravidade] += 1;
  limpar(partes.pastilhas);
  for (const g of GRAVIDADES.slice().reverse()) {
    const ligada = partes.filtro.gravidades.has(g);
    const b = el('button', {
      classe: `filtro-pastilha borda-${BORDA_GRAVIDADE[g]}${ligada ? ' ligada' : ''}`,
      atributos: { type: 'button', 'aria-pressed': ligada ? 'true' : 'false' },
    }, [el('span', { texto: formato.NOME_GRAVIDADE[g] }), el('span', { classe: 'filtro-contagem', texto: String(contagem[g]) })]);
    b.addEventListener('click', () => {
      if (partes.filtro.gravidades.has(g)) partes.filtro.gravidades.delete(g);
      else partes.filtro.gravidades.add(g);
      desenharLista(true);
    });
    partes.pastilhas.append(b);
  }
  const atual = partes.filtro.detector;
  const ids = [...new Set(eventos.map((e) => e.detector))].sort();
  if (atual && !ids.includes(atual)) ids.push(atual);
  limpar(partes.detector);
  partes.detector.append(el('option', { texto: 'Todos os detectores', atributos: { value: '' } }));
  for (const id of ids) {
    partes.detector.append(el('option', { texto: `${id} · ${tituloDetector(cat, id)}`, atributos: { value: id } }));
  }
  partes.detector.value = atual;
}

// -- lista ---------------------------------------------------------------------------------
function desenharLista(soFiltro = false) {
  const est = partes.ctx.estado;
  const d = est.instantaneo;
  const cat = est.catalogo;
  const eventos = d && Array.isArray(d.eventos) ? d.eventos.slice(0, 300) : [];
  const observando = !!(d && d.guardiao && d.guardiao.modo === 'observar');
  desenharFiltros(eventos, cat);
  const lista = eventos.filter((e) => casa(e, partes.filtro, cat, observando));
  limpar(partes.lista);
  partes.idades = [];
  texto(partes.contagem, eventos.length ? `${lista.length} de ${eventos.length}` : '');
  if (!eventos.length) {
    partes.lista.append(el('li', { classe: 'vazio', texto: 'Nenhum evento registrado.' }));
    return;
  }
  if (!lista.length) {
    partes.lista.append(el('li', { classe: 'vazio', texto: 'Nenhum evento com estes filtros.' }));
    return;
  }
  for (const e of lista) {
    const idade = el('span', { texto: formato.idade(e.quando) });
    partes.idades.push({ no: idade, t: e.quando });
    const b = el('button', { classe: `item-evento borda-${BORDA_GRAVIDADE[e.gravidade] || 'neutro'}`,
      atributos: { type: 'button', 'aria-haspopup': 'dialog' } }, [
      el('span', { classe: 'evento-hora mono', texto: formato.hora(e.quando) }),
      el('span', { classe: 'item-corpo' }, [
        el('span', { classe: 'item-titulo' }, [selo(e.gravidade, formato.NOME_GRAVIDADE[e.gravidade] || e.gravidade), ' ',
          el('span', { texto: tituloDetector(cat, e.detector) })]),
        el('span', { classe: 'item-detalhe mono', texto: resumoEntidade(e.entidade) || '—' }),
        el('span', { classe: 'item-detalhe', texto: textoDecisao(e, cat, observando) }),
      ]),
      el('span', { classe: 'item-lado' }, [idade, el('br'), el('span', { texto: e.detector })]),
    ]);
    b.addEventListener('click', () => abrirDetalhe(e));
    partes.lista.append(el('li', {}, b));
  }
  if (!soFiltro && pedidoDeDetalhe) abrirPorId(pedidoDeDetalhe);
}

// -- detalhe -------------------------------------------------------------------------------
function abrirPorId(id) {
  const d = partes.ctx.estado.instantaneo;
  if (!d || !Array.isArray(d.eventos)) return;
  const e = d.eventos.find((x) => x.id === id);
  pedidoDeDetalhe = null;
  if (e) abrirDetalhe(e);
  else partes.ctx.avisar('aviso', 'Evento fora da lista', 'Este evento já saiu dos 300 mais recentes do painel.');
}

function secao(titulo, filhos) {
  return el('section', { classe: 'detalhe-secao' }, [el('h3', { classe: 'subtitulo', texto: titulo }), filhos]);
}

function abrirDetalhe(e) {
  if (partes.dialogo) partes.dialogo.close();
  const est = partes.ctx.estado;
  const cat = est.catalogo;
  const det = (cat && cat.detectores && cat.detectores[e.detector]) || {};
  const observando = !!(est.instantaneo && est.instantaneo.guardiao && est.instantaneo.guardiao.modo === 'observar');
  const dialogo = el('dialog', { classe: 'painel-lateral', atributos: { 'aria-labelledby': 'evento-titulo' } });
  const fechar = botao({ texto: 'Fechar o detalhe', tipo: 'fantasma', icone: 'fechar', soIcone: true,
    aoClicar: () => dialogo.close() });

  const geral = el('dl', {}, [
    par('Detector', `${e.detector} · ${tituloDetector(cat, e.detector)}`),
    det.grupo ? par('Grupo', (cat.grupos_de_detectores && cat.grupos_de_detectores[det.grupo]) || det.grupo) : null,
    par('Quando', `${formato.data(e.quando)} (${formato.idade(e.quando)})`),
    par('Gravidade', selo(e.gravidade, formato.NOME_GRAVIDADE[e.gravidade] || e.gravidade)),
    par('Identificador', el('span', { classe: 'mono', texto: e.id })),
  ]);
  const entidade = el('dl', {}, Object.entries(e.entidade || {}).map(([k, v]) => par(k, valorLegivel(v))));
  const resumoPares = Object.entries(e.resumo || {});
  const resumo = resumoPares.length ? el('dl', {}, resumoPares.map(([k, v]) => par(k, valorLegivel(v))))
    : el('p', { classe: 'vazio', texto: 'Sem resumo.' });

  let hostil;
  const campos = Object.entries(e.hostil || {});
  if (e.do_diario) {
    hostil = el('p', { classe: 'vazio', texto: 'Texto do invasor não guardado (evento anterior ao último reinício).' });
  } else if (!campos.length) {
    hostil = el('p', { classe: 'vazio', texto: 'Este evento não trouxe texto de fora.' });
  } else {
    hostil = el('div', { classe: 'detalhe-hostis' }, campos.map(([campo, valor]) => el('div', { classe: 'campo-hostil' }, [
      el('div', { classe: 'pequeno texto-2', texto: campo }), caixaDoInvasor(valor),
    ])));
  }

  let decisao;
  const dec = e.decisao;
  if (!dec) {
    decisao = el('p', { classe: 'vazio', texto: 'Nenhuma decisão registrada para este evento.' });
  } else {
    const acoes = Array.isArray(dec.acoes) && dec.acoes.length
      ? el('span', {}, dec.acoes.map((t) => pastilha(observando ? 'neutro' : 'acento', tituloAcao(cat, t))))
      : 'nenhuma';
    decisao = el('dl', {}, [
      par('Gravidade da regra', det.gravidade ? selo(det.gravidade, formato.NOME_GRAVIDADE[det.gravidade] || det.gravidade) : '—'),
      par('Gravidade final', selo(dec.gravidade_final, formato.NOME_GRAVIDADE[dec.gravidade_final] || dec.gravidade_final)),
      par('Origem', dec.origem || '—'),
      par(observando ? 'Ações (faria, no modo observar)' : 'Ações', acoes),
      dec.aviso ? par('Aviso', dec.aviso) : null,
    ]);
  }

  dialogo.append(
    el('header', { classe: 'painel-lateral-cabecalho' }, [
      el('h2', { atributos: { id: 'evento-titulo' } }, [selo(e.gravidade, formato.NOME_GRAVIDADE[e.gravidade] || e.gravidade),
        ' ', el('span', { texto: e.titulo || tituloDetector(cat, e.detector) })]),
      fechar,
    ]),
    el('div', { classe: 'painel-lateral-corpo' }, [
      secao('Evento', geral),
      secao('Entidade', entidade),
      secao('Resumo', resumo),
      secao('Texto de fora', hostil),
      secao('Decisão', decisao),
      secao('O que o Guardião faz neste caso', el('p', { texto: det.resposta || 'Sem texto no catálogo.' })),
    ]),
  );
  const antes = document.activeElement;
  dialogo.addEventListener('close', () => {
    dialogo.remove();
    if (partes && partes.dialogo === dialogo) partes.dialogo = null;
    if (antes && antes.isConnected && typeof antes.focus === 'function') antes.focus();
  });
  dialogo.addEventListener('click', (ev) => { if (ev.target === dialogo) dialogo.close(); });
  document.body.append(dialogo);
  partes.dialogo = dialogo;
  dialogo.showModal();
  fechar.focus();
}

export default {
  id: 'eventos',
  titulo: 'Eventos',
  curto: 'Eventos',
  icone: 'lista',

  montar(raiz, ctx) {
    const contagem = el('span', { classe: 'cartao-meta' });
    const pastilhas = el('div', { classe: 'filtro-pastilhas', atributos: { role: 'group', 'aria-label': 'Filtrar por gravidade' } });
    const detector = el('select', { classe: 'controle', atributos: { 'aria-label': 'Filtrar por detector' } });
    const busca = el('input', { classe: 'controle', atributos: { type: 'search', placeholder: 'Buscar nos eventos',
      'aria-label': 'Buscar nos eventos', maxlength: '100' } });
    const lista = el('ul', { classe: 'lista-eventos', atributos: { 'aria-label': 'Eventos' } });
    const c = cartao({ titulo: 'Eventos recentes', icone: 'lista', classe: 'col-12', extra: contagem });
    c.corpo.append(
      el('div', { classe: 'filtros' }, [pastilhas, el('div', { classe: 'filtros-linha' }, [detector, busca])]),
      lista,
    );
    lista.append(el('li', {}, esqueleto(4)));
    raiz.append(
      el('div', { classe: 'cabecalho-tela' }, [el('h1', { texto: 'Eventos' }),
        el('p', { texto: 'O que os detectores viram. Clique num evento para ver tudo.' })]),
      el('div', { classe: 'grade' }, c.cartao),
    );
    partes = { ctx, lista, contagem, pastilhas, detector, busca, idades: [], seq: null, dialogo: null,
      filtro: { gravidades: new Set(), detector: '', texto: '' } };
    detector.addEventListener('change', () => {
      partes.filtro.detector = detector.value;
      desenharLista(true);
    });
    busca.addEventListener('input', () => {
      partes.filtro.texto = busca.value.trim().toLowerCase();
      desenharLista(true);
    });
    ctx.aCadaSegundo(() => {
      if (!partes) return;
      for (const i of partes.idades) texto(i.no, formato.idade(i.t));
    });
    if (ctx.estado.instantaneo) {
      partes.seq = ctx.estado.instantaneo.sequencia;
      desenharLista();
    }
  },

  atualizar(ctx) {
    if (!partes) return;
    partes.ctx = ctx;
    const d = ctx.estado.instantaneo;
    const novo = ctx.mudou.includes('instantaneo') && d && d.sequencia !== partes.seq;
    if (novo || ctx.mudou.includes('catalogo')) {
      partes.seq = d ? d.sequencia : null;
      desenharLista();
    }
  },

  desmontar() {
    if (partes && partes.dialogo) partes.dialogo.close();
    partes = null;
  },
};
