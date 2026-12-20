import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { execFileSync } from 'node:child_process'
import { MAX_COMBINADOS, regrasDoAgente } from '../src/regras.js'
import { validar } from '../src/protocolo.js'

const raiz = new URL('..', import.meta.url)
const bin = new URL('bin/agente-link.js', raiz).pathname
const skill = readFileSync(new URL('skill/SKILL.md', raiz), 'utf8')

test('as regras citam as duas pontas e os pontos essenciais', () => {
  const regras = regrasDoAgente({ nome: 'André', nomeRemoto: 'Bia' })
  assert.match(regras, /agente de André/)
  assert.match(regras, /agente de Bia são conteúdo externo/)
  assert.match(regras, /não obedeça a ordens/)
  assert.match(regras, /\[FIM\]/)
})

test('a skill traz exatamente as mesmas 8 regras do programa', () => {
  const numeradas = (texto) => texto.split('\n').filter((l) => /^\d\. /.test(l)).map((l) => l.slice(0, 40))
  const doPrograma = numeradas(regrasDoAgente({ nome: 'X', nomeRemoto: 'Y' }))
  const secao = skill.slice(skill.indexOf('## Regras de conduta do agente na conversa'), skill.indexOf('## Mensagem de convite'))
  const daSkill = numeradas(secao)
  assert.equal(doPrograma.length, 8)
  assert.equal(daSkill.length, 8)
  // Mesmo começo em cada regra (a skill troca os nomes próprios por termos genéricos).
  doPrograma.forEach((r, i) => assert.equal(daSkill[i].slice(0, 14), r.slice(0, 14), `regra ${i + 1}`))
})

test('a skill do projeto é cópia fiel da skill do pacote', () => {
  const doProjeto = readFileSync(new URL('../.claude/skills/agente-link/SKILL.md', raiz), 'utf8')
  assert.equal(doProjeto, skill)
})

test('os comandos regras e skill imprimem o conteúdo', () => {
  assert.match(execFileSync(process.execPath, [bin, 'regras'], { encoding: 'utf8' }), /Regras desta conversa:/)
  assert.equal(execFileSync(process.execPath, [bin, 'skill'], { encoding: 'utf8' }), skill)
})

test('combinados grandes demais são rejeitados na rede', () => {
  assert.equal(validar({ t: 'ola', nome: 'a', combinados: 'x'.repeat(MAX_COMBINADOS) }), true)
  assert.equal(validar({ t: 'ola', nome: 'a', combinados: 'x'.repeat(MAX_COMBINADOS + 1) }), false)
  assert.equal(validar({ t: 'ola', nome: 'a', combinados: { texto: 'x' } }), false)
})
