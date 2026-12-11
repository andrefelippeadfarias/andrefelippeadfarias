// Conversa com o servidor do painel. Só caminhos fixos de /api/.
// Erro vira {status, erro, mensagem, espere_s}. 401 fora da entrada leva de volta à tela de entrada.

let csrf = null;
let aoPerder = null;

export function definirCsrf(token) {
  csrf = typeof token === 'string' && /^[0-9a-f]{16,128}$/.test(token) ? token : null;
}

/** Função chamada quando o servidor diz que a sessão acabou (401 sem_sessao). */
export function aoPerderSessao(funcao) {
  aoPerder = funcao;
}

const MENSAGENS = {
  0: 'Sem ligação com o servidor do painel. Confira o túnel ou a rede.',
  429: 'Pedidos demais em pouco tempo. Espere um instante.',
  500: 'O painel teve um problema. Tente de novo.',
};

async function pedir(metodo, caminho, corpo) {
  const opcoes = { method: metodo, credentials: 'same-origin', cache: 'no-store', headers: { Accept: 'application/json' } };
  if (metodo === 'POST') {
    opcoes.headers['Content-Type'] = 'application/json';
    if (csrf) opcoes.headers['X-Guardiao-CSRF'] = csrf;
    opcoes.body = JSON.stringify(corpo ?? {});
  }
  let r;
  try {
    r = await fetch(caminho, opcoes);
  } catch {
    throw { status: 0, erro: 'rede', mensagem: MENSAGENS[0] };
  }
  let dados = null;
  try {
    dados = await r.json();
  } catch {
    dados = null;
  }
  if (!r.ok) {
    const erro = {
      status: r.status,
      erro: dados && typeof dados.erro === 'string' ? dados.erro : 'desconhecido',
      mensagem: dados && typeof dados.mensagem === 'string' && dados.mensagem
        ? dados.mensagem : (MENSAGENS[r.status] || `O servidor respondeu ${r.status}.`),
      espere_s: dados && Number.isFinite(dados.espere_s) ? dados.espere_s : null,
    };
    if (r.status === 401 && erro.erro === 'sem_sessao' && aoPerder) aoPerder();
    throw erro;
  }
  if (!dados || typeof dados !== 'object') {
    throw { status: r.status, erro: 'resposta_invalida', mensagem: 'O servidor mandou uma resposta estranha.' };
  }
  return dados;
}

export function get(caminho) {
  return pedir('GET', caminho);
}

export function post(caminho, corpo) {
  return pedir('POST', caminho, corpo);
}

/** Um id de pedido do servidor só entra num caminho se tiver a forma certa. */
export function idValido(id) {
  return typeof id === 'string' && /^[0-9a-f]{32}$/.test(id);
}
