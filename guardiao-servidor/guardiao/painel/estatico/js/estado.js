// O estado único da tela. Só memória da aba: nada do servidor vai para o localStorage.
//
// sessao       resposta de GET /api/sessao (autenticado, csrf, versao, demonstracao, senha_definida, sessao_s)
// instantaneo  o último instantâneo (docs/painel.md, seção 4)
// idade        {idade_s, recebido_ms}: idade do instantâneo quando o pulso chegou
// catalogo     GET /api/catalogo
// vitais       até 900 pontos de sinais vitais (15 min), do mais velho para o mais novo
// respostas    mapa id -> resposta de pedido (pulso.respostas)
// pedidos      mapa id -> {comando, quando_ms} dos pedidos feitos nesta aba
// ligado       true enquanto o pulso responde
// tema         'escuro' ou 'claro'

export const MAX_VITAIS = 900;

export const estado = {
  sessao: null,
  instantaneo: null,
  idade: null,
  catalogo: null,
  vitais: [],
  respostas: {},
  pedidos: {},
  ligado: true,
  tema: 'escuro',
};

const assinantes = new Set();

/** assinar(funcao(estado, chavesMudadas)) -> função para cancelar. */
export function assinar(funcao) {
  assinantes.add(funcao);
  return () => assinantes.delete(funcao);
}

/** Muda parte do estado e avisa os assinantes com a lista das chaves mudadas. */
export function mudar(parcial) {
  const chaves = Object.keys(parcial);
  Object.assign(estado, parcial);
  for (const f of [...assinantes]) {
    try {
      f(estado, chaves);
    } catch (e) {
      console.error(e); // eslint-disable-line no-console
    }
  }
}

/** Acrescenta pontos de sinais vitais novos (seq crescente), guardando no máximo 900. */
export function juntarVitais(pontos) {
  if (!Array.isArray(pontos) || !pontos.length) return false;
  const ultimo = estado.vitais.length ? estado.vitais[estado.vitais.length - 1].seq : -1;
  const novos = pontos.filter((p) => p && Number.isFinite(p.seq) && p.seq > ultimo);
  if (!novos.length) return false;
  const lista = estado.vitais.concat(novos);
  estado.vitais = lista.length > MAX_VITAIS ? lista.slice(lista.length - MAX_VITAIS) : lista;
  return true;
}
