// A casca do painel: barra lateral (barra inferior no celular), barra superior, faixas de aviso,
// a pendência de confirmação, os avisos no canto e o diálogo de "Soltar tudo".

import { el, icone, limpar, texto, selo, botao } from './dom.js';
import * as formato from './formato.js';
import { faixaDemonstracao } from './entrada.js';

export const TEXTO_AGUARDANDO = 'Pedido guardado. Para aplicar, responda ao Guardião no Telegram com o código que ele '
  + 'acabou de mandar. Sem Telegram: rode sudo guardiao painel-confirmar no servidor.';

const TIPO_MODO = { observar: 'observar', proteger: 'proteger', contencao: 'contencao', parado: 'parado' };

/** Idade do instantâneo agora, em segundos, contando desde o último pulso. */
export function idadeAgora(estado) {
  if (!estado.idade) return null;
  return estado.idade.idade_s + (Date.now() - estado.idade.recebido_ms) / 1000;
}

/**
 * Diálogo de confirmação próprio (elemento <dialog>). Devolve uma promessa com true ou false.
 * opcoes: {titulo, paragrafos: [texto], confirmar: 'rótulo', tipo: 'perigo'|'primario'}
 */
export function confirmar(opcoes) {
  return new Promise((resolver) => {
    const dialogo = el('dialog', { classe: 'dialogo', atributos: { 'aria-labelledby': 'dialogo-titulo' } });
    let resposta = false;
    const sim = botao({ texto: opcoes.confirmar || 'Confirmar', tipo: opcoes.tipo || 'primario',
      aoClicar: () => { resposta = true; dialogo.close(); } });
    const nao = botao({ texto: 'Cancelar', tipo: 'secundario', aoClicar: () => dialogo.close() });
    dialogo.append(el('div', { classe: 'dialogo-corpo' }, [
      el('h2', { atributos: { id: 'dialogo-titulo' } }, [icone(opcoes.icone || 'alerta'), el('span', { texto: opcoes.titulo })]),
      (opcoes.paragrafos || []).map((p) => el('p', { texto: p })),
      opcoes.comando ? el('code', { classe: 'comando', texto: opcoes.comando }) : null,
      el('div', { classe: 'dialogo-botoes' }, [nao, sim]),
    ]));
    const antes = document.activeElement;
    dialogo.addEventListener('close', () => {
      dialogo.remove();
      if (antes && typeof antes.focus === 'function') antes.focus();
      resolver(resposta);
    });
    document.body.append(dialogo);
    dialogo.showModal();
    nao.focus();
  });
}

/**
 * Monta a casca em `raiz`.
 * opcoes: {telas, estado, aoIr(id), aoSair(), aoTema(), aoSoltarTudo(), aoCancelarPendencia()}
 * Devolve {conteudo, avisar, atualizar(estado), tique(estado), marcar(id)}.
 */
export function criarCasca(raiz, opcoes) {
  limpar(raiz);
  const { estado } = opcoes;

  // -- barra lateral (no celular: barra inferior com 4 telas e o botão "Mais" com as outras) ---
  const PRINCIPAIS = 4;
  const itens = new Map();
  const itensMais = new Map();
  const menu = el('ul', { classe: 'menu' });
  const painelMais = el('ul', { classe: 'menu-mais-painel', atributos: { id: 'menu-mais', hidden: true,
    'aria-label': 'Mais telas' } });
  const botaoMais = el('button', { classe: 'menu-item', atributos: { type: 'button', 'aria-expanded': 'false',
    'aria-controls': 'menu-mais' } }, [icone('mais'), el('span', { classe: 'menu-rotulo', texto: 'Mais' })]);
  function abrirMais(abrir) {
    painelMais.hidden = !abrir;
    botaoMais.setAttribute('aria-expanded', abrir ? 'true' : 'false');
  }
  botaoMais.addEventListener('click', (ev) => {
    ev.stopPropagation();
    abrirMais(painelMais.hidden);
  });
  document.addEventListener('click', (ev) => {
    if (!painelMais.hidden && !painelMais.contains(ev.target)) abrirMais(false);
  });
  document.addEventListener('keydown', (ev) => {
    if (ev.key === 'Escape' && !painelMais.hidden) {
      abrirMais(false);
      botaoMais.focus();
    }
  });
  opcoes.telas.forEach((tela, n) => {
    const criar = () => {
      const b = el('button', { classe: 'menu-item', atributos: { type: 'button' } }, [
        icone(tela.icone), el('span', { classe: 'menu-rotulo', texto: tela.curto || tela.titulo }),
      ]);
      b.addEventListener('click', () => {
        abrirMais(false);
        opcoes.aoIr(tela.id);
      });
      return b;
    };
    const item = criar();
    itens.set(tela.id, item);
    menu.append(el('li', { classe: n >= PRINCIPAIS ? 'menu-extra' : '' }, item));
    if (n >= PRINCIPAIS) {
      const extra = criar();
      itensMais.set(tela.id, extra);
      painelMais.append(el('li', {}, extra));
    }
  });
  menu.append(el('li', { classe: 'menu-li-mais' }, botaoMais));
  const lateral = el('nav', { classe: 'lateral', atributos: { 'aria-label': 'Telas do painel' } }, [
    el('div', { classe: 'marca' }, [icone('escudo'), el('span', { texto: 'Guardião' })]),
    menu,
    painelMais,
    el('div', { classe: 'lateral-rodape', texto: estado.sessao && estado.sessao.versao ? `versão ${estado.sessao.versao}` : '' }),
  ]);

  // -- barra superior -------------------------------------------------------------------
  const lugarSelo = el('span');
  const ciclo = el('span', { classe: 'ciclo', texto: 'ciclo —' });
  const ponto = el('span', { classe: 'ponto' });
  const textoLigacao = el('span', { texto: 'ligando…' });
  const ligacao = el('span', { classe: 'ligacao', atributos: { role: 'status' } }, [ponto, textoLigacao]);

  const botaoTema = el('button', { classe: 'botao botao-fantasma botao-icone', atributos: { type: 'button' } });
  function desenharBotaoTema() {
    limpar(botaoTema);
    const escuro = document.documentElement.getAttribute('data-tema') !== 'claro';
    botaoTema.append(icone(escuro ? 'sol' : 'lua'));
    const rotulo = escuro ? 'Usar o tema claro' : 'Usar o tema escuro';
    botaoTema.setAttribute('aria-label', rotulo);
    botaoTema.setAttribute('title', rotulo);
  }
  botaoTema.addEventListener('click', () => {
    opcoes.aoTema();
    desenharBotaoTema();
  });
  desenharBotaoTema();

  const botaoSair = botao({ texto: 'Sair', tipo: 'fantasma', icone: 'sair', aoClicar: opcoes.aoSair });
  const botaoSoltar = botao({ texto: 'Soltar tudo', tipo: 'perigo', icone: 'raio', aoClicar: opcoes.aoSoltarTudo });

  const pendencia = el('div', { classe: 'pendencia', atributos: { hidden: true, role: 'region',
    'aria-label': 'Pedido aguardando confirmação' } });
  const pendenciaPrazo = el('span', { classe: 'pendencia-prazo' });
  let pendenciaId = null;
  let pendenciaExpira = null;

  const faixas = el('div', { atributos: { 'aria-live': 'polite' } });
  const faixaSemLigacao = el('div', { classe: 'faixa faixa-critico', atributos: { hidden: true } }, [
    icone('alerta'), el('span', { texto: 'Sem ligação com o servidor do painel. Tentando de novo a cada segundo.' }),
  ]);
  const textoSemSinal = el('span');
  const faixaSemSinal = el('div', { classe: 'faixa faixa-aviso', atributos: { hidden: true } }, [icone('relogio'), textoSemSinal]);
  const faixaSemInstantaneo = el('div', { classe: 'faixa faixa-aviso', atributos: { hidden: true } }, [
    icone('alerta'), el('span', { texto: 'O Guardião ainda não publicou dados. Confira se ele está rodando: sudo guardiao status' }),
  ]);
  faixas.append(faixaSemLigacao, faixaSemSinal, faixaSemInstantaneo);

  const topo = el('header', { classe: 'topo' }, [
    el('div', { classe: 'topo-linha' }, [
      el('div', { classe: 'topo-estado' }, [lugarSelo, ciclo, ligacao]),
      el('div', { classe: 'topo-acoes' }, [botaoTema, botaoSair, botaoSoltar]),
    ]),
    pendencia,
  ]);

  const conteudo = el('main', { classe: 'conteudo', atributos: { id: 'conteudo', tabindex: '-1' } });
  const principal = el('div', { classe: 'principal' }, [
    estado.sessao && estado.sessao.demonstracao ? faixaDemonstracao() : null,
    topo,
    faixas,
    conteudo,
  ]);
  const avisos = el('div', { classe: 'avisos', atributos: { 'aria-live': 'polite', role: 'status' } });
  raiz.append(el('div', { classe: 'casca' }, [lateral, principal, avisos]));

  // -- avisos no canto ------------------------------------------------------------------
  /** Os avisos começam logo abaixo da barra superior (e da pendência), nunca por cima dos botões dela. */
  function posicionarAvisos() {
    const fim = Math.max(12, Math.round(topo.getBoundingClientRect().bottom) + 8);
    avisos.style.setProperty('--avisos-topo', `${fim}px`);
  }
  window.addEventListener('resize', posicionarAvisos);
  window.addEventListener('scroll', posicionarAvisos, { passive: true });

  function avisar(tipo, titulo, corpo, ms = 8000) {
    posicionarAvisos();
    const fechar = botao({ texto: 'Fechar aviso', tipo: 'fantasma', icone: 'fechar', soIcone: true });
    const caixa = el('div', { classe: `aviso aviso-${['ok', 'aviso', 'critico'].includes(tipo) ? tipo : 'acento'}` }, [
      el('div', { classe: 'aviso-corpo' }, [
        el('div', { classe: 'aviso-titulo', texto: titulo }),
        corpo ? el('div', { classe: 'aviso-texto', texto: corpo }) : null,
      ]),
      fechar,
    ]);
    const tirar = () => caixa.remove();
    fechar.addEventListener('click', tirar);
    avisos.prepend(caixa);
    while (avisos.childElementCount > 4) avisos.lastElementChild.remove();
    setTimeout(tirar, ms);
  }

  // -- atualização ----------------------------------------------------------------------
  let modoAtual = null;
  const MUDANCAS_VISIVEIS = 2;
  /** As 2 primeiras linhas e, se houver mais, o botão "ver tudo (N)" que abre o painel com todas. */
  function listaMudancas(mudancas) {
    const curta = el('ul', { classe: 'pendencia-mudancas' },
      mudancas.slice(0, MUDANCAS_VISIVEIS).map((m) => el('li', { classe: 'mono', texto: m })));
    if (mudancas.length <= MUDANCAS_VISIVEIS) return curta;
    const painel = el('ul', { classe: 'pendencia-tudo', atributos: { id: 'pendencia-tudo', hidden: true,
      'aria-label': 'Tudo o que muda' } }, mudancas.map((m) => el('li', { classe: 'mono', texto: m })));
    const ver = el('button', { classe: 'botao botao-fantasma botao-pequeno pendencia-ver', texto: `ver tudo (${mudancas.length})`,
      atributos: { type: 'button', 'aria-expanded': 'false', 'aria-controls': 'pendencia-tudo' } });
    ver.addEventListener('click', () => {
      const abrir = painel.hidden;
      painel.hidden = !abrir;
      curta.hidden = abrir;
      ver.setAttribute('aria-expanded', abrir ? 'true' : 'false');
      texto(ver, abrir ? 'ver menos' : `ver tudo (${mudancas.length})`);
    });
    return el('div', {}, [curta, painel, ver]);
  }

  function desenharPendencia(d) {
    const p = d && Array.isArray(d.pendencias) && d.pendencias.length ? d.pendencias[0] : null;
    if (!p) {
      pendencia.hidden = true;
      pendenciaId = null;
      return;
    }
    if (p.id_pedido === pendenciaId) return;
    pendenciaId = p.id_pedido;
    limpar(pendencia);
    const titulo = (estado.catalogo && estado.catalogo.comandos && estado.catalogo.comandos[p.tipo]
      && estado.catalogo.comandos[p.tipo].titulo) || p.tipo;
    pendencia.append(
      icone('cadeado'),
      el('div', { classe: 'pendencia-texto' }, [
        el('strong', { texto: `Aguardando confirmação: ${titulo}` }),
        listaMudancas(Array.isArray(p.mudancas) ? p.mudancas.map(String) : []),
        el('span', { classe: 'pequeno texto-2', texto: 'Confirme pelo Telegram ou rode no servidor: sudo guardiao painel-confirmar' }),
      ]),
      el('span', { classe: 'pequeno texto-2' }, ['vence ', pendenciaPrazo]),
      botao({ texto: 'Cancelar pedido', tipo: 'secundario', aoClicar: opcoes.aoCancelarPendencia }),
    );
    pendenciaExpira = p.expira_em;
    pendencia.hidden = false;
  }

  function atualizar(est) {
    const d = est.instantaneo;
    if (d && d.guardiao) {
      const modo = d.guardiao.parado ? 'parado' : d.guardiao.modo;
      if (modo !== modoAtual) {
        modoAtual = modo;
        limpar(lugarSelo);
        lugarSelo.append(selo(TIPO_MODO[modo] || 'neutro', formato.NOME_MODO[modo] || String(modo).toUpperCase()));
      }
    }
    desenharPendencia(d);
    faixaSemInstantaneo.hidden = !(est.instantaneoAusente && est.ligado);
    tique(est);
  }

  function tique(est) {
    ponto.classList.toggle('ligado', !!est.ligado);
    texto(textoLigacao, est.ligado ? 'ao vivo' : 'sem ligação');
    faixaSemLigacao.hidden = !!est.ligado;
    const idade = idadeAgora(est);
    if (idade === null) {
      texto(ciclo, 'ciclo —');
      faixaSemSinal.hidden = true;
    } else {
      texto(ciclo, `ciclo há ${Math.max(0, Math.floor(idade))} s`);
      faixaSemSinal.hidden = !(idade > 30);
      if (idade > 30) {
        texto(textoSemSinal, `Sem sinal do Guardião há ${formato.duracao(idade)}. O vigia pode estar parado ou travado.`);
      }
    }
    if (!pendencia.hidden) texto(pendenciaPrazo, formato.regressiva(pendenciaExpira));
    posicionarAvisos();
  }

  function marcar(id) {
    for (const mapa of [itens, itensMais]) {
      for (const [chave, item] of mapa) {
        if (chave === id) item.setAttribute('aria-current', 'page');
        else item.removeAttribute('aria-current');
      }
    }
    if (itensMais.has(id)) botaoMais.setAttribute('aria-current', 'page');
    else botaoMais.removeAttribute('aria-current');
  }

  return { conteudo, avisar, atualizar, tique, marcar, desenharBotaoTema };
}
