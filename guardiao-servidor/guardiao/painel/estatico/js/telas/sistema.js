// Sistema: a saúde do próprio Guardião, a IA local, os erros de coleta, a rotina noturna e o "Sobre".
// As durações do ciclo ficam só na memória desta aba (as últimas 60), para o gráfico curto.

import { el, limpar, texto, pastilha, cartao, tabela, par, esqueleto } from '../dom.js';
import { assinar } from '../estado.js';
import * as formato from '../formato.js';
import * as graficos from '../graficos.js';

const MAX_DURACOES = 60;
const duracoes = []; // {seq, ms}
let partes = null;

// Guarda a duração de cada ciclo novo, mesmo com outra tela aberta.
assinar((est, chaves) => {
  if (!chaves.includes('instantaneo')) return;
  const d = est.instantaneo;
  if (!d || !d.guardiao || !d.guardiao.ciclo) {
    if (!d) duracoes.length = 0;
    return;
  }
  const numero = d.guardiao.ciclo.numero;
  const ms = Number(d.guardiao.ciclo.duracao_ms);
  if (!Number.isFinite(ms)) return;
  if (duracoes.length && duracoes[duracoes.length - 1].seq === numero) return;
  duracoes.push({ seq: numero, ms });
  if (duracoes.length > MAX_DURACOES) duracoes.splice(0, duracoes.length - MAX_DURACOES);
});

function desenharGuardiao(d) {
  const g = d.guardiao || {};
  const ciclo = g.ciclo || {};
  const proprio = g.proprio || {};
  const falhas = Object.entries(ciclo.falhas || {});
  const modo = g.parado ? 'parado' : g.modo;
  limpar(partes.guardiao);
  partes.guardiao.append(el('dl', {}, [
    par('Versão', el('span', { classe: 'mono', texto: g.versao || '—' })),
    par('Modo', pastilha(modo === 'proteger' ? 'ok' : (modo === 'parado' ? 'critico' : 'acento'), formato.NOME_MODO[modo] || modo || '—')),
    par('Ligado desde', g.partida_em ? `${formato.data(g.partida_em)} (${formato.idade(g.partida_em)})` : '—'),
    par('Ciclo', el('span', { classe: 'mono', texto: `nº ${formato.numero(Number(ciclo.numero), 0)}` })),
    par('Duração do ciclo', el('span', { classe: 'mono', texto: Number.isFinite(ciclo.duracao_ms) ? `${ciclo.duracao_ms} ms` : '—' })),
    par('Falhas no ciclo', falhas.length ? el('span', {}, falhas.map(([k, v]) => pastilha('aviso', `${k}: ${v}`)))
      : pastilha('ok', 'nenhuma')),
    par('Memória do processo', Number.isFinite(proprio.rss_kb) ? formato.bytes(proprio.rss_kb * 1024) : '—'),
    par('Processador usado', Number.isFinite(proprio.cpu_s) ? formato.duracao(proprio.cpu_s) : '—'),
    par('PID', el('span', { classe: 'mono', texto: proprio.pid ?? '—' })),
  ]));
  if (duracoes.length >= 2) {
    partes.grafico.hidden = false;
    partes.notaGrafico.hidden = true;
    graficos.linha(partes.grafico, [{ valores: duracoes.map((x) => x.ms), cor: 'acento' }],
      { formato: (v) => `${Math.round(v)} ms`, pontos: MAX_DURACOES });
  } else {
    partes.grafico.hidden = true;
    partes.notaGrafico.hidden = false;
  }
}

function desenharIA(d) {
  const c = d.cerebro || {};
  limpar(partes.ia);
  let situacao;
  if (!c.ligado) situacao = pastilha('neutro', 'desligada');
  else if (c.disponivel) situacao = pastilha('ok', 'disponível');
  else situacao = pastilha('aviso', 'indisponível');
  const usado = Number(c.usado_na_hora) || 0;
  const orcamento = Number(c.orcamento_hora) || 0;
  const pct = orcamento > 0 ? Math.min(100, (usado / orcamento) * 100) : 0;
  const barra = el('progress', { classe: 'barra', atributos: { max: '100', value: String(Math.round(pct)),
    'aria-label': `Orçamento da hora: ${usado} de ${orcamento}` } });
  const contas = Object.entries(c.contas || {});
  partes.ia.append(el('dl', {}, [
    par('Ligada', c.ligado ? 'sim' : 'não'),
    par('Situação', c.motivo ? el('span', {}, [situacao, el('span', { classe: 'pequeno', texto: c.motivo })]) : situacao),
    par('Modelo', el('span', { classe: 'mono', texto: c.modelo || '—' })),
    par('Avaliado em', c.avaliado_em ? formato.data(c.avaliado_em) : 'nunca'),
    par('Perguntas liberadas', Array.isArray(c.liberadas) && c.liberadas.length ? c.liberadas.join(', ') : 'nenhuma'),
    par('Na fila', formato.numero(Number(c.fila) || 0, 0)),
    par('Uso na hora', `${usado} de ${orcamento}`),
  ]), barra);
  if (contas.length) {
    partes.ia.append(el('div', { classe: 'subtitulo', texto: 'Contas' }),
      el('dl', {}, contas.map(([k, v]) => par(k, formato.numero(Number(v), 0)))));
  }
}

function desenharErros(d) {
  limpar(partes.erros);
  const erros = Object.entries(d.erros_de_coleta || {});
  partes.erros.append(tabela(['Tipo', 'Motivo'], erros.map(([t, m]) => [el('span', { classe: 'mono', texto: t }), m]),
    { max: 20, rotulo: 'Erros de coleta', vazio: 'Nenhum erro de coleta no último ciclo.' }));
  limpar(partes.noturna);
  const n = d.noturna || {};
  const errosN = Object.entries(n.erros || {});
  partes.noturna.append(
    el('dl', {}, par('Última rodada', n.quando ? `${formato.data(n.quando)} (${formato.idade(n.quando)})` : 'ainda não rodou')),
    tabela(['Parte', 'Erro'], errosN.map(([t, m]) => [el('span', { classe: 'mono', texto: t }), m]),
      { max: 20, rotulo: 'Erros da rotina noturna', vazio: 'Sem erros na rotina noturna.' }),
  );
}

function desenhar(est) {
  const d = est.instantaneo;
  if (!d) return;
  partes.seq = d.sequencia;
  desenharGuardiao(d);
  desenharIA(d);
  desenharErros(d);
}

export default {
  id: 'sistema',
  titulo: 'Sistema',
  curto: 'Sistema',
  icone: 'servidor',

  montar(raiz, ctx) {
    const cG = cartao({ titulo: 'O Guardião', icone: 'escudo', classe: 'col-6' });
    const guardiao = el('div', {}, esqueleto(5));
    const grafico = el('canvas', { classe: 'grafico', atributos: { role: 'img', hidden: true,
      'aria-label': 'Duração dos últimos ciclos, em milissegundos' } });
    const notaGrafico = el('p', { classe: 'pequeno texto-2', texto: 'O gráfico da duração dos ciclos aparece depois de dois ciclos.' });
    cG.corpo.append(guardiao, el('div', { classe: 'subtitulo', texto: 'Duração dos últimos ciclos' }), grafico, notaGrafico);
    const cIA = cartao({ titulo: 'IA local', icone: 'cerebro', classe: 'col-6' });
    const ia = el('div', { classe: 'cartao-corpo-sem-borda' }, esqueleto(5));
    cIA.corpo.append(ia);
    const cErros = cartao({ titulo: 'Erros de coleta', icone: 'alerta', classe: 'col-6' });
    const erros = el('div', {}, esqueleto(2));
    cErros.corpo.append(erros);
    const cNot = cartao({ titulo: 'Rotina noturna', icone: 'relogio', classe: 'col-6' });
    const noturna = el('div', {}, esqueleto(2));
    cNot.corpo.append(noturna);
    const cSobre = cartao({ titulo: 'Sobre', icone: 'cadeado', classe: 'col-12' });
    cSobre.corpo.append(
      el('p', { texto: 'O painel só escuta dentro do servidor (127.0.0.1). Para abrir de fora, use um túnel SSH ou um '
        + 'proxy com HTTPS.' }),
      el('p', { texto: 'Tudo o que afrouxa a proteção pede confirmação pelo Telegram ou pelo terminal do servidor. '
        + 'Um painel invadido não desliga o Guardião.' }),
      el('p', { classe: 'pequeno texto-2', texto: ctx.estado.sessao && ctx.estado.sessao.versao
        ? `Painel versão ${ctx.estado.sessao.versao}.` : '' }),
    );
    raiz.append(
      el('div', { classe: 'cabecalho-tela' }, [el('h1', { texto: 'Sistema' }),
        el('p', { texto: 'A saúde do próprio Guardião e das peças dele.' })]),
      el('div', { classe: 'grade' }, [cG.cartao, cIA.cartao, cErros.cartao, cNot.cartao, cSobre.cartao]),
    );
    partes = { guardiao, grafico, notaGrafico, ia, erros, noturna, seq: null };
    desenhar(ctx.estado);
  },

  atualizar(ctx) {
    if (!partes) return;
    const d = ctx.estado.instantaneo;
    if (ctx.mudou.includes('instantaneo') && d && d.sequencia !== partes.seq) desenhar(ctx.estado);
  },

  desmontar() {
    if (partes) graficos.esquecer(partes.grafico);
    partes = null;
  },
};
