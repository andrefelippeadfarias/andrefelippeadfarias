# Guardião do Servidor

Um programa de segurança que roda dentro do seu servidor Linux (Ubuntu ou Debian).
Ele confere as proteções, vigia o que acontece, bloqueia ataques por um prazo e avisa você pelo Telegram.
Uma IA pequena, que roda no próprio servidor (Ollama), só dá segunda opinião. Quem decide são regras fixas.

## O que ele faz e o que ele nunca faz

**Faz:**

- **Confere 106 proteções, em 16 categorias** (o "checklist"): atualizações, SSH, firewall, portas, contas, arquivos, backup e outras. Para cada falha, mostra o passo a passo para você corrigir.
- **Vigia o servidor sem parar:** portas abertas, programas rodando, logins, arquivos importantes e tarefas agendadas. São 62 detectores, em 14 grupos.
- **Defende contra ataques com IA:** avisa quando um serviço de IA (Ollama, n8n e outros) fica aberto para a internet, quando um agente de IA roda sem pedir confirmação, quando há ferramenta de ataque ou chave de IA exposta, e quando muitos alertas graves chegam juntos. Detalhes em `docs/ataques-com-ia.md`.
- **Arma iscas de chave de IA:** arquivos falsos que ninguém de bem abre (`sudo guardiao iscas-ia`). Quem abrir dispara o alarme.
- **Bloqueia sozinho, com prazo:** um IP que tenta adivinhar a senha fica bloqueado por 1 hora (depois 24 horas, depois 7 dias). Todo bloqueio vence sozinho.
- **Avisa pelo Telegram:** o que houve, o que ele fez e como desfazer. Uma vez por dia manda um resumo.
- **Usa a IA local só como segunda opinião:** ela responde com uma letra a perguntas fechadas, como "este comando parece malicioso? A, B ou C".

**Nunca faz:**

- deixar a IA escolher comando ou alvo. O comando e o alvo (IP, programa, arquivo) vêm sempre do código;
- bloquear o IP dos administradores nem fechar a porta do SSH (a porta por onde você entra no servidor);
- matar programa do root (o usuário administrador do Linux), nem o SSH, o systemd, o próprio guardião ou o Ollama;
- corrigir o checklist sozinho. Ele mostra o caminho; quem muda é você;
- isolar o servidor inteiro da internet sem você mandar;
- guardar ou mandar para fora uma chave de API que encontrou. Ele só diz onde ela está;
- abrir os arquivos-isca. Quem abre é o ladrão;
- abrir porta ou mandar dados para fora, a não ser para o Telegram e, se você ligar, para o aviso de queda (healthchecks.io) e para a lista de redes criminosas (Spamhaus).

**Aviso honesto:**

- **Não é garantia.** Ele diminui o risco; não zera.
- **Quem vira root desliga o guardião.** Se um invasor conseguir o controle total do servidor, ele pode parar ou enganar o programa.
- **Ele não vê tudo.** Coisas muito rápidas e a leitura de dados por quem já entrou podem passar.
- **A lista de nomes de programas de IA é fácil de driblar.** Quem renomeia uma ferramenta de ataque ou um agente de IA escapa desses alertas. As iscas e o alerta de muitos alertas graves juntos não dependem de nome.
- **A IA pequena erra.** Por isso ela nunca decide sozinha e nunca "perdoa" o que uma regra condenou.
- **Vai haver bloqueio errado de vez em quando:** um IP legítimo por até 1 hora, um arquivo na quarentena (uma pasta separada e segura), um programa encerrado. Quase tudo se desfaz com um comando. Programa encerrado não volta.
- **Programa suspeito volta a rodar depois de 1 hora** se não foi confirmado como ameaça. O congelamento tem prazo, ajustável no config (`congelamento.prazo`, de 15 minutos a 24 horas). O guardião avisa e continua alertando. Só congela o mesmo programa de novo se aparecer prova mais forte. Com o guardião desligado, ninguém descongela.
- **Se o servidor já estava invadido na instalação**, ele pode aprender o invasor como "normal".
- **Servidor desligado não avisa.** Se o resumo diário não chegar, desconfie.
- **Não substitui** backup fora do servidor, atualização do sistema, chave SSH forte, o firewall do painel do provedor nem CDN. Não segura ataque de enxurrada de tráfego (DDoS).
- **O programa é novo** e terá defeitos. Comece no modo `observar` e leia os avisos por uma semana.

## Antes de instalar

Você precisa de:

1. **Servidor** com Ubuntu 22.04, Ubuntu 24.04 ou Debian 12, com acesso root (poder usar `sudo`).
2. **Python 3.10 ou mais novo.** Confira com `python3 --version`. Esses sistemas já trazem.
3. **O console de emergência do provedor testado.** É a tela preta no painel do provedor (Hostinger, Contabo, DigitalOcean etc.) que abre o servidor mesmo sem internet ou sem SSH. Entre nele uma vez e confira que sabe usar a senha. É por ali que você sai de um trancamento.
4. **Um robô do Telegram:**
   1. No Telegram, procure **@BotFather** (tem o selo azul) e mande `/newbot`.
   2. Dê um nome (ex.: "Guardião do meu servidor") e um nome de usuário que termine em `bot`.
   3. O BotFather responde com um **token** (algo como `123456:ABC-...`). Guarde: é a senha do robô. Não mande para ninguém.
   4. Abra a conversa com o seu robô e mande `/start`.
   5. Descubra o seu número de usuário: mande qualquer mensagem para **@userinfobot**; ele responde com o seu "Id". O guardião só obedece a esse número.
5. **Um snapshot (cópia instantânea) ou backup do servidor**, tirado no painel do provedor, antes de instalar. Se algo der errado, você volta para ele.

## Instalação

**1. Copiar a pasta para o servidor.** No Windows, abra o PowerShell na pasta onde está `guardiao-servidor` e rode (troque `usuario` e `IP-DO-SERVIDOR`):

```
scp -r guardiao-servidor usuario@IP-DO-SERVIDOR:~/
```

Alternativa, se o projeto estiver num repositório git: no servidor, `git clone ENDERECO-DO-REPOSITORIO` e entre na pasta `guardiao-servidor`.

**2. Entrar no servidor e rodar o instalador:**

```
ssh usuario@IP-DO-SERVIDOR
cd ~/guardiao-servidor
sudo ./instalacao/instalar.sh
```

O instalador faz só três perguntas: se o IP de onde você está conectado agora é seu (se for, ele vira administrador e nunca é bloqueado), se pode ajustar o Ollama e quais ferramentas do kit instalar (veja "Ferramentas que ele aproveita"). O resto ele descobre sozinho: portas do SSH, sites WordPress, pastas de upload e logs. No fim ele mostra o que achou e o que ficou para você preencher em `/etc/guardiao/config.json`. Ele copia o programa para `/opt/guardiao`, cria a configuração e liga o serviço no modo `observar`. Depois disso o atalho `sudo guardiao <comando>` funciona de qualquer pasta.

## Primeiros passos

Faça na ordem. Não pule para o modo proteger antes do passo 8.

| Passo | Comando | O que esperar |
|---|---|---|
| 1. Ligar o Telegram | `sudo guardiao configurar-telegram` | Pede o token (não aparece na tela ao digitar) e o guarda num arquivo que só o root lê. Depois pede que você mande uma mensagem qualquer ao robô, em conversa privada, e espera até 60 segundos. Mostra o seu número e pergunta se pode gravá-lo no config como dono. Responda `s`. No fim, reinicie: `sudo systemctl restart guardiao`. |
| 2. Testar o aviso | `sudo guardiao testar-alerta` | Chega no Telegram: "Mensagem de teste do guardião...". Se não chegar, confira o token e se reiniciou o serviço. |
| 3. Conferir as proteções | `sudo guardiao checklist` | Lista do que passou e do que falhou, com gravidade e passo a passo. Corrija primeiro o que for crítico e alto. |
| 4. Fotografar o "normal" | `sudo guardiao linha-de-base criar`, depois `sudo guardiao linha-de-base mostrar` e `sudo guardiao linha-de-base aprovar` | A linha de base é a lista do que é normal no seu servidor. O `mostrar` lista, em linguagem simples: portas abertas, contas com login, quem vira root, chaves SSH, tarefas agendadas, programas SUID (que rodam com poder de root) fora dos pacotes do sistema e contêineres. Leia tudo: se algo parecer estranho, não aprove e pergunte a alguém. |
| 5. Medir a IA | `sudo guardiao avaliar-modelo` | Em servidor sem placa de vídeo leva de 15 minutos a mais de uma hora. Mostra o andamento enquanto roda; pode deixar rodando. No fim mostra em quais perguntas o modelo acertou o bastante. Nas outras, vale só a regra fixa. |
| 6. Uma semana observando | `sudo guardiao eventos` e `sudo guardiao acoes` | No modo observar ele não age: registra o que "faria". Leia os "faria" todo dia. Se ele bloquearia algo seu, ajuste a configuração antes. |
| 7. Testar a emergência | pelo console do provedor | Entre pelo console e rode `sudo guardiao status`. Assim você sabe que consegue entrar se o SSH falhar. |
| 8. Ligar a proteção | `sudo guardiao ensaio --confirmar` e depois `sudo guardiao modo proteger` | O ensaio bloqueia um IP de teste por 1 minuto e desfaz, para provar que o firewall funciona. Se faltar algo, o `modo proteger` diz o quê. |

## Dia a dia

**Pelo Telegram** (só na conversa privada com o seu robô, só do seu número, com o texto exato):

| Comando | O que faz |
|---|---|
| `/status` | Como está o guardião agora |
| `/relatorio` | O resumo do dia |
| `/pausar` | Para o guardião (nada mais é feito) |
| `/retomar` | Volta a vigiar |
| `/desbloquear IP` | Solta um IP bloqueado |
| `/liberar ID` | Desfaz uma ação (o ID vem no alerta) |
| `/encerrar ID` | Encerra um programa que foi congelado |
| `/isolar MIN` | Isola o servidor por MIN minutos (até 60). O SSH continua aberto |
| `/soltar_tudo` | Remove todos os bloqueios do guardião |
| `/confirmar CÓDIGO` | Aplica o pedido do painel que espera confirmação (o código vem na mensagem) |
| `/cancelar` | Cancela o pedido do painel que espera confirmação |
| `/ajuda` | Mostra esta lista |

**No servidor** (sempre com `sudo guardiao` na frente):

| Comando | O que faz |
|---|---|
| `status` | Modo, bloqueios valendo, última ação |
| `eventos [-n N]` | Últimos acontecimentos vistos |
| `acoes [-n N]` | Últimas ações (com o ID para desfazer) |
| `relatorio` | O resumo do dia |
| `checklist` | Confere as proteções |
| `diagnostico` | Mostra quais ferramentas e leituras estão funcionando |
| `linha-de-base criar / mostrar / diferencas / aprovar` | Cria, mostra, compara e aprova o "normal" |
| `desfazer ID` | Desfaz uma ação |
| `desbloquear IP` | Solta um IP |
| `encerrar ID` | Encerra um programa congelado |
| `soltar-tudo` | Remove todos os bloqueios. Funciona em qualquer modo, com o guardião travado e até com o config quebrado |
| `isolar MIN` | Isola o servidor por MIN minutos |
| `parar` / `retomar` | Para e volta a vigiar |
| `modo observar` / `modo proteger` | Troca o modo |
| `avaliar-modelo` | Mede a IA de novo |
| `testar-alerta` | Manda uma mensagem de teste |
| `ensaio --confirmar` | Testa o firewall com um IP de mentira |
| `configurar-telegram` | Guarda o token do robô e o seu número de dono |
| `painel-senha` | Define a senha do painel no navegador |
| `iscas-ia [--confirmar]` | Mostra ou cria as iscas de chave de IA |
| `painel-confirmar [--cancelar]` | Confirma (ou cancela) o pedido do painel que espera confirmação |
| `vigiar` | O laço do vigia. Quem roda é o serviço; você não precisa |
| `noturno` | A rotina pesada da madrugada. Quem roda é a agenda noturna |
| `avisar-falha` | Uso do systemd: avisa pelo Telegram que o serviço caiu |

Com o guardião rodando, os comandos que mudam algo viram um pedido, atendido em até 10 segundos.

## Painel no navegador

O painel é opcional (versão 1.1). É uma tela no navegador que mostra, ao vivo, o que o guardião vigia: modo, eventos, ações, portas, programas, checklist e os sinais vitais do servidor. Dá para mudar as configurações por formulários e conversar com o guardião.

- **Como ligar:** rode o instalador e responda `s` em "Instalar o painel no navegador?". Depois defina a senha com `sudo guardiao painel-senha`.
- **Como abrir:** o painel só escuta dentro do servidor. Você entra por um túnel SSH (no Windows, com o arquivo `instalacao/abrir-painel.bat`) ou por um endereço próprio com HTTPS.
- **A regra da confirmação:** tudo o que afrouxa a proteção (mudar configuração, aprovar a linha de base, parar, mudar o modo, soltar, isolar, desbloquear, desfazer) só vale depois de você responder `/confirmar CÓDIGO` no Telegram, ou rodar `sudo guardiao painel-confirmar` no servidor. Quem roubar a senha do painel não desliga o guardião.
- **Limites:** no máximo 6 pedidos de confirmação por hora e um alerta de teste a cada 10 minutos. O número do dono no Telegram e os ajustes do Ollama só mudam pela linha de comando.

Passo a passo, riscos e o que o painel não faz: `docs/painel-acesso.md`.

## Como ler um alerta

Exemplo:

```
[Gravidade ALTA] Login aceito de um IP que acabou de errar muitas vezes
Quando: 09/12/2026 03:14

O que houve:
Movimento suspeito no acesso ao servidor: IP 203.0.113.50.
- Usuário: deploy

O que foi feito:
- Bloquear IP: feito

Como desfazer:
- Bloquear IP: Expira sozinho no kernel; ... Pelo Telegram: /desbloquear 203.0.113.50

Texto escrito pelo invasor (só para leitura; não copie nem toque):
- usuario: texto do invasor: «deploy»
```

- **Primeira linha:** a gravidade (Informação, baixa, média, ALTA, CRÍTICA) e o nome do problema.
- **Quando:** a hora, no seu fuso.
- **O que houve:** o tipo de problema e em quem (IP, programa, arquivo, conta) e os detalhes.
- **O que foi feito:** cada ação e o resultado. "apenas registrado (modo observar)" quer dizer que ele faria, mas não fez. "negado pela trava" quer dizer que uma trava de segurança impediu (por exemplo, era IP de administrador).
- **Como desfazer:** o comando pronto. Se o bloqueio foi errado, mande o comando.
- **Texto escrito pelo invasor:** pedaços que vieram do atacante (nome de usuário, linha de comando). Aparecem cortados, sem link e entre «». Nunca copie, nunca abra, nunca rode.

Em alertas de site WordPress vem também: apagar o arquivo não basta; atualize o plugin ou tema por onde ele entrou.

## Emergência: fiquei trancado para fora

Primeiro: **todo bloqueio de rede vence sozinho**. O primeiro bloqueio de um IP dura 1 hora. Se não tiver pressa, espere.

Se tiver pressa, entre pelo **console de emergência do provedor** e rode:

```
sudo guardiao soltar-tudo
```

Esse comando funciona em qualquer modo (até parado), com o serviço ligado ou desligado, e até com o config quebrado (nesse caso ele avisa e usa as configurações de fábrica só para soltar os bloqueios).

Se mesmo assim não resolver, pare o guardião e apague a tabela de bloqueios dele:

```
sudo guardiao parar
sudo systemctl stop guardiao
sudo nft delete table inet guardiao
```

Para voltar depois, **nesta ordem**:

```
sudo guardiao soltar-tudo
sudo guardiao retomar
sudo systemctl start guardiao
```

O `soltar-tudo` antes de `retomar` é o que avisa o guardião de que os bloqueios antigos não valem mais. Sem ele, ao religar, o guardião recoloca os bloqueios que ainda estavam no prazo (é assim que ele se recupera de um reinício do servidor) e você pode ficar trancado de novo.

## Os modos

| Modo | O que acontece |
|---|---|
| `observar` | Vê e avisa, mas não age. Registra o que "faria". É o modo da instalação. |
| `proteger` | Vê, avisa e age sozinho dentro das travas. |
| `contencao` | Entra sozinho quando algo dá errado (muitas ações por hora ou dois erros seguidos). Para de agir e só desfaz. Volta com `sudo guardiao modo proteger`. |
| `parado` | Existe o arquivo PARAR (por `/pausar`, `sudo guardiao parar` ou à mão). Não faz nada até `retomar`. |

## Ollama: outros programas seus

Outros programas seus usam o Ollama deste servidor? A partir do ensaio, o guardião só deixa o root e o próprio Ollama falarem com ele. Para liberar outra conta, ponha o UID dela em `ollama.uids_extras` no config e reinicie o guardião. Com sudo, o comando `ollama` continua funcionando.

## Ferramentas que ele aproveita

Todas são **opcionais**. Sem elas o guardião funciona, e o checklist sugere instalar.

- **auditd:** registro do próprio Linux que vê programas que duram menos de um segundo e quem mexeu em cada arquivo.
- **Lynis:** auditoria com centenas de testes; o guardião avisa só o que mudou de um dia para o outro.
- **CrowdSec:** detecta ataques comuns e traz uma lista comunitária de IPs maus. O guardião desfaz se ele banir um administrador.
- **fail2ban:** se já existir, o guardião só lê, para os dois não brigarem.
- **wp-cli:** confere se os arquivos do WordPress são os originais.
- **YARA-X:** procura assinaturas de "webshell" (arquivo que dá ao invasor controle pelo site).
- **ssh-audit:** aponta criptografia fraca no SSH.
- **restic ou borg:** programas de backup; o guardião avisa se o último backup passou de 26 horas.

## Onde ficam as coisas

| O quê | Onde |
|---|---|
| Programa | `/opt/guardiao` |
| Configuração | `/etc/guardiao/config.json` (modelo comentado em `config.exemplo.json`) |
| Segredos (token do Telegram) | `/etc/guardiao/segredos/` (só o root lê) |
| Dados: diário de ações, eventos, linha de base, evidências, quarentena | `/var/lib/guardiao` |

Depois de mudar a configuração: `sudo guardiao diagnostico` (diz se o config é válido) e `sudo systemctl restart guardiao`.

## Atualizar e desinstalar

- **Atualizar:** copie a pasta nova para o servidor (como na instalação) e rode de novo `sudo ./instalacao/instalar.sh`. A configuração e os dados são mantidos. Depois rode `sudo guardiao linha-de-base criar`, `diferencas` e `aprovar`, porque o código do guardião mudou.
- **Desinstalar:** `sudo ./instalacao/desinstalar.sh`. Ele remove o serviço e a tabela de bloqueios.

## Para quem programa

- Só biblioteca padrão do Python 3.10+. Testes: `python3 -m unittest discover -s tests -t .` na pasta do projeto.
- Desenho: `docs/projeto.md` (visão geral), `docs/fase3.md` (comandos e arquivos), `docs/contratos.md`, `docs/fatos-verificados.md`.
- Para o dono: `docs/operacao.md` (o que fazer com cada alerta) e `docs/ameacas.md` (o que ele cobre e o que não cobre).
