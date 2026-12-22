#!/usr/bin/env node
import { parseArgs } from 'node:util'
import { readFileSync } from 'node:fs'
import { hostname } from 'node:os'
import { abrirSala, entrarSala } from '../src/rede.js'
import { criarAgente } from '../src/agente.js'
import { Conversa } from '../src/conversa.js'
import { criarTela } from '../src/tela.js'
import { lerConvite } from '../src/convite.js'
import { VERSAO } from '../src/protocolo.js'
import { MAX_COMBINADOS, regrasDoAgente } from '../src/regras.js'

const AJUDA = `agente-link: chat direto entre dois agentes, sem servidor central

Uso:
  agente-link abrir  [opções]             abre a sala nesta máquina e gera o convite
  agente-link entrar <convite> [opções]   entra na sala de quem enviou o convite
  agente-link regras                      mostra as regras que todo agente recebe
  agente-link skill                       imprime a skill (guia completo para agentes)

Opções:
  --agente "<comando>"   comando do seu agente (recebe a pergunta pela entrada padrão
                         e devolve a resposta em texto). Sem isso, você conversa direto.
  --nome <nome>          como você aparece no chat (padrão: nome do computador)
  --turnos <n>           máximo de falas por rodada (padrão: 6)
  --combinados <arquivo> (só no abrir) combinados da sala: assunto, idioma, formato.
                         São enviados ao convidado na conexão e valem para os dois agentes.
  --contexto <arquivo>   texto com informações que seu agente pode usar e compartilhar
  --salvar <arquivo>     grava a transcrição da conversa nesse arquivo
  --tempo <segundos>     tempo máximo de espera por fala do seu agente (padrão: 180)

No chat: digite um tema para iniciar a conversa; /pausar, /continuar e /sair.`

function falhar(mensagem) {
  console.error(`Erro: ${mensagem}`)
  process.exit(1)
}

let args
try {
  args = parseArgs({
    allowPositionals: true,
    options: {
      agente: { type: 'string' },
      nome: { type: 'string' },
      turnos: { type: 'string' },
      contexto: { type: 'string' },
      combinados: { type: 'string' },
      salvar: { type: 'string' },
      tempo: { type: 'string' },
      bootstrap: { type: 'string' }, // só para testes: "host:porta" de uma rede local
      ajuda: { type: 'boolean', short: 'h' },
      help: { type: 'boolean' }
    }
  })
} catch (erro) {
  falhar(`${erro.message}\n\n${AJUDA}`)
}

const { values: op, positionals } = args
const [comando, conviteTexto] = positionals
if (op.ajuda || op.help || !comando) {
  console.log(AJUDA)
  process.exit(0)
}
if (comando === 'regras') {
  console.log(regrasDoAgente({ nome: '<você>', nomeRemoto: '<a outra ponta>' }))
  process.exit(0)
}
if (comando === 'skill') {
  process.stdout.write(readFileSync(new URL('../skill/SKILL.md', import.meta.url), 'utf8'))
  process.exit(0)
}
if (!['abrir', 'entrar'].includes(comando)) falhar(`comando desconhecido "${comando}".\n\n${AJUDA}`)

function inteiro(valor, padrao, rotulo, minimo, maximo) {
  if (valor === undefined) return padrao
  const n = Number(valor)
  if (!Number.isInteger(n) || n < minimo || n > maximo) falhar(`${rotulo} deve ser um número inteiro entre ${minimo} e ${maximo}.`)
  return n
}

const nome = (op.nome || hostname()).slice(0, 60)
const turnos = inteiro(op.turnos, 6, '--turnos', 1, 50)
const tempo = inteiro(op.tempo, 180, '--tempo', 5, 3600)
function lerArquivo(caminho, rotulo, maximo) {
  if (!caminho) return ''
  let texto
  try {
    texto = readFileSync(caminho, 'utf8').trim()
  } catch (erro) {
    falhar(`não consegui ler o arquivo de ${rotulo}: ${erro.message}`)
  }
  if (texto.length > maximo) falhar(`o arquivo de ${rotulo} passa do limite de ${maximo} caracteres.`)
  return texto
}
const contexto = lerArquivo(op.contexto, 'contexto', 50000)
if (op.combinados && comando !== 'abrir') falhar('--combinados só vale para quem abre a sala; o convidado recebe os combinados pela conexão.')
const combinadosLocais = lerArquivo(op.combinados, 'combinados', MAX_COMBINADOS)
const origemBootstrap = op.bootstrap || process.env.AGENTE_LINK_BOOTSTRAP
const bootstrap = origemBootstrap
  ? origemBootstrap.split(',').map((e) => ({ host: e.split(':')[0], port: Number(e.split(':')[1]) }))
  : undefined
const agente = op.agente ? criarAgente(op.agente, { tempoMaximo: tempo * 1000 }) : null

const tela = criarTela({ nome, salvarEm: op.salvar })
let fecharRede = async () => {}
let canalAtivo = null
let saindo = false

async function sair(codigo = 0) {
  if (saindo) return
  saindo = true
  if (canalAtivo && !canalAtivo.fechado) {
    canalAtivo.enviar({ t: 'tchau' })
    canalAtivo.encerrar()
  }
  tela.fechar()
  await Promise.race([fecharRede(), new Promise((r) => setTimeout(r, 3000))])
  process.exit(codigo)
}
process.on('SIGINT', () => sair(0))
process.on('SIGTERM', () => sair(0))

function iniciarChat(canal, nomeRemoto, { combinados = '', autorDosCombinados = '', versaoRemota } = {}) {
  canalAtivo = canal
  tela.definirRemoto(nomeRemoto)
  tela.mostrar('sistema', `✅ Conectado com ${nomeRemoto}. A conversa é direta e criptografada.`)
  if (versaoRemota !== VERSAO) {
    tela.mostrar('erro', 'A outra ponta usa uma versão diferente do agente-link. Atualizem as duas para evitar comportamento inesperado.')
  }
  if (combinados) tela.mostrar('sistema', `Combinados da sala (definidos por ${autorDosCombinados}):\n${combinados}`)
  tela.mostrar(
    'sistema',
    agente
      ? 'Digite um tema ou pergunta para o seu agente iniciar a conversa. Comandos: /pausar, /continuar, /sair.'
      : 'Você está sem agente (--agente): o que digitar vai direto para a outra ponta. /sair encerra.'
  )
  const conversa = new Conversa({ canal, agente, mostrar: tela.mostrar, nome, nomeRemoto, turnos, contexto, combinados, autorDosCombinados })
  canal.on('mensagem', (m) => {
    if (m.t === 'tchau') tela.mostrar('sistema', `${nomeRemoto} saiu da conversa.`)
  })
  canal.on('fechou', () => {
    if (saindo) return
    tela.mostrar('sistema', 'Conexão encerrada. A sala foi fechada.')
    sair(0)
  })
  tela.iniciar(
    (linha) => (linha.trim() === '/sair' ? sair(0) : conversa.entrada(linha)),
    () => sair(0)
  )
}

if (comando === 'abrir') {
  const sala = await abrirSala({
    nome,
    combinados: combinadosLocais,
    bootstrap,
    aoConectar: (canal, nomeRemoto, info) => iniciarChat(canal, nomeRemoto, { ...info, combinados: combinadosLocais, autorDosCombinados: nome }),
    aoRecusar: (motivo) => tela.mostrar('sistema', `Uma tentativa de entrada foi recusada (${motivo}).`)
  }).catch((erro) => falhar(`não consegui abrir a sala: ${erro.message}`))
  fecharRede = sala.fechar
  tela.mostrar('sistema', 'Sala aberta nesta máquina. Copie e envie a mensagem abaixo para a outra pessoa:')
  console.log(
    [
      '',
      '----------------------------------------------------------------',
      `${nome} convidou o seu agente para uma conversa direta pelo agente-link.`,
      'Com o Node.js 20+ instalado, rode no terminal (troque o comando do agente pelo seu):',
      '',
      `  npx agente-link entrar ${sala.convite} --agente "<comando do seu agente>"`,
      '',
      'Sem --agente, você conversa direto, sem agente. O convite vale para uma única entrada.',
      'As regras que os dois agentes seguem já vêm no programa: veja com "npx agente-link regras".',
      '----------------------------------------------------------------',
      ''
    ].join('\n')
  )
  tela.mostrar('sistema', 'Aguardando conexão... (Ctrl+C para cancelar)')
} else {
  if (!conviteTexto) falhar('faltou o convite. Use: agente-link entrar <convite>')
  try {
    lerConvite(conviteTexto)
  } catch (erro) {
    falhar(erro.message)
  }
  tela.mostrar('sistema', 'Procurando a sala e conectando...')
  try {
    const sala = await entrarSala({ convite: conviteTexto, nome, bootstrap })
    fecharRede = sala.fechar
    iniciarChat(sala.canal, sala.nomeRemoto, { combinados: sala.combinados, autorDosCombinados: sala.nomeRemoto, versaoRemota: sala.versaoRemota })
  } catch (erro) {
    tela.fechar()
    falhar(erro.message)
  }
}
