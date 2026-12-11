// Pedidos ao vigia feitos pelas telas, sempre pelo mesmo diálogo de confirmação da casca.
// Para os comandos que o vigia só aplica depois de confirmados por outro canal (Telegram ou
// terminal), o diálogo avisa isso antes, e a tela mostra na hora o aviso de "Pedido guardado".

import { TEXTO_AGUARDANDO } from './casca.js';

export const COMANDO_CONFIRMAR = 'sudo guardiao painel-confirmar';

/** O comando precisa de confirmação por outro canal? Sem catálogo, na dúvida, sim. */
export function precisaConfirmacao(estado, comando) {
  const c = estado.catalogo && estado.catalogo.comandos && estado.catalogo.comandos[comando];
  return c ? c.confirmacao === true : true;
}

/** Título do comando no catálogo. */
export function tituloDoComando(estado, comando) {
  const c = estado.catalogo && estado.catalogo.comandos && estado.catalogo.comandos[comando];
  return (c && c.titulo) || comando;
}

/**
 * Abre o diálogo e, se o dono aceitar, deixa o pedido.
 * opcoes: {titulo, frase (o que vai acontecer), confirmar (rótulo do botão), tipo: 'perigo'|'primario', icone}
 * Devolve o id do pedido, ou null.
 */
export async function pedirComConfirmacao(ctx, comando, argumentos, opcoes) {
  const comConfirmacao = precisaConfirmacao(ctx.estado, comando);
  const paragrafos = [opcoes.frase];
  if (comConfirmacao) {
    paragrafos.push('Por segurança, nada muda na hora: o Guardião vai pedir a confirmação pelo Telegram, com um '
      + 'código. Sem Telegram, confirme no terminal do servidor com:');
  }
  const ok = await ctx.confirmar({
    titulo: opcoes.titulo,
    icone: opcoes.icone || 'alerta',
    paragrafos,
    comando: comConfirmacao ? COMANDO_CONFIRMAR : null,
    confirmar: opcoes.confirmar,
    tipo: opcoes.tipo || 'primario',
  });
  if (!ok) return null;
  const id = await ctx.pedir(comando, argumentos);
  if (id && comConfirmacao) ctx.avisar('aviso', 'Pedido guardado', TEXTO_AGUARDANDO);
  return id;
}
