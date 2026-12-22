// Conexão direta entre as duas máquinas pela rede distribuída hyperdht.
// A rede só ajuda as pontas a se acharem; a conversa vai direto e criptografada.
import DHT from 'hyperdht'
import { Canal, VERSAO } from './protocolo.js'
import { criarConvite, lerConvite, novoSegredo, segredoConfere } from './convite.js'

const ESPERA_APRESENTACAO = 15000
const ESPERA_CONEXAO = 45000

// Em uso normal não há opções: o nó usa a rede pública. `bootstrap` aponta para uma
// rede própria (usado nos testes); se ela for local, o nó também fica só no endereço local.
function novoNo(bootstrap) {
  if (!bootstrap) return new DHT()
  const local = bootstrap.every((b) => b.host === '127.0.0.1' || b.host === 'localhost')
  return new DHT(local ? { bootstrap, host: '127.0.0.1' } : { bootstrap })
}

// Anfitrião: abre a sala e espera um único convidado com o segredo certo.
export async function abrirSala({ nome, combinados = '', bootstrap, aoConectar, aoRecusar = () => {} }) {
  const dht = novoNo(bootstrap)
  const par = DHT.keyPair() // chave descartável: vale só para esta sala
  const segredo = novoSegredo()
  const servidor = dht.createServer()
  let ocupada = false

  servidor.on('connection', (socket) => {
    const canal = new Canal(socket)
    const recusar = (motivo) => {
      canal.enviar({ t: 'recusa', motivo })
      canal.encerrar()
      aoRecusar(motivo)
    }
    const prazo = setTimeout(() => canal.destruir(), ESPERA_APRESENTACAO)
    canal.once('fechou', () => clearTimeout(prazo))
    canal.once('mensagem', (m) => {
      clearTimeout(prazo)
      if (m.t !== 'ola' || !segredoConfere(segredo, m.segredo)) return recusar('convite inválido')
      if (ocupada) return recusar('a sala já recebeu um convidado')
      ocupada = true
      canal.enviar({ t: 'ola', nome, versao: VERSAO, ...(combinados ? { combinados } : {}) })
      aoConectar(canal, m.nome, { versaoRemota: m.versao })
    })
  })

  await servidor.listen(par)

  return {
    convite: criarConvite(par.publicKey, segredo),
    async fechar() {
      await servidor.close().catch(() => {})
      await dht.destroy().catch(() => {})
    }
  }
}

// Convidado: disca para a sala do convite e se apresenta.
export async function entrarSala({ convite, nome, bootstrap }) {
  const { chavePublica, segredo } = lerConvite(convite)
  const dht = novoNo(bootstrap)
  const socket = dht.connect(chavePublica)
  const canal = new Canal(socket)
  const fechar = async () => {
    canal.destruir()
    await dht.destroy().catch(() => {})
  }

  try {
    const ola = await new Promise((resolve, reject) => {
      const prazo = setTimeout(
        () => reject(new Error('Não foi possível achar a sala. Confira se o anfitrião está com ela aberta e tente de novo.')),
        ESPERA_CONEXAO
      )
      socket.once('open', () => {
        canal.enviar({ t: 'ola', nome, segredo: segredo.toString('base64url'), versao: VERSAO })
      })
      canal.once('mensagem', (m) => {
        clearTimeout(prazo)
        if (m.t === 'ola') resolve(m)
        else reject(new Error(`O anfitrião recusou a entrada: ${m.motivo || 'sem motivo informado'}.`))
      })
      canal.once('fechou', () => {
        clearTimeout(prazo)
        reject(new Error('Não foi possível conectar à sala. Ela pode estar fechada ou a rede pode estar bloqueando a conexão direta.'))
      })
    })
    return { canal, nomeRemoto: ola.nome, combinados: ola.combinados || '', versaoRemota: ola.versao, fechar }
  } catch (erro) {
    await fechar()
    throw erro
  }
}
