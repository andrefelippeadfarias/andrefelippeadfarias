// Linha de base: o que é normal neste servidor, as diferenças para o estado de agora,
// e os pedidos para criar uma proposta e para aprová-la (a aprovação pede confirmação).

import { el, anexar, limpar, texto, pastilha, cartao, tabela, botao, esqueleto, par } from '../dom.js';
import * as formato from '../formato.js';
import { pedirComConfirmacao } from '../pedidos.js';

let partes = null;

function nomeDoTipo(cat, tipo) {
  const f = cat && cat.fatos && cat.fatos[tipo];
  const curto = f && typeof f.descricao === 'string' ? f.descricao.split(/[.(;]/)[0].trim() : '';
  return curto || tipo;
}

function desenhar(est) {
  const d = est.instantaneo;
  if (!d) return;
  partes.seq = d.sequencia;
  const cat = est.catalogo;
  const b = d.base || {};
  const lb = (d.guardiao && d.guardiao.linha_de_base) || {};
  const aprovada = b.aprovada_em || lb.aprovada_em;

  limpar(partes.situacao);
  partes.situacao.append(el('dl', {}, [
    par('Situação', aprovada ? el('span', {}, [pastilha('ok', 'aprovada'), el('span', { texto: `em ${formato.data(aprovada)}` })])
      : pastilha('aviso', 'ainda não aprovada')),
    par('Proposta', lb.ha_proposta ? pastilha('acento', 'há uma proposta à espera de aprovação') : pastilha('neutro', 'nenhuma')),
  ]));

  const contagem = Object.entries(b.contagem || {});
  limpar(partes.contagem);
  partes.contagem.append(tabela(['Tipo', 'Código', 'Itens na base'],
    contagem.map(([tipo, n]) => [nomeDoTipo(cat, tipo), el('span', { classe: 'mono', texto: tipo }), formato.numero(Number(n), 0)]),
    { max: 30, numericas: [2], rotulo: 'Itens na linha de base por tipo', vazio: 'A linha de base ainda está vazia.' }));

  limpar(partes.diferencas);
  const dif = b.diferencas;
  if (dif === null || dif === undefined) {
    partes.diferencas.append(el('p', { classe: 'vazio', texto: 'Sem base aprovada para comparar.' }));
  } else {
    const por = Object.entries(dif.por_tipo || {});
    anexar(partes.diferencas, [
      el('p', {}, Number(dif.total) ? pastilha('aviso', formato.plural(Number(dif.total), 'diferença', 'diferenças'))
        : pastilha('ok', 'Nenhuma diferença: o servidor está como na base.')),
      por.length ? tabela(['Tipo', 'Código', 'Diferenças'], por.map(([tipo, n]) => [nomeDoTipo(cat, tipo),
        el('span', { classe: 'mono', texto: tipo }), formato.numero(Number(n), 0)]),
      { max: 30, numericas: [2], rotulo: 'Diferenças por tipo' }) : null,
    ]);
  }
  partes.aprovar.disabled = !lb.ha_proposta;
  texto(partes.notaAprovar, lb.ha_proposta ? 'Há uma proposta pronta para aprovar.'
    : 'Para aprovar, crie antes uma proposta.');
}

export default {
  id: 'base',
  titulo: 'Linha de base',
  curto: 'Base',
  icone: 'camadas',

  montar(raiz, ctx) {
    const cSit = cartao({ titulo: 'O que é a linha de base', icone: 'camadas', classe: 'col-6' });
    const situacao = el('div', {}, esqueleto(2));
    const propor = botao({ texto: 'Criar uma proposta com o estado de agora', tipo: 'secundario',
      aoClicar: () => pedirComConfirmacao(partes.ctx, 'propor_base', {}, { titulo: 'Criar uma proposta?', icone: 'camadas',
        confirmar: 'Criar a proposta', frase: 'O Guardião anota tudo o que roda agora no servidor (portas, contas, '
          + 'chaves, agendamentos, contêineres) numa proposta. Nada é aprovado ainda.' }) });
    const aprovar = botao({ texto: 'Pedir a aprovação da proposta', tipo: 'primario',
      aoClicar: () => pedirComConfirmacao(partes.ctx, 'aprovar_base', {}, { titulo: 'Aprovar a proposta?', icone: 'camadas',
        confirmar: 'Pedir a aprovação', frase: 'A proposta passa a ser o normal deste servidor. Só aprove se você '
          + 'reconhece tudo o que está rodando no servidor.' }) });
    aprovar.disabled = true;
    const notaAprovar = el('p', { classe: 'pequeno texto-2' });
    cSit.corpo.append(
      el('p', { texto: 'A linha de base é a foto do que é normal neste servidor: portas abertas, contas, chaves de '
        + 'acesso, agendamentos e contêineres. O Guardião compara o servidor com ela e avisa o que aparecer de novo.' }),
      situacao,
      el('div', { classe: 'faixa faixa-aviso', atributos: { role: 'note' } },
        el('span', { texto: 'Só aprove se você reconhece tudo o que está rodando no servidor.' })),
      el('div', { classe: 'item-botoes' }, [propor, aprovar]),
      notaAprovar,
    );
    const cCont = cartao({ titulo: 'O que está na base', icone: 'lista', classe: 'col-6' });
    const contagem = el('div', {}, esqueleto(3));
    cCont.corpo.append(contagem);
    const cDif = cartao({ titulo: 'Diferenças para agora', icone: 'olho', classe: 'col-12' });
    const diferencas = el('div', { classe: 'cartao-corpo-sem-borda' }, esqueleto(2));
    cDif.corpo.append(diferencas);
    raiz.append(
      el('div', { classe: 'cabecalho-tela' }, [el('h1', { texto: 'Linha de base' }),
        el('p', { texto: 'O que é normal neste servidor e o que mudou desde então.' })]),
      el('div', { classe: 'grade' }, [cSit.cartao, cCont.cartao, cDif.cartao]),
    );
    partes = { ctx, situacao, contagem, diferencas, aprovar, notaAprovar, seq: null };
    desenhar(ctx.estado);
  },

  atualizar(ctx) {
    if (!partes) return;
    partes.ctx = ctx;
    const d = ctx.estado.instantaneo;
    if ((ctx.mudou.includes('instantaneo') && d && d.sequencia !== partes.seq) || ctx.mudou.includes('catalogo')) {
      desenhar(ctx.estado);
    }
  },

  desmontar() {
    partes = null;
  },
};
