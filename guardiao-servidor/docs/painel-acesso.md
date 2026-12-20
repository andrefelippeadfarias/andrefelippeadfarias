# Painel no navegador: instalar, ligar e acessar

## O que é o painel

O painel é a tela do Guardião no navegador. Mostra, com dados ao vivo, o que ele vigia: o modo, os eventos, as ações, as portas, os programas, o checklist e os sinais vitais do servidor (processador, memória, disco e rede). Também deixa você mudar as configurações por formulários e conversar com o Guardião.

Três regras que não mudam:

- **O painel só mostra e pede.** Quem decide e grava continua sendo o Guardião.
- **O que afrouxa a proteção precisa da sua confirmação por outro canal.** Mudar configuração, aprovar a linha de base, parar, mudar o modo, soltar tudo, isolar, desbloquear e desfazer só valem depois de você responder um código no Telegram, ou de rodar `sudo guardiao painel-confirmar` no servidor. Assim, quem roubar a sua senha do painel não desliga o Guardião.
- **O painel só escuta dentro do servidor** (no endereço `127.0.0.1`, porta `8787`). Da internet ninguém chega nele direto. Você chega por um túnel SSH (recomendado) ou por um endereço próprio com HTTPS.

## Instalar

Rode o instalador (de novo, se o Guardião já está instalado):

```
sudo ./instalacao/instalar.sh
```

Ele pergunta:

1. **"Instalar o painel no navegador? [s/N]"**. Responda `s`. O instalador cria a conta `guardiao-painel` (sem senha e sem login), a pasta `/var/lib/guardiao-painel`, os serviços do painel, e liga `painel.ligado` no config.
2. **"Criar a conta de túnel SSH só para o painel (painel-tunel)? [s/N]"**. Responda `s` se quer abrir o painel pelo túnel (o caminho mais seguro). O instalador cria a conta `painel-tunel` (sem senha, sem terminal), uma chave só para ela em `/root/guardiao-painel-chave` e uma regra do SSH que só deixa essa conta chegar ao painel. Essa pergunta nunca é respondida sozinha, nem com `--sim`.

A conta nova, a chave nova e a mudança no SSH aparecem para o próprio Guardião como novidades. Se você já tinha aprovado a linha de base, crie e aprove de novo:

```
sudo guardiao linha-de-base criar
sudo guardiao linha-de-base diferencas
sudo guardiao linha-de-base aprovar
```

## Definir a senha

Não existe senha de fábrica. Defina a sua (mínimo de 12 caracteres):

```
sudo guardiao painel-senha
```

Use uma senha só para o painel. Mesmo com túnel a senha é pedida: um site do próprio servidor com falha conseguiria chegar ao painel por dentro.

## Acesso pelo túnel SSH no Windows (recomendado)

O túnel liga a porta 8787 do seu computador à porta 8787 do servidor, por dentro do SSH. Nenhuma porta nova fica aberta na internet.

**1. Copie a chave para o seu computador.** A chave particular está no servidor em `/root/guardiao-painel-chave`. Copie para:

```
C:\Users\SEU_USUARIO\.ssh\guardiao-painel-chave
```

(troque `SEU_USUARIO` pelo seu usuário do Windows; crie a pasta `.ssh` se não existir). Jeitos de copiar:

- pelo gerenciador de arquivos da Hostinger (ou do seu provedor): baixe `/root/guardiao-painel-chave`;
- pelo WinSCP: entre como root, vá até `/root` e arraste o arquivo para a pasta `.ssh`.

O arquivo não tem extensão. Não abra nem edite.

Esses dois jeitos falham com frequência: muitos gerenciadores de arquivos não mostram a pasta `/root`, e muitos provedores não deixam entrar como root no WinSCP. **O caminho que sempre funciona** é copiar o texto da chave pelo terminal:

1. No terminal do servidor, mostre a chave:

   ```
   sudo cat /root/guardiao-painel-chave
   ```

2. Selecione o texto inteiro, da linha `-----BEGIN OPENSSH PRIVATE KEY-----` até a linha `-----END OPENSSH PRIVATE KEY-----`, **inclusive essas duas linhas**, e copie.
3. No Windows, abra o Bloco de Notas (arquivo novo) e cole.
4. Confira que, depois da linha `-----END ...-----`, há uma linha em branco (aperte Enter no fim, se não houver). Sem ela o SSH pode recusar a chave.
5. Menu Arquivo, "Salvar como". Em "Tipo", escolha **"Todos os arquivos (\*.\*)"** (senão o Bloco de Notas acrescenta `.txt`). Nome: `guardiao-painel-chave`. Pasta: `C:\Users\SEU_USUARIO\.ssh\`. Salve.

Essa chave só abre a tela de senha do painel e nada mais: não dá terminal, não dá arquivos, não entra no servidor.

**Se o SSH reclamar da permissão da chave** (a janela mostra `UNPROTECTED PRIVATE KEY FILE` ou `bad permissions`): o OpenSSH do Windows recusa chave que outros usuários do computador podem ler. Rode uma vez no Prompt de Comando (não no PowerShell) e tente de novo:

```
icacls "%USERPROFILE%\.ssh\guardiao-painel-chave" /inheritance:r /grant:r "%USERNAME%":R
```

**2. Apague a chave do servidor.** Depois de conferir que o arquivo está no seu computador (e que o túnel abre):

```
sudo shred -u /root/guardiao-painel-chave
```

Quem achar essa chave chega só à tela de senha do painel. Mesmo assim, ela não deve ficar no servidor.

**3. Prepare o arquivo `abrir-painel.bat`.** Ele está na pasta `instalacao` do Guardião. Copie para o seu computador, clique com o botão direito, "Editar" (abre no Bloco de Notas), e troque `COLOQUE_O_IP_AQUI` pelo IP do servidor. Exemplo:

```
set "SERVIDOR=203.0.113.7"
```

Salve.

**4. Dê dois cliques no `abrir-painel.bat`.** Ele confere o programa `ssh` e a chave, abre o túnel e, depois de 3 segundos, abre o navegador em `http://localhost:8787`. Na primeira vez o SSH pergunta se confia no servidor: digite `yes`.

**5. Deixe a janela preta aberta** enquanto usa o painel. Para sair, feche a janela.

**Se o navegador abrir com erro** ("não é possível acessar esse site"): o túnel ainda não estava pronto. Volte à janela preta, digite `yes` se ela perguntar, e recarregue a página com F5.

**Se a porta 8787 do seu computador estiver ocupada** (a janela mostra um erro de "port forwarding failed" ou "Address already in use"), use outra porta só do lado do seu computador. No `abrir-painel.bat`, troque:

```
set "PORTA=8787"
```

por:

```
set "PORTA=8790"
```

Não mude `PORTA_SERVIDOR`: é a porta do painel no servidor e continua `8787`. O comando que o arquivo roda passa a ser:

```
ssh -N -L 8790:127.0.0.1:8787 -i "%USERPROFILE%\.ssh\guardiao-painel-chave" painel-tunel@IP-DO-SERVIDOR
```

e o endereço no navegador passa a ser `http://localhost:8790`.

**Se o Windows disser que não acha o `ssh`:** em Configurações, Aplicativos, Recursos opcionais, instale o "Cliente OpenSSH".

## Acesso pelo túnel no Mac e no Linux

Copie a chave para `~/.ssh/guardiao-painel-chave`, deixe só você ler (`chmod 600 ~/.ssh/guardiao-painel-chave`) e rode no terminal (troque o IP):

```
ssh -N -L 8787:127.0.0.1:8787 -i ~/.ssh/guardiao-painel-chave -o ExitOnForwardFailure=yes painel-tunel@IP-DO-SERVIDOR
```

Abra `http://localhost:8787` no navegador. Deixe o terminal aberto; para sair, `Ctrl+C`.

Se o seu SSH tem a regra `AllowUsers` ou `AllowGroups`, acrescente `painel-tunel` nela, senão o túnel é recusado.

## Acesso com endereço próprio e HTTPS

Só para quem já tem um proxy com HTTPS (nginx, por exemplo) e um nome como `painel.seusite.com.br`. **Atenção: isso põe a tela de senha do painel na internet.** Qualquer pessoa pode tentar adivinhar a senha (o painel atrasa cada tentativa errada e avisa você pelo Telegram). O túnel é mais seguro.

Trecho de nginx (dentro do `server { ... }` que já tem o certificado HTTPS):

```
location / {
    proxy_pass http://127.0.0.1:8787;
    proxy_set_header Host painel.seusite.com.br;
    proxy_http_version 1.1;
}
```

Depois, no `/etc/guardiao/config.json`, na seção `painel`:

- `"https": true` (o cookie de sessão passa a só andar por HTTPS);
- `"nomes": ["painel.seusite.com.br"]` (o painel recusa qualquer outro nome).

Edite o arquivo e rode `sudo guardiao diagnostico` para conferir que ele continua válido. Depois: `sudo systemctl restart guardiao` e `sudo systemctl restart guardiao-painel`.

## Confirmar um pedido

Quando você pede no painel algo que afrouxa a proteção, o painel mostra "aguardando confirmação". Então:

- **Pelo Telegram:** chega uma mensagem com o que foi pedido e a frase `/confirmar 123456`. Responda exatamente isso para aplicar. Para desistir: `/cancelar`. O código vale 10 minutos; três códigos errados cancelam o pedido.
- **Pelo terminal do servidor:** `sudo guardiao painel-confirmar` mostra o pedido e pergunta "Aplicar? [s/N]". Para desistir: `sudo guardiao painel-confirmar --cancelar`.

Se chegar um pedido de confirmação que você não fez, não confirme e troque a senha do painel.

O que a mensagem de confirmação mostra e os limites:

- A mensagem mostra **cada item que entra e cada item que sai** de uma lista (por exemplo, a lista de IPs de administrador), um por linha, nunca um resumo como "12 itens". Em rede, mostra o tamanho dela, como "/8: 16 milhões de endereços". Leia tudo antes de confirmar: uma rede enorme na lista de confiança é sinal de golpe. Se a mudança não cabe inteira na mensagem, o painel recusa e pede que você mude pela linha de comando.
- No máximo **6 pedidos de confirmação por hora** e **um alerta de teste a cada 10 minutos** pelo painel. Passou disso, o painel recusa.
- Algumas coisas **só mudam pela linha de comando**, nunca pelo painel: o seu número de dono no Telegram (`telegram.id_dono`, para onde vão os códigos) e os ajustes do Ollama (`ollama.url`, `ollama.uid`, `ollama.uids_extras`).
- Se chegar no Telegram **"O painel pediu confirmações demais nesta hora"**, alguém (talvez com a sua senha) está pedindo mudanças sem parar. Se não foi você, troque a senha do painel já: `sudo guardiao painel-senha` (todas as sessões caem).

## Esqueci a senha

Defina outra:

```
sudo guardiao painel-senha
```

As sessões abertas caem e todo mundo tem de entrar de novo com a senha nova.

## Desligar o painel

- **Por um tempo:** `sudo systemctl stop guardiao-painel`. Para voltar: `sudo systemctl start guardiao-painel`.
- **De vez:** no `/etc/guardiao/config.json` ponha `"ligado": false` na seção `painel`, rode `sudo systemctl disable --now guardiao-painel` e `sudo systemctl restart guardiao`. Para tirar também a regra do túnel do SSH: `sudo rm /etc/ssh/sshd_config.d/60-guardiao-painel.conf`, `sudo sshd -t` e, se não houver erro, `sudo systemctl reload ssh`.
- **Desinstalar o Guardião** (`sudo ./instalacao/desinstalar.sh`) remove os serviços do painel e a regra do SSH, e volta `"ligado": false` no config. As contas `guardiao-painel` e `painel-tunel` e a pasta `/var/lib/guardiao-painel` só são apagadas com `--apagar-dados`.

## O que o painel NÃO faz

- Não tem segundo fator (código de aplicativo) na entrada. Só a senha.
- Não tem vários usuários com permissões diferentes. É um dono, uma senha.
- Não grava o token do Telegram nem a senha do painel, não faz o ensaio do firewall e não mede a IA. Isso continua só na linha de comando, de propósito.
- Não mostra mais de 24 horas nos gráficos.
- Não conversa com IA de fora do servidor. A explicação da IA local nunca decide nada.

## Riscos, em linguagem simples

1. **É mais um programa escutando no servidor.** Só dentro do servidor e sem poderes, mas é mais um.
2. **Quem souber a sua senha do painel, ou invadir o programa do painel, vê tudo o que ele mostra:** o config (sem segredos), as portas, os programas com a linha de comando, os agendamentos e os eventos. O Guardião esconde senhas nas linhas de comando por padrões conhecidos, e algum formato diferente pode escapar.
3. **Essa pessoa pode pedir, sem confirmação:** retomar, encerrar um programa que o Guardião já congelou, testar o alerta, rodar o checklist, propor (sem aprovar) uma linha de base e pedir explicações à IA até o limite da hora. Não pode, sem o seu Telegram ou o terminal do root: mudar configuração, aprovar linha de base, parar, mudar o modo, soltar, isolar, desbloquear nem desfazer.
4. **Alguém pode errar a senha de propósito** para deixar a sua entrada lenta (até 30 segundos entre tentativas). Você é avisado pelo Telegram. O Guardião segue protegendo.
5. **A explicação da IA pode estar errada.** Um nome de arquivo escolhido por um invasor pode tentar enganá-la. Ela aparece sempre abaixo dos dados, e os dados são o que vale.
6. **Cada ação que afrouxa a proteção pede a sua confirmação.** É um passo a mais, de propósito.
