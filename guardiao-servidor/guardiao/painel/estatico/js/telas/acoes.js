// Ações: o que está em vigor (com desbloquear e desfazer), os comandos ao vigia e o diário das ações.
// Todo pedido passa pelo mesmo diálogo de confirmação; os que afrouxam a proteção só valem depois
// de confirmados pelo Telegram ou pelo terminal do servidor.

import { el, anexar, limpar, texto, pastilha, cartao, tabela, botao, esqueleto } from '../dom.js';
import * as formato from '../formato.js';
import { REGISTRO, resumoAlvo } from './geral.js';
import { pedirDetalhe } from './eventos.js';
import { pedirComConfirmacao } from '../pedidos.js';

let partes = null;

// -- em vigor ------------------------------------------------------------------------------
function desenharVigor(d) {
  const alvo = partes.vigor;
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
    const ip = v.tipo === 'bloquear_ip' && v.alvo && typeof v.alvo.ip === 'string' ? v.alvo.ip : null;
    const b = ip
      ? botao({ texto: 'Pedir o desbloqueio deste IP', tipo: 'secundario', aoClicar: () => pedirComConfirmacao(partes.ctx,
        'desbloquear', { ip }, { titulo: 'Desbloquear este IP?', icone: 'cadeado', confirmar: 'Pedir o desbloqueio',
          frase: `O IP ${ip} volta a poder falar com o servidor.` }) })
      : botao({ texto: 'Pedir para desfazer', tipo: 'secundario', aoClicar: () => pedirComConfirmacao(partes.ctx,
        'desfazer', { id: v.id }, { titulo: 'Desfazer esta ação?', icone: 'cadeado', confirmar: 'Pedir para desfazer',
          frase: `A ação "${v.titulo}" (${resumoAlvo(v.alvo)}) será desfeita.` }) });
    ul.append(el('li', { classe: 'item-vigor borda-grave' }, [
      el('div', { classe: 'item-corpo' }, [
        el('div', { classe: 'item-titulo', texto: v.titulo }),
        el('div', { classe: 'item-detalhe mono', texto: resumoAlvo(v.alvo) }),
        el('div', { classe: 'item-detalhe', texto: `desde ${formato.data(v.desde)} · ${v.id}` }),
        el('div', { classe: 'item-botoes' }, b),
      ]),
      el('div', { classe: 'item-lado' }, v.expira_em ? ['vence', el('br'), prazo] : 'sem prazo'),
    ]));
  }
  alvo.append(ul);
}

// -- comandos ------------------------------------------------------------------------------
function linhaComando(titulo, descricao, controles) {
  return el('div', { classe: 'linha-comando' }, [
    el('div', { classe: 'item-corpo' }, [el('div', { classe: 'item-titulo', texto: titulo }),
      el('div', { classe: 'item-detalhe', texto: descricao })]),
    el('div', { classe: 'linha-comando-controles' }, controles),
  ]);
}

function montarComandos(alvo) {
  const ctx = () => partes.ctx;
  const parar = botao({ texto: 'Parar o Guardião', tipo: 'perigo', aoClicar: () => pedirComConfirmacao(ctx(), 'parar', {},
    { titulo: 'Parar o Guardião?', confirmar: 'Pedir para parar', tipo: 'perigo',
      frase: 'O Guardião para de agir: continua olhando, mas não bloqueia nem congela nada até você retomar.' }) });
  const retomar = botao({ texto: 'Retomar', tipo: 'secundario', aoClicar: () => pedirComConfirmacao(ctx(), 'retomar', {},
    { titulo: 'Retomar o Guardião?', confirmar: 'Retomar', icone: 'escudo',
      frase: 'O Guardião volta a agir no modo em que estava.' }) });

  const seletorModo = el('select', { classe: 'controle', atributos: { 'aria-label': 'Modo novo' } }, [
    el('option', { texto: 'Observar (só avisa)', atributos: { value: 'observar' } }),
    el('option', { texto: 'Proteger (age sozinho)', atributos: { value: 'proteger' } }),
  ]);
  const faltaModo = el('ul', { classe: 'lista-falta pequeno' });
  const pedirModo = botao({ texto: 'Pedir a mudança de modo', tipo: 'secundario', aoClicar: () => {
    const modo = seletorModo.value === 'proteger' ? 'proteger' : 'observar';
    pedirComConfirmacao(ctx(), 'modo', { modo }, { titulo: 'Mudar o modo?', confirmar: 'Pedir a mudança', icone: 'escudo',
      frase: modo === 'proteger'
        ? 'No modo proteger o Guardião bloqueia, congela e isola sozinho quando vê um ataque.'
        : 'No modo observar o Guardião só olha e avisa; não age sozinho.' });
  } });

  const soltar = botao({ texto: 'Soltar tudo', tipo: 'perigo', icone: 'raio', aoClicar: () => pedirComConfirmacao(ctx(),
    'soltar_tudo', {}, { titulo: 'Soltar tudo?', icone: 'raio', confirmar: 'Pedir para soltar tudo', tipo: 'perigo',
      frase: 'Isto desfaz todos os bloqueios de IP, congelamentos e isolamentos que o Guardião pôs em vigor.' }) });

  const minutos = el('input', { classe: 'controle controle-curto', atributos: { type: 'number', min: '1', max: '60',
    value: '10', inputmode: 'numeric', 'aria-label': 'Minutos de isolamento (1 a 60)' } });
  const isolar = botao({ texto: 'Isolar o servidor', tipo: 'perigo', aoClicar: () => {
    const n = Number(minutos.value);
    if (!Number.isInteger(n) || n < 1 || n > 60) {
      partes.ctx.avisar('critico', 'Minutos fora da faixa', 'Escolha de 1 a 60 minutos.');
      minutos.focus();
      return;
    }
    pedirComConfirmacao(ctx(), 'isolar', { minutos: n }, { titulo: 'Isolar o servidor?', confirmar: 'Pedir o isolamento',
      tipo: 'perigo', frase: `Por ${formato.plural(n, 'minuto', 'minutos')} o servidor só fala com os IPs de `
        + 'administrador. Sites e serviços ficam fora do ar para o resto do mundo.' });
  } });
  const testar = botao({ texto: 'Testar o alerta', tipo: 'secundario', aoClicar: () => pedirComConfirmacao(ctx(),
    'testar_alerta', {}, { titulo: 'Testar o alerta?', confirmar: 'Mandar o teste', icone: 'alerta',
      frase: 'O Guardião manda uma mensagem de teste pelo Telegram.' }) });

  alvo.append(
    linhaComando('Parar e retomar', 'Parar deixa o Guardião só olhando. Retomar faz ele voltar a agir.', [parar, retomar]),
    linhaComando('Mudar o modo', 'Observar só avisa. Proteger também age sozinho.', [seletorModo, pedirModo]),
    faltaModo,
    linhaComando('Soltar tudo', 'Desfaz todos os bloqueios, congelamentos e isolamentos em vigor.', [soltar]),
    linhaComando('Isolar o servidor', 'Corta o servidor da internet, menos os IPs de administrador.', [
      el('label', { classe: 'rotulo-em-linha' }, [minutos, el('span', { texto: 'min' })]), isolar]),
    linhaComando('Testar o alerta', 'Confere se as mensagens do Guardião chegam ao seu Telegram.', [testar]),
  );
  partes.faltaModo = faltaModo;
  partes.seletorModo = seletorModo;
}

function desenharModo(d) {
  const g = d.guardiao || {};
  const falta = Array.isArray(g.falta_para_proteger) ? g.falta_para_proteger : [];
  limpar(partes.faltaModo);
  if (partes.modoVisto !== g.modo) {
    partes.modoVisto = g.modo;
    partes.seletorModo.value = g.modo === 'proteger' ? 'observar' : 'proteger';
  }
  if (g.modo !== 'proteger') {
    if (falta.length) {
      anexar(partes.faltaModo, [el('li', { classe: 'texto-2', texto: 'Falta para proteger:' }),
        falta.map((f) => el('li', { texto: f }))]);
    }
  }
}

// -- diário --------------------------------------------------------------------------------
function desenharDiario(d) {
  const todos = Array.isArray(d.acoes) ? d.acoes.slice(0, 300) : [];
  const registros = [...new Set(todos.map((a) => a.registro))].sort();
  const atual = partes.filtroRegistro.value;
  limpar(partes.filtroRegistro);
  partes.filtroRegistro.append(el('option', { texto: 'Todos os registros', atributos: { value: '' } }));
  for (const r of registros) {
    partes.filtroRegistro.append(el('option', { texto: (REGISTRO[r] || [r])[0], atributos: { value: r } }));
  }
  partes.filtroRegistro.value = registros.includes(atual) ? atual : '';
  const reg = partes.filtroRegistro.value;
  const busca = partes.busca.value.trim().toLowerCase();
  const lista = todos.filter((a) => {
    if (reg && a.registro !== reg) return false;
    if (!busca) return true;
    return [a.titulo, a.tipo, resumoAlvo(a.alvo), a.motivo, a.id, (REGISTRO[a.registro] || [a.registro])[0]]
      .join(' ').toLowerCase().includes(busca);
  });
  texto(partes.contagemDiario, todos.length ? `${lista.length} de ${todos.length}` : '');
  const linhas = lista.map((a) => {
    const [rotulo, cor] = REGISTRO[a.registro] || [a.registro, 'neutro'];
    const evento = typeof a.evento === 'string' && a.evento
      ? el('button', { classe: 'botao-link', texto: 'ver o evento', atributos: { type: 'button' },
        ao: { click: () => { pedirDetalhe(a.evento); partes.ctx.ir('eventos'); } } })
      : '—';
    return [el('span', { classe: 'mono', texto: formato.data(a.ts) }), pastilha(cor, rotulo), a.titulo || a.tipo,
      el('span', { classe: 'mono', texto: resumoAlvo(a.alvo) || '—' }), a.motivo || '—', evento];
  });
  limpar(partes.diario);
  partes.diario.append(tabela(['Hora', 'Registro', 'Ação', 'Alvo', 'Motivo', 'Evento'], linhas, {
    max: 40, memoria: partes.memDiario, rotulo: 'Diário das ações',
    vazio: todos.length ? 'Nenhum registro com estes filtros.' : 'O diário ainda está vazio.',
  }));
}

function desenhar(est) {
  const d = est.instantaneo;
  if (!d) return;
  partes.seq = d.sequencia;
  desenharVigor(d);
  desenharModo(d);
  desenharDiario(d);
}

export default {
  id: 'acoes',
  titulo: 'Ações',
  curto: 'Ações',
  icone: 'raio',

  montar(raiz, ctx) {
    const cVigor = cartao({ titulo: 'Em vigor', icone: 'cadeado', classe: 'col-6' });
    const cCom = cartao({ titulo: 'Comandos', icone: 'raio', classe: 'col-6' });
    const contagemDiario = el('span', { classe: 'cartao-meta' });
    const cDiario = cartao({ titulo: 'Diário', icone: 'lista', classe: 'col-12', extra: contagemDiario });
    cVigor.corpo.append(esqueleto(3));
    const filtroRegistro = el('select', { classe: 'controle', atributos: { 'aria-label': 'Filtrar por registro' } });
    const busca = el('input', { classe: 'controle', atributos: { type: 'search', placeholder: 'Buscar no diário',
      'aria-label': 'Buscar no diário', maxlength: '100' } });
    const diario = el('div', { classe: 'tabela-larga' }, esqueleto(4));
    cDiario.corpo.append(el('div', { classe: 'filtros-linha' }, [filtroRegistro, busca]), diario);
    cCom.corpo.append(el('p', { classe: 'pequeno texto-2', texto: 'O que afrouxa a proteção só vale depois de você '
      + 'confirmar pelo Telegram ou pelo terminal do servidor.' }));
    raiz.append(
      el('div', { classe: 'cabecalho-tela' }, [el('h1', { texto: 'Ações' }),
        el('p', { texto: 'O que o Guardião pôs em vigor, os pedidos que você pode fazer e o diário.' })]),
      el('div', { classe: 'grade' }, [cVigor.cartao, cCom.cartao, cDiario.cartao]),
    );
    partes = { ctx, vigor: cVigor.corpo, diario, filtroRegistro, busca, contagemDiario, memDiario: {}, prazos: [], seq: null };
    montarComandos(cCom.corpo);
    filtroRegistro.addEventListener('change', () => { if (ctx.estado.instantaneo) desenharDiario(ctx.estado.instantaneo); });
    busca.addEventListener('input', () => { if (partes.ctx.estado.instantaneo) desenharDiario(partes.ctx.estado.instantaneo); });
    ctx.aCadaSegundo(() => {
      if (!partes) return;
      for (const p of partes.prazos) texto(p.no, formato.regressiva(p.expira));
    });
    desenhar(ctx.estado);
  },

  atualizar(ctx) {
    if (!partes) return;
    partes.ctx = ctx;
    const d = ctx.estado.instantaneo;
    if (ctx.mudou.includes('instantaneo') && d && d.sequencia !== partes.seq) desenhar(ctx.estado);
  },

  desmontar() {
    partes = null;
  },
};
