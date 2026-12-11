// Checklist: o resumo num anel, as verificações por categoria (recolhíveis) e, em cada uma,
// o motivo, os passos de correção e o aviso do catálogo. O Guardião não corrige nada sozinho.

import { el, anexar, limpar, texto, pastilha, selo, cartao, botao, esqueleto } from '../dom.js';
import * as formato from '../formato.js';
import * as graficos from '../graficos.js';
import { pedirComConfirmacao } from '../pedidos.js';

const VEREDITOS = {
  falhou: ['critico', 'falhou'],
  erro: ['aviso', 'erro'],
  passou: ['ok', 'passou'],
  nao_se_aplica: ['neutro', 'não se aplica'],
};
const ORDEM = ['falhou', 'erro', 'passou', 'nao_se_aplica'];

let partes = null;

function desenharResumo(ck) {
  const r = ck.resumo || {};
  const total = ORDEM.reduce((s, v) => s + (Number(r[v]) || 0), 0);
  graficos.anel(partes.anel, ORDEM.map((v) => ({ valor: Number(r[v]) || 0, cor: VEREDITOS[v][0] })),
    { centro: total ? `${Number(r.passou) || 0}/${total}` : '—' });
  partes.anel.setAttribute('aria-label', `Checklist: ${ORDEM.map((v) => `${Number(r[v]) || 0} ${VEREDITOS[v][1]}`).join(', ')}`);
  limpar(partes.legenda);
  anexar(partes.legenda, ORDEM.map((v) => el('div', { classe: 'legenda-linha' }, [
    pastilha(VEREDITOS[v][0], VEREDITOS[v][1]), el('span', { classe: 'mono', texto: String(Number(r[v]) || 0) }),
  ])));
  texto(partes.quando, ck.quando ? `Última rodada: ${formato.data(ck.quando)} (${formato.idade(ck.quando)})`
    : 'O checklist ainda não rodou.');
}

function detalheVerificacao(r, v) {
  const corpo = el('div', { classe: 'verificacao-detalhe' });
  corpo.append(el('p', { texto: (v && v.motivo) || 'Sem explicação no catálogo.' }));
  if (r.detalhe) corpo.append(el('p', { classe: 'pequeno texto-2', texto: r.detalhe }));
  const passos = v && Array.isArray(v.passos) ? v.passos : [];
  if (passos.length) {
    corpo.append(el('div', { classe: 'subtitulo', texto: 'Como corrigir' }),
      el('ol', { classe: 'passos' }, passos.map((p) => el('li', {}, el('code', { classe: 'comando', texto: p })))));
  }
  if (v && v.aviso) {
    corpo.append(el('div', { classe: 'faixa faixa-aviso', atributos: { role: 'note' } }, el('span', { texto: v.aviso })));
  }
  corpo.append(el('p', { classe: 'pequeno texto-2', texto: 'O Guardião não corrige nada sozinho: siga os passos com cuidado.' }));
  return corpo;
}

function desenharLista(ck, cat) {
  limpar(partes.lista);
  const resultados = Array.isArray(ck.resultados) ? ck.resultados : [];
  if (!resultados.length) {
    partes.lista.append(el('p', { classe: 'vazio', texto: 'Nenhuma verificação ainda. Peça para rodar o checklist.' }));
    return;
  }
  const soFalhas = partes.soFalhas.checked;
  const grupos = new Map();
  for (const r of resultados) {
    const v = cat && cat.verificacoes ? cat.verificacoes[r.id] : null;
    const categoria = (v && v.categoria) || String(r.id).split('-')[0];
    if (!grupos.has(categoria)) grupos.set(categoria, []);
    grupos.get(categoria).push({ r, v });
  }
  let algum = false;
  for (const [categoria, itens] of grupos) {
    const falhas = itens.filter((i) => i.r.veredito === 'falhou').length;
    const visiveis = soFalhas ? itens.filter((i) => i.r.veredito === 'falhou') : itens;
    if (!visiveis.length) continue;
    algum = true;
    const tituloCat = (cat && cat.categorias && cat.categorias[categoria]) || categoria;
    const grupo = el('details', { classe: 'grupo-checklist', atributos: { open: !partes.fechados.has(categoria) } });
    grupo.addEventListener('toggle', () => {
      if (grupo.open) partes.fechados.delete(categoria);
      else partes.fechados.add(categoria);
    });
    grupo.append(el('summary', { classe: 'grupo-titulo' }, [
      el('span', { texto: tituloCat }),
      falhas ? pastilha('critico', formato.plural(falhas, 'falha', 'falhas')) : pastilha('ok', 'sem falhas'),
      el('span', { classe: 'cartao-meta', texto: formato.plural(itens.length, 'verificação', 'verificações') }),
    ]));
    const ul = el('ul', { classe: 'lista-verificacoes' });
    for (const { r, v } of visiveis) {
      const [tipo, rotulo] = VEREDITOS[r.veredito] || ['neutro', r.veredito];
      const item = el('details', { classe: `verificacao borda-${tipo}`, atributos: { open: partes.abertos.has(r.id) } });
      item.addEventListener('toggle', () => {
        if (item.open) partes.abertos.add(r.id);
        else partes.abertos.delete(r.id);
      });
      item.append(
        el('summary', { classe: 'verificacao-resumo' }, [
          el('span', { classe: 'verificacao-selos' }, [pastilha(tipo, rotulo),
            selo(r.gravidade, formato.NOME_GRAVIDADE[r.gravidade] || r.gravidade)]),
          el('span', { classe: 'item-corpo' }, [
            el('span', { classe: 'item-titulo', texto: `${r.id} · ${(v && v.titulo) || r.esperado || ''}` }),
            el('span', { classe: 'item-detalhe' }, [el('strong', { texto: 'Encontrado: ' }), r.encontrado || '—']),
            el('span', { classe: 'item-detalhe' }, [el('strong', { texto: 'Esperado: ' }), r.esperado || '—']),
          ]),
        ]),
        detalheVerificacao(r, v),
      );
      ul.append(el('li', {}, item));
    }
    grupo.append(ul);
    partes.lista.append(grupo);
  }
  if (!algum) {
    partes.lista.append(el('p', { classe: 'vazio', texto: soFalhas ? 'Nenhuma verificação falhou.' : 'Nada para mostrar.' }));
  }
}

function desenhar(est, forcar = false) {
  const d = est.instantaneo;
  if (!d) return;
  partes.seq = d.sequencia;
  const ck = d.checklist || {};
  const marca = `${ck.quando}|${JSON.stringify(ck.resumo || {})}`;
  if (!forcar && marca === partes.marca) {
    texto(partes.quando, ck.quando ? `Última rodada: ${formato.data(ck.quando)} (${formato.idade(ck.quando)})`
      : 'O checklist ainda não rodou.');
    return;
  }
  partes.marca = marca;
  desenharResumo(ck);
  desenharLista(ck, est.catalogo);
}

export default {
  id: 'checklist',
  titulo: 'Checklist',
  curto: 'Checklist',
  icone: 'checagem',

  montar(raiz, ctx) {
    const anel = el('canvas', { classe: 'grafico grafico-anel', atributos: { role: 'img', 'aria-label': 'Resumo do checklist' } });
    const legenda = el('div', { classe: 'legenda-checklist' });
    const quando = el('p', { classe: 'pequeno texto-2' });
    const rodar = botao({ texto: 'Rodar o checklist agora', tipo: 'primario', icone: 'checagem',
      aoClicar: () => pedirComConfirmacao(partes.ctx, 'rodar_checklist', {}, { titulo: 'Rodar o checklist agora?',
        icone: 'checagem', confirmar: 'Rodar', frase: 'O Guardião confere o servidor de novo. Leva alguns minutos; '
          + 'o resultado aparece aqui quando ficar pronto.' }) });
    const cResumo = cartao({ titulo: 'Resumo', icone: 'checagem', classe: 'col-4' });
    cResumo.corpo.append(el('div', { classe: 'resumo-checklist' }, [anel, legenda]), quando, rodar);
    const soFalhas = el('input', { atributos: { type: 'checkbox', checked: true, id: 'so-falhas' } });
    const lista = el('div', { classe: 'grupos-checklist' }, esqueleto(5));
    const cLista = cartao({ titulo: 'Verificações', icone: 'lista', classe: 'col-8',
      extra: el('label', { classe: 'interruptor', atributos: { for: 'so-falhas' } }, [soFalhas, el('span', { texto: 'Só o que falhou' })]) });
    cLista.corpo.append(lista);
    raiz.append(
      el('div', { classe: 'cabecalho-tela' }, [el('h1', { texto: 'Checklist' }),
        el('p', { texto: 'As verificações de segurança do servidor, com o passo a passo para corrigir.' })]),
      el('div', { classe: 'grade' }, [cResumo.cartao, cLista.cartao]),
    );
    partes = { ctx, anel, legenda, quando, lista, soFalhas, abertos: new Set(), fechados: new Set(), seq: null, marca: null };
    soFalhas.addEventListener('change', () => desenhar(partes.ctx.estado, true));
    desenhar(ctx.estado, true);
  },

  atualizar(ctx) {
    if (!partes) return;
    partes.ctx = ctx;
    const d = ctx.estado.instantaneo;
    if (ctx.mudou.includes('catalogo')) desenhar(ctx.estado, true);
    else if (ctx.mudou.includes('instantaneo') && d && d.sequencia !== partes.seq) desenhar(ctx.estado);
  },

  desmontar() {
    if (partes) graficos.esquecer(partes.anel);
    partes = null;
  },
};
