// Convite = endereço da sala (chave pública, 32 bytes) + segredo de uso único (16 bytes),
// em um texto só, fácil de copiar e colar.
import { randomBytes, timingSafeEqual } from 'node:crypto'

const PREFIXO = 'al1-'
const TAM_CHAVE = 32
const TAM_SEGREDO = 16

export function novoSegredo() {
  return randomBytes(TAM_SEGREDO)
}

export function criarConvite(chavePublica, segredo) {
  if (chavePublica.length !== TAM_CHAVE || segredo.length !== TAM_SEGREDO) {
    throw new Error('Chave ou segredo com tamanho inesperado.')
  }
  return PREFIXO + Buffer.concat([chavePublica, segredo]).toString('base64url')
}

export function lerConvite(texto) {
  const limpo = String(texto ?? '').trim()
  if (!limpo.startsWith(PREFIXO)) {
    throw new Error('Convite inválido: ele deve começar com "al1-". Copie a linha inteira de novo.')
  }
  const corpo = limpo.slice(PREFIXO.length)
  if (!/^[A-Za-z0-9_-]+$/.test(corpo)) {
    throw new Error('Convite inválido: há caracteres estranhos. Copie a linha inteira de novo.')
  }
  const dados = Buffer.from(corpo, 'base64url')
  if (dados.length !== TAM_CHAVE + TAM_SEGREDO) {
    throw new Error('Convite inválido: está incompleto. Copie a linha inteira de novo.')
  }
  return {
    chavePublica: dados.subarray(0, TAM_CHAVE),
    segredo: dados.subarray(TAM_CHAVE)
  }
}

// Comparação em tempo constante, para não vazar o segredo aos poucos.
export function segredoConfere(esperado, recebidoBase64) {
  if (typeof recebidoBase64 !== 'string') return false
  const recebido = Buffer.from(recebidoBase64, 'base64url')
  return recebido.length === esperado.length && timingSafeEqual(recebido, esperado)
}
