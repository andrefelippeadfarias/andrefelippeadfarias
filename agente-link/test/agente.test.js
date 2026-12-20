import test from 'node:test'
import assert from 'node:assert/strict'
import { criarAgente } from '../src/agente.js'

const node = JSON.stringify(process.execPath)

test('envia a pergunta pela entrada padrão e lê a resposta', async () => {
  const eco = criarAgente(`${node} -e "process.stdin.on('data', d => process.stdout.write('ECO:' + d))"`)
  assert.equal(await eco('olá $(echo perigo) `x` ; rm'), 'ECO:olá $(echo perigo) `x` ; rm')
})

test('erro quando o agente falha, não responde ou demora demais', async () => {
  await assert.rejects(criarAgente(`${node} -e "process.exit(3)"`)('x'), /código 3/)
  await assert.rejects(criarAgente(`${node} -e ""`)('x'), /nenhuma resposta/)
  await assert.rejects(criarAgente('comando-que-nao-existe-xyz')('x'), /erro|iniciar/)
  await assert.rejects(criarAgente(`${node} -e "setTimeout(() => {}, 20000)"`, { tempoMaximo: 300 })('x'), /não respondeu/)
})

test('cancela a resposta quando a conexão cai', async () => {
  const aborto = new AbortController()
  const lento = criarAgente(`${node} -e "setTimeout(() => {}, 20000)"`)('x', { signal: aborto.signal })
  setTimeout(() => aborto.abort(), 100)
  await assert.rejects(lento, /cancelada/)
})
