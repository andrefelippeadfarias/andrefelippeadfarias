// Configurações: formulários a partir de catalogo.formulario.secoes, com os valores de instantaneo.config.
// As mudanças ficam só nesta aba até o dono pedir a aplicação. Conferir não grava nada; aplicar deixa
// um pedido que o vigia só aplica depois da confirmação pelo Telegram ou pelo terminal.

import { el, anexar, limpar, texto, pastilha, cartao, tabela, botao, esqueleto } from '../dom.js';
import { post } from '../api.js';
import { TEXTO_AGUARDANDO } from '../casca.js';

let partes = null;
let contador = 0;

function copia(v) {
  return v === undefined ? undefined : JSON.parse(JSON.stringify(v));
}

function igual(a, b) {
  return JSON.stringify(a) === JSON.stringify(b);
}

function valorEm(config, caminho) {
  let atual = config;
  for (const parte of caminho.split('.')) {
    if (!atual || typeof atual !== 'object' || !Object.hasOwn(atual, parte)) return undefined;
    atual = atual[parte];
  }
  return atual;
}

function valorLegivel(v) {
  if (v === null || v === undefined) return '(vazio)';
  if (typeof v === 'boolean') return v ? 'ligado' : 'desligado';
  if (Array.isArray(v)) return v.length ? v.map((x) => (typeof x === 'object' ? JSON.stringify(x) : String(x))).join(', ') : '(lista vazia)';
  if (typeof v === 'object') return JSON.stringify(v);
  return String(v);
}

function idNovo(prefixo) {
  contador += 1;
  return `${prefixo}-${contador}`;
}

// -- valores --------------------------------------------------------------------------------
function original(caminho) {
  return valorEm(partes.base, caminho);
}

function atual(caminho) {
  return Object.hasOwn(partes.mudancas, caminho) ? partes.mudancas[caminho] : original(caminho);
}

function mudar(caminho, valor) {
  if (igual(valor, original(caminho))) delete partes.mudancas[caminho];
  else partes.mudancas[caminho] = valor;
  partes.resultado = null;
  desenharResultado();
  desenharBarra();
  const campo = partes.nosCampo.get(caminho);
  if (campo) campo.classList.toggle('alterado', Object.hasOwn(partes.mudancas, caminho));
  desenharMenu();
}

// -- controles ------------------------------------------------------------------------------
function entradaItem(item, valor, aoMudar, rotulo) {
  const numero = item && item.tipo === 'int';
  const entrada = el('input', { classe: 'controle', atributos: {
    type: numero ? 'number' : 'text', 'aria-label': rotulo, value: valor === null || valor === undefined ? '' : String(valor),
    min: numero && item.minimo !== null ? String(item.minimo) : null,
    max: numero && item.maximo !== null ? String(item.maximo) : null,
    placeholder: item && item.exemplo ? `ex.: ${item.exemplo}` : null,
    spellcheck: 'false', autocomplete: 'off',
  } });
  entrada.addEventListener('input', () => {
    if (numero) {
      const t = entrada.value.trim();
      aoMudar(t === '' ? null : (Number.isFinite(Number(t)) ? Number(t) : t));
    } else {
      aoMudar(entrada.value);
    }
  });
  return entrada;
}

function controleLista(campo, idCampo) {
  const caixa = el('div', { classe: 'lista-editavel', atributos: { id: idCampo, role: 'group', 'aria-label': campo.rotulo } });
  const desenhar = () => {
    limpar(caixa);
    const lista = Array.isArray(atual(campo.caminho)) ? atual(campo.caminho) : [];
    lista.forEach((v, i) => {
      const entrada = entradaItem(campo.item, v, (novo) => {
        const l = copia(atual(campo.caminho)) || [];
        l[i] = novo;
        mudar(campo.caminho, l);
      }, `${campo.rotulo}, item ${i + 1}`);
      entrada.disabled = campo.somente_cli;
      const remover = botao({ texto: `Remover o item ${i + 1}`, tipo: 'fantasma', icone: 'fechar', soIcone: true,
        aoClicar: () => {
          const l = copia(atual(campo.caminho)) || [];
          l.splice(i, 1);
          mudar(campo.caminho, l);
          desenhar();
        } });
      remover.disabled = campo.somente_cli;
      caixa.append(el('div', { classe: 'lista-linha' }, [entrada, remover]));
    });
    if (!lista.length) caixa.append(el('p', { classe: 'vazio', texto: 'Lista vazia.' }));
    const mais = botao({ texto: 'Acrescentar', tipo: 'secundario', aoClicar: () => {
      const l = copia(atual(campo.caminho)) || [];
      l.push(campo.item && campo.item.tipo === 'int' ? (campo.item.minimo ?? 0) : '');
      mudar(campo.caminho, l);
      desenhar();
      const entradas = caixa.querySelectorAll('input');
      if (entradas.length) entradas[entradas.length - 1].focus();
    } });
    mais.disabled = campo.somente_cli || (Number.isFinite(campo.maximo) && lista.length >= campo.maximo);
    caixa.append(mais);
  };
  desenhar();
  return caixa;
}

function controleListaObjeto(campo, idCampo) {
  const caixa = el('div', { classe: 'lista-editavel', atributos: { id: idCampo, role: 'group', 'aria-label': campo.rotulo } });
  const chaves = Object.keys(campo.item || {});
  const desenhar = () => {
    limpar(caixa);
    const lista = Array.isArray(atual(campo.caminho)) ? atual(campo.caminho) : [];
    lista.forEach((obj, i) => {
      const linha = el('div', { classe: 'lista-objeto-linha' });
      for (const chave of chaves) {
        const item = campo.item[chave];
        const entrada = entradaItem(item, obj ? obj[chave] : '', (novo) => {
          const l = copia(atual(campo.caminho)) || [];
          l[i] = { ...(l[i] || {}), [chave]: novo };
          mudar(campo.caminho, l);
        }, `${campo.rotulo}, item ${i + 1}, ${chave}`);
        entrada.disabled = campo.somente_cli;
        linha.append(el('label', { classe: 'campo-pequeno' }, [
          el('span', { classe: 'pequeno texto-2', texto: item && item.descricao ? `${chave}: ${item.descricao}` : chave }), entrada]));
      }
      const remover = botao({ texto: `Remover o item ${i + 1}`, tipo: 'fantasma', icone: 'fechar', soIcone: true,
        aoClicar: () => {
          const l = copia(atual(campo.caminho)) || [];
          l.splice(i, 1);
          mudar(campo.caminho, l);
          desenhar();
        } });
      remover.disabled = campo.somente_cli;
      linha.append(remover);
      caixa.append(linha);
    });
    if (!lista.length) caixa.append(el('p', { classe: 'vazio', texto: 'Lista vazia.' }));
    const mais = botao({ texto: 'Acrescentar', tipo: 'secundario', aoClicar: () => {
      const l = copia(atual(campo.caminho)) || [];
      const novo = {};
      for (const chave of chaves) novo[chave] = campo.item[chave] && campo.item[chave].tipo === 'int' ? 0 : '';
      l.push(novo);
      mudar(campo.caminho, l);
      desenhar();
    } });
    mais.disabled = campo.somente_cli || (Number.isFinite(campo.maximo) && lista.length >= campo.maximo);
    caixa.append(mais);
  };
  desenhar();
  return caixa;
}

/** Campo de um valor só (mínimo igual ao máximo): não há o que escolher. */
function valorFixo(campo) {
  return campo.tipo === 'int' && Number.isFinite(campo.minimo) && campo.minimo === campo.maximo;
}

function controle(campo, idCampo) {
  const valor = atual(campo.caminho);
  const desligado = campo.somente_cli === true;
  let c;
  if (valorFixo(campo)) {
    return el('p', { classe: 'valor-fixo mono', atributos: { id: idCampo } }, [
      el('strong', { texto: String(valor ?? campo.minimo) }),
      el('span', { classe: 'pequeno texto-2', texto: ' · valor fixo, não se muda' }),
    ]);
  }
  if (campo.tipo === 'bool') {
    c = el('input', { atributos: { type: 'checkbox', role: 'switch', id: idCampo, checked: valor === true } });
    c.addEventListener('change', () => mudar(campo.caminho, c.checked));
    c = el('label', { classe: 'interruptor' }, [c, el('span', { texto: valor ? 'ligado' : 'desligado' })]);
    const entrada = c.querySelector('input');
    const rot = c.querySelector('span');
    entrada.addEventListener('change', () => { rot.textContent = entrada.checked ? 'ligado' : 'desligado'; });
    entrada.disabled = desligado;
    return c;
  }
  if (campo.tipo === 'enum') {
    c = el('select', { classe: 'controle', atributos: { id: idCampo } }, (campo.opcoes || []).map((o) => el('option', {
      texto: String(o), atributos: { value: String(o) } })));
    c.value = String(valor);
    c.addEventListener('change', () => mudar(campo.caminho, c.value));
  } else if (campo.tipo === 'int') {
    c = entradaItem(campo, valor, (novo) => mudar(campo.caminho, novo), campo.rotulo);
    c.id = idCampo;
    c.classList.add('controle-curto');
  } else if (campo.tipo === 'lista') {
    return controleLista(campo, idCampo);
  } else if (campo.tipo === 'lista_objeto') {
    return controleListaObjeto(campo, idCampo);
  } else {
    c = entradaItem(campo, valor, (novo) => mudar(campo.caminho, novo), campo.rotulo);
    c.id = idCampo;
  }
  c.disabled = desligado;
  return c;
}

function faixaDoCampo(campo) {
  if (valorFixo(campo)) return null;
  if (campo.tipo !== 'int' || campo.minimo === null || campo.maximo === null) return null;
  return `de ${campo.minimo} a ${campo.maximo}${campo.nulo ? '; vazio para não usar' : ''}`;
}

function desenharCampo(campo) {
  const idCampo = idNovo('campo');
  const idAjuda = idNovo('ajuda');
  const erro = el('p', { classe: 'campo-erro', atributos: { hidden: true, role: 'alert' } });
  const marcas = [];
  if (campo.somente_cli) marcas.push(pastilha('neutro', 'só pela linha de comando', { icone: 'cadeado' }));
  const faixa = faixaDoCampo(campo);
  const no = el('div', { classe: `campo-config${Object.hasOwn(partes.mudancas, campo.caminho) ? ' alterado' : ''}` }, [
    el('div', { classe: 'campo-config-cabecalho' }, [
      valorFixo(campo) ? el('span', { classe: 'campo-config-rotulo', texto: campo.rotulo })
        : el('label', { classe: 'campo-config-rotulo', texto: campo.rotulo, atributos: { for: idCampo } }), marcas,
    ]),
    el('p', { classe: 'pequeno texto-2', texto: campo.ajuda, atributos: { id: idAjuda } }),
    el('div', { classe: 'campo-config-controle' }, controle(campo, idCampo)),
    el('p', { classe: 'pequeno texto-2 mono', texto: faixa ? `${campo.caminho} · ${faixa}` : campo.caminho }),
    erro,
  ]);
  const ctl = no.querySelector(`#${idCampo}`);
  if (ctl) ctl.setAttribute('aria-describedby', idAjuda);
  partes.nosCampo.set(campo.caminho, no);
  partes.nosErro.set(campo.caminho, erro);
  const problema = partes.errosPorCaminho.get(campo.caminho);
  if (problema) {
    erro.textContent = problema;
    erro.hidden = false;
  }
  return no;
}

// -- seções ---------------------------------------------------------------------------------
function secoes() {
  const cat = partes.ctx.estado.catalogo;
  return cat && cat.formulario && Array.isArray(cat.formulario.secoes) ? cat.formulario.secoes : [];
}

function desenharMenu() {
  limpar(partes.menu);
  const lista = secoes();
  const atualSel = partes.seletor.value;
  limpar(partes.seletor);
  for (const s of lista) {
    const n = s.campos.filter((c) => Object.hasOwn(partes.mudancas, c.caminho)).length;
    const b = el('button', { classe: 'menu-secao', atributos: { type: 'button',
      'aria-current': s.id === partes.secao ? 'true' : null } }, [
      el('span', { texto: s.titulo }), n ? el('span', { classe: 'filtro-contagem', texto: String(n) }) : null]);
    b.addEventListener('click', () => irSecao(s.id));
    partes.menu.append(el('li', {}, b));
    partes.seletor.append(el('option', { texto: n ? `${s.titulo} (${n})` : s.titulo, atributos: { value: s.id } }));
  }
  partes.seletor.value = partes.secao || atualSel;
}

function irSecao(id) {
  partes.secao = id;
  desenharMenu();
  desenharSecao();
  partes.form.focus({ preventScroll: true });
}

function desenharSecao() {
  limpar(partes.form);
  partes.nosCampo.clear();
  partes.nosErro.clear();
  const s = secoes().find((x) => x.id === partes.secao);
  if (!s) {
    partes.form.append(el('p', { classe: 'vazio', texto: 'Escolha uma seção.' }));
    return;
  }
  anexar(partes.form, [el('h2', { classe: 'secao-titulo', texto: s.titulo }),
    s.descricao ? el('p', { classe: 'texto-2', texto: s.descricao }) : null,
    s.campos.map((c) => desenharCampo(c))]);
}

// -- barra e resultado ----------------------------------------------------------------------
function desenharBarra() {
  const n = Object.keys(partes.mudancas).length;
  texto(partes.contagem, n === 1 ? '1 mudança' : `${n} mudanças`);
  partes.desfazer.disabled = n === 0;
  partes.conferir.disabled = n === 0 || partes.ocupado;
  partes.barra.classList.toggle('com-mudancas', n > 0);
}

function limparErros() {
  partes.errosPorCaminho.clear();
  for (const e of partes.nosErro.values()) {
    e.hidden = true;
    e.textContent = '';
  }
}

function caminhoDoProblema(problema) {
  for (const s of secoes()) {
    for (const c of s.campos) {
      if (problema.startsWith(`${c.rotulo}:`) || problema.startsWith(`${c.rotulo} (`) || problema.startsWith(`${c.caminho}:`)
        || problema.startsWith(`${c.caminho} `)) return c.caminho;
    }
  }
  return null;
}

function desenharResultado() {
  const alvo = partes.resultadoNo;
  limpar(alvo);
  const r = partes.resultado;
  if (!r) {
    alvo.hidden = true;
    return;
  }
  alvo.hidden = false;
  if (r.tipo === 'problemas') {
    alvo.append(el('div', { classe: 'mensagem mensagem-erro', atributos: { role: 'alert' } }, [
      el('strong', { texto: 'O Guardião não aceitaria estas mudanças:' }),
      el('ul', { classe: 'lista-problemas' }, r.problemas.map((p) => el('li', { texto: p }))),
    ]));
  } else if (r.tipo === 'diferencas') {
    const pedir = botao({ texto: 'Pedir a aplicação', tipo: 'primario', aoClicar: aplicar });
    pedir.disabled = partes.ocupado;
    alvo.append(
      el('h3', { classe: 'subtitulo', texto: 'Antes e depois' }),
      tabela(['Campo', 'Antes', 'Depois'], r.diferencas.map((d) => [
        el('span', {}, [el('span', { texto: d.rotulo }), el('br'), el('span', { classe: 'pequeno texto-2 mono', texto: d.caminho })]),
        el('span', { classe: 'mono', texto: valorLegivel(d.antes) }),
        el('span', { classe: 'mono destaque', texto: valorLegivel(d.depois) }),
      ]), { max: 50, rotulo: 'Antes e depois das mudanças' }),
      el('p', { classe: 'pequeno texto-2', texto: 'Nada muda na hora: depois de pedir, confirme pelo Telegram ou '
        + 'rode no servidor: sudo guardiao painel-confirmar' }),
      el('div', { classe: 'item-botoes' }, pedir),
    );
  } else if (r.tipo === 'mudou') {
    alvo.append(el('div', { classe: 'mensagem mensagem-erro', atributos: { role: 'alert' } }, [
      el('p', { texto: 'O config mudou enquanto você editava. Recarregue os valores.' }),
      botao({ texto: 'Recarregar os valores', tipo: 'primario', aoClicar: () => recarregar(true) }),
    ]));
  } else if (r.tipo === 'pedido') {
    alvo.append(el('div', { classe: 'mensagem', atributos: { role: 'status' } }, [
      el('strong', { texto: 'Pedido guardado.' }), el('p', { texto: TEXTO_AGUARDANDO }),
      el('p', { classe: 'aviso-conferir', texto: AVISO_CONFERIR }),
    ]));
  } else if (r.tipo === 'erro') {
    alvo.append(el('div', { classe: 'mensagem mensagem-erro', atributos: { role: 'alert' }, texto: r.mensagem }));
  }
}

async function conferir() {
  if (partes.ocupado || !Object.keys(partes.mudancas).length) return;
  partes.ocupado = true;
  desenharBarra();
  const meu = partes;
  limparErros();
  try {
    const r = await post('/api/config/conferir', { mudancas: copia(partes.mudancas) });
    if (partes !== meu) return;
    const problemas = Array.isArray(r.problemas) ? r.problemas.map(String) : [];
    if (!r.ok || problemas.length) {
      partes.resultado = { tipo: 'problemas', problemas: problemas.length ? problemas : ['O Guardião recusou as mudanças.'] };
      for (const p of problemas) {
        const c = caminhoDoProblema(p);
        if (c && !partes.errosPorCaminho.has(c)) partes.errosPorCaminho.set(c, p);
      }
      for (const [c, p] of partes.errosPorCaminho) {
        const no = partes.nosErro.get(c);
        if (no) {
          no.textContent = p;
          no.hidden = false;
        }
      }
    } else {
      partes.resultado = { tipo: 'diferencas', diferencas: Array.isArray(r.diferencas) ? r.diferencas : [], base_sha: r.base_sha,
        mudancas: copia(partes.mudancas) };
    }
  } catch (erro) {
    if (partes !== meu) return;
    partes.resultado = { tipo: 'erro', mensagem: erro.mensagem || 'Não deu para conferir. Tente de novo.' };
  } finally {
    if (partes === meu) {
      partes.ocupado = false;
      desenharBarra();
      desenharResultado();
      partes.resultadoNo.scrollIntoView({ block: 'nearest' });
    }
  }
}

export const AVISO_CONFERIR = 'O Guardião mandou no Telegram a lista do que muda. Confira item por item antes de '
  + 'responder com o código.';

async function aplicar() {
  const r = partes.resultado;
  if (!r || r.tipo !== 'diferencas' || partes.ocupado) return;
  partes.ocupado = true;
  desenharBarra();
  const meu = partes;
  try {
    await partes.ctx.pedir('config_aplicar', { mudancas: r.mudancas, base_sha: r.base_sha }, { lancar: true });
    if (partes !== meu) return;
    partes.resultado = { tipo: 'pedido' };
  } catch (erro) {
    if (partes !== meu) return;
    partes.resultado = erro.status === 409 ? { tipo: 'mudou' }
      : { tipo: 'erro', mensagem: erro.mensagem || 'O pedido não foi enviado. Tente de novo.' };
  } finally {
    if (partes === meu) {
      partes.ocupado = false;
      desenharBarra();
      desenharResultado();
    }
  }
}

/** Lê de novo os valores em vigor. Com `descartar`, joga fora as mudanças desta aba. */
function recarregar(descartar) {
  const d = partes.ctx.estado.instantaneo;
  if (!d || !d.config) return;
  partes.base = copia(d.config);
  partes.sha = d.config_sha;
  if (descartar) {
    partes.mudancas = {};
    partes.resultado = null;
    limparErros();
  }
  desenharMenu();
  desenharSecao();
  desenharBarra();
  desenharResultado();
}

function pronto() {
  const est = partes.ctx.estado;
  if (!est.catalogo || !est.instantaneo || !est.instantaneo.config) return false;
  if (!partes.secao && secoes().length) partes.secao = secoes()[0].id;
  return true;
}

export default {
  id: 'config',
  titulo: 'Configurações',
  curto: 'Config',
  icone: 'engrenagem',

  montar(raiz, ctx) {
    const menu = el('ul', { classe: 'menu-secoes' });
    const seletor = el('select', { classe: 'controle seletor-secoes', atributos: { 'aria-label': 'Seção das configurações' } });
    const form = el('div', { classe: 'form-config', atributos: { tabindex: '-1' } }, esqueleto(6));
    const resultadoNo = el('div', { classe: 'resultado-config', atributos: { hidden: true, 'aria-live': 'polite' } });
    const contagem = el('span', { classe: 'barra-config-contagem', texto: '0 mudanças' });
    const desfazer = botao({ texto: 'Desfazer mudanças', tipo: 'secundario', aoClicar: () => recarregar(true) });
    const conferirB = botao({ texto: 'Conferir', tipo: 'primario', aoClicar: () => conferir() });
    const barra = el('div', { classe: 'barra-config', atributos: { role: 'region', 'aria-label': 'Mudanças nas configurações' } },
      [contagem, el('div', { classe: 'barra-config-botoes' }, [desfazer, conferirB])]);
    const c = cartao({ titulo: 'Formulários', icone: 'engrenagem', classe: 'col-12' });
    c.corpo.append(el('div', { classe: 'config-layout' }, [
      el('nav', { classe: 'config-menu', atributos: { 'aria-label': 'Seções das configurações' } }, [seletor, menu]),
      el('div', { classe: 'config-principal' }, [form, resultadoNo]),
    ]));
    raiz.append(
      el('div', { classe: 'cabecalho-tela' }, [el('h1', { texto: 'Configurações' }),
        el('p', { texto: 'Mude o que precisar, confira e peça a aplicação. Nada muda sem a sua confirmação pelo Telegram '
          + 'ou pelo terminal.' })]),
      el('div', { classe: 'grade' }, c.cartao),
      barra,
    );
    partes = { ctx, menu, seletor, form, resultadoNo, contagem, desfazer, conferir: conferirB, barra, mudancas: {},
      base: null, sha: null, secao: null, resultado: null, ocupado: false, nosCampo: new Map(), nosErro: new Map(),
      errosPorCaminho: new Map(), carregado: false };
    seletor.addEventListener('change', () => irSecao(seletor.value));
    if (pronto()) {
      partes.carregado = true;
      recarregar(true);
    }
    desenharBarra();
  },

  atualizar(ctx) {
    if (!partes) return;
    partes.ctx = ctx;
    if (!ctx.mudou.includes('instantaneo') && !ctx.mudou.includes('catalogo')) return;
    if (!pronto()) return;
    if (!partes.carregado) {
      partes.carregado = true;
      recarregar(true);
      return;
    }
    // Config novo em vigor e nada editado: mostra os valores novos. Com edições, o 409 avisa na hora de aplicar.
    const d = ctx.estado.instantaneo;
    const parado = !Object.keys(partes.mudancas).length && !partes.resultado;
    const pedido = partes.resultado && partes.resultado.tipo === 'pedido';
    if (d.config_sha !== partes.sha && (parado || pedido)) recarregar(true);
    else if (ctx.mudou.includes('catalogo')) recarregar(false);
  },

  desmontar() {
    partes = null;
  },
};
