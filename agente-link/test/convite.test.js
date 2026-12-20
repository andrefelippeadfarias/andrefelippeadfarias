import test from 'node:test'
import assert from 'node:assert/strict'
import { randomBytes } from 'node:crypto'
import { criarConvite, lerConvite, novoSegredo, segredoConfere } from '../src/convite.js'

test('convite vai e volta sem perder nada', () => {
  const chave = randomBytes(32)
  const segredo = novoSegredo()
  const convite = criarConvite(chave, segredo)
  assert.match(convite, /^al1-[A-Za-z0-9_-]+$/)
  const lido = lerConvite(`  ${convite}\n`)
  assert.deepEqual(lido.chavePublica, chave)
  assert.deepEqual(lido.segredo, segredo)
})

test('convites inválidos são rejeitados com mensagem clara', () => {
  const bom = criarConvite(randomBytes(32), novoSegredo())
  for (const ruim of ['', 'qualquer coisa', 'al1-', 'al1-abc', bom.slice(0, -5), bom + 'AAAA', 'al1-@@@@', null]) {
    assert.throws(() => lerConvite(ruim), /Convite inválido/)
  }
})

test('segredo só confere quando é exatamente o mesmo', () => {
  const segredo = novoSegredo()
  assert.equal(segredoConfere(segredo, segredo.toString('base64url')), true)
  assert.equal(segredoConfere(segredo, novoSegredo().toString('base64url')), false)
  assert.equal(segredoConfere(segredo, 'curto'), false)
  assert.equal(segredoConfere(segredo, undefined), false)
  assert.equal(segredoConfere(segredo, 12345), false)
})
