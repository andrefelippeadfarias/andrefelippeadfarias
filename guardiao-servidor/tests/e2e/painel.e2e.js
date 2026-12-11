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

// -- texto de invasor sem espaço: nada pode esticar a página para o lado (W-04) ------------------
const LONGO = 'W'.repeat(200);

/** Troca, no JSON de /api/instantaneo, vários textos vindos de fora por 200 letras "W" sem espaço. */
function esticar(d) {
  for (const ev of (d.eventos || []).slice(0, 4)) {
    ev.titulo = LONGO;
    if (ev.entidade && typeof ev.entidade === 'object') {
      for (const k of Object.keys(ev.entidade)) if (k !== 'tipo') ev.entidade[k] = LONGO;
    }
  }
  for (const a of (d.acoes || []).slice(0, 4)) a.motivo = LONGO;
  const fatos = d.fatos || {};
  for (const item of ((fatos.processo && fatos.processo.itens) || []).slice(0, 6)) {
    item.dados.comm = LONGO;
    item.dados.cmdline = LONGO;
  }
  for (const item of ((fatos.agendamento && fatos.agendamento.itens) || []).slice(0, 4)) item.dados.comando = LONGO;
  for (const r of ((d.checklist && d.checklist.resultados) || [])) r.encontrado = LONGO;
  const mudancas = [LONGO];
  for (let i = 1; i < 30; i += 1) mudancas.push(`firewall.portas_permitidas: entra ${8000 + i}`);
  d.pendencias = [{ id_pedido: 'pd-e2e-largura', tipo: 'config_aplicar', mudancas,
    expira_em: new Date(Date.now() + 10 * 60000).toISOString().replace(/\.\d+Z$/, 'Z'), criado_em: d.gerado_em }];
  return d;
}

async function instalarTextoLongo(page) {
  await page.route('**/api/instantaneo', async (rota) => {
    const resposta = await rota.fetch();
    let corpo = await resposta.text();
    try {
      corpo = JSON.stringify(esticar(JSON.parse(corpo)));
    } catch (e) { /* sem instantâneo: passa como veio */ }
    await rota.fulfill({ response: resposta, body: corpo });
  });
}

/** Largura do documento contra a janela; com sobra, diz quais elementos passam da borda. */
async function sobraLateral(page) {
  return page.evaluate(() => {
    const janela = window.innerWidth;
    const largura = document.documentElement.scrollWidth;
    if (largura <= janela + 1) return null;
    const rola = (no) => {
      for (let a = no.parentElement; a && a !== document.body; a = a.parentElement) {
        if (/auto|scroll|hidden|clip/.test(getComputedStyle(a).overflowX)) return true;
      }
      return false;
    };
    const culpados = [];
    for (const no of document.querySelectorAll('body *')) {
      const r = no.getBoundingClientRect();
      if (r.right > janela + 1 && r.width > 0 && !rola(no)) {
        culpados.push(`${no.tagName.toLowerCase()}.${String(no.className).trim().replace(/\s+/g, '.')}`.slice(0, 50));
      }
    }
    return `scrollWidth ${largura} > ${janela}: ${culpados.slice(0, 5).join(' | ')}`;
  });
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

    await passo('ao vivo: quadro "IA no servidor"', async () => {
      await ir(page, 'aovivo');
      const quadro = page.locator('section.cartao:has(h2:has-text("IA no servidor"))');
      await quadro.waitFor({ timeout: 8000 });
      await quadro.scrollIntoViewIfNeeded();
      const t = await quadro.evaluate((no) => no.textContent);
      for (const esperado of ['Serviços de IA em escuta', 'Quem está usando a IA local', 'Modelos instalados',
        'Alertas de arquivos', 'n8n', 'de fora', 'qwen3:4b', 'exposta na web', 'texto invisível', 'comando de rede']) {
        if (!t.includes(esperado)) throw new Error(`falta "${esperado}" no quadro`);
      }
      // o cliente estranho da demonstração é ocasional: quando está lá, aparece como desconhecido
      if (t.includes('kworkerd') && !t.includes('desconhecido')) throw new Error('cliente estranho sem "desconhecido"');
      const arquivo = path.join(FOTOS, 'aovivo-ia-computador-escuro.png');
      await quadro.screenshot({ path: arquivo });
      resumo.fotos.push(arquivo);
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

    for (const [tam, viewport] of [['computador', { width: 1440, height: 900 }], ['celular', { width: 390, height: 844 }]]) {
      await passo(`texto longo de fora não estica a página (${tam})`, async () => {
        const c = await navegador.newContext({ viewport, colorScheme: 'dark' });
        const p = await c.newPage();
        vigiar(p, `texto longo ${tam}`);
        await instalarTextoLongo(p);
        await entrar(p);
        await p.waitForSelector('.pendencia:not([hidden])', { timeout: 10000 });
        const erros = [];
        for (const t of TELAS) {
          await ir(p, t.id);
          await p.waitForSelector(t.dado, { timeout: 8000 });
          await p.waitForTimeout(300);
          const sobra = await sobraLateral(p);
          if (sobra) erros.push(`${t.id}: ${sobra}`);
        }
        await p.click('.pendencia-ver');
        const nLinhas = await p.locator('.pendencia-tudo li:visible').count();
        if (nLinhas !== 30) erros.push(`ver tudo mostrou ${nLinhas} linhas`);
        const sobra = await sobraLateral(p);
        if (sobra) erros.push(`ver tudo: ${sobra}`);
        for (const alvo of ['.pendencia-prazo', '.pendencia button:has-text("Cancelar pedido")',
          '.topo-acoes button:has-text("Sair")', '.topo-acoes button:has-text("Soltar tudo")']) {
          if (!(await p.locator(alvo).isVisible())) erros.push(`${alvo} sumiu com o painel aberto`);
        }
        await foto(p, `texto-longo-${tam}`);
        await c.close();
        if (erros.length) throw new Error(erros.join(' ; '));
      });
    }

    const RECUSAS = [
      'pedidos demais nesta hora; tente mais tarde',
      'o alerta de teste já foi mandado há pouco; espere alguns minutos',
      'mudança grande demais para confirmar pelo painel: mude em partes ou pela linha de comando',
    ];
    for (const [tam, viewport] of [['computador', { width: 1440, height: 900 }], ['celular', { width: 390, height: 844 }]]) {
      await passo(`recusas longas não cobrem Sair nem Soltar tudo (${tam})`, async () => {
        const c = await navegador.newContext({ viewport, colorScheme: 'dark' });
        const p = await c.newPage();
        vigiar(p, `recusas ${tam}`);
        let mandou = false;
        await p.route('**/api/pulso*', async (rota) => {
          const resposta = await rota.fetch();
          let corpo = await resposta.text();
          if (!mandou) {
            try {
              const d = JSON.parse(corpo);
              d.respostas = RECUSAS.map((texto, i) => ({ id: `pd-e2e-recusa-${i}`, comando: 'testar_alerta',
                estado: 'recusado', texto: `${texto} ${'W'.repeat(120)}` }));
              corpo = JSON.stringify(d);
              mandou = true;
            } catch (e) { /* passa como veio */ }
          }
          await rota.fulfill({ response: resposta, body: corpo });
        });
        await entrar(p);
        await p.waitForSelector('.aviso-texto', { timeout: 10000 });
        await p.waitForTimeout(400);
        const problema = await p.evaluate((frases) => {
          const caixas = [...document.querySelectorAll('.aviso')].map((a) => a.getBoundingClientRect());
          const textos = [...document.querySelectorAll('.aviso-texto')].map((a) => a.textContent);
          for (const f of frases) if (!textos.some((t) => t.startsWith(f))) return `faltou o aviso "${f}"`;
          const botoes = [...document.querySelectorAll('.topo-acoes button')]
            .filter((b) => /Sair|Soltar tudo/.test(b.textContent)).map((b) => b.getBoundingClientRect());
          if (botoes.length !== 2) return `${botoes.length} botões Sair/Soltar`;
          for (const a of caixas) {
            if (a.right > window.innerWidth + 1 || a.left < -1) return 'aviso passa da janela';
            for (const b of botoes) {
              if (a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom) return 'aviso cobre um botão';
            }
          }
          return document.documentElement.scrollWidth > window.innerWidth + 1 ? 'a página rola de lado' : null;
        }, RECUSAS);
        await foto(p, `recusas-${tam}`);
        await c.close();
        if (problema) throw new Error(problema);
      });
    }

    await passo('conversa: ação com confirmação abre o diálogo; sem confirmação vai direto', async () => {
      const c = await navegador.newContext({ viewport: { width: 1440, height: 900 }, colorScheme: 'dark' });
      const p = await c.newPage();
      vigiar(p, 'conversa ação');
      let proposta = null;
      await p.route('**/api/conversa', async (rota) => {
        if (rota.request().method() !== 'POST') return rota.continue();
        await rota.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({
          id: 'cv-e2e', resposta: { titulo: 'Posso pedir isso.', linhas: [], acao_proposta: proposta }, explicacao: null }) });
      });
      let comandos = [];
      await p.route('**/api/comando', async (rota) => {
        try { comandos.push(JSON.parse(rota.request().postData() || '{}').comando); } catch (e) { comandos.push('?'); }
        await rota.continue();
      });
      await entrar(p);
      await p.click('.conversa-botao');
      proposta = { comando: 'desbloquear', argumentos: { ip: '203.0.113.9' }, texto: 'Desbloquear o IP 203.0.113.9' };
      await p.fill('.conversa textarea', 'desbloqueie 203.0.113.9');
      await p.keyboard.press('Enter');
      await p.locator('.acao-proposta button:has-text("Pedir")').last().click();
      await p.waitForSelector('dialog.dialogo[open]:has-text("Desbloquear o IP 203.0.113.9")', { timeout: 3000 });
      await p.click('dialog.dialogo button:has-text("Cancelar")');
      await p.waitForSelector('dialog.dialogo', { state: 'detached', timeout: 3000 });
      if (comandos.length) throw new Error(`cancelado, mas pediu ${comandos.join(',')}`);
      proposta = { comando: 'testar_alerta', argumentos: {}, texto: 'Mandar um alerta de teste' };
      await p.fill('.conversa textarea', 'teste o alerta');
      await p.keyboard.press('Enter');
      await p.waitForFunction(() => document.querySelectorAll('.acao-proposta').length === 2, null, { timeout: 5000 });
      await p.locator('.acao-proposta button:has-text("Pedir")').last().click();
      await p.waitForFunction(() => document.querySelectorAll('.acao-proposta button').length === 1, null, { timeout: 5000 });
      if (await p.locator('dialog.dialogo[open]').count()) throw new Error('abriu diálogo para comando sem confirmação');
      if (comandos.join(',') !== 'testar_alerta') throw new Error(`pedidos: ${comandos.join(',')}`);
      await c.close();
    });

    await passo('entrada sem versão não mostra "null"', async () => {
      const c = await navegador.newContext({ viewport: { width: 1440, height: 900 }, colorScheme: 'dark' });
      const p = await c.newPage();
      vigiar(p, 'versão nula');
      await p.route('**/api/sessao', async (rota) => {
        const resposta = await rota.fetch();
        const d = await resposta.json();
        d.versao = null;
        await rota.fulfill({ response: resposta, body: JSON.stringify(d) });
      });
      await p.goto(`${BASE}/`);
      await p.waitForSelector('#senha');
      if (/null|undefined/.test(await p.evaluate(() => document.body.innerText))) throw new Error('entrada mostra null');
      await p.fill('#senha', SENHA);
      await p.click('button[type=submit]');
      await p.waitForSelector('.item-tempo', { timeout: 15000 });
      if (/versão null|versão undefined/.test(await p.evaluate(() => document.body.innerText))) {
        throw new Error('barra lateral mostra versão null');
      }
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
