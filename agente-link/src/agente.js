// Adaptador genérico de agente: qualquer programa de linha de comando que leia
// a pergunta pela entrada padrão e escreva a resposta na saída padrão.
import { spawn } from 'node:child_process'

const MAX_SAIDA = 200 * 1024

// `comando` é escrito pelo dono da máquina. O texto que vem da outra ponta
// nunca entra no comando: vai somente pela entrada padrão.
export function criarAgente(comando, { tempoMaximo = 180000 } = {}) {
  return function perguntar(pergunta, { signal } = {}) {
    return new Promise((resolve, reject) => {
      const filho = spawn(comando, { shell: true, stdio: ['pipe', 'pipe', 'pipe'], signal })
      let saida = ''
      let erros = ''
      let estourou = false
      const prazo = setTimeout(() => {
        estourou = true
        filho.kill('SIGKILL')
      }, tempoMaximo)

      filho.stdout.on('data', (d) => {
        if (saida.length < MAX_SAIDA) saida += d
      })
      filho.stderr.on('data', (d) => {
        if (erros.length < 4000) erros += d
      })
      filho.stdin.on('error', () => {}) // o agente pode fechar a entrada antes da hora
      filho.on('error', (erro) => {
        clearTimeout(prazo)
        reject(erro.name === 'AbortError' ? new Error('Resposta cancelada.') : new Error(`Não consegui iniciar o agente: ${erro.message}`))
      })
      filho.on('close', (codigo) => {
        clearTimeout(prazo)
        const texto = saida.trim()
        if (estourou) return reject(new Error(`O agente não respondeu em ${Math.round(tempoMaximo / 1000)} segundos.`))
        if (codigo !== 0) return reject(new Error(`O agente terminou com erro (código ${codigo}). ${erros.trim().slice(0, 300)}`.trim()))
        if (!texto) return reject(new Error('O agente não devolveu nenhuma resposta.'))
        resolve(texto)
      })
      filho.stdin.end(pergunta)
    })
  }
}
