// Tela de entrada: senha, espera depois de erro, entrada travada e senha não definida.

import { post, definirCsrf } from './api.js';
import { el, icone, limpar } from './dom.js';

/** Faixa "DEMONSTRAÇÃO" para o topo de qualquer tela. */
export function faixaDemonstracao() {
  return el('div', { classe: 'faixa faixa-demonstracao', atributos: { role: 'note' } }, [
    icone('alerta'),
    el('span', { texto: 'DEMONSTRAÇÃO: dados de mentira. Nada aqui é do seu servidor e nenhum pedido é aplicado.' }),
  ]);
}

function mensagemSemSenha() {
  return el('div', { classe: 'mensagem mensagem-erro', atributos: { role: 'alert' } }, [
    el('strong', { texto: 'A senha do painel ainda não foi definida.' }),
    el('p', { texto: 'No terminal do servidor, rode o comando abaixo e escolha uma senha de pelo menos 12 caracteres:' }),
    el('code', { classe: 'comando', texto: 'sudo guardiao painel-senha' }),
  ]);
}

/**
 * Monta a tela de entrada em `raiz`.
 * sessao: resposta de GET /api/sessao. aoEntrar(csrf): chamada depois da senha certa.
 */
export function mostrarEntrada(raiz, sessao, aoEntrar) {
  limpar(raiz);
  let contagem = null;

  const campo = el('input', {
    atributos: {
      id: 'senha', type: 'password', name: 'senha', autocomplete: 'current-password', required: true,
      maxlength: '1024', 'aria-describedby': 'entrada-mensagem',
    },
  });
  const entrar = el('button', { classe: 'botao botao-primario', texto: 'Entrar', atributos: { type: 'submit' } });
  const mensagem = el('div', { atributos: { id: 'entrada-mensagem', 'aria-live': 'polite' } });
  const form = el('form', { classe: 'entrada-form', atributos: { novalidate: true } }, [
    el('div', { classe: 'campo' }, [el('label', { texto: 'Senha do painel', atributos: { for: 'senha' } }), campo]),
    entrar,
    mensagem,
  ]);

  function mostrar(no) {
    limpar(mensagem);
    if (no) mensagem.append(no);
  }

  function esperar(segundos, frase) {
    if (contagem) clearInterval(contagem);
    let resta = Math.max(1, Math.ceil(segundos));
    const texto = el('span');
    const caixa = el('div', { classe: 'mensagem mensagem-erro' }, texto);
    const desenhar = () => {
      texto.textContent = `${frase} Tente de novo em ${resta} s.`;
    };
    entrar.disabled = true;
    desenhar();
    mostrar(caixa);
    contagem = setInterval(() => {
      resta -= 1;
      if (resta <= 0) {
        clearInterval(contagem);
        contagem = null;
        entrar.disabled = false;
        texto.textContent = `${frase} Já pode tentar de novo.`;
        campo.focus();
        return;
      }
      desenhar();
    }, 1000);
  }

  form.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    if (entrar.disabled) return;
    if (!campo.value) {
      mostrar(el('div', { classe: 'mensagem', texto: 'Digite a senha do painel.' }));
      campo.focus();
      return;
    }
    entrar.disabled = true;
    entrar.textContent = 'Entrando…';
    try {
      const r = await post('/api/entrar', { senha: campo.value });
      campo.value = '';
      definirCsrf(r.csrf);
      if (contagem) clearInterval(contagem);
      aoEntrar(r.csrf);
      return;
    } catch (erro) {
      entrar.textContent = 'Entrar';
      entrar.disabled = false;
      campo.value = '';
      if (erro.erro === 'senha_errada') {
        esperar(erro.espere_s || 1, 'Senha errada.');
      } else if (erro.erro === 'entrada_travada') {
        esperar(erro.espere_s || 1, 'Entrada travada por excesso de tentativas.');
      } else if (erro.erro === 'senha_nao_definida') {
        mostrar(mensagemSemSenha());
      } else {
        mostrar(el('div', { classe: 'mensagem mensagem-erro', texto: erro.mensagem || 'Não deu para entrar agora.' }));
      }
    }
  });

  const cartao = el('main', { classe: 'entrada-cartao' }, [
    el('div', { classe: 'entrada-marca' }, [
      icone('escudo'),
      el('div', {}, [el('h1', { texto: 'Painel do Guardião' }), el('p', { texto: 'Entre com a senha para ver o servidor.' })]),
    ]),
    sessao && sessao.senha_definida === false ? mensagemSemSenha() : null,
    form,
    el('p', { classe: 'entrada-rodape', texto: 'A sessão fecha sozinha depois de 30 minutos sem uso.' }),
  ]);

  raiz.append(el('div', { classe: 'entrada' }, [
    sessao && sessao.demonstracao ? faixaDemonstracao() : null,
    el('div', { classe: 'entrada-centro' }, cartao),
  ]));
  campo.focus();
}
