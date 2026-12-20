// Gráficos desenhados à mão em <canvas>: linha, barras empilhadas e anel.
// Nítidos em telas de alta densidade (devicePixelRatio). Cores só pelas variáveis CSS (seção 13).
// Cada canvas guarda o último pedido de desenho; o ResizeObserver redesenha só quando o tamanho muda,
// e redesenharTodos() serve para a troca de tema.

const vivos = new Map(); // canvas -> {desenhar, largura, altura}
const observador = typeof ResizeObserver === 'function' ? new ResizeObserver((entradas) => {
  for (const e of entradas) {
    const registro = vivos.get(e.target);
    if (!registro) continue;
    const { width, height } = e.contentRect;
    if (Math.round(width) !== registro.largura || Math.round(height) !== registro.altura) registro.desenhar();
  }
}) : null;

/** Valor de uma variável de cor do tema: cor('acento') -> '#6fc3ff'. */
export function cor(nome) {
  return getComputedStyle(document.documentElement).getPropertyValue(`--${nome}`).trim() || '#888888';
}

function preparar(canvas) {
  const largura = Math.max(10, Math.round(canvas.clientWidth));
  const altura = Math.max(10, Math.round(canvas.clientHeight));
  const dpr = Math.min(3, window.devicePixelRatio || 1);
  if (canvas.width !== Math.round(largura * dpr) || canvas.height !== Math.round(altura * dpr)) {
    canvas.width = Math.round(largura * dpr);
    canvas.height = Math.round(altura * dpr);
  }
  const ctx = canvas.getContext('2d');
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, largura, altura);
  return { ctx, largura, altura };
}

function registrar(canvas, desenhar) {
  const registro = { desenhar: null, largura: 0, altura: 0 };
  registro.desenhar = () => {
    if (!canvas.isConnected) {
      esquecer(canvas);
      return;
    }
    const medida = desenhar();
    registro.largura = medida.largura;
    registro.altura = medida.altura;
  };
  if (!vivos.has(canvas) && observador) observador.observe(canvas);
  vivos.set(canvas, registro);
  registro.desenhar();
}

export function esquecer(canvas) {
  vivos.delete(canvas);
  if (observador) observador.unobserve(canvas);
}

/** Redesenha todos os gráficos na tela (depois da troca de tema). */
export function redesenharTodos() {
  for (const [canvas, registro] of [...vivos]) {
    if (canvas.isConnected) registro.desenhar();
    else esquecer(canvas);
  }
}

const FONTE = '12px ui-monospace, "Cascadia Mono", Consolas, "SF Mono", Menlo, monospace';

function grade(ctx, x0, y0, largura, altura, linhas) {
  ctx.strokeStyle = cor('linha');
  ctx.lineWidth = 1;
  ctx.globalAlpha = 0.6;
  for (let i = 0; i <= linhas; i += 1) {
    const y = Math.round(y0 + (altura * i) / linhas) + 0.5;
    ctx.beginPath();
    ctx.moveTo(x0, y);
    ctx.lineTo(x0 + largura, y);
    ctx.stroke();
  }
  ctx.globalAlpha = 1;
}

export const DISTANCIA_ROTULOS = 14;

/**
 * Posições verticais dos rótulos de valor: cada um o mais perto possível do desejado, todos dentro de
 * [minimo, maximo] e com pelo menos `distancia` px entre dois quaisquer. Quando valores iguais ou
 * próximos querem o mesmo lugar, um sobe e o outro desce. Devolve as posições na ordem da entrada.
 */
export function espalharRotulos(desejados, minimo, maximo, distancia) {
  const ordem = desejados.map((y, i) => ({ y: Math.min(maximo, Math.max(minimo, y)), i }))
    .sort((a, b) => a.y - b.y || a.i - b.i);
  const n = ordem.length;
  if (!n) return [];
  // grupos que se encostam são espalhados em volta do centro deles (um sobe, outro desce)
  const grupos = [];
  for (const item of ordem) {
    grupos.push({ itens: [item], soma: item.y });
    while (grupos.length > 1) {
      const b = grupos[grupos.length - 1];
      const a = grupos[grupos.length - 2];
      const inicioA = a.soma / a.itens.length - ((a.itens.length - 1) * distancia) / 2;
      const inicioB = b.soma / b.itens.length - ((b.itens.length - 1) * distancia) / 2;
      if (inicioB >= inicioA + a.itens.length * distancia) break;
      grupos.pop();
      grupos.pop();
      grupos.push({ itens: a.itens.concat(b.itens), soma: a.soma + b.soma });
    }
  }
  const saida = new Array(desejados.length);
  const ys = [];
  for (const g of grupos) {
    const inicio = g.soma / g.itens.length - ((g.itens.length - 1) * distancia) / 2;
    g.itens.forEach((item, j) => ys.push(inicio + j * distancia));
  }
  // dentro do quadro: empurra para baixo a partir do topo, depois para cima a partir da base
  for (let j = 0; j < n; j += 1) ys[j] = Math.max(ys[j], j ? ys[j - 1] + distancia : minimo);
  for (let j = n - 1; j >= 0; j -= 1) ys[j] = Math.min(ys[j], j < n - 1 ? ys[j + 1] - distancia : maximo);
  for (let j = 0; j < n; j += 1) ys[j] = Math.max(ys[j], minimo);
  ordem.forEach((item, j) => { saida[item.i] = ys[j]; });
  return saida;
}

/**
 * Linha com área preenchida.
 * series: [{valores: [número ou null], cor: 'acento', rotulo: 'entrada'}]
 * opcoes: {max: teto fixo (senão o maior valor), formato: v => texto, pontos: quantos pontos cabem no eixo}
 */
export function linha(canvas, series, opcoes = {}) {
  registrar(canvas, () => {
    const { ctx, largura, altura } = preparar(canvas);
    const topo = 6;
    const base = altura - 4;
    const util = base - topo;
    const n = Math.max(2, opcoes.pontos || Math.max(...series.map((s) => s.valores.length), 2));
    let max = opcoes.max;
    if (!Number.isFinite(max)) {
      max = 0;
      for (const s of series) for (const v of s.valores) if (Number.isFinite(v) && v > max) max = v;
      max = max > 0 ? max * 1.15 : 1;
    }
    grade(ctx, 0, topo, largura, util, 3);
    const formato = opcoes.formato || ((v) => String(Math.round(v)));
    const rotulos = [];
    series.forEach((s, indice) => {
      const valores = s.valores;
      const desloc = n - valores.length;
      const x = (i) => ((i + desloc) / (n - 1)) * (largura - 2) + 1;
      const y = (v) => base - (Math.min(v, max) / max) * util;
      const c = cor(s.cor || 'acento');
      let ultimo = -1;
      ctx.beginPath();
      let aberto = false;
      valores.forEach((v, i) => {
        if (!Number.isFinite(v)) {
          aberto = false;
          return;
        }
        if (!aberto) ctx.moveTo(x(i), y(v));
        else ctx.lineTo(x(i), y(v));
        aberto = true;
        ultimo = i;
      });
      ctx.strokeStyle = c;
      ctx.lineWidth = 2;
      ctx.lineJoin = 'round';
      ctx.stroke();
      if (indice === 0 && ultimo >= 0) {
        // área preenchida só da primeira série, para a segunda continuar legível
        const primeiro = valores.findIndex((v) => Number.isFinite(v));
        ctx.lineTo(x(ultimo), base);
        ctx.lineTo(x(primeiro), base);
        ctx.closePath();
        const degrade = ctx.createLinearGradient(0, topo, 0, base);
        degrade.addColorStop(0, c);
        degrade.addColorStop(1, 'transparent');
        ctx.globalAlpha = 0.22;
        ctx.fillStyle = degrade;
        ctx.fill();
        ctx.globalAlpha = 1;
      }
      if (ultimo >= 0) {
        const px = x(ultimo);
        const py = y(valores[ultimo]);
        ctx.fillStyle = c;
        ctx.beginPath();
        ctx.arc(px, py, 3.5, 0, Math.PI * 2);
        ctx.fill();
        rotulos.push({ px, py, texto: formato(valores[ultimo]), c });
      }
    });
    // valor do último ponto, escrito perto dele sem sair do quadro nem cobrir o outro
    ctx.font = FONTE;
    ctx.textBaseline = 'middle';
    const posicoes = espalharRotulos(rotulos.map((r) => r.py - 12), topo + 8, base - 8, DISTANCIA_ROTULOS);
    rotulos.forEach((r, i) => {
      const w = ctx.measureText(r.texto).width;
      const ty = posicoes[i];
      const tx = Math.max(2, r.px - w - 8);
      ctx.fillStyle = cor('quadro');
      ctx.globalAlpha = 0.85;
      ctx.fillRect(tx - 3, ty - 8, w + 6, 16);
      ctx.globalAlpha = 1;
      ctx.fillStyle = r.c;
      ctx.fillText(r.texto, tx, ty);
    });
    return { largura, altura };
  });
}

/**
 * Barras empilhadas, com uma linha opcional por cima (escala própria, à direita).
 * dados: {rotulos: ['09h', ...], pilhas: [{valores, cor, rotulo}], linha: {valores, cor, rotulo} | null}
 */
export function barras(canvas, dados, opcoes = {}) {
  registrar(canvas, () => {
    const { ctx, largura, altura } = preparar(canvas);
    const esquerda = 34;
    const direita = dados.linha ? 34 : 6;
    const topo = 8;
    const baixo = 20;
    const util = altura - topo - baixo;
    const larguraUtil = largura - esquerda - direita;
    const n = dados.rotulos.length || 1;
    const passo = larguraUtil / n;
    let max = 0;
    for (let i = 0; i < n; i += 1) {
      let soma = 0;
      for (const p of dados.pilhas) soma += Number(p.valores[i]) || 0;
      if (soma > max) max = soma;
    }
    max = Math.max(1, Math.ceil(max * 1.1));
    grade(ctx, esquerda, topo, larguraUtil, util, 4);
    ctx.font = FONTE;
    ctx.fillStyle = cor('texto-2');
    ctx.textBaseline = 'middle';
    ctx.textAlign = 'right';
    ctx.fillText(String(max), esquerda - 6, topo);
    ctx.fillText('0', esquerda - 6, topo + util);
    const larguraBarra = Math.max(2, passo * 0.68);
    for (let i = 0; i < n; i += 1) {
      let y = topo + util;
      for (const p of dados.pilhas) {
        const v = Number(p.valores[i]) || 0;
        if (v <= 0) continue;
        const h = (v / max) * util;
        ctx.fillStyle = cor(p.cor);
        ctx.fillRect(esquerda + i * passo + (passo - larguraBarra) / 2, y - h, larguraBarra, Math.max(1, h - 1));
        y -= h;
      }
    }
    ctx.textAlign = 'center';
    ctx.textBaseline = 'alphabetic';
    ctx.fillStyle = cor('texto-2');
    const cada = opcoes.rotuloACada || (larguraUtil / n < 28 ? 3 : 1);
    for (let i = 0; i < n; i += 1) {
      if ((n - 1 - i) % cada !== 0) continue;
      ctx.fillText(dados.rotulos[i], esquerda + i * passo + passo / 2, altura - 4);
    }
    if (dados.linha) {
      const valores = dados.linha.valores;
      let maxL = Math.max(1, ...valores.filter(Number.isFinite));
      maxL = Math.ceil(maxL * 1.1);
      ctx.strokeStyle = cor(dados.linha.cor);
      ctx.lineWidth = 2;
      ctx.beginPath();
      valores.forEach((v, i) => {
        const x = esquerda + i * passo + passo / 2;
        const y = topo + util - ((Number(v) || 0) / maxL) * util;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.stroke();
      ctx.fillStyle = cor(dados.linha.cor);
      ctx.textAlign = 'left';
      ctx.textBaseline = 'middle';
      ctx.fillText(String(maxL), largura - direita + 6, topo);
      ctx.fillText('0', largura - direita + 6, topo + util);
    }
    return { largura, altura };
  });
}

/** Anel: partes [{valor, cor}] e um texto no centro. */
export function anel(canvas, partes, opcoes = {}) {
  registrar(canvas, () => {
    const { ctx, largura, altura } = preparar(canvas);
    const raio = Math.min(largura, altura) / 2 - 6;
    const cx = largura / 2;
    const cy = altura / 2;
    const total = partes.reduce((s, p) => s + (Number(p.valor) || 0), 0);
    ctx.lineWidth = Math.max(6, raio * 0.22);
    ctx.strokeStyle = cor('linha');
    ctx.beginPath();
    ctx.arc(cx, cy, raio, 0, Math.PI * 2);
    ctx.stroke();
    let inicio = -Math.PI / 2;
    if (total > 0) {
      for (const p of partes) {
        const angulo = ((Number(p.valor) || 0) / total) * Math.PI * 2;
        if (angulo <= 0) continue;
        ctx.strokeStyle = cor(p.cor);
        ctx.beginPath();
        ctx.arc(cx, cy, raio, inicio, inicio + angulo);
        ctx.stroke();
        inicio += angulo;
      }
    }
    if (opcoes.centro) {
      ctx.fillStyle = cor('texto');
      ctx.font = '600 20px ui-monospace, "Cascadia Mono", Consolas, monospace';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(String(opcoes.centro), cx, cy);
    }
    return { largura, altura };
  });
}
