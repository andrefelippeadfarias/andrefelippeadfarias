// Formatos de texto para o dono: datas, idades, prazos, bytes, taxas e plurais.
// Tudo em português do Brasil. Nenhuma função aqui mexe na tela.

// Diferença entre o relógio do servidor e o do navegador, em milissegundos.
// O pulso traz "agora" do servidor; principal.js chama ajustarRelogio com ele.
let desvioMs = 0;

export function ajustarRelogio(agoraIso) {
  const ms = Date.parse(agoraIso);
  if (Number.isFinite(ms)) desvioMs = ms - Date.now();
}

/** Agora, em milissegundos, no relógio do servidor. */
export function agoraMs() {
  return Date.now() + desvioMs;
}

/** Instante ISO (ou milissegundos) para milissegundos; NaN se não der. */
export function emMs(valor) {
  if (typeof valor === 'number') return valor;
  if (typeof valor !== 'string') return NaN;
  return Date.parse(valor);
}

function dois(n) {
  return String(n).padStart(2, '0');
}

/** "11/12 09:15", na hora local do navegador. */
export function data(valor) {
  const ms = emMs(valor);
  if (!Number.isFinite(ms)) return '—';
  const d = new Date(ms);
  return `${dois(d.getDate())}/${dois(d.getMonth() + 1)} ${dois(d.getHours())}:${dois(d.getMinutes())}`;
}

/** "09:15", hora local. */
export function hora(valor) {
  const ms = emMs(valor);
  if (!Number.isFinite(ms)) return '—';
  const d = new Date(ms);
  return `${dois(d.getHours())}:${dois(d.getMinutes())}`;
}

/** Duração curta: "40 s", "3 min", "2 h 10 min", "3 dias". */
export function duracao(segundos) {
  const s = Math.max(0, Math.round(segundos));
  if (s < 60) return `${s} s`;
  const min = Math.floor(s / 60);
  if (min < 60) return `${min} min`;
  const h = Math.floor(min / 60);
  if (h < 48) return min % 60 ? `${h} h ${min % 60} min` : `${h} h`;
  return `${Math.floor(h / 24)} dias`;
}

/** "há 3 min" a partir de um instante; "agora" para menos de 5 s. */
export function idade(valor) {
  const ms = emMs(valor);
  if (!Number.isFinite(ms)) return '—';
  return idadeSegundos((agoraMs() - ms) / 1000);
}

export function idadeSegundos(segundos) {
  if (!Number.isFinite(segundos)) return '—';
  if (segundos < 5) return 'agora';
  return `há ${duracao(segundos)}`;
}

/** Contagem regressiva até um instante: "em 12 min 05 s"; "vencido" quando passou. */
export function regressiva(valor) {
  const ms = emMs(valor);
  if (!Number.isFinite(ms)) return 'sem prazo';
  return regressivaSegundos((ms - agoraMs()) / 1000);
}

export function regressivaSegundos(segundos) {
  const s = Math.floor(segundos);
  if (!Number.isFinite(s)) return 'sem prazo';
  if (s <= 0) return 'vencendo agora';
  if (s < 60) return `em ${s} s`;
  const min = Math.floor(s / 60);
  if (min < 60) return `em ${min} min ${dois(s % 60)} s`;
  const h = Math.floor(min / 60);
  if (h < 48) return `em ${h} h ${dois(min % 60)} min`;
  return `em ${Math.floor(h / 24)} dias`;
}

const NUMERO = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 1 });
const INTEIRO = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 0 });

export function numero(n, casas = 1) {
  if (!Number.isFinite(n)) return '—';
  return casas === 0 ? INTEIRO.format(n) : NUMERO.format(n);
}

const UNIDADES = ['B', 'KB', 'MB', 'GB', 'TB'];

/** Bytes para texto: "1,2 GB". */
export function bytes(n) {
  if (!Number.isFinite(n)) return '—';
  let v = Math.abs(n);
  let i = 0;
  while (v >= 1024 && i < UNIDADES.length - 1) {
    v /= 1024;
    i += 1;
  }
  return `${NUMERO.format(v)} ${UNIDADES[i]}`;
}

/** Taxa em bytes por segundo: "1,2 MB/s". */
export function taxa(bps) {
  if (!Number.isFinite(bps)) return '—';
  return `${bytes(bps)}/s`;
}

/** "12,5%". */
export function porcentagem(n) {
  if (!Number.isFinite(n)) return '—';
  return `${NUMERO.format(n)}%`;
}

/** plural(3, 'evento', 'eventos') -> "3 eventos". */
export function plural(n, singular, varios) {
  return `${INTEIRO.format(n)} ${n === 1 ? singular : varios}`;
}

export const NOME_GRAVIDADE = {
  info: 'Informação', baixa: 'Baixa', media: 'Média', alta: 'Alta', critica: 'Crítica',
};

export const NOME_MODO = {
  observar: 'OBSERVAR', proteger: 'PROTEGER', contencao: 'CONTENÇÃO', parado: 'PARADO',
};
