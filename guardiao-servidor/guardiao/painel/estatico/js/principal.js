// Partida do painel: sessão, entrada, casca, laço do pulso, roteador por "#" e as telas.
//
// Para quem escreve uma tela nova (js/telas/<nome>.js): veja o comentário em js/telas/indice.js.
// Cada tela recebe um `ctx` com:
//   ctx.estado               o estado único (js/estado.js); leia, não mude
//   ctx.mudou                lista das chaves do estado que mudaram nesta chamada de atualizar()
//   ctx.pedir(cmd, args, {lancar})  a função única de pedir (também config_aplicar); avisa "Pedido enviado"
//                            ou "Pedido guardado" (comando com confirmação); a resposta chega como aviso
//   ctx.avisar(tipo, titulo, texto)   aviso no canto (some em 8 s); tipo: ok, aviso, critico, acento
//   ctx.confirmar({...})     diálogo próprio de confirmação; devolve promessa com true/false
//   ctx.aCadaSegundo(fn)     fn() roda a cada segundo enquanto a tela estiver montada (contagens, "há N s")
//   ctx.ir(id)               muda de tela

import { get, post, aoPerderSessao, definirCsrf } from './api.js';
import { estado, mudar, juntarVitais, assinar } from './estado.js';
import { limpar, el } from './dom.js';
import * as formato from './formato.js';
import { redesenharTodos } from './graficos.js';
import { mostrarEntrada } from './entrada.js';
import { criarCasca, confirmar, TEXTO_AGUARDANDO } from './casca.js';
import { criarConversa } from './conversa.js';
import { TELAS } from './telas/indice.js';
import { precisaConfirmacao, tituloDoComando, pedirComConfirmacao } from './pedidos.js';

const raiz = document.getElementById('app');
const CHAVE_TEMA = 'guardiao-tema'; // só a escolha do tema vai para o localStorage

let casca = null;
let conversa = null;
let telaAtual = null;
let tiquesDaTela = [];
let rodando = false;
let geracao = 0; // muda a cada entrada/saída, para laços velhos pararem
let seqVitais = 0;
let falhasSeguidas = 0;
let carregandoInstantaneo = false;
let ultimoPresente = 0;
let relogioTique = null;
let cancelarAssinatura = null;
const avisados = new Set();

// -- tema ---------------------------------------------------------------------------------
function temaEscolhido() {
  try {
    const t = localStorage.getItem(CHAVE_TEMA);
    return t === 'claro' || t === 'escuro' ? t : null;
  } catch {
    return null;
  }
}

function aplicarTema() {
  const escolhido = temaEscolhido();
  const claroDoSistema = window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches;
  const tema = escolhido || (claroDoSistema ? 'claro' : 'escuro');
  document.documentElement.setAttribute('data-tema', tema === 'claro' ? 'claro' : 'escuro');
  estado.tema = tema;
  redesenharTodos();
  if (casca) casca.desenharBotaoTema();
}

function trocarTema() {
  const novo = estado.tema === 'claro' ? 'escuro' : 'claro';
  try {
    localStorage.setItem(CHAVE_TEMA, novo);
  } catch {
    // sem localStorage: vale só nesta aba
  }
  document.documentElement.setAttribute('data-tema', novo);
  estado.tema = novo;
  redesenharTodos();
}

if (window.matchMedia) {
  window.matchMedia('(prefers-color-scheme: light)').addEventListener('change', () => {
    if (!temaEscolhido()) aplicarTema();
  });
}

// -- utilidades ---------------------------------------------------------------------------
const dormir = (ms) => new Promise((r) => { setTimeout(r, ms); });

function esperarVisivel() {
  return new Promise((r) => {
    const f = () => {
      if (document.visibilityState !== 'hidden') {
        document.removeEventListener('visibilitychange', f);
        r();
      }
    };
    document.addEventListener('visibilitychange', f);
  });
}

function tituloComando(comando) {
  return tituloDoComando(estado, comando);
}

function avisar(tipo, titulo, texto) {
  if (casca) casca.avisar(tipo, titulo, texto);
}

/**
 * A função única de pedir ao vigia (a conversa, a barra superior e as telas usam só esta).
 * - comando 'config_aplicar' vai por POST /api/config/aplicar com {mudancas, base_sha}; o resto por /api/comando.
 * - registra o pedido em estado.pedidos, para a resposta do vigia aparecer como aviso.
 * - comando com confirmação por outro canal (catálogo): mostra na hora o aviso "Pedido guardado".
 * opcoes.lancar: em vez de avisar o erro e devolver null, repassa o erro a quem chamou.
 * Devolve o id, ou null se o servidor recusou (o aviso já foi mostrado).
 */
async function pedir(comando, argumentos = {}, opcoes = {}) {
  try {
    const r = comando === 'config_aplicar'
      ? await post('/api/config/aplicar', { mudancas: argumentos.mudancas, base_sha: argumentos.base_sha })
      : await post('/api/comando', { comando, argumentos });
    if (!r || typeof r.id !== 'string') throw new Error('resposta sem id');
    estado.pedidos[r.id] = { comando, quando_ms: Date.now() };
    if (precisaConfirmacao(estado, comando)) avisar('aviso', 'Pedido guardado', TEXTO_AGUARDANDO);
    else avisar('acento', 'Pedido enviado', `${tituloComando(comando)}. A resposta do Guardião aparece aqui.`);
    return r.id;
  } catch (erro) {
    if (opcoes.lancar) throw erro;
    avisar('critico', 'O pedido não foi enviado', erro.mensagem || 'Tente de novo.');
    return null;
  }
}

// -- respostas dos pedidos ----------------------------------------------------------------
const ESTADOS = {
  atendido: ['ok', 'Pedido atendido'],
  recusado: ['critico', 'Pedido recusado'],
  aguardando_confirmacao: ['aviso', 'Aguardando sua confirmação'],
  expirado: ['aviso', 'Pedido vencido'],
};

function tratarRespostas(lista) {
  if (!Array.isArray(lista) || !lista.length) return false;
  const respostas = { ...estado.respostas };
  for (const r of lista) {
    if (!r || typeof r.id !== 'string' || !ESTADOS[r.estado]) continue;
    respostas[r.id] = r;
    const chave = `${r.id}:${r.estado}`;
    if (avisados.has(chave)) continue;
    avisados.add(chave);
    if (r.comando === 'explicar') continue; // a conversa cuida da explicação
    const [tipo, titulo] = ESTADOS[r.estado];
    const corpo = r.estado === 'aguardando_confirmacao' ? TEXTO_AGUARDANDO : r.texto;
    avisar(tipo, `${titulo}: ${tituloComando(r.comando)}`, corpo);
  }
  estado.respostas = respostas;
  return true;
}

// -- dados --------------------------------------------------------------------------------
async function carregarInstantaneo() {
  if (carregandoInstantaneo) return;
  carregandoInstantaneo = true;
  try {
    const d = await get('/api/instantaneo');
    mudar({ instantaneo: d, instantaneoAusente: false });
  } catch (erro) {
    if (erro.erro === 'sem_instantaneo') mudar({ instantaneoAusente: true });
  } finally {
    carregandoInstantaneo = false;
  }
}

async function pulso(minhaGeracao) {
  let p;
  try {
    p = await get(`/api/pulso?seq=${Number.isSafeInteger(seqVitais) ? seqVitais : 0}`);
  } catch (erro) {
    if (minhaGeracao !== geracao) return;
    falhasSeguidas += 1;
    if (falhasSeguidas >= 3 && estado.ligado) mudar({ ligado: false });
    return;
  }
  if (minhaGeracao !== geracao) return;
  falhasSeguidas = 0;
  if (typeof p.agora === 'string') formato.ajustarRelogio(p.agora);
  const mudou = {};
  if (juntarVitais(p.vitais)) mudou.vitais = estado.vitais;
  if (Number.isSafeInteger(p.seq)) seqVitais = p.seq;
  if (p.instantaneo && Number.isFinite(p.instantaneo.idade_s)) {
    mudou.idade = { idade_s: p.instantaneo.idade_s, recebido_ms: Date.now() };
    const atual = estado.instantaneo && estado.instantaneo.sequencia;
    if (p.instantaneo.sequencia !== atual) carregarInstantaneo();
  } else if (p.instantaneo === null) {
    mudou.instantaneoAusente = true;
  }
  if (tratarRespostas(p.respostas)) mudou.respostas = estado.respostas;
  if (!estado.ligado) mudou.ligado = true;
  if (Object.keys(mudou).length) mudar(mudou);
}

async function laco(minhaGeracao) {
  while (rodando && minhaGeracao === geracao) {
    if (document.visibilityState === 'hidden') {
      await esperarVisivel();
      continue;
    }
    const inicio = Date.now();
    await pulso(minhaGeracao);
    await dormir(Math.max(250, 1000 - (Date.now() - inicio)));
  }
}

// -- presença: renova a sessão no máximo uma vez por minuto quando o dono mexe ---------------
function presente() {
  if (!rodando || Date.now() - ultimoPresente < 60000) return;
  ultimoPresente = Date.now();
  post('/api/presente', {}).catch(() => {});
}
document.addEventListener('click', presente, true);
document.addEventListener('keydown', presente, true);

// -- roteador -----------------------------------------------------------------------------
function contexto(mudouChaves = []) {
  return {
    estado,
    mudou: mudouChaves,
    pedir,
    avisar,
    confirmar,
    aCadaSegundo: (f) => { tiquesDaTela.push(f); },
    ir: (id) => { window.location.hash = id; },
  };
}

function idDaRota() {
  const id = window.location.hash.replace(/^#\/?/, '');
  return TELAS.some((t) => t.id === id) ? id : TELAS[0].id;
}

function rotear() {
  if (!casca) return;
  const tela = TELAS.find((t) => t.id === idDaRota());
  if (telaAtual === tela) return;
  if (telaAtual && telaAtual.desmontar) {
    try {
      telaAtual.desmontar();
    } catch (e) {
      console.error(e); // eslint-disable-line no-console
    }
  }
  tiquesDaTela = [];
  limpar(casca.conteudo);
  casca.marcar(tela.id);
  document.title = `${tela.titulo} · Painel do Guardião`;
  telaAtual = tela;
  tela.montar(casca.conteudo, contexto(['tudo']));
  casca.conteudo.scrollTop = 0;
  window.scrollTo(0, 0);
}
window.addEventListener('hashchange', () => {
  rotear();
  if (casca) casca.conteudo.focus({ preventScroll: true });
});

function tique() {
  if (!casca) return;
  casca.tique(estado);
  for (const f of tiquesDaTela) {
    try {
      f();
    } catch (e) {
      console.error(e); // eslint-disable-line no-console
    }
  }
}

// -- entrada e saída ----------------------------------------------------------------------
function parar() {
  rodando = false;
  geracao += 1;
  if (relogioTique) clearInterval(relogioTique);
  relogioTique = null;
  if (cancelarAssinatura) cancelarAssinatura();
  cancelarAssinatura = null;
  if (telaAtual && telaAtual.desmontar) telaAtual.desmontar();
  telaAtual = null;
  tiquesDaTela = [];
  if (conversa) conversa.destruir();
  conversa = null;
  casca = null;
  avisados.clear();
  seqVitais = 0;
  falhasSeguidas = 0;
  mudar({ instantaneo: null, idade: null, vitais: [], respostas: {}, pedidos: {}, catalogo: null, ligado: true,
    instantaneoAusente: false });
}

async function sair() {
  try {
    await post('/api/sair', {});
  } catch {
    // mesmo sem resposta, a tela volta à entrada
  }
  semSessao();
}

function semSessao() {
  parar();
  definirCsrf(null);
  const sessao = { ...(estado.sessao || {}), autenticado: false, csrf: null };
  mudar({ sessao });
  mostrarEntrada(raiz, sessao, entrou);
}

async function entrou() {
  try {
    const sessao = await get('/api/sessao');
    definirCsrf(sessao.csrf);
    mudar({ sessao });
  } catch {
    // segue com o que já se sabe
  }
  iniciarPainel();
}

async function soltarTudo() {
  await pedirComConfirmacao(contexto(), 'soltar_tudo', {}, {
    titulo: 'Soltar tudo?',
    icone: 'raio',
    frase: 'Isto desfaz todos os bloqueios de IP, congelamentos e isolamentos que o Guardião pôs em vigor.',
    confirmar: 'Pedir para soltar tudo',
    tipo: 'perigo',
  });
}

async function cancelarPendencia() {
  const ok = await confirmar({
    titulo: 'Cancelar o pedido?',
    icone: 'cadeado',
    paragrafos: ['O pedido que aguarda confirmação será descartado. Nada dele é aplicado.'],
    confirmar: 'Cancelar o pedido',
    tipo: 'primario',
  });
  if (ok) pedir('cancelar_pendencia', {});
}

async function iniciarPainel() {
  parar();
  geracao += 1;
  const minhaGeracao = geracao;
  rodando = true;
  limpar(raiz);
  casca = criarCasca(raiz, {
    telas: TELAS,
    estado,
    aoIr: (id) => { window.location.hash = id; },
    aoSair: sair,
    aoTema: trocarTema,
    aoSoltarTudo: soltarTudo,
    aoCancelarPendencia: cancelarPendencia,
  });
  conversa = criarConversa(document.body, { estado, pedir, avisar, confirmar });
  cancelarAssinatura = assinar((est, chaves) => {
    if (!casca || minhaGeracao !== geracao) return;
    casca.atualizar(est);
    if (conversa) conversa.atualizar(est, chaves);
    if (telaAtual && telaAtual.atualizar) telaAtual.atualizar(contexto(chaves));
  });
  rotear();
  relogioTique = setInterval(tique, 1000);

  const [catalogo, vitais] = await Promise.allSettled([get('/api/catalogo'), get('/api/vitais?janela=15min')]);
  if (minhaGeracao !== geracao) return;
  if (vitais.status === 'fulfilled' && Array.isArray(vitais.value.pontos)) {
    estado.vitais = [];
    juntarVitais(vitais.value.pontos);
    if (estado.vitais.length) seqVitais = estado.vitais[estado.vitais.length - 1].seq;
  }
  mudar({ catalogo: catalogo.status === 'fulfilled' ? catalogo.value : null, vitais: estado.vitais });
  await carregarInstantaneo();
  laco(minhaGeracao);
}

async function partida() {
  aplicarTema();
  aoPerderSessao(() => {
    if (rodando) {
      semSessao();
      const aviso = el('div', { classe: 'mensagem', texto: 'A sessão acabou. Entre de novo.' });
      const form = raiz.querySelector('.entrada-form');
      if (form) form.append(aviso);
    }
  });
  let sessao = null;
  try {
    sessao = await get('/api/sessao');
  } catch (erro) {
    limpar(raiz);
    raiz.append(el('div', { classe: 'entrada' }, el('div', { classe: 'entrada-centro' },
      el('div', { classe: 'entrada-cartao' }, [
        el('h1', { texto: 'Painel do Guardião' }),
        el('div', { classe: 'mensagem mensagem-erro', texto: `Não deu para falar com o painel. ${erro.mensagem || ''}` }),
        el('button', { classe: 'botao botao-primario', texto: 'Tentar de novo', atributos: { type: 'button' },
          ao: { click: () => partida() } }),
      ]))));
    return;
  }
  mudar({ sessao });
  if (sessao.autenticado) {
    definirCsrf(sessao.csrf);
    iniciarPainel();
  } else {
    mostrarEntrada(raiz, sessao, entrou);
  }
}

partida();
