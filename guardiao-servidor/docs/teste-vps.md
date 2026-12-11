# Teste do Guardião num VPS de verdade: roteiro para quem vai executar

Este documento acompanha o pacote `guardiao-servidor-1.0.0-teste.tar.gz`. Ele foi escrito para ser entregue a uma IA (ou a um técnico) que tem acesso SSH de root ao VPS. Quem executa não precisa conhecer o projeto: tudo o que é preciso está aqui.

O resultado do teste é **um arquivo** (`resultado-guardiao-....tar.gz`) e **um relatório curto**, que voltam para quem desenvolveu o Guardião.

## Para o dono do servidor (leia só esta parte)

1. Entregue à IA executora os dois arquivos: o pacote `.tar.gz` e este roteiro.
2. Antes de ela começar, faça um **snapshot** do VPS no painel da Hostinger (VPS, Snapshots e backups, Criar snapshot). É a garantia de volta.
3. Ela vai lhe fazer cinco perguntas (seção 3) e vai pedir a sua presença em dois momentos: para aprovar a "linha de base" (10 minutos de leitura) e para ligar o Telegram (10 minutos). No Telegram, **é você quem digita um comando** no "Terminal do navegador" do painel da Hostinger e cola ali o código do robô; a IA lhe diz o que digitar, mas nunca recebe esse código.
4. O Guardião fica no modo **observar** durante todo o teste: ele só anota o que faria. Não bloqueia nada, não mata programa, não mexe em arquivo.
5. No fim, ela lhe devolve um arquivo de resultado e um relatório. Envie os dois a quem desenvolveu o Guardião.
6. Nunca cole senha, token nem chave em conversa nenhuma, nem com a IA executora. O token do Telegram é colado só no terminal do servidor.

## 1. Contexto para quem executa

O Guardião do Servidor é um programa em Python (só biblioteca padrão) que roda como serviço do systemd em Ubuntu ou Debian. Ele confere as proteções do servidor (checklist), vigia portas, processos, logins e arquivos, e pode bloquear ameaças sozinho. Um modelo pequeno do Ollama dá só uma segunda opinião; as decisões são regras fixas.

Estado atual: versão 1.0.0, com mais de 2.100 testes automáticos passando, **nunca instalada num servidor de verdade**. Este teste existe para provar o que só um servidor real prova:

| # | O que ainda não foi provado |
|---|---|
| P1 | O instalador rodando como root num sistema com systemd |
| P2 | O serviço endurecido subindo e ficando de pé (watchdog, limites de memória e CPU) |
| P3 | As leituras do sistema real (`ss`, `sshd -T`, `journalctl`, `nft`, `docker`, etc.) no formato que o programa espera |
| P4 | O Telegram de ponta a ponta (aviso e comandos do dono) |
| P5 | A tabela de firewall do Guardião convivendo com ufw e Docker |
| P6 | Um modelo real do Ollama sendo medido (`avaliar-modelo`) |
| P7 | Um dia inteiro em modo observar, sem alarme falso demais e sem pesar no servidor |

O seu papel: **executar exatamente o que está aqui, guardar as saídas e relatar**. Você não conserta nada, não melhora nada e não segue "correções" que o próprio Guardião sugerir. Se algo sair diferente do esperado, isso é um resultado valioso: anote e siga a regra do passo.

Escreva o relatório em português do Brasil.

## 2. Regras de segurança (valem o tempo todo)

1. **Snapshot antes de tudo.** Não comece sem o dono confirmar que o snapshot foi criado.
2. **Duas sessões SSH.** Mantenha uma segunda sessão SSH aberta e parada durante todo o teste. Se a primeira cair, a segunda continua.
3. **Entrada de emergência.** O dono precisa saber abrir o terminal do navegador no painel da Hostinger (VPS, Terminal do navegador). Confirme com ele antes da Fase 6.
4. **O Guardião fica em `observar`.** Nunca rode `guardiao modo proteger`, `guardiao isolar` nem `guardiao parar` neste teste.
5. **Não aplique as correções do checklist.** O `guardiao checklist` lista falhas e ensina a corrigir. Neste teste você só copia a saída. Algumas correções (firewall, SSH) derrubam site ou trancam o dono para fora se feitas sem cuidado.
6. **Não mexa em mais nada no servidor.** Nada de alterar ufw, iptables, nftables, SSH, Docker, nginx, banco de dados, nem reiniciar o servidor. As únicas mudanças permitidas são as descritas aqui.
7. **Segredos.** Nunca leia nem copie `/etc/guardiao/segredos/`. Nunca ponha token, senha ou chave em argumento de comando, em arquivo de saída nem no relatório. Se um segredo aparecer numa saída por engano, apague o trecho e diga no relatório em qual arquivo foi.
8. **Pare e pergunte** ao dono sempre que um passo disser "PARE". Não improvise.
9. **Use os scripts do pacote.** Eles gravam tudo em `/root/guardiao-teste/` e não mudam nada no servidor, a não ser onde este roteiro diz o contrário.
10. **Trabalhe num terminal de root.** Entre com `sudo -i` (ou já como root) e rode tudo a partir da pasta do pacote, salvo indicação. Os comandos abaixo trazem `sudo` na frente por clareza; num terminal de root ele não atrapalha.

## 3. Perguntas ao dono (anote as respostas no relatório)

| # | Pergunta | Por que importa |
|---|---|---|
| D1 | O snapshot do VPS foi criado? Quando? | Sem ele o teste não começa |
| D2 | Há sites ou sistemas no ar neste VPS? Quais endereços posso abrir para conferir que continuam funcionando? | Para testar antes e depois de cada fase |
| D3 | Algum outro programa usa o Ollama deste servidor (automação, n8n, site, contêiner Docker)? | O Guardião restringe a porta do Ollama (11434). Se outro programa usa, a Fase 6 não é feita |
| D4 | De qual IP você costuma acessar o servidor? Ele é fixo? | Vira "IP de administrador", que o Guardião nunca bloqueia |
| D5 | Posso rodar os "ataques de mentira" da Fase 7 (inofensivos, descritos lá)? | Precisa de autorização |

## 4. As fases

Tempo total de trabalho: cerca de 2 horas, mais 24 horas de espera na Fase 8. Ordem obrigatória. Cada fase termina com uma conferência; se ela falhar, siga a regra da fase.

### Fase 0: preparação (10 min)

1. Confirme D1 a D5 com o dono.
2. Abra as duas sessões SSH (regra 2).
3. Copie o pacote para o servidor, em `/root/`, e confira a integridade:

```
cd /root
sha256sum guardiao-servidor-1.0.0-teste.tar.gz
```

**Esperado:** a soma igual à que está na seção 9 da cópia deste roteiro que o dono lhe entregou **fora** do pacote. **Se for diferente: PARE.** O arquivo chegou corrompido ou trocado. Se a sua cópia do roteiro não traz a soma na seção 9, PARE e peça a soma ao dono.

4. Extraia e entre na pasta:

```
mkdir -p /root/guardiao-pacote
tar -xzf /root/guardiao-servidor-1.0.0-teste.tar.gz -C /root/guardiao-pacote
cd /root/guardiao-pacote/guardiao-servidor
ls
```

**Esperado:** pastas `guardiao`, `instalacao`, `teste-vps`, `tests`, `docs`, `schemas` e os arquivos `README.md` e `config.exemplo.json`.

### Fase 1: retrato do servidor (15 min, só leitura)

Nada é instalado nem alterado. O script lê o sistema e roda os testes automáticos do pacote.

```
sudo bash teste-vps/1-retrato.sh
```

O que ele faz: grava em `/root/guardiao-teste/saidas/retrato/` a versão do sistema, memória, disco, serviços rodando, portas abertas, estado do firewall (ufw, nftables, iptables), Docker, SSH efetivo, fail2ban/CrowdSec, Ollama (versão, modelos, quem usa a porta 11434) e os grupos de controle (cgroup) dos processos. Ele não grava linha de comando de processo nem valor de variável de ambiente. Por fim roda os testes automáticos do pacote com prioridade baixa (1 a 5 minutos). Se o servidor estiver muito carregado, os testes podem ficar para depois: `sudo bash teste-vps/1-retrato.sh --sem-testes`.

**Esperado:**

- uma linha por item no formato `[R-xx] descrição -> código N` (ou `-> ausente (... não existe)`). **Código diferente de 0 num item é normal** e não é motivo para parar: `ausente` e o código 127 querem dizer só que aquele programa não existe neste servidor;
- no item dos testes (`R-30`), a linha do resumo `Testes: Ran N tests in ...s / OK`, com N acima de 2.100 (o número exato está na seção 9). O que importa é o `OK`; pode haver `skipped`;
- um quadro `RESUMO PARA DECISÃO` (também gravado em `RESUMO.txt`);
- no fim, a linha `Retrato concluído`.

**Se os testes falharem:** continue o roteiro mesmo assim, mas diga no relatório quantos falharam. O arquivo `R-30.txt` vai no resultado.

**Decisões que saem desta fase** (o script imprime um resumo; copie-o para o relatório):

| Achado | O que fazer |
|---|---|
| Aparece a linha `PARE: o Guardião não instala neste servidor.` (sistema não é Ubuntu nem Debian, ou Python menor que 3.10) | PARE. Avise o dono e pule para a Fase 9 |
| `systemd: AUSENTE` | PARE. O Guardião precisa do systemd. Avise o dono e pule para a Fase 9 |
| `Docker: instalado mas sem resposta` | Siga, mas pergunte ao dono se há contêineres rodando. Se há, ou se ele não sabe, **não faça a Fase 6** (o retrato não conseguiu ver quem usa o Ollama) |
| `fail2ban` ou `crowdsec` ativos | Siga. Só não faça o teste opcional de força bruta da Fase 7 |
| `Ollama:` com conexões de fora maior que zero, ou algum contêiner que **cita** o Ollama, ou resposta "sim" em D3 | Siga, mas **não faça a Fase 6** |
| `Ollama:` com contêiner que **pode alcançar** o servidor (mas não cita o Ollama) | Pergunte ao dono se esse contêiner usa o Ollama. Se usa, ou se ele não sabe, não faça a Fase 6 |
| `auditd: instalado` | Siga. Saiba que o instalador vai gravar `/etc/audit/rules.d/guardiao.rules` e recarregar as regras do auditd; diga isso ao dono |
| `Pastas temporárias: /tmp NÃO deixa executar` | Siga. O ataque de mentira A1 da Fase 7 vai sair como "não feito" |
| Comando `nft` não existe | Siga até a Fase 5. A Fase 6 fica sem fazer; diga no relatório |

Antes de seguir, confira que os sites de D2 respondem e anote o resultado:

```
curl -sS -o /dev/null -m 15 -w '%{http_code} %{time_total}s\n' https://ENDERECO-DO-SITE/
```

### Fase 2: instalação em modo observar (10 min)

```
sudo bash teste-vps/2-instalar-observar.sh
```

O que ele faz: guarda o estado do firewall, roda o instalador oficial com as respostas mais conservadoras (`instalacao/instalar.sh --sem-kit`, respondendo "não" a todas as perguntas: não instala ferramentas extras, não mexe no Ollama, não registra IP de administrador), e confere que o firewall ficou igual.

O instalador cria: `/opt/guardiao` (programa), `/etc/guardiao` (config e segredos), `/var/lib/guardiao` (dados), quatro unidades em `/etc/systemd/system/guardiao*`, o atalho `/usr/local/sbin/guardiao`, e liga o serviço `guardiao.service` e o agendamento `guardiao-noturno.timer`. Nada mais.

O ajuste do Ollama que o instalador oferece **não** é aplicado neste teste.

**Esperado:**

- os títulos `== Conferindo o sistema ==` até `== Pronto. Próximos passos ==`;
- a linha `Firewall: igual antes e depois da instalação`;
- a linha `Serviço guardiao: active`;
- a linha `Tabela inet guardiao: ausente (certo em modo observar)`.

**Se aparecer `Firewall: DIFERENTE`:** abra o arquivo de diferenças que a linha indica. Se a diferença for só em tabelas de outro programa que bane IPs sozinho (fail2ban, CrowdSec), não foi o instalador: anote e siga. Qualquer outra diferença: anote, não tente desfazer, e siga para a Fase 3.

**Se o serviço não ficar `active`:** não tente consertar. Rode a Fase 3 (ela guarda o motivo) e pule direto para a Fase 9.

### Fase 3: conferência depois de instalar (10 min, só leitura)

```
sudo bash teste-vps/3-conferir.sh
```

Este script pode ser rodado quantas vezes quiser. Cada rodada grava numa pasta nova (`/root/guardiao-teste/saidas/conferir-AAAAMMDD-HHMMSS/`). Ele guarda: situação do serviço e o registro dele, `guardiao status`, `guardiao diagnostico`, a verificação das unidades pelo systemd, consumo de memória e CPU, as tabelas do nftables, uma cópia do config (sem senha), o checklist em texto e em JSON, e os últimos eventos e ações. No fim imprime um `RESUMO DA CONFERÊNCIA`.

Na **primeira** rodada ele também grava as amostras das leituras do sistema em `/root/guardiao-teste/amostras/` (item `C-19`). Essa parte é a mais demorada: confere os arquivos de todos os pacotes instalados e pode levar alguns minutos, com prioridade baixa. Nas rodadas seguintes as amostras não são refeitas. As amostras deixam de fora, de propósito, as leituras que gravariam algo no servidor e as que trazem linha de comando de outros programas (aparecem como `Fora das amostras (...)`).

O script inteiro leva de 3 a 15 minutos. Se um item mostrar `código 124 (passou do limite ...)`, anote e siga.

**Esperado em `guardiao status`** (arquivo `C-04.txt`):

```
Modo: observar
Para proteger falta: linha de base aprovada; Telegram configurado e testado; administradores definidos (administradores.ips); ensaio feito
Disjuntor: fechado
Linha de base: não aprovada
Laço do vigia: rodando
Ações valendo: 0
```

Depois destas vêm outras linhas (`Último checklist: ...`, `Cérebro: ...`): é normal.

**Esperado em `guardiao diagnostico`** (arquivo `C-05.txt`): `Config: válido`, `Pasta de dados: gravável`, `Laço do vigia: rodando`, e de preferência `Coletas: nenhuma com erro`. **Qualquer linha em "Coletas com erro" é um resultado importante**: é exatamente o que este teste procura (P3). Não é motivo para parar. Logo depois de instalar é normal aparecer `Rotina noturna: ainda não rodou`.

**Esperado nas tabelas do nftables** (arquivo `C-09.txt`): **não** aparece `table inet guardiao`. Em modo observar, antes do ensaio, o Guardião não toca no firewall.

**Checklist** (arquivos `C-12a.txt` e `C-12b.json`): vai listar falhas do servidor. Código de saída 1 é normal (quer dizer "há falha grave"). **Não corrija nada** (regra 5).

Confira de novo os sites de D2 com o `curl` da Fase 1.

### Fase 4: linha de base, administrador e Telegram (20 min, com o dono presente)

**4.1 Linha de base.** É a lista do que é normal neste servidor.

```
sudo guardiao linha-de-base criar   | sudo tee /root/guardiao-teste/saidas/F4-1-criar.txt
sudo guardiao linha-de-base mostrar | sudo tee /root/guardiao-teste/saidas/F4-1-mostrar.txt
```

Mostre ao dono a saída do `mostrar` (portas abertas, contas, quem tem poder de root, chaves SSH, agendamentos, contêineres). **PARE** e pergunte: "Você reconhece tudo isto?". Se ele reconhecer:

```
sudo guardiao linha-de-base aprovar | sudo tee /root/guardiao-teste/saidas/F4-1-aprovar.txt
```

**Esperado no `aprovar`:** a frase `pedido registrado; o guardião atende em até 10 segundos. ...`. É assim mesmo: com o serviço rodando, os comandos que mudam o Guardião deixam um pedido e o serviço atende em seguida. Espere 20 segundos e rode `sudo guardiao status`: a linha tem de ser `Linha de base: aprovada em <data>`. Se continuar `não aprovada` depois de 1 minuto, anote e siga.

Se ele não reconhecer algum item, **não aprove**: anote qual item e siga sem linha de base (a Fase 7 perde os testes da porta nova e do agendamento novo).

**4.2 IP de administrador.** Use o IP de D4. Se a sua conexão SSH sai do computador do dono, ele aparece em `echo $SSH_CONNECTION` (primeiro campo). Troque `IP_DO_DONO` abaixo e rode:

```
sudo cp -a /etc/guardiao/config.json /etc/guardiao/config.json.antes-do-admin
sudo python3 - <<'PY'
import json
caminho = "/etc/guardiao/config.json"
config = json.load(open(caminho, encoding="utf-8"))
for ip in ["IP_DO_DONO"]:
    if ip not in config["administradores"]["ips"]:
        config["administradores"]["ips"].append(ip)
json.dump(config, open(caminho, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
PY
sudo guardiao status
```

**Esperado:** a primeira linha é `Modo: observar`. **Se aparecer uma mensagem de config inválido** (ou qualquer erro no lugar do status): devolva a cópia com `sudo cp -a /etc/guardiao/config.json.antes-do-admin /etc/guardiao/config.json`, anote a mensagem e siga sem administrador.

Com o config válido: `sudo systemctl restart guardiao` e, 20 segundos depois, `sudo guardiao status` de novo. **Esperado:** a linha `Para proteger falta:` não cita mais `administradores definidos`.

**4.3 Telegram.** Precisa do dono, com o Telegram aberto. **O token do robô é um segredo: quem digita o comando desta etapa é o dono, numa sessão que só ele vê.** Você (quem executa) só orienta e nunca recebe o token: nem no chat, nem em arquivo, nem em comando.

1. O dono conversa com `@BotFather` no Telegram, envia `/newbot`, escolhe um nome e recebe o **token** do robô. Ele guarda o token com ele.
2. O dono abre o **Terminal do navegador** no painel da Hostinger (ou uma sessão SSH dele, no computador dele) e roda `sudo guardiao configurar-telegram`. Aparece `Token do robô (não aparece na tela):`. Ele cola o token ali e aperta Enter. Nada aparece na tela enquanto ele cola: é assim mesmo.
3. Esperado: `Token gravado em /etc/guardiao/segredos/telegram (modo 0600).` e `Token aceito. Agora mande qualquer mensagem ao robô, em conversa privada (esperando até 60 s).`
4. O dono manda "oi" para o robô dele, no Telegram. Esperado: `Mensagem recebida do número N.` e a pergunta `Gravar esse número como dono no config agora? [s/N]`. Ele responde `s`.
5. Daí em diante é com você de novo. Rode:

```
sudo systemctl restart guardiao
sleep 20
sudo guardiao testar-alerta | sudo tee /root/guardiao-teste/saidas/F4-3-testar-alerta.txt
```

6. **Esperado no `testar-alerta`:** a frase `pedido registrado; o guardião atende em até 10 segundos. ...` (o serviço manda a mensagem em seguida). Pergunte ao dono se a mensagem de teste chegou no Telegram e peça o texto dela (ou uma descrição).
7. Peça ao dono para mandar ao robô, um de cada vez: `/status` e `/ajuda`. Anote se o robô respondeu, em quanto tempo e o que respondeu.

**Nunca** rode `configurar-telegram` por um canal sem terminal de verdade (comando remoto sem tela, entrada vinda de arquivo ou de outro comando): nesse caso o programa lê o token da entrada comum e ele pode ficar no histórico ou nos seus registros. Se o dono não conseguir abrir um terminal dele, **pule o Telegram** e anote.

**Se o Telegram falhar** (`o Telegram não respondeu (...)`, `o Telegram recusou o token`, `nenhuma mensagem privada chegou em 60 s; rode de novo e mande a mensagem`): anote a mensagem exata. O dono pode rodar o comando de novo, uma vez (o token gravado na tentativa anterior é substituído pelo novo). Se falhar de novo, siga: o teste continua sem Telegram. Saiba que, mesmo com a falha, o token digitado fica gravado em `/etc/guardiao/segredos/telegram`; diga isso ao dono no relatório.

Ao fim da fase rode `sudo guardiao status`. **Esperado:** `Linha de base: aprovada em ...` e `Para proteger falta: ensaio feito` (só isso). Cada etapa que não deu certo deixa o seu item nessa linha (`linha de base aprovada`, `Telegram configurado e testado`, `administradores definidos (administradores.ips)`): anote e siga.

### Fase 5: o cérebro, com um modelo real do Ollama (opcional, 30 a 90 min)

Só faça se **todas** forem verdade: o Ollama está instalado e ativo (retrato, item `R-15`); o dono concorda; a memória disponível é de pelo menos 4 GB (`free -m`, coluna `available`); é um horário de pouco movimento nos sites. Se alguma não for, pule e diga qual.

Primeiro confira que o Ollama responde e qual modelo o Guardião vai usar:

```
curl -sS -m 5 http://127.0.0.1:11434/api/version
sudo python3 -c 'import json; print(json.load(open("/etc/guardiao/config.json"))["ollama"]["modelo"])'
sudo ollama list
df -h /
```

O modelo que o Guardião usa é o que o segundo comando mostrou (o padrão é `qwen3:4b`). Se o `ollama list` já mostrar esse modelo, não precisa baixar. Se não mostrar, baixe com `sudo ollama pull NOME-DO-MODELO`: ocupa cerca de 3 GB de disco, então só baixe se o `df` mostrar pelo menos 6 GB livres.

Depois lance a avaliação, guardando o número do processo num arquivo:

```
sudo sh -c 'nohup guardiao avaliar-modelo > /root/guardiao-teste/saidas/F5-avaliar-modelo.txt 2>&1 & echo $! > /root/guardiao-teste/avaliar.pid'
sudo tail -f /root/guardiao-teste/saidas/F5-avaliar-modelo.txt
```

A avaliação leva de 15 minutos a mais de uma hora em servidor sem placa de vídeo. Enquanto roda, confira os sites de D2 a cada 10 minutos. **Se um site ficar lento demais, pare a avaliação** e anote. Só pare se ela ainda estiver rodando (o `tail` ainda não mostrou a tabela final):

```
sudo kill "$(sudo cat /root/guardiao-teste/avaliar.pid)"
```

Depois de parar, o Ollama ainda pode levar até 1 minuto para terminar a resposta que estava no meio; a carga cai em seguida. Não use `pkill` nem `killall`: pare só o processo cujo número está no arquivo.

**Esperado:** a primeira linha `Avaliando o modelo <nome> com <N> casos. ...`, linhas de andamento (`  P-01: 10 de 80` etc.), uma tabela final com o acerto por pergunta, a frase `Nas perguntas aprovadas o guardião passa a ouvir a IA; nas outras vale só a regra fixa.` e, por último, `pedido registrado; o guardião atende em até 10 segundos. ...`. Espere 20 segundos e rode `sudo guardiao status`: a última linha passa a ser `Cérebro: <modelo> avaliado em <data>; perguntas liberadas: ...` (a lista pode vir vazia). Qualquer que seja a nota, é resultado válido. Se aparecer `o cérebro não está disponível: ...` ou `não consegui ler a impressão digital do modelo no Ollama`, anote o texto e siga.

### Fase 6: ensaio do firewall (10 min; é a única fase que toca o firewall)

**Só faça se todas forem verdade:**

- o dono autorizou;
- o dono sabe abrir o terminal do navegador da Hostinger (regra 3);
- só o próprio servidor usa o Ollama, e só pela conta root ou pela conta do Ollama (D3 = não; o retrato não achou cliente de fora, nem contêiner marcado com "cita", nem programa de outra conta);
- o comando `nft` existe;
- se há Docker, ele respondeu no retrato (a linha `Docker: instalado mas sem resposta` não apareceu).

Se alguma falhar, **pule a fase** e diga qual condição faltou.

**O que o ensaio faz.** Cria a tabela `inet guardiao` no nftables, bloqueia por 1 minuto o IP de documentação `192.0.2.123` (que não é de ninguém), confere, desbloqueia e confere de novo. A tabela **fica** depois do ensaio. Ela não toca no ufw nem nas regras do Docker.

**O efeito que fica, diga ao dono antes.** A partir do ensaio, a porta 11434 (Ollama) só aceita conexão nascida no próprio servidor, e só do root e da conta do Ollama. Na prática, deixam de alcançar o Ollama:

- qualquer computador de fora;
- contêiner Docker em rede própria (a rede padrão do Docker) que fala com o Ollama do servidor;
- um Ollama que rode dentro de contêiner com a porta 11434 publicada;
- programa do próprio servidor que rode com outra conta (por exemplo um sistema em PHP rodando como `www-data`).

O Guardião continua falando com o Ollama, porque roda como root. Se o dono usa o Ollama de algum desses jeitos, **não faça o ensaio**: anote e pule.

```
sudo bash teste-vps/6-ensaio.sh
```

O script guarda o firewall de antes, roda `guardiao ensaio --confirmar`, espera o serviço fazer o ensaio (até 2 minutos), guarda o firewall de depois e compara tudo o que **não** é a tabela do Guardião.

Ele se recusa a rodar (`RECUSADO: ...`, código 3) se: o Guardião não está instalado ou não está em modo observar; não há `nft`; há conexão de fora usando o Ollama; há programa de outra conta deste servidor ligado ao Ollama; há contêiner que usa ou publica o Ollama; ou o Docker está ativo mas não respondeu. **Recusa é resultado: anote o texto e pule a fase.** Não use a opção `--forcar` sem o dono mandar.

Se aparecer `AVISO: o contêiner NOME alcança o servidor; confirme com o dono que ele não usa o Ollama.`, o script segue. Pergunte ao dono e anote a resposta.

**Esperado, nesta ordem:**

- `pedido registrado; o guardião atende em até 10 segundos. ...` (com o serviço rodando, quem faz o ensaio é o serviço);
- `O serviço recebeu o pedido. Esperando ele fazer o ensaio (até 120 s)...`;
- `Outras tabelas: iguais antes e depois`;
- `ufw: igual antes e depois` (ou `ufw: ausente`);
- `Tabela inet guardiao: presente`;
- `Ensaio: bloqueio aplicado e conferido -> sim`;
- `Ensaio: bloqueio removido e conferido -> sim`;
- `Ensaio: marcado como feito -> sim`;
- `Modo: observar` e `Para proteger falta: nada` (se as etapas da Fase 4 deram certo; se não, só os itens delas);
- `[F6-ollama] Ollama responde ao root depois do ensaio -> código 0` (se o Ollama está instalado).

Se algum `Ensaio: ... -> NÃO` aparecer, ou `AVISO: o serviço não registrou o fim do ensaio em 120 s`, ou `Ensaio: o diário registrou falha: ...`, ou `Outras tabelas: DIFERENTES`: anote o texto exato, faça as conferências à mão abaixo e siga para a Fase 7. No caso do `AVISO`: se o serviço recusou o ensaio, o motivo só chega pelo Telegram do dono (se estiver ligado), então pergunte a ele se chegou mensagem e qual; guarde também o registro do serviço, que mostra se houve erro (`sudo journalctl -u guardiao -n 50 --no-pager | sudo tee /root/guardiao-teste/saidas/F6-registro-do-servico.txt`). **O ensaio não é repetido.**

**Logo depois, confira à mão e anote:**

1. Abra uma **terceira** sessão SSH nova. Tem de entrar.
2. Os sites de D2 respondem (o `curl` da Fase 1).
3. `sudo docker ps` mostra os mesmos contêineres de antes, e os serviços deles respondem.
4. `sudo guardiao status` continua com `Modo: observar`.

**Se qualquer coisa parar de funcionar:** `sudo guardiao soltar-tudo`. Se não resolver: `sudo nft delete table inet guardiao`. Isso desfaz tudo o que o ensaio pôs. Anote o que parou e pule para a Fase 9. **Não** ligue o modo proteger mesmo que o status diga que não falta nada.

### Fase 7: ataques de mentira (25 min; só com D5 = sim)

São quatro situações inofensivas que um invasor de verdade produziria. Em modo observar o Guardião só anota o que faria. O script cria, espera o Guardião ver, guarda o que ele registrou e **apaga tudo no fim**, mesmo se for interrompido.

```
sudo sh -c 'nohup bash teste-vps/7-ataques-de-mentira.sh > /root/guardiao-teste/saidas/F7-console.txt 2>&1 &'
sudo tail -f /root/guardiao-teste/saidas/F7-console.txt
```

| # | O que o script faz | O que o Guardião deve registrar |
|---|---|---|
| A1 | Copia o programa `sleep` do sistema para `/tmp/guardiao-teste-sleep` e o deixa rodando por 4 minutos com a conta `nobody` | Evento `DPR-01` (processo rodando de pasta temporária); no diário, `faria` com `congelar_processo` |
| A2 | Abre a porta TCP 8099 (ou 18099, ou 28099, se a anterior já estiver em uso) em todas as interfaces por 4 minutos, sem atender conexão nenhuma | Evento `DPO-01` (porta pública fora da linha de base); `faria` com `fechar_porta`. Só é feito se a linha de base foi aprovada |
| A3 | Cria `/etc/cron.d/guardiao-teste` com uma linha que nunca roda (30 de fevereiro) | Evento `DPE-01` (agendamento novo). Só é feito se a linha de base foi aprovada |
| A4 | Cria um arquivo `.php` inofensivo (só um comentário) na primeira pasta de upload do config, se houver | Evento `DWE-01` (PHP em pasta de upload); `faria` com `quarentena_arquivo`. Pode levar até 17 minutos |

O script se recusa a rodar (`RECUSADO: ...`) se o Guardião não estiver em `Modo: observar`. Se o site tiver um plugin de segurança (Wordfence e parecidos), ele pode avisar o dono do arquivo `.php` do A4: é o teste, e o arquivo some sozinho no fim.

**Esperado no fim:** a linha `Limpeza feita: nada do teste ficou no servidor` e, por último, um `QUADRO DOS ATAQUES DE MENTIRA` com uma linha por ataque. Cada linha termina de um destes jeitos:

- `visto; faria: sim`: o Guardião viu e anotou a ação que tomaria em modo proteger;
- `visto; faria: não`: viu e só avisaria (é o esperado no A3, que só gera alerta);
- `visto; faria: não (negado: motivo)`: viu, mas uma trava de segurança dele recusou a ação. Anote o motivo;
- `NÃO visto`: o Guardião não registrou o ataque no prazo;
- `não feito (motivo)`: o script não chegou a montar o ataque (por exemplo sem linha de base, ou sem pasta de upload no config).

Se chegou alerta no Telegram do dono, peça o texto e anote. **Nenhuma dessas respostas é motivo para parar**: todas são resultado.

**Se aparecer `ATENÇÃO: ficou no servidor: ...`:** apague à mão os arquivos listados (`sudo rm -f` em cada caminho) e anote.

Confira à mão que nada ficou: `ls /tmp/guardiao-teste-* /etc/cron.d/guardiao-teste 2>&1` deve dizer que não existem.

**Teste opcional de força bruta no SSH (A5).** Só se `fail2ban` e `crowdsec` **não** estiverem ativos e o dono autorizar. De **fora** do servidor, tente entrar 10 vezes com um usuário que não existe:

```
for i in $(seq 10); do ssh -o BatchMode=yes -o PubkeyAuthentication=no -o PreferredAuthentications=password -o ConnectTimeout=8 usuario-que-nao-existe@IP-DO-SERVIDOR true; done
```

Depois, no servidor: `sudo guardiao eventos -n 20` e `sudo guardiao acoes -n 20`. Esperado: evento `DAC-01` (força bruta no SSH) e, no diário, `faria` com `bloquear_ip` ou `negado` (se o IP de origem é o do administrador, o Guardião se recusa a bloquear: é o comportamento certo). Anote o que aparecer.

### Fase 8: um dia inteiro observando (24 h de espera, 10 min de trabalho)

Deixe o Guardião rodando por pelo menos 24 horas, de modo que passe uma madrugada (a rotina noturna roda por volta das 03:30, hora do servidor). Não mexa em nada.

Depois das 24 horas:

```
sudo bash teste-vps/3-conferir.sh
```

**Esperado:** serviço `active`, `NRestarts=0` (o serviço não reiniciou sozinho; se você reiniciou o serviço à mão na Fase 4, isso não conta), memória bem abaixo de 400 MB, `guardiao-noturno.service` com a última execução bem-sucedida, a linha `Rotina noturna: última em <data>` no diagnóstico (`C-05`), e o dono ter recebido o resumo diário no Telegram (pergunte a ele).

Pergunte também ao dono: "Os sites e sistemas funcionaram normalmente nestas 24 horas? Chegou algum alerta no Telegram? Quantos?".

### Fase 9: empacotar o resultado (5 min)

```
sudo bash teste-vps/9-empacotar.sh
```

O script procura segredos nas saídas (mostra só o nome do arquivo, a linha e o tipo, nunca o conteúdo) e cria `/root/guardiao-teste/resultado-guardiao-NOME-DATA.tar.gz`. Ele não roda a conferência de novo: usa as rodadas que já existem (só roda uma se não houver nenhuma, ou se você pedir com `--conferir`). No fim mostra o tamanho do arquivo e a soma SHA-256 dele: copie as duas para o relatório.

**Se ele avisar `POSSÍVEL SEGREDO`:** ele não cria o pacote (código 4). Abra cada arquivo indicado, na linha indicada. Se for mesmo um segredo, apague o trecho, rode o script de novo e diga no relatório em qual arquivo foi, **sem copiar o segredo** (isso também é um resultado: a máscara de segredos do Guardião falhou ali). Se for alarme falso (um texto que só parece senha), rode `sudo bash teste-vps/9-empacotar.sh --mesmo-assim` e diga no relatório quais linhas eram.

Copie o `.tar.gz` para fora do servidor e entregue ao dono, junto com o relatório da seção 6.

## 5. Emergência

| Situação | O que fazer |
|---|---|
| Algo parou depois do ensaio (Fase 6) | `sudo guardiao soltar-tudo`; se não resolver, `sudo nft delete table inet guardiao` |
| O Guardião está pesando no servidor | `sudo systemctl stop guardiao guardiao-noturno.timer` (ele para de vigiar; nada fica bloqueado) |
| Perdi o SSH | O dono abre o terminal do navegador da Hostinger e roda os comandos da primeira linha |
| Quero tirar tudo | Seção 8 |
| Nada resolve | O dono restaura o snapshot no painel da Hostinger |

Em qualquer emergência: anote a hora, o que estava fazendo e a mensagem de erro, e pule para a Fase 9.

## 6. O relatório que eu preciso receber

Além do arquivo `.tar.gz`, escreva um relatório curto, neste formato exato. Onde houver saída de comando, ela já está no `.tar.gz`: no relatório ponha só o veredito e o que fugiu do esperado.

```
RELATÓRIO DO TESTE DO GUARDIÃO 1.0.0
Data e hora de início e de fim (com fuso):
Quem executou:
Servidor: sistema e versão, memória, núcleos, provedor

RESPOSTAS DO DONO
D1 snapshot:
D2 sites conferidos:
D3 outro programa usa o Ollama:
D4 IP de administrador é fixo:
D5 ataques de mentira autorizados:

FASES (para cada uma: FEITA / PULADA / INTERROMPIDA, e por quê)
Fase 0 preparação (soma SHA-256 conferiu?):
Fase 1 retrato (testes: quantos rodaram, quantos falharam, quantos pulados):
Fase 2 instalação (serviço active? firewall igual?):
Fase 3 conferência (status igual ao esperado? coletas com erro: quais?):
Fase 4 linha de base (aprovada?), administrador (config válido?), Telegram (teste chegou? /status respondeu? em quanto tempo?):
Fase 5 avaliar-modelo (modelo, duração, nota por pergunta, os sites ficaram lentos?):
Fase 6 ensaio (recusado? por quê? as três linhas "Ensaio: ... -> sim" apareceram? outras tabelas iguais? SSH novo entrou? sites e contêineres ok?):
Fase 7 ataques de mentira (A1 a A5: copie a linha do quadro de cada um; alerta chegou no Telegram?):
Fase 8 24 horas (reinícios, memória, rotina noturna, resumo diário chegou?, quantos alertas, os sites funcionaram?):
Fase 9 empacotar (nome, tamanho e soma SHA-256 do arquivo; houve aviso de segredo?):

TUDO O QUE SAIU DIFERENTE DO ESPERADO
(uma linha por item: fase, passo, o que era esperado, o que aconteceu, nome do arquivo de saída)

MENSAGENS DE ERRO, na íntegra

O QUE O DONO DISSE (alertas que chegaram, se entendeu os textos, se algo o incomodou)

O QUE VOCÊ PRECISOU FAZER FORA DO ROTEIRO, e por quê

DÚVIDAS que o roteiro não respondeu
```

## 7. O que eu espero encontrar no arquivo de resultado

| Pasta ou arquivo | Conteúdo |
|---|---|
| `saidas/retrato/R-*.txt` e `RESUMO.txt` | Um arquivo por leitura do sistema; `R-30.txt` com os testes |
| `saidas/instalacao/` | A saída completa do instalador e o firewall de antes e de depois |
| `saidas/conferir-*/C-*.txt` e `RESUMO.txt` | Uma pasta por rodada da conferência (pelo menos duas: logo após instalar e depois das 24 h) |
| `saidas/conferir-*/C-10-config.json` | O config gerado para este servidor (sem segredo) |
| `saidas/conferir-*/C-12b.json` | O checklist em JSON |
| `amostras/*.txt` | As saídas das leituras do sistema, já com segredos mascarados pelo Guardião |
| `saidas/F4-*.txt`, `F5-*.txt` | Linha de base, teste de alerta, avaliação do modelo |
| `saidas/ensaio/` | Firewall de antes e de depois do ensaio, a comparação, as linhas novas do diário (`diario-novas.txt`) e a tabela do Guardião |
| `saidas/ataques/` e `saidas/F7-console.txt` | O que o Guardião registrou em cada ataque de mentira, e o `QUADRO.txt` |
| `LEIA-ME.txt` | Data, nome do servidor, versão do pacote e a listagem de `saidas/` |

Pasta `ensaio/` ou `ataques/` vazia ou ausente quer dizer que a fase foi recusada ou pulada: diga o motivo no relatório.

O que **não** pode estar no arquivo: nada de `/etc/guardiao/segredos/`, nenhum token, senha ou chave privada.

## 8. Como tirar o Guardião do servidor

De dentro da pasta do pacote:

```
sudo bash instalacao/desinstalar.sh
```

Ele para os serviços, remove os bloqueios do Guardião, as unidades, o atalho e o programa. O config e os dados ficam guardados em `/etc/guardiao` e `/var/lib/guardiao` (só são apagados com `--apagar-dados`, que pede para digitar APAGAR). A pasta `/root/guardiao-teste` e a pasta do pacote podem ser apagadas à mão depois de copiar o resultado.

**Não desinstale sem o dono pedir.** O normal é deixar o Guardião em observar depois do teste.

## 9. Soma SHA-256 do pacote

A soma do pacote e o número exato de testes automáticos vêm na cópia deste roteiro que o dono recebeu **fora** do pacote (arquivo `ROTEIRO-TESTE-VPS.md`), nesta mesma seção. A cópia que está dentro do pacote (`docs/teste-vps.md`) não tem como trazer a soma do arquivo que a contém. Se você só tem a cópia de dentro, peça a outra ao dono antes de começar.
