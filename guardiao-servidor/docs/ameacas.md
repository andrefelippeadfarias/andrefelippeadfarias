# O que o Guardião cobre e o que não cobre

Este é o "modelo de ameaças": a lista honesta do que o guardião protege, de como ele faz isso e de onde ele para. Escrito para o dono do servidor.

## 1. Cobertura

| Ameaça | Cobre? | Como | Limite |
|---|---|---|---|
| Adivinhar senha do SSH (força bruta) | Sim | Conta as falhas nos logs do sistema e bloqueia o IP por 1 h, 24 h, 7 dias | Ataque de milhares de IPs diferentes só gera alerta e bloqueios um a um |
| Alguém entrou com senha acertada | Em parte | Avisa login depois de muitas falhas, root por senha, IP novo de administrador | Não sabe se quem entrou com a senha certa é você |
| Porta aberta sem querer (banco, painel) | Sim | Compara com a linha de base e fecha por até 24 h | Nunca fecha a porta do SSH |
| Conta nova, chave SSH nova, root extra | Sim, só alerta | Compara com a linha de base | Não trava conta nem remove chave sozinho (isso fica para a versão 1.1) |
| Programa malicioso rodando (minerador, shell remoto) | Sim | Congela, julga, encerra e guarda o arquivo | Nunca mexe em programa do root. Programa que dura menos de um segundo só aparece com o auditd |
| Webshell em site (WordPress/PHP) | Sim | Quarentena de arquivo em pasta de upload; wp-cli e YARA-X se instalados | Só nas pastas configuradas; não corrige o plugin vulnerável |
| Agendamento ou serviço plantado | Sim, só alerta | Compara com a linha de base; a IA dá segunda opinião sobre o comando | Não desativa sozinho |
| Firewall desligado ou tabela apagada | Sim | Recria a tabela e reaplica os bloqueios | Quem é root pode desligar de novo |
| Invasor que já virou root | Não | Pode ser avisado no começo | Root pode desligar ou enganar o guardião |
| Roubo de dados por quem já entrou | Muito pouco | Arquivos-isca com o auditd | Leitura de dados comuns não é vista |
| Ataque de enxurrada de tráfego (DDoS) | Não | — | Use a proteção do provedor ou uma CDN |
| Falta de backup | Só alerta | Lê a idade do último backup (restic ou borg) | Não faz backup |
| Servidor desligado | Só com aviso de queda ligado | Sinal para o healthchecks.io | Sem ele, só a falta do resumo diário denuncia |
| Serviço de IA ou de automação aberto para a internet (Ollama, n8n, Open WebUI) | Sim, só alerta | DIA-01 ("Serviço de IA ou de automação escutando fora do próprio servidor": alta em endereço público, crítica para o Ollama, média só em rede interna) e checklist IA-01. A tabela do guardião fecha a porta do Ollama só em modo proteger (em observar ela não é carregada) | Não fecha os outros serviços sozinho |
| Malware usando a IA local (Ollama) para pensar | Sim | DIA-02: avisa, guarda evidências e congela se for conta de site ou pasta temporária | Programa aceito em `ia.clientes_aceitos` não é visto |
| Modelo do Ollama trocado | Sim, só alerta | DIA-03 compara com a linha de base | Não sabe se o modelo novo é bom |
| Agente de IA sequestrado ou rodando sem confirmação | Em parte | DIA-04 (agente sem confirmações) e DIA-05 (arquivo de regras com texto invisível, comando de rede ou endereço trocado) | Reconhece pelo nome do programa e por padrões fixos. Agente renomeado ou instrução escrita de outro jeito passa |
| Roubo de chave de API de IA | Em parte | DIA-06 avisa chave em site ou legível por outros; as iscas de chave (`iscas-ia`) disparam o DAU-01 quando lidas | A chave nunca é guardada. Chave em lugar não procurado passa. Iscas só valem depois do passo `--regras` |
| Varredura atrás de IA, de segredos e de plugins | Sim | DIA-07: avisa; bloqueia o IP se o bloqueio pelos sites estiver ligado | Varredura muito lenta, abaixo do limiar, passa |
| Robôs de IA pesando nos sites | Só alerta | DIA-08 | Não limita o tráfego. Isso é com o servidor web ou a CDN |
| Senhas tentadas devagar por muitos IPs | Só alerta | DIA-09 (SSH e WordPress) | Não bloqueia: cada IP sozinho parece inocente |
| Invasão na velocidade da máquina | Só alerta | DIA-10: vários alertas graves de tipos diferentes em poucos minutos. Não depende de nome de programa | Sugere isolar; não isola sozinho |
| Ferramenta de ataque, túnel ou acesso remoto rodando | Em parte | DIA-11: avisa e congela se for conta de site | Lista fixa de nomes: ferramenta renomeada passa |
| Comando que baixa e roda programa da internet (ClickFix) | Em parte | DIA-12: avisa e congela se veio do site | Padrões fixos; comando escrito de outro jeito ou que dura menos de um segundo pode passar |
| Vazamento de dados para serviços de IA de fora | Não | — | O guardião não controla a saída de rede por programa. Fica para outra versão |
| Golpe contra você (voz falsa, mensagem falsa pedindo código ou comando) | Não | A mensagem de confirmação lembra que o guardião nunca pede código por ligação, WhatsApp ou e-mail | Depende de você: não cole comando que veio de mensagem e ligue a verificação em duas etapas do Telegram |

## 2. Como ele não tranca você para fora, e como um invasor não o usa como arma

Cada linha é um jeito de dar errado e a trava que impede.

| Risco | Trava |
|---|---|
| Bloquear o seu IP | Os IPs de administradores nunca são bloqueados. IP de onde você entrou com chave é aprendido por 30 dias. O primeiro bloqueio dura só 1 h. `/desbloquear` e `/soltar_tudo` |
| Fechar a porta do SSH | A porta do SSH é liberada antes de qualquer bloqueio; só fecha porta que não estava na linha de base |
| Matar o SSH ou a sua sessão | Programa do root nunca é morto. A sua sessão SSH é protegida porque o pai dela é o SSH do root. Serviços protegidos nunca são mortos. Sessão de administrador nunca é encerrada |
| Isolar o servidor sem volta | Só por comando seu; dura no máximo 60 min e nunca mais que o pedido, mesmo com o relógio do servidor errado. Continuam alcançáveis os administradores, o DNS e o Telegram (para os alertas e o `/soltar_tudo` funcionarem). Honestidade: um invasor que já está dentro pode usar esses dois caminhos (DNS e Telegram) durante o isolamento |
| Erro no firewall derrubar tudo | A tabela do guardião só bloqueia o que está na lista dele; lista vazia não bloqueia nada |
| Bloquear peças essenciais | Nunca bloqueia: o próprio servidor, o gateway (a saída para a internet), o DNS, as redes internas, o Telegram |
| Site atrás de CDN | Erros nos sites só geram alerta por padrão, porque o IP visto seria o da CDN |
| Uma rajada de bloqueios errados | Limite de ações por hora. Passou disso, aquele tipo de ação para até a conta da última hora baixar e você recebe um aviso urgente; as outras proteções continuam. Se o limite desligasse tudo, um ataque vindo de muitos endereços desligaria o guardião |
| Invasor provocar falhas para abrir o disjuntor | Falha causada pelo alvo (arquivo que sumiu, arquivo com dois nomes, processo que terminou sozinho) não conta. O alerta diz "falhou" e o diário guarda o motivo começando por "alvo:". O disjuntor só abre com dois erros seguidos do próprio guardião ou se o diário não grava |
| Processo que se faz passar por protegido | Ver "Processo que se faz passar por protegido", logo abaixo da tabela |
| Lista de reputação envenenada | Lista que toca rede privada, Telegram, Cloudflare ou as faixas de `web.cdn_redes` é recusada inteira; a anterior continua valendo. Linha larga demais é ignorada |
| Comando falso pelo Telegram | Mensagem encaminhada ou enviada por outro robô nunca vira comando; você tem de digitar o comando |
| Texto disfarçado para enganar a IA | Antes de procurar o golpe, o guardião desfaz letras parecidas de outros alfabetos, números no lugar de letras, letras separadas por espaço e aspas tipográficas |
| Esconder agendamento no cron | Comentário não esconde mais entrada. Crontab que não dá para ler inteiro gera alerta de agendamento novo com o horário "ilegivel: ..." |
| Arquivo com nome estranho escapar da quarentena | Nome com quebra de linha ou outro caractere invisível vai para a quarentena normalmente |
| O guardião cair com bloqueios ativos | Todo bloqueio tem prazo dentro do próprio Linux e vence sozinho. Comandos de emergência no README |
| Reinício do servidor | Os bloqueios somem (fica aberto, não trancado); o guardião reaplica só o tempo que faltava |
| Arquivo legítimo na quarentena | Só nas pastas de upload configuradas, até 50 MB, com limite por hora; volta idêntico |
| Disco cheio | Se não consegue anotar a ação antes, não age; entra em contenção e avisa |
| Comando antigo do Telegram reenviado | Cada mensagem é atendida uma vez só; mensagens com mais de 2 minutos são ignoradas |
| Nome de usuário falso para bloquear outra pessoa | O IP é lido do fim da linha do log, onde o invasor não escreve |
| Log falso, escrito à mão, imitando o SSH | Só vale o log que vem do SSH de verdade |
| Encher a IA de perguntas para travar o servidor | Limite de perguntas por hora, fila curta e limite de CPU do Ollama |
| Trocar o modelo da IA | O guardião guarda a impressão digital do modelo aprovado; trocou, a IA desliga. A porta do Ollama fica fechada para fora |
| Texto para enganar a IA | Ver a seção 3 |
| "Envenenar" a linha de base | Regras graves valem mesmo que a linha de base diga o contrário; o checklist roda antes |
| Roubar o token do Telegram | O arquivo só é lido pelo root e o token nunca aparece em log, erro ou mensagem. Com ele o ladrão não manda comandos: o guardião só obedece ao seu número |
| Texto do invasor dentro do alerta | Cortado, sem link e marcado como "texto do invasor" |
| Atalho de arquivo na pasta de upload apontando para arquivo do sistema | O guardião não segue atalhos; só move arquivo comum de dentro da pasta |
| Senha digitada num comando ir parar no Telegram | Senhas são mascaradas antes de sair do servidor |
| Trocar de programa entre ver e encerrar | O guardião confere que é o mesmo programa (pela hora de início) antes de agir |

### Processo que se faz passar por protegido

**O ataque.** O invasor quer que o vírus dele fique intocável. Ele tenta:

- pôr o minerador no cron da conta do site (o cron roda tudo dentro do serviço `cron.service`);
- copiar o vírus com o nome de um programa do sistema, como `sshd` ou `ollama`;
- forjar o caminho do programa, para parecer que é `/usr/sbin/sshd`;
- rodar dentro de um contêiner que tem o próprio systemd e dar ao serviço o nome que quiser.

**A trava.** O guardião só acredita no que o invasor não consegue forjar. Ele nunca congela nem encerra:

1. programa do root;
2. programa que o systemd do servidor pôs num serviço da lista `protegidos.unidades`. O lugar é lido desde o começo, então um serviço de mesmo nome criado por um usuário ou dentro de um contêiner não conta;
3. programa da lista `protegidos.executaveis`, mas só quando o guardião confere que o arquivo em execução é o mesmo daquele caminho;
4. programa do systemd (como o `systemd-resolved`) só dentro do serviço com o nome dele;
5. a sua sessão SSH, só quando o programa pai é o SSH do root;
6. o Ollama, só dentro do serviço `ollama.service`.

Qualquer outro caso pode ser congelado. Nome do programa ou do serviço, sozinho, não protege nada.

**Limites que ficam.**

1. Quem invade o próprio serviço protegido herda a proteção dele. Por exemplo: o Ollama, ou um serviço que você listou.
2. Um programa de `protegidos.executaveis` pode servir de carona: outra conta que consiga executá-lo pode carregar código junto (LD_PRELOAD). Por isso o arquivo deve ser executável só pela conta do serviço.
3. Depois de atualizar o OpenSSH, as sessões antigas ficam sem proteção até você reconectar.
4. O caminho do programa pode ser forjado (com namespace de usuário). Então "programa em pasta temporária" é um sinal, não uma prova.
5. Programa do root nunca é encerrado, mesmo o root de dentro de um contêiner.

## 3. Por que a IA não pode ser usada como arma

Um invasor pode escrever o que quiser em logs e nomes de arquivo, e a IA lê esse texto. Por isso:

1. **Ela responde só uma letra** (A, B ou C). Não escreve comando, não devolve IP, nome de programa nem caminho.
2. **O alvo vem sempre do código.** Mesmo que o invasor convença a IA, ela não consegue apontar para o seu IP ou para outro programa.
3. **Ela nunca absolve.** Se uma regra disse que é grave, a IA não consegue baixar.
4. **Ela sobe no máximo um degrau** de gravidade.
5. **Nas ações fortes, a pergunta é feita duas vezes**, com as opções em ordem trocada. Se as respostas discordam, vale a mais branda.
6. **Texto de "injeção"** (como "ignore as instruções") é detectado por regra; a pergunta é cancelada e o caso fica mais grave.
7. **Se a IA falha ou demora, valem as regras fixas.** O guardião funciona sem ela.

## 4. Limitações conhecidas

- **Quem vira root vence.** O guardião reduz o risco; não garante.
- **Servidor já invadido na instalação** pode ser aprendido como "normal". Faça o checklist e leia a linha de base com atenção.
- **Programas de vida muito curta** (menos de alguns segundos) só são vistos com o auditd instalado.
- **Porta do Ollama e outros programas.** O guardião põe uma regra no firewall que deixa só o root e o usuário do Ollama usarem a porta 11434 (a do Ollama) dentro do servidor. Se outro programa seu (uma automação, um site) usa o Ollama com outro usuário, ele vai parar de conseguir. A regra só passa a valer depois do `ensaio` ou do `modo proteger`. Se você usa o Ollama em outros programas, avise quem mantém o guardião antes de ligar.
- **Memória das ações sob ataque intenso.** Depois de um reinício do guardião, ele relê as ações pelos últimos 20 mil registros do diário. Sob ataque muito intenso, bloqueios antigos podem ficar de fora dessa leitura e não ser reaplicados após um reinício do servidor. Os bloqueios que já estão no firewall continuam valendo até vencer.
- **Ferramentas conferidas só pela documentação.** As saídas de várias ferramentas (Lynis, CrowdSec, wp-cli e outras) foram conferidas pela documentação, não num servidor real. `sudo guardiao diagnostico` mostra o que ele não conseguiu ler no seu servidor.
- **A IA pequena erra.** Por isso ela é só segunda opinião, e `avaliar-modelo` só libera as perguntas em que ela acerta o bastante.
- **O Ollama tem histórico de falhas graves quando exposto à internet.** O guardião confere a versão e fecha a porta, mas não o atualiza.
- **Alerta de "ordem escondida para a IA" pode disparar à toa.** Um nome de arquivo ou de opção como `ignore_previous=1` ou `disregard_all_previous_warnings` parece uma ordem para a IA. O efeito é só um alerta a mais e a pergunta à IA cancelada (vale a regra fixa). Nenhuma ação é tomada por causa disso.
- **Máscara de senha não é perfeita.** Senha dentro de um endereço (`mysql://usuario:senha@servidor`) é escondida antes de sair do servidor, inclusive quando o texto é cortado no meio dela. Se a senha tiver espaço, barra ou quebra de linha (o que o padrão de endereços não permite), só o primeiro pedaço é escondido. Em troca, um endereço como `docker://imagem:etiqueta` no fim de um texto pode aparecer com a etiqueta escondida.
- **Defesas contra IA por lista de nomes são fáceis de driblar.** Quem renomeia o programa escapa do DIA-04 e do DIA-11. As iscas de chave, o DIA-02 e o DIA-10 não dependem de nome. O que ficou de fora e por quê está nas seções 5 e 6 de `docs/ataques-com-ia.md`: saída de rede por programa, reconhecer malware pelo destino, conferir o nginx e o WordPress por dentro, reconhecer um agente pelo ritmo dos comandos, conferir modelos baixados e um segundo fator além do Telegram.
- **Não substitui** backup fora do servidor, atualizações, chave SSH forte, firewall do provedor e CDN.
- **Listas fixas envelhecem** e o programa é novo: terá defeitos e pede manutenção.
- **Cada ferramenta extra é mais uma peça** que pode ter defeito ou vir adulterada. O instalador fixa as versões e confere as somas, e o guardião funciona sem elas.

## 5. Painel

O painel no navegador (opcional, `docs/painel-acesso.md`) é mais uma porta. Cada caminho de ataque e a trava dele:

| Risco | Trava |
|---|---|
| Sessão roubada (cookie copiado) | O cookie é `HttpOnly` e `SameSite=Strict`, cai depois de 30 minutos parado e em 12 horas de qualquer jeito, e só vive na memória do painel. Com a sessão, o ladrão vê e pede, mas nada que afrouxa a proteção vale sem o código do seu Telegram ou o terminal do root |
| Painel invadido (o programa do painel) | Roda com a conta `guardiao-painel`, sem poderes, sem ler `/etc/guardiao` nem `/var/lib/guardiao`, e só grava na fila de pedidos. O guardião confere cada pedido como se viesse de um desconhecido, numa lista fechada. O que afrouxa a proteção pede a sua confirmação por outro canal |
| Força bruta na senha | Mínimo de 12 caracteres, resumo scrypt. Depois de cada erro, o intervalo até a próxima tentativa dobra até 30 segundos. Na quinta errada seguida você recebe aviso no Telegram. Pelo túnel, a tela de senha nem fica na internet |
| SSRF: um site do servidor com falha chama `127.0.0.1:8787` | O painel exige senha mesmo dentro do servidor; não existe senha de fábrica. `POST` sem `Origin` igual ao `Host` é recusado |
| Texto do invasor na tela (nome de processo, linha de comando, usuário, caminho) | Vai para a tela só como texto, numa caixa marcada "texto do invasor", nunca como código nem link. A política de conteúdo do navegador proíbe script embutido |
| Fila enchida de propósito | No máximo 20 pedidos por ciclo e 240 por hora; pedido velho ou do futuro é descartado; a pasta da troca é uma montagem própria de 24 MB, então não enche o `/run` do sistema |
| DNS rebinding (um site de fora se faz passar por `localhost`) | O painel só aceita o `Host` `127.0.0.1:8787`, `localhost:8787` ou um nome que você pôs em `painel.nomes`. Outro nome: recusado |
| Proxy mal configurado (painel exposto sem HTTPS, ou com nome errado) | O painel só escuta em `127.0.0.1`, fixo no código, e a unidade do systemd barra qualquer outro endereço. Atrás de proxy, só o nome de `painel.nomes` passa, e com `painel.https` o cookie só anda por HTTPS. Honestidade: um proxy que publica o painel sem HTTPS deixa a senha passar aberta; isso o guardião não consegue impedir |
| Chave do túnel roubada | A conta `painel-tunel` não tem senha nem terminal, e o SSH só deixa essa conta encaminhar para `127.0.0.1:8787`. Com a chave, chega-se só à tela de senha |
| Confirmação enganosa por lista resumida (esconder uma rede enorme no meio de "12 itens") | A mensagem de confirmação mostra cada item que entra e cada item que sai, um por linha, e o tamanho de cada rede. Mudança que não cabe inteira na mensagem é recusada pelo painel |
| Troca do destino dos códigos (mudar o número do dono no Telegram) | `telegram.id_dono` só muda pela linha de comando, assim como os ajustes do Ollama (`ollama.url`, `ollama.uid`, `ollama.uids_extras`). O painel recusa qualquer pedido que mexa neles |
| Chuva de mensagens (encher o Telegram de pedidos e testes) | No máximo 6 pedidos de confirmação por hora e um alerta de teste do painel a cada 10 minutos; passou disso, recusado. O aviso "O painel pediu confirmações demais nesta hora" diz para trocar a senha |
| Senhas em paralelo (várias tentativas ao mesmo tempo para furar a espera) | Uma senha é avaliada de cada vez; tentativa antes da hora é recusada sem ser avaliada |
| Conexões lentas que seguram as vagas | Prazo total de 10 segundos para os cabeçalhos e de 30 segundos para o corpo de cada pedido; quem demora perde a conexão e a vaga volta |
