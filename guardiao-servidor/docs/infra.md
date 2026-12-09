# Infraestrutura: sistema, rede e estado

Referência dos três módulos por onde o guardião toca o mundo. Onde este arquivo
e o código divergirem, vale o código. As tabelas são tiradas dele e os testes
conferem que todo nome de `LEITURAS`, `EFEITOS` e `ROTAS` aparece aqui.

| módulo | é o único lugar de | quem usa recebe |
|---|---|---|
| `guardiao/sistema.py` | `subprocess`, sinais (`pidfd`), `sd_notify` | um `Leitor` (ler) ou um `Efeitos` (alterar) |
| `guardiao/rede.py` | `urllib`, `socket`, `http.client` | uma `Rede` |
| `guardiao/estado.py` | trava, estado, diário e fila em disco | `Trava`, `Armazem`, `Diario`, `Pedidos` |

Nenhum dos três importa outro módulo do projeto: tudo chega por parâmetro.

## 1. `guardiao/sistema.py`

### Tipos

```python
Saida(codigo, saida, erro, truncada=False, ausente=False, duracao_ms=0, esgotou=False, ok=False)
Parametro(tipo, opcoes=(), prefixos=(), minimo=0, maximo=0)
Comando(nome, binarios, argv=(), parametros={}, tempo_s=10.0, max_bytes=MEBI, entrada="",
        como_usuario=False, prioridade_baixa=False, codigos_ok=(0,), classe="leitura", ambiente=())
Primitivo(nome, classe, sinal=0)            # efeito que não é comando: sinal ou arquivo
Estado(tipo, modo, uid, gid, tamanho, mtime, inode, dispositivo)   # lstat; tipo: arquivo, pasta, link, ...
Espaco(total, livre, inodes, inodes_livres)                       # statvfs, em bytes
```

`Saida` nunca é exceção. Leia nesta ordem: `ausente` (o binário não existe na
máquina), `esgotou` (passou de `tempo_s` e foi morto), `truncada` (passou de
`max_bytes`; `saida` traz só o começo) e, por fim, `ok` (terminou sozinho, no
prazo, com código em `codigos_ok`). Nos três primeiros casos `codigo` é -1.
`saida` e `erro` são texto UTF-8 com bytes inválidos trocados; `erro` vai até
64 KiB. `ok` não quer dizer "sem achado": várias ferramentas respondem pelo
código, e os códigos aceitos estão na coluna de notas.

Erros: `ComandoNegado` (nome fora da tabela), `ParametroInvalido` (argumento
recusado, faltando ou sobrando), `EfeitoNegado(efeito, motivo)` (fora do modo,
sem validador, alvo protegido) e `IdentidadeDivergente` (o processo não é mais
o que foi visto), todos filhos de `ErroSistema`; e `CaminhoRecusado`, que é um
`OSError` (link no caminho, tipo errado, arquivo grande demais).

### `Leitor(sistema, raiz="/")`

`ler_exe(pid, inicio, max_bytes)` lê o executável de um processo pelo link do kernel
`<raiz>/proc/<pid>/exe`, que abre até binário apagado (`... (deleted)`) e memfd. `pid` inteiro
>= 1 (senão `CaminhoRecusado`). Confere o campo 22 de `/proc/<pid>/stat` com `inicio` antes e
depois da leitura (`IdentidadeDivergente` se não bater ou se o stat for ilegível); só arquivo
regular (fstat); lê no máximo `max_bytes`, como `ler`. Pid inexistente: `FileNotFoundError`. No
simulador não há ajuda própria: o teste grava `/proc/<pid>/stat` com `sim.arquivo` e faz
`/proc/<pid>/exe` ser um link com caminho REAL (no disco) para o arquivo, por exemplo
`os.symlink(str(sim.arquivo("/.exe/1/x (deleted)", b"...")), sim.caminho("/proc/1/exe"))`.

```python
rodar(nome, **args) -> Saida                               # só nomes de LEITURAS
ler(caminho, max_bytes, seguir_link=False, inicio=0) -> bytes  # até max_bytes de arquivo regular, a partir do byte `inicio`
ler_texto(caminho, max_bytes, seguir_link=False) -> str
resumo(caminho, max_bytes, seguir_link=False) -> str       # SHA-256; arquivo maior que max_bytes é recusado
listar(diretorio, limite, seguir_link=False) -> list       # nomes em ordem; peça um a mais para saber se cortou
estado(caminho, seguir_link=False) -> Estado
link(caminho) -> str                                       # alvo do link, como está gravado
mesmo_arquivo(link, caminho) -> bool                       # o link leva ao mesmo arquivo (dispositivo e inode) que está em `caminho`
ler_exe(pid, inicio, max_bytes) -> bytes                   # executável do processo por /proc/<pid>/exe (ver abaixo)
existe(caminho) -> bool                                    # False também quando há link no meio do caminho
espaco(caminho, seguir_link=False) -> Espaco
```

Os caminhos são absolutos e resolvidos dentro de `raiz`, componente por
componente. Sem `seguir_link=True`, um link no meio do caminho levanta
`CaminhoRecusado`; com ele, o link é seguido sem sair da raiz. `estado`,
`link` e `existe` olham o próprio link quando ele é o último componente. Os
métodos de arquivo levantam `OSError`; `rodar` levanta `ComandoNegado` ou
`ParametroInvalido` e, fora isso, devolve `Saida`.

### `Efeitos(sistema, permitidos, validadores=None, pastas_upload=())`

```python
permitidos -> frozenset                                    # propriedade
pastas_upload -> tuple                                     # propriedade; vem de config web.pastas_upload
rodar(nome, entrada=None, **args) -> Saida                 # efeitos que são comando
sinalizar(pid, inicio, sinal, boot_id) -> None             # sinal é o NOME do efeito: "sinal_parar", ...
mover(origem, destino, efeito, max_bytes) -> None          # efeito: "arquivo_quarentena" ou "arquivo_restaurar"
modo_arquivo(caminho, modo, efeito) -> None                # modo de 0 a 0o777
permitidos_por_modo(modo) -> frozenset                     # função do módulo
```

- `permitidos_por_modo`: `proteger` libera todos; `contencao`, só os de classe
  `desfazer`; `observar` e `parado`, nenhum; outro texto levanta `ValueError`.
  Efeito fora de `permitidos` levanta `EfeitoNegado` antes de tocar em qualquer coisa.
- `validadores` é `{nome_do_efeito: funcao(script) -> bool}`. Efeito com script
  (`nft_aplicar`, `nft_desfazer`) só roda se houver validador registrado e ele
  devolver exatamente `True`; exceção do validador também é recusa.
- `sinalizar` é o único ponto de sinal do projeto. `inicio` é o campo 22 de
  `/proc/<pid>/stat` (use `inicio_do_stat(texto)`) e `boot_id` é o de
  `/proc/sys/kernel/random/boot_id`, com hífens (o `_BOOT_ID` do journald vem
  sem hífens: quem compara normaliza). O `Sistema` abre o pidfd, confere início
  e boot e só então sinaliza. Levanta `IdentidadeDivergente` (nada enviado),
  `ProcessLookupError` (já terminou) ou `EfeitoNegado` (pid 0 ou 1, o próprio
  guardião, valores malformados).
- `mover`: quarentena só leva para dentro de `/var/lib/guardiao/quarentena/`;
  restauração só tira de lá. Só arquivo regular, sem seguir link, sem
  sobrescrever destino (`FileExistsError`); arquivo com mais de um nome (hard
  link) ou maior que `max_bytes` é recusado. Entre partições, copia com `fsync`
  e só então remove a origem.
  Além disso, a origem da quarentena e o destino da restauração têm de estar
  dentro de `pastas_upload` (regra de prefixo + `/`) e fora de
  `PASTAS_PROIBIDAS` (`/etc`, `/usr`, `/var/lib`, `/var/log`, `/var/spool`, ...);
  senão `EfeitoNegado`. Sem `pastas_upload`, nenhum arquivo entra nem sai.
  `pastas_upload` com pasta de sistema, rasa (`/var`) ou suja levanta `ValueError`.
  `principal.efeitos_do_modo` passa `cfg["web"]["pastas_upload"]`.
- `modo_arquivo` nunca liga setuid, setgid nem sticky. Com `arquivo_restaurar`,
  só em arquivo dentro de `pastas_upload` e nunca com execução ou escrita para
  grupo e outros (`modo & 0o133` tem de ser zero: 0644 e 0600 passam).

`Sistema(relogio=time.monotonic, raiz="/")` é o executor real, com
`executar(comando, args, entrada=None)`, `sinalizar(pid, inicio, sinal, boot_id)`
(aqui `sinal` é o número), `mover(origem, destino, max_bytes)` e
`modo_arquivo(caminho, modo)`. Só o ponto de montagem do programa o cria; os
demais recebem `Leitor` ou `Efeitos`.

Todo comando roda sem shell, com binário por caminho absoluto, ambiente fixo
(`LC_ALL=C` e `PATH` constante; nada é herdado), pasta de trabalho `/`, entrada
padrão fechada e sessão própria (o grupo inteiro é morto no prazo ou no teto).

Outras funções: `validar_parametros(comando, args) -> dict`,
`montar_argv(comando, args) -> tuple`, `preparar_entrada(comando, entrada)`,
`inicio_do_stat(conteudo) -> int` e
`notificar_systemd(estado, ambiente=None) -> bool` (`"READY=1"`, `"WATCHDOG=1"`,
`"STATUS=..."`; devolve `False`, sem erro, se não houver `NOTIFY_SOCKET`).

### Parâmetros

Cada parâmetro vira exatamente um elemento do argv. Nenhum valor pode começar
com `-` nem ter caractere de controle. Tipos (lista fechada, `VALIDADORES`):

| tipo | aceita |
|---|---|
| `porta` | inteiro de 1 a 65535 |
| `inteiro` | inteiro entre `minimo` e `maximo` |
| `ip` | endereço IPv4 ou IPv6, sem zona; sai na forma canônica; IPv4 mapeado (`::ffff:a.b.c.d`) vira IPv4; `0.0.0.0` e `::` recusados |
| `rede` | rede em CIDR, sem bits de host; prefixo mínimo /8 (IPv4) e /32 (IPv6) |
| `unidade` | nome de unidade do systemd com sufixo conhecido (`ssh.service`), começando por letra ou dígito, sem barra invertida |
| `usuario` | nome de conta; em comando que roda como a conta, ela tem de existir e não ter uid 0 |
| `caminho` | caminho absoluto, sem `..`, sob um dos `prefixos` |
| `repositorio` | caminho local como `caminho` (sob `prefixos`), ou remoto `ssh://usuario@host[:porta]/caminho` ou `usuario@host:caminho`: só letras, dígitos e `. _ - @ : /`, até 300 caracteres, sem começar por `-`, sem `..` |
| `cursor` | cursor do journald (`s=...;i=...`) |
| `conteiner` | identificador hexadecimal de 12 a 64 caracteres |
| `enum` | um dos valores de `opcoes` |
| `conjunto_nft` | conjunto da tabela `inet guardiao`, dentro de `opcoes` |
| `nome` | letras, números, `_`, `.` e `-`, até 64 caracteres |

Listas citadas nas tabelas:

- `SITE`: `/var/www`, `/home`, `/srv`, `/opt`, `/usr/share/wordpress`
- `REGRAS`: `/opt/guardiao`, `/etc/guardiao`, `/var/lib/guardiao`
- `SUSPEITO`: `/var/www`, `/home`, `/srv`, `/opt`, `/tmp`, `/var/tmp`, `/dev/shm`, `/run/user`, `/usr/share/wordpress`, `/var/lib/guardiao`
- `CERTIFICADO`: `/etc/letsencrypt`, `/etc/ssl`, `/etc/nginx`, `/etc/apache2`, `/etc/pki`, `/etc/haproxy`, `/etc/caddy`, `/var/lib/caddy`, `/usr/local/share/ca-certificates`, `/opt`, `/srv`, `/home`
- `REPOSITORIO`: `/mnt`, `/media`, `/srv`, `/backup`, `/backups`, `/var/backups`, `/var/lib`, `/home`, `/opt`, `/data`, `/root`
- `CONJUNTOS_IP`: `admins4`, `admins6`, `essenciais4`, `essenciais6`, `banidos4`, `banidos6`, `saida4`, `saida6`, `reputacao4`, `reputacao6`
- `CONJUNTOS_REDE`: `admins4`, `admins6`, `essenciais4`, `essenciais6`, `reputacao4`, `reputacao6`
- `CONJUNTOS_PORTA`: `portas_ssh`, `portas_tcp`, `portas_udp`
- `PROPRIEDADES_UNIDADE`: `Id`, `Names`, `Description`, `LoadState`, `ActiveState`, `SubState`, `UnitFileState`, `FragmentPath`, `DropInPaths`, `Type`, `ExecStart`, `User`, `Group`, `MainPID`, `Restart`, `NRestarts`, `ActiveEnterTimestamp`, `TriggeredBy`
- `PROPRIEDADES_SESSAO`: `Id`, `Name`, `User`, `Type`, `Class`, `State`, `Active`, `Remote`, `RemoteHost`, `RemoteUser`, `Service`, `TTY`, `Leader`, `Scope`, `Timestamp`

### `LEITURAS` (66 comandos)

Uso: `leitor.rodar("nft_elemento_ip", conjunto="banidos4", ip="203.0.113.7")`.
O código 0 é sempre aceito; a coluna de notas diz quando há outros.

| nome | comando | parâmetros | prazo, teto | notas |
|---|---|---|---|---|
| **REDE** | | | | |
| `ss_escutando` | `ss -H -l -n -t -u -p -e` | - | 10 s, 1 MiB | - |
| `ss_conexoes` | `ss -H -n -t -p state established` | - | 10 s, 4 MiB | - |
| `ip_enderecos` | `ip -j addr show` | - | 10 s, 1 MiB | - |
| `ip_rotas` | `ip -j -{familia} route show` | `familia` (enum {4, 6}) | 10 s, 1 MiB | - |
| **CONTAS** | | | | |
| `loginctl_sessoes` | `loginctl list-sessions --no-legend --no-pager` | - | 10 s, 1 MiB | - |
| `loginctl_sessao` | `loginctl show-session --no-pager --property=<PROPRIEDADES_SESSAO> {sessao}` | `sessao` (inteiro >= 1) | 10 s, 1 MiB | - |
| `who` | `who` | - | 10 s, 1 MiB | - |
| **SSH** | | | | |
| `sshd_efetivo` | `sshd -T` | - | 10 s, 1 MiB | - |
| `ssh_audit` | `ssh-audit -j -p {porta} 127.0.0.1` | `porta` (porta) | 60 s, 1 MiB | códigos 0, 2, 3 |
| **FIREWALL** | | | | |
| `nft_tudo` | `nft -j list ruleset` | - | 10 s, 8 MiB | - |
| `nft_guardiao` | `nft -j list table inet guardiao` | - | 10 s, 8 MiB | - |
| `nft_elemento_ip` | `nft get element inet guardiao {conjunto} { {ip} }` | `conjunto` (conjunto_nft CONJUNTOS_IP), `ip` (ip) | 10 s, 1 MiB | códigos 0, 1 |
| `nft_elemento_rede` | `nft get element inet guardiao {conjunto} { {rede} }` | `conjunto` (conjunto_nft CONJUNTOS_REDE), `rede` (rede) | 10 s, 1 MiB | códigos 0, 1 |
| `nft_elemento_porta` | `nft get element inet guardiao {conjunto} { {porta} }` | `conjunto` (conjunto_nft CONJUNTOS_PORTA), `porta` (porta) | 10 s, 1 MiB | códigos 0, 1 |
| `nft_elemento_protocolo` | `nft get element inet guardiao isolamento { {protocolo} }` | `protocolo` (enum {ipv4, ipv6}) | 10 s, 1 MiB | códigos 0, 1 |
| `ufw_estado` | `ufw status verbose` | - | 10 s, 1 MiB | - |
| `iptables_regras` | `iptables -S` | - | 10 s, 1 MiB | - |
| **SYSTEMD** | | | | |
| `systemctl_unidades` | `systemctl list-units --all --plain --no-legend --no-pager --type=service,socket,timer,path` | - | 10 s, 2 MiB | - |
| `systemctl_arquivos` | `systemctl list-unit-files --no-legend --no-pager --type=service,socket,timer,path` | - | 10 s, 2 MiB | - |
| `systemctl_temporizadores` | `systemctl list-timers --all --no-legend --no-pager` | - | 10 s, 1 MiB | - |
| `systemctl_mostrar` | `systemctl show --no-pager --property=<PROPRIEDADES_UNIDADE> {unidade}` | `unidade` (unidade) | 10 s, 1 MiB | - |
| `systemctl_ativo` | `systemctl is-active {unidade}` | `unidade` (unidade) | 10 s, 1 MiB | códigos 0, 3, 4 |
| `systemctl_habilitado` | `systemctl is-enabled {unidade}` | `unidade` (unidade) | 10 s, 1 MiB | códigos 0, 1, 4 |
| `timedatectl` | `timedatectl show` | - | 10 s, 1 MiB | - |
| `systemd_seguranca` | `systemd-analyze security --json=short --no-pager {unidade}` | `unidade` (unidade) | 30 s, 1 MiB | - |
| `systemd_seguranca_texto` | `systemd-analyze security --no-pager {unidade}` | `unidade` (unidade) | 30 s, 1 MiB | - |
| **JOURNALD** | | | | |
| `journal_cursor` | `journalctl -o json --no-pager -n 1 --output-fields=_BOOT_ID` | - | 10 s, 1 MiB | - |
| `journal_ssh` | `journalctl -o json --no-pager --after-cursor={cursor} -n 20000 _SYSTEMD_UNIT=ssh.service _SYSTEMD_UNIT=sshd.service` | `cursor` (cursor) | 20 s, 4 MiB | - |
| `journal_sudo` | `journalctl -o json --no-pager --after-cursor={cursor} -n 20000 _COMM=sudo` | `cursor` (cursor) | 20 s, 4 MiB | - |
| **PACOTES** | | | | |
| `apt_atualizaveis` | `apt-get -s -o Debug::NoLocking=true upgrade` | - | 120 s, 2 MiB | - |
| `dpkg_pacotes` | `dpkg-query -W -f=${Package}\t${Version}\t${Architecture}\t${db:Status-Abbrev}\n` | - | 30 s, 4 MiB | - |
| `dpkg_verificar` | `dpkg --verify` | - | 900 s, 2 MiB | códigos 0, 1; nice + ionice |
| `dpkg_dono` | `dpkg -S {arquivo}` | `arquivo` (caminho /) | 10 s, 1 MiB | códigos 0, 1 (1 = nenhum pacote é dono) |
| `needrestart` | `needrestart -b` | - | 60 s, 1 MiB | - |
| **DOCKER** | | | | |
| `docker_ids` | `docker ps -q` | - | 15 s, 1 MiB | - |
| `docker_inspecionar` | `docker inspect {id}` | `id` (conteiner) | 15 s, 2 MiB | - |
| **BANCOS** | | | | |
| `redis_ping` | `redis-cli -h 127.0.0.1 -p {porta} PING` | `porta` (porta) | 5 s, 1 MiB | - |
| `psql_hba` | `psql -XAt -c select type,database,user_name,address,netmask,auth_method,error from pg_hba_file_rules` | `usuario` (usuario) | 10 s, 1 MiB | roda como `usuario` |
| `mysql_usuarios` | `mysql -B -N -e select user,host,plugin,authentication_string='' from mysql.user` | - | 10 s, 1 MiB | - |
| **AUDITD** | | | | |
| `ausearch_isca` | `ausearch --input-logs -k guardiao_isca --format raw` | - | 60 s, 4 MiB | códigos 0, 1 |
| `ausearch_sensivel` | `ausearch --input-logs -k guardiao_sensivel --format raw` | - | 60 s, 4 MiB | códigos 0, 1 |
| `ausearch_exec_web` | `ausearch --input-logs -k guardiao_exec_web --format raw` | - | 60 s, 4 MiB | códigos 0, 1 |
| `ausearch_isca_incremental` | `ausearch --input-logs -k guardiao_isca --format raw --checkpoint /var/lib/guardiao/ausearch-isca.ponto` | - | 60 s, 4 MiB | códigos 0, 1 |
| `ausearch_sensivel_incremental` | `ausearch --input-logs -k guardiao_sensivel --format raw --checkpoint /var/lib/guardiao/ausearch-sensivel.ponto` | - | 60 s, 4 MiB | códigos 0, 1 |
| `ausearch_exec_web_incremental` | `ausearch --input-logs -k guardiao_exec_web --format raw --checkpoint /var/lib/guardiao/ausearch-exec_web.ponto` | - | 60 s, 4 MiB | códigos 0, 1 |
| `auditctl_regras` | `auditctl -l` | - | 10 s, 1 MiB | - |
| `auditctl_estado` | `auditctl -s` | - | 10 s, 1 MiB | - |
| **LYNIS** | | | | |
| `lynis_auditoria` | `lynis audit system --cronjob --report-file /var/lib/guardiao/lynis-report.dat --log-file /var/lib/guardiao/lynis.log` | - | 1800 s, 1 MiB | códigos 0, 78; nice + ionice |
| **CROWDSEC** | | | | |
| `cscli_decisoes` | `cscli decisions list -o json -l 0` | - | 30 s, 8 MiB | - |
| `cscli_alertas` | `cscli alerts list -o json --since 1h` | - | 30 s, 4 MiB | - |
| `cscli_bloqueadores` | `cscli bouncers list -o json` | - | 30 s, 1 MiB | - |
| `cscli_permitidos` | `cscli allowlists list -o json` | - | 30 s, 1 MiB | códigos 0, 1 (versão sem allowlists) |
| **FAIL2BAN** | | | | |
| `fail2ban_estado` | `fail2ban-client status` | - | 10 s, 1 MiB | - |
| `fail2ban_jaula` | `fail2ban-client status {jaula}` | `jaula` (nome) | 10 s, 1 MiB | - |
| **WORDPRESS** | | | | |
| `wp_nucleo` | `wp --path={site} core verify-checksums --include-root --format=json` | `site` (caminho SITE), `usuario` (usuario) | 120 s, 2 MiB | códigos 0, 1; roda como `usuario` |
| `wp_plugins_somas` | `wp --path={site} --skip-plugins --skip-themes plugin verify-checksums --all --format=json` | `site` (caminho SITE), `usuario` (usuario) | 300 s, 2 MiB | códigos 0, 1; roda como `usuario` |
| `wp_plugins_lista` | `wp --path={site} --skip-plugins --skip-themes plugin list --fields=name,version,update_version,status --format=json` | `site` (caminho SITE), `usuario` (usuario) | 120 s, 2 MiB | roda como `usuario` |
| **YARA** | | | | |
| `yr_arquivo` | `yr scan --output-format ndjson --threads 1 --timeout 300 {regras} {arquivo}` | `regras` (caminho REGRAS), `arquivo` (caminho SUSPEITO) | 330 s, 1 MiB | nice + ionice |
| `yr_lista` | `yr scan --output-format ndjson --threads 1 --timeout 300 --scan-list {regras} {lista}` | `regras` (caminho REGRAS), `lista` (caminho sob /var/lib/guardiao) | 900 s, 4 MiB | nice + ionice |
| **BACKUP** | | | | |
| `restic_instantaneos` | `restic --repository-file=/etc/guardiao/segredos/restic-repositorio --password-file=/etc/guardiao/segredos/restic-senha --no-lock --no-cache snapshots --json --latest 1` | - | 120 s, 1 MiB | - |
| `borg_arquivos` | `borg list --json --last 1 {repositorio}` | `repositorio` (repositorio REPOSITORIO; local ou ssh) | 120 s, 1 MiB | define BORG_PASSCOMMAND, BORG_BASE_DIR |
| **OUTROS** | | | | |
| `openssl_certificado` | `openssl x509 -noout -enddate -subject -issuer -in {arquivo}` | `arquivo` (caminho CERTIFICADO) | 10 s, 1 MiB | - |
| `find_suid` | `find {raiz} -xdev -type f ( -perm -4000 -o -perm -2000 ) -printf %m\t%U\t%G\t%s\t%p\0` | `raiz` (caminho sob /) | 900 s, 4 MiB | códigos 0, 1; nice + ionice |
| `atq` | `atq` | - | 10 s, 1 MiB | - |
| `crontab_usuario` | `crontab -l -u {usuario}` | `usuario` (usuario) | 10 s, 1 MiB | códigos 0, 1 |
| `aa_status` | `aa-status --json` | - | 10 s, 1 MiB | códigos 0, 1, 2 |

O que a captura real mostrou (detalhes em `docs/fatos-verificados.md`):

- `ss_conexoes` filtra por estado, então as linhas não trazem as colunas de protocolo e de estado.
- `ssh_audit`: código 3 é sucesso com falhas apontadas e 2, com avisos; 1 é "não conectou" (não é `ok`).
  Faz cerca de dez conexões seguidas ao sshd: a origem local tem de ficar fora das regras de banimento.
- `systemd_seguranca` (JSON) só traz os itens; a nota geral só existe em `systemd_seguranca_texto`.
- `journal_ssh` e `journal_sudo`: cursor bem formado que não existe mais devolve o diário inteiro, com
  código 0. O teto de 20000 linhas (`-n`) guarda as mais novas; o de bytes corta (`truncada`); o coletor descarta o que já viu. Em `journal_sudo` só vale a
  entrada com `_EXE=/usr/bin/sudo` (a falha de senha vem com o `_UID` de quem tentou, não com 0).
- `dpkg_verificar` sai com código 0 mesmo havendo diferenças: o achado está no texto.
- `redis_ping`: quando o servidor exige senha, `NOAUTH` sai na saída padrão com código 0.
- `psql_hba` roda como a conta do banco (em geral `postgres`), nunca como root.
- `mysql_usuarios` devolve um booleano de senha vazia na quarta coluna; o hash nunca é pedido.
- `ausearch_*` usa o formato bruto (um registro por linha, com `pid=`, `exe=`, `key=`), porque o CSV
  não traz chave, PID nem argumentos. As variantes `_incremental` usam `--checkpoint`, que NÃO foi
  confirmado na captura: até ser, prefira as simples e filtre pelo instante do último registro visto.
- `lynis_auditoria`: execução simultânea dá código 1 e nenhum relatório. O relatório fica em
  `/var/lib/guardiao/lynis-report.dat` e é lido depois pelo `Leitor`.
- `cscli_decisoes` devolve `null` quando não há decisões (versão 1.4.6).
- `fail2ban_*` dá código 255 quando o servidor não está no ar. Sem o módulo do AppArmor,
  `aa_status` dá código 1 (aceito), com `apparmor not present.`.
- `yr_arquivo` e `yr_lista`: o `yr` não tem `--cpu-limit`; a contenção é `nice`, `ionice` e uma thread.
  Arquivo que não casa também gera linha (`"rules":[]`). `yr_lista` lê um arquivo com um caminho por
  linha: grave-o com `estado.gravar_lista("/var/lib/guardiao", "yr-lista.txt", caminhos)`.
- `restic_instantaneos`: `--latest 1` devolve o último de cada grupo (máquina e caminhos), não um só.
- `borg_arquivos`: repositório desconhecido e sem cifra faz o borg perguntar `[yN]`; com a entrada
  fechada ele desiste e sai com erro.
- `find_suid` separa os registros com byte nulo e os campos com tabulação.

### `EFEITOS` (10)

| nome | classe | o que é | parâmetros | como chamar |
|---|---|---|---|---|
| `nft_aplicar` | aplicar | `nft -f -` (script pela entrada padrão) | - | `Efeitos.rodar` |
| `nft_desfazer` | desfazer | `nft -f -` (script pela entrada padrão) | - | `Efeitos.rodar` |
| `cscli_remover_decisao` | desfazer | `cscli decisions delete --ip={ip}` | `ip` (ip) | `Efeitos.rodar` |
| `loginctl_encerrar_sessao` | aplicar | `loginctl terminate-session {sessao}` | `sessao` (inteiro >= 1) | `Efeitos.rodar` |
| `sinal_parar` | aplicar | sinal SIGSTOP | - | `Efeitos.sinalizar` |
| `sinal_encerrar` | aplicar | sinal SIGTERM | - | `Efeitos.sinalizar` |
| `sinal_matar` | aplicar | sinal SIGKILL | - | `Efeitos.sinalizar` |
| `sinal_continuar` | desfazer | sinal SIGCONT | - | `Efeitos.sinalizar` |
| `arquivo_quarentena` | aplicar | mover arquivo e ajustar permissões | - | `Efeitos.mover`, `Efeitos.modo_arquivo` |
| `arquivo_restaurar` | desfazer | mover arquivo e ajustar permissões | - | `Efeitos.mover`, `Efeitos.modo_arquivo` |

`nft_aplicar` e `nft_desfazer` recebem o script inteiro em `entrada` (texto de
até 1 MiB) e o passam ao `nft -f -`, que aplica tudo ou nada.

## 2. `guardiao/rede.py`

```python
Rede(transporte=None, ollama_url="http://127.0.0.1:11434")
Rede.pedir(rota, corpo=None, segredo=None, tempo_s=None) -> Resposta
Rede.chamadas                              # deque de (rota, status ou tipo do erro), sem segredo
Resposta(status, corpo, cabecalhos)        # corpo em bytes; .dados devolve o JSON ou None
RedeErro(tipo, mensagem, rota="", status=None, detalhe="")
base_ollama(url) -> str                    # só http://<loopback>:<porta 1024 a 65535>; sem porta, 11434
transporte_urllib(metodo, url, cabecalhos, corpo, tempo_s, max_bytes, usar_proxy, relogio=time.monotonic)
```

`ROTAS` (12):

| rota | método e endereço | segredo | prazo, teto |
|---|---|---|---|
| `ollama_gerar` | POST `<ollama_url>/api/generate` | recusado | 120 s, 256 KiB |
| `ollama_versao` | GET `<ollama_url>/api/version` | recusado | 5 s, 16 KiB |
| `ollama_modelos` | GET `<ollama_url>/api/tags` | recusado | 10 s, 1 MiB |
| `ollama_carregados` | GET `<ollama_url>/api/ps` | recusado | 10 s, 1 MiB |
| `ollama_mostrar` | POST `<ollama_url>/api/show` | recusado | 15 s, 4 MiB |
| `telegram_enviar` | POST `https://api.telegram.org/bot{segredo}/sendMessage` | obrigatório | 20 s, 256 KiB |
| `telegram_atualizacoes` | POST `https://api.telegram.org/bot{segredo}/getUpdates` | obrigatório | 45 s, 2 MiB |
| `telegram_eu` | GET `https://api.telegram.org/bot{segredo}/getMe` | obrigatório | 15 s, 64 KiB |
| `batimento_ok` | GET `https://hc-ping.com/{segredo}` | obrigatório | 10 s, 16 KiB |
| `batimento_falha` | GET `https://hc-ping.com/{segredo}/fail` | obrigatório | 10 s, 16 KiB |
| `spamhaus_v4` | GET `https://www.spamhaus.org/drop/drop_v4.json` | recusado | 30 s, 8 MiB |
| `spamhaus_v6` | GET `https://www.spamhaus.org/drop/drop_v6.json` | recusado | 30 s, 8 MiB |

- Quem chama diz o nome da rota, nunca uma URL. `corpo` é um objeto que vira
  JSON (só em rota POST). `tempo_s` só encurta o prazo da rota.
- Não há novas tentativas: quem chama decide se repete, com o relógio dele.
- `RedeErro.tipo` é um de `tempo`, `http`, `conexao`, `rota`, `tamanho`, `redirecionamento`. Resposta fora de 2xx é `http`, com
  `status` e, em `detalhe`, a `description` ou o `error` do serviço (até 160
  caracteres). Redirecionamento nunca é seguido. Resposta maior que o teto é `tamanho`.
- Segredo: obrigatório no Telegram (token do bot) e no batimento (UUID),
  recusado nas outras rotas. Vai só no caminho da URL. Não aparece em mensagem,
  `repr`, causa encadeada, traceback, `Rede.chamadas` nem no corpo e nos
  cabeçalhos devolvidos (sai como `[redigido]`). Segredo fora do formato é
  recusado sem ser repetido.
- Ollama: só `http://<IP de loopback>[:porta]`, conferido com `ipaddress` a
  cada chamada (`localhost`, nomes, usuário na URL, caminho e IPv6 mapeado são
  recusados); sem porta vale 11434; nunca passa por proxy. As demais rotas são
  HTTPS fixo e respeitam o proxy do ambiente.
- `transporte` é injetável: `funcao(metodo, url, cabecalhos, corpo, tempo_s,
  max_bytes, usar_proxy) -> (status, cabecalhos, corpo)`, que levanta
  `TimeoutError` no prazo e qualquer outra exceção para falha de conexão.

## 3. `guardiao/estado.py`

Tudo na pasta de dados, com pastas 0700 e arquivos 0600. Pasta que já existe
mais aberta é apertada para 0700; pasta que é link ou de outro dono levanta
`ErroEstado`. O diário é lido sem seguir link (`O_NOFOLLOW`). Em `Pedidos`, item
rejeitado cujo nome já existe em `rejeitados/` ganha sufixo `.1`, `.2`, ...: a
fila nunca trava. O relógio é injetado:
`relogio()` devolve `datetime` com fuso.

```python
Trava(pasta, nome="guardiao.trava", esperar=False)           # with Trava(pasta): ...
Armazem(pasta, inicial, nome="estado.json")
    carregar() -> (estado, origem)                           # origem: "ok", "novo", "bak", "perdido"
    salvar(estado) -> None
Diario(pasta, registros, relogio, nome="diario", max_bytes=4 * MEBI, manter=20)
    registrar(registro, acao=None, antes=None, depois=None, motivo="", ciclo=0) -> dict
    cabeca() -> {"seq", "hash"}
    ultimos(n) -> list
    verificar(cabeca=None) -> list                           # lista de problemas; vazia: íntegro
Pedidos(pasta, relogio, comandos, max_bytes=64 * 1024)
    deixar(comando, argumentos=None, origem="cli") -> str    # devolve o id do pedido
    consumir(limite=100) -> list                             # dicts com comando, argumentos, origem, quando, id
gravar_lista(pasta, nome, linhas) -> str                     # arquivo de texto 0600; devolve o caminho
```

- `Trava`: `flock`. Quem chega depois recebe `OutraExecucao` (ou aguarda, com
  `esperar=True`). O kernel solta a trava se o processo morrer.
- `Armazem`: grava em arquivo temporário, `fsync`, `rename`, `fsync` da pasta, e
  guarda a versão anterior em `.bak`. Se `origem` estiver em
  `ORIGENS_DE_CONTENCAO` (`bak` ou `perdido`), o estado foi recuperado e quem
  chama entra em contenção. `inicial` é uma função que devolve o estado de partida.
- `Diario`: JSONL só de acréscimo; cada linha tem `seq`, `ts`, `ciclo`,
  `registro`, `acao`, `antes`, `depois`, `motivo` e `anterior` (SHA-256 da linha
  de cima; a primeira aponta para `GENESE`). `registros` é a lista fechada de
  valores de `registro`. `registrar` faz `fsync` e levanta `ErroDiario` se não
  gravar: sem intenção gravada não há efeito. Ao passar de `max_bytes` o arquivo
  vira `<nome>-000001.jsonl` e a cadeia continua no novo. Quando o giro apaga
  os arquivos mais velhos, grava antes `<nome>.ancora` (`{"seq", "anterior"}`
  da primeira linha que sobra). `verificar` acusa linha alterada, removida ou
  fora de ordem e também o início removido: a primeira linha tem de ser a
  `seq` 1 apontando para `GENESE` ou conferir com a âncora; o corte das últimas linhas só é
  detectado se a `cabeca()` tiver sido guardada fora do diário (no `Armazem`) e
  passada de volta.
- `Pedidos`: um arquivo por pedido, com nome derivado do instante e do
  conteúdo. `comandos` é a lista fechada aceita. Arquivo malformado, grande
  demais, de outro dono ou que não seja arquivo regular vai para `rejeitados/`.
- `gravar_lista`: `nome` no padrão `[a-z0-9][a-z0-9_-]*.txt`; linhas sem
  caractere de controle; gravação atômica. Serve à lista do `yr_lista`.

## 4. Simuladores (`tests/`)

Nenhum teste cria processo, manda sinal ou abre conexão. A exceção são as
classes marcadas com `REAL = True`, que usam só binários inofensivos, um
processo filho próprio ou um servidor em 127.0.0.1.

### `tests/simulador_sistema.py`

```python
sim = SistemaSimulado()                    # raiz em pasta temporária
self.addCleanup(sim.fechar)
barrar_real(self)                          # no setUp: Popen, kill e pidfd reais levantam ToqueReal

sim.programar("sshd_efetivo", "port 22\n")
sim.programar("nft_elemento_ip", codigo=1)                               # resposta geral
sim.programar("nft_elemento_ip", "achou\n", args={"ip": "203.0.113.7"})  # só para este ip
sim.programar("dpkg_verificar", esgotou=True)
sim.programar("needrestart", ausente=True)
sim.programar("who", "a\n", vezes=1)                                     # vale uma chamada
sim.programar("nft_aplicar", funcao=lambda args, entrada: "")            # calcula na hora

sim.arquivo("/etc/ssh/sshd_config", "Port 22\n", modo=0o600)
sim.pasta("/var/www"); sim.link("/etc/atalho", "/etc/ssh"); sim.permissoes("/etc/x", 0o644)
sim.processo(4242, inicio=987654)          # estado="vivo" | "parado" | "morto"; ignora_term=False
sim.falhar("sinal", PermissionError(1, "negado"))   # "sinal", "mover" ou "modo"; vale uma vez

leitor = sim.leitor()
efeitos = Efeitos(sim, permitidos_por_modo("proteger"), validadores={"nft_aplicar": lambda s: True})
efeitos.sinalizar(4242, 987654, "sinal_parar", simulador_sistema.BOOT_ID)

sim.comandos("nft_aplicar")                # chamadas de comando, na ordem (Chamada)
sim.efeitos_feitos()                       # tudo o que alterou a máquina; [] prova "zero efeitos"
sim.processos[4242].estado, sim.processos[4242].sinais
sim.conteudo("/caminho"), sim.existe("/caminho"), sim.caminho("/caminho")
```

- `SistemaSimulado` tem a mesma interface pública do `Sistema` real e valida os
  parâmetros com os mesmos validadores.
- Comando sem resposta programada devolve `Saida(ausente=True)`: a máquina
  simulada não tem ferramenta nenhuma até o teste dizer que tem.
- Respostas com `vezes` saem em fila, antes das permanentes. Entre permanentes
  vale a que tem mais `args` e, no empate, a mais nova. `funcao` devolve o texto
  da saída ou uma `Saida`. Saída maior que o `max_bytes` do comando volta
  `truncada`, como no real.
- `Chamada(tipo, nome, classe, args, entrada)`: `tipo` é `comando`, `sinal`,
  `mover` ou `modo`.
- Processos falsos: `SIGSTOP` deixa `parado`, `SIGCONT` devolve a `vivo`,
  `SIGTERM` mata (menos com `ignora_term=True`) e `SIGKILL` mata sempre. `inicio`
  ou `boot_id` diferente levanta `IdentidadeDivergente`; pid desconhecido ou
  morto, `ProcessLookupError`.
- `mover` e `modo_arquivo` agem de verdade dentro da raiz temporária, com as
  mesmas recusas do real. A quarentena fica em `sim.caminho("/var/lib/guardiao/quarentena")`.
- `ToqueReal` herda de `BaseException` para não ser engolida por um `except Exception`.

### `tests/simulador_rede.py`

```python
transporte = TransporteSimulado()
barrar_real(self)                          # urllib e socket reais levantam ToqueReal
rede = Rede(transporte=transporte)

transporte.responder("ollama_gerar", {"response": "{}"})         # dict vira JSON; bytes e str vão como estão
transporte.responder("telegram_enviar", {"ok": False, "description": "Too Many Requests"}, status=429)
transporte.responder("ollama_versao", funcao=lambda pedido: (200, {"version": "0.5.0"}))
transporte.falhar("spamhaus_v4", "tempo")                        # "tempo" ou "conexao"
transporte.redirecionar("batimento_ok", para="https://outro.exemplo/")
transporte.estourar("ollama_modelos")                            # corpo maior que o teto da rota
transporte.pedidos("telegram_enviar")      # Pedido(rota, metodo, url, cabecalhos, corpo, tempo_s, max_bytes, usar_proxy)
```

Rota sem resposta programada age como serviço fora do ar (`RedeErro` de tipo
`conexao`). `vezes=N` limita qualquer programação a N pedidos. `funcao(pedido)`
devolve o corpo ou `(status, corpo)`. `Pedido.dados` é o corpo enviado, como
JSON. `Pedido.url` contém o segredo: é onde o teste confere que ele só foi para lá.

## 5. Como acrescentar

**Uma leitura.** No bloco do domínio em `LEITURAS` (`guardiao/sistema.py`):

```python
_ler("nome_da_leitura", _bin("ferramenta", *_USR), "argumento-fixo", "{parametro}",
     parametros={"parametro": Parametro("porta")}, codigos_ok=(0, 1), tempo_s=30, max_bytes=2 * MEBI),
```

1. Nome em minúsculas com `_`; binário por caminho absoluto (`_bin` monta as alternativas).
2. Argumentos fixos como texto. Cada elemento do argv leva no máximo um
   `{parametro}`, sozinho ou colado a um prefixo fixo (`--path={site}`), e todo
   parâmetro tem um `Parametro` de tipo existente. Tipo novo entra em
   `VALIDADORES`, com teste de recusa.
3. Declare `codigos_ok` quando a ferramenta responde pelo código, e `tempo_s` e
   `max_bytes` com folga medida. Leitura não recebe entrada padrão.
4. Rode a ferramenta de verdade, guarde a saída em `tests/amostras/reais/` e
   escreva o comando exato em `test_comandos_exatos_do_anexo_g` (`tests/test_sistema.py`).
5. Acrescente a linha na tabela deste arquivo (o teste de documentação cobra).

A tabela recusa, já na importação, nome repetido, binário relativo, marcador
sem parâmetro (ou o contrário) e tipo de parâmetro desconhecido.

**Um efeito.** Em `EFEITOS`, com `Comando(..., classe="aplicar")` ou
`classe="desfazer"`, ou com `Primitivo` para sinal e arquivo. A classe decide em
que modo ele passa: se o efeito tem volta, declare também o `desfazer`, que é o
que continua permitido em contenção. Script pela entrada padrão exige
`entrada="validada"` e um validador registrado em `Efeitos`.

**Uma rota.** Em `ROTAS` (`guardiao/rede.py`), com serviço, método, caminho,
prazo e teto. Serviço novo pede a base HTTPS em `_BASES` e, se levar segredo, o
formato dele em `_SEGREDOS`. Acrescente o caso em `tests/test_rede.py` e a linha aqui.

## 6. Testes

De dentro de `guardiao-servidor`:

```
python3 -m unittest tests.test_sistema tests.test_rede tests.test_estado -v
python3 -m coverage run --source=guardiao -m unittest tests.test_sistema tests.test_rede tests.test_estado
python3 -m coverage report -m --include='guardiao/sistema.py,guardiao/rede.py,guardiao/estado.py'
```

## Fase 3: acréscimos em `principal.py`

- `principal.COMANDOS` termina em `"registrar_avaliacao"`.
- `amb.memorias`: o `Armazem` de `memoria.json` na pasta de dados (gravação atômica com cópia).
  `amb.memoria() -> dict` devolve o que está no disco agora (dict vazio se não for dict). O
  `Armazem` exige o campo `versao` (`principal.VERSAO_MEMORIA = 1`): ele vem no dict devolvido,
  inclusive quando não há arquivo (`{"versao": 1}`), e tem de continuar nele em `amb.memorias.salvar`.
- `principal.efeitos_de_ensaio(amb, validadores=None) -> Efeitos`: só para o comando `ensaio` do
  dono. Libera exatamente `nft_aplicar` e `nft_desfazer` (`principal.EFEITOS_DO_ENSAIO`) mesmo em
  `observar`, porque o ensaio é pré-requisito de `proteger` e precisa bloquear de verdade um IP de
  documentação por 1 minuto; em `parado` e `contencao` não libera nada.

Leituras novas: `cscli_permitidos`, `dpkg_dono`; `redis_ping` recebe `porta`; `borg_arquivos`
aceita repositório remoto (tipo `repositorio`); `Leitor.ler_exe` (acima).
