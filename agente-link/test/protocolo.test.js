import test from 'node:test'
import assert from 'node:assert/strict'
import { Decodificador, MAX_LINHA, MAX_TEXTO, limitarTexto, validar } from '../src/protocolo.js'

const linha = (m) => Buffer.from(JSON.stringify(m) + '\n')

test('decodifica mensagens mesmo quando chegam em pedaços', () => {
  const dec = new Decodificador()
  const tudo = Buffer.concat([linha({ t: 'msg', texto: 'olá, tudo bem? ção' }), linha({ t: 'fim', motivo: 'x' })])
  const recebidas = []
  for (let i = 0; i < tudo.length; i += 7) recebidas.push(...dec.alimentar(tudo.subarray(i, i + 7)))
  assert.deepEqual(recebidas, [{ t: 'msg', texto: 'olá, tudo bem? ção' }, { t: 'fim', motivo: 'x' }])
})

test('rejeita lixo, tipos desconhecidos e mensagens grandes demais', () => {
  assert.throws(() => new Decodificador().alimentar(Buffer.from('isto não é json\n')), /ilegível/)
  assert.throws(() => new Decodificador().alimentar(linha({ t: 'executar', cmd: 'rm -rf' })), /inesperado/)
  assert.throws(() => new Decodificador().alimentar(linha({ t: 'msg', texto: '' })), /inesperado/)
  assert.throws(() => new Decodificador().alimentar(linha([1, 2])), /inesperado/)
  assert.throws(() => new Decodificador().alimentar(Buffer.alloc(MAX_LINHA + 10, 97)), /tamanho/)
  assert.throws(() => new Decodificador().alimentar(linha({ t: 'msg', texto: 'a'.repeat(MAX_LINHA) })), /tamanho/)
})

test('validar e limitarTexto', () => {
  assert.equal(validar({ t: 'ola', nome: 'André' }), true)
  assert.equal(validar({ t: 'ola', nome: 'x'.repeat(61) }), false)
  assert.equal(validar({ t: 'ola' }), false)
  assert.equal(validar(null), false)
  assert.equal(limitarTexto('curto'), 'curto')
  const cortado = limitarTexto('a'.repeat(MAX_TEXTO + 500))
  assert.ok(cortado.length < MAX_TEXTO + 100)
  assert.match(cortado, /cortada/)
})
