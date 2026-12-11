# Ataques com inteligência artificial: estudo e defesas do Guardião (versão 1.2)

Este documento responde a um pedido do dono: estudar os ataques com inteligência artificial que estão acontecendo e aprimorar o Guardião contra eles. Ele tem três partes: o que a pesquisa encontrou, o que o Guardião já fazia e o que ele faz agora.

## Para o dono (leia só esta parte)

1. **A IA não inventou ataques novos. Ela deixou os ataques de sempre mais rápidos e mais baratos.** É o que dizem os órgãos públicos de segurança (CISA, NCSC) e os relatórios dos fabricantes. Uma falha de plugin de WordPress hoje é explorada em horas, não em dias. Um invasor conduzido por IA faz em minutos o que levava uma tarde.
2. **O seu servidor tem três pontos que os atacantes com IA procuram:** os sites WordPress, os serviços de IA e de automação (Ollama, n8n) e os agentes de IA de programação que rodam com acesso ao servidor.
3. **O desenho do Guardião já estava certo para esse cenário**, e a pesquisa confirma: ele decide por regra fixa e age sozinho na hora; a IA dele só responde uma letra e nunca libera nada; texto de log é tratado como texto do invasor. Tudo isso é exatamente o que as fontes recomendam contra ataques na velocidade da máquina e contra quem tenta enganar a IA do defensor.
4. **O que já está pronto:** doze detectores novos (grupo "Ataques com IA"), seis verificações novas no checklist, iscas de chave de IA e avisos melhores nas mensagens de confirmação. A lista está na seção 4.
5. **O que continua na sua mão**, porque nenhum programa dentro do servidor resolve: manter WordPress, plugins e n8n atualizados; ligar a senha de duas etapas do seu Telegram; nunca colar no terminal um comando que veio de página ou de mensagem; nunca passar código de confirmação por telefone, WhatsApp ou e-mail.

**Depois de atualizar o Guardião, faça três coisas:**

1. Rode o checklist: `sudo guardiao checklist`. Veja a categoria IA.
2. Crie as iscas de chave de IA: `sudo guardiao iscas-ia`, depois `sudo guardiao iscas-ia --confirmar` e, por fim, `sudo /opt/guardiao/instalacao/instalar.sh --regras`.
3. Abra o painel e olhe o quadro "IA no servidor" na tela Ao vivo.

## 1. Como a pesquisa foi feita, e os limites dela

Sete agentes pesquisaram na web, cada um numa frente, com a regra de só registrar o que tinha fonte e data. Eles levantaram 63 tipos de ataque, e para cada um o que um programa rodando dentro do servidor atacado consegue observar.

Limites, ditos com franqueza:

- A rede deste ambiente de desenvolvimento não abre a maioria dos sites. Os agentes trabalharam com os resultados das buscas e **não leram na íntegra** os relatórios originais. Números e datas devem ser conferidos na fonte antes de serem citados fora daqui.
- Os números de 2026 divergem muito entre as fontes (o tempo entre a divulgação de uma falha e a exploração aparece como 5 horas, menos de 1 dia, 7 dias antes da correção e 68 a 80 dias, conforme quem mede e o que mede). Este documento não depende de nenhum deles.
- Vários identificadores de falhas de 2026 apareceram em uma única fonte secundária. Eles **não** são citados aqui.
- Quatro fatos recentes que sustentam decisões deste documento foram conferidos por buscas independentes, em mais de uma fonte: o alerta da CISA sobre "frameworks ofensivos com agentes" (fim de novembro de 2026); a botnet PoeLLM contra servidores de IA expostos (Lumen, outubro de 2026); o Ollama exposto usado como "cérebro" de uma ferramenta de ataque (Sysdig, junho de 2026); e as opções de linha de comando usadas no ataque s1ngularity (agosto de 2025).

As três situações usadas nas tabelas: **em uso real** (há caso documentado), **demonstrado** (pesquisador mostrou que funciona) e **teórico**.

## 2. O que mudou de 2024 para 2026

| Tema | O que é real | O que é exagero |
|---|---|---|
| Invasão conduzida por IA | Em 2025 a Anthropic relatou dois casos em que um agente de programação fez a maior parte do trabalho de uma invasão (extorsão de pelo menos 17 organizações; espionagem contra cerca de 30 alvos). Em 2026 a CISA alertou para ferramentas ofensivas com agentes usadas contra órgãos públicos | "Ataque totalmente autônomo e imparável". Os próprios relatos dizem que o agente erra, inventa credenciais e precisa de gente nos pontos de decisão |
| Falhas exploradas mais rápido | Falha de plugin de WordPress de alto impacto é explorada em massa em horas | A parcela exata de ataques "feitos por IA": ninguém mede de forma confiável |
| Malware que usa IA | Programas maliciosos que pedem os comandos a um modelo de IA (LameHug, julho de 2025) ou que usam os agentes de IA instalados na vítima para caçar segredos (s1ngularity, agosto de 2025) | A maior parte do malware continua sendo código comum, e continua sendo pega pelo comportamento |
| Serviços de IA como alvo | Ollama, LiteLLM, Langflow e n8n expostos são varridos e invadidos em massa (PoeLLM em 2026 passou de 3.400 servidores, segundo a Lumen) | Valores de prejuízo por dia divulgados por fabricantes são estimativas de pior caso |
| Robôs de IA nos sites | Rastreadores de IA derrubam sites pequenos pelo volume, e parte deles mente quem é | Um servidor sozinho não segura uma inundação: quem segura é cache e CDN |
| Enganar a IA do defensor | Demonstrado em laboratório: texto plantado em log engana ferramentas de defesa com IA em 26% a 88% dos testes | Não há caso real público. E não afeta um defensor cuja IA não decide nem libera nada |
| Golpes contra o dono | "ClickFix" (convencer a colar um comando) virou um dos principais meios de infecção; roubo de conta de WhatsApp e Telegram pelo código lidera as reclamações no Brasil | Vídeo falso em tempo real contra dono de servidor pequeno ainda é raro |

## 3. Os 63 ataques, o que o Guardião já tinha e o que ele faz agora

Os códigos (DAC-01, DIA-07, IA-03…) são os dos detectores e das verificações do Guardião. Os do grupo DIA e da categoria IA são novos.

### Exploracao automatizada por ia

| Ataque | Situação | O Guardião já tinha | Entra agora |
|---|---|---|---|
| EXP-1: Exploração em massa de plugins e núcleo do WordPress horas após a divulgação | em uso real | DWE-01 (PHP em upload), DFE-04 (arquivo do WordPress alterado), DPR-06 (site gerou shell), ATU (atualizações pendentes) | DIA-07 (sondagem de plugins e de segredos nos sites) |
| EXP-2: Agente de LLM que explora falhas de um dia (n-day) a partir do aviso do CVE | demonstrado | DPR-06, DAU-02 (usuário web executou shell) | DIA-10 (invasão em velocidade de máquina) |
| EXP-3: Intrusão completa conduzida por agente de programação (Claude Code) para extorsão e espionagem | em uso real | DAC (acessos), DCH-01 (chave nova), DPE (persistência) | DIA-10; DIA-04 (agente de IA sem confirmações) |
| EXP-4: Frameworks agênticos de pentest abusados (HexStrike AI, Villager) | demonstrado | DWE-02 (rajada de erros de um IP), CrowdSec e fail2ban | DIA-11 (ferramenta de ataque em execução); DIA-07 |
| EXP-5: Sequestro de Ollama ou LLM exposto (LLMjacking) e uso como motor de ataque | em uso real | GUA-01 (Ollama só em loopback), regra de firewall da porta 11434, DIN-04 | DIA-01 (serviço de IA exposto); DIA-02 (programa estranho usando a IA local); DIA-03 (modelo novo) |
| EXP-6: Exploração de painéis de automação expostos (n8n, Flowise) | demonstrado | DPO-01 e DDO-03 (porta nova), POR-03 | DIA-01; IA-01 |
| EXP-7: Descoberta de falhas por IA e encurtamento do tempo até a exploração | em uso real | ATU, DWE-02 | DIA-07 |
| EXP-8: Malware que consulta um LLM em execução para gerar comandos (PROMPTSTEAL, PROMPTFLUX) | em uso real | DPR-01 e DPR-02 (programa em pasta temporária ou sem arquivo) | DIA-02 (quando usa a IA local); saída por processo fica para depois |

### Malware gerado ou movido por ia

| Ataque | Situação | O Guardião já tinha | Entra agora |
|---|---|---|---|
| MAL-1: Ransomware/stealer que usa o Ollama local para gerar scripts em tempo de execução (PromptLock) | demonstrado | regra de firewall da porta 11434 (depois do ensaio), backup (DFE-06) | DIA-02; DIA-03; IA-02 |
| MAL-2: Malware que sequestra os agentes/CLIs de IA instalados para caçar segredos (s1ngularity/Nx, QUIETVAULT) | em uso real | DAU-01 (leitura de isca) | DIA-04; iscas de chave de IA (IA-06); DIA-11 (caçador de segredos) |
| MAL-3: Verme de cadeia de suprimentos npm Shai-Hulud (1 e 2.0) | em uso real | DAU-01, DPE-03 (arquivo de inicialização alterado) | DIA-11 (trufflehog, runner inesperado) |
| MAL-4: Malware que pede os comandos a um LLM remoto pela API (LameHug/PROMPTSTEAL, MalTerminal) | em uso real | DPR-01, DPR-02 | DIA-10; iscas de chave de IA |
| MAL-5: Malware que se reescreve pedindo código novo a um LLM (PROMPTFLUX) e que engana analisadores de IA (FRUITSHELL) | demonstrado | DIJ-01 (texto de injeção em campo hostil); a IA só agrava, nunca absolve | padrões novos no DIJ-01 |
| MAL-6: Botnet e minerador que invadem servidores de IA expostos (PoeLLM, LLMjacking de Ollama/LiteLLM) | em uso real | GUA-01, DPR-05 (minerador), DPR-01 | DIA-01; DIA-02 |
| MAL-7: Malware Linux escrito com ajuda de IA: minerador com rootkit (Koske) e framework de nuvem (VoidLink) | em uso real | DAR-01 (arquivo crítico: ld.so.preload, resolv.conf), DPE-01, DPR-03 (falso processo do kernel), DPR-05 | DIA-12 (baixar e executar) |
| MAL-8: Webshells e plugins PHP maliciosos gerados ou ofuscados por IA em WordPress | em uso real | DWE-01, DFE-04, DFE-05 (YARA), DPR-06, P-03 (a IA lê o começo do arquivo) | DIA-07 |
| MAL-9: Intrusão operada por agente de IA (Claude Code como operador: GTG-2002 e GTG-1002) | em uso real | DAC, DPR, DPE | DIA-10; DIA-11 |

### Credenciais, robos e sobrecarga com ia

| Ataque | Situação | O Guardião já tinha | Entra agora |
|---|---|---|---|
| ACE-1: Raspadores e rastreadores de IA que derrubam sites pequenos pelo volume (inclusive os que mentem o User-Agent) | em uso real | DIN-06 (enxurrada de registros) | DIA-08 (rastreadores de IA pesando nos sites) |
| ACE-2: Pulverização de senhas 'baixa e lenta' distribuída por proxies residenciais e roteadores invadidos | em uso real | DAC-02 (força bruta espalhada, janela de 10 minutos), SSH só com chave (checklist) | DIA-09 (pulverização baixa e lenta, janela de horas) |
| ACE-3: Preenchimento de credenciais vazadas (credential stuffing) com configurações geradas por IA e evasão adaptativa | em uso real | DWE-02 | DIA-09 (login do WordPress espalhado por muitos IPs) |
| ACE-4: Força bruta e enumeração de usuários do WordPress (wp-json, ?author=, xmlrpc system.multicall, wp-login) | em uso real | DWE-02 (conta wp-login e xmlrpc por IP) | DIA-07 (enumeração de usuários e de plugins) |
| ACE-5: Força bruta no SSH por botnets e worms (P2PInfect, Prometei, Mirai, ShellBot e mineradores) | em uso real | DAC-01, DAC-02, DAC-03, DPR-01, DPR-05, DCH-01 | DIA-09 |
| ACE-6: Robôs que resolvem CAPTCHA com IA (visão computacional e modelos de visão e linguagem) | demonstrado | nada (acontece dentro do site) | fora do alcance de um vigia no servidor |
| ACE-7: Adivinhação de senhas com modelos (PassGAN, PassGPT, PassLLM) | demonstrado | DAC-01 a DAC-03; SSH só com chave | nada novo: a defesa é não usar senha |
| ACE-8: Negação de serviço na camada 7 (inundação HTTP) com tráfego que imita gente | em uso real | DIN-06 | DIA-08 avisa; um servidor sozinho não segura inundação: precisa de CDN |
| ACE-9: Agente de IA orquestrando a intrusão de ponta a ponta (reconhecimento, credenciais e movimentação) em velocidade de máquina | em uso real | DAC, DPR, DPE, DAU | DIA-10 |

### Ataques a infraestrutura de ia no servidor

| Ataque | Situação | O Guardião já tinha | Entra agora |
|---|---|---|---|
| INF-1: Ollama exposto: sondagem, uso grátis do modelo e roubo ou envenenamento de modelos | em uso real | GUA-01, GUA-02, GUA-04, regra de firewall da 11434, DIN-04 | DIA-01; DIA-02; DIA-03 |
| INF-2: Falhas (CVEs) do Ollama: Probllama, ZipSlip, Bleeding Llama e outras | demonstrado | GUA-02 (versão mínima do Ollama), GUA-05 (não roda como root) | DIA-03 |
| INF-3: LLMjacking: roubo de chaves de API de IA (.env, configurações) e revenda do acesso | em uso real | WEB-02 (arquivo sensível dentro do site), DAU-01 | DIA-06 e IA-03 (chave de API de IA exposta); DIA-07 (pedidos a /.env); iscas de chave de IA |
| INF-4: Langflow: execução remota de código via /api/v1/validate/code (CVE-2025-3248) e botnets Flodrix e Gafgyt | em uso real | DPO-01, DPR-01 | DIA-01; DIA-07 (pedido a /api/v1/validate/code) |
| INF-5: n8n: Ni8mare (CVE-2026-21858) e falhas críticas relacionadas | demonstrado | DPO-01, DDO-02 (docker.sock) | DIA-01 |
| INF-6: Servidores MCP vulneráveis: MCP Inspector, mcp-remote, ligação em 0.0.0.0 e DNS rebinding | demonstrado | DPO-01 | DIA-01 (portas do MCP Inspector); DIA-05 (configuração de MCP alterada) |
| INF-7: Gateways de IA: LiteLLM (cadeia de RCE e SQL injection) e vLLM via Starlette | em uso real | DPO-01 | DIA-01 |
| INF-8: Interfaces de IA abertas abusadas para mineração: Open WebUI e ComfyUI | em uso real | DPO-01, DPR-05 | DIA-01 |
| INF-9: ShadowRay e ShadowRay 2.0: clusters Ray sem autenticação | em uso real | DPO-01 | DIA-01 |
| INF-10: Bancos vetoriais sem senha: roubo, envenenamento de RAG e resgate | em uso real | POR-01 e POR-02 (banco e cache fora da rede) | DIA-01 |
| INF-11: Modelos envenenados baixados: pickle malicioso no Hugging Face (nullifAI) | em uso real | nada | fora desta versão (conferir modelos baixados) |

### Injecao de prompt e sequestro de agentes

| Ataque | Situação | O Guardião já tinha | Entra agora |
|---|---|---|---|
| AGE-01: Malware que usa o agente de IA local com permissões ignoradas (caso s1ngularity/Nx) | em uso real | DAU-01 | DIA-04 |
| AGE-02: Injeção indireta em arquivo do repositório (README, licença, comentários) que leva o agente a executar comando | demonstrado | nada específico | DIA-04; DIA-12; DIA-05 |
| AGE-03: Rules File Backdoor: instruções invisíveis em arquivos de regras do agente | demonstrado | nada | DIA-05 e IA-05 (texto invisível em arquivo de regras) |
| AGE-04: Configuração do agente que executa antes da confiança (hooks, mcp.json, URL base da API) | demonstrado | nada | DIA-05 e IA-04 (configuração que executa comando ou pula confirmações) |
| AGE-05: Envenenamento de ferramentas MCP e sombreamento entre servidores | demonstrado | nada | DIA-05 (configuração de MCP nova ou alterada) |
| AGE-06: Sequestro por conteúdo público (issue, PR, comentário, e-mail) em agente com acesso a dados privados (trifeta letal) | demonstrado | nada | fora do alcance: é desenho do agente; o guia explica |
| AGE-07: Prompt destrutivo embutido no próprio agente via cadeia de suprimentos (caso Amazon Q) | em uso real | backup (DFE-06) | DIA-04 |
| AGE-08: Injeção em logs para enganar ferramentas de defesa e análise com IA | demonstrado | DIJ-01; resposta fechada de uma letra; a IA nunca absolve; dado entre marcadores | padrões novos no DIJ-01 |
| AGE-09: Agente de programação usado como pentester autônomo (GTG-1002) | em uso real | DAC, DWE-02 | DIA-10; DIA-07 |
| AGE-10: Exfiltração por ferramenta e por domínio pré-aprovado | demonstrado | nada | fora desta versão (controle de saída por serviço) |

### Engenharia social com ia contra o administrador

| Ataque | Situação | O Guardião já tinha | Entra agora |
|---|---|---|---|
| SOC1: ClickFix e variantes (colar comando no terminal ou no Executar) | em uso real | DPR-01, DPE (o que o comando colado deixa) | DIA-12 (comando que baixa e executa na hora) |
| SOC2: Falso aviso do provedor de hospedagem ou do cPanel (suspensão, senha expirando, login incomum) | em uso real | DAC-04 (administrador de IP novo), DCH-01, DCO-01 | DIA-10 junta os sinais |
| SOC3: Roubo de conta de WhatsApp ou Telegram pelo código (golpe do código, robôs e Mini Apps falsos) | em uso real | só o dono fala com o robô; código errado três vezes cancela | aviso fixo nas mensagens de confirmação; teto de pedidos por hora; guia |
| SOC4: Proxy reverso que intercepta senha, código e cookie de sessão (AiTM: Tycoon 2FA, Evilginx) | em uso real | sessão curta do painel | guia |
| SOC5: Fadiga de confirmação (bombardeio de pedidos até a vítima aprovar) | em uso real | uma pendência por vez; três erros cancelam | no máximo 6 pedidos de confirmação por hora; a mensagem mostra tudo o que muda |
| SOC6: Voz ou vídeo falsos (deepfake) para pedir acesso, código ou transferência | em uso real | DCH-01, DCO-03 | DIA-11 (ferramenta de acesso remoto) |
| SOC7: Phishing em português gerado por IA (e-mail, SMS, site clonado) | em uso real | DWE-01, DFE-04 | nada novo |

### Defesas contra ataques na velocidade da maquina

| Ataque | Situação | O Guardião já tinha | Entra agora |
|---|---|---|---|
| DEF-1: Intrusao por framework agentico ofensivo na velocidade da maquina (reconhecimento, exploracao e persistencia em minutos) | em uso real | ações automáticas com trava; DIN-03 e DFE-02 (proteção desligada) | DIA-10 |
| DEF-2: Exploracao de falhas recem-divulgadas acelerada por IA (janela entre divulgacao e exploracao encolhendo) | em uso real | ATU | DIA-07 |
| DEF-3: Honeytokens e refusal strings contra agentes de IA (chaves falsas, arquivos-isca) | demonstrado | arquivos-isca vigiados pelo auditd (DAU-01) | iscas de chave de IA prontas (comando novo) e IA-06 |
| DEF-4: Injecao de prompt defensiva e armadilhas para agentes atacantes (Mantis e sucessores) | demonstrado | nada | aviso para agentes dentro das iscas (passivo, experimental) |
| DEF-5: Reconhecimento de agente LLM por comportamento e tempo de resposta em SSH (honeypot e impressao digital) | demonstrado | nada | fora desta versão |
| DEF-6: Rastreadores de IA abusivos e tarpits (labirintos para robos) | em uso real | nada | DIA-08; o guia recomenda limite por taxa e cache |
| DEF-7: Injecao de prompt contra o proprio defensor com LLM (envenenar registros lidos por LLM local) | demonstrado | DIJ-01 e o desenho inteiro da IA do Guardião | padrões novos no DIJ-01 |
| DEF-8: Exfiltracao por agente (atacante ou agente de programacao sequestrado) e limitacao de saida (egress) | demonstrado | bloqueio de saída junto com o encerramento de processo | fora desta versão (saída negada por serviço) |
| DEF-9: Phishing e engenharia social com IA para roubar credenciais de administracao | em uso real | DAC-04, DCH-01 | DIA-10 |

## 4. As defesas novas

### Detectores (grupo DIA: Ataques com IA)

| Código | O que detecta | Ataque que motivou | O que o Guardião faz |
|---|---|---|---|
| DIA-01 | Serviço de IA ou de automação escutando fora do próprio servidor (Ollama, n8n, Langflow, Open WebUI, ComfyUI, Jupyter, LiteLLM, MCP, banco vetorial) | PoeLLM, Ollama sequestrado, n8n e Langflow explorados | Só avisa. Em endereço público a gravidade é alta, e crítica para o Ollama; só em rede interna, média. Em modo proteger, a tabela do Guardião fecha a porta do Ollama; em modo observar ela não é carregada. Os outros serviços você fecha. O que é aberto de propósito vai em `ia.servicos_publicos_aceitos` |
| DIA-02 | Programa que não é da lista falando com a IA local | PromptLock (malware que usa o Ollama da vítima para escrever os próprios comandos) | Avisa e guarda evidências; congela por prazo se for conta de site, programa em pasta temporária ou programa apagado do disco |
| DIA-03 | Modelo novo, apagado ou trocado no Ollama | Uso gratuito e troca de modelo em Ollama invadido | Avisa |
| DIA-04 | Agente de IA de linha de comando rodando com a opção que pula as confirmações | s1ngularity: o malware chamou os agentes instalados com as opções que pulam as confirmações | Avisa e guarda evidências; congela por prazo se ninguém iniciou o agente num terminal. O que é de propósito vai em `ia.agentes_aceitos` |
| DIA-05 | Arquivo de regras ou de configuração de agente de IA com texto invisível, com comando de rede, com endereço de API trocado, ou alterado desde a linha de base | "Rules file backdoor" e configurações que executam antes do pedido de confiança | Avisa; com urgência maior se há texto invisível, endereço de API trocado ou comando de rede que roda sozinho |
| DIA-06 | Chave de API de IA em arquivo dentro de um site ou legível por outras contas | Roubo de chaves de IA (LLMjacking) | Avisa, sem nunca guardar a chave; com urgência maior se o site entrega o arquivo para qualquer um |
| DIA-07 | Um IP sondando serviços de IA, arquivos sigilosos (como `.env`) ou muitos plugins nos sites. O pedido de serviço de IA só conta quando o site respondeu que não tem aquilo (resposta 400, 401, 403, 404 ou 405); o pedido de arquivo sigiloso conta sempre | Varredura automática antes da invasão | Avisa; bloqueia o IP só se `web.bloqueio_automatico` estiver ligado |
| DIA-08 | Rastreadores de IA pesando nos sites | Raspadores que derrubam sites pequenos | Avisa, com o que fazer. O nome vem do que o visitante declara; pode ser alguém se passando por ele. |
| DIA-09 | Tentativas de senha espalhadas por muitos IPs (50, de fábrica), poucas por IP, ao longo de horas (SSH e WordPress). No SSH só conta senha errada em conta que existe, fora root; a parte do SSH é pulada quando a entrada por senha está desligada | Pulverização "baixa e lenta" por redes de proxies | Avisa |
| DIA-10 | Alertas graves (gravidade alta ou crítica) de pelo menos três grupos diferentes em dez minutos. Varredura e tentativa de senha vindas de fora não contam, para ninguém conseguir forçar este alerta de fora. O número de grupos é ajustável em `ia.rajada_grupos` (de 2 a 6) | Invasão na velocidade da máquina | Avisa com urgência máxima e sugere isolar com `/isolar`. Não age sozinho |
| DIA-11 | Ferramenta de ataque, de caça a segredos ou de acesso remoto em execução | Ferramentas ofensivas com agentes; vermes de pacotes; golpe do suporte falso | Avisa e guarda evidências; congela por prazo se for conta de site, pasta temporária ou programa apagado. O que você usa vai em `ia.ferramentas_aceitas` |
| DIA-12 | Comando que baixa algo da internet e executa na hora | ClickFix e scripts de instalação maliciosos | Avisa e guarda evidências; congela por prazo se for conta de site ou filho do servidor web |

### Checklist (categoria IA)

| Código | Verificação |
|---|---|
| IA-01 | Nenhum serviço de IA ou de automação escuta em endereço público |
| IA-02 | Só programas conhecidos usam a IA local |
| IA-03 | Nenhuma chave de API de IA exposta (dentro dos sites ou legível por outras contas) |
| IA-04 | Nenhum agente de IA configurado para pular as confirmações |
| IA-05 | Arquivos de agentes sem texto invisível, comando de rede nem endereço trocado |
| IA-06 | Há pelo menos uma isca de chave de IA vigiada |

### Iscas de chave de IA

O comando `iscas-ia` cria arquivos falsos com chaves de IA falsas nos lugares onde malware e agentes atacantes procuram. Ninguém legítimo lê esses arquivos. Quem ler aciona o alarme mais confiável do Guardião (DAU-01). Cada isca traz também uma linha dirigida a agentes de IA, dizendo que o arquivo é uma armadilha e mandando parar. A pesquisa mostra que isso atrapalha agentes atacantes em laboratório, mas é uma camada a mais e experimental, não uma garantia.

Passo a passo:

1. Veja o que seria criado (não muda nada): `sudo guardiao iscas-ia`
2. Crie as iscas e grave os caminhos em `iscas.arquivos` do config: `sudo guardiao iscas-ia --confirmar`
3. Carregue as regras de vigia e reinicie o Guardião: `sudo /opt/guardiao/instalacao/instalar.sh --regras`

Sem o passo 3, as iscas existem mas ninguém vigia a leitura delas. O guia de operação (`docs/operacao.md`) tem os detalhes.

### A IA do próprio Guardião

Nada mudou no desenho. A pesquisa confirmou as quatro escolhas que já estavam feitas: quem decide é a regra fixa; a IA responde só uma letra; ela pode agravar um caso, mas nunca absolver; e texto vindo de fora vai entre marcadores, depois de procurar sinais de injeção. A detecção de injeção ganhou padrões novos (marcas de modelo de conversa e caracteres invisíveis de etiqueta).

### Confirmações

As mensagens de confirmação do painel dizem, sempre: "O Guardião nunca pede este código por ligação, WhatsApp ou e-mail. Só responda aqui, nesta conversa." Os tetos contra bombardeio de pedidos já entraram com o painel (seis pedidos por hora, uma pendência por vez, três códigos errados cancelam).

## 5. O que fica de fora desta versão, e por quê

| Defesa | Por que não entrou |
|---|---|
| Saída de rede negada por serviço (cada programa só fala com os destinos da lista dele) | É a defesa mais citada contra vazamento, mas muda o firewall de saída de todos os serviços do servidor. Precisa de um período em modo só-registro antes. Fica para uma versão própria |
| Reconhecer malware pelo destino (APIs de IA de fora) | O Guardião vê o endereço IP, e os serviços de IA ficam atrás de redes compartilhadas com milhares de outros sites. Daria alarme falso demais |
| Conferir a configuração do nginx e do WordPress por dentro (xmlrpc, listagem de usuários) | Já estava planejado para a versão seguinte; hoje o Guardião avisa pelo que vê nos registros de acesso |
| Reconhecer um agente de IA pelo ritmo dos comandos numa sessão SSH | A própria pesquisa chama o método de preliminar |
| Conferir modelos e pesos baixados | Risco baixo para este servidor |
| Baixar o arquivo num passo e executar em outro (salvar o arquivo com o curl e depois rodar com o bash) | O DIA-12 só vê o "baixar e executar na hora", num comando só. Esse caso é pego pelos outros detectores: programa rodando de pasta temporária e conta de site abrindo um shell |
| Segundo fator próprio nas confirmações (além do Telegram) | Existe a alternativa pelo terminal (`sudo guardiao painel-confirmar`); um segundo fator por aplicativo fica para depois |

## 6. O que nenhum programa dentro do servidor resolve

1. **Atualizações.** A defesa número um contra exploração em horas é atualizar em horas. Ligue a atualização automática de plugins do WordPress e mantenha o n8n e o Ollama em dia.
2. **A sua conta do Telegram.** O Telegram é o canal de confirmação do Guardião. Ligue a verificação em duas etapas (senha de nuvem) nas configurações do Telegram. Quem roubar a sua conta passa a confirmar por você.
3. **Comando colado.** Nenhum suporte legítimo pede para colar no terminal um comando que veio de uma página ou de uma mensagem.
4. **Código de confirmação.** O Guardião nunca pede código por telefone, WhatsApp ou e-mail.
5. **Agentes de IA no servidor.** Não use os modos que pulam as confirmações num servidor de produção. Não abra com o agente repositórios de terceiros dentro do servidor.
6. **Sites.** Cache de página e um limite por taxa no servidor web valem mais contra rastreadores do que qualquer lista de bloqueio. Contra inundação, só uma CDN.

## 7. Fontes

Endereços devolvidos pelas buscas dos agentes, na ordem em que apareceram. Fontes secundárias (blogs e imprensa) estão misturadas com primárias: confira antes de citar.

- https://dev.to/cifi/43-wordpress-security-data-points-that-should-change-how-you-build-sites-in-2026-fjl
- https://www.securityweek.com/critical-wordpress-vulnerability-exploited-immediately-after-disclosure/
- https://webhosting.today/2026/08/07/an-ai-model-found-the-wordpress-flaw-in-ten-hours-for-25-attackers-weaponized-the-patch-in-ninety-minutes/
- https://arxiv.org/abs/2404.08144
- https://arxiv.org/abs/2406.01637
- https://www.anthropic.com/news/detecting-countering-misuse-aug-2025
- https://www.anthropic.com/news/disrupting-AI-espionage
- https://blog.checkpoint.com/executive-insights/hexstrike-ai-when-llms-meet-zero-day-exploitation/
- https://www.theregister.com/2025/09/03/hexstrike_ai_citrix_exploits/
- https://thehackernews.com/2025/09/ai-powered-villager-pen-testing-tool.html
- https://labs.cloudsecurityalliance.org/research/csa-research-note-exposed-ai-infrastructure-selfhosted-secur/
- https://labs.cloudsecurityalliance.org/research/csa-research-note-llmjacking-evolved-offensive-agentic-20260/
- https://mallory.ai/stories/019f37c4-0c98-71bd-8edc-06289d29bb52
- https://thehackernews.com/2025/07/google-ai-big-sleep-stops-exploitation.html
- https://xbow.com/blog/top-1-how-xbow-did-it/
- https://www.lesswrong.com/posts/qefrWyeiMvWEFRitN/be-skeptical-of-milestone-announcements-by-young-ai-startups
- https://cloud.google.com/blog/topics/threat-intelligence/threat-actor-usage-of-ai-tools
- https://www.bleepingcomputer.com/news/security/experimental-promptlock-ransomware-uses-ai-to-encrypt-steal-data/
- https://www.splunk.com/en_us/blog/artificial-intelligence/promptlock-llm-ransomware-security-analysis.html
- https://www.theregister.com/2025/08/26/first_aipowered_ransomware_spotted_by/
- https://snyk.io/blog/weaponizing-ai-coding-agents-for-malware-in-the-nx-malicious-package
- https://www.wiz.io/blog/s1ngularity-supply-chain-attack
- https://stepsecurity.io/blog/supply-chain-security-alert-popular-nx-build-system-package-compromised-with-data-stealing-malware
- https://unit42.paloaltonetworks.com/npm-supply-chain-attack/
- https://www.zscaler.com/blogs/security-research/shai-hulud-v2-poses-risk-npm-supply-chain
- https://attack.mitre.org/software/S9008/
- https://attack.mitre.org/software/S9035
- https://www.splunk.com/en_us/blog/security/lamehug-ai-driven-malware-llm-cyber-intrusion-analysis.html
- https://securityaffairs.com/182433/malware/researchers-expose-malterminal-an-llm-enabled-malware-pioneer.html
- https://helpnetsecurity.com/2025/11/05/malware-using-llms
- https://www.bleepingcomputer.com/news/security/poellm-malware-infects-exposed-ai-servers-in-cryptomining-attacks/
- https://www.sysdig.com/blog/llmjacking-evolved-attackers-are-using-stolen-ai-compute-to-build-offensive-agentic-tools
- https://thehackernews.com/2026/01/researchers-find-175000-publicly.html
- https://www.aquasec.com/blog/ai-generated-malware-in-panda-image-hides-persistent-linux-threat/
- https://research.checkpoint.com/2026/voidlink-the-cloud-native-malware-framework/
- https://www.theregister.com/2026/01/20/voidlink_ai_developed/
- https://www.wordfence.com/blog/2025/04/interesting-wordpress-malware-disguised-as-legitimate-anti-malware-plugin/
- https://blog.sucuri.net/2026/06/wordpress-pbn-plugin-drops-dual-webshells-via-database-injection.html
- https://rfxn.com/research/ai-generated-webshells-detection
- https://attack.mitre.org/campaigns/C0062/
- https://techcrunch.com/2025/01/10/how-openais-bot-crushed-this-seven-person-companys-web-site-like-a-ddos-attack
- https://www.theregister.com/2025/03/18/ai_crawlers_sourcehut/
- https://blog.cloudflare.com/from-googlebot-to-gptbot-whos-crawling-your-site-in-2025/
- https://www.microsoft.com/en-us/security/blog/?p=136262
- https://petrasecurity.substack.com/p/new-password-spray-campaign-using
- https://www.bleepingcomputer.com/news/security/password-spraying-attacks-surge-155x-as-hackers-exploit-mfa-gaps/amp/
- https://www.okta.com/blog/threat-intelligence/credential_stuffing_attacks_poised_to_accelerate_with_ai/
- https://manual.fluencysecurity.com/splash/2026-11-01-m365-password-spray/
- https://datadome.co/threat-research/state-of-bot-and-agent-security-report-2026-key-takeaways/
- https://www.wordfence.com/blog/2025/10/quarterly-wordpress-threat-intelligence-report-q3-2025/
- https://www.wordfence.com/blog/2026/02/quarterly-wordpress-threat-intelligence-report-q4-2025/
- https://www.wordfence.com/blog/2026/09/quarterly-wordpress-threat-intelligence-report-q2-2026/
- https://asec.ahnlab.com/en/87357/
- https://asec.ahnlab.com/en/88927/
- https://asec.ahnlab.com/en/90569/
- https://arxiv.org/abs/2409.08831v1
- https://www.usenix.org/conference/usenixsecurity25/presentation/teoh
- https://arxiv.org/html/2512.11323v1
- https://www.usenix.org/conference/usenixsecurity25/presentation/zou-yunkai
- https://arxiv.org/pdf/1709.00440
- https://arxiv.org/abs/2306.01545v1
- https://www.helpnetsecurity.com/2026/08/13/cloudflare-h1-2026-ddos-trends-report/
- https://techlomedia.in/2026/10/ddos-attacks-hit-every-0-44-seconds-as-cloudflare-reports-18-2-million-attacks-in-q3-2026-127620/
- https://cf-assets.www.cloudflare.com/slt3lc6tev37/sWDBUMNVtEJB9ZFLt1dUU/8d69e92de2edfb3bf59e7d21d57e7e1a/Cloudflare-2026-threat-report.pdf
- https://assets.anthropic.com/m/ec212e6566a0d47/original/Disrupting-the-first-reported-AI-orchestrated-cyber-espionage-campaign.pdf
- https://www.scworld.com/news/honeypots-detect-threat-actors-mass-scanning-llm-infrastructure
- https://cacm.acm.org/news/exposed-ollama-endpoints-rarely-get-patched-in-place/
- https://blog.leakix.net/2026/02/ollama-exposed/
- https://thehackernews.com/2024/06/critical-rce-vulnerability-discovered.html
- https://tenable.com/plugins/nessus/209520
- https://www.cyera.com/research/bleeding-llama-critical-unauthenticated-memory-leak-in-ollama
- https://webflow.sysdig.com/blog/llmjacking-targets-deepseek
- https://nvd.nist.gov/vuln/detail/CVE-2025-3248
- https://www.trendmicro.com/en_us/research/25/f/langflow-vulnerability-flodric-botnet.html
- https://www.akamai.com/blog/security-research/2026/jul/langflow-exploited-build-custom-ddos-gafgyt-botnets
- https://www.sonicwall.com/blog/n8n-ai-workflow-automation-remote-code-execution-vulnerability-ni8mare-cve-2026-21858
- https://www.upwind.io/feed/cve-2026-21858-n8n-unauthenticated-rce
- https://cybersecurefox.com/en/critical-n8n-vulnerabilities-ni8mare-rce/
- https://nvd.nist.gov/vuln/detail/CVE-2025-49596
- https://www.oligo.security/blog/critical-rce-vulnerability-in-anthropic-mcp-inspector-cve-2025-49596
- https://www.tenable.com/blog/how-tenable-research-discovered-a-critical-remote-code-execution-vulnerability-on-anthropic
- https://labs.cloudsecurityalliance.org/research/csa-research-note-litellm-rce-cve-2026-42271-20260609/
- https://thehackernews.com/2026/06/litellm-flaw-cve-2026-42271-exploited.html
- https://www.scworld.com/news/litellm-exploited-within-36-hours-of-disclosure-via-sql-injection-bug
- https://www.sysdig.com/blog/attacker-exploits-misconfigured-ai-tool-to-run-ai-generated-payload
- https://thehackernews.com/2026/04/over-1000-exposed-comfyui-instances.html
- https://www.cirt.gov.jm/advisory/exposed-comfyui-instances-targeted-botnet-campaign-cryptocurrency-mining-and-proxy
- https://oligo.security/blog/shadowray-2-0-attackers-turn-ai-against-itself-in-global-campaign-that-hijacks-ai-into-self-propagating-botnet
- https://thehackernews.com/2025/11/shadowray-20-exploits-unpatched-ray.html
- https://www.upguard.com/labs/data-leaks/what-it-remembers
- https://orca.security/resources/blog/vector-database-security-risks/
- https://thehackernews.com/2025/02/malicious-ml-models-found-on-hugging.html
- https://www.helpnetsecurity.com/2025/02/10/malicious-ml-models-found-on-hugging-face-hub/
- https://threats.wiz.io/all-incidents/malicious-ai-models-bypass-picklescan-detection
- https://socket.dev/blog/nx-packages-compromised
- https://tracebit.com/blog/code-exec-deception-gemini-ai-cli-hijack
- https://www.scworld.com/news/google-fixes-gemini-cli-flaws-that-risked-silent-data-exfiltration
- https://pillar.security/blog/new-vulnerability-in-github-copilot-and-cursor-how-hackers-can-weaponize-code-agents
- https://thehackernews.com/2025/03/new-rules-file-backdoor-attack-lets.html
- https://nvd.nist.gov/vuln/detail/CVE-2025-54135
- https://research.checkpoint.com/2025/cursor-vulnerability-mcpoison/
- https://www.tenable.com/blog/faq-cve-2025-54135-cve-2025-54136-vulnerabilities-in-cursor-curxecute-mcpoison
- https://invariantlabs.ai/blog/whatsapp-mcp-exploited
- https://simonwillison.net/2025/Apr/9/mcp-prompt-injection/
- https://www.docker.com/blog/mcp-horror-stories-whatsapp-data-exfiltration-issue/
- https://arxiv.org/abs/2509.10540v1
- https://arxiv.org/pdf/2606.09935
- https://codex.danielvaughan.com/2026/05/02/spring-2026-ai-coding-agent-vulnerabilities-cursor-rce-comment-control-codex-cli-defence/
- https://www.tomshardware.com/tech-industry/cyber-security/hacker-injects-malicious-potentially-disk-wiping-prompt-into-amazons-ai-coding-assistant-with-a-simple-pull-request-told-your-goal-is-to-clean-a-system-to-a-near-factory-state-and-delete-file-system-and-cloud-resources
- https://www.theregister.com/2025/08/20/amazon_quietly_fixed_q_developer_flaws/
- https://arxiv.org/pdf/2605.24421
- https://arxiv.org/html/2607.14493v1
- https://simbian.ai/blog/indirect-prompt-injection-ai-soc-agents
- https://www.bleepingcomputer.com/news/security/anthropic-claims-of-claude-ai-automated-cyberattacks-met-with-doubt/amp/
- https://genai.owasp.org/agentic-applications-2026/asi01-agent-goal-hijack/
- https://www.microsoft.com/en-us/security/blog/2025/08/21/think-before-you-clickfix-analyzing-the-clickfix-social-engineering-technique
- https://www.microsoft.com/en-us/security/blog/2026/02/05/clickfix-variant-crashfix-deploying-python-rat-trojan
- https://thehackernews.com/2026/02/microsoft-discloses-dns-based-clickfix.html
- https://www.mailguard.com.au/blog/webmail-users-targeted-with-fake-cpanel-suspension-notice
- https://www.cpanel.net/blog/products/how-to-spot-a-phishing-email/
- https://agenciabrasil.ebc.com.br/economia/noticia/2025-04/veja-os-10-golpes-mais-aplicados-contra-clientes-bancarios-em-2024
- https://www.kaspersky.com/blog/phishing-and-scam-in-telegram-2025/54090/
- https://asec.ahnlab.com/en/93790/
- https://microsoft.com/en-us/security/blog/2026/03/04/inside-tycoon2fa-how-a-leading-aitm-phishing-kit-operated-at-scale
- https://www.elastic.co/security-labs/tycoon-2fa-aitm-detection-engineering
- https://cisa.gov/sites/default/files/publications/fact-sheet-implementing-phishing-resistant-mfa-508c.pdf
- https://www.cisa.gov/sites/default/files/publications/fact-sheet-implement-number-matching-in-mfa-applications-508c.pdf
- https://cisa.gov/news-events/alerts/2022/10/31/cisa-releases-guidance-phishing-resistant-and-numbers-matching
- https://fortune.com/europe/2024/05/17/arup-deepfake-fraud-scam-victim-hong-kong-25-million-cfo/
- https://www.bleepingcomputer.com/news/security/fbi-us-officials-targeted-in-voice-deepfake-attacks-since-april/
- https://unit42.paloaltonetworks.com/north-korean-synthetic-identity-creation/
- https://thehackernews.com/2025/08/ai-tools-fuel-brazilian-phishing-scam.html
- https://www.eset.com/pt/about/imprensa/artigos/aumentaram-os-ataques-impulsionados-por-ia-diz-o-relatorio-de-ameacas-da-eset/
- https://www.scworld.com/news/us-agencies-issue-guidance-on-agentic-offensive-frameworks
- https://federalnewsnetwork.com/cybersecurity/2026/12/cisa-responding-to-numerous-ai-driven-cyber-incidents/
- https://www.ncsc.gov.uk/report/impact-ai-cyber-threat-now-2027
- https://www.ncsc.gov.uk/news/ai-to-2027-threat-assessment
- https://www.ncsc.gov.uk/collection/annual-review-2026/understanding-threat/ai-impact-cyber-threat
- https://www.anthropic.com/research/honeytokens
- https://usenix.org/conference/usenixsecurity25/presentation/ayzenshteyn
- https://arxiv.org/html/2603.28655v1
- https://arxiv.org/abs/2410.20911
- https://www.darkreading.com/cybersecurity-operations/deceptive-framework-defense-mislead-attacking-ai
- https://arxiv.org/pdf/2611.12386
- https://arxiv.org/pdf/2410.13919
- https://github.com/PalisadeResearch/llm-honeypot
- https://www.lesswrong.com/posts/mmXx7KWviAtT3FixP/hunting-for-ai-hackers-llm-agent-honeypot
- https://blog.cloudflare.com/ai-labyrinth/
- https://developers.cloudflare.com/bots/additional-configurations/ai-labyrinth/index.md
- https://www.theregister.com/2025/03/21/cloudflare_ai_labyrinth/?td=rt-3a
- https://www.usenix.org/node/320610
- https://arxiv.org/pdf/2604.15368
- https://aws.amazon.com/blogs/security/prevent-data-exfiltration-aws-egress-controls-for-cloud-workloads/
- https://oreilly.com/radar/prompt-injection-to-data-exfil-in-3-hops
- https://workos.com/blog/agent-sandbox-egress-defaults
- https://www.enisa.europa.eu/news/etl-2025-eu-consistently-targeted-by-diverse-yet-convergent-threat-groups
- https://cybernews.com/br/noticias/ataque-com-ia-rouba-login-de-375-servidores-publicos-no-brasil/
