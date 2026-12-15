// Construção da tela sem HTML em texto. Todo texto entra por textContent.
// Regras (docs/painel.md, seção 2): nada de innerHTML e parentes; href e src só com valor fixo;
// atributos de evento (on...) nunca; texto do invasor sempre na caixaDoInvasor.

const SVG = 'http://www.w3.org/2000/svg';

// Ícones: o nome vem desta lista fixa; o href é um valor literal do código, nunca montado com dado.
const ICONES = {
  escudo: '#i-escudo', pulso: '#i-pulso', lista: '#i-lista', raio: '#i-raio', checagem: '#i-checagem',
  camadas: '#i-camadas', engrenagem: '#i-engrenagem', servidor: '#i-servidor', conversa: '#i-conversa',
  enviar: '#i-enviar', fechar: '#i-fechar', sol: '#i-sol', lua: '#i-lua', cadeado: '#i-cadeado',
  alerta: '#i-alerta', relogio: '#i-relogio', rede: '#i-rede', disco: '#i-disco', processador: '#i-processador',
  memoria: '#i-memoria', porta: '#i-porta', chave: '#i-chave', usuario: '#i-usuario', docker: '#i-docker',
  banco: '#i-banco', certificado: '#i-certificado', pacote: '#i-pacote', ferramenta: '#i-ferramenta',
  cerebro: '#i-cerebro', sair: '#i-sair', arquivo: '#i-arquivo', olho: '#i-olho', mais: '#i-mais',
};

// Atributos que nunca passam por el(): eventos, links, estilo embutido.
const PROIBIDOS = /^(on|href$|src$|srcdoc$|style$|formaction$|action$|xlink)/i;

/**
 * Cria um elemento.
 * opcoes: {classe, texto, atributos: {nome: valor}, ao: {click: fn}}
 * filhos: nó, texto ou lista deles (null e false são ignorados).
 */
export function el(tag, opcoes = {}, filhos = []) {
  const no = document.createElement(tag);
  if (opcoes.classe) no.className = opcoes.classe;
  if (opcoes.texto !== undefined && opcoes.texto !== null) no.textContent = String(opcoes.texto);
  if (opcoes.atributos) {
    for (const [nome, valor] of Object.entries(opcoes.atributos)) {
      if (PROIBIDOS.test(nome)) throw new Error('atributo proibido em el()');
      if (valor === false || valor === null || valor === undefined) continue;
      no.setAttribute(nome, valor === true ? '' : String(valor));
    }
  }
  if (opcoes.ao) {
    for (const [evento, funcao] of Object.entries(opcoes.ao)) no.addEventListener(evento, funcao);
  }
  anexar(no, filhos);
  return no;
}

/** Põe filhos num nó: nós, textos (como texto) ou listas. */
export function anexar(no, filhos) {
  const lista = Array.isArray(filhos) ? filhos : [filhos];
  for (const f of lista) {
    if (f === null || f === undefined || f === false) continue;
    if (Array.isArray(f)) anexar(no, f);
    else if (f instanceof Node) no.append(f);
    else no.append(document.createTextNode(String(f)));
  }
  return no;
}

/** Ícone SVG do index.html. Nome fora da lista vira o ícone de alerta. */
export function icone(nome, classe = '') {
  const svg = document.createElementNS(SVG, 'svg');
  svg.setAttribute('class', classe ? `icone ${classe}` : 'icone');
  svg.setAttribute('aria-hidden', 'true');
  svg.setAttribute('focusable', 'false');
  const uso = document.createElementNS(SVG, 'use');
  uso.setAttribute('href', Object.hasOwn(ICONES, nome) ? ICONES[nome] : ICONES.alerta);
  svg.append(uso);
  return svg;
}

export function limpar(no) {
  while (no.firstChild) no.removeChild(no.firstChild);
  return no;
}

/** Troca o texto de um nó só se mudou (evita trabalho e anúncios repetidos). */
export function texto(no, valor) {
  const t = String(valor);
  if (no.textContent !== t) no.textContent = t;
}

// Classes de estado conhecidas. Valor do servidor fora da lista vira "neutro".
const TIPOS = new Set(['ok', 'aviso', 'grave', 'critico', 'neutro', 'acento', 'info', 'baixa', 'media', 'alta',
  'critica', 'observar', 'proteger', 'contencao', 'parado']);

function tipoSeguro(tipo) {
  return TIPOS.has(tipo) ? tipo : 'neutro';
}

/** Selo: texto curto em caixa alta com cor de estado (modo, gravidade). */
export function selo(tipo, valor) {
  return el('span', { classe: `selo selo-${tipoSeguro(tipo)}`, texto: valor });
}

/** Pastilha: rótulo pequeno e arredondado (ativa, ausente, de fora, local...). */
export function pastilha(tipo, valor, opcoes = {}) {
  const p = el('span', { classe: `pastilha pastilha-${tipoSeguro(tipo)}` });
  if (opcoes.icone) p.append(icone(opcoes.icone));
  p.append(document.createTextNode(String(valor)));
  return p;
}

/**
 * Caixa do invasor: texto que veio de fora (linha de comando, usuário tentado, nome de arquivo).
 * Monoespaçado, borda tracejada, rótulo "texto do invasor", cortado em 3 linhas com "ver tudo".
 * Nunca vira link nem código. opcoes.compacta: versão menor para tabelas; opcoes.rotulo: outro rótulo.
 */
export function caixaDoInvasor(valor, opcoes = {}) {
  const t = valor === null || valor === undefined ? '' : String(valor);
  const caixa = el('div', { classe: opcoes.compacta ? 'caixa-invasor compacta' : 'caixa-invasor' });
  caixa.append(el('span', { classe: 'caixa-invasor-rotulo', texto: opcoes.rotulo || 'texto do invasor' }));
  const corpo = el('div', { classe: 'caixa-invasor-texto cortado', texto: t || 'sem texto' });
  caixa.append(corpo);
  const longo = t.length > (opcoes.compacta ? 40 : 120) || t.includes('\n');
  if (longo) {
    const botao = el('button', {
      classe: 'botao-link', texto: 'ver tudo', atributos: { type: 'button', 'aria-expanded': 'false' },
    });
    botao.addEventListener('click', (ev) => {
      ev.stopPropagation();
      const aberto = corpo.classList.toggle('cortado') === false;
      botao.textContent = aberto ? 'ver menos' : 'ver tudo';
      botao.setAttribute('aria-expanded', aberto ? 'true' : 'false');
    });
    caixa.append(botao);
  }
  return caixa;
}

export const LEGENDA_DE_FORA = 'Texto tracejado vem do próprio programa e pode ter sido escolhido por um invasor.';

/**
 * Texto de fora em linha, para tabelas de fatos: monoespaçado com sublinhado tracejado discreto, sem rótulo.
 * Continua sendo só texto (textContent). Quem usa põe a legenda LEGENDA_DE_FORA abaixo da tabela.
 */
export function deFora(valor) {
  const t = valor === null || valor === undefined ? '' : (Array.isArray(valor) ? valor.join(' ') : String(valor));
  if (!t) return el('span', { classe: 'texto-2', texto: '—' });
  return el('span', { classe: 'de-fora', texto: t, atributos: { title: t } });
}

/** Legenda pequena para tabelas com texto de fora em linha. */
export function legendaDeFora() {
  return el('p', { classe: 'legenda-de-fora', texto: LEGENDA_DE_FORA });
}

/** Texto escondido da vista, lido por leitor de tela. */
export function soParaLeitor(valor) {
  return el('span', { classe: 'so-leitor', texto: valor });
}

/** Botão. tipo: primario, secundario, perigo, fantasma. Com só ícone, rotulo vira aria-label. */
export function botao({ texto: rotulo, tipo = 'secundario', icone: nomeIcone, aoClicar, soIcone = false, classe = '' }) {
  const b = el('button', {
    classe: `botao botao-${tipo}${soIcone ? ' botao-icone' : ''}${classe ? ` ${classe}` : ''}`,
    atributos: { type: 'button', 'aria-label': soIcone ? rotulo : null, title: soIcone ? rotulo : null },
  });
  if (nomeIcone) b.append(icone(nomeIcone));
  if (!soIcone) b.append(el('span', { texto: rotulo }));
  if (aoClicar) b.addEventListener('click', aoClicar);
  return b;
}

/** Cartão com título opcional, ícone e conteúdo. Devolve {cartao, corpo, cabecalho}. */
export function cartao({ titulo, icone: nomeIcone, classe = '', extra = null }) {
  const cab = titulo ? el('header', { classe: 'cartao-cabecalho' }, [
    el('h2', { classe: 'cartao-titulo' }, [nomeIcone ? icone(nomeIcone) : null, el('span', { texto: titulo })]),
    extra,
  ]) : null;
  const corpo = el('div', { classe: 'cartao-corpo' });
  const c = el('section', { classe: `cartao ${classe}` }, [cab, corpo]);
  return { cartao: c, corpo, cabecalho: cab };
}

/**
 * Tabela compacta.
 * colunas: lista de títulos. linhas: lista de listas de células (texto ou nó).
 * opcoes: {hostis: [índices de colunas com texto do invasor], hostisEmCaixa: true (caixa grande com rótulo; o
 *          padrão é o texto em linha tracejado, com legenda abaixo), max: 8, vazio: 'texto',
 *          detalhe: (i) => nó ou null (linha que expande), numericas: [índices], rotulo: 'legenda'}
 * Para a tabela redesenhada não perder o que o dono abriu: opcoes.memoria = {} guardado por quem chama,
 * e opcoes.chave(i) = identificador estável da linha i.
 */
export function tabela(colunas, linhas, opcoes = {}) {
  const max = opcoes.max ?? 8;
  const hostis = new Set(opcoes.hostis || []);
  const numericas = new Set(opcoes.numericas || []);
  const caixa = el('div', { classe: 'tabela-caixa' });
  if (!linhas.length) {
    caixa.append(el('p', { classe: 'vazio', texto: opcoes.vazio || 'Nada para mostrar.' }));
    return caixa;
  }
  const rolagem = el('div', { classe: 'tabela-rolagem', atributos: { tabindex: '0', role: 'region',
    'aria-label': opcoes.rotulo || 'Tabela' } });
  const tab = el('table', { classe: opcoes.classe ? `tabela ${opcoes.classe}` : 'tabela' });
  let temDeFora = false;
  const temDetalhe = typeof opcoes.detalhe === 'function';
  const cab = el('tr', {}, [temDetalhe ? el('th', {}, soParaLeitor('Detalhes')) : null,
    colunas.map((c, i) => el('th', { classe: numericas.has(i) ? 'num' : '', texto: c, atributos: { scope: 'col' } }))]);
  tab.append(el('thead', {}, cab));
  const corpo = el('tbody');
  const memoria = opcoes.memoria || {};
  if (!(memoria.abertos instanceof Set)) memoria.abertos = new Set();
  const chave = typeof opcoes.chave === 'function' ? opcoes.chave : (i) => String(i);
  let mostrando = memoria.todos ? linhas.length : Math.min(max, linhas.length);

  function desenhar() {
    limpar(corpo);
    linhas.slice(0, mostrando).forEach((linha, i) => {
      const tr = el('tr');
      let botaoDetalhe = null;
      if (temDetalhe) {
        botaoDetalhe = el('button', { classe: 'botao-expandir', texto: '▸',
          atributos: { type: 'button', 'aria-expanded': 'false', 'aria-label': 'Ver detalhes da linha' } });
        tr.append(el('td', { classe: 'td-expandir' }, botaoDetalhe));
      }
      linha.forEach((celula, j) => {
        const td = el('td', { classe: numericas.has(j) ? 'num' : '' });
        if (celula instanceof Node) {
          td.append(celula);
          if (celula.classList && celula.classList.contains('de-fora')) {
            temDeFora = true;
            td.classList.add('td-de-fora');
          }
          if (celula.classList && celula.classList.contains('caixa-invasor')) td.classList.add('td-caixa');
        } else if (hostis.has(j) && opcoes.hostisEmCaixa) {
          td.append(caixaDoInvasor(celula, { compacta: true }));
          td.classList.add('td-caixa');
        } else if (hostis.has(j)) {
          td.append(deFora(celula));
          td.classList.add('td-de-fora');
          temDeFora = true;
        } else {
          const t = celula === null || celula === undefined ? '—' : String(celula);
          td.textContent = t;
          if (t.length > 22) td.classList.add('longa');
        }
        tr.append(td);
      });
      corpo.append(tr);
      if (botaoDetalhe) {
        let linhaExtra = null;
        const abrir = () => {
          const conteudo = opcoes.detalhe(i) || el('p', { classe: 'vazio', texto: 'Sem detalhes.' });
          linhaExtra = el('tr', { classe: 'linha-detalhe' },
            el('td', { atributos: { colspan: String(colunas.length + 1) } }, conteudo));
          tr.after(linhaExtra);
          botaoDetalhe.textContent = '▾';
          botaoDetalhe.setAttribute('aria-expanded', 'true');
          memoria.abertos.add(chave(i));
        };
        botaoDetalhe.addEventListener('click', () => {
          if (!linhaExtra) {
            abrir();
            return;
          }
          linhaExtra.remove();
          linhaExtra = null;
          botaoDetalhe.textContent = '▸';
          botaoDetalhe.setAttribute('aria-expanded', 'false');
          memoria.abertos.delete(chave(i));
        });
        if (memoria.abertos.has(chave(i))) abrir();
      }
    });
  }
  desenhar();
  tab.append(corpo);
  rolagem.append(tab);
  caixa.append(rolagem);
  const legenda = legendaDeFora();
  legenda.hidden = !temDeFora;
  caixa.append(legenda);
  if (linhas.length > max) {
    const mais = el('button', { classe: 'botao-link ver-todos', atributos: { type: 'button' } });
    const rotular = () => {
      mais.textContent = mostrando < linhas.length ? `ver todos (${linhas.length})` : 'ver menos';
    };
    rotular();
    mais.addEventListener('click', () => {
      mostrando = mostrando < linhas.length ? linhas.length : max;
      memoria.todos = mostrando > max;
      desenhar();
      rotular();
      legenda.hidden = !temDeFora;
    });
    caixa.insertBefore(mais, legenda);
  }
  return caixa;
}

/** Linha "rótulo: valor" para listas de definição. */
export function par(rotulo, valor) {
  return el('div', { classe: 'par' }, [
    el('dt', { texto: rotulo }),
    el('dd', {}, valor instanceof Node ? valor : String(valor ?? '—')),
  ]);
}

/** Esqueleto de carregamento: n barras cinzas. */
export function esqueleto(n = 3) {
  return el('div', { classe: 'esqueleto', atributos: { 'aria-hidden': 'true' } },
    Array.from({ length: n }, () => el('div', { classe: 'esqueleto-barra' })));
}
