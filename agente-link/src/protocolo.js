// Mensagens em JSON, uma por linha, sobre a conexão criptografada.
//   ola    { nome, versao, segredo?, combinados? }   apresentação: o convidado manda o segredo
//                                  do convite; o anfitrião pode mandar os combinados da sala
//   recusa { motivo }              o anfitrião não aceitou a entrada
//   msg    { texto, autor, turno, fim, limite }   fala de um agente (ou do dono, no modo sem agente)
//   fim    { motivo }              encerra a rodada de conversa
//   tchau  {}                      a ponta está saindo
import { EventEmitter } from 'node:events'
import { MAX_COMBINADOS } from './regras.js'

export const VERSAO = 1
export const MAX_LINHA = 64 * 1024 // bytes por mensagem na rede
export const MAX_TEXTO = 16000 // caracteres por fala
const TIPOS = new Set(['ola', 'recusa', 'msg', 'fim', 'tchau'])

export function limitarTexto(texto) {
  const t = String(texto)
  return t.length > MAX_TEXTO ? t.slice(0, MAX_TEXTO) + '\n[mensagem cortada pelo limite de tamanho]' : t
}

export function validar(m) {
  if (!m || typeof m !== 'object' || Array.isArray(m) || !TIPOS.has(m.t)) return false
  if (m.t === 'ola') {
    const combinadosOk = m.combinados === undefined || (typeof m.combinados === 'string' && m.combinados.length <= MAX_COMBINADOS)
    return typeof m.nome === 'string' && m.nome.length <= 60 && combinadosOk
  }
  if (m.t === 'msg') return typeof m.texto === 'string' && m.texto.length > 0
  return true
}

// Junta os pedaços que chegam da rede e devolve as mensagens completas.
export class Decodificador {
  #resto = Buffer.alloc(0)

  alimentar(pedaco) {
    this.#resto = Buffer.concat([this.#resto, pedaco])
    const mensagens = []
    let fimLinha
    while ((fimLinha = this.#resto.indexOf(10)) !== -1) {
      const linha = this.#resto.subarray(0, fimLinha)
      this.#resto = this.#resto.subarray(fimLinha + 1)
      if (linha.length > MAX_LINHA) throw new Error('Mensagem acima do tamanho permitido.')
      if (linha.length === 0) continue
      let m
      try {
        m = JSON.parse(linha.toString('utf8'))
      } catch {
        throw new Error('Mensagem ilegível recebida.')
      }
      if (!validar(m)) throw new Error('Mensagem em formato inesperado.')
      mensagens.push(m)
    }
    if (this.#resto.length > MAX_LINHA) throw new Error('Mensagem acima do tamanho permitido.')
    return mensagens
  }
}

// Canal de mensagens sobre uma conexão. Eventos: 'mensagem' (m) e 'fechou' (motivo).
export class Canal extends EventEmitter {
  #socket
  #fechado = false

  constructor(socket) {
    super()
    this.#socket = socket
    const dec = new Decodificador()
    socket.on('data', (pedaco) => {
      let mensagens
      try {
        mensagens = dec.alimentar(pedaco)
      } catch (erro) {
        this.#fechar(erro.message)
        socket.destroy()
        return
      }
      for (const m of mensagens) this.emit('mensagem', m)
    })
    socket.on('error', () => {}) // o fechamento é tratado em 'close'
    socket.on('close', () => this.#fechar('a conexão foi encerrada'))
  }

  get fechado() {
    return this.#fechado
  }

  enviar(m) {
    if (this.#fechado) return false
    this.#socket.write(JSON.stringify(m) + '\n')
    return true
  }

  encerrar() {
    if (this.#fechado) return
    this.#socket.end()
  }

  destruir() {
    this.#socket.destroy()
  }

  #fechar(motivo) {
    if (this.#fechado) return
    this.#fechado = true
    this.emit('fechou', motivo)
  }
}
