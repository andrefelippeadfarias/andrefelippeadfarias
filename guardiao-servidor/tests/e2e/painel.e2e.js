// Teste de ponta a ponta do painel, contra a demonstração (python3 -m guardiao.painel --demonstracao).
// Não faz parte da bateria unittest. Uso: node tests/e2e/painel.e2e.js [URL base] [pasta das fotos]
// Imprime um resumo JSON {passos_ok, falhas, fotos} e sai com 0 só se não houve falha.

const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

const BASE = (process.argv[2] || 'http://127.0.0.1:18788').replace(/\/+$/, '');
const FOTOS = process.argv[3] || path.join(process.cwd(), 'fotos-e2e');
const SENHA = 'demonstracao';

// Cada tela: um título que tem de aparecer e um dado que tem de estar lá.
const TELAS = [
  { id: 'geral', titulo: 'Visão geral', dado: '.item-tempo' },
  { id: 'aovivo', titulo: 'Ao vivo', dado: '.tabela' },
  { id: 'eventos', titulo: 'Eventos', dado: '.item-evento' },
  { id: 'acoes', titulo: 'Ações', dado: '.lista-vigor .item-vigor' },
  { id: 'checklist', titulo: 'Checklist', dado: '.verificacao' },
  { id: 'base', titulo: 'Linha de base', dado: '.tabela' },
  { id: 'config', titulo: 'Configurações', dado: '.campo-config' },
  { id: 'sistema', titulo: 'Sistema', dado: '.par' },
];

const resumo = { passos_ok: 0, falhas: [], fotos: [] };
const problemasDaPagina = [];
let esperaErroDeSenha = false; // o 401 da senha errada de propósito não é problema
let dialogosNativos = 0;

async function passo(nome, funcao) {
  try {
    await funcao();
    resumo.passos_ok += 1;
  } catch (e) {
    resumo.falhas.push(`${nome}: ${String(e && e.message ? e.message : e).split('\n')[0]}`);
  }
}

function vigiar(page, rotulo) {
  page.on('dialog', async (d) => {
    dialogosNativos += 1;
    problemasDaPagina.push(`${rotulo}: diálogo nativo aberto (${d.type()})`);
    await d.dismiss().catch(() => {});
  });
  page.on('pageerror', (e) => problemasDaPagina.push(`${rotulo}: erro na página: ${e.message}`));
  page.on('console', (m) => {
    const t = m.text();
    if (esperaErroDeSenha && /status of 401/.test(t)) return;
    if (m.type() === 'error' || /Content Security Policy|Refused to/i.test(t)) problemasDaPagina.push(`${rotulo}: console: ${t}`);
  });
}

async function foto(page, nome) {
  const arquivo = path.join(FOTOS, `${nome}.png`);
  await page.screenshot({ path: arquivo, fullPage: true });
  resumo.fotos.push(arquivo);
}

async function ir(page, id) {
  await page.evaluate((h) => { window.location.hash = h; }, id);
  await page.waitForTimeout(700);
}

async function entrar(page) {
  await page.goto(`${BASE}/`);
  await page.waitForSelector('#senha');
  await page.fill('#senha', SENHA);
  await page.click('button[type=submit]');
  await page.waitForSelector('.item-tempo', { timeout: 15000 });
}

async function principal() {
  fs.mkdirSync(FOTOS, { recursive: true });
  const navegador = await chromium.launch();
  try {
    // -- percurso completo, no computador, tema escuro --------------------------------------
    const ctx = await navegador.newContext({ viewport: { width: 1440, height: 900 }, colorScheme: 'dark' });
    const page = await ctx.newPage();
    vigiar(page, 'percurso');

    await passo('senha errada mostra a mensagem', async () => {
      await page.goto(`${BASE}/`);
      await page.waitForSelector('#senha');
      esperaErroDeSenha = true;
      await page.fill('#senha', 'senha-errada-de-proposito');
      await page.click('button[type=submit]');
      await page.waitForSelector('.entrada-form .mensagem-erro', { timeout: 5000 });
    });
    await passo('senha certa entra', async () => {
      await page.waitForTimeout(2500); // o atraso depois de um erro é de 1 s
      await page.fill('#senha', SENHA);
      await page.click('button[type=submit]');
      await page.waitForSelector('.item-tempo', { timeout: 15000 });
      esperaErroDeSenha = false;
    });

    for (const t of TELAS) {
      await passo(`tela ${t.id}`, async () => {
        await ir(page, t.id);
        await page.waitForSelector(`.cabecalho-tela h1:text-is("${t.titulo}")`, { timeout: 5000 });
        await page.waitForSelector(t.dado, { timeout: 8000 });
      });
    }

    await passo('visão geral começa pelo veredito', async () => {
      await ir(page, 'geral');
      const frase = await page.textContent('.veredito .veredito-frase', { timeout: 5000 });
      if (!frase || frase.length < 10) throw new Error(`veredito vazio: ${frase}`);
      const primeiro = await page.evaluate(() => document.querySelector('#conteudo').firstElementChild.className);
      if (!/veredito/.test(primeiro)) throw new Error(`o primeiro bloco é ${primeiro}`);
    });

    await passo('ao vivo: texto de fora em linha, com a legenda', async () => {
      await ir(page, 'aovivo');
      await page.waitForSelector('.tabela .de-fora', { timeout: 8000 });
      await page.waitForSelector('.legenda-de-fora:not([hidden]):text("pode ter sido escolhido por um invasor")');
      const vazio = await page.evaluate(() => document.querySelector('#conteudo').innerText.includes('(vazio)'));
      if (vazio) throw new Error('"(vazio)" aparece no Ao vivo');
    });

    await passo('detalhe de evento abre e fecha', async () => {
      await ir(page, 'eventos');
      await page.click('.item-evento');
      await page.waitForSelector('dialog.painel-lateral[open] .detalhe-secao', { timeout: 3000 });
      await page.keyboard.press('Escape');
      await page.waitForSelector('dialog.painel-lateral', { state: 'detached', timeout: 3000 });
    });

    await passo('conversa responde com título', async () => {
      await page.click('.conversa-botao');
      await page.waitForSelector('.conversa textarea');
      for (const pergunta of ['Está tudo bem?', 'quais portas estão abertas?']) {
        const antes = await page.locator('.msg-guardiao .msg-titulo').count();
        await page.fill('.conversa textarea', pergunta);
        await page.keyboard.press('Enter');
        await page.waitForFunction((n) => document.querySelectorAll('.msg-guardiao .msg-titulo').length > n, antes,
          { timeout: 8000 });
      }
    });
    await passo('sugestão da conversa responde', async () => {
      const antes = await page.locator('.msg-guardiao .msg-titulo').count();
      await page.locator('.conversa .sugestao').last().click();
      await page.waitForFunction((n) => document.querySelectorAll('.msg-guardiao .msg-titulo').length > n, antes,
        { timeout: 8000 });
      await page.click('.conversa button[aria-label="Fechar a conversa"]');
      await page.waitForSelector('.conversa', { state: 'hidden', timeout: 3000 });
    });

    await passo('testar o alerta mostra o aviso do pedido', async () => {
      await ir(page, 'acoes');
      await page.click('button:has-text("Testar o alerta")');
      await page.waitForSelector('dialog.dialogo[open]');
      await page.click('dialog.dialogo button:has-text("Mandar o teste")');
      await page.waitForSelector('.aviso-titulo:text("Pedido enviado")', { timeout: 5000 });
    });

    await passo('soltar tudo vira pendência com contagem', async () => {
      await page.click('.topo-acoes button:has-text("Soltar tudo")');
      await page.waitForSelector('dialog.dialogo[open] code.comando');
      await page.click('dialog.dialogo button:has-text("Pedir para soltar tudo")');
      await page.waitForSelector('.aviso-titulo:text("Pedido guardado")', { timeout: 5000 });
      await page.waitForSelector('.pendencia:not([hidden])', { timeout: 20000 });
      const prazo1 = await page.textContent('.pendencia-prazo');
      await page.waitForTimeout(2100);
      const prazo2 = await page.textContent('.pendencia-prazo');
      if (!/^em /.test(prazo2) || prazo1 === prazo2) throw new Error(`contagem parada: ${prazo1} / ${prazo2}`);
    });

    await passo('config: mudar, conferir, antes e depois', async () => {
      await ir(page, 'config');
      await page.waitForSelector('.campo-config');
      // "Versão do formato do config" (de 1 a 1) aparece como texto, sem caixa de edição
      await page.waitForSelector('.campo-config .valor-fixo');
      const campo = page.locator('.campo-config input[type=number]:not([disabled])').first();
      const atual = Number(await campo.inputValue());
      await campo.fill(String(atual === 0 ? 1 : atual - 1));
      await page.waitForSelector('.barra-config-contagem:text("1 mudança")');
      await page.click('.barra-config button:has-text("Conferir")');
      await page.waitForSelector('.resultado-config .tabela', { timeout: 5000 });
      await page.waitForSelector('.resultado-config button:has-text("Pedir a aplicação")');
      await foto(page, 'config-antes-e-depois');
    });

    await passo('iscas da demonstração aparecem como texto', async () => {
      await ir(page, 'aovivo');
      await page.waitForSelector('.tabela');
      for (const b of await page.$$('.botao-link.ver-todos')) await b.click().catch(() => {});
      for (const b of await page.$$('.botao-expandir[aria-expanded="false"]')) await b.click().catch(() => {});
      for (const b of await page.$$('.caixa-invasor .botao-link')) await b.click().catch(() => {});
      const visivel = await page.evaluate(() => document.body.innerText.includes('onerror=alert'));
      const injetado = await page.evaluate(() => document.querySelectorAll('#app img, #app script, #app svg[onload]').length);
      if (!visivel) throw new Error('o texto "onerror=alert" não apareceu como texto');
      if (injetado) throw new Error(`${injetado} elementos injetados`);
    });

    await passo('troca de tema', async () => {
      const antes = await page.getAttribute('html', 'data-tema');
      await page.click('.topo-acoes .botao-icone');
      const depois = await page.getAttribute('html', 'data-tema');
      if (antes === depois) throw new Error('o tema não mudou');
      await page.click('.topo-acoes .botao-icone');
    });
    await ctx.close();

    await passo('celular: o botão Mais dá acesso às outras telas', async () => {
      const c = await navegador.newContext({ viewport: { width: 390, height: 844 }, colorScheme: 'dark' });
      const p = await c.newPage();
      vigiar(p, 'celular mais');
      await entrar(p);
      const visiveis = await p.locator('.lateral .menu .menu-item:visible').count();
      if (visiveis !== 5) throw new Error(`${visiveis} botões na barra inferior`);
      await p.click('.lateral .menu-item:has-text("Mais")');
      await p.click('.menu-mais-painel .menu-item:has-text("Sistema")');
      await p.waitForSelector('.cabecalho-tela h1:text-is("Sistema")', { timeout: 5000 });
      await c.close();
    });

    // -- fotos: 8 telas x 2 tamanhos x 2 temas -------------------------------------------------
    for (const [tam, viewport] of [['computador', { width: 1440, height: 900 }], ['celular', { width: 390, height: 844 }]]) {
      for (const tema of ['escuro', 'claro']) {
        await passo(`fotos ${tam} ${tema}`, async () => {
          const c = await navegador.newContext({ viewport, colorScheme: tema === 'claro' ? 'light' : 'dark' });
          const p = await c.newPage();
          vigiar(p, `fotos ${tam} ${tema}`);
          await entrar(p);
          for (const t of TELAS) {
            await ir(p, t.id);
            await p.waitForSelector(t.dado, { timeout: 8000 });
            await p.waitForTimeout(400);
            await foto(p, `${t.id}-${tam}-${tema}`);
          }
          await c.close();
        });
      }
    }
  } finally {
    await navegador.close();
  }
  if (dialogosNativos) resumo.falhas.push(`${dialogosNativos} diálogos nativos abriram`);
  for (const p of problemasDaPagina) resumo.falhas.push(p);
  process.stdout.write(`${JSON.stringify(resumo, null, 1)}\n`);
  process.exit(resumo.falhas.length ? 1 : 0);
}

principal().catch((e) => {
  resumo.falhas.push(`erro geral: ${e && e.message ? e.message : e}`);
  process.stdout.write(`${JSON.stringify(resumo, null, 1)}\n`);
  process.exit(1);
});
