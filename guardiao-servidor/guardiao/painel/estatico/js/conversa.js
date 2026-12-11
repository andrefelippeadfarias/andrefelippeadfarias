// A conversa flutuante com o Guardião (docs/painel.md, seções 7 e 13).
// As respostas vêm do código do Guardião; a IA local só escreve uma explicação, que chega depois
// e aparece abaixo das linhas. O histórico fica só na memória desta aba.

import { get, post, idValido } from './api.js';
import { el, icone, limpar, tabela, botao, caixaDoInvasor } from './dom.js';
import { pedirComConfirmacao, tituloDoComando } from './pedidos.js';

const MAX_MENSAGEM = 500;
const INTERVALO_EXPLICACAO_MS = 3000;
const PRAZO_EXPLICACAO_MS = 150000;

/**
 * Cria o botão redondo e o painel da conversa dentro de `raiz` (normalmente document.body).
 * opcoes: {estado, pedir(comando, argumentos) -> id|null, avisar, confirmar(opcoes) -> promessa de true/false}
 * Devolve {abrir, fechar, atualizar(estado, chaves), destruir}.
 */
export function criarConversa(raiz, opcoes) {
  const { estado } = opcoes;
  const temporizadores = new Set();
  let destruida = false;
  let enviando = false;

  const abrirBotao = el('button', {
    classe: 'conversa-botao',
    atributos: { type: 'button', 'aria-label': 'Abrir conversa com o Guardião', 'aria-expanded': 'false',
      'aria-controls': 'conversa', title: 'Conversa com o Guardião' },
  }, icone('conversa'));

  const mensagens = el('div', { classe: 'conversa-mensagens', atributos: { 'aria-live': 'polite', role: 'log',
    'aria-label': 'Mensagens da conversa' } });
  const sugestoes = el('div', { classe: 'sugestoes conversa-sugestoes' });
  const campo = el('textarea', {
    classe: 'entrada-texto',
    atributos: { rows: '1', maxlength: String(MAX_MENSAGEM), 'aria-label': 'Sua pergunta ao Guardião',
      placeholder: 'Pergunte sobre o servidor…' },
  });
  const contador = el('div', { classe: 'conversa-contador', texto: `0/${MAX_MENSAGEM}`, atributos: { 'aria-hidden': 'true' } });
  const enviar = botao({ texto: 'Enviar pergunta', tipo: 'primario', icone: 'enviar', soIcone: true });
  enviar.setAttribute('type', 'submit');
  const form = el('form', { classe: 'conversa-form' }, [campo, enviar]);
  const fecharBotao = botao({ texto: 'Fechar a conversa', tipo: 'fantasma', icone: 'fechar', soIcone: true });

  const painel = el('section', {
    classe: 'conversa',
    atributos: { id: 'conversa', role: 'dialog', 'aria-label': 'Conversa com o Guardião', hidden: true },
  }, [
    el('header', { classe: 'conversa-cabecalho' }, [
      el('h2', {}, [icone('escudo'), el('span', { texto: 'Guardião' })]),
      fecharBotao,
    ]),
    mensagens,
    sugestoes,
    contador,
    form,
  ]);
  raiz.append(abrirBotao, painel);

  // -- abrir e fechar ---------------------------------------------------------------------
  let iniciada = false;
  function abrir() {
    painel.hidden = false;
    abrirBotao.hidden = true;
    abrirBotao.setAttribute('aria-expanded', 'true');
    if (!iniciada) {
      iniciada = true;
      boasVindas();
    }
    campo.focus();
  }
  function fechar() {
    painel.hidden = true;
    abrirBotao.hidden = false;
    abrirBotao.setAttribute('aria-expanded', 'false');
    abrirBotao.focus();
  }
  abrirBotao.addEventListener('click', abrir);
  fecharBotao.addEventListener('click', fechar);
  painel.addEventListener('keydown', (ev) => {
    if (ev.key === 'Escape') {
      ev.preventDefault();
      fechar();
    }
  });

  // -- partes de mensagem -----------------------------------------------------------------
  function rolarParaBaixo() {
    mensagens.scrollTop = mensagens.scrollHeight;
  }

  function botaoSugestao(frase) {
    return el('button', { classe: 'sugestao', texto: frase, atributos: { type: 'button' },
      ao: { click: () => perguntar(frase) } });
  }

  function mostrarSugestoes(lista) {
    limpar(sugestoes);
    for (const frase of (Array.isArray(lista) ? lista : []).slice(0, 4)) {
      if (typeof frase === 'string' && frase) sugestoes.append(botaoSugestao(frase));
    }
  }

  function conversaLigada() {
    const c = estado.catalogo && estado.catalogo.conversa;
    return !c || c.ligada !== false;
  }

  function boasVindas() {
    const ligada = conversaLigada();
    mensagens.append(el('div', { classe: 'msg msg-guardiao' }, [
      el('div', { classe: 'msg-titulo', texto: 'Olá. Sou o Guardião deste servidor.' }),
      el('p', { texto: ligada
        ? 'Pergunte o que quiser saber: portas, acessos, bloqueios, eventos. Respondo com os dados que eu coletei.'
        : 'A conversa está desligada nas configurações do painel.' }),
    ]));
    campo.disabled = !ligada;
    enviar.disabled = !ligada;
    if (ligada) mostrarSugestoes(estado.catalogo && estado.catalogo.conversa && estado.catalogo.conversa.sugestoes);
  }

  /** Só pede o diálogo quando o catálogo diz que o comando exige confirmação por outro canal. */
  function comandoComConfirmacao(comando) {
    const c = estado.catalogo && estado.catalogo.comandos && Object.hasOwn(estado.catalogo.comandos, comando)
      ? estado.catalogo.comandos[comando] : null;
    return !!c && c.confirmacao === true && typeof opcoes.confirmar === 'function';
  }

  function blocoAcao(acao) {
    const caixa = el('div', { classe: 'acao-proposta' }, [el('p', { texto: acao.texto || 'Posso fazer um pedido.' })]);
    const pedirBotao = botao({ texto: 'Pedir', tipo: 'primario' });
    pedirBotao.addEventListener('click', async () => {
      pedirBotao.disabled = true;
      const argumentos = acao.argumentos && typeof acao.argumentos === 'object' ? acao.argumentos : {};
      const id = comandoComConfirmacao(acao.comando)
        ? await pedirComConfirmacao({ estado, confirmar: opcoes.confirmar, pedir: opcoes.pedir }, acao.comando, argumentos, {
          titulo: `${tituloDoComando(estado, acao.comando)}?`,
          frase: acao.texto || 'O Guardião vai fazer este pedido.',
          confirmar: 'Pedir',
          tipo: 'primario',
        })
        : await opcoes.pedir(acao.comando, argumentos);
      if (id) {
        pedirBotao.replaceWith(el('p', { classe: 'pequeno texto-2',
          texto: 'Pedido enviado. A resposta do Guardião aparece nos avisos, no alto da tela.' }));
      } else {
        pedirBotao.disabled = false;
      }
    });
    caixa.append(pedirBotao);
    return caixa;
  }

  function respostaDoGuardiao(r) {
    const msg = el('div', { classe: 'msg msg-guardiao' });
    if (r.titulo) msg.append(el('div', { classe: 'msg-titulo', texto: r.titulo }));
    if (Array.isArray(r.linhas) && r.linhas.length) {
      msg.append(el('ul', { classe: 'msg-linhas' }, r.linhas.map((l) => el('li', { texto: l }))));
    }
    const t = r.tabela;
    if (t && Array.isArray(t.colunas) && Array.isArray(t.linhas)) {
      const hostis = new Set((t.colunas_hostis || []).filter((n) => Number.isInteger(n)));
      const linhas = t.linhas.map((linha) => (Array.isArray(linha) ? linha : []).map((c, i) => (
        hostis.has(i) ? caixaDoInvasor(c, { compacta: true }) : (c === null || c === undefined ? '—' : String(c)))));
      msg.append(tabela(t.colunas.map(String), linhas, { max: 8, rotulo: r.titulo || 'Tabela da resposta', classe: 'tabela-conversa' }));
    }
    if (r.acao_proposta && typeof r.acao_proposta.comando === 'string') msg.append(blocoAcao(r.acao_proposta));
    if (Array.isArray(r.opcoes) && r.opcoes.length) {
      msg.append(el('div', { classe: 'msg-titulo', texto: 'Você quis dizer:' }));
      msg.append(el('div', { classe: 'sugestoes' }, r.opcoes.filter((o) => typeof o === 'string').map(botaoSugestao)));
    }
    return msg;
  }

  function esperarExplicacao(id, msg) {
    const indicador = el('div', { classe: 'escrevendo', texto: 'a IA local está escrevendo uma explicação…' });
    msg.append(indicador);
    const inicio = Date.now();
    const terminar = (no) => {
      indicador.remove();
      if (no) msg.append(no);
      rolarParaBaixo();
    };
    const consultar = async () => {
      if (destruida) return;
      if (Date.now() - inicio > PRAZO_EXPLICACAO_MS) {
        terminar(el('p', { classe: 'pequeno texto-2', texto: 'A IA local não respondeu a tempo. Os dados acima valem.' }));
        return;
      }
      let r = null;
      try {
        r = await get(`/api/conversa/${id}`);
      } catch {
        r = null;
      }
      if (destruida) return;
      if (r && r.estado === 'pronta' && typeof r.texto === 'string') {
        terminar(el('div', { classe: 'msg-explicacao' }, [
          el('div', { classe: 'msg-explicacao-rotulo' }, [icone('cerebro'),
            el('span', { texto: 'Explicação da IA local (pode conter erro)' })]),
          el('div', { classe: 'msg-explicacao-texto', texto: r.texto }),
        ]));
        return;
      }
      if (r && r.estado === 'falhou') {
        terminar(el('p', { classe: 'pequeno texto-2', texto: 'A IA local não conseguiu explicar desta vez.' }));
        return;
      }
      const t = setTimeout(() => { temporizadores.delete(t); consultar(); }, INTERVALO_EXPLICACAO_MS);
      temporizadores.add(t);
    };
    const t = setTimeout(() => { temporizadores.delete(t); consultar(); }, INTERVALO_EXPLICACAO_MS);
    temporizadores.add(t);
  }

  async function perguntar(texto) {
    const mensagem = String(texto || '').trim().slice(0, MAX_MENSAGEM);
    if (!mensagem || enviando || !conversaLigada()) return;
    enviando = true;
    enviar.disabled = true;
    mensagens.append(el('div', { classe: 'msg msg-dono', texto: mensagem }));
    const espera = el('div', { classe: 'msg msg-guardiao' }, el('div', { classe: 'escrevendo', texto: 'Procurando nos dados…' }));
    mensagens.append(espera);
    rolarParaBaixo();
    try {
      const r = await post('/api/conversa', { mensagem });
      if (destruida) return;
      const msg = respostaDoGuardiao(r.resposta || {});
      espera.replaceWith(msg);
      if (r.explicacao && r.explicacao.estado === 'pendente' && idValido(r.id)) esperarExplicacao(r.id, msg);
      mostrarSugestoes(r.resposta && r.resposta.sugestoes);
    } catch (erro) {
      if (destruida) return;
      espera.replaceWith(el('div', { classe: 'msg msg-guardiao' }, [
        el('div', { classe: 'msg-titulo', texto: 'Não consegui responder.' }),
        el('p', { texto: erro.mensagem || 'Tente de novo em instantes.' }),
      ]));
    } finally {
      enviando = false;
      enviar.disabled = false;
      rolarParaBaixo();
    }
  }

  // -- campo de texto ---------------------------------------------------------------------
  function contar() {
    contador.textContent = `${campo.value.length}/${MAX_MENSAGEM}`;
  }
  campo.addEventListener('input', contar);
  campo.addEventListener('keydown', (ev) => {
    if (ev.key === 'Enter' && !ev.shiftKey && !ev.isComposing) {
      ev.preventDefault();
      form.requestSubmit();
    }
  });
  form.addEventListener('submit', (ev) => {
    ev.preventDefault();
    const texto = campo.value;
    if (!texto.trim() || enviando) return;
    campo.value = '';
    contar();
    perguntar(texto);
  });

  function atualizar(est, chaves) {
    if (iniciada && chaves.includes('catalogo') && !sugestoes.childElementCount) {
      mostrarSugestoes(est.catalogo && est.catalogo.conversa && est.catalogo.conversa.sugestoes);
    }
  }

  function destruir() {
    destruida = true;
    for (const t of temporizadores) clearTimeout(t);
    temporizadores.clear();
    abrirBotao.remove();
    painel.remove();
  }

  return { abrir, fechar, atualizar, destruir, perguntar };
}
