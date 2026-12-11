# Atualização do Guardião de 1.0.0 para 1.2.0: roteiro para quem vai executar

Este documento acompanha o pacote novo do Guardião (versão 1.2.0). Ele foi escrito para a IA (ou o técnico) que já instalou a versão 1.0.0 neste servidor seguindo o `docs/teste-vps.md`, com acesso SSH de root. Quem executa não precisa conhecer o código: tudo o que é preciso está aqui.

O resultado é **um arquivo** (`resultado-guardiao-....tar.gz`) e **um relatório curto** (seção 6), que voltam para quem desenvolveu o Guardião.

## Para o dono do servidor (leia só esta parte)

1. **O que vai acontecer.** A IA executora vai trocar o programa do Guardião pela versão nova. A versão nova traz duas coisas: um **painel no navegador**, para você ver o Guardião numa tela, e **defesas contra ataques feitos com IA** (programas de IA usados por invasores).
2. **O que NÃO muda.** O Guardião continua no modo **observar**: só avisa, não bloqueia nada, não mata programa, não mexe em arquivo. O firewall não é tocado. O ajuste do Ollama não é aplicado (os seus programas que usam o Ollama continuam funcionando). Os sites e os contêineres não são mexidos.
3. **O que é pedido a você.**
   - Responder cinco perguntas (seção 3).
   - **Estar disponível logo depois da atualização**, para aprovar a nova linha de base em minutos (item 5 abaixo). Combine a hora com a IA executora.
   - Se quiser usar o painel: **definir a senha do painel, digitando você mesmo**, num terminal seu. A IA não escolhe, não vê e não guarda essa senha.
   - Decidir se quer as **iscas de chave de IA** (arquivos falsos que avisam quando alguém os abre).
   - Avisar a IA executora se **algum site, sistema ou automação** mudar de comportamento depois da atualização.
4. **Alertas novos no Telegram.** Nos primeiros minutos depois da atualização podem chegar alertas novos, do grupo **"Ataques com IA"** (códigos DIA). **Isso é esperado.** São retratos do que já existe no servidor hoje (por exemplo, um serviço aberto para a internet ou um programa que usa o Ollama), não um ataque acontecendo agora. Leia com calma e mostre a quem desenvolveu o Guardião.
   - O alerta **"Serviço de IA ou de automação escutando fora do próprio servidor"** pode chegar para o Ollama, que você decidiu não mexer. É um achado real, não defeito. Em endereço público ele é crítico para o Ollama; só em rede interna (por exemplo a dos contêineres) é médio. Ele volta no máximo a cada 6 horas. Você escolhe: deixar como está e receber o lembrete, ou aceitar de propósito (seção 4, Fase 2b). A IA não muda o Ollama nem o firewall.
5. **Alertas causados pela própria atualização (o ponto mais importante).** A linha de base aprovada na 1.0 guarda o resumo do próprio programa do Guardião. Depois da troca, o Guardião vê o programa trocado e manda o alerta CRÍTICO **"Código, config ou unidade do guardião alterados"**. Ele se **repete a cada 15 minutos** até uma linha de base nova ser aprovada. Com o painel chegam também **"Arquivo crítico alterado"** (`/etc/passwd` e `/etc/group`, por causa da conta nova `guardiao-painel`), **"Conta de usuário nova"** (`guardiao-painel`) e **"Unidade do systemd nova ou alterada"** (os serviços do painel). Tudo isso é **esperado**. Pode chegar ainda **"Muitos alertas graves de tipos diferentes em pouco tempo"**, com a sugestão de isolar o servidor: durante a atualização **NÃO isole**. Para os alertas pararem, a IA lhe mostra as diferenças e você aprova a linha de base nova (pergunta U5). Se você não estiver disponível, os alertas continuam chegando a cada 15 minutos até você aprovar.
6. No fim, a IA lhe devolve um arquivo de resultado e um relatório. Envie os dois a quem desenvolveu o Guardião.
7. Nunca cole senha, token nem chave em conversa nenhuma, nem com a IA executora.

## 1. Contexto para quem executa

**De qual versão para qual.** Hoje o servidor tem o Guardião **1.0.0** em modo observar, instalado por você com `bash instalacao/instalar.sh --sem-kit < /dev/null` (todas as perguntas respondidas "não"). Este roteiro leva o servidor para a **1.2.0**, ainda em modo observar.

**Decisões do dono que continuam valendo:** modo observar; **sem** o ajuste do Ollama (há programas e contêineres que usam o Ollama, e o dono não conhece todos); **sem** o ensaio do firewall; **nada** no firewall.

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

**O que ele nunca toca:** firewall (ufw, nftables, iptables); o Ollama (a pergunta do ajuste recebe "não"); a conta de túnel `painel-tunel` e o SSH (a pergunta do túnel recebe "não"); pacotes do sistema (`--sem-kit`); os segredos em `/etc/guardiao/segredos/`; os dados em `/var/lib/guardiao` (o instalador não apaga nem troca os dados; só confirma as permissões das pastas); o resto do config; o modo (ele **se recusa** a rodar se o modo não for observar); sites, contêineres, nginx, banco de dados.

Ele compara antes e depois: firewall, config (só os nomes das chaves que mudaram, nunca os valores), portas que escutam, contêineres, unidades, versão, modo e as diferenças da linha de base.

**A linha de base depois da atualização.** A linha de base aprovada na 1.0 guarda o resumo do próprio programa (`/opt/guardiao`), do config e das unidades. Depois da troca, o Guardião manda o alerta crítico "Código, config ou unidade do guardião alterados", que se repete a cada 15 minutos até uma linha de base nova ser aprovada. Com o painel vêm também "Arquivo crítico alterado", "Conta de usuário nova" e "Unidade do systemd nova ou alterada". Pode vir "Muitos alertas graves de tipos diferentes em pouco tempo", com a sugestão de isolar: **não isole**. Tudo isso é causado pela própria atualização. A Fase 2b mostra como conferir e aprovar a linha de base nova, com o sim do dono.

O seu papel é o mesmo da 1.0: **executar exatamente o que está aqui, guardar as saídas e relatar**. Escreva o relatório em português do Brasil.

## 2. Regras de segurança (valem o tempo todo)

1. **Modo observar do começo ao fim.** Nunca rode `guardiao modo proteger`, `guardiao isolar` nem `guardiao parar`.
2. **Nunca rode o instalador com `--sim`.** Só pelo `teste-vps/8-atualizar.sh`, que já passa as opções certas.
3. **Nunca responda "sim" ao ajuste do Ollama.** Nem em nenhuma outra pergunta do instalador.
4. **Nunca faça o ensaio do firewall** (`teste-vps/6-ensaio.sh` ou `guardiao ensaio`). **Nunca mexa no firewall** (ufw, nftables, iptables, firewall do provedor).
5. **Não instale pacote** do sistema sem a resposta "sim" do dono (U3).
6. **Senha do painel: só o dono digita.** Você não escolhe, não vê, não registra. Ela não vai em argumento de comando, arquivo, conversa nem relatório.
7. **Segredos.** Token, chave e senha nunca vão para conversa, relatório nem pacote. Nunca leia nem copie `/etc/guardiao/segredos/`.
8. **Ao primeiro resultado fora do esperado: PARE.** Não improvise conserto. Guarde as saídas (elas já ficam em `/root/guardiao-teste/saidas/`), anote o texto exato e relate.
9. **Os achados do Guardião são informação para o dono.** Porta exposta, chave em arquivo, programa usando o Ollama, agente de IA sem confirmação: você **não conserta nada disso** por conta própria. Só copia para o relatório.
10. **Duas sessões SSH**, como na 1.0: mantenha uma segunda sessão aberta e parada.
11. **Terminal de root.** Entre com `sudo -i` e rode tudo a partir da pasta do pacote novo, salvo indicação.
12. **Linha de base: só com o sim do dono.** Aprove só na Fase 2b, e só se U5 = sim e as diferenças forem as esperadas. Qualquer diferença fora da lista vai para o dono antes.
13. **Não isole o servidor** por causa dos alertas da atualização, nem se aparecer a sugestão de isolar.

## 3. Perguntas ao dono (anote as respostas no relatório)

| # | Pergunta | Por que importa |
|---|---|---|
| U1 | Instalo o painel no navegador agora? (O dono pediu o painel: o padrão é **sim**.) | Se não, a Fase 1 usa `--sem-painel` e a Fase 3 é pulada |
| U2 | Você quer abrir o painel do seu computador agora? (Precisa definir a senha e abrir o túnel SSH, com você presente, uns 15 minutos.) | Sem isso a Fase 3 fica para depois |
| U3 | Crio as iscas de chave de IA? Elas precisam do auditd. Se ele não estiver instalado, é preciso instalar um pacote do sistema (`auditd`). Posso? | Sem "sim", a Fase 4 é pulada e a verificação IA-06 continua falhando |
| U4 | Existe programa de backup ou de varredura (antivírus, cópia de segurança) que lê `/root` ou `/var/backups`? Qual? | Esse programa abriria as iscas e daria alarme falso. Ele entra nas exceções antes |
| U5 | Autoriza aprovar a nova linha de base logo depois da atualização, se as diferenças forem só as esperadas? | Sem a aprovação, o alerta crítico "Código, config ou unidade do guardião alterados" chega a cada 15 minutos. Por isso a atualização deve ser feita com o dono disponível: combine a hora antes |

## 4. As fases

Tempo total de trabalho: cerca de 2 horas, mais 24 horas de espera na Fase 5. Ordem obrigatória.

### Fase 0: fechar o teste da 1.0 e preparar (15 min; não muda o servidor)

1. Confirme U1 a U5 com o dono. Combine a hora da Fase 1 com ele disponível (para a Fase 2b). Avise-o **antes** de atualizar que, sem a aprovação da linha de base nova, o alerta crítico do programa alterado chega a cada 15 minutos.

   Anote também a escuta do Ollama, para saber o que esperar do alerta "Serviço de IA ou de automação escutando fora do próprio servidor":

```
ss -ltn | grep ':11434' | sudo tee /root/guardiao-teste/saidas/U0-ollama-escuta.txt
```

   Se a linha mostra `127.0.0.1:11434`, o Ollama só escuta dentro do servidor e o alerta não deve vir. Se mostra `0.0.0.0:11434`, `*:11434`, `[::]:11434` ou outro endereço, o alerta deve vir (Fase 2b). Linha vazia: nada escuta nessa porta.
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

Quando o primeiro comando disser que o arquivo não existe, leia o `RESULTADO.txt` e siga como se tivesse visto o bloco Resultado na tela. Se o marcador não sumir em 5 minutos, rode `sudo bash teste-vps/8-atualizar.sh` de novo (ele continua de onde parou e mostra `A rodada anterior não terminou. Rodando o instalador de novo.`) e relate a queda.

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

Com `--sem-painel`: `Painel: não instalado (--sem-painel)`, `Config: igual` e `Escutas: iguais`. O número de contêineres é o do servidor (o que importa é antes igual a depois e `mesmos nomes`). Na linha `Linha de base`, N é um número qualquer: as diferenças são conferidas na Fase 2b. O script termina com código 0 quando tudo saiu certo e 1 quando algo não saiu.

**Se aparecer diferente:**

| Se aparecer | Faça |
|---|---|
| `ERRO: o Guardião não está instalado: use o 2-instalar-observar.sh` | PARE. Nada foi mudado. Não instale do zero: relate |
| `ERRO: não consegui ler o modo do Guardião (o comando 'guardiao status' não respondeu). Nada foi mudado.` | PARE. O Guardião pode estar parado. Rode `sudo systemctl status guardiao --no-pager` e `sudo guardiao status`, anote as duas saídas e relate. Não religue nada |
| `ERRO: este roteiro só atualiza em modo observar; o modo agora é ...` | PARE. Nada foi mudado. Relate: alguém mudou o modo |
| `ERRO: o config atual não passa na conferência da versão nova (...). Nada foi mudado.` | PARE. Copie a linha inteira (ela traz só nomes de chave). Não mexa no config. Relate |
| `ERRO: a porta 8787 já está em uso por outro programa (...). O painel não cabe nela. Rode de novo com --sem-painel e relate.` | Nada foi mudado. Mostre ao dono e, com o sim dele, rode `sudo bash teste-vps/8-atualizar.sh --sem-painel`. Pule a Fase 3. Relate o nome do programa |
| `ERRO: pouco espaço livre em /opt: há ... MB, precisa de 300 MB. Nada foi mudado.` ou `ERRO: pouco espaço livre para a cópia em /root/guardiao-teste: há ... MB, precisa de mais de ... MB. Nada foi mudado.` | PARE. Relate a linha. Não apague nada para abrir espaço |
| `ERRO: não consegui copiar ... Apaguei o arquivo pela metade. Nada foi mudado no Guardião.` | PARE. Relate a linha. Não apague nada |
| Qualquer outra linha `ERRO:` | PARE. Até o bloco Resultado, uma linha `ERRO:` quer dizer que o instalador não rodou. Relate a linha |
| `A rodada anterior não terminou. Rodando o instalador de novo.` | Normal só se você rodou de novo depois de uma queda (veja "Se a conexão cair no meio"). Siga e relate a queda. Se você não sabia de rodada anterior, relate também |
| `AVISO: já existe uma cópia em /root/guardiao-teste/copia-antes-da-atualizacao (versão 1.0.0). Mantida como está: vale a primeira.` | É o certo numa segunda rodada. Siga, e diga no relatório por que rodou de novo. Se a versão entre parênteses não é `1.0.0`, relate |
| `Saídas da rodada anterior movidas para ...` | Normal numa segunda rodada. As saídas da primeira ficam guardadas. Anote |
| `Firewall: DIFERENTE antes e depois (veja .../firewall.diff)` | Abra o arquivo. Se a diferença é só em tabelas de outro programa que bane IP sozinho (fail2ban, CrowdSec) ou só em cadeias do Docker (veja "Perguntas comuns"), anote e siga. Qualquer outra: **pare o Guardião e o painel (seção 5)**, não desfaça nada, relate |
| `Modo: MUDOU de observar para ...` | **Seção 5** já. Relate |
| `Serviço guardiao:` diferente de `active` | Não conserte. Rode a Fase 2 (ela guarda o motivo) e relate |
| `Painel: ATENÇÃO, o serviço está ...` | Não conserte. Guarde `sudo journalctl -u guardiao-painel -n 50 --no-pager`, desligue só o painel (seção 5) e relate. Pule a Fase 3 |
| `Painel: ATENÇÃO, não achei escuta na porta 8787` ou `Painel: ATENÇÃO, respondeu ... em vez de 200` | Anote, pule a Fase 3, siga a Fase 2 e relate |
| `Painel: ATENÇÃO, escuta fora de 127.0.0.1 (...)` | **Desligue o painel já** (seção 5): ele não pode escutar fora do servidor. Relate |
| `Config: MUDOU fora do painel (veja .../config-mudancas.txt)` | O arquivo traz só os nomes das chaves. Anote e relate. Não mexa no config |
| `Config: ATENÇÃO, o painel não foi ligado no config (veja instalador.txt)` | O painel não vai mostrar nada. Leia as linhas `AVISO:` de `instalador.txt`. Não mexa no config. Pule a Fase 3, siga a Fase 2 e relate |
| `Linha de base: não consegui comparar (veja .../depois-base.txt)` | Anote. Siga a Fase 2 e a Fase 2b (ela usa o U-11 do conferidor). Relate |
| `Linha de base: N diferenças novas depois da atualização (...)` | Esperado. As diferenças são conferidas na Fase 2b |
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

O `3-conferir.sh` é o mesmo da 1.0 e grava numa pasta nova `saidas/conferir-AAAAMMDD-HHMMSS/`. O `8b-conferir-atualizacao.sh` grava em `saidas/atualizacao-conferir-AAAAMMDD-HHMMSS/` um arquivo por item (`U-01.txt` a `U-12.txt`) e imprime `RESUMO DA CONFERÊNCIA DA ATUALIZAÇÃO`. Os dois podem rodar quantas vezes quiser.

**Esperado no `3-conferir.sh`:** no `guardiao status` (`C-04.txt`) a primeira linha `Modo: observar`; no diagnóstico (`C-05.txt`) `Config: válido` e `Laço do vigia: rodando`; no checklist em texto (`C-12a.txt`) a primeira linha começa com `Checklist: 106 itens.` (na 1.0 eram 100). Código de saída 1 no checklist é normal.

**Esperado no `8b-conferir-atualizacao.sh`:**

| Item | Esperado |
|---|---|
| U-01 | `versão: 1.2.0` |
| U-02 | `guardiao.service: active, enabled`, `guardiao-painel.service: active, enabled` (sem painel: `inactive`), `guardiao-noturno.timer: active, enabled` |
| U-03 | `porta 8787: 127.0.0.1:8787` (sem painel: vazio) |
| U-04 | algumas linhas (a pasta de troca do painel) |
| U-05 | `simulação gravada`: é o `guardiao iscas-ia` sem `--confirmar`, que não muda nada |
| U-06 | as seis verificações IA (veja abaixo) |
| U-07 | quantas linhas de eventos DIA |
| U-08 | `nenhum erro nos tipos novos` |
| U-09 | `registro gravado` |
| U-10 | `existe` |
| U-11 | `N linha(s) de diferença`: as diferenças da linha de base (veja a Fase 2b). Depois da aprovação, o esperado em `U-11.txt` é `Nada mudou desde a linha de base aprovada.` |
| U-12 | antes da aprovação: `N linha(s) com alertas esperados (veja U-12.txt)`, com DIN-05, DAR-01, DCO-01 e DPE-02 (os alertas causados pela própria atualização). Pode vir `nenhum` se o primeiro ciclo ainda não rodou |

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

- **DIA-01** ("Serviço de IA ou de automação escutando fora do próprio servidor"; veja a Fase 2b), **DIA-02** (programa fora da lista usando o Ollama), **DIA-05** (arquivo de agente suspeito), **DIA-06** (chave de API exposta): retratos do que já existe;
- **DIA-07** (IP sondando serviços de IA ou `.env`), **DIA-08** (robôs de IA pesando nos sites), **DIA-09** (tentativas de senha espalhadas): vêm do tráfego normal da internet contra os sites;
- **DIA-03** (modelo novo no Ollama) **não** deve sair: ele compara com a linha de base, e o modelo do Ollama não muda com a atualização.

Em modo observar **nenhum deles age**: no máximo aparece `faria` no diário (`sudo guardiao acoes -n 20`). Anote cada evento com data e gravidade.

Os alertas DIN-05, DAR-01, DCO-01 e DPE-02 (U-12) são causados pela própria atualização. A Fase 2b trata deles.

**Limitação conhecida, para anotar no relatório:** programa **dentro de contêiner** que usa o Ollama não aparece em "quem usa a IA local" (nem no DIA-02, nem na IA-02, nem no painel). O Guardião só vê as conexões do próprio sistema.

### Fase 2b: nova linha de base (15 min, mais 20 de espera; com o dono; muda só a linha de base)

Logo depois da Fase 2. Sem a linha de base nova, o alerta crítico "Código, config ou unidade do guardião alterados" volta a cada 15 minutos.

1. **Leia as diferenças.**

```
cat /root/guardiao-teste/saidas/atualizacao/base-novidades.txt
```

   E o `U-11.txt` da pasta `saidas/atualizacao-conferir-...` da Fase 2. O primeiro traz as diferenças que surgiram com a atualização; o segundo, todas as diferenças desde a linha de base da 1.0. As linhas vêm assim: `novo: TIPO NOME`, `sumiu: TIPO NOME` ou `mudou: TIPO NOME (campos)`.

2. **Compare com a lista do que é ESPERADO** (tudo vem da própria atualização; os nomes estão no instalador):
   - o programa em `/opt/guardiao`;
   - `/etc/guardiao/config.json` (se o painel foi instalado);
   - `/etc/passwd` e `/etc/group` (a conta nova);
   - a conta `guardiao-painel`;
   - as unidades `guardiao-painel.service` e `guardiao-painel-pastas.service`, a montagem de `/run/guardiao-painel` (`run-guardiao\x2dpainel.mount`), o ajuste `guardiao.service.d/painel.conf` e a própria `guardiao.service`;
   - a escuta `127.0.0.1:8787` do painel.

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

5. **Confira.** Espere 20 segundos e rode `sudo guardiao status`. **Esperado:** a linha `Linha de base: aprovada em <data>`, com a data de agora. Depois rode de novo `sudo bash teste-vps/8b-conferir-atualizacao.sh`: em `U-11.txt` o esperado é `Nada mudou desde a linha de base aprovada.`

6. **Espere 20 minutos** e rode `sudo guardiao eventos -n 50`. O alerta `[critica] DIN-05 Código, config ou unidade do guardião alterados` **não pode voltar** depois da hora da aprovação. Pergunte ao dono se ele parou de chegar no Telegram. Se voltou: anote a hora e relate. Não aprove de novo sem orientação.

**Se U5 = não, ou o dono não está:** pule os passos 3 a 6. Os alertas continuam chegando a cada 15 minutos. O dono precisa saber disso **antes** de atualizar (Fase 0, passo 1). Combine com ele uma hora para fazer esta fase.

**O alerta do Ollama.** O alerta "Serviço de IA ou de automação escutando fora do próprio servidor" (DIA-01) pode chegar para o Ollama. Compare com o `U0-ollama-escuta.txt` da Fase 0. É um achado **real**, não defeito: em endereço público a gravidade é crítica para o Ollama; só em rede interna (por exemplo a dos contêineres) é média. Ele volta no máximo a cada 6 horas. Ele não depende da linha de base: aprovar não o faz parar. **Você NÃO muda o Ollama nem o firewall.** Ofereça ao dono:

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

   **Esperado:** `Config: válido`. Então o config novo passa a valer com `sudo systemctl restart guardiao` (como em "Mudei o config, e agora?" do `docs/operacao.md`). Se não for válido: devolva a cópia com `sudo cp -a /etc/guardiao/config.json.antes-do-ollama /etc/guardiao/config.json`, anote e relate. Mudar o config muda o resumo de `/etc/guardiao/config.json`: faça isto **antes** do passo 4 desta fase, ou o alerta crítico do config alterado volta até uma nova aprovação.

### Fase 3: painel (20 min; com o dono presente; só se U1 = sim e U2 = sim)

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

### Fase 4: iscas de chave de IA (20 min; opcional; MUDA o servidor; só se U3 = sim)

Só depois da linha de base nova aprovada (Fase 2b). Esta fase reinicia o Guardião.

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

### Fase 5: um dia observando e pacote (24 h de espera, 15 min de trabalho)

Deixe o Guardião rodando por pelo menos 24 horas, passando uma madrugada. Não mexa em nada. Depois:

```
cd /root/guardiao-pacote-1.2/guardiao-servidor
sudo bash teste-vps/3-conferir.sh
sudo bash teste-vps/8b-conferir-atualizacao.sh
sudo bash teste-vps/9-empacotar.sh
```

**Esperado:** serviço `active`, memória bem abaixo de 400 MB, `Rotina noturna: última em <data>` no diagnóstico (`C-05`), U-02 igual ao da Fase 2. O `9-empacotar.sh` mostra no fim `Resultado: ...`, `Tamanho: ...` e `SHA-256: ...`. Se ele avisar `POSSÍVEL SEGREDO`, siga a regra da Fase 9 do `docs/teste-vps.md`.

Pergunte ao dono: "Os sites, sistemas e automações funcionaram normalmente nestas 24 horas? Quantos alertas chegaram no Telegram?".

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
| O painel escuta fora de `127.0.0.1` | `sudo systemctl disable --now guardiao-painel.service`; relate |
| O Guardião pesa no servidor | Os dois comandos acima; relate |
| Perdi o SSH | O dono abre o terminal do navegador do provedor e roda os dois comandos acima |
| Alerta "Muitos alertas graves de tipos diferentes em pouco tempo" com a sugestão de isolar, logo depois da atualização | **Não isole.** São os alertas da própria atualização. Siga a Fase 2b e anote |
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
U5 aprovar a nova linha de base logo depois:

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
Resumo do 8b (U-01 a U-12):

FASE 2b linha de base
Diferenças esperadas que apareceram (uma por linha):
Diferenças FORA da lista (uma por linha, e o que o dono disse de cada uma):
Aprovada? (sim / não e por quê) Hora da aprovação (com fuso):
Linha "Linha de base:" do status depois da aprovação:
O alerta crítico DIN-05 parou? (sem DIN-05 nos 20 minutos depois da aprovação: sim/não; hora do último):
Alerta do Ollama (DIA-01): veio? gravidade? escolha do dono (a: deixar / b: aceitar em ia.servicos_publicos_aceitos):

FASE 3 painel (feita / pulada e por quê; o que o dono viu; modo no topo; quadro "IA no servidor"; números batem com o status?):

FASE 4 iscas (feita / pulada e por quê; quantas criadas; exceções postas; prova: DAU-01 apareceu? em quanto tempo? ação "faria"? alerta chegou no Telegram?):

FASE 5 24 horas (serviço active? memória? rotina noturna? quantos alertas? sites e automações ok?) e pacote (nome, tamanho, SHA-256; houve aviso de segredo?):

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

No relatório espero também: a resposta U5, as diferenças da linha de base (as esperadas e as fora da lista), a hora da aprovação e a confirmação de que o alerta crítico do programa alterado parou.

A cópia de antes (`/root/guardiao-teste/copia-antes-da-atualizacao`) **não** vai no pacote: ela tem o config inteiro e fica no servidor.

O que **não** pode estar no arquivo: nada de `/etc/guardiao/segredos/`, nenhum token, senha ou chave privada, e nada do conteúdo das iscas.

## Perguntas comuns

**Como o pacote chega ao servidor?** O dono entrega o arquivo a você. Você copia para o servidor pelo mesmo meio que usou na 1.0, numa pasta NOVA (`/root/guardiao-pacote-1.2`), sem apagar a antiga.

**O que faço com a pasta do pacote antigo (`/root/guardiao-pacote`)?** Mantenha até o fim. Não apague.

**Quais scripts uso depois de atualizar?** Sempre os do pacote NOVO (`/root/guardiao-pacote-1.2/guardiao-servidor/teste-vps/`). O do pacote antigo só serve no passo 2 da Fase 0.

**O dono não está para a Fase 3. E agora?** A Fase 3 pode ficar para depois. Anote no relatório e siga.

**Quando faço a Fase 4?** Só depois da linha de base nova aprovada (Fase 2b). Ela reinicia o Guardião.

**O firewall saiu diferente porque um contêiner foi recriado no meio.** Abra o `firewall.diff`. Se as linhas diferentes são só de cadeias do Docker (nomes como `DOCKER`, `DOCKER-USER`, `DOCKER-ISOLATION`), anote e siga. Qualquer outra linha: PARE e relate.

**Quando a tarefa acaba?** Acabou quando o pacote da Fase 5 e o relatório forem entregues ao dono.

## 8. Pacote, soma SHA-256 e total de testes

| Arquivo | SHA-256 | Total de testes |
|---|---|---|
| @@ARQUIVO@@ | @@SHA256@@ | @@TESTES@@ |

A cópia deste roteiro que está dentro do pacote (`docs/atualizacao-1.2.md`) não tem como trazer a soma do arquivo que a contém. Se a tabela acima ainda mostra marcadores com @@, esta não é a cópia de entrega: PARE e peça ao dono o arquivo ROTEIRO-ATUALIZACAO-1.2.md que veio junto com o pacote.
