// Chat no terminal: mostra a conversa ao vivo e lê o que o dono digita.
import readline from 'node:readline'
import { appendFileSync } from 'node:fs'

export function criarTela({ nome, nomeRemoto = 'outra ponta', salvarEm = null, entrada = process.stdin, saida = process.stdout }) {
  const cores = saida.isTTY
  const pintar = (codigo, texto) => (cores ? `\x1b[${codigo}m${texto}\x1b[0m` : texto)
  const rl = readline.createInterface({ input: entrada, output: saida, prompt: '> ' })
  // No terminal, o readline captura o Ctrl+C; repassamos para o encerramento normal.
  rl.on('SIGINT', () => process.emit('SIGINT'))
  let remoto = nomeRemoto
  let comPrompt = false

  function escrever(linha) {
    if (cores) {
      readline.clearLine(saida, 0)
      readline.cursorTo(saida, 0)
    }
    saida.write(linha + '\n')
    if (comPrompt) rl.prompt(true)
  }

  function mostrar(tipo, texto) {
    const formatos = {
      local: () => `${pintar('1;36', `[agente de ${nome}]`)} ${texto}`,
      remoto: () => `${pintar('1;35', `[agente de ${remoto}]`)} ${texto}`,
      resumo: () => `${pintar('1;32', '[resumo para você]')} ${texto}`,
      erro: () => pintar('31', `! ${texto}`),
      status: () => pintar('2', `… ${texto}`),
      sistema: () => pintar('33', `• ${texto}`)
    }
    escrever((formatos[tipo] || formatos.sistema)())
    if (salvarEm && ['local', 'remoto', 'resumo'].includes(tipo)) {
      const quem = tipo === 'local' ? nome : tipo === 'remoto' ? remoto : 'resumo'
      appendFileSync(salvarEm, `[${new Date().toISOString()}] ${quem}: ${texto}\n`)
    }
  }

  return {
    mostrar,
    definirRemoto(n) {
      remoto = n
    },
    // Começa a aceitar digitação; chama aoDigitar(linha) a cada Enter.
    iniciar(aoDigitar, aoSair) {
      comPrompt = true
      rl.on('line', (linha) => {
        Promise.resolve(aoDigitar(linha)).finally(() => comPrompt && rl.prompt())
      })
      rl.on('close', aoSair)
      rl.prompt()
    },
    fechar() {
      comPrompt = false
      rl.close()
    }
  }
}
