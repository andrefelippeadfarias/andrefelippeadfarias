# Atualização do Guardião de 1.0.0 para 1.2.0: roteiro para quem vai executar

Este documento acompanha o pacote novo do Guardião (versão 1.2.0). Ele foi escrito para a IA (ou o técnico) que já instalou a versão 1.0.0 neste servidor seguindo o `docs/teste-vps.md`, com acesso SSH de root. Quem executa não precisa conhecer o código: tudo o que é preciso está aqui.

O resultado é **um arquivo** (`resultado-guardiao-....tar.gz`) e **um relatório curto** (seção 6), que voltam para quem desenvolveu o Guardião.

## Para o dono do servidor (leia só esta parte)

1. **O que vai acontecer.** A IA executora vai trocar o programa do Guardião pela versão nova. A versão nova traz duas coisas: um **painel no navegador**, para você ver o Guardião numa tela, e **defesas contra ataques feitos com IA** (programas de IA usados por invasores).
2. **Sua decisão nova: o Ollama só local.** Você decidiu usar o Ollama só dentro do servidor. O ajuste faz **uma coisa só**: o Ollama passa a atender só dentro do servidor, na mesma porta de hoje. Ninguém de fora do servidor alcança o Ollama. O ajuste não limita a velocidade e não muda o modelo.
   - **O que pode parar:** programa dentro de contêiner que usa o Ollama deixa de alcançá-lo. A exceção é contêiner que usa a rede do próprio servidor. Se alguma automação sua em contêiner usa o Ollama, ela para de conseguir.
   - O Ollama reinicia uma vez: fica alguns segundos fora do ar.
   - **Antes de mudar**, a IA lhe mostra o que mudaria, onde o Ollama atende hoje, os contêineres que citam o Ollama e quem o usou nos últimos 7 dias, com nomes. O registro do Ollama nem sempre mostra quem usa: só você sabe quais automações dependem dele. Você decide diante dessa lista (pergunta U6). Sem o seu sim, nada muda.
   - Se aparecer alguém **de fora do servidor** usando o seu Ollama, a IA lhe avisa com destaque. Isso é grave por si só.
   - Depois do ajuste, a IA confere os sites, e você testa as automações que usam IA.
   - **Para voltar atrás**, há um comando só. A IA roda se você pedir, e o Ollama volta a atender como antes.
3. **O que NÃO muda.** O Guardião continua no modo **observar**: só avisa, não bloqueia nada, não mata programa, não mexe em arquivo. O firewall não é tocado. Os sites e os contêineres não são mexidos.
4. **O que é pedido a você.**
   - Responder seis perguntas (seção 3).
   - **Estar disponível no fim da atualização**, para aprovar a nova linha de base em minutos (item 6 abaixo). Combine a hora com a IA executora.
   - Decidir se quer as **iscas de chave de IA** (arquivos falsos que avisam quando alguém os abre).
   - Se quiser usar o painel: **definir a senha do painel, digitando você mesmo**, num terminal seu. A IA não escolhe, não vê e não guarda essa senha. Isso pode ficar para outro dia.
   - Avisar a IA executora se **algum site, sistema ou automação** mudar de comportamento.
5. **Alertas novos no Telegram.** Depois da atualização podem chegar alertas do grupo **"Ataques com IA"** (códigos DIA). São retratos do que já existe no servidor hoje (por exemplo, um serviço aberto para a internet), não um ataque acontecendo agora. Leia com calma e mostre a quem desenvolveu o Guardião. Com o Ollama só local, o alerta **"Serviço de IA ou de automação escutando fora do próprio servidor"** deixa de sair para o Ollama.
6. **Alertas causados pela própria atualização (o ponto mais importante).** Toda mudança no servidor faz o Guardião avisar que algo aprovado mudou. Durante a atualização, estes alertas são **esperados**:
   - **"Código, config ou unidade do guardião alterados"** (crítico; o programa trocado);
   - **"Conta de usuário nova"** (a conta `guardiao-painel`);
   - **"Arquivo crítico alterado"** (`/etc/passwd`, `/etc/shadow`, `/etc/group` e `/etc/gshadow`, por causa da conta nova);
   - **"Unidade do systemd nova ou alterada"** (os serviços do painel);
   - **"O Ollama ou o modelo aprovado foi trocado"** (o ajuste do Ollama só local);
   - se você aceitar as iscas: **"Um arquivo-isca foi lido"** (crítico). A IA lê uma isca uma vez, de propósito, para testar. É o teste.

   O alerta crítico do programa se **repete a cada 15 minutos**. Por isso a IA faz **todas** as mudanças primeiro e, **no fim**, lhe mostra as diferenças para você aprovar a linha de base nova (pergunta U5). Depois da aprovação, esses alertas param. Qualquer mudança feita depois da aprovação faz o alerta voltar e pede nova aprovação. Se você só puder aprovar mais tarde, os alertas continuam a cada 15 minutos até lá.

   Pode chegar ainda **"Muitos alertas graves de tipos diferentes em pouco tempo"**, com a sugestão de isolar o servidor. Durante a atualização **NÃO isole**, mesmo que um alerta sugira.
7. No fim, a IA lhe devolve um arquivo de resultado e um relatório. Envie os dois a quem desenvolveu o Guardião.
8. Nunca cole senha, token nem chave em conversa nenhuma, nem com a IA executora.

## 1. Contexto para quem executa

**De qual versão para qual.** Hoje o servidor tem o Guardião **1.0.0** em modo observar, instalado por você com `bash instalacao/instalar.sh --sem-kit < /dev/null` (todas as perguntas respondidas "não"). Este roteiro leva o servidor para a **1.2.0**, ainda em modo observar.

**Decisões do dono que continuam valendo:** modo observar o tempo todo; **sem** o ensaio do firewall; **nada** no firewall.

**Decisão nova do dono: o Ollama só local.** O Ollama passa a atender só em `127.0.0.1`. Programa dentro de contêiner não alcança o `127.0.0.1` do servidor: automação em contêiner que usa o Ollama hoje deixa de alcançá-lo. O dono já sabe disso. O ajuste só muda o endereço (`OLLAMA_HOST`), na mesma porta de hoje: não limita velocidade nem muda modelo. Combinado com ele: (1) antes de mudar, você mostra a ele o que mudaria, onde o Ollama escuta e quem o usa, com nomes; (2) a mudança só acontece com o sim dele diante dessa lista (U6); (3) confere-se depois; (4) há um comando único para desfazer. Tudo isso é a Fase 3, com o `teste-vps/8c-ollama-local.sh`. O instalador **nunca** aplica o ajuste do Ollama.

**A ordem das fases importa.** Toda mudança no servidor (programa novo, ajuste do Ollama, config com iscas ou exceções) faz o Guardião alertar que algo aprovado mudou. O alerta crítico do próprio programa se repete a cada 15 minutos até a linha de base nova ser aprovada. Por isso: primeiro **todas** as mudanças (Fases 1 a 4), depois **uma** aprovação da linha de base (Fase 5), no fim.

**O que mudou da 1.0 para a 1.2:**

| Novidade | Em poucas palavras |
|---|---|
| Painel no navegador | Uma tela do Guardião que só escuta dentro do servidor (`127.0.0.1`, porta `8787`). Roda com uma conta própria, sem poderes. O que afrouxa a proteção só vale com confirmação pelo Telegram ou pelo terminal. Guia: `docs/painel-acesso.md` |
| 12 detectores novos (DIA-01 a DIA-12) | Alertas do grupo "Ataques com IA": serviço de IA aberto, programa estranho usando o Ollama, modelo trocado, agente de IA sem confirmação, chave de API exposta, varreduras e outros. Explicação: `docs/operacao.md` seção 9 |
| 6 verificações novas no checklist (IA-01 a IA-06) | O checklist passa de 100 para 106 itens |
| Comando `iscas-ia` | Cria arquivos falsos com chaves de IA falsas, vigiados pelo auditd |
| Conserto no instalador | O IP da sessão SSH só vira "administrador" com um "sim" explícito. Neste servidor isso nem entra em jogo: o config já existe e o instalador não gera outro |

**O que o `teste-vps/8-atualizar.sh` muda no servidor** (conferido no script e no instalador):

- guarda antes uma cópia de segurança em `/root/guardiao-teste/copia-antes-da-atualizacao` (seção 5);
- roda o instalador do pacote novo com `--sem-kit --com-painel` (ou só `--sem-kit`, com `--sem-painel`), com todas as outras respostas "não" (`< /dev/null`);
- troca o programa em `/opt/guardiao/guardiao`, copia `/opt/guardiao/config.exemplo.json` e passa a copiar também a pasta `/opt/guardiao/instalacao` (precisa dela para o passo `--regras` das iscas);
- reinstala as quatro unidades `guardiao.service`, `guardiao-falha.service`, `guardiao-noturno.service` e `guardiao-noturno.timer` em `/etc/systemd/system/` e refaz o arquivo de pastas de upload (`guardiao.service.d/uploads.conf`), se o config tiver pastas de upload;
- **com o painel:** cria a conta do sistema `guardiao-painel` (sem senha, sem login, sem pasta pessoal), a pasta `/var/lib/guardiao-painel`, a unidade de montagem de `/run/guardiao-painel` (24 MB), `guardiao-painel-pastas.service`, `guardiao-painel.service`, o ajuste `/etc/systemd/system/guardiao.service.d/painel.conf`, e liga `painel.ligado` no config (o resto do config fica como está);
- se o auditd **já** estiver instalado: regrava `/etc/audit/rules.d/guardiao.rules` e recarrega as regras do auditd (como na 1.0);
- regrava o atalho `/usr/local/sbin/guardiao`;
- reinicia `guardiao.service` e liga `guardiao-noturno.timer`.

**O que ele nunca toca:** firewall (ufw, nftables, iptables); o Ollama (a pergunta do ajuste recebe "não"; o ajuste é feito só pelo `8c-ollama-local.sh`, na Fase 3, com o sim do dono); a conta de túnel `painel-tunel` e o SSH (a pergunta do túnel recebe "não"); pacotes do sistema (`--sem-kit`); os segredos em `/etc/guardiao/segredos/`; os dados em `/var/lib/guardiao` (o instalador não apaga nem troca os dados; só confirma as permissões das pastas); o resto do config; o modo (ele **se recusa** a rodar se o modo não for observar); sites, contêineres, nginx, banco de dados.

Ele compara antes e depois: firewall, config (só os nomes das chaves que mudaram, nunca os valores), portas que escutam, contêineres, unidades, versão, modo e as diferenças da linha de base.

**A linha de base depois da atualização.** A linha de base aprovada na 1.0 guarda o resumo do próprio programa (`/opt/guardiao`), do config e das unidades. Depois da troca, o Guardião manda o alerta crítico "Código, config ou unidade do guardião alterados", que se repete a cada 15 minutos até uma linha de base nova ser aprovada. Com o painel vêm também "Arquivo crítico alterado", "Conta de usuário nova" e "Unidade do systemd nova ou alterada". Pode vir "Muitos alertas graves de tipos diferentes em pouco tempo", com a sugestão de isolar: **não isole**. Depois da Fase 3 vem também "O Ollama ou o modelo aprovado foi trocado". Tudo isso é causado pela própria atualização. A Fase 5 mostra como conferir e aprovar a linha de base nova, uma vez, no fim, com o sim do dono.

O seu papel é o mesmo da 1.0: **executar exatamente o que está aqui, guardar as saídas e relatar**. Escreva o relatório em português do Brasil.

## 2. Regras de segurança (valem o tempo todo)

1. **Modo observar do começo ao fim.** Nunca rode `guardiao modo proteger`, `guardiao isolar` nem `guardiao parar`.
2. **Nunca rode o instalador com `--sim`.** Só pelo `teste-vps/8-atualizar.sh`, que já passa as opções certas.
3. **Nunca responda "sim" ao ajuste do Ollama no instalador.** Nem em nenhuma outra pergunta do instalador. O Ollama só muda pelo `teste-vps/8c-ollama-local.sh --confirmar`, na Fase 3, e só com o sim do dono em U6. Não edite outro arquivo de ajuste do Ollama.
4. **Nunca faça o ensaio do firewall** (`teste-vps/6-ensaio.sh` ou `guardiao ensaio`). **Nunca mexa no firewall** (ufw, nftables, iptables, firewall do provedor).
5. **Não instale pacote** do sistema sem a resposta "sim" do dono (U3).
6. **Senha do painel: só o dono digita.** Você não escolhe, não vê, não registra. Ela não vai em argumento de comando, arquivo, conversa nem relatório.
7. **Segredos.** Token, chave e senha nunca vão para conversa, relatório nem pacote. Nunca leia nem copie `/etc/guardiao/segredos/`.
8. **Ao primeiro resultado fora do esperado: PARE.** Não improvise conserto. Guarde as saídas (elas já ficam em `/root/guardiao-teste/saidas/`), anote o texto exato e relate.
9. **Os achados do Guardião são informação para o dono.** Porta exposta, chave em arquivo, programa usando o Ollama, agente de IA sem confirmação: você **não conserta nada disso** por conta própria. Só copia para o relatório.
10. **Duas sessões SSH**, como na 1.0: mantenha uma segunda sessão aberta e parada.
11. **Terminal de root.** Entre com `sudo -i` e rode tudo a partir da pasta do pacote novo, salvo indicação.
12. **Linha de base: só com o sim do dono, uma vez, no fim.** Aprove só na Fase 5, depois de todas as mudanças, e só se U5 = sim e as diferenças forem as esperadas. Qualquer diferença fora da lista vai para o dono antes.
13. **Não isole o servidor** por causa dos alertas da atualização, nem se aparecer a sugestão de isolar.

## 3. Perguntas ao dono (anote as respostas no relatório)

Na ordem em que são usadas. U1 a U5 são confirmadas na Fase 0. U6 só é feita na Fase 3, diante da lista de quem usa o Ollama.

| # | Pergunta | Por que importa |
|---|---|---|
| U1 | Instalo o painel no navegador agora? (O dono pediu o painel: o padrão é **sim**.) | Se não, a Fase 1 usa `--sem-painel` e a Fase 6 é pulada |
| U6 | (Na Fase 3, depois de mostrar o bloco "O que mudaria", a lista de contêineres e a tabela dos últimos 7 dias.) "Estes programas vão deixar de alcançar o Ollama: LISTA. O Ollama reinicia e fica alguns segundos fora do ar. Confirma deixar o Ollama só local agora?" | Sem o sim, o Ollama não muda e a Fase 3 termina sem aplicar |
| U3 | Crio as iscas de chave de IA? Elas precisam do auditd. Se ele não estiver instalado, é preciso instalar um pacote do sistema (`auditd`). Posso? | Sem "sim", a Fase 4 é pulada e a verificação IA-06 continua falhando |
| U4 | Existe programa de backup ou de varredura (antivírus, cópia de segurança) que lê `/root` ou `/var/backups`? Qual? | Esse programa abriria as iscas e daria alarme falso. Ele entra nas exceções antes |
| U5 | Autoriza aprovar a nova linha de base no fim, depois de todas as mudanças, se as diferenças forem só as esperadas? | Sem a aprovação, o alerta crítico "Código, config ou unidade do guardião alterados" chega a cada 15 minutos. Por isso a atualização deve ser feita com o dono disponível: combine a hora antes |
| U2 | Você quer abrir o painel do seu computador agora? (Precisa definir a senha e abrir o túnel SSH, com você presente, uns 15 minutos.) | Sem isso a Fase 6 fica para outro dia |

## 4. As fases

Tempo total de trabalho: cerca de 2 horas e meia, mais 24 horas de espera na Fase 7. **Ordem obrigatória:** primeiro todas as mudanças (Fases 1 a 4), depois uma aprovação da linha de base (Fase 5).

| Fase | O que é |
|---|---|
| 0 | Preparar (não muda o servidor) |
| 1 | Atualizar com o `8-atualizar.sh` |
| 2 | Conferir com o `3-conferir.sh` e o `8b-conferir-atualizacao.sh` |
| 3 | Ollama só local, com o `8c-ollama-local.sh` e o sim do dono (U6) |
| 4 | Iscas de chave de IA (opcional, U3) |
| 5 | Nova linha de base, uma vez, depois de tudo (U5) |
| 6 | Painel com o dono: senha e túnel (U2; pode ficar para outro dia) |
| 7 | Um dia observando e pacote |

### Fase 0: fechar o teste da 1.0 e preparar (15 min; não muda o servidor)

1. Confirme U1 a U5 com o dono (U6 vem na Fase 3, com a lista na mão). Combine a hora da Fase 1 com ele disponível do começo ao fim (a Fase 3 e a Fase 5 precisam do sim dele). Avise-o **antes** de atualizar que, sem a aprovação da linha de base nova, o alerta crítico do programa alterado chega a cada 15 minutos.

   Anote também a escuta do Ollama, para saber o que esperar do alerta "Serviço de IA ou de automação escutando fora do próprio servidor":

```
ss -ltn | grep ':11434' | sudo tee /root/guardiao-teste/saidas/U0-ollama-escuta.txt
```

   Se a linha mostra `127.0.0.1:11434`, o Ollama só escuta dentro do servidor e o alerta não deve vir. Se mostra `0.0.0.0:11434`, `*:11434`, `[::]:11434` ou outro endereço, o alerta deve vir (até a Fase 3). Linha vazia: nada escuta nessa porta.
2. **Feche o teste da 1.0.** Se o pacote final do teste de 24 horas da 1.0 (`resultado-guardiao-....tar.gz`) **ainda não foi gerado e entregue**, gere agora, com o script do pacote **antigo**:

```
cd /root/guardiao-pacote/guardiao-servidor
sudo bash teste-vps/9-empacotar.sh
```

Copie o arquivo e a soma SHA-256 que ele mostra para fora do servidor e guarde. A atualização não apaga `/root/guardiao-teste`, mas o retrato "só 1.0" tem de existir antes. Se ele já foi entregue, siga.

3. **Pacote novo numa pasta nova.** Nunca extraia por cima do pacote antigo. Antes de tudo, abra a seção 8 deste roteiro. **Se a seção 8 ainda mostra marcadores com @@, esta não é a cópia de entrega: PARE e peça ao dono o arquivo ROTEIRO-ATUALIZACAO-1.2.md que veio junto com o pacote.** Copie o pacote novo para `/root/` pelo mesmo meio que usou na 1.0 e confira a integridade (troque `NOME-DO-PACOTE` pelo nome do arquivo da seção 8):

```
cd /root
sha256sum NOME-DO-PACOTE
```

**Esperado:** a soma igual à coluna SHA-256 da seção 8. **Se for diferente: PARE.**

4. Extraia e entre na pasta:

```
mkdir -p /root/guardiao-pacote-1.2
tar -xzf /root/NOME-DO-PACOTE -C /root/guardiao-pacote-1.2
cd /root/guardiao-pacote-1.2/guardiao-servidor
ls teste-vps
```

**Esperado:** entre outros, `3-conferir.sh`, `8-atualizar.sh`, `8b-conferir-atualizacao.sh` e `9-empacotar.sh`.

5. **Testes automáticos do pacote novo**, com prioridade baixa (1 a 5 minutos):

```
cd /root/guardiao-pacote-1.2/guardiao-servidor
PYTHONDONTWRITEBYTECODE=1 nice -n 19 python3 -B -m unittest discover -s tests -t . 2>&1 | tail -n 5 | sudo tee /root/guardiao-teste/saidas/U0-testes.txt
```

Os testes rodam em pastas temporárias e só leem o servidor: não mudam nada nele.

**Esperado:** a linha `Ran N tests in ...s`, com N igual ao "Total de testes" da seção 8, e a última linha `OK` (pode vir `OK (skipped=K)`). Alguns testes se pulam conforme o servidor, então o total pode ser um pouco menor. Mas **nunca** pode haver `FAILED` nem `ERROR`.

**Se aparecer** `FAILED` ou `ERROR`: PARE. Não atualize. Mande o arquivo `U0-testes.txt` e espere orientação.

### Fase 1: atualizar (10 min; MUDA o servidor)

Antes, confira os sites do dono **do mesmo jeito que foi feito na 1.0**: você já tem a lista e os códigos HTTP iniciais. Anote o código e o tempo de cada um agora:

```
curl -sS -o /dev/null -m 15 -w '%{http_code} %{time_total}s\n' https://ENDERECO-DO-SITE/
```

Depois, de dentro da pasta do pacote novo:

```
cd /root/guardiao-pacote-1.2/guardiao-servidor
sudo bash teste-vps/8-atualizar.sh
```

Se U1 = não: `sudo bash teste-vps/8-atualizar.sh --sem-painel`.

Não use `--de-novo` sem orientação. Se o script disser `Já está na versão 1.2.0. Nada a fazer.`, a atualização já foi feita e terminou antes: não repita, siga para a Fase 2.

**Se a conexão cair no meio.** O script aguenta a queda da conexão e segue até o fim sozinho. **NÃO rode de novo na hora.** Reconecte e espere o arquivo `/root/guardiao-teste/saidas/atualizacao/EM-ANDAMENTO` sumir (até 5 minutos):

```
ls /root/guardiao-teste/saidas/atualizacao/EM-ANDAMENTO
cat /root/guardiao-teste/saidas/atualizacao/RESULTADO.txt
```

Quando o primeiro comando disser que o arquivo não existe, leia o `RESULTADO.txt` e siga como se tivesse visto o bloco Resultado na tela.

Se o marcador não sumir em 5 minutos, **antes de rodar de novo** confira que a primeira rodada acabou mesmo:

```
pgrep -af 8-atualizar.sh
```

Se vier alguma linha, a primeira rodada ainda está rodando: **espere** e confira de novo a cada 5 minutos. Nunca rode duas ao mesmo tempo. O script também se recusa: se outra rodada estiver viva, ele mostra `ERRO: outra rodada do 8-atualizar.sh ainda está rodando. Espere ela terminar.` e não muda nada. Só com o `pgrep` vazio e o marcador ainda lá, rode `sudo bash teste-vps/8-atualizar.sh` de novo (ele continua de onde parou e mostra `A rodada anterior não terminou. Rodando o instalador de novo.`) e relate a queda.

O que ele mostra, na ordem: `== Conferências ==`, a linha `Versão instalada: 1.0.0. Versão do pacote: 1.2.0. Modo: observar.`, `== Cópia de segurança ==` com `evidencias/ e quarentena/ ficam fora da cópia: o instalador não toca nelas.` e `Cópia gravada em /root/guardiao-teste/copia-antes-da-atualizacao`, `== Retrato antes ==`, `== Rodando o instalador: --sem-kit --com-painel (todas as outras respostas: não) ==`, a linha `A saída do instalador vai para /root/guardiao-teste/saidas/atualizacao/instalador.txt e aparece aqui quando ele terminar.` (a saída inteira do instalador vem depois dela), `Esperando o serviço subir e o painel escutar em 127.0.0.1:8787 (até 120 segundos)...` (sem painel: `Esperando o serviço subir (até 120 segundos)...`), `== Retrato depois ==` e, por último, `== Resultado ==`.

No instalador, confira que aparecem `Instalar o painel no navegador? [s/N] s (--com-painel)`, `Conta de túnel não criada. O guia docs/painel-acesso.md mostra outros caminhos.`, `Ajuste do Ollama não aplicado.` (se o Ollama está instalado) e `Kit não instalado (--sem-kit).`.

**Esperado no bloco Resultado** (gravado também em `/root/guardiao-teste/saidas/atualizacao/RESULTADO.txt`), com painel:

```
Versão: 1.0.0 -> 1.2.0
Modo: observar (igual)
Firewall: igual antes e depois da atualização
Serviço guardiao: active
Painel: active, só em 127.0.0.1:8787, responde 200
Config: só o painel mudou
Escutas: só a do painel é nova
Contêineres: 16 antes, 16 depois, mesmos nomes
Linha de base: N diferenças novas depois da atualização (veja /root/guardiao-teste/saidas/atualizacao/base-novidades.txt)
Código do instalador: 0
Avisos do instalador: nenhum
Cópia de antes em: /root/guardiao-teste/copia-antes-da-atualizacao
Saídas em: /root/guardiao-teste/saidas/atualizacao
```

Com `--sem-painel`: `Painel: não instalado (--sem-painel)`, `Config: igual` e `Escutas: iguais`. O número de contêineres é o do servidor (o que importa é antes igual a depois e `mesmos nomes`). Na linha `Linha de base`, N é um número qualquer: as diferenças são conferidas na Fase 5. O script termina com código 0 quando tudo saiu certo e 1 quando algo não saiu.

**Se aparecer diferente:**

| Se aparecer | Faça |
|---|---|
| `ERRO: outra rodada do 8-atualizar.sh ainda está rodando. Espere ela terminar.` | Nada foi mudado por esta rodada. Não rode de novo. Espere até `pgrep -af 8-atualizar.sh` vir vazio e leia o `RESULTADO.txt` (veja "Se a conexão cair no meio") |
| `ERRO: o Guardião não está instalado: use o 2-instalar-observar.sh` | PARE. Nada foi mudado. Não instale do zero: relate |
| `ERRO: não consegui ler o modo do Guardião (o comando 'guardiao status' não respondeu). Nada foi mudado.` | PARE. O Guardião pode estar parado. Rode `sudo systemctl status guardiao --no-pager` e `sudo guardiao status`, anote as duas saídas e relate. Não religue nada |
| `ERRO: este roteiro só atualiza em modo observar; o modo agora é ...` | PARE. Nada foi mudado. Relate: alguém mudou o modo |
| `ERRO: o config atual não passa na conferência da versão nova (...). Nada foi mudado.` | PARE. Copie a linha inteira (ela traz só nomes de chave). Não mexa no config. Relate |
| `ERRO: a porta 8787 já está em uso por outro programa (...). O painel não cabe nela. Rode de novo com --sem-painel e relate.` | Nada foi mudado. Mostre ao dono e, com o sim dele, rode `sudo bash teste-vps/8-atualizar.sh --sem-painel`. Pule a Fase 6. Relate o nome do programa |
| `ERRO: pouco espaço livre em /opt: há ... MB, precisa de 300 MB. Nada foi mudado.` ou `ERRO: pouco espaço livre para a cópia em /root/guardiao-teste: há ... MB, precisa de mais de ... MB. Nada foi mudado.` | PARE. Relate a linha. Não apague nada para abrir espaço |
| `ERRO: não consegui copiar ... Apaguei o arquivo pela metade. Nada foi mudado no Guardião.` | PARE. Relate a linha. Não apague nada |
| Qualquer outra linha `ERRO:` | PARE. Até o bloco Resultado, uma linha `ERRO:` quer dizer que o instalador não rodou. Relate a linha |
| `A rodada anterior não terminou. Rodando o instalador de novo.` | Normal só se você rodou de novo depois de uma queda (veja "Se a conexão cair no meio"). Siga e relate a queda. Se você não sabia de rodada anterior, relate também |
| `AVISO: já existe uma cópia em /root/guardiao-teste/copia-antes-da-atualizacao (versão 1.0.0). Mantida como está: vale a primeira.` | É o certo numa segunda rodada. Siga, e diga no relatório por que rodou de novo. Se a versão entre parênteses não é `1.0.0`, relate |
| `Saídas da rodada anterior movidas para ...` | Normal numa segunda rodada. As saídas da primeira ficam guardadas. Anote |
| `Firewall: DIFERENTE antes e depois (veja .../firewall.diff)` | Abra o arquivo. Se a diferença é só em tabelas de outro programa que bane IP sozinho (fail2ban, CrowdSec) ou só em cadeias do Docker (veja "Perguntas comuns"), anote e siga. Qualquer outra: **pare o Guardião e o painel (seção 5)**, não desfaça nada, relate |
| `Modo: MUDOU de observar para ...` | **Seção 5** já. Relate |
| `Serviço guardiao:` diferente de `active` | Não conserte. Rode a Fase 2 (ela guarda o motivo) e relate |
| `Painel: ATENÇÃO, o serviço está ...` | Não conserte. Guarde `sudo journalctl -u guardiao-painel -n 50 --no-pager`, desligue só o painel (seção 5) e relate. Pule a Fase 6 |
| `Painel: ATENÇÃO, não achei escuta na porta 8787` ou `Painel: ATENÇÃO, respondeu ... em vez de 200` | Anote, pule a Fase 6, siga a Fase 2 e relate |
| `Painel: ATENÇÃO, escuta fora de 127.0.0.1 (...)` | **Desligue o painel já** (seção 5): ele não pode escutar fora do servidor. Relate |
| `Config: MUDOU fora do painel (veja .../config-mudancas.txt)` | O arquivo traz só os nomes das chaves. Anote e relate. Não mexa no config |
| `Config: ATENÇÃO, o painel não foi ligado no config (veja instalador.txt)` | O painel não vai mostrar nada. Leia as linhas `AVISO:` de `instalador.txt`. Não mexa no config. Pule a Fase 6, siga a Fase 2 e relate |
| `Linha de base: não consegui comparar (veja .../depois-base.txt)` | Anote. Siga as fases; na Fase 5 use o U-11 do conferidor. Relate |
| `Linha de base: N diferenças novas depois da atualização (...)` | Esperado. As diferenças são conferidas na Fase 5 |
| `Avisos do instalador: ATENÇÃO, N (veja .../instalador.txt)` | Leia as linhas `AVISO:` de `instalador.txt` e copie cada uma no relatório. Não conserte. Siga a Fase 2 e relate |
| `Escutas: ATENÇÃO, mudaram (...)` | Veja `escutas-novas.txt` e `escutas-sumiram.txt`. Se sumiu a escuta de um site ou contêiner, confira os sites agora. Anote e relate |
| `Contêineres: ATENÇÃO, ...` | Confira os sites e `sudo docker ps` agora. Anote e relate. Não reinicie contêiner |
| `Código do instalador:` diferente de `0` | Leia `/root/guardiao-teste/saidas/atualizacao/instalador.txt` (linhas `ERRO:` e `AVISO:`). Anote, siga a Fase 2 e relate |
| `Versão: 1.0.0 -> ...` sem `1.2.0` | PARE e relate |

**Logo depois, confira os sites** com o mesmo `curl`, um por um, e compare com o estado inicial de cada site (o da 1.0 e o de agora há pouco). Um site que respondia e passou a falhar, ou ficou muito mais lento: **seção 5** e relate. Pergunte ao dono se alguma automação dele parou.

### Fase 2: conferir (15 min; só leitura)

```
sudo bash teste-vps/3-conferir.sh
sudo bash teste-vps/8b-conferir-atualizacao.sh
```

O `3-conferir.sh` é o mesmo da 1.0 e grava numa pasta nova `saidas/conferir-AAAAMMDD-HHMMSS/`. O `8b-conferir-atualizacao.sh` grava em `saidas/atualizacao-conferir-AAAAMMDD-HHMMSS/` um arquivo por item (`U-01.txt` a `U-14.txt`) e imprime `RESUMO DA CONFERÊNCIA DA ATUALIZAÇÃO`. Os dois podem rodar quantas vezes quiser.

**Esperado no `3-conferir.sh`:** no `guardiao status` (`C-04.txt`) a primeira linha `Modo: observar`; no diagnóstico (`C-05.txt`) `Config: válido` e `Laço do vigia: rodando`; no checklist em texto (`C-12a.txt`) a primeira linha começa com `Checklist: 106 itens.` (na 1.0 eram 100). Código de saída 1 no checklist é normal.

**Esperado no `8b-conferir-atualizacao.sh`:**

| Item | Esperado |
|---|---|
| U-01 | `versão: 1.2.0` |
| U-02 | `guardiao.service: active, enabled`, `guardiao-painel.service: active, enabled` (sem painel: `guardiao-painel.service: não instalado`), `guardiao-noturno.timer: active, enabled` |
| U-03 | `porta 8787: 127.0.0.1:8787` (sem painel: `painel não instalado`) |
| U-04 | `N linha(s)`: a pasta de troca do painel (sem painel: `painel não instalado`) |
| U-05 | `simulação gravada`: é o `guardiao iscas-ia` sem `--confirmar`, que não muda nada |
| U-06 | as seis verificações IA (veja abaixo) |
| U-07 | quantas linhas de eventos DIA |
| U-08 | `nenhum erro nos tipos novos` |
| U-09 | `registro gravado` |
| U-10 | `existe` |
| U-11 | `N linha(s) de diferença`: as diferenças da linha de base (veja a Fase 5). Depois da aprovação, o esperado é `nada mudou` (e em `U-11.txt`, `Nada mudou desde a linha de base aprovada.`) |
| U-12 | antes da aprovação: `N linha(s) com alertas esperados (veja U-12.txt)`, com DIN-05, DAR-01, DCO-01 e DPE-02 (os alertas causados pela própria atualização). Pode vir `nenhum` se o primeiro ciclo ainda não rodou |
| U-13 | onde o Ollama escuta, por exemplo `0.0.0.0:11434 (aberto)`, `... (rede interna)` ou `127.0.0.1:11434 (só local)`. Pode vir `não achei escuta na porta 11434`. Depois da Fase 3 aplicada: `(só local)` |
| U-14 | antes da Fase 3: `sem ajuste só local`. Depois da Fase 3 aplicada: `ajuste só local gravado` (o arquivo `zz-guardiao-local.conf`) |

Se U-08 mostrar `VEJA U-08.txt`: uma coleta nova deu erro neste servidor. É resultado importante, não motivo para parar: anote o arquivo.

Se U-02 mostrar `não instalado` para `guardiao.service` ou `guardiao-noturno.timer`: PARE e relate, com o arquivo `U-02.txt`. Para `guardiao-painel.service`, `não instalado` só é normal com `--sem-painel`; com painel, anote e relate. Se U-06 mostrar `não consegui ler as verificações IA (veja U-06.txt)`: abra `U-06.txt`, copie o que ele traz no relatório e siga (o `C-12a.txt` do `3-conferir.sh` também traz as verificações IA). Qualquer item com `(código` diferente de `0)`: abra o `U-XX.txt` dele, anote e relate.

**As seis verificações IA (U-06), o resultado provável NESTE servidor:**

| Código | O que confere | Provável aqui | O que quer dizer |
|---|---|---|---|
| IA-01 | Nenhum serviço de IA ou de automação escuta em endereço público | pode falhar | Há serviço de IA ou de automação (Ollama, n8n e parecidos, inclusive em contêiner com porta publicada) aberto para a internet |
| IA-02 | Só programas conhecidos usam a IA local | pode falhar | Os programas do dono que usam o Ollama não estão na lista `ia.clientes_aceitos` (que começa vazia) |
| IA-03 | Nenhuma chave de API de IA exposta | pode falhar | Pode apontar arquivos reais com chave de IA dentro de site ou legíveis por outras contas |
| IA-04 | Nenhum agente de IA configurado para pular as confirmações | em geral passa | Se falhar, há agente de IA configurado sem confirmações |
| IA-05 | Arquivos de agentes sem texto invisível, comando de rede nem endereço trocado | pode falhar | Pode apontar arquivos reais de agente (`CLAUDE.md`, `AGENTS.md`, `.mcp.json` e parecidos) |
| IA-06 | Há pelo menos uma isca de chave de IA vigiada | **falha** até a Fase 4 | As iscas ainda não existem |

**Falha aqui é ACHADO para o dono, não defeito do programa.** Copie a linha inteira de cada um para o relatório. Você não corrige nada (regra 9). O veredito `erro` (não conseguiu verificar) numa IA só é aceitável com o motivo anotado (o motivo aparece em `C-12a.txt`, na parte `Não consegui verificar:`).

**Eventos DIA prováveis nos primeiros ciclos** (U-07, e `sudo guardiao eventos -n 50`):

- **DIA-01** ("Serviço de IA ou de automação escutando fora do próprio servidor"; veja a Fase 3), **DIA-02** (programa fora da lista usando o Ollama), **DIA-05** (arquivo de agente suspeito), **DIA-06** (chave de API exposta): retratos do que já existe;
- **DIA-07** (IP sondando serviços de IA ou `.env`), **DIA-08** (robôs de IA pesando nos sites), **DIA-09** (tentativas de senha espalhadas): vêm do tráfego normal da internet contra os sites;
- **DIA-03** (modelo novo no Ollama) **não** deve sair: ele compara com a linha de base, e o modelo do Ollama não muda com a atualização.

Em modo observar **nenhum deles age**: no máximo aparece `faria` no diário (`sudo guardiao acoes -n 20`). Anote cada evento com data e gravidade.

Os alertas DIN-05, DAR-01, DCO-01 e DPE-02 (U-12) são causados pela própria atualização. A Fase 5 trata deles, no fim. **Não aprove a linha de base agora.**

**Limitação conhecida, para anotar no relatório:** programa **dentro de contêiner** que usa o Ollama não aparece em "quem usa a IA local" (nem no DIA-02, nem na IA-02, nem no painel). O Guardião só vê as conexões do próprio sistema. Por isso a Fase 3 usa o `8c-ollama-local.sh`, que lista os contêineres que citam o Ollama e o registro do próprio Ollama.

### Fase 3: Ollama só local (20 min; com o dono presente; MUDA o servidor só com o sim dele em U6)

O dono decidiu deixar o Ollama atendendo só dentro do servidor (`127.0.0.1`). O `teste-vps/8c-ollama-local.sh` grava `/etc/systemd/system/ollama.service.d/zz-guardiao-local.conf` e reinicia o Ollama (alguns segundos fora do ar). Esse arquivo só tem `OLLAMA_HOST=127.0.0.1:PORTA`, com a porta em que o Ollama atende hoje (a do config do Guardião; 11434 se não der para ler). Não limita velocidade nem muda modelo. O nome começa com `zz-` para vir por último na pasta: no systemd, para a mesma variável, vale o último arquivo. Ele não toca no firewall nem em contêiner, e não grava o ajuste completo do instalador (`guardiao.conf`).

O `8-atualizar.sh` **nunca** aplica o ajuste do Ollama (a pergunta do instalador recebe "não"). O ajuste só local só é feito aqui, com o sim do dono.

1. **Veja a situação** (sem `--confirmar`: não muda nada):

```
cd /root/guardiao-pacote-1.2/guardiao-servidor
sudo bash teste-vps/8c-ollama-local.sh
```

   Ele grava tudo em `/root/guardiao-teste/saidas/ollama-local-AAAAMMDD-HHMMSS/`. **Esperado:** o bloco `== Situação ==`, assim:

```
Serviço ollama.service: existe
Ollama escuta em: 0.0.0.0:11434 (aberto)
Ajustes já existentes: nenhum
Contêineres que citam o Ollama: N (veja .../conteineres.txt)
Quem usou nos últimos 7 dias: o próprio servidor: sim; contêineres: N; rede interna: N; DE FORA DO SERVIDOR: N (veja .../quem-usou.txt)
```

   Na segunda linha o endereço e a classificação são os do servidor: `(aberto)`, `(rede interna)` ou `(só local)`. Pode vir `Ollama: não achei escuta na porta 11434`. A porta é a do servidor (11434 é a comum). Se já existir o ajuste completo do instalador, vem também a linha `Ajuste completo do instalador: já gravado`: siga normalmente e relate. Se o registro do Ollama não tiver pedidos, vem ainda a linha `o registro do Ollama não tem pedidos nos últimos 7 dias (ou não guarda esse tipo de linha). Isso não prova que ninguém usa o Ollama: confira com o dono.` Depois vem o bloco `== O que mudaria ==`, inteiro assim:

```
- O Ollama só atende dentro do próprio servidor (127.0.0.1:11434). Ninguém de fora alcança.
- Programas dentro de contêiner deixam de alcançar o Ollama (a não ser contêiner que usa a rede do próprio servidor).
- O Ollama reinicia: fica alguns segundos fora do ar.

Nada foi mudado. Para aplicar: sudo bash teste-vps/8c-ollama-local.sh --confirmar
```

   Leia também as duas listas (só nomes e contagens; nunca valores de variável nem o conteúdo dos pedidos):

```
cat /root/guardiao-teste/saidas/ollama-local-*/conteineres.txt
cat /root/guardiao-teste/saidas/ollama-local-*/quem-usou.txt
```

   Se houver mais de uma pasta `ollama-local-*`, use a mais nova. Em `conteineres.txt`, as linhas `CITA:` são contêineres que citam o Ollama (variável, comando, imagem ou porta 11434). As linhas `PODE:` são contêineres que podem alcançar o servidor (`host-gateway` ou `rede do servidor`). Em `quem-usou.txt`, cada linha é uma origem, com o número de pedidos, a data do último e o caminho mais pedido.

2. **Mostre ao dono**, em palavras simples:
   - o bloco `== O que mudaria ==` inteiro (as três linhas);
   - onde o Ollama atende hoje (a linha `Ollama escuta em:`);
   - a lista de contêineres que citam o Ollama: as linhas `CITA:` de `conteineres.txt`, pelo nome;
   - a tabela dos últimos 7 dias, `quem-usou.txt` (o próprio servidor, cada contêiner pelo nome, rede interna). Se ela vier com a frase `o registro do Ollama não tem pedidos nos últimos 7 dias (ou não guarda esse tipo de linha). Isso não prova que ninguém usa o Ollama: confira com o dono.`, diga ao dono que o registro não mostra quem usa o Ollama e que só ele pode dizer quais automações dependem do Ollama;
   - se `Ajustes já existentes:` não for `nenhum`, diga que já há outro ajuste no Ollama (os nomes estão na linha; o `OLLAMA_HOST` de cada um está em `ajustes.txt`). Se um deles vier depois de `zz-guardiao-local.conf` na ordem alfabética e definir `OLLAMA_HOST`, o script não aplica (veja a tabela do passo 5).

   **Se `DE FORA DO SERVIDOR:` vier com número maior que zero: diga isso ao dono com destaque.** Alguém de fora do servidor usou o Ollama dele. Isso é um achado grave por si só, com ou sem a mudança. Mostre as linhas `DE FORA DO SERVIDOR (...)` de `quem-usou.txt` e copie-as no relatório.

3. **Pergunte ao dono (U6):** "Estes programas vão deixar de alcançar o Ollama: LISTA. Confirma deixar o Ollama só local agora?" Troque LISTA pelos nomes dos contêineres das linhas `CITA:` e das origens `contêiner ...` e `rede interna (...)` de `quem-usou.txt`, mais as automações que o dono disser. Se não houver nenhum, diga "nenhum programa de fora do servidor ou de contêiner apareceu". **Sem o sim dele, NÃO aplique:** anote a resposta e siga para a Fase 4 (veja "Se U6 = não" no fim desta fase).

4. **Com o sim do dono, aplique:**

```
sudo bash teste-vps/8c-ollama-local.sh --confirmar
```

   Ele mostra de novo a `== Situação ==`, depois `== Aplicando ==` e `== Resultado ==` (gravado também em `RESULTADO.txt` na pasta `ollama-local-...`). **Esperado no bloco Resultado:**

```
Ollama antes: aberto (0.0.0.0:11434)
Ollama depois: só local (127.0.0.1:11434)
Ollama responde em 127.0.0.1: sim
Ajuste gravado em: /etc/systemd/system/ollama.service.d/zz-guardiao-local.conf
Para desfazer: sudo bash teste-vps/8c-ollama-local.sh --desfazer --confirmar
Saídas em: /root/guardiao-teste/saidas/ollama-local-AAAAMMDD-HHMMSS
```

   Na primeira linha vêm a classificação e o endereço de antes, os do servidor. A porta é a de antes: o ajuste não muda a porta. O script termina com código 0 quando o Ollama ficou só local e responde, e 1 quando não. Se aparecer `O ajuste já estava gravado.`, o arquivo já existia com o mesmo conteúdo: siga e relate.

5. **Se aparecer diferente:**

| Se aparecer | Faça |
|---|---|
| `Serviço ollama.service: NÃO existe` e `O Ollama não roda como serviço do sistema neste servidor (pode estar em contêiner ou instalado de outro jeito). Este script não muda isso. Nada foi mudado: relate.` (código 3) | Nada foi mudado. **Não mexa em contêiner** nem tente outro jeito. Mostre ao dono e relate. Siga para a Fase 4 |
| `ATENÇÃO: o ajuste NOME manda mais que o do Guardião e deixaria o Ollama como está. Nada foi mudado: relate.` (código 1) | Nada foi mudado: o Ollama não reiniciou. **Não edite nem apague** esse outro arquivo. Mostre ao dono o `ajustes.txt` e relate. Siga para a Fase 4 |
| `ERRO: não consegui gravar /etc/systemd/system/ollama.service.d/zz-guardiao-local.conf. Nada foi mudado.` | PARE esta fase. Relate a linha. Siga para a Fase 4 |
| `AVISO: systemctl daemon-reload falhou (código ...).` | Anote. Veja as linhas do bloco Resultado e siga a linha que couber nesta tabela |
| `AVISO: o Ollama não reiniciou (código ...). Veja: sudo systemctl status ollama` | Rode `sudo systemctl status ollama --no-pager`, anote e mostre ao dono. Se ele pedir, desfaça (passo 6). Relate |
| `Ollama depois: ATENÇÃO, não achei escuta na porta 11434 (veja: journalctl -u ollama -n 50)` | O Ollama não voltou a escutar. Rode `sudo journalctl -u ollama -n 50 --no-pager`, anote e mostre ao dono. Com o sim dele, desfaça (passo 6). Relate |
| `Ollama depois: ATENÇÃO, continua escutando em ... Outro ajuste manda mais que o do Guardião (veja .../ajustes.txt). Para voltar ao que era: sudo bash teste-vps/8c-ollama-local.sh --desfazer --confirmar` | Outra configuração do Ollama (por exemplo um `EnvironmentFile`) vence o ajuste do Guardião. **Não edite** esse outro arquivo. Mostre ao dono o `ajustes.txt` e relate. O ajuste do Guardião fica gravado: desfaça só se o dono pedir |
| `Ollama responde em 127.0.0.1: NÃO (código ...)` | O Ollama não respondeu dentro do servidor. Anote e mostre ao dono. Com o sim dele, desfaça (passo 6). Relate |

6. **Confira depois.**
   - Confira os sites do dono com o mesmo `curl` da Fase 1, um por um, e compare.
   - Rode `sudo bash teste-vps/8b-conferir-atualizacao.sh`. **Esperado:** `U-13: 127.0.0.1:11434 (só local) (código 0)` e `U-14: ajuste só local gravado (código 0)`.
   - Peça ao dono que teste agora as automações que usam IA. Anote o que parou (ou "nada").

   **Se algo importante parar e o dono pedir para voltar:**

```
sudo bash teste-vps/8c-ollama-local.sh --desfazer --confirmar
```

   **Esperado:** `== Desfazer ==`, `Ollama agora escuta em: ...` com o endereço de antes, e `Ajuste do Guardião removido.`. Se aparecer `Não há ajuste do Guardião para desfazer.`, não havia o que desfazer. O desfazer apaga só o `zz-guardiao-local.conf`: nunca o `guardiao.conf` nem outro ajuste. Relate que desfez, quando e por quê. Se a Fase 5 já tiver sido feita, desfazer pede nova aprovação (veja a "Atenção" da Fase 5).

7. **O que NÃO fazer nesta fase:**
   - não edite outro arquivo de ajuste do Ollama (nem `override.conf`, nem a unidade);
   - não mexa em contêiner (não reinicie, não recrie, não mude a rede);
   - não abra nem feche porta no firewall;
   - não "conserte" o contêiner que perdeu o acesso ao Ollama. Isso é decisão do dono, depois. Só anote o nome.

**O que muda nos alertas depois da Fase 3 aplicada.** O Guardião compara o Ollama com a linha de base. Como o endereço do Ollama (`enderecos`) e a variável `OLLAMA_HOST` dos ajustes (`variaveis`) mudaram, chega o alerta **"O Ollama ou o modelo aprovado foi trocado"** (DIN-04). **É esperado**: avise o dono. Ele some com a aprovação da linha de base na Fase 5. E o alerta "Serviço de IA ou de automação escutando fora do próprio servidor" (DIA-01) **deixa de sair para o Ollama**, porque o Ollama passa a escutar só dentro do servidor.

**Se U6 = não (o Ollama fica como está).** O alerta "Serviço de IA ou de automação escutando fora do próprio servidor" (DIA-01) pode continuar chegando para o Ollama. Compare com o `U0-ollama-escuta.txt` da Fase 0. É um achado **real**, não defeito: em endereço público a gravidade é crítica para o Ollama; só em rede interna (por exemplo a dos contêineres) é média. Ele volta no máximo a cada 6 horas. Ele não depende da linha de base: aprovar não o faz parar. **Você NÃO muda o Ollama nem o firewall.** Ofereça ao dono:

- **(a)** deixar como está e receber o lembrete;
- **(b)** aceitar de propósito, pondo `"ollama"` (ou o nome do serviço do alerta) em `ia.servicos_publicos_aceitos`. Só com o sim do dono:

```
sudo cp -a /etc/guardiao/config.json /etc/guardiao/config.json.antes-do-ollama
sudo python3 - <<'PY'
import json
caminho = "/etc/guardiao/config.json"
config = json.load(open(caminho, encoding="utf-8"))
for nome in ["ollama"]:
    if nome not in config["ia"]["servicos_publicos_aceitos"]:
        config["ia"]["servicos_publicos_aceitos"].append(nome)
json.dump(config, open(caminho, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
PY
sudo guardiao diagnostico
```

   **Esperado:** `Config: válido`. Então o config novo passa a valer com `sudo systemctl restart guardiao` (como em "Mudei o config, e agora?" do `docs/operacao.md`). Se não for válido: devolva a cópia com `sudo cp -a /etc/guardiao/config.json.antes-do-ollama /etc/guardiao/config.json`, anote e relate. Mudar o config muda o resumo de `/etc/guardiao/config.json`: faça isto **antes** da Fase 5, ou o alerta crítico do config alterado volta até uma nova aprovação.

### Fase 4: iscas de chave de IA (20 min; opcional; MUDA o servidor; só se U3 = sim)

Depois da Fase 3 e **antes** da linha de base nova (Fase 5). Esta fase grava o config e reinicia o Guardião. O config mudado entra na aprovação da Fase 5. Se o dono decidir criar as iscas só depois da Fase 5, refaça a Fase 5 em seguida.

1. **O auditd está instalado?**

```
dpkg -s auditd 2>/dev/null | grep '^Status'; command -v augenrules
```

**Esperado:** `Status: install ok installed` e um caminho para `augenrules`. Se não estiver instalado e o dono autorizou em U3:

```
sudo apt-get update
sudo apt-get install -y auditd
```

Anote no relatório a versão instalada. Se o dono não autorizou, **pule a fase**.

2. **Simulação** (não muda nada):

```
sudo guardiao iscas-ia | sudo tee /root/guardiao-teste/saidas/F4-iscas-simulacao.txt
```

**Esperado:** a primeira linha `Iscas de chave de IA: arquivos falsos que ninguém de bem abre. Se alguém abrir, você é avisado.`, linhas `  criaria:   CAMINHO (modo 0600, dono root)` e, no fim, `Nada foi mudado. Para criar, rode: sudo guardiao iscas-ia --confirmar`. Os caminhos fixos são `/root/.config/openai/api_key.bak`, `/root/.anthropic/credentials.old` e `/var/backups/env-producao.bak` (modo 0644); pode haver também `.env.old` na pasta pessoal de contas de administrador do config. Se aparecer `já existe: ... (existe, mas não está no config)`, esse arquivo é de outra pessoa: o Guardião não mexe nele. Mostre a lista ao dono.

3. **Exceções (só se U4 apontou programa de backup ou varredura).** Antes de criar as iscas, ponha o caminho completo do executável desse programa em `iscas.excecoes`:

```
sudo cp -a /etc/guardiao/config.json /etc/guardiao/config.json.antes-das-iscas
sudo python3 - <<'PY'
import json
caminho = "/etc/guardiao/config.json"
config = json.load(open(caminho, encoding="utf-8"))
for exe in ["/CAMINHO/DO/PROGRAMA"]:
    if exe not in config["iscas"]["excecoes"]:
        config["iscas"]["excecoes"].append(exe)
json.dump(config, open(caminho, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
PY
sudo guardiao diagnostico
```

Troque `/CAMINHO/DO/PROGRAMA` pelo caminho do executável (o dono diz o programa; `command -v NOME` mostra o caminho). **Esperado:** `Config: válido`. Se não: devolva a cópia com `sudo cp -a /etc/guardiao/config.json.antes-das-iscas /etc/guardiao/config.json`, anote e **pule a fase**.

4. **Criar as iscas:**

```
sudo guardiao iscas-ia --confirmar | sudo tee /root/guardiao-teste/saidas/F4-iscas-criar.txt
```

**Esperado:** uma linha `  criei CAMINHO` por isca, `Config gravado: N iscas novas em iscas.arquivos.`, `Falta um passo: carregar as regras de vigia e reiniciar o Guardião:` e `  sudo /opt/guardiao/instalacao/instalar.sh --regras`. Uma linha `  não criei ...` não é motivo para parar: anote.

5. **Carregar as regras de vigia:**

```
sudo /opt/guardiao/instalacao/instalar.sh --regras | sudo tee /root/guardiao-teste/saidas/F4-iscas-regras.txt
```

**Esperado:** `== Regras do auditd ==`, `Regras gravadas: N isca(s), M linha(s) de usuários web.`, `Regras do auditd carregadas.` e, por último, `Pronto: regras carregadas.` Este comando só grava as regras do auditd e reinicia o Guardião; não muda mais nada.

Se aparecer `O auditd não está instalado, então as iscas não ficam vigiadas. Instale com: sudo apt install auditd. Depois rode de novo: sudo /opt/guardiao/instalacao/instalar.sh --regras`: o passo 1 não deu certo. Não instale sem o "sim" do dono; anote e relate. Se aparecer `AVISO: o auditd não aceitou recarregar as regras agora. Veja: sudo augenrules --load`: anote e relate, não insista.

6. **A prova, uma vez só.** Espere 1 minuto. Leia **uma** isca **uma** vez (troque pelo primeiro caminho da lista do passo 4):

```
sudo cat /root/.config/openai/api_key.bak > /dev/null
```

Antes da leitura, rode `sudo guardiao status`: a primeira linha tem de ser `Modo: observar`. Se não for, não leia a isca: PARE e relate.

Em até um minuto rode `sudo guardiao eventos -n 20`. **Esperado:** uma linha `... [critica] DAU-01 Um arquivo-isca foi lido ...` com o caminho da isca. Em `sudo guardiao acoes -n 20`, o congelamento vem só como `faria` (linha `... faria congelar_processo ...`). A coleta de evidências pode aparecer como `intencao coletar_evidencias ...` seguida de `falhou coletar_evidencias ... - o processo não existe mais`: isso é normal, porque o processo que leu (o `cat`) já terminou. Pergunte ao dono se o alerta chegou no Telegram. Anote e **não repita**. Não abra as outras iscas.

7. `sudo guardiao checklist`: a verificação **IA-06** deve passar.

### Fase 5: nova linha de base (15 min, mais 20 de espera; com o dono; muda só a linha de base)

**Uma vez, depois de todas as mudanças** (Fases 1 a 4, as que foram feitas). Sem a linha de base nova, o alerta crítico "Código, config ou unidade do guardião alterados" volta a cada 15 minutos.

**Atenção:** qualquer mudança no config ou no servidor **depois** desta aprovação faz o alerta voltar e pede nova aprovação, por este mesmo caminho (passos 1 a 6). Exemplos: criar as iscas mais tarde, aceitar um serviço no config, desfazer o ajuste do Ollama. Por isso a ordem das fases. Se o dono só puder aprovar mais tarde, os alertas críticos seguem a cada 15 minutos até lá: combine a hora antes.

0. **Conferência nova**, para o U-11 trazer também o que mudou nas Fases 3 e 4:

```
sudo bash teste-vps/8b-conferir-atualizacao.sh
```

1. **Leia as diferenças.**

```
cat /root/guardiao-teste/saidas/atualizacao/base-novidades.txt
```

   E o `U-11.txt` da pasta `saidas/atualizacao-conferir-...` que você acabou de gerar no passo 0. O primeiro traz só as diferenças que surgiram com o `8-atualizar.sh`; o segundo, todas as diferenças desde a linha de base da 1.0, inclusive as das Fases 3 e 4. As linhas vêm assim: `novo: TIPO NOME`, `sumiu: TIPO NOME` ou `mudou: TIPO NOME (campos)`.

2. **Compare com a lista do que é ESPERADO** (tudo vem das Fases 1 a 4; os nomes estão no instalador e no `8c-ollama-local.sh`):
   - o programa em `/opt/guardiao`;
   - `/etc/guardiao/config.json` (painel ligado; e as iscas e as exceções, se a Fase 4 foi feita);
   - `/etc/passwd`, `/etc/shadow`, `/etc/group` e `/etc/gshadow` (a conta nova `guardiao-painel`);
   - a conta `guardiao-painel`;
   - as unidades `guardiao-painel.service` e `guardiao-painel-pastas.service`, a montagem de `/run/guardiao-painel` (`run-guardiao\x2dpainel.mount`), o ajuste `guardiao.service.d/painel.conf` e a própria `guardiao.service`;
   - a escuta `127.0.0.1:8787` do painel;
   - **se a Fase 3 foi aplicada:** a linha `mudou: ollama ollama (...)`. Os campos são só estes: `enderecos` (onde o Ollama escuta); `alcance` (só se antes o Ollama não era só local); e `variaveis`, porque o Guardião lê as variáveis `OLLAMA_*` dos ajustes e a `OLLAMA_HOST` passa a ser `127.0.0.1:PORTA` (ou aparece, se antes não existia). A `porta` **não** muda, nem as outras variáveis. A escuta antiga do Ollama some (`sumiu: escuta tcp/ENDERECO-ANTIGO/PORTA`, por exemplo `tcp/0.0.0.0/11434`) e aparece a nova (`novo: escuta tcp/127.0.0.1/PORTA`), com a mesma porta. O arquivo do ajuste (`ollama.service.d/zz-guardiao-local.conf`) não é vigiado como arquivo: ele aparece só por esses campos. Outro campo do Ollama mudado (por exemplo `porta`, `exe_sha256` ou outra variável) está FORA da lista.

   **Qualquer diferença FORA dessa lista** (outra conta, outra porta, outro arquivo, outra unidade, contêiner) é mostrada ao dono antes de aprovar. Copie a linha no relatório. Diferenças que já existiam antes da atualização aparecem só no U-11, não no `base-novidades.txt`: mostre-as ao dono também.

3. **Pergunte ao dono** (U5): "Estas são as diferenças. As esperadas vêm da atualização. Estas outras (se houver) não. Posso aprovar a linha de base nova?" **Sem o sim dele, não aprove.**

4. **Crie, mostre e aprove** (os mesmos comandos da Fase 4 do `docs/teste-vps.md`):

```
sudo guardiao linha-de-base criar   | sudo tee /root/guardiao-teste/saidas/U5-base-criar.txt
sudo guardiao linha-de-base mostrar | sudo tee /root/guardiao-teste/saidas/U5-base-mostrar.txt
```

   O `criar` imprime `Proposta de linha de base gravada. Fatos por tipo:`, uma linha por tipo e `Revise com 'guardiao linha-de-base mostrar' e aprove com 'guardiao linha-de-base aprovar'.` O `mostrar` começa com `Linha de base proposta (ainda não aprovada), criada em ...` e lista portas, contas, quem tem poder de root, chaves SSH, agendamentos e contêineres. Mostre ao dono. Com o sim dele:

```
sudo guardiao linha-de-base aprovar | sudo tee /root/guardiao-teste/saidas/U5-base-aprovar.txt
```

   **Esperado:** `pedido registrado; o guardião atende em até 10 segundos. ...`. Anote a hora.

5. **Confira.** Espere 20 segundos e rode `sudo guardiao status`. **Esperado:** a linha `Linha de base: aprovada em <data>`, com a data de agora. Depois rode de novo `sudo bash teste-vps/8b-conferir-atualizacao.sh`: no resumo, `U-11: nada mudou`, e em `U-11.txt`, `Nada mudou desde a linha de base aprovada.`

6. **Espere 20 minutos** e rode `sudo guardiao eventos -n 50`. O alerta `[critica] DIN-05 Código, config ou unidade do guardião alterados` **não pode voltar** depois da hora da aprovação. O mesmo vale para "O Ollama ou o modelo aprovado foi trocado" (DIN-04). Pergunte ao dono se eles pararam de chegar no Telegram. Se voltou sem nenhuma mudança depois da aprovação: anote a hora e relate. Não aprove de novo sem orientação. (Se houve mudança depois, siga a "Atenção" do começo desta fase.)

**Se U5 = não, ou o dono não está:** pule os passos 3 a 6. Os alertas continuam chegando a cada 15 minutos. O dono precisa saber disso **antes** de atualizar (Fase 0, passo 1). Combine com ele uma hora para fazer esta fase.

### Fase 6: painel com o dono (20 min; com o dono presente; só se U1 = sim e U2 = sim)

Pode ficar para outro dia. Definir a senha não muda arquivo vigiado: a senha fica em `/var/lib/guardiao-painel/senha.json`, fora da lista de arquivos críticos do Guardião. Então esta fase não pede nova linha de base.

1. **Senha.** O **dono** abre um terminal dele (sessão SSH dele ou o terminal do navegador do provedor) e roda:

```
sudo guardiao painel-senha
```

Aparece `Nova senha do painel:` e depois `Repita a senha:`. Ele digita a senha (de 12 caracteres para cima; nada aparece na tela). **Esperado:** `Senha do painel gravada.` Se aparecer `As duas senhas são diferentes. Nada foi gravado.` ou `Senha fraca: ...`, ele roda de novo. Você não vê nem registra a senha. Não rode esse comando por canal sem terminal de verdade.

2. **Túnel SSH.** A conta de túnel `painel-tunel` **não** foi criada (a pergunta recebeu "não"). Use o acesso SSH que o dono já tem, encaminhando a porta 8787 do computador dele para `127.0.0.1:8787` do servidor. No computador do dono (Prompt de Comando no Windows, terminal no Mac ou Linux):

```
ssh -N -L 8787:127.0.0.1:8787 USUARIO-DO-DONO@IP-DO-SERVIDOR
```

Troque `USUARIO-DO-DONO` e `IP-DO-SERVIDOR` pelo que ele já usa para entrar (se ele entra com chave, acrescente `-i` com o caminho da chave dele, como já faz). Deixe a janela aberta. No navegador: `http://localhost:8787`. Se a porta 8787 do computador estiver ocupada, use outra só do lado dele (`-L 8790:127.0.0.1:8787` e `http://localhost:8790`), como no `docs/painel-acesso.md`. Se o Windows não achar o `ssh`: Configurações, Aplicativos, Recursos opcionais, "Cliente OpenSSH".

3. **O que conferir na tela**, com o dono:
   - o modo **observar** no topo;
   - na tela **Ao vivo**, o quadro **"IA no servidor"**;
   - os números batendo com `sudo guardiao status` rodado no servidor na mesma hora (modo, ações valendo).

Anote o que o dono viu. Ele **não** muda configuração pelo painel nesta fase.

4. **O painel só existe em `127.0.0.1`.** **Nunca** abra a porta 8787 no firewall, **nunca** publique o painel por proxy (nginx) nesta fase, e não crie a conta de túnel.

### Fase 7: um dia observando e pacote (24 h de espera, 15 min de trabalho)

Deixe o Guardião rodando por pelo menos 24 horas, passando uma madrugada. Não mexa em nada. Depois:

```
cd /root/guardiao-pacote-1.2/guardiao-servidor
sudo bash teste-vps/3-conferir.sh
sudo bash teste-vps/8b-conferir-atualizacao.sh
sudo bash teste-vps/9-empacotar.sh
```

**Esperado:** serviço `active`, memória bem abaixo de 400 MB, `Rotina noturna: última em <data>` no diagnóstico (`C-05`), U-02 igual ao da Fase 2, `U-11: nada mudou` e U-13 e U-14 iguais aos do fim da Fase 5. O `9-empacotar.sh` mostra no fim `Resultado: ...`, `Tamanho: ...` e `SHA-256: ...`. Se ele avisar `POSSÍVEL SEGREDO`, siga a regra da Fase 9 do `docs/teste-vps.md`.

Pergunte ao dono: "Os sites, sistemas e automações funcionaram normalmente nestas 24 horas? Alguma automação que usa IA parou? Quantos alertas chegaram no Telegram?".

Copie o `.tar.gz` para fora do servidor e entregue ao dono, com a soma SHA-256 e o relatório.

## 5. Emergência

O Guardião em modo observar não mexe nos sites. Se **qualquer** coisa estranha acontecer depois da atualização (site fora do ar, servidor pesado, automação parada, mensagem que você não entende), o caminho seguro é **parar o Guardião e o painel** e relatar:

```
sudo systemctl disable --now guardiao-painel.service
sudo systemctl stop guardiao.service guardiao-noturno.timer
```

Com isso o servidor fica como estava antes de ter Guardião: nada fica bloqueado (em modo observar nada foi bloqueado). Anote a hora, o que estava fazendo e a mensagem de erro.

**A cópia de antes da atualização** fica em `/root/guardiao-teste/copia-antes-da-atualizacao`: `config.json` (o config da 1.0), `dados.tar.gz` (a pasta `/var/lib/guardiao`, sempre sem `evidencias/` e sem `quarentena/`: o instalador não toca nelas), `programa.tar.gz` (a pasta `/opt/guardiao` da 1.0), `unidades.tar.gz` (as unidades `guardiao*` do systemd) e `versao.txt` (versão, modo e data). O instalador não apaga nem troca os dados; só confirma as permissões das pastas.

**NÃO restaure nada por conta própria.** Voltar para a 1.0 **não** funciona só reinstalando o pacote antigo: o config com a seção do painel não é aceito pela 1.0, e o Guardião não sobe. Por isso o caminho de emergência é **parar o Guardião** (comandos acima) e relatar. Mande as saídas e espere orientação.

**Até quando guardar a cópia.** Guarde até o desenvolvedor aprovar o resultado. Depois, só com o dono pedindo, apague com `sudo rm -rf /root/guardiao-teste/copia-antes-da-atualizacao`.

**Desligar só o painel** (o Guardião continua vigiando):

- por um tempo: `sudo systemctl stop guardiao-painel`; para voltar, `sudo systemctl start guardiao-painel`;
- de vez: siga "Desligar o painel" no `docs/painel-acesso.md` (só com o dono pedindo).

| Situação | O que fazer |
|---|---|
| Site ou automação mudou depois da atualização | Os dois comandos acima; relate |
| Automação importante parou depois do Ollama só local (Fase 3) | Mostre ao dono. Se ele pedir: `sudo bash teste-vps/8c-ollama-local.sh --desfazer --confirmar`; relate. Não mexa no contêiner |
| O painel escuta fora de `127.0.0.1` | `sudo systemctl disable --now guardiao-painel.service`; relate |
| O Guardião pesa no servidor | Os dois comandos acima; relate |
| Perdi o SSH | O dono abre o terminal do navegador do provedor e roda os dois comandos acima |
| Alerta "Muitos alertas graves de tipos diferentes em pouco tempo" com a sugestão de isolar, logo depois da atualização | **Não isole.** São os alertas da própria atualização. Siga as fases até a Fase 5 e anote |
| Nada resolve | O dono decide; quem desenvolveu o Guardião orienta |

## 6. O relatório que eu preciso receber

Além do `.tar.gz`, escreva um relatório curto, neste formato. Onde houver saída de comando, ela já está no pacote: no relatório ponha o veredito e o que fugiu do esperado.

```
RELATÓRIO DA ATUALIZAÇÃO DO GUARDIÃO 1.0.0 -> 1.2.0
Data e hora de início e de fim (com fuso):
Quem executou:

RESPOSTAS DO DONO
U1 instalar o painel:
U2 abrir o painel agora:
U3 iscas de IA (e auditd: já estava / instalado com autorização / não):
U4 programa de backup ou varredura (qual e caminho):
U6 Ollama só local (sim / não; a pergunta com a lista que foi mostrada):
U5 aprovar a nova linha de base no fim:

FASE 0
Pacote final da 1.0 (já entregue / gerado agora: nome e SHA-256):
SHA-256 do pacote novo conferiu? (sim/não):
Bateria de testes (Ran N tests, OK? skipped?):
Escuta da porta 11434 antes de atualizar (U0-ollama-escuta.txt):

FASE 1
Bloco Resultado do 8-atualizar.sh (copie inteiro):
Código de saída do script:
Sites (um por linha: código HTTP e tempo no início da 1.0 / antes / depois):

FASE 2
Checklist: total de itens (esperado 106):
| Código | Veredito | Gravidade | Encontrado (resumo) |
| IA-01 | | | |
| IA-02 | | | |
| IA-03 | | | |
| IA-04 | | | |
| IA-05 | | | |
| IA-06 | | | |
Motivo de cada "erro" numa IA:
Eventos DIA (um por linha: data e hora, código, gravidade, resumo):
Resumo do 8b (U-01 a U-14):

FASE 3 Ollama só local (aplicada / não aplicada e por quê)
Bloco Situação do 8c-ollama-local.sh (copie inteiro):
Contêineres das linhas CITA: e PODE: (só os nomes):
quem-usou.txt resumido (quantas origens de cada tipo: o próprio servidor, contêineres, rede interna, de fora):
Houve "DE FORA DO SERVIDOR"? (não / sim: copie as linhas e diga como o dono reagiu):
Bloco Resultado do 8c-ollama-local.sh --confirmar (copie inteiro) e código de saída:
U-13 e U-14 do 8b depois:
O que parou de funcionar depois do Ollama local (ou "nada"):
Foi preciso desfazer? (não / sim: quando, por quê, e a saída do --desfazer --confirmar):
Se U6 = não: alerta do Ollama (DIA-01) veio? gravidade? escolha do dono (a: deixar / b: aceitar em ia.servicos_publicos_aceitos):

FASE 4 iscas (feita / pulada e por quê; quantas criadas; exceções postas; prova: DAU-01 apareceu? em quanto tempo? ação "faria"? alerta chegou no Telegram?):

FASE 5 linha de base (uma vez, no fim)
Diferenças esperadas que apareceram (uma por linha):
Diferenças FORA da lista (uma por linha, e o que o dono disse de cada uma):
Aprovada? (sim / não e por quê) Hora da aprovação (com fuso):
Linha "Linha de base:" do status depois da aprovação:
O alerta crítico DIN-05 parou? (sem DIN-05 nos 20 minutos depois da aprovação: sim/não; hora do último):
O alerta DIN-04 do Ollama parou? (se a Fase 3 foi aplicada):
Houve mudança depois da aprovação? (qual; refez a Fase 5?):

FASE 6 painel (feita / pulada e por quê; o que o dono viu; modo no topo; quadro "IA no servidor"; números batem com o status?):

FASE 7 24 horas (serviço active? memória? rotina noturna? quantos alertas? sites e automações ok? alguma automação que usa IA parou?) e pacote (nome, tamanho, SHA-256; houve aviso de segredo?):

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
| `saidas/retrato/`, `saidas/instalacao/`, `saidas/conferir-*/`, `saidas/F4-*.txt` e as outras da 1.0 | O que já havia do teste da 1.0 (a atualização não apaga) |
| `saidas/U0-testes.txt` | O fim da bateria de testes do pacote novo |
| `saidas/U0-ollama-escuta.txt` | A escuta da porta 11434 antes de atualizar |
| `saidas/atualizacao/base-novidades.txt`, `antes-base.txt`, `depois-base.txt` | As diferenças da linha de base antes e depois da atualização, e as que surgiram com ela |
| `saidas/ollama-local-*/` | As rodadas do `8c-ollama-local.sh`: `RESULTADO.txt`, `escuta-antes.txt`, `escuta-depois.txt`, `ajustes.txt`, `conteineres.txt`, `quem-usou.txt`, `mudanca.txt`, `resposta.txt` (a da situação e a da aplicação; a do desfazer, se houve) |
| `saidas/U5-base-*.txt` | Criação, revisão e aprovação da linha de base nova (se U5 = sim), com a hora da aprovação |
| `saidas/atualizacao-anterior-*/` | As saídas de uma rodada anterior do `8-atualizar.sh`, se houve |
| `saidas/atualizacao/RESULTADO.txt` | O bloco Resultado do `8-atualizar.sh` |
| `saidas/atualizacao/instalador.txt` e `instalador-codigo.txt` | A saída inteira do instalador e o código dele |
| `saidas/atualizacao/antes-*.txt`, `depois-*.txt`, `firewall.diff` | Firewall, escutas, contêineres, unidades, versão e modo, antes e depois |
| `saidas/atualizacao/config-mudancas.txt` | Só os nomes das chaves do config que mudaram, sem valores |
| `saidas/atualizacao/escutas-novas.txt`, `escutas-sumiram.txt`, `unidades-novas.txt` | O que apareceu e o que sumiu |
| `saidas/atualizacao/painel-escuta.txt`, `painel-resposta.txt` | Onde o painel escuta e o que respondeu (com painel) |
| `saidas/conferir-*/` (novas) | As rodadas do `3-conferir.sh` depois da atualização (pelo menos duas: logo após e depois das 24 h) |
| `saidas/atualizacao-conferir-*/U-*.txt` e `RESUMO.txt` | As rodadas do `8b-conferir-atualizacao.sh` |
| `saidas/F4-iscas-*.txt` | Simulação, criação e regras das iscas (se a Fase 4 foi feita) |
| `LEIA-ME.txt` | Data, nome do servidor, versão do pacote e a listagem de `saidas/` |

No relatório espero também: a resposta U6 e a lista que o dono viu; o bloco Situação e o bloco Resultado do `8c-ollama-local.sh`, copiados inteiros; a tabela `quem-usou.txt` resumida (quantos de cada tipo, e se houve "de fora"); o que parou de funcionar depois do Ollama local (ou "nada"); se foi preciso desfazer; a resposta U5, as diferenças da linha de base (as esperadas e as fora da lista), a hora da aprovação e a confirmação de que o alerta crítico do programa alterado parou.

A cópia de antes (`/root/guardiao-teste/copia-antes-da-atualizacao`) **não** vai no pacote: ela tem o config inteiro e fica no servidor.

O que **não** pode estar no arquivo: nada de `/etc/guardiao/segredos/`, nenhum token, senha ou chave privada, e nada do conteúdo das iscas.

## Perguntas comuns

**Como o pacote chega ao servidor?** O dono entrega o arquivo a você. Você copia para o servidor pelo mesmo meio que usou na 1.0, numa pasta NOVA (`/root/guardiao-pacote-1.2`), sem apagar a antiga.

**O que faço com a pasta do pacote antigo (`/root/guardiao-pacote`)?** Mantenha até o fim. Não apague.

**Quais scripts uso depois de atualizar?** Sempre os do pacote NOVO (`/root/guardiao-pacote-1.2/guardiao-servidor/teste-vps/`). O do pacote antigo só serve no passo 2 da Fase 0.

**O dono não está para a Fase 6. E agora?** A Fase 6 pode ficar para outro dia. Definir a senha do painel não muda arquivo vigiado (a senha fica em `/var/lib/guardiao-painel/senha.json`), então não pede nova linha de base. Anote no relatório e siga.

**Quando faço a Fase 4?** Depois da Fase 3 e **antes** da linha de base nova (Fase 5). Ela grava o config, e config mudado depois da aprovação faz o alerta crítico voltar.

**O dono quer criar as iscas, aceitar um serviço ou desfazer o Ollama depois da Fase 5. E agora?** Pode, com o sim dele. Mas toda mudança no config ou no servidor depois da aprovação faz o alerta voltar. Refaça a Fase 5 inteira, com o sim do dono, logo depois da mudança.

**O firewall saiu diferente porque um contêiner foi recriado no meio.** Abra o `firewall.diff`. Se as linhas diferentes são só de cadeias do Docker (nomes como `DOCKER`, `DOCKER-USER`, `DOCKER-ISOLATION`), anote e siga. Qualquer outra linha: PARE e relate.

**Quando a tarefa acaba?** Acabou quando o pacote da Fase 7 e o relatório forem entregues ao dono.

## 8. Pacote, soma SHA-256 e total de testes

| Arquivo | SHA-256 | Total de testes |
|---|---|---|
| @@ARQUIVO@@ | @@SHA256@@ | @@TESTES@@ |

A cópia deste roteiro que está dentro do pacote (`docs/atualizacao-1.2.md`) não tem como trazer a soma do arquivo que a contém. Se a tabela acima ainda mostra marcadores com @@, esta não é a cópia de entrega: PARE e peça ao dono o arquivo ROTEIRO-ATUALIZACAO-1.2.md que veio junto com o pacote.
