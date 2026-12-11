# Guia de operação do Guardião

Para o dono do servidor. Todos os comandos são para colar no servidor (pelo SSH ou pelo console do provedor). Os comandos de "conferir" só leem; não mudam nada.

Palavras usadas aqui:

- **IP:** o endereço de um computador na internet.
- **Porta:** a "porta de entrada" de um serviço (o SSH costuma usar a 22, os sites a 80 e a 443).
- **Processo:** um programa rodando.
- **root:** o usuário administrador do Linux, que pode tudo.
- **Linha de base:** a lista do que é normal no seu servidor, aprovada por você.
- **Quarentena:** pasta separada onde o guardião guarda um arquivo suspeito, sem apagar.

## 1. O que fazer com cada tipo de alerta

O código no começo do nome do alerta (DAC, DPO...) diz o grupo. Use `sudo guardiao eventos` para ver os últimos e `sudo guardiao acoes` para ver o que ele fez.

### DAC: acesso ao servidor

**O que é:** alguém tentando entrar (muitas senhas erradas), alguém que entrou de um lugar estranho, root entrando por senha, sudo recusado várias vezes, ou sessão aberta numa conta que não devia ter login.

**O que ele já fez:** bloqueou o IP (1 h, depois 24 h, depois 7 dias) e, no caso de conta de serviço, encerrou a sessão. Nunca bloqueia IP de administrador.

**Confira:**

```
last -n 20
who
sudo journalctl -u ssh --since "1 hour ago" --no-pager | tail -n 50
```

**Chame um profissional se:** o alerta for "Login aceito de um IP que acabou de errar muitas vezes" ou "Root entrou por senha" e não foi você. Isso quer dizer que alguém pode ter acertado a senha. Troque as senhas e prefira entrar só por chave SSH.

### DPO: portas

**O que é:** uma porta nova abriu para a internet, ou um serviço que só funcionava dentro do servidor (como um banco de dados) passou a aceitar conexões de fora.

**O que ele já fez:** fechou a porta por até 24 horas (nunca a do SSH). Vence sozinho.

**Confira:**

```
sudo ss -tulpn
```

Se foi você que instalou algo novo, veja a seção 3 (aprovar mudança legítima) e solte com `sudo guardiao desfazer ID`.

**Chame um profissional se:** a porta é de um programa que você não reconhece.

### DCO: contas de usuário

**O que é:** conta nova, outra conta com poder de root (UID 0), conta que ganhou poder de administrador, ou conta de serviço que ganhou senha ou login.

**O que ele já fez:** só avisou. Mexer em contas automaticamente poderia trancar você para fora.

**Confira:**

```
awk -F: '$3==0 || $3>=1000 {print $1, $3, $7}' /etc/passwd
getent group sudo
sudo lastlog | head -n 30
```

**Chame um profissional se:** aparece "Outra conta com UID 0" ou uma conta que você não criou. É sinal forte de invasão.

### DCH: chaves e configuração do SSH

**O que é:** uma chave SSH nova foi autorizada (alguém poderá entrar sem senha) ou a configuração do SSH mudou.

**O que ele já fez:** só avisou.

**Confira:**

```
sudo cat /root/.ssh/authorized_keys
cat ~/.ssh/authorized_keys
sudo sshd -T | grep -Ei 'permitrootlogin|passwordauthentication|port '
```

**Chame um profissional se:** há uma chave que você não colocou. Não apague às pressas pelo SSH sem ter o console do provedor à mão.

### DPE: coisas que rodam sozinhas (persistência)

**O que é:** um agendamento novo (cron), um serviço novo do systemd ou um arquivo de inicialização alterado. Invasores usam isso para voltar depois de um reinício.

**O que ele já fez:** avisou. A IA pode ter subido a gravidade se o comando pareceu malicioso.

**Confira:**

```
sudo crontab -l; crontab -l
ls -la /etc/cron.d /etc/cron.daily
systemctl list-unit-files --state=enabled
```

**Chame um profissional se:** o comando baixa algo da internet e executa (`curl ... | sh`, `wget ...`), ou roda de `/tmp`.

### DAR: arquivos importantes

**O que é:** arquivo crítico do sistema alterado, arquivo SUID novo (um programa que roda com poder de root) ou um log que encolheu sem motivo (alguém apagando rastros).

**O que ele já fez:** só avisou.

**Confira:**

```
sudo dpkg --verify | head -n 30
sudo find / -xdev -perm -4000 -newer /etc/hostname 2>/dev/null
```

**Chame um profissional se:** "log diminuiu" ou "SUID novo" sem você ter instalado nada.

### DPR: processos suspeitos

**O que é:** programa rodando de pasta temporária, programa cujo arquivo foi apagado, programa disfarçado, shell ligado à rede, minerador de criptomoeda, ou o site gerando um shell.

**O que ele já fez:** congelou o programa (ele fica parado, sem morrer, por até 1 hora). Se ficou crítico, encerrou, guardou o arquivo na quarentena e bloqueou a conexão de saída. Nunca mexe em programa do root.

**Sobre o congelamento:** de fábrica dura 1 hora. Você muda o prazo no config, em `congelamento.prazo`. Valores aceitos: `"15min"`, `"30min"`, `"1h"`, `"2h"`, `"6h"`, `"12h"` ou `"24h"`. Vencido o prazo, o programa volta a rodar sozinho e o guardião avisa no Telegram. Depois de solto (por você ou pelo prazo), o guardião só congela o mesmo programa de novo se aparecer prova mais forte, como a leitura de um arquivo-isca. Enquanto isso, ele continua alertando. Se não conseguir descongelar, ele tenta de novo até 5 vezes e avisa com o comando `sudo kill -CONT PID`. Com o guardião desligado, ninguém descongela.

**Quero mais segurança ou menos parada?** Prazo curto: o site volta mais rápido de um engano, mas um programa suspeito também volta mais cedo. Prazo de 24 horas: o contrário. Mudou o config, siga "Mudei o config, e agora?".

**Confira:**

```
sudo guardiao acoes -n 10
ps aux --sort=-%cpu | head -n 15
sudo ss -tpn
```

Se foi engano: `/liberar ID` no Telegram. Se é mesmo ruim: `/encerrar ID`.

**Chame um profissional se:** "Shell com a entrada e a saída ligadas a um socket" ou "disfarçado de thread do kernel". Há alguém controlando o servidor.

### DIN: proteções do servidor

**O que é:** firewall desligado, tabela do guardião sumiu, proteção do sistema desligada, Ollama ou o modelo trocados, código do guardião alterado, enxurrada de logs, disco quase cheio ou reinício.

**O que ele já fez:** recriou a tabela de bloqueios, desligou a IA (se o modelo foi trocado) e, depois de reinício, reaplicou o tempo que faltava dos bloqueios.

**Confira:**

```
sudo ufw status
sudo nft list table inet guardiao | head -n 20
df -h
sudo guardiao diagnostico
```

**Chame um profissional se:** "Código, config ou unidade do guardião alterados" e você não atualizou o guardião nem mexeu na configuração.

### DWE: sites

**O que é:** um arquivo executável ou PHP apareceu na pasta de upload (onde só deveriam existir imagens), ou um IP gerou muitos erros nos sites.

**O que ele já fez:** pôs o arquivo na quarentena. Bloqueio de IP por erros só se você ligou `web.bloqueio_automatico` (fica desligado por padrão, porque site atrás de CDN mostra o IP da CDN).

**Confira:**

```
sudo guardiao acoes -n 10
sudo ls -la /var/lib/guardiao/quarentena
```

Arquivo legítimo: `sudo guardiao desfazer ID` devolve idêntico.

**Chame um profissional se:** o arquivo era um PHP em pasta de upload do WordPress. Veja a nota da reinfecção na seção 9.

### DIJ: texto tentando enganar o guardião

**O que é:** um invasor escreveu, num log ou nome de usuário, texto para enganar a IA ("ignore as instruções...").

**O que ele já fez:** cancelou a pergunta à IA e subiu a gravidade do caso. Nada mais.

**Confira:** o alerta original que veio junto (do mesmo IP ou arquivo).

**Chame um profissional se:** vier junto com DPR ou DWE.

### DAU: auditoria do sistema (auditd)

**O que é:** um arquivo-isca foi lido (uma chave falsa que ninguém legítimo lê), o usuário dos sites rodou um shell ou ferramenta de rede, ou um arquivo sensível foi alterado (com o nome de quem alterou).

**O que ele já fez:** congelou o programa por até 1 hora e avisou.

**Confira:**

```
sudo ausearch -k guardiao_isca -ts recent | tail -n 40
sudo ausearch -k guardiao_exec_web -ts recent | tail -n 40
sudo ausearch -k guardiao_sensivel -ts recent | tail -n 40
```

**Chame um profissional se:** "Um arquivo-isca foi lido". É quase certeza de invasão.

### DFE: ferramentas de segurança

**O que é:** o CrowdSec baniu um administrador, o CrowdSec ou o auditd pararam, o Lynis achou algo novo, arquivo do WordPress diferente do original, arquivo com assinatura de webshell, ou backup atrasado.

**O que ele já fez:** desfez o banimento do administrador na hora; pôs o webshell na quarentena; nos outros casos, avisou.

**Confira:**

```
sudo systemctl status crowdsec auditd --no-pager
sudo -u www-data wp core verify-checksums --path=/var/www/SEUSITE --skip-plugins --skip-themes
```

**Chame um profissional se:** "Arquivo casou com regra de webshell".

### DDO: Docker

**O que é:** um contêiner privilegiado novo, um contêiner com acesso ao `docker.sock` (o que dá poder de root), ou uma porta publicada pelo Docker fora da linha de base.

**O que ele já fez:** fechou a porta por 24 horas e avisou.

**Confira:**

```
sudo docker ps --format '{{.Names}} {{.Image}} {{.Ports}}'
```

Se é seu: ponha o nome em `docker.privilegiados_permitidos` ou `docker.sock_permitido` no config, ou aprove a nova linha de base.

**Chame um profissional se:** o contêiner não é seu.

## 2. Rotina semanal de 10 minutos

1. **Resumo diário:** confira que chegou todo dia. Se faltou um dia, o servidor ou o guardião pode ter parado: `sudo guardiao status`.
2. **Checklist:** `sudo guardiao checklist`. Veja se apareceu falha nova, principalmente atualização pendente (a falha mais comum e mais importante). Para atualizar: `sudo apt update && sudo apt upgrade`.
3. **Ações da semana:** `sudo guardiao acoes -n 50`. Algum bloqueio de IP seu, de cliente ou de parceiro? Se sim, acrescente o IP em `administradores.ips` ou `essenciais.extras` no config.
4. **Backup:** o checklist avisa se o backup está velho. Teste restaurar um arquivo uma vez por mês.

## 3. Aprovar uma mudança legítima

Instalou um programa novo, abriu uma porta, criou um usuário, e o guardião avisou. Faça:

```
sudo guardiao linha-de-base criar
sudo guardiao linha-de-base diferencas
sudo guardiao linha-de-base aprovar
```

O `diferencas` mostra só o que mudou. Leia: se tudo for o que você fez, aprove. Se aparecer algo que você não fez, não aprove. Se o guardião fechou a porta nova, solte com `sudo guardiao desfazer ID` (o ID está em `sudo guardiao acoes`).

Atenção: algumas regras valem mesmo com a linha de base (por exemplo, outra conta com poder de root). Aprovar não as silencia.

## 4. Quando o disjuntor abre (modo contenção)

O disjuntor abre quando o próprio guardião erra duas vezes seguidas, ou quando o diário não grava. Ele avisa "entrou em modo de contenção", para de agir e só desfaz. Falha causada pelo alvo (arquivo que sumiu, arquivo com dois nomes, processo que terminou sozinho) não conta: o alerta diz "falhou" e o motivo no diário começa por "alvo:".

Ações demais numa hora não abrem o disjuntor. Só aquele tipo de ação para até a conta da última hora baixar, e você recebe um aviso urgente. As outras proteções continuam.

1. Veja o motivo no alerta e em `sudo guardiao acoes -n 30`.
2. Se foram erros, rode `sudo guardiao diagnostico`.
3. Quando estiver tudo certo: `sudo guardiao modo proteger`.

## 5. Trocar o modelo do Ollama

1. Baixe o modelo novo: `sudo ollama pull NOME` (ex.: `qwen3:1.7b`). Depois que a tabela do guardião existe, só o root, o Ollama e as contas de `ollama.uids_extras` falam com o Ollama; sem `sudo`, o comando falha.
2. Troque `ollama.modelo` em `/etc/guardiao/config.json`.
3. `sudo systemctl restart guardiao`.
4. `sudo guardiao avaliar-modelo`. Em servidor sem placa de vídeo pode levar mais de uma hora; ele mostra o andamento. Até terminar, a IA fica desligada e valem só as regras fixas.

Se alguém trocar o modelo sem você, o guardião percebe pela impressão digital do modelo (DIN-04), desliga a IA e avisa. Rode `avaliar-modelo` de novo só se foi você.

### Mudei o config, e agora?

1. `sudo guardiao diagnostico`: diz se o config é válido.
2. `sudo systemctl restart guardiao`.
3. Se o guardião não subir: `sudo journalctl -u guardiao -n 50` mostra o motivo.
4. O `configurar-telegram` guarda o config de antes em `config.json.anterior`, na mesma pasta. Para voltar: `sudo cp /etc/guardiao/config.json.anterior /etc/guardiao/config.json` e reinicie.

### Proteger um programa meu

Para o guardião nunca congelar nem encerrar um programa seu:

1. Prefira `protegidos.unidades`, com o nome do serviço do systemd (por exemplo `"minha-api.service"`).
2. Tudo que o serviço lançar fica protegido. Por isso NUNCA liste o servidor web (nginx, apache) nem o PHP. Um site invadido ficaria intocável.
3. Use `protegidos.executaveis` só para um programa que apenas a conta do serviço consegue executar.
4. Siga os passos de "Mudei o config, e agora?" acima.

### Meu site fica atrás de uma CDN

CDN é um serviço que fica na frente do site (por exemplo, a Cloudflare). A Cloudflare já vem protegida de fábrica: uma lista de reputação que a toque é recusada inteira. Para outra CDN, abra o `/etc/guardiao/config.json`, ache o bloco `"web"` que já existe e troque só a linha `cdn_redes` dele pelas faixas de IP que a sua CDN publica. O resto do bloco fica como está:

```json
"cdn_redes": ["151.101.0.0/16", "2a04:4e40::/32"],
```

Depois rode `sudo guardiao status` para conferir que o arquivo continua válido e `sudo systemctl restart guardiao`.

### O guardião alerta quando o meu site roda um programa

O alerta "usuário web executou shell" aparece quando o PHP do site chama um programa.

Se for um programa que o seu site usa de verdade (por exemplo `/usr/bin/convert` para imagens ou `/usr/bin/gs` para PDF):

1. Acrescente o caminho completo em `web.comandos_aceitos` no `/etc/guardiao/config.json`. De fábrica a lista tem só `/usr/sbin/sendmail` (envio de e-mail do site).
2. Siga os passos de "Mudei o config, e agora?" acima.

Nunca acrescente `sh`, `bash`, `curl`, `wget`, `python`, `perl`, `php` ou `nc`. São o que um invasor usa.

Para o envio de e-mail (`/usr/sbin/sendmail`) só as opções normais do PHP são aceitas: `-t`, `-i`, `-oi` e `-f` com o remetente. Qualquer outra opção continua gerando alerta.

Um programa que você acrescentar à lista roda com qualquer argumento simples sem alarme. Então acrescente só o que o seu site usa de verdade. Nunca acrescente programa que executa outros programas.

O que você roda numa sessão de login (por exemplo `sudo -u www-data wp ...`) e as tarefas do cron não disparam esse alerta.

Limite honesto: uma tarefa agendada (cron) da conta do site também não dispara esse alerta. Quem denuncia agendamento novo é o alerta DPE (coisas que rodam sozinhas).

### O guardião caiu

Se o serviço cair de vez, chega no Telegram um aviso de queda (enviado pelo `avisar-falha`, que o systemd roda sozinho). Só chega se o seu número já está no config.

- Os bloqueios que ele pôs continuam valendo e vencem sozinhos no prazo.
- Nada novo é visto nem bloqueado até ele voltar.
- Para ver o motivo: `sudo journalctl -u guardiao -n 50`.
- Para religar: `sudo systemctl restart guardiao` e depois `sudo guardiao status`.

## 6. Ler as ações e desfazer uma

```
sudo guardiao acoes -n 20
```

Cada linha traz o ID, o tipo de ação, o alvo, o resultado e quando vence. Resultados: "feito"; "apenas registrado (modo observar)"; "negado pela trava"; "falhou"; "não deu para confirmar se funcionou".

Para desfazer:

| Ação | Como desfazer |
|---|---|
| Bloquear IP | `sudo guardiao desbloquear IP` ou `/desbloquear IP`. Vence sozinho. |
| Fechar porta, bloquear saída | `sudo guardiao desfazer ID`. Vence sozinho. |
| Congelar processo | `/liberar ID` ou `sudo guardiao desfazer ID`. Vence sozinho no prazo (1 hora de fábrica, `congelamento.prazo` no config): o programa volta a rodar e o guardião avisa. Só congela o mesmo programa de novo se aparecer prova mais forte (continua alertando). Com o guardião desligado ninguém descongela: use `sudo guardiao desfazer ID` ou `sudo kill -CONT PID`. |
| Quarentena de arquivo | `sudo guardiao desfazer ID` (volta idêntico) |
| Isolar servidor | `/soltar_tudo`. Vence sozinho. |
| Encerrar processo ou sessão | Não volta. O arquivo do programa fica guardado. |

Para soltar todos os bloqueios de uma vez: `sudo guardiao soltar-tudo`.

Desbloquear, desfazer, liberar e soltar tudo funcionam em qualquer modo, inclusive observar e parado: só abrem o que o próprio guardião fechou.

## 7. Se houve invasão de verdade

1. **Não desligue nem formate às pressas.** Primeiro guarde as provas.
2. Copie para fora do servidor (para o seu computador) as pastas:
   - `/var/lib/guardiao/evidencias/` (o que o guardião coletou: programas, conexões, logs);
   - `/var/lib/guardiao/quarentena/` (os arquivos suspeitos, guardados sem executar);
   - o diário de ações e eventos em `/var/lib/guardiao/` (arquivos `diario*` e `eventos*`).

   No Windows, pelo PowerShell: `scp -r usuario@IP-DO-SERVIDOR:/caminho/da/copia .` (copie antes para a sua pasta com `sudo cp -r` e `sudo chown`).
3. Não abra nem execute nada da quarentena.
4. Chame um profissional. O mais seguro costuma ser montar um servidor novo e restaurar um backup de antes da invasão.
5. Troque todas as senhas e chaves (SSH, painel, banco, WordPress, token do robô do Telegram no @BotFather com `/revoke`).

**WordPress: a reinfecção é o padrão.** Apagar o arquivo malicioso não basta. Ele entrou por um plugin ou tema desatualizado. Atualize ou remova o plugin ou tema por onde ele entrou, senão ele volta em horas ou dias.

## 8. Avisos do painel no navegador

Só chegam se o painel está instalado (`docs/painel-acesso.md`).

| Aviso no Telegram | O que significa | O que fazer |
|---|---|---|
| "Alguém entrou no painel do guardião com a senha certa." | Uma entrada no painel deu certo. | Se foi você, nada. Se não foi, troque a senha já: `sudo guardiao painel-senha` (todas as sessões caem). |
| "[Gravidade ALTA] Várias senhas erradas seguidas no painel do guardião." | Cinco senhas erradas em seguida. O painel passou a esperar até 30 segundos entre tentativas. | Se não foi você, alguém está tentando adivinhar a senha. Confira que ela é longa e só do painel. O guardião segue protegendo. Se você usa endereço próprio com HTTPS, pense em voltar só para o túnel. |
| "[Confirmação] O painel pediu: ..." com `/confirmar 123456` | Alguém pediu no painel algo que afrouxa a proteção. Nada foi aplicado ainda. | Se foi você e as linhas batem com o que pediu: responda `/confirmar` com o código. Se não foi: não confirme, mande `/cancelar` e troque a senha do painel. O pedido vence sozinho em 10 minutos. |
| "Pedido do painel aplicado: ..." | O pedido foi confirmado e aplicado. | Confira no painel ou com `sudo guardiao status`. |
| "Pedido do painel não aplicado: ..." ou "Pedido do painel cancelado" | O pedido foi cancelado, venceu ou não passou na conferência. Nada mudou. | Leia o motivo na mensagem. Se quiser, peça de novo pelo painel. |
| "Código errado. ..." | O código enviado não confere. Três erros cancelam o pedido. | Copie o código exatamente da mensagem de confirmação. |
| "O painel pediu confirmações demais nesta hora" | Passou de 6 pedidos de confirmação na mesma hora. Os seguintes são recusados até a hora virar. | Se não foi você, alguém está usando o painel: troque a senha já com `sudo guardiao painel-senha` (todas as sessões caem). |

Como ler a mensagem de confirmação: ela mostra cada item que entra e cada item que sai das listas, um por linha (nunca "12 itens"), e o tamanho de cada rede (por exemplo, "/8: 16 milhões de endereços"). Se aparecer uma rede grande que você não pediu, não confirme. Limites do painel: no máximo 6 pedidos de confirmação por hora e um alerta de teste a cada 10 minutos. O número do dono no Telegram (`telegram.id_dono`) e os ajustes do Ollama (`ollama.url`, `ollama.uid`, `ollama.uids_extras`) só mudam pela linha de comando, editando o config; o painel não mexe neles.

Sem Telegram, confirme pelo terminal do servidor: `sudo guardiao painel-confirmar` (ou `sudo guardiao painel-confirmar --cancelar`).

Se `sudo guardiao status` mostrar uma linha "Painel: ..." com problema, as pastas da troca não conferem. Rode `sudo systemctl restart guardiao-painel-pastas guardiao` e veja de novo.
