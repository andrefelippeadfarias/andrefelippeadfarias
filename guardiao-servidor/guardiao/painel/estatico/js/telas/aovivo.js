// Ao vivo: um quadro por ponto de monitoramento, com "atualizado há N s", contagem e tabela compacta.
// Os dados vêm de instantaneo.fatos.<tipo> = {quando, total, itens: [{chave, dados, hostis}]}; o quadro
// "IA no servidor" lê o bloco instantaneo.ia (só texto seguro: nomes fixos, caminhos e números).
// Campo listado em `hostis` é texto de fora: nas tabelas aparece em linha, tracejado (deFora, com a legenda
// abaixo da tabela); na linha de comando do processo e nos uploads suspeitos, na caixa grande com rótulo.

import { el, limpar, texto, pastilha, cartao, tabela, caixaDoInvasor, deFora, par, esqueleto } from '../dom.js';
import * as formato from '../formato.js';

// -- ajudantes ----------------------------------------------------------------------------
function bloco(fatos, tipo) {
  const b = fatos && fatos[tipo];
  return b && Array.isArray(b.itens) ? b : null;
}

function itens(fatos, tipo) {
  const b = bloco(fatos, tipo);
  return b ? b.itens.filter((i) => i && i.dados && typeof i.dados === 'object') : [];
}

function hostil(item, campo) {
  return Array.isArray(item.hostis) && item.hostis.includes(campo);
}

/** Valor de um campo; se o campo for hostil, em linha e tracejado (deFora), nunca formatado. */
function cel(item, campo, formatar) {
  const v = item.dados[campo];
  if (hostil(item, campo)) return deFora(v);
  if (v === null || v === undefined || v === '') return '—';
  return formatar ? formatar(v, item.dados) : String(v);
}

function nomeDoPrograma(caminho) {
  if (typeof caminho !== 'string' || !caminho) return '—';
  const partes = caminho.split('/');
  return partes[partes.length - 1] || caminho;
}

function simNao(valor, sim = 'sim', nao = 'não', tipoSim = 'ok', tipoNao = 'neutro') {
  return valor ? pastilha(tipoSim, sim) : pastilha(tipoNao, nao);
}

const ALCANCE = {
  loopback: ['neutro', 'local'],
  privada: ['aviso', 'rede interna'],
  todas: ['grave', 'de fora'],
  publica: ['grave', 'de fora'],
};
function alcance(valor) {
  const [tipo, rotulo] = ALCANCE[valor] || ['neutro', valor || '—'];
  return pastilha(tipo, rotulo);
}

// Origem de um agendamento (coletores/agendamentos.py), dita ao dono.
const ORIGEM_AGENDAMENTO = {
  crontab_sistema: 'cron', cron_d: 'cron.d', cron_periodico: 'cron periódico', crontab_usuario: 'cron da conta',
  anacron: 'anacron', at: 'at',
};
function tipoDeAgendamento(d) {
  return Object.hasOwn(ORIGEM_AGENDAMENTO, d.origem) ? ORIGEM_AGENDAMENTO[d.origem] : 'agendamento';
}
const PERIODO = { 'cron.hourly': 'de hora em hora', 'cron.daily': 'todo dia', 'cron.weekly': 'toda semana', 'cron.monthly': 'todo mês' };
function quandoPeloArquivo(arquivo) {
  const pasta = typeof arquivo === 'string' ? arquivo.split('/').slice(-2)[0] : '';
  return Object.hasOwn(PERIODO, pasta) ? PERIODO[pasta] : '—';
}
/** Sem comando (script de cron.daily e parentes): o nome do arquivo, em texto normal. */
function semComando(arquivo) {
  const nome = typeof arquivo === 'string' ? arquivo.split('/').pop() : '';
  return el('span', { classe: 'texto-2', texto: nome ? `sem comando (script ${nome})` : 'sem comando' });
}

function linhaResumo(filhos) {
  return el('div', { classe: 'resumo-linha' }, filhos);
}

function subtitulo(t) {
  return el('div', { classe: 'subtitulo', texto: t });
}

function estadoFerramenta(estado) {
  if (estado === 'ok') return pastilha('ok', 'ativa');
  if (estado === 'ausente' || estado === null || estado === undefined) return pastilha('neutro', 'ausente');
  return pastilha('aviso', String(estado));
}

// -- IA no servidor -------------------------------------------------------------------------
// Motivos de um arquivo de agente: nomes fixos do vigia, ditos em palavras. Nome fora da lista vira "problema".
const MOTIVOS_IA = {
  texto_invisivel: 'texto invisível',
  endereco_de_api_trocado: 'endereço de API trocado',
  comando_de_rede: 'comando de rede',
  pula_confirmacoes: 'pula confirmações',
};

// Fornecedor de uma chave de IA, com o nome escrito como a empresa escreve. Os demais: primeira letra maiúscula.
const FORNECEDORES_IA = {
  openai: 'OpenAI',
  anthropic: 'Anthropic',
  google: 'Google',
  huggingface: 'Hugging Face',
};

function fornecedor(nome) {
  const texto = String(nome);
  if (Object.hasOwn(FORNECEDORES_IA, texto)) return FORNECEDORES_IA[texto];
  return texto.charAt(0).toUpperCase() + texto.slice(1);
}

function lista(valor) {
  return Array.isArray(valor) ? valor.filter((i) => i && typeof i === 'object') : [];
}

function etiquetaDoServico(s) {
  if (s.publico && !s.aceito) return pastilha('grave', 'de fora');
  if (s.aceito) return pastilha('ok', 'aceito');
  return pastilha('neutro', s.publico ? 'de fora' : 'local');
}

// -- os quadros ---------------------------------------------------------------------------
// Cada quadro: {id, titulo, icone, tipos, contar(fatos), corpo(fatos, mem, prazos)}.
// mem: objeto guardado entre redesenhos (o que o dono abriu nas tabelas).
// prazos: lista onde o quadro põe {no, expira_ms} para a contagem regressiva.
const QUADROS = [
  {
    id: 'escuta', titulo: 'Portas em escuta', icone: 'porta', tipos: ['escuta'],
    corpo(fatos, mem) {
      const lista = itens(fatos, 'escuta').slice().sort((a, b) => (a.dados.porta || 0) - (b.dados.porta || 0));
      const deFora = lista.filter((i) => ['todas', 'publica'].includes(i.dados.alcance)).length;
      return [
        linhaResumo([pastilha('grave', `${deFora} de fora`), pastilha('neutro', `${lista.length - deFora} locais ou internas`)]),
        tabela(['Porta', 'Programa', 'Alcance'], lista.map((i) => [
          cel(i, 'porta', (v, d) => `${v}/${d.proto || 'tcp'}`),
          i.dados.unidade && !(i.hostis || []).includes('exe') ? `${nomeDoPrograma(i.dados.exe)} (${i.dados.unidade})` : cel(i, 'exe', nomeDoPrograma),
          alcance(i.dados.alcance),
        ]), { max: 8, numericas: [0], memoria: mem, rotulo: 'Portas em escuta', chave: (n) => lista[n].chave }),
      ];
    },
  },
  {
    id: 'saida', titulo: 'Conexões de saída', icone: 'rede', tipos: ['conexao_saida'],
    corpo(fatos, mem) {
      const lista = itens(fatos, 'conexao_saida');
      return tabela(['Programa', 'Destino', 'Alcance', 'Qtd.'], lista.map((i) => [
        cel(i, 'exe', nomeDoPrograma),
        `${i.dados.ip_remoto ?? '—'}:${i.dados.porta_remota ?? '—'}`,
        alcance(i.dados.alcance_remoto),
        cel(i, 'conexoes'),
      ]), { max: 8, numericas: [3], memoria: mem, rotulo: 'Conexões de saída', chave: (n) => lista[n].chave,
        vazio: 'Nenhuma conexão de saída agora.' });
    },
  },
  {
    id: 'processos', titulo: 'Processos', icone: 'processador', tipos: ['processo'], largo: true,
    corpo(fatos, mem) {
      const lista = itens(fatos, 'processo').slice()
        .sort((a, b) => (b.dados.cpu_pct || 0) - (a.dados.cpu_pct || 0) || (b.dados.mem_kb || 0) - (a.dados.mem_kb || 0));
      return [
        el('p', { classe: 'pequeno texto-2', texto: 'Os que mais usam o processador. Abra a linha para ver a linha de comando.' }),
        tabela(['Nome', 'Usuário', 'CPU', 'Memória'], lista.map((i) => [
          cel(i, 'comm'),
          cel(i, 'usuario'),
          cel(i, 'cpu_pct', (v) => formato.porcentagem(v)),
          cel(i, 'mem_kb', (v) => formato.bytes(v * 1024)),
        ]), {
          max: 8, numericas: [2, 3], memoria: mem, rotulo: 'Processos', chave: (n) => lista[n].chave,
          detalhe: (n) => {
            const i = lista[n];
            const d = i.dados;
            const comando = d.cmdline === null || d.cmdline === undefined ? '' : (Array.isArray(d.cmdline) ? d.cmdline.join(' ') : d.cmdline);
            return el('div', {}, [
              el('dl', {}, [
                par('PID', String(d.pid ?? '—')),
                par('Programa', d.exe ? String(d.exe) : (d.thread_de_kernel ? 'tarefa do kernel' : '—')),
                d.unidade ? par('Serviço', String(d.unidade)) : null,
              ]),
              el('div', { classe: 'subtitulo', texto: 'Linha de comando' }),
              comando ? caixaDoInvasor(comando, { rotulo: 'texto de fora (não confiável)' }) : el('p', { classe: 'vazio', texto: 'Sem linha de comando (tarefa do kernel).' }),
            ]);
          },
        }),
      ];
    },
    contar: (fatos) => (bloco(fatos, 'processo') ? bloco(fatos, 'processo').total : null),
  },
  {
    id: 'sessoes', titulo: 'Sessões e entradas', icone: 'usuario', tipos: ['sessao'],
    corpo(fatos, mem) {
      const lista = itens(fatos, 'sessao');
      return tabela(['Usuário', 'De onde', 'Como', 'Desde'], lista.map((i) => [
        cel(i, 'usuario'),
        i.dados.ip_origem ? cel(i, 'ip_origem') : cel(i, 'terminal'),
        i.dados.remota ? pastilha('aviso', `remota · ${i.dados.servico || ''}`) : pastilha('neutro', 'no console'),
        hostil(i, 'desde') ? cel(i, 'desde') : el('span', { classe: 'quebra', texto: i.dados.desde ? formato.idade(i.dados.desde) : '—' }),
      ]), { max: 8, memoria: mem, rotulo: 'Sessões abertas', chave: (n) => lista[n].chave, vazio: 'Ninguém conectado agora.' });
    },
  },
  {
    id: 'contas', titulo: 'Contas e chaves SSH', icone: 'chave', tipos: ['usuario', 'chave_autorizada'],
    corpo(fatos, mem) {
      mem.contas = mem.contas || {};
      mem.chaves = mem.chaves || {};
      const contas = itens(fatos, 'usuario').filter((i) => i.dados.shell_de_login || !i.dados.de_sistema || i.dados.uid === 0);
      const chaves = itens(fatos, 'chave_autorizada');
      return [
        subtitulo('Contas que podem entrar'),
        tabela(['Conta', 'UID', 'Senha', 'Tipo'], contas.map((i) => [
          cel(i, 'nome'), cel(i, 'uid'), cel(i, 'senha_estado'),
          i.dados.de_sistema ? pastilha('neutro', 'do sistema') : pastilha('acento', 'pessoa'),
        ]), { max: 6, numericas: [1], memoria: mem.contas, rotulo: 'Contas', chave: (n) => contas[n].chave }),
        subtitulo('Chaves SSH autorizadas'),
        tabela(['Conta', 'Tipo', 'Impressão'], chaves.map((i) => [
          cel(i, 'usuario'), cel(i, 'tipo'), cel(i, 'impressao', (v) => (String(v).length > 20 ? `${String(v).slice(0, 20)}…` : String(v))),
        ]), { max: 6, memoria: mem.chaves, rotulo: 'Chaves SSH', chave: (n) => chaves[n].chave, vazio: 'Nenhuma chave autorizada.' }),
      ];
    },
    contar: (fatos) => (bloco(fatos, 'chave_autorizada') ? bloco(fatos, 'chave_autorizada').total : null),
    rotuloContagem: 'chaves',
  },
  {
    id: 'agendamentos', titulo: 'Agendamentos', icone: 'relogio', tipos: ['agendamento', 'unidade_systemd'], largo: true,
    corpo(fatos, mem) {
      const lista = itens(fatos, 'agendamento');
      const timers = itens(fatos, 'unidade_systemd').filter((i) => i.dados.tipo === 'timer');
      const todos = lista.concat(timers);
      const linhas = lista.map((i) => [
        tipoDeAgendamento(i.dados),
        i.dados.horario ? cel(i, 'horario') : quandoPeloArquivo(hostil(i, 'arquivo') ? null : i.dados.arquivo),
        i.dados.usuario ? cel(i, 'usuario') : 'root',
        i.dados.comando ? cel(i, 'comando') : semComando(hostil(i, 'arquivo') ? null : i.dados.arquivo),
      ]).concat(timers.map((i) => [
        'timer do systemd',
        i.dados.dispara ? cel(i, 'dispara') : 'pelo systemd',
        i.dados.usuario ? cel(i, 'usuario') : 'root',
        cel(i, 'nome'),
      ]));
      return tabela(['Tipo', 'Quando', 'Conta', 'Comando'], linhas, {
        max: 8, memoria: mem, rotulo: 'Agendamentos', chave: (n) => todos[n].chave, vazio: 'Nenhum agendamento.',
        classe: 'tabela-agenda' });
    },
  },
  {
    id: 'arquivos', titulo: 'Arquivos e uploads', icone: 'arquivo', tipos: ['upload_suspeito', 'arquivo_critico'],
    corpo(fatos, mem) {
      const lista = itens(fatos, 'upload_suspeito');
      const criticos = bloco(fatos, 'arquivo_critico');
      return [
        criticos ? linhaResumo([pastilha('acento', `${criticos.total} arquivos críticos vigiados`)]) : null,
        subtitulo('Uploads suspeitos'),
        tabela(['Arquivo', 'Tipo', 'Tamanho', 'Mudou'], lista.map((i) => [
          hostil(i, 'nome') ? caixaDoInvasor(i.dados.nome, { compacta: true }) : cel(i, 'nome'),
          cel(i, 'classe'), cel(i, 'tamanho', (v) => formato.bytes(v)), cel(i, 'modificado_em', (v) => formato.idade(v)),
        ]), { max: 8, numericas: [2], memoria: mem, rotulo: 'Uploads suspeitos', chave: (n) => lista[n].chave,
          vazio: 'Nenhum upload suspeito.' }),
      ];
    },
    contar: (fatos) => (bloco(fatos, 'upload_suspeito') ? bloco(fatos, 'upload_suspeito').total : null),
    rotuloContagem: 'suspeitos',
  },
  {
    id: 'firewall', titulo: 'Firewall e bloqueios', icone: 'escudo', tipos: ['firewall', 'tabela_guardiao', 'nft_elemento'],
    corpo(fatos, mem, prazos) {
      const fw = itens(fatos, 'firewall')[0];
      const tab = itens(fatos, 'tabela_guardiao')[0];
      const elementos = itens(fatos, 'nft_elemento');
      const quando = formato.emMs(bloco(fatos, 'nft_elemento') && bloco(fatos, 'nft_elemento').quando);
      const saida = [];
      if (fw) {
        saida.push(el('dl', {}, [
          par('Firewall (ufw)', fw.dados.ufw_ativo ? pastilha('ok', 'ativo') : pastilha('critico', 'desligado')),
          par('Entrada que não casa com regra', String(fw.dados.entrada_padrao ?? fw.dados.ufw_entrada ?? '—')),
          tab ? par('Tabela do Guardião', tab.dados.presente
            ? el('span', {}, [pastilha('ok', 'presente'), el('span', { classe: 'pequeno mono', texto: `${tab.dados.regras ?? 0} regras` })])
            : pastilha('aviso', 'ausente')) : null,
        ]));
      }
      saida.push(subtitulo('Bloqueados agora'));
      saida.push(tabela(['Endereço', 'Lista', 'Vence'], elementos.map((i) => {
        let prazo = '—';
        if (Number.isFinite(i.dados.restante_s) && Number.isFinite(quando)) {
          const expira = quando + i.dados.restante_s * 1000;
          prazo = el('span', { classe: 'prazo mono', texto: formato.regressiva(expira) });
          prazos.push({ no: prazo, expira });
        } else if (!i.dados.prazo_s) {
          prazo = 'sem prazo';
        }
        return [cel(i, 'elemento'), cel(i, 'conjunto'), prazo];
      }), { max: 8, memoria: mem, rotulo: 'Bloqueios em vigor', chave: (n) => elementos[n].chave, vazio: 'Nenhum endereço bloqueado.' }));
      return saida;
    },
    contar: (fatos) => (bloco(fatos, 'nft_elemento') ? bloco(fatos, 'nft_elemento').total : null),
    rotuloContagem: 'bloqueados',
  },
  {
    id: 'docker', titulo: 'Docker', icone: 'docker', tipos: ['docker', 'conteiner'], largo: true,
    corpo(fatos, mem) {
      const dk = itens(fatos, 'docker')[0];
      const lista = itens(fatos, 'conteiner');
      return [
        dk ? linhaResumo([estadoFerramenta(dk.dados.estado), dk.dados.versao ? el('span', { classe: 'mono pequeno', texto: `versão ${dk.dados.versao}` }) : null,
          dk.dados.api_tcp ? pastilha('critico', 'API aberta na rede') : null]) : null,
        tabela(['Contêiner', 'Imagem', 'Situação', 'Atenção'], lista.map((i) => [
          cel(i, 'nome'), cel(i, 'imagem'),
          i.dados.rodando ? pastilha('ok', 'rodando') : pastilha('neutro', 'parado'),
          el('span', { classe: 'resumo-linha' }, [
            i.dados.privilegiado ? pastilha('critico', 'privilegiado') : null,
            i.dados.docker_sock ? pastilha('critico', 'docker.sock') : null,
            !i.dados.privilegiado && !i.dados.docker_sock ? el('span', { classe: 'texto-2', texto: '—' }) : null,
          ]),
        ]), { max: 8, memoria: mem, rotulo: 'Contêineres', chave: (n) => lista[n].chave, vazio: 'Nenhum contêiner.' }),
      ];
    },
    contar: (fatos) => (bloco(fatos, 'conteiner') ? bloco(fatos, 'conteiner').total : null),
    rotuloContagem: 'contêineres',
  },
  {
    id: 'bancos', titulo: 'Bancos de dados', icone: 'banco', tipos: ['redis', 'pg_hba_regra', 'mysql_conta'],
    corpo(fatos, mem) {
      mem.r = mem.r || {};
      mem.p = mem.p || {};
      mem.m = mem.m || {};
      const redis = itens(fatos, 'redis');
      const pg = itens(fatos, 'pg_hba_regra');
      const my = itens(fatos, 'mysql_conta');
      const saida = [];
      if (redis.length) {
        saida.push(subtitulo('Redis'), tabela(['Endereço', 'Senha'], redis.map((i) => [
          `${i.dados.endereco ?? '—'}:${i.dados.porta ?? '—'}`, simNao(i.dados.exige_senha, 'exige', 'sem senha', 'ok', 'critico'),
        ]), { max: 4, memoria: mem.r, rotulo: 'Redis', chave: (n) => redis[n].chave }));
      }
      if (pg.length) {
        saida.push(subtitulo('PostgreSQL (pg_hba)'), tabela(['Tipo', 'Banco', 'Conta', 'Método'], pg.map((i) => [
          cel(i, 'tipo'), cel(i, 'banco'), cel(i, 'usuario'),
          i.dados.confia ? pastilha('critico', 'trust') : cel(i, 'metodo'),
        ]), { max: 4, memoria: mem.p, rotulo: 'PostgreSQL', chave: (n) => pg[n].chave }));
      }
      if (my.length) {
        saida.push(subtitulo('MySQL'), tabela(['Conta', 'De onde', 'Atenção'], my.map((i) => [
          cel(i, 'usuario'), cel(i, 'host'),
          i.dados.sem_senha ? pastilha('critico', 'sem senha') : (i.dados.qualquer_host ? pastilha('aviso', 'de qualquer lugar') : '—'),
        ]), { max: 4, memoria: mem.m, rotulo: 'MySQL', chave: (n) => my[n].chave }));
      }
      return saida.length ? saida : el('p', { classe: 'vazio', texto: 'Nenhum banco de dados encontrado.' });
    },
    contar: () => null,
  },
  {
    id: 'certificados', titulo: 'Certificados e backup', icone: 'certificado', tipos: ['certificado', 'backup'],
    corpo(fatos, mem) {
      const lista = itens(fatos, 'certificado');
      const bk = itens(fatos, 'backup')[0];
      const dias = (v) => {
        const n = Number(v);
        const tipo = n <= 7 ? 'critico' : (n <= 21 ? 'aviso' : 'ok');
        return pastilha(tipo, `${n} dias`);
      };
      return [
        tabela(['Nome', 'Vence em', 'Restam'], lista.map((i) => [
          Array.isArray(i.dados.nomes) && i.dados.nomes.length && !(i.hostis || []).includes('nomes') ? String(i.dados.nomes[0]) : cel(i, 'sujeito'),
          cel(i, 'fim', (v) => formato.data(v)),
          Number.isFinite(i.dados.dias_restantes) ? dias(i.dados.dias_restantes) : '—',
        ]), { max: 6, memoria: mem, rotulo: 'Certificados', chave: (n) => lista[n].chave, vazio: 'Nenhum certificado encontrado.' }),
        subtitulo('Backup'),
        bk ? el('dl', {}, [
          par('Situação', estadoFerramenta(bk.dados.estado)),
          par('Ferramenta', String(bk.dados.ferramenta ?? '—')),
          par('Última cópia', bk.dados.ultimo ? `${formato.data(bk.dados.ultimo)} (${formato.idade(bk.dados.ultimo)})` : 'nenhuma'),
          par('Cópia fora do servidor', simNao(bk.dados.remoto, 'sim', 'não', 'ok', 'aviso')),
        ]) : el('p', { classe: 'vazio', texto: 'Nenhum backup encontrado.' }),
      ];
    },
    contar: (fatos) => (bloco(fatos, 'certificado') ? bloco(fatos, 'certificado').total : null),
    rotuloContagem: 'certificados',
  },
  {
    id: 'atualizacoes', titulo: 'Atualizações', icone: 'pacote', tipos: ['pacotes'],
    corpo(fatos) {
      const p = itens(fatos, 'pacotes')[0];
      if (!p) return el('p', { classe: 'vazio', texto: 'Sem dados de pacotes.' });
      const d = p.dados;
      return [
        linhaResumo([
          pastilha(d.pendentes ? 'aviso' : 'ok', formato.plural(d.pendentes || 0, 'pendente', 'pendentes')),
          pastilha(d.pendentes_seguranca ? 'grave' : 'ok', `${d.pendentes_seguranca || 0} de segurança`),
        ]),
        el('dl', {}, [
          par('Atualização automática', simNao(d.automaticas_ligadas, 'ligada', 'desligada', 'ok', 'aviso')),
          par('Reinício pendente', simNao(d.reinicio_pendente || d.kernel_pendente, 'sim', 'não', 'aviso', 'ok')),
          par('Lista atualizada', Number.isFinite(d.idade_lista_h) ? `há ${d.idade_lista_h} h` : '—'),
        ]),
        Array.isArray(d.lista_seguranca) && d.lista_seguranca.length
          ? el('p', { classe: 'pequeno mono', texto: `Segurança: ${d.lista_seguranca.slice(0, 12).join(', ')}` }) : null,
      ];
    },
    contar: (fatos) => {
      const p = itens(fatos, 'pacotes')[0];
      return p ? p.dados.pendentes : null;
    },
    rotuloContagem: 'pendentes',
  },
  {
    id: 'ferramentas', titulo: 'Ferramentas', icone: 'ferramenta',
    tipos: ['protecao', 'auditd', 'crowdsec', 'fail2ban', 'lynis', 'yarax', 'wpcli'],
    corpo(fatos, mem, prazos, erros) {
      const linhas = [];
      for (const i of itens(fatos, 'protecao')) {
        linhas.push([cel(i, 'nome'), i.dados.ativa ? pastilha('ok', 'ativa') : pastilha(i.dados.instalada ? 'aviso' : 'neutro',
          i.dados.instalada ? 'parada' : 'ausente'), '']);
      }
      const NOMES = { auditd: 'auditd', crowdsec: 'CrowdSec', fail2ban: 'fail2ban', lynis: 'Lynis', yarax: 'YARA-X', wpcli: 'wp-cli' };
      for (const [tipo, nome] of Object.entries(NOMES)) {
        if (linhas.some((l) => l[0] === tipo)) continue;
        const i = itens(fatos, tipo)[0];
        if (i) {
          let detalhe = i.dados.versao ? `versão ${i.dados.versao}` : '';
          if (tipo === 'lynis' && Number.isFinite(i.dados.indice)) detalhe += ` · índice ${i.dados.indice}`;
          if (tipo === 'fail2ban' && Array.isArray(i.dados.jaulas)) detalhe += ` · ${i.dados.jaulas.length} jaulas`;
          linhas.push([nome, estadoFerramenta(i.dados.estado), detalhe]);
        } else if (erros[tipo]) {
          linhas.push([nome, pastilha('aviso', 'erro na coleta'), String(erros[tipo])]);
        } else {
          linhas.push([nome, pastilha('neutro', 'ainda não coletado'), '']);
        }
      }
      return tabela(['Ferramenta', 'Situação', 'Detalhe'], linhas, { max: 8, memoria: mem, rotulo: 'Ferramentas', chave: (n) => String(linhas[n][0]) });
    },
    contar: () => null,
  },
  {
    id: 'ia', titulo: 'IA local', icone: 'cerebro', tipos: ['ollama', 'ollama_modelo'],
    corpo(fatos, mem) {
      const o = itens(fatos, 'ollama')[0];
      const modelos = itens(fatos, 'ollama_modelo');
      return [
        o ? el('dl', {}, [
          par('Ollama', !o.dados.instalado ? pastilha('neutro', 'não instalado')
            : (o.dados.responde ? pastilha('ok', 'respondendo') : pastilha('aviso', o.dados.ativo ? 'não responde' : 'parado'))),
          par('Versão', String(o.dados.versao ?? '—')),
          par('Quem alcança', alcance(o.dados.alcance)),
        ]) : null,
        tabela(['Modelo', 'Tamanho', 'Na memória'], modelos.map((i) => [
          cel(i, 'nome'), cel(i, 'tamanho', (v) => formato.bytes(v)),
          i.dados.carregado ? pastilha('ok', 'sim') : pastilha('neutro', 'não'),
        ]), { max: 6, numericas: [1], memoria: mem, rotulo: 'Modelos', chave: (n) => modelos[n].chave, vazio: 'Nenhum modelo baixado.' }),
      ];
    },
    contar: (fatos) => (bloco(fatos, 'ollama_modelo') ? bloco(fatos, 'ollama_modelo').total : null),
    rotuloContagem: 'modelos',
  },
  {
    // Este quadro lê o bloco "ia" do instantâneo (montado pelo vigia só com nomes fixos, caminhos e números).
    id: 'ia_servidor', titulo: 'IA no servidor', icone: 'cerebro', bloco: 'ia', largo: true,
    corpo(ia, mem) {
      mem.s = mem.s || {};
      mem.c = mem.c || {};
      mem.m = mem.m || {};
      mem.a = mem.a || {};
      const servicos = lista(ia.servicos);
      const clientes = lista(ia.clientes);
      const modelos = lista(ia.modelos);
      const expostos = servicos.filter((s) => s.publico && !s.aceito).length;
      const estranhos = clientes.filter((c) => !c.aceito).length;
      const alertas = [];
      for (const c of lista(ia.chaves)) {
        if (!c.exposta_na_web && !c.legivel_por_outros) continue;
        const familias = Array.isArray(c.familias) && c.familias.length ? c.familias.map(fornecedor).join(', ') : 'IA';
        alertas.push({ chave: `c:${c.caminho}`, caminho: c.caminho, oque: `chave de ${familias}`,
          sinais: [c.exposta_na_web ? pastilha('critico', 'exposta na web') : null,
            c.legivel_por_outros ? pastilha('aviso', 'legível por outros') : null] });
      }
      for (const a of lista(ia.agentes)) {
        alertas.push({ chave: `a:${a.caminho}`, caminho: a.caminho, oque: 'arquivo de agente',
          sinais: (Array.isArray(a.motivos) ? a.motivos : []).map((m) => pastilha('grave', Object.hasOwn(MOTIVOS_IA, m) ? MOTIVOS_IA[m] : 'problema')) });
      }
      return [
        linhaResumo([
          expostos ? pastilha('grave', formato.plural(expostos, 'serviço de fora', 'serviços de fora'))
            : pastilha('ok', 'Nenhum serviço de IA exposto.'),
          estranhos ? pastilha('grave', formato.plural(estranhos, 'programa desconhecido', 'programas desconhecidos'))
            : null,
          alertas.length ? pastilha('critico', formato.plural(alertas.length, 'arquivo com problema', 'arquivos com problema'))
            : null,
          pastilha(ia.iscas ? 'acento' : 'neutro', ia.iscas ? formato.plural(ia.iscas, 'isca de IA vigiada', 'iscas de IA vigiadas')
            : 'sem iscas de IA'),
        ]),
        subtitulo('Serviços de IA em escuta'),
        tabela(['Serviço', 'Porta', 'Alcance'], servicos.map((s) => [
          String(s.titulo || s.servico || '—'),
          `${s.porta ?? '—'}/${s.proto || 'tcp'}`,
          etiquetaDoServico(s),
        ]), { max: 6, numericas: [1], memoria: mem.s, rotulo: 'Serviços de IA em escuta',
          chave: (n) => `${servicos[n].proto}/${servicos[n].endereco}/${servicos[n].porta}`,
          vazio: 'Nenhum serviço de IA exposto.' }),
        subtitulo('Quem está usando a IA local'),
        tabela(['Programa', 'Conexões', 'Situação'], clientes.map((c) => [
          c.unidade ? `${nomeDoPrograma(c.exe)} (${c.unidade})` : nomeDoPrograma(c.exe), String(c.conexoes ?? '—'),
          c.aceito ? pastilha('ok', 'conhecido') : pastilha('grave', 'desconhecido'),
        ]), { max: 6, numericas: [1], memoria: mem.c, rotulo: 'Quem usa a IA local',
          chave: (n) => `${clientes[n].exe}|${clientes[n].unidade}`, vazio: 'Ninguém usando a IA local agora.' }),
        subtitulo('Modelos instalados'),
        tabela(['Modelo', 'Tamanho', 'Na memória'], modelos.map((m) => [
          String(m.nome || '—'), Number.isFinite(m.tamanho) ? formato.bytes(m.tamanho) : '—',
          m.carregado ? pastilha('ok', 'sim') : pastilha('neutro', 'não'),
        ]), { max: 6, numericas: [1], memoria: mem.m, rotulo: 'Modelos instalados', chave: (n) => String(modelos[n].nome),
          vazio: 'Nenhum modelo instalado.' }),
        subtitulo('Alertas de arquivos'),
        tabela(['Arquivo', 'Problema'], alertas.map((a) => [
          el('div', {}, [el('div', { classe: 'mono quebra', texto: String(a.caminho || '—') }),
            el('div', { classe: 'pequeno texto-2', texto: a.oque })]),
          el('span', { classe: 'resumo-linha' }, a.sinais),
        ]), { max: 6, memoria: mem.a, rotulo: 'Alertas de arquivos de IA', chave: (n) => alertas[n].chave,
          vazio: 'Nenhuma chave de IA exposta nem arquivo de agente com problema.' }),
      ];
    },
    contar: (ia) => lista(ia.servicos).filter((s) => s.publico && !s.aceito).length,
    rotuloContagem: 'de fora',
  },
  {
    id: 'maquina', titulo: 'Máquina e discos', icone: 'servidor', tipos: ['maquina', 'disco'],
    corpo(fatos, mem) {
      const m = itens(fatos, 'maquina')[0];
      const discos = itens(fatos, 'disco');
      return [
        m ? el('dl', {}, [
          par('Nome', String(m.dados.hostname ?? '—')),
          par('Sistema', String(m.dados.distro_nome ?? '—')),
          par('Kernel', String(m.dados.kernel ?? '—')),
          par('Ligado há', Number.isFinite(m.dados.ligado_s) ? formato.duracao(m.dados.ligado_s) : '—'),
        ]) : null,
        tabela(['Montagem', 'Uso', 'Livre'], discos.map((i) => [
          cel(i, 'montagem'),
          pastilha(i.dados.uso_pct >= 90 ? 'critico' : (i.dados.uso_pct >= 80 ? 'aviso' : 'ok'), `${i.dados.uso_pct ?? '—'}%`),
          cel(i, 'livre_kb', (v) => formato.bytes(v * 1024)),
        ]), { max: 6, numericas: [2], memoria: mem, rotulo: 'Discos', chave: (n) => discos[n].chave }),
      ];
    },
    contar: (fatos) => (bloco(fatos, 'disco') ? bloco(fatos, 'disco').total : null),
    rotuloContagem: 'discos',
  },
];

// -- montagem -----------------------------------------------------------------------------
let partes = null;

function assinatura(fatos, erros, q) {
  return JSON.stringify(q.tipos.map((t) => [fatos[t] || null, erros[t] || null]));
}

/** Quadro que lê um bloco próprio do instantâneo (não os fatos). Instantâneo antigo sem o bloco: "Ainda não coletado". */
function desenharQuadroDeBloco(q, d) {
  const p = partes.quadros[q.id];
  const b = d[q.bloco] && typeof d[q.bloco] === 'object' && !Array.isArray(d[q.bloco]) ? d[q.bloco] : null;
  const sig = JSON.stringify(b);
  if (p.sig === sig) return;
  p.sig = sig;
  p.prazos = [];
  limpar(p.corpo);
  const ms = b ? formato.emMs(b.quando) : NaN;
  p.quando = Number.isFinite(ms) ? ms : null;
  texto(p.atualizado, p.quando === null ? '' : `atualizado ${formato.idade(p.quando)}`);
  const total = b && q.contar ? q.contar(b) : null;
  texto(p.contagem, Number.isFinite(total) ? `${formato.numero(total, 0)}${q.rotuloContagem ? ` ${q.rotuloContagem}` : ''}` : '');
  if (!b) {
    p.corpo.append(el('p', { classe: 'vazio', texto: 'Ainda não coletado.' }));
    return;
  }
  for (const no of [].concat(q.corpo(b, p.mem))) if (no) p.corpo.append(no);
}

function desenharQuadro(q, d) {
  if (q.bloco) {
    desenharQuadroDeBloco(q, d);
    return;
  }
  const p = partes.quadros[q.id];
  const fatos = d.fatos || {};
  const erros = d.erros_de_coleta || {};
  const sig = assinatura(fatos, erros, q);
  if (p.sig === sig) return;
  p.sig = sig;
  p.prazos = [];
  limpar(p.corpo);
  const presentes = q.tipos.filter((t) => bloco(fatos, t));
  const comErro = q.tipos.filter((t) => typeof erros[t] === 'string');
  let mais = null;
  for (const t of presentes) {
    const ms = formato.emMs(fatos[t].quando);
    if (Number.isFinite(ms) && (mais === null || ms > mais)) mais = ms;
  }
  p.quando = mais;
  texto(p.atualizado, mais === null ? '' : `atualizado ${formato.idade(mais)}`);
  const total = presentes.length ? (q.contar ? q.contar(fatos) : bloco(fatos, q.tipos[0]) && bloco(fatos, q.tipos[0]).total) : null;
  texto(p.contagem, Number.isFinite(total) ? `${formato.numero(total, 0)}${q.rotuloContagem ? ` ${q.rotuloContagem}` : ''}` : '');

  if (comErro.length && q.id !== 'ferramentas') {
    for (const t of comErro) {
      p.corpo.append(linhaResumo([pastilha('aviso', 'erro na coleta', { icone: 'alerta' }), el('span', { classe: 'pequeno', texto: `${t}: ${erros[t]}` })]));
    }
  }
  if (!presentes.length && q.id !== 'ferramentas') {
    if (!comErro.length) p.corpo.append(el('p', { classe: 'vazio', texto: 'Ainda não coletado.' }));
    return;
  }
  const conteudo = q.corpo(fatos, p.mem, p.prazos, erros);
  for (const no of [].concat(conteudo)) if (no) p.corpo.append(no);
}

function desenhar(estado) {
  const d = estado.instantaneo;
  if (!d || !partes) return;
  if (partes.seq === d.sequencia) return;
  partes.seq = d.sequencia;
  for (const q of QUADROS) desenharQuadro(q, d);
}

export default {
  id: 'aovivo',
  titulo: 'Ao vivo',
  curto: 'Ao vivo',
  icone: 'pulso',

  montar(raiz, ctx) {
    raiz.append(el('div', { classe: 'cabecalho-tela' }, [
      el('h1', { texto: 'Ao vivo' }),
      el('p', { texto: 'Tudo o que o Guardião vigia. Portas e processos a cada 10 s, sessões a cada minuto, o resto a cada 15 min.' }),
    ]));
    const grade = el('div', { classe: 'grade-auto grade-quadros' });
    partes = { quadros: {}, seq: null };
    for (const q of QUADROS) {
      const atualizado = el('span', { classe: 'cartao-meta' });
      const contagem = el('span', { classe: 'quadro-contagem' });
      const c = cartao({ titulo: q.titulo, icone: q.icone, classe: q.largo ? 'quadro-largo' : '', extra: el('span', { classe: 'quadro-estado' }, [contagem, atualizado]) });
      c.corpo.append(esqueleto(3));
      grade.append(c.cartao);
      partes.quadros[q.id] = { corpo: c.corpo, atualizado, contagem, mem: {}, prazos: [], sig: null, quando: null };
    }
    raiz.append(grade);
    ctx.aCadaSegundo(() => {
      if (!partes) return;
      for (const p of Object.values(partes.quadros)) {
        if (p.quando !== null) texto(p.atualizado, `atualizado ${formato.idade(p.quando)}`);
        for (const pr of p.prazos) texto(pr.no, formato.regressiva(pr.expira));
      }
    });
    desenhar(ctx.estado);
  },

  atualizar(ctx) {
    if (ctx.mudou.includes('instantaneo')) desenhar(ctx.estado);
  },

  desmontar() {
    partes = null;
  },
};
