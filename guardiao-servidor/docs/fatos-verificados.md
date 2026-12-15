# Fatos verificados na prática

O que foi confirmado rodando as ferramentas de verdade (Ubuntu 24.04, 09/12/2026), e que **corrige ou completa** o `projeto.md`. Onde este arquivo e o projeto divergirem, vale este arquivo.

As saídas reais estão em `tests/amostras/reais/` e o índice, com o comando exato de cada arquivo, em `tests/amostras/reais/INDICE.md`. Todo analisador deve ter teste em cima dessas amostras.

Limites da captura: sem systemd como PID 1, sem Docker, sem IPv6 no kernel, OpenSSH 9.6p1 (sem `sshd-session`), CrowdSec 1.4.6 (antigo, do apt), `wordpress.org` e `api.crowdsec.net` recusados pela rede. O que não deu para capturar está listado no fim do índice e continua "não verificado".

## 1. Correções ao projeto

| Onde | O projeto dizia | O que é verdade | O que fazer |
|---|---|---|---|
| Anexo A | Tabela com vários `set` por linha | `nft -f` 1.0.9 dá erro de sintaxe; carrega com um `set` por linha e o `}` da cadeia em linha própria | Usar a forma de `tests/amostras/reais/nftables/entrada-anexo-a.txt` |
| Anexo A, escalada | `delete element` + `add element` na mesma transação | Scripts são atômicos e `delete element` de elemento ausente dá código 1: se o bloqueio já expirou, a transação inteira falha | Tentar `delete`+`add`; se falhar, só `add`; conferir sempre com `get element` e o prazo |
| Anexo A | — | `nft` tenta resolver por DNS um IP inválido (`999.1.2.3`) | IP sempre validado com `ipaddress` antes de chegar ao `nft` |
| Anexo G, YARA-X | `yr scan … --cpu-limit 50` | A opção não existe (1.0.0 e 1.15.0): código 2 | Tirar `--cpu-limit`; usar `nice -n 19`, `--threads 1`, `--timeout 300` |
| Anexo G, auditd | `ausearch … --format csv` | O CSV não traz a chave da regra, o PID nem os argumentos | Ler o formato padrão (registros `type=SYSCALL … pid= … exe= … key=`); o CSV não serve para congelar o processo |
| Anexo G, auditd | Conferir a regra carregada | `auditctl -l` mostra `-F exe!=…` como `-F exe=…` | Conferir a regra pela chave (`-k guardiao_isca`), nunca pelo texto inteiro |
| Anexo G, PostgreSQL | Consulta sem `netmask` | `address` vem sem máscara (`0.0.0.0` para `0.0.0.0/0`) | Acrescentar a coluna `netmask` à consulta |
| Anexo G, MySQL | `select user,host,plugin` | No MariaDB 10.11 o `plugin` é igual com ou sem senha | Acrescentar um booleano `authentication_string = ''` (nunca o hash); conta por socket (`unix_socket`, `auth_socket`) não conta como "sem senha" |
| Anexo G, ssh-audit | "Abre uma conexão" | Abre cerca de 10, cada uma deixa `Connection closed by … [preauth]` no log; código 3 quando há achados | O vigia ignora origem loopback; código 3 é sucesso com achados |
| Anexo G, systemd-analyze | Nota no JSON | `--json=short` traz só os itens; a nota geral só sai no texto (`→ Overall exposure level for ssh.service: 9.4 UNSAFE`) | Ler a nota da saída em texto |
| Detector "root por senha" | — | Com PAM, `ROOT LOGIN REFUSED` nunca aparece; sai só `Failed password for root …` | Usar `Failed password for root` (tentativa) e `Accepted password for root` (entrada) |
| Seção 5, origem do log | `_SYSTEMD_UNIT`, `_UID=0` e `_EXE` | Usuário comum rodando o próprio `/usr/sbin/sshd` gera linha com `_EXE`, `_COMM` e `_SYSTEMD_UNIT` certos; **só `_UID=0` o separa** | Exigir os três campos; `_UID=0` é obrigatório |

## 2. journald

- Linha de autenticação do sshd só vale com `_UID=0`, `_EXE=/usr/sbin/sshd` e `_SYSTEMD_UNIT` em {`ssh.service`, `sshd.service`}. Campo ausente reprova.
- Root forja tudo (`logger -t sshd --id=<pid>`). É risco aceito: quem é root já tem o servidor.
- `logger` dentro de uma sessão SSH herda `_SYSTEMD_UNIT=ssh.service`, mas com `_UID` do usuário e `_COMM=logger`.
- Linhas de depois do login vêm do sshd verdadeiro com `_UID` do usuário. Não são usadas.
- Falhas do sudo vêm com `_UID` do usuário; a origem confiável é `_EXE=/usr/bin/sudo`. Formato: `usuario : user NOT in sudoers ; PWD=/tmp ; USER=root ; COMMAND=/usr/bin/id`.
- `journalctl -o json`: todo valor é texto (inclusive `_UID`, `_PID`, `__REALTIME_TIMESTAMP` em microssegundos). `MESSAGE` vira **lista de números** quando tem byte de controle ou não UTF-8 e **`null`** acima de 4096 bytes.
- `--show-cursor` acrescenta uma última linha que não é JSON: `-- cursor: s=…`.
- **Cursor bem formado mas inexistente: código 0 e o diário inteiro é devolvido.** O coletor precisa de teto de linhas e de conferir que a primeira entrada é mais nova que a última já vista; senão descarta o que for antigo.
- Cursor malformado: código 1. Sem nada novo: saída vazia, código 0.
- `_BOOT_ID` vem sem hífens; `/proc/sys/kernel/random/boot_id`, com hífens. Normalizar antes de comparar.

## 3. sshd

- **Só o journald serve de fonte.** No log em stderr a nova linha no nome de usuário sai crua e quebra a linha em duas.
- No journald o nome de usuário vem escapado: `\n`, `\r`, `\t`, `\033`, octal para byte alto, barra invertida dobrada. Espaço, aspas e `%` passam crus. A linha `Connection closed by invalid user …` escapa duas vezes.
- O nome pode conter ` from 203.0.113.50 port 22 ssh2` ou uma linha falsa inteira. **O IP verdadeiro é sempre o último ` from <ip> port <n>`** (ou o `<ip> port <n>` antes de ` [preauth]`).
- Nome longo é cortado em 100 caracteres. Nome vazio: `Invalid user  from …` (dois espaços).
- Linhas que existem de fato: `Failed password for [invalid user ]<u> from <ip> port <n> ssh2`; `Invalid user <u> from <ip> port <n>`; `Accepted password|publickey for <u> from <ip> port <n> ssh2[: ED25519 SHA256:<fp>]`; `Connection closed by [authenticating|invalid] user <u> <ip> port <n> [preauth]`; `Disconnecting authenticating user … Too many authentication failures [preauth]`; `error: maximum authentication attempts exceeded for …`; `Unable to negotiate with <ip> port <n>: …`; `banner exchange: Connection from <ip> port <n>: invalid format`; `User <u> from <ip> not allowed because not listed in AllowUsers`; e as do PAM (`pam_unix(sshd:auth): authentication failure; … rhost=<ip>  user=<u>`).
- Tempo esgotado antes de autenticar não deixa linha nenhuma.
- `sshd -T`: sem root dá código 1; `permitrootlogin without-password` é sinônimo de `prohibit-password`; lista `listenaddress [::]:22` mesmo sem IPv6.

## 4. nftables

- `nft get element`: presente = código 0; ausente = **código 1 e stdout vazio**. `nft -j get element` devolve texto, não JSON.
- `add element` de elemento existente: código 0 e, no kernel 6.18, o prazo foi atualizado. Não vale confiar nisso em kernel antigo.
- A transação `add table; delete table; table {…}` funciona com ou sem tabela anterior.
- JSON dos elementos: texto ou número simples, `{"prefix":{"addr","len"}}`, ou `{"elem":{"val","timeout","expires"}}` em segundos.
- O ufw cria `table ip filter` e `table ip6 filter`, que convivem com `table inet guardiao`.

## 5. Outras ferramentas

- **`ss`**: o nome do processo é cortado no primeiro `)` e em 15 caracteres. Nunca usar o nome; usar o pid e `/proc/<pid>/exe`. Sem root a coluna `users:(…)` some. As linhas de `state established` não têm as colunas de protocolo e estado.
- **`/proc/<pid>/stat`**: o `comm` pode conter `) S 1 (`; separar pelo **último** `)`. Binário apagado: `exe` termina em ` (deleted)`. Binário em memória: `/memfd:nome (deleted)`. Thread de kernel: `cmdline` vazio e `exe` ilegível.
- **`dpkg --verify`**: código 0 mesmo com diferenças; linhas `??5??????   /caminho`, `??5?????? c /caminho` e `missing     /caminho`. Levou 21,7 s.
- **`needrestart -b`**: sem root imprime só a versão, com código 0. `NEEDRESTART-SVC` só aparece com systemd.
- **`redis-cli PING`**: com senha exigida, `NOAUTH Authentication required.` sai em **stdout** com **código 0**.
- **restic**: `snapshots --latest 1 --json` devolve o último **por grupo de host e caminhos** (pode vir mais de um; usar o mais novo). Hora em UTC.
- **borg**: `start` e `time` em **hora local sem fuso**. Repositório desconhecido sem criptografia pergunta `[yN]`: rodar com a entrada fechada.
- **Lynis**: `chave=valor`, listas `warning[]=ID|texto|detalhe|solução|`; cerca de 45 s por execução; execução concorrente dá código 1 e nenhum relatório.
- **ssh-audit**: porta fechada dá código 1 e texto com cores em stdout, não JSON.
- **fail2ban-client**: tabulação depois dos dois-pontos; sem servidor ou sem root, código 255.
- **CrowdSec 1.4.6**: `decisions list -o json` vazio devolve `null`; com decisões, devolve uma lista de **alertas** com `decisions[]` dentro e `duration` como `1h59m59.57s`. Apagar IP ausente: código 0. Conferir de novo com a versão atual no servidor.
- **wp-cli**: como root sem `--allow-root`, código 1 (o guardião roda como o usuário do site). `plugin verify-checksums --format=json` sem nada a relatar imprime texto, não JSON. O JSON de arquivo alterado não foi capturado.
- **YARA-X**: NDJSON `{"path":…,"rules":[{"identifier":…}]}`; arquivo que não casa também gera linha, com `"rules":[]`; arquivo inexistente dá erro em stderr com código 0.
- **openssl x509**: `notAfter=Jan  8 01:04:22 2027 GMT` (dia com dois espaços).
- **`apt list --upgradable`**: primeira linha `Listing...` e aviso em stderr.
- **AppArmor**: sem o módulo, `aa-status --json` dá código 1 e `apparmor not present.`
