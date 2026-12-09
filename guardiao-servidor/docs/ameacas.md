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

## 2. Como ele não tranca você para fora, e como um invasor não o usa como arma

Cada linha é um jeito de dar errado e a trava que impede.

| Risco | Trava |
|---|---|
| Bloquear o seu IP | Os IPs de administradores nunca são bloqueados. IP de onde você entrou com chave é aprendido por 30 dias. O primeiro bloqueio dura só 1 h. `/desbloquear` e `/soltar_tudo` |
| Fechar a porta do SSH | A porta do SSH é liberada antes de qualquer bloqueio; só fecha porta que não estava na linha de base |
| Matar o SSH ou a sua sessão | SSH e serviços protegidos nunca são mortos; programa do root nunca é morto; sessão de administrador nunca é encerrada |
| Isolar o servidor sem volta | Só por comando seu; dura no máximo 60 min e nunca mais que o pedido, mesmo com o relógio do servidor errado. Continuam alcançáveis os administradores, o DNS e o Telegram (para os alertas e o `/soltar_tudo` funcionarem). Honestidade: um invasor que já está dentro pode usar esses dois caminhos (DNS e Telegram) durante o isolamento |
| Erro no firewall derrubar tudo | A tabela do guardião só bloqueia o que está na lista dele; lista vazia não bloqueia nada |
| Bloquear peças essenciais | Nunca bloqueia: o próprio servidor, o gateway (a saída para a internet), o DNS, as redes internas, o Telegram |
| Site atrás de CDN | Erros nos sites só geram alerta por padrão, porque o IP visto seria o da CDN |
| Uma rajada de bloqueios errados | Limite de ações por hora. Passou disso, aquele tipo de ação para até a conta da última hora baixar e você recebe um aviso urgente; as outras proteções continuam. Se o limite desligasse tudo, um ataque vindo de muitos endereços desligaria o guardião |
| Invasor provocar falhas para abrir o disjuntor | Falha causada pelo alvo (arquivo que sumiu, arquivo com dois nomes, processo que terminou sozinho) não conta. O alerta diz "falhou" e o diário guarda o motivo começando por "alvo:". O disjuntor só abre com dois erros seguidos do próprio guardião ou se o diário não grava |
| Programa malicioso com nome de programa protegido | sshd, systemd, ollama, docker e cron só são protegidos se estiverem numa pasta do sistema. Uma cópia com o mesmo nome em `/tmp`, na pasta do site ou num contêiner não ganha proteção |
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
- **Não substitui** backup fora do servidor, atualizações, chave SSH forte, firewall do provedor e CDN.
- **Listas fixas envelhecem** e o programa é novo: terá defeitos e pede manutenção.
- **Cada ferramenta extra é mais uma peça** que pode ter defeito ou vir adulterada. O instalador fixa as versões e confere as somas, e o guardião funciona sem elas.
