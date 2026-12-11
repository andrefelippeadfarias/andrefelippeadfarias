# Contratos de dados

Referência tirada do código, de `schemas/config.schema.json` e de `guardiao/catalogo/*.json`. Em caso de divergência valem o código e os catálogos; `tests/test_contratos.py` é quem confere os catálogos.

## 1. modelos.py

- `GRAVIDADES` = `('info', 'baixa', 'media', 'alta', 'critica')`
- `VEREDITOS` = `('passou', 'falhou', 'nao_se_aplica', 'erro')`
- `MODOS` = `('parado', 'observar', 'contencao', 'proteger')`
- `ORIGENS` = `('regra', 'regra+cerebro', 'dono')`
- `ORIGENS_DE_DECISAO` = `('regra', 'regra+cerebro')`
- `ORIGENS_DE_RESPOSTA` = `('modelo', 'cache')`
- `REGISTROS` = `('intencao', 'feito', 'falhou', 'incerto', 'divergente', 'desfeito', 'expirado', 'reaplicado', 'negado', 'faria', 'disjuntor', 'retomada', 'modo', 'base_aprovada')`
- `TIPOS_DE_PASSO` = `('regra', 'pergunta')`
- `GRAVIDADE_IRREVERSIVEL` = `'alta'`
- `TIPOS_DE_CAMPO` = `('str', 'int', 'float', 'bool', 'lista_str', 'lista_int', 'dict')`
- `FORMATOS` = `('caminho', 'instante', 'ip', 'duracao', 'modo', 'sha256')`
- `LIMITE_HOSTIL` = `8192`
- `LIMITE_CHAVE` = `12400`

- `class ContratoInvalido`: Dado fora do contrato. A mensagem diz onde e por quê, sem repetir texto hostil.
- `class Mapa`: dict somente leitura. Compara, itera e vira JSON como um dict comum.
- `class Lista`: list somente leitura. Compara, itera e vira JSON como uma list comum.
- `congelar(valor, onde: 'str' = 'valor')`: Cópia somente leitura de um valor JSON (dict vira Mapa, list e tuple viram Lista).
- `descongelar(valor)`: Cópia comum (dict e list alteráveis) de um valor congelado.
- `canonico(valor) -> 'str'`: JSON canônico: chaves ordenadas, sem espaços. Base das impressões e dos ids.
- `json_estrito(texto: 'str')`: Lê JSON recusando chave repetida, NaN e infinito (que o `json` aceitaria calado).
- `indice(gravidade: 'str') -> 'int'`: Posição da gravidade na escala (info = 0, critica = 4).
- `maior(*gravidades: 'str') -> 'str'`: A mais grave das gravidades dadas.
- `agravar(regra: 'str', llm: 'str | None') -> 'str'`: Gravidade final: min(max(regra, llm), regra + 1).
- `impressao(detector: 'str', entidade) -> 'str'`: 16 hex que identificam "este detector sobre esta entidade". Serve para não repetir evento.
- `chave_de(*partes) -> 'str'`: 16 hex derivados do conteúdo: chave de fato sem nome natural (linha de cron, regra de sudo, entrada de log).
- `id_evento(detector: 'str', impressao_: 'str', quando: 'str') -> 'str'`: —
- `id_acao(tipo: 'str', alvo, evento: 'str', quando: 'str') -> 'str'`: Id determinístico: a mesma ação sobre o mesmo alvo, pelo mesmo evento e instante, tem o mesmo id.
- `Fato(tipo, chave, dados, quando, fonte, hostil)`: Uma observação estruturada do servidor, feita por um coletor ou adaptador.
  - `.ref` (propriedade): Referência curta ao fato (`tipo:chave`), usada em `Evento.fatos`.
  - `.sem_hostis(self) -> 'Fato'`: O mesmo fato sem os campos hostis: a única forma que pode ir ao diário.
- `Fotografia(quando, boot_id, fatos, erros)`: O que os coletores viram num instante.
  - `.de(self, tipo: 'str') -> 'tuple'`: Fatos do tipo, ou tupla vazia.
  - `.um(self, tipo: 'str', chave: 'str | None' = None) -> 'Fato | None'`: O fato com esta chave; sem chave, o único fato do tipo. None se não houver.
  - `.coletado(self, tipo: 'str') -> 'bool'`: —
  - `.sem_hostis(self) -> 'Fotografia'`: —
- `Resultado(id, veredito, gravidade, encontrado, esperado, detalhe)`: Veredito de uma verificação do checklist. Só texto seguro: nada de campo hostil aqui.
- `Evento(id, detector, quando, gravidade, entidade, resumo, hostil, impressao, fatos)`: Algo que um detector achou. `resumo` é seguro; `hostil` é texto do invasor e nunca vai ao diário.
  - `.sem_hostis(self) -> 'Evento'`: O mesmo evento sem o texto do invasor: a única forma que pode ir ao diário.
- `novo_evento(detector: 'str', quando: 'str', gravidade: 'str', entidade: 'dict', resumo: 'dict | None' = None, hostil: 'dict | None' = None, fatos=()) -> 'Evento'`: Monta um Evento calculando a impressão e o id. É o caminho normal dos detectores.
- `Acao(id, tipo, alvo, parametros, evento, origem)`: Uma ação do catálogo fechado, já com alvo e parâmetros conferidos contra `catalogo/acoes.json`.
- `nova_acao(tipo: 'str', alvo: 'dict', parametros: 'dict | None', evento: 'str', origem: 'str', quando: 'str') -> 'Acao'`: Monta uma Acao calculando o id. `quando` é o instante do evento (ou do comando do dono).
- `montar_alvo(evento: 'Evento', tipo: 'str') -> 'dict'`: Alvo da ação `tipo` pedida pelo detector do evento, montado pela regra `alvos` do catálogo. Único caminho para tirar o alvo de um evento.
- `Decisao(evento, gravidade_regra, gravidade_final, passos, acoes, aviso, origem)`: O que o roteiro decidiu para um evento.
- `Parecer(permitida, regra, acao)`: Resposta da política para uma ação: pode ou não, e qual regra decidiu.
- `Resposta(pergunta, letra, leituras, modelo, origem, duracao_ms)`: Resposta de uma pergunta fechada. `leituras` guarda cada letra lida; `letra` é a que vale.
- `para_diario(objeto) -> 'dict'`: dict pronto para o diário: sem campos hostis quando o tipo os tem.
- `ids_do_catalogo(nome: 'str') -> 'tuple'`: Ids (ou tipos) do catálogo, na ordem do arquivo.
- `do_catalogo(nome: 'str', id_: 'str') -> 'Mapa'`: Um item do catálogo pelo id (tipo de fato, id de detector, tipo de ação, id de pergunta).
- `tipo_de_fato(tipo: 'str') -> 'Mapa'`: —
- `tipos_do_coletor(coletor: 'str') -> 'tuple'`: Tipos de fato que um coletor (ou adaptador) produz.
- `tipos_da_cadencia(cadencia: 'str') -> 'tuple'`: Tipos de fato de uma cadência do vigia (`rapida`, `media`, `lenta`, `diaria`, `noturna`).
- `problemas_do_fato(fato: 'Fato') -> 'list[str]'`: O que no fato foge de `catalogo/fatos.json`; lista vazia se está tudo certo.
- `validar_fato(fato: 'Fato') -> 'None'`: Levanta ContratoInvalido, com todos os problemas, se o fato foge do catálogo.
- `novo_fato(tipo: 'str', chave: 'str', dados: 'dict', quando: 'str') -> 'Fato'`: Monta um Fato pelo catálogo: preenche `fonte` e `hostil` e confere tudo.
- `validar_fotografia(foto: 'Fotografia') -> 'None'`: Confere todos os fatos e os tipos citados em `erros` contra o catálogo.

## 2. tempo.py, higiene.py, segredos.py


### tempo.py

- `FORMATO` = `'%Y-%m-%dT%H:%M:%SZ'`
- `TETO_S` = `604800`
- `agora() -> 'datetime'`: Relógio de verdade, em UTC. Único ponto do projeto que lê a hora do sistema.
- `iso(instante: 'datetime') -> 'str'`: Instante com fuso -> texto canônico em UTC, com precisão de segundo.
- `valido(texto) -> 'bool'`: O texto está na forma canônica e é uma data que existe?
- `ler(texto) -> 'datetime | None'`: ISO 8601 com fuso (Z ou deslocamento, com ou sem fração) -> datetime em UTC.
- `de_epoch(segundos) -> 'datetime'`: Segundos desde 1970 (inteiro ou fração) -> datetime em UTC.
- `epoch(instante) -> 'int'`: Instante (datetime com fuso ou texto canônico) -> segundos inteiros desde 1970.
- `formatar(instante, fuso_utc: 'int' = 0) -> 'str'`: Texto para o dono ler: `09/12/2026 14:30`, no fuso pedido (horas em relação ao UTC).
- `idade(desde, agora_) -> 'int'`: Segundos entre `desde` e `agora_`. Instante no futuro conta como zero.
- `duracao_valida(nome) -> 'bool'`: —
- `segundos(nome: 'str') -> 'int'`: Duração da lista fixa -> segundos. Fora da lista é erro, nunca um palpite.
- `para_nft(nome: 'str') -> 'str'`: Duração da lista fixa na forma que o `nft` escreve em `timeout`.
- `nft_restante(restam_s: 'int') -> 'str'`: Tempo restante em segundos na forma do `nft` (ex.: `3540s`), para reaplicar bloqueio.
- `expira(desde, duracao_s: 'int') -> 'datetime'`: Instante em que vence um prazo de `duracao_s` segundos contado de `desde`.
- `restante(desde, duracao_s: 'int', agora_) -> 'int'`: Segundos que faltam para o prazo vencer; zero se já venceu.
- `class Rajada`: Rajada(inicio, fim, quantidade)
- `rajadas(instantes: 'Iterable', janela_s: 'int', minimo: 'int') -> 'list[Rajada]'`: Grupos de `minimo` ou mais instantes dentro de uma janela deslizante de `janela_s`.

### higiene.py

- `LIMITE_PADRAO` = `400`
- `LIMITE_SEGURO` = `2000`
- `MASCARA` = `'***'`
- `ROTULO` = `'texto do invasor'`
- `MARCADORES` = `('^', '~', '|', '¦', '§', '¤', '¬', '°', '•', '†', '‡', '¶')`
- `TAMANHO_MAX_CAMINHO` = `12288`
- `ALCANCES` = `('loopback', 'privada', 'publica', 'todas')`
- `ALCANCES_PUBLICOS` = `('publica', 'todas')`
- `truncar(texto, limite: 'int' = 400) -> 'str'`: Corta em `limite` caracteres; o corte fica visível com reticências.
- `limpar(texto, limite: 'int | None' = 400) -> 'str'`: Tira controles e invisíveis (zero-width, bidi), une os espaços e corta em `limite`.
- `texto_seguro(texto, limite: 'int' = 2000) -> 'bool'`: Texto que pode ir ao diário e à tela como está: sem controles nem invisíveis, de tamanho limitado.
- `mascarar_segredos(texto) -> 'str'`: Troca por `***` o que parece senha, token ou chave. Roda antes de qualquer saída da máquina.
- `desarmar(texto) -> 'str'`: Tira do texto o que o Telegram transformaria em link, menção, comando ou formatação.
- `rotular(texto, limite: 'int' = 400) -> 'str'`: Texto hostil pronto para o alerta: limpo, sem segredos, cortado, desarmado e com rótulo.
- `DadoMarcado(texto, marcador, abre, fecha)`: Dado hostil pronto para o fim do prompt. `texto` já vem com o marcador no lugar dos espaços.
  - `.bloco` (propriedade): —
- `marcar_dado(texto, sorteio: 'Callable[[int], int]', limite: 'int' = 400) -> 'DadoMarcado'`: Marcação de dados: espaços trocados por um marcador sorteado, entre delimitadores sorteados.
- `padrao_de_injecao(texto) -> 'str | None'`: Nome do primeiro padrão de injeção de prompt encontrado, ou None.
- `parece_injecao(texto) -> 'bool'`: —
- `codificar(texto) -> 'str'`: Forma segura e reversível de um nome: só ASCII comum; o resto vira `%XX` (bytes em UTF-8).
- `decodificar(codificado: 'str') -> 'str'`: Desfaz `codificar`. Bytes que não são UTF-8 voltam como o sistema de arquivos os entrega.
- `e_caminho(texto) -> 'bool'`: O texto é um caminho absoluto na forma codificada canônica?
- `caminho_seguro(caminho) -> 'str'`: Caminho absoluto do disco -> forma codificada que circula em fatos, eventos, ações e diário.
- `caminho_real(seguro: 'str') -> 'str'`: Forma codificada -> caminho de verdade, só na hora de tocar o disco.
- `ip_canonico(texto) -> 'str | None'`: Forma única de um IP (IPv6 comprimido; IPv4 mapeado vira IPv4), ou None se não for IP.
- `rede_canonica(texto, estrita: 'bool' = True) -> 'str | None'`: Forma única de um prefixo (`203.0.113.0/24`); IP sozinho vira /32 ou /128. IPv4 mapeado (`::ffff:a.b.c.d`) vira a forma IPv4; mapeado mais largo que /96 é recusado.
- `alcance(ip_texto) -> 'str'`: De onde um endereço de escuta ou de destino é alcançável: loopback, privada, publica ou todas.

### segredos.py

- `MASCARA` = `'***'`
- `TAMANHO_MAX` = `4096`
- `class SegredoInvalido`: Arquivo de segredo ausente, com dono ou permissão errados, ou com conteúdo inválido.
- `class Segredo`: Guarda um valor sem deixá-lo vazar por `repr`, `str`, formatação ou serialização.
  - `.revelar(self) -> 'str'`: O valor de verdade. Use só no ponto em que ele sai para o destino certo.
- `ler_segredo(caminho, uid_dono: 'int' = 0, tamanho_max: 'int' = 4096) -> 'Segredo'`: Lê um segredo de arquivo, recusando qualquer coisa fora do combinado.
- `redigir(texto, segredos: 'Iterable') -> 'str'`: Troca por `***` cada segredo que aparecer em `texto` (mensagem de erro, URL, linha de log).

## 3. config.json

Tudo é opcional; o padrão vale quando a chave falta. Regras cruzadas: prazos de bloqueio crescentes, cadências crescentes, `proteger` exige administrador e Telegram, backup com ferramenta exige repositório, pastas de upload fora das pastas de sistema.

| Chave | Tipo | Faixa ou valores | Padrão |
|---|---|---|---|
| `versao` | integer | 1 a 1 | `1` |
| `modo_inicial` | string | observar, proteger | `"observar"` |
| `fuso_utc` | integer | -12 a 14 | `-3` |
| `administradores.ips` | array | 0 a 64 itens; cada `^([0-9.]{7,15}(/([89]\|[12][0-9]\|3[0-2]))?\|[0-9A-Fa-f.]*:[0-9A-Fa-f:.]*(/(3[2-9]\|[4-9][0-9]\|1[01][0-9]\|12[0-8]))?)$` | `[]` |
| `administradores.usuarios` | array | 0 a 32 itens; cada `^[A-Za-z0-9_][A-Za-z0-9_.@-]{0,63}$` | `[]` |
| `administradores.aprender_por_chave` | boolean | — | `true` |
| `administradores.validade_aprendido_dias` | integer | 1 a 90 | `30` |
| `ssh.portas` | array | 1 a 8 itens; cada 1 a 65535 | `[22]` |
| `ssh.limiar_falhas` | integer | 3 a 30 | `8` |
| `ssh.janela_s` | integer | 60 a 3600 | `600` |
| `ssh.limiar_distribuida` | integer | 5 a 500 | `30` |
| `bloqueio.primeiro` | string | 1min, 5min, 15min, 30min, 1h, 2h, 6h, 12h, 24h | `"1h"` |
| `bloqueio.segundo` | string | 1min, 5min, 15min, 30min, 1h, 2h, 6h, 12h, 24h, 2d, 3d, 7d | `"24h"` |
| `bloqueio.teto` | string | 1min, 5min, 15min, 30min, 1h, 2h, 6h, 12h, 24h, 2d, 3d, 7d | `"7d"` |
| `tetos.bloqueios_hora` | integer | 1 a 300 | `60` |
| `tetos.desbloqueios_hora` | integer | 1 a 600 | `120` |
| `tetos.fechamentos_hora` | integer | 1 a 30 | `10` |
| `tetos.saidas_hora` | integer | 1 a 60 | `20` |
| `tetos.congelamentos_hora` | integer | 1 a 30 | `10` |
| `tetos.encerramentos_hora` | integer | 1 a 20 | `5` |
| `tetos.sessoes_hora` | integer | 1 a 20 | `5` |
| `tetos.evidencias_hora` | integer | 1 a 60 | `20` |
| `tetos.alertas_hora` | integer | 1 a 120 | `30` |
| `tetos.recriacoes_hora` | integer | 1 a 12 | `6` |
| `ollama.ligado` | boolean | — | `true` |
| `ollama.url` | string | `^http://(127\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}\|\[::1\])(:[0-9]{1,5})?/?$` | `"http://127.0.0.1:11434"` |
| `ollama.modelo` | string | `^[A-Za-z0-9][A-Za-z0-9._/:-]{0,119}$` | `"qwen3:4b"` |
| `ollama.digest` | string | `^([0-9a-f]{64})?$` | `""` |
| `ollama.uid` | integer/null | 1 a 65533 | `null` |
| `ollama.uids_extras` | array | 0 a 16 itens; cada 1 a 65533 | `[]` |
| `ollama.orcamento_hora` | integer | 1 a 240 | `120` |
| `ollama.fila` | integer | 1 a 200 | `50` |
| `ollama.tempo_limite_s` | integer | 5 a 120 | `60` |
| `ollama.tempo_conexao_s` | integer | 1 a 10 | `3` |
| `telegram.id_dono` | integer/null | 1 a 9999999999999 | `null` |
| `telegram.arquivo_token` | string | `^/[A-Za-z0-9._@%+=:,~/ -]{0,1023}$` | `"/etc/guardiao/segredos/telegram"` |
| `telegram.tempo_limite_s` | integer | 5 a 60 | `20` |
| `web.pastas_upload` | array | 0 a 64 itens; cada `^/[A-Za-z0-9._@%+=:,~/ -]{0,1023}$`; nunca dentro de `config.PASTAS_PROIBIDAS` (sistema, /var/lib, /var/log, /var/spool, /var/backups, /var/cache, /var/mail) | `[]` |
| `web.sites_wordpress` | array | 0 a 32 itens; objetos {caminho, usuario} | `[]` |
| `web.logs` | array | 0 a 32 itens; cada `^/[A-Za-z0-9._@%+=:,~/ -]{0,1023}$` | `[]` |
| `web.usuarios_web` | array | 0 a 16 itens; cada `^[A-Za-z0-9_][A-Za-z0-9_.@-]{0,63}$` | `["www-data"]` |
| `web.comandos_aceitos` | array | 0 a 16 itens, sem repetição; cada `^/[A-Za-z0-9._/+-]{1,254}$`, sem `..`; programas que o servidor web pode chamar por `sh -c` sem alarme (DAU-02, DPR-06) | `["/usr/sbin/sendmail"]` |
| `web.cdn_redes` | array | 0 a 64 itens, sem repetição; cada IP ou prefixo (bits de máquina são zerados) não mais largo que /8 (IPv4) ou /16 (IPv6); faixas da CDN ou do proxy na frente do site: lista de reputação que toque nelas é recusada inteira (além das faixas públicas da Cloudflare, já embutidas) | `[]` |
| `web.bloqueio_automatico` | boolean | — | `false` |
| `web.limiar_erros` | integer | 20 a 5000 | `100` |
| `web.janela_s` | integer | 60 a 3600 | `300` |
| `docker.privilegiados_permitidos` | array | 0 a 32 itens; cada `^[A-Za-z0-9_][A-Za-z0-9_.@-]{0,63}$` | `[]` |
| `docker.sock_permitido` | array | 0 a 32 itens; cada `^[A-Za-z0-9_][A-Za-z0-9_.@-]{0,63}$` | `[]` |
| `bancos.redis_portas` | array | 0 a 8 itens; cada 1 a 65535 | `[6379]` |
| `bancos.postgres` | boolean | — | `true` |
| `bancos.mysql` | boolean | — | `true` |
| `adaptadores.auditd` | boolean | — | `true` |
| `adaptadores.lynis` | boolean | — | `true` |
| `adaptadores.crowdsec` | boolean | — | `true` |
| `adaptadores.fail2ban` | boolean | — | `true` |
| `adaptadores.wpcli` | boolean | — | `true` |
| `adaptadores.yarax` | boolean | — | `true` |
| `adaptadores.ssh_audit` | boolean | — | `true` |
| `adaptadores.docker` | boolean | — | `true` |
| `adaptadores.bancos` | boolean | — | `true` |
| `adaptadores.backup` | boolean | — | `false` |
| `adaptadores.reputacao` | boolean | — | `false` |
| `adaptadores.batimento` | boolean | — | `false` |
| `iscas.arquivos` | array | 0 a 32 itens; cada `^/[A-Za-z0-9._@%+=:,~/ -]{0,1023}$` | `[]` |
| `iscas.excecoes` | array | 0 a 16 itens; cada `^/[A-Za-z0-9._@%+=:,~/ -]{0,1023}$` | `[]` |
| `backup.ferramenta` | string | nenhuma, restic, borg | `"nenhuma"` |
| `backup.repositorio` | string | `^[A-Za-z0-9._@%+=:,~/-]{0,500}$` | `""` |
| `backup.arquivo_senha` | string | `^(/[A-Za-z0-9._@%+=:,~/ -]{0,1023})?$` | `""` |
| `backup.idade_max_h` | integer | 1 a 168 | `26` |
| `reputacao.idade_max_h` | integer | 24 a 168 | `72` |
| `batimento.arquivo_url` | string | `^/[A-Za-z0-9._@%+=:,~/ -]{0,1023}$` | `"/etc/guardiao/segredos/batimento"` |
| `batimento.intervalo_s` | integer | 30 a 3600 | `60` |
| `essenciais.dns` | array | 0 a 8 itens; cada `^[0-9A-Fa-f:.]{2,45}$` | `[]` |
| `essenciais.gateway` | array | 0 a 4 itens; cada `^[0-9A-Fa-f:.]{2,45}$` | `[]` |
| `essenciais.extras` | array | 0 a 32 itens; cada `^([0-9.]{7,15}(/([89]\|[12][0-9]\|3[0-2]))?\|[0-9A-Fa-f.]*:[0-9A-Fa-f:.]*(/(3[2-9]\|[4-9][0-9]\|1[01][0-9]\|12[0-8]))?)$` | `[]` |
| `protegidos.unidades` | array | 0 a 64 itens; cada `^[A-Za-z0-9_.@:-]{1,240}\.service$` | `[]` |
| `protegidos.executaveis` | array | 0 a 64 itens; cada `^/[A-Za-z0-9._@%+=:,~/ -]{0,1023}$` | `[]` |
| `quarentena.tamanho_max_mb` | integer | 1 a 50 | `50` |
| `quarentena.teto_hora` | integer | 1 a 60 | `20` |
| `isolamento.max_min` | integer | 1 a 60 | `60` |
| `congelamento.prazo` | string | 15min, 30min, 1h, 2h, 6h, 12h, 24h; por quanto tempo um processo fica congelado antes de voltar a rodar sozinho | `"1h"` |
| `dados.pasta` | string | `^/[A-Za-z0-9._@%+=:,~/ -]{0,1023}$` | `"/var/lib/guardiao"` |
| `vigia.rapida_s` | integer | 5 a 60 | `10` |
| `vigia.media_s` | integer | 30 a 600 | `60` |
| `vigia.lenta_s` | integer | 300 a 3600 | `900` |
| `vigia.hora_diaria` | integer | 0 a 23 | `6` |
| `disco.uso_max_pct` | integer | 50 a 99 | `90` |
| `registros.max_linhas_ciclo` | integer | 100 a 50000 | `5000` |
| `registros.enxurrada_por_min` | integer | 100 a 100000 | `3000` |
| `arquivos.criticos_extras` | array | 0 a 64 itens; cada `^/[A-Za-z0-9._@%+=:,~/ -]{0,1023}$` | `[]` |
| `arquivos.certificados` | array | 0 a 32 itens; cada `^/[A-Za-z0-9._@%+=:,~/ -]{0,1023}$` | `[]` |
| `arquivos.aviso_certificado_dias` | integer | 1 a 60 | `14` |

## 4. Tipos de fato

Campo com `?` aceita nulo; com `*` é opcional. Formatos: caminho, instante, ip, duracao, modo, sha256.

| Tipo | Coletor | Chave | Campos | Hostis |
|---|---|---|---|---|
| `maquina` | maquina | maquina | boot_id: str; hostname: str; kernel: str; arquitetura: str; distro_id: str; distro_versao: str; distro_nome: str; boot_em: instante; ligado_s: int; cpus: int; carga_1m: float; mem_total_kb: int; mem_disponivel_kb: int; swap_total_kb: int; swap_livre_kb: int; reinicio_pendente: bool | — |
| `relogio` | maquina | relogio | sincronizado: bool; ntp_ligado: bool; fuso: str; servico: str? | — |
| `disco` | maquina | ponto de montagem (caminho codificado) | montagem: caminho; dispositivo: str; tipo_fs: str; total_kb: int; livre_kb: int; uso_pct: int; inodes_uso_pct: int?; somente_leitura: bool | — |
| `montagem` | maquina | caminho consultado | caminho: caminho; separada: bool; tipo_fs: str?; opcoes: lista_str; noexec: bool; nosuid: bool; nodev: bool | — |
| `sysctl` | maquina | nome do sysctl com pontos | nome: str; valor: str; inteiro: int? | — |
| `escuta` | rede_local | <proto>/<endereco>/<porta>, ex.: tcp/0.0.0.0/22 | proto: str; endereco: ip; porta: int; alcance: str; pid: int?; inicio: int?; exe: caminho?; unidade: str?; uid: int? | — |
| `interface` | rede_local | nome da interface | nome: str; ativa: bool; loopback: bool; enderecos: lista_str; redes: lista_str | — |
| `rota_padrao` | rede_local | ipv4 ou ipv6 | familia: str; gateway: ip; interface: str | — |
| `dns` | rede_local | dns | servidores: lista_str; origem: str | — |
| `conexao_saida` | rede_local | <pid>/<proto>/<ip_remoto>/<porta_remota> | pid: int; inicio: int?; exe: caminho?; proto: str; ip_remoto: ip; porta_remota: int; alcance_remoto: str; conexoes: int | — |
| `processo` | processos | <pid>-<inicio>, ex.: 4211-1893345 | pid: int; ppid: int; inicio: int; uid: int; euid: int; usuario: str?; exe: caminho?; exe_apagado: bool; exe_em_memoria: bool; comm: str; cmdline: str?; cwd: caminho?; unidade: str?; cgroup: str?; em_conteiner: bool; exe_confere: bool; fd0: str; fd1: str; fd2: str; thread_de_kernel: bool; estado: str; cpu_ticks: int; cpu_pct: float?; mem_kb: int | comm, cmdline |
| `sessao` | sessoes | id da sessão no loginctl | id: str; usuario: str; uid: int; terminal: str?; ip_origem: ip?; remota: bool; tipo: str; servico: str?; classe: str; estado: str; desde: instante; lider_pid: int? | — |
| `usuario` | contas | nome da conta | nome: str; uid: int; gid: int; shell: str; home: caminho?; home_modo: modo?; shell_de_login: bool; de_sistema: bool; senha_estado: str; senha_algoritmo: str?; senha_dias: int? | — |
| `grupo_privilegiado` | contas | nome do grupo | nome: str; gid: int; membros: lista_str | — |
| `sudo_regra` | contas | 16 hex de modelos.chave_de(...) sobre (arquivo, quem, como, comandos, nopasswd) | arquivo: caminho; linha: int; quem: str; como: str?; comandos: str; nopasswd: bool; tudo: bool | — |
| `ssh_servico` | ssh | ssh_servico | ativo: bool; unidade: str?; por_soquete: bool; portas: lista_int; enderecos: lista_str; versao: str? | — |
| `sshd_opcao` | ssh | nome da opção em minúsculas, ex.: permitrootlogin | nome: str; valor: str; valores: lista_str | — |
| `chave_autorizada` | ssh | <usuario>/<impressao> | usuario: str; arquivo: caminho; impressao: str; tipo: str; bits: int?; opcoes: lista_str; modo: modo; dono_uid: int | — |
| `chave_servidor` | ssh | caminho da chave privada | caminho: caminho; tipo: str?; bits: int?; modo: modo; uid: int; gid: int | — |
| `agendamento` | agendamentos | 16 hex de modelos.chave_de(...) sobre (origem, arquivo, usuario, horario, comando ou sha256) | origem: str; arquivo: caminho?; usuario: str?; horario: str?; comando: str?; sha256: sha256? | comando |
| `unidade_systemd` | agendamentos | nome da unidade, ex.: foo.service | nome: str; tipo: str; caminho: caminho?; origem: str; estado_arquivo: str; habilitada: bool; ativa: bool; exec_start: str?; usuario: str?; dispara: str?; modo: modo?; uid: int?; sha256: sha256?; modificado_em: instante? | exec_start |
| `arquivo_inicializacao` | agendamentos | caminho do arquivo | caminho: caminho; classe: str; usuario: str?; sha256: sha256?; tamanho: int; modo: modo; uid: int; executavel: bool; modificado_em: instante | — |
| `arquivo_critico` | arquivos | caminho | caminho: caminho; existe: bool; papel: str; tipo: str?; sha256: sha256?; modo: modo?; uid: int?; gid: int?; tamanho: int?; modificado_em: instante? | — |
| `suid` | arquivos | caminho | caminho: caminho; modo: modo; uid: int; gid: int; suid: bool; sgid: bool; de_pacote: bool?; sha256: sha256? | — |
| `upload_suspeito` | arquivos | caminho | pasta: caminho; caminho: caminho; nome: str; classe: str; executavel: bool; tamanho: int; uid: int; modo: modo; modificado_em: instante; sha256: sha256?; amostra: str? (opcional) | nome, amostra |
| `arquivo_log` | arquivos | caminho | caminho: caminho; tamanho: int; inode: int; modo: modo; uid: int; gid: int; modificado_em: instante | — |
| `web_exposto` | arquivos | caminho | site: caminho; caminho: caminho; classe: str; tamanho: int; modo: modo; uid: int; legivel_por_outros: bool | — |
| `wp_config` | arquivos | caminho | site: caminho; caminho: caminho; modo: modo; uid: int; gid: int; legivel_por_outros: bool; edicao_desligada: bool?; depuracao_ligada: bool? | — |
| `certificado` | arquivos | caminho do certificado | caminho: caminho; sujeito: str; emissor: str; nomes: lista_str; inicio: instante; fim: instante; dias_restantes: int; autoassinado: bool; chave_caminho: caminho?; chave_modo: modo? | — |
| `firewall` | firewall | firewall | ufw_instalado: bool; ufw_ativo: bool?; ufw_entrada: str?; ufw_saida: str?; ufw_registro: bool?; ufw_ipv6: bool?; nft_disponivel: bool; tabelas: lista_str; entrada_padrao: str | — |
| `ufw_regra` | firewall | 16 hex de modelos.chave_de(...) sobre a linha da regra | para: str; acao: str; direcao: str; de: str; qualquer_origem: bool; portas: lista_str; proto: str; interface: str?; ipv6: bool | — |
| `tabela_guardiao` | firewall | tabela_guardiao | presente: bool; cadeias: lista_str; conjuntos: lista_str; regras: int; elementos: dict | — |
| `nft_elemento` | firewall | <conjunto>/<elemento> | conjunto: str; elemento: str; prazo_s: int?; restante_s: int? | — |
| `pacotes` | pacotes | pacotes | pendentes: int; pendentes_seguranca: int; lista_seguranca: lista_str; automaticas_instaladas: bool; automaticas_ligadas: bool; idade_lista_h: int?; reinicio_pendente: bool; needrestart: bool; kernel_pendente: bool?; servicos_pendentes: lista_str | — |
| `pacote` | pacotes | nome do pacote | nome: str; instalado: bool; versao: str? | — |
| `pacote_alterado` | pacotes | caminho | caminho: caminho; pacote: str?; marcas: str; soma_difere: bool | — |
| `servico` | servicos | nome da unidade, ex.: nginx.service | nome: str; carga: str; estado: str; sub: str; habilitada: bool?; falhou: bool; pid: int?; usuario: str? | — |
| `servico_exposicao` | servicos | nome da unidade | nome: str; nota: float; classificacao: str | — |
| `protecao` | servicos | nome fixo da proteção | nome: str; instalada: bool; ativa: bool; habilitada: bool?; unidade: str? | — |
| `apparmor` | servicos | apparmor | disponivel: bool; ativo: bool; perfis_impostos: int; perfis_reclamar: int; processos_confinados: int; processos_sem_perfil: int | — |
| `ollama` | ollama | ollama | instalado: bool; ativo: bool; responde: bool; versao: str?; enderecos: lista_str; porta: int?; alcance: str?; uid: int?; unidade: str?; variaveis: dict; exe: caminho?; exe_sha256: sha256? | — |
| `ollama_modelo` | ollama | nome do modelo, ex.: qwen3:4b | nome: str; digest: sha256; tamanho: int; carregado: bool; modificado_em: instante? | — |
| `ssh_falha` | diario_sistema | 16 hex de modelos.chave_de(...) sobre o cursor da entrada do journald | classe: str; usuario: str?; usuario_existe: bool?; ip: ip; porta: int?; metodo: str; pid: int | usuario |
| `ssh_entrada` | diario_sistema | 16 hex de modelos.chave_de(...) sobre o cursor da entrada do journald | usuario: str; ip: ip; porta: int?; metodo: str; impressao_chave: str?; tipo_chave: str?; pid: int | — |
| `sudo_uso` | diario_sistema | 16 hex de modelos.chave_de(...) sobre o cursor da entrada do journald | usuario: str; como: str?; comando: str?; pasta: str?; terminal: str?; sucesso: bool; classe: str; pid: int? | comando, pasta |
| `sessao_evento` | diario_sistema | 16 hex de modelos.chave_de(...) sobre o cursor da entrada do journald | acao: str; usuario: str; servico: str; por: str?; pid: int? | — |
| `reinicio` | diario_sistema | boot_id do novo boot | boot_id: str; boot_anterior: str? | — |
| `journal_estado` | diario_sistema | journal_estado | lidas: int; aceitas: int; recusadas: int; descartadas: int; intervalo_s: int; cursor_perdido: bool; persistente: bool? | — |
| `web_ip` | web_logs | <ip>/<epoch do fim da janela> | ip: ip; janela_s: int; inicio: instante; fim: instante; total: int; s2xx: int; s3xx: int; s4xx: int; s5xx: int; negados: int; nao_encontrados: int; wp_login: int; xmlrpc: int; posts: int; caminhos_distintos: int; caminho: str?; agente: str? | caminho, agente |
| `web_log` | web_logs | caminho do log | caminho: caminho; inode: int; tamanho: int; posicao: int; linhas: int; invalidas: int; descartadas: int; rotacionou: bool | — |
| `auditd` | auditd | auditd | estado: str; versao: str?; habilitado: int?; regras: int?; regras_guardiao: int?; chaves: lista_str; perdidos: int? | — |
| `audit_isca` | auditd | 16 hex de modelos.chave_de(...) sobre (data, hora, serie) | caminho: caminho; serie: int; chave_regra: str; sucesso: bool; usuario: str?; uid: int?; auid: int?; pid: int?; ppid: int?; exe: caminho?; comm: str? | comm |
| `audit_exec_web` | auditd | 16 hex de modelos.chave_de(...) sobre (data, hora, serie) | serie: int; chave_regra: str; sucesso: bool; usuario: str?; uid: int?; auid: int?; pid: int?; ppid: int?; exe: caminho?; comm: str?; comando: str?; pasta: caminho? | comm, comando |
| `audit_sensivel` | auditd | 16 hex de modelos.chave_de(...) sobre (data, hora, serie) | caminho: caminho; operacao: str?; serie: int; chave_regra: str; sucesso: bool; usuario: str?; uid: int?; auid: int?; pid: int?; ppid: int?; exe: caminho?; comm: str? | comm |
| `lynis` | lynis | lynis | estado: str; versao: str?; executado_em: instante?; indice: int?; avisos: int?; sugestoes: int?; testes: int? | — |
| `lynis_achado` | lynis | 16 hex de modelos.chave_de(...) sobre (classe, teste, texto) | classe: str; teste: str; texto: str; detalhe: str? | — |
| `crowdsec` | crowdsec | crowdsec | estado: str; versao: str?; bloqueadores: lista_str; bloqueador_ativo: bool?; decisoes: int?; alertas_1h: int?; permitidos: lista_str? | — |
| `crowdsec_decisao` | crowdsec | id da decisão | id: int; valor: str; escopo: str; tipo: str; origem: str; cenario: str; restante_s: int? | — |
| `fail2ban` | fail2ban | fail2ban | estado: str; versao: str?; jaulas: lista_str | — |
| `fail2ban_jaula` | fail2ban | nome da jaula | nome: str; falhas_atuais: int; falhas_total: int; banidos_atuais: int; banidos_total: int; ips: lista_str | — |
| `wpcli` | wpcli | wpcli | estado: str; versao: str?; sites: int | — |
| `wp_site` | wpcli | caminho do site | caminho: caminho; usuario: str; verificado: bool; erro: str?; versao: str?; nucleo_ok: bool?; alterados: int; estranhos: int; plugins: int; plugins_desatualizados: int; plugins_alterados: int; plugins_sem_soma: int | — |
| `wp_arquivo` | wpcli | caminho absoluto do arquivo | site: caminho; caminho: caminho; classe: str; origem: str; plugin: str?; amostra: str? (opcional) | amostra |
| `wp_plugin` | wpcli | <16 hex de modelos.chave_de(site)>/<nome> | site: caminho; nome: str; versao: str?; atualizacao: str?; estado: str; soma: str | — |
| `yarax` | yarax | yarax | estado: str; versao: str?; regras: int?; varridos: int?; executado_em: instante? | — |
| `yara_achado` | yarax | 16 hex de modelos.chave_de(...) sobre (arquivo, regra) | arquivo: caminho; regra: str; espaco: str?; marcas: lista_str; amostra: str? (opcional) | amostra |
| `ssh_audit` | ssh_audit | ssh_audit | estado: str; versao: str?; porta: int?; programa: str?; fracos_kex: lista_str; fracos_chave: lista_str; fracos_cifra: lista_str; fracos_mac: lista_str; cves: lista_str | — |
| `backup` | backup | backup | estado: str; ferramenta: str; ultimo: instante?; idade_h: int?; copias: int?; remoto: bool? | — |
| `reputacao` | reputacao | reputacao | estado: str; atualizada_em: instante?; idade_h: int?; redes_v4: int?; redes_v6: int?; carregada: bool? | — |
| `batimento` | batimento | batimento | estado: str; ultimo_sinal: instante?; ultimo_ok: bool?; falhas_seguidas: int? | — |
| `docker` | docker | docker | estado: str; versao: str?; conteineres: int?; soquete_modo: modo?; soquete_gid: int?; api_tcp: bool? | — |
| `conteiner` | docker | 12 primeiros hex do id | id: str; nome: str; imagem: str; rodando: bool; privilegiado: bool; capacidades: lista_str; modo_pid: str; modo_rede: str; montagens: lista_str; docker_sock: bool; publicadas: lista_str; opcoes_seguranca: lista_str; usuario: str; somente_leitura: bool; criado_em: instante? | — |
| `bancos` | bancos | bancos | estado: str; redis: str; postgres: str; mysql: str | — |
| `redis` | bancos | <endereco>/<porta> | endereco: ip; porta: int; responde: bool; exige_senha: bool? | — |
| `pg_hba_regra` | bancos | 16 hex de modelos.chave_de(...) sobre a regra | tipo: str; banco: str; usuario: str; endereco: str?; mascara: str?; metodo: str; confia: bool; de_rede: bool | — |
| `mysql_conta` | bancos | 16 hex de modelos.chave_de(...) sobre (usuario, host) | usuario: str; host: str; plugin: str?; sem_senha: bool; qualquer_host: bool | — |
| `guardiao` | guardiao | guardiao | versao: str; modo: str; base_aprovada: bool; base_aprovada_em: instante?; telegram_testado: bool; ensaio_feito: bool; modelo_avaliado: bool; cerebro_ligado: bool; disjuntor: bool; firewall_capaz: bool | — |

## 5. Verificações

| Id | Gravidade | Fato | Chave | Campo | Também |
|---|---|---|---|---|---|
| ATU-01 | alta | `pacotes` | — | pendentes_seguranca | pacotes.lista_seguranca |
| ATU-02 | alta | `pacotes` | — | automaticas_ligadas | pacotes.automaticas_instaladas |
| ATU-03 | media | `pacotes` | — | idade_lista_h | — |
| ATU-04 | media | `pacotes` | — | kernel_pendente | pacotes.reinicio_pendente |
| ATU-05 | baixa | `pacotes` | — | servicos_pendentes | pacotes.needrestart |
| ATU-06 | alta | `maquina` | — | distro_versao | maquina.distro_id |
| SSH-01 | critica | `sshd_opcao` | permitrootlogin | valor | — |
| SSH-02 | alta | `sshd_opcao` | passwordauthentication | valor | sshd_opcao[kbdinteractiveauthentication].valor |
| SSH-03 | critica | `sshd_opcao` | permitemptypasswords | valor | — |
| SSH-04 | media | `sshd_opcao` | pubkeyauthentication | valor | — |
| SSH-05 | baixa | `sshd_opcao` | maxauthtries | valor | — |
| SSH-06 | baixa | `sshd_opcao` | logingracetime | valor | — |
| SSH-07 | baixa | `sshd_opcao` | x11forwarding | valor | sshd_opcao[permittunnel].valor, sshd_opcao[gatewayports].valor |
| SSH-08 | media | `sshd_opcao` | allowusers | valor | sshd_opcao[allowgroups].valor |
| SSH-09 | baixa | `escuta` | — | alcance | escuta.porta, ssh_servico.portas, sshd_opcao[authenticationmethods].valor |
| SSH-10 | media | `ssh_audit` | — | fracos_kex | ssh_audit.fracos_chave, ssh_audit.fracos_cifra, ssh_audit.fracos_mac, ssh_audit.estado |
| FW-01 | critica | `firewall` | — | ufw_ativo | firewall.entrada_padrao, firewall.ufw_instalado |
| FW-02 | alta | `firewall` | — | entrada_padrao | firewall.ufw_entrada |
| FW-03 | media | `firewall` | — | ufw_ipv6 | firewall.ufw_ativo |
| FW-04 | baixa | `ufw_regra` | — | acao | ufw_regra.portas, ufw_regra.qualquer_origem, ufw_regra.direcao, ssh_servico.portas |
| FW-05 | alta | `ufw_regra` | — | portas | ufw_regra.qualquer_origem, ufw_regra.acao, ufw_regra.direcao |
| FW-06 | baixa | `firewall` | — | ufw_registro | — |
| FW-07 | alta | `firewall` | — | nft_disponivel | guardiao.firewall_capaz |
| FW-08 | alta | `conteiner` | — | publicadas | conteiner.nome, docker.estado |
| POR-01 | critica | `escuta` | — | alcance | escuta.porta, escuta.exe |
| POR-02 | critica | `escuta` | — | alcance | escuta.porta, escuta.exe |
| POR-03 | alta | `escuta` | — | alcance | escuta.porta, escuta.exe |
| POR-04 | alta | `redis` | — | exige_senha | redis.responde, bancos.redis |
| POR-05 | alta | `pg_hba_regra` | — | confia | pg_hba_regra.de_rede, bancos.postgres |
| POR-06 | alta | `mysql_conta` | — | sem_senha | mysql_conta.qualquer_host, bancos.mysql |
| CON-01 | critica | `usuario` | — | uid | — |
| CON-02 | critica | `usuario` | — | senha_estado | — |
| CON-03 | media | `usuario` | — | shell_de_login | usuario.de_sistema, usuario.senha_estado |
| CON-04 | media | `usuario` | — | senha_algoritmo | — |
| CON-05 | alta | `sudo_regra` | — | nopasswd | sudo_regra.tudo, sudo_regra.quem |
| CON-06 | alta | `grupo_privilegiado` | — | membros | grupo_privilegiado.nome |
| CON-07 | media | `grupo_privilegiado` | — | membros | grupo_privilegiado.nome |
| CON-08 | baixa | `usuario` | — | home_modo | usuario.de_sistema |
| CON-09 | media | `usuario` | — | uid | — |
| ARQ-01 | alta | `arquivo_critico` | — | modo | arquivo_critico.uid, arquivo_critico.gid, arquivo_critico.existe, arquivo_critico.papel |
| ARQ-02 | critica | `arquivo_critico` | — | modo | arquivo_critico.uid, arquivo_critico.gid, arquivo_critico.existe, arquivo_critico.papel |
| ARQ-03 | alta | `arquivo_critico` | — | modo | arquivo_critico.uid, arquivo_critico.gid, arquivo_critico.existe, arquivo_critico.papel |
| ARQ-04 | alta | `arquivo_critico` | — | modo | arquivo_critico.uid, arquivo_critico.gid, arquivo_critico.existe, arquivo_critico.papel |
| ARQ-05 | alta | `chave_servidor` | — | modo | chave_servidor.uid |
| ARQ-06 | alta | `chave_autorizada` | — | modo | chave_autorizada.dono_uid, chave_autorizada.usuario, usuario.uid |
| ARQ-07 | media | `montagem` | — | nosuid | montagem.nodev, montagem.noexec |
| ARQ-08 | alta | `suid` | — | de_pacote | suid.caminho |
| ARQ-09 | alta | `pacote_alterado` | — | soma_difere | pacote_alterado.caminho |
| KER-01 | alta | `sysctl` | kernel.randomize_va_space | inteiro | — |
| KER-02 | media | `sysctl` | kernel.kptr_restrict | inteiro | — |
| KER-03 | baixa | `sysctl` | kernel.dmesg_restrict | inteiro | — |
| KER-04 | media | `sysctl` | kernel.yama.ptrace_scope | inteiro | — |
| KER-05 | media | `sysctl` | kernel.unprivileged_bpf_disabled | inteiro | — |
| KER-06 | media | `sysctl` | fs.protected_symlinks | inteiro | sysctl[fs.protected_hardlinks].inteiro |
| KER-07 | media | `sysctl` | fs.suid_dumpable | inteiro | — |
| KER-08 | media | `sysctl` | net.ipv4.tcp_syncookies | inteiro | — |
| KER-09 | media | `sysctl` | net.ipv4.conf.all.rp_filter | inteiro | sysctl[net.ipv4.conf.default.rp_filter].inteiro |
| KER-10 | media | `sysctl` | net.ipv4.conf.all.accept_redirects | inteiro | sysctl[net.ipv4.conf.default.accept_redirects].inteiro, sysctl[net.ipv6.conf.all.accept_redirects].inteiro, sysctl[net.ipv6.conf.default.accept_redirects].inteiro |
| KER-11 | baixa | `sysctl` | net.ipv4.conf.all.send_redirects | inteiro | sysctl[net.ipv4.conf.default.send_redirects].inteiro |
| KER-12 | media | `sysctl` | net.ipv4.conf.all.accept_source_route | inteiro | sysctl[net.ipv6.conf.all.accept_source_route].inteiro |
| KER-13 | baixa | `sysctl` | net.ipv4.ip_forward | inteiro | sysctl[net.ipv6.conf.all.forwarding].inteiro, docker.estado |
| LOG-01 | media | `journal_estado` | — | persistente | — |
| LOG-02 | media | `relogio` | — | sincronizado | relogio.ntp_ligado, relogio.servico |
| LOG-03 | baixa | `arquivo_log` | — | modo | arquivo_log.uid |
| LOG-04 | baixa | `protecao` | logrotate | ativa | — |
| LOG-05 | media | `disco` | — | uso_pct | disco.montagem |
| LOG-06 | baixa | `sshd_opcao` | loglevel | valor | — |
| INT-01 | media | `protecao` | crowdsec | ativa | protecao[crowdsec_bloqueador].ativa, protecao[fail2ban].ativa, guardiao.modo |
| INT-02 | media | `auditd` | — | regras_guardiao | auditd.estado, auditd.chaves |
| INT-03 | media | `apparmor` | — | ativo | apparmor.perfis_impostos |
| PER-01 | alta | `arquivo_critico` | — | modo | arquivo_critico.uid, arquivo_critico.gid, arquivo_critico.existe, arquivo_critico.papel |
| PER-02 | alta | `agendamento` | — | comando | agendamento.origem |
| PER-03 | alta | `unidade_systemd` | — | modo | unidade_systemd.uid, unidade_systemd.origem |
| PER-04 | alta | `unidade_systemd` | — | exec_start | unidade_systemd.habilitada |
| PER-05 | alta | `arquivo_inicializacao` | /etc/ld.so.preload | tamanho | — |
| PER-06 | baixa | `arquivo_inicializacao` | /etc/rc.local | tamanho | arquivo_inicializacao[/etc/rc.local].executavel |
| WEB-01 | alta | `upload_suspeito` | — | classe | upload_suspeito.pasta |
| WEB-02 | alta | `web_exposto` | — | classe | web_exposto.legivel_por_outros |
| WEB-03 | media | `wp_config` | — | legivel_por_outros | wp_config.modo, wp_config.edicao_desligada, wp_config.depuracao_ligada |
| DOC-01 | critica | `docker` | — | api_tcp | docker.soquete_modo, docker.estado, escuta.exe |
| DOC-02 | alta | `grupo_privilegiado` | docker | membros | — |
| TLS-01 | alta | `certificado` | — | dias_restantes | — |
| TLS-02 | media | `certificado` | — | dias_restantes | — |
| TLS-03 | alta | `certificado` | — | chave_modo | certificado.chave_caminho |
| BKP-01 | alta | `backup` | — | estado | backup.ferramenta, backup.remoto |
| BKP-02 | alta | `backup` | — | idade_h | backup.ultimo |
| GUA-01 | critica | `ollama` | — | alcance | ollama.enderecos, escuta.alcance |
| GUA-02 | alta | `ollama` | — | versao | ollama.instalado |
| GUA-03 | alta | `ollama_modelo` | — | digest | ollama_modelo.nome |
| GUA-04 | media | `ollama` | — | variaveis | — |
| GUA-05 | alta | `ollama` | — | uid | — |
| GUA-06 | alta | `arquivo_critico` | /etc/guardiao/config.json | modo | arquivo_critico.uid, arquivo_critico.gid, arquivo_critico.existe, arquivo_critico.papel |
| GUA-07 | critica | `arquivo_critico` | — | modo | arquivo_critico.uid, arquivo_critico.gid, arquivo_critico.existe, arquivo_critico.papel |
| GUA-08 | alta | `arquivo_critico` | /opt/guardiao | modo | arquivo_critico.uid, arquivo_critico.gid, arquivo_critico.existe, arquivo_critico.papel |
| GUA-09 | alta | `arquivo_critico` | — | modo | arquivo_critico.uid, arquivo_critico.gid, arquivo_critico.existe, arquivo_critico.papel |
| GUA-10 | alta | `tabela_guardiao` | — | presente | tabela_guardiao.conjuntos |
| GUA-11 | alta | `guardiao` | — | modo | — |
| GUA-12 | alta | `crowdsec` | — | permitidos | crowdsec.estado |
| GUA-13 | media | `guardiao` | — | base_aprovada | guardiao.telegram_testado, guardiao.ensaio_feito, guardiao.modelo_avaliado, guardiao.modo |
| GUA-14 | baixa | `batimento` | — | estado | batimento.ultimo_ok |

## 6. Detectores

Regra de montagem do alvo: cada detector tem `alvos`, `{acao: {campo_do_alvo: origem}}`, para toda ação
com alvo não vazio. A origem é `entidade.<campo>` (campo da entidade PRINCIPAL do detector) ou
`resumo.<campo>` (o detector põe o valor em `Evento.resumo` com esse nome). Use `modelos.montar_alvo`;
campo ausente no evento é recusado e a ação não sai. Casos que não usam a entidade:

- DPR-01 a DPR-06: `quarentena_arquivo.caminho` <- `resumo.exe`; `bloquear_saida.ip` <- `resumo.ip_remoto`.
- DAC-07: `encerrar_sessao` <- `resumo.sessao` (o `sessao.id`) e `resumo.usuario`; `bloquear_ip.ip` <- `resumo.ip_origem`.

Todos os outros alvos vêm da entidade com o mesmo nome de campo. `test_contratos` confere que todo alvo é montável.

| Id | Grupo | Gravidade | Entidade | Fatos que lê | Ações |
|---|---|---|---|---|---|
| DAC-01 | DAC | media | ip | ssh_falha(ip, classe, usuario, pid) | bloquear_ip |
| DAC-02 | DAC | media | sistema | ssh_falha(ip, classe, usuario) | alertar |
| DAC-03 | DAC | alta | ip, usuario | ssh_entrada(ip, usuario, metodo); ssh_falha(ip, classe) | bloquear_ip, alertar |
| DAC-04 | DAC | baixa | ip, usuario | ssh_entrada(ip, usuario, metodo, impressao_chave) | alertar |
| DAC-05 | DAC | alta | ip, usuario | ssh_entrada(usuario, metodo, ip) | alertar |
| DAC-06 | DAC | media | usuario | sudo_uso(usuario, sucesso, classe, comando) | alertar |
| DAC-07 | DAC | alta | usuario, ip | sessao(id, usuario, uid, ip_origem, remota, servico); usuario(de_sistema, shell_de_login) | encerrar_sessao, bloquear_ip, alertar |
| DPO-01 | DPO | alta | porta | escuta(proto, porta, endereco, alcance, exe, unidade, pid) | fechar_porta, alertar |
| DPO-02 | DPO | alta | porta | escuta(proto, porta, endereco, alcance, exe, unidade) | fechar_porta, alertar |
| DCO-01 | DCO | media | usuario | usuario(nome, uid, shell_de_login) | alertar |
| DCO-02 | DCO | critica | usuario | usuario(nome, uid) | alertar |
| DCO-03 | DCO | alta | usuario | grupo_privilegiado(nome, membros); sudo_regra(quem, nopasswd, tudo, comandos) | alertar |
| DCO-04 | DCO | alta | usuario | usuario(nome, de_sistema, shell_de_login, senha_estado, shell) | alertar |
| DCH-01 | DCH | alta | usuario, arquivo | chave_autorizada(usuario, impressao, tipo, arquivo, opcoes) | alertar |
| DCH-02 | DCH | media | servico | sshd_opcao(nome, valor, valores); ssh_servico(portas) | alertar |
| DPE-01 | DPE | media | arquivo, usuario | agendamento(origem, arquivo, usuario, horario, comando, sha256) | alertar |
| DPE-02 | DPE | media | servico | unidade_systemd(nome, tipo, caminho, origem, exec_start, habilitada, sha256, usuario) | alertar |
| DPE-03 | DPE | media | arquivo | arquivo_inicializacao(caminho, classe, usuario, sha256, modo, uid) | alertar |
| DAR-01 | DAR | alta | arquivo | arquivo_critico(caminho, existe, papel, sha256, modo, uid, gid) | alertar |
| DAR-02 | DAR | alta | arquivo | suid(caminho, uid, modo, de_pacote, sha256) | alertar |
| DAR-03 | DAR | alta | arquivo | arquivo_log(caminho, tamanho, inode) | alertar |
| DPR-01 | DPR | alta | processo | processo(pid, inicio, exe, uid, usuario, unidade, exe_apagado, exe_em_memoria, comm, cmdline, ppid, fd0, fd1, fd2, thread_de_kernel, cpu_pct, em_conteiner, cwd); conexao_saida(pid, ip_remoto, porta_remota, alcance_remoto) | coletar_evidencias, congelar_processo, alertar, encerrar_processo, quarentena_arquivo, bloquear_saida |
| DPR-02 | DPR | alta | processo | processo(pid, inicio, exe, uid, usuario, unidade, exe_apagado, exe_em_memoria, comm, cmdline, ppid, fd0, fd1, fd2, thread_de_kernel, cpu_pct, em_conteiner, cwd); conexao_saida(pid, ip_remoto, porta_remota, alcance_remoto) | coletar_evidencias, congelar_processo, alertar, encerrar_processo, quarentena_arquivo, bloquear_saida |
| DPR-03 | DPR | critica | processo | processo(pid, inicio, exe, uid, usuario, unidade, exe_apagado, exe_em_memoria, comm, cmdline, ppid, fd0, fd1, fd2, thread_de_kernel, cpu_pct, em_conteiner, cwd); conexao_saida(pid, ip_remoto, porta_remota, alcance_remoto) | coletar_evidencias, congelar_processo, alertar, encerrar_processo, quarentena_arquivo, bloquear_saida |
| DPR-04 | DPR | critica | processo | processo(pid, inicio, exe, uid, usuario, unidade, exe_apagado, exe_em_memoria, comm, cmdline, ppid, fd0, fd1, fd2, thread_de_kernel, cpu_pct, em_conteiner, cwd); conexao_saida(pid, ip_remoto, porta_remota, alcance_remoto) | coletar_evidencias, congelar_processo, alertar, encerrar_processo, quarentena_arquivo, bloquear_saida |
| DPR-05 | DPR | alta | processo | processo(pid, inicio, exe, uid, usuario, unidade, exe_apagado, exe_em_memoria, comm, cmdline, ppid, fd0, fd1, fd2, thread_de_kernel, cpu_pct, em_conteiner, cwd); conexao_saida(pid, ip_remoto, porta_remota, alcance_remoto) | coletar_evidencias, congelar_processo, alertar, encerrar_processo, quarentena_arquivo, bloquear_saida |
| DPR-06 | DPR | alta | processo | processo(pid, inicio, exe, uid, usuario, unidade, exe_apagado, exe_em_memoria, comm, cmdline, ppid, fd0, fd1, fd2, thread_de_kernel, cpu_pct, em_conteiner, cwd); conexao_saida(pid, ip_remoto, porta_remota, alcance_remoto) | coletar_evidencias, congelar_processo, alertar, encerrar_processo, quarentena_arquivo, bloquear_saida |
| DIN-01 | DIN | alta | sistema | firewall(ufw_ativo, entrada_padrao, ufw_instalado) | alertar |
| DIN-02 | DIN | alta | sistema | tabela_guardiao(presente, conjuntos, cadeias); guardiao(firewall_capaz) | recriar_tabela, alertar |
| DIN-03 | DIN | alta | servico | protecao(nome, instalada, ativa); apparmor(ativo) | alertar |
| DIN-04 | DIN | alta | sistema | ollama(alcance, enderecos, uid, variaveis, exe_sha256, versao); ollama_modelo(nome, digest) | alertar |
| DIN-05 | DIN | critica | arquivo | arquivo_critico(caminho, papel, sha256, modo, uid, existe) | alertar |
| DIN-06 | DIN | media | sistema | journal_estado(lidas, descartadas, recusadas, intervalo_s, cursor_perdido); web_log(descartadas, linhas) | alertar |
| DIN-07 | DIN | alta | sistema | disco(montagem, uso_pct, inodes_uso_pct) | alertar |
| DIN-08 | DIN | info | sistema | reinicio(boot_id, boot_anterior); maquina(boot_id, boot_em) | recriar_tabela, alertar |
| DWE-01 | DWE | alta | arquivo | upload_suspeito(pasta, caminho, nome, classe, executavel, tamanho, sha256, modificado_em) | quarentena_arquivo, alertar |
| DWE-02 | DWE | media | ip | web_ip(ip, total, s4xx, negados, nao_encontrados, wp_login, xmlrpc, posts, caminho, agente) | bloquear_ip, alertar |
| DIJ-01 | DIJ | alta | sistema, ip, processo, arquivo, usuario, servico | processo(comm, cmdline); agendamento(comando); unidade_systemd(exec_start); upload_suspeito(nome); ssh_falha(usuario); sudo_uso(comando, pasta); web_ip(caminho, agente); audit_isca(comm); audit_exec_web(comm, comando); audit_sensivel(comm) | alertar |
| DAU-01 | DAU | critica | processo, arquivo, usuario | audit_isca(caminho, serie, sucesso, usuario, uid, auid, pid, exe, comm); processo(pid, inicio, exe) | coletar_evidencias, congelar_processo, alertar |
| DAU-02 | DAU | alta | processo, usuario | audit_exec_web(serie, sucesso, usuario, uid, auid, pid, exe, comm, comando, pasta, ppid); processo(pid, inicio, exe) | coletar_evidencias, congelar_processo, alertar |
| DAU-03 | DAU | alta | arquivo, usuario | audit_sensivel(caminho, operacao, serie, sucesso, usuario, uid, auid, pid, exe, comm) | alertar |
| DFE-01 | DFE | alta | ip | crowdsec_decisao(id, valor, escopo, tipo, origem, cenario) | desbloquear_ip, alertar |
| DFE-02 | DFE | alta | servico | crowdsec(estado, bloqueador_ativo); auditd(estado, regras_guardiao, chaves) | alertar |
| DFE-03 | DFE | media | sistema | lynis_achado(classe, teste, texto); lynis(estado, indice, executado_em) | alertar |
| DFE-04 | DFE | alta | arquivo | wp_arquivo(site, caminho, classe, origem, plugin); wp_site(verificado, erro) | quarentena_arquivo, alertar |
| DFE-05 | DFE | critica | arquivo | yara_achado(arquivo, regra, espaco, marcas) | quarentena_arquivo, alertar |
| DFE-06 | DFE | media | sistema | backup(estado, ferramenta, ultimo, idade_h) | alertar |
| DDO-01 | DDO | alta | conteiner | conteiner(id, nome, imagem, privilegiado, capacidades, modo_pid, docker_sock, montagens, publicadas) | alertar |
| DDO-02 | DDO | alta | conteiner | conteiner(id, nome, imagem, privilegiado, capacidades, modo_pid, docker_sock, montagens, publicadas) | alertar |
| DDO-03 | DDO | alta | porta, conteiner | conteiner(id, nome, imagem, privilegiado, capacidades, modo_pid, docker_sock, montagens, publicadas) | fechar_porta, alertar |

## 7. Ações

| Tipo | Origens | Alvo | Parâmetros | Reversível | Como desfaz |
|---|---|---|---|---|---|
| `bloquear_ip` | regra, regra+cerebro, dono | ip: ip | duracao: duracao | sim | Expira sozinho no kernel; /desbloquear IP ou `guardiao desbloquear IP` |
| `desbloquear_ip` | regra, dono | ip: ip | — | não | Não se desfaz; para bloquear de novo, nova ação bloquear_ip |
| `fechar_porta` | regra, regra+cerebro, dono | proto: str, porta: int | duracao: duracao | sim | Expira sozinho no kernel; `guardiao desfazer ID` |
| `bloquear_saida` | regra, regra+cerebro, dono | ip: ip | duracao: duracao | sim | Expira sozinho no kernel; `guardiao desfazer ID` |
| `congelar_processo` | regra, regra+cerebro, dono | pid: int, inicio: int, boot_id: str | — | sim | /liberar ID ou `guardiao desfazer ID` (SIGCONT) |
| `encerrar_processo` | regra, regra+cerebro, dono | pid: int, inicio: int, boot_id: str | — | não | Não volta; o binário e as evidências ficam guardados |
| `encerrar_sessao` | regra, regra+cerebro, dono | sessao: str, usuario: str | — | não | Não volta |
| `quarentena_arquivo` | regra, regra+cerebro, dono | caminho: caminho | — | sim | `guardiao desfazer ID` restaura o arquivo idêntico |
| `coletar_evidencias` | regra, regra+cerebro, dono | pid: int, inicio: int, boot_id: str | — | sim | Não precisa: só grava na pasta de evidências do guardião |
| `alertar` | regra, regra+cerebro | — | aviso: str, urgente: bool | não | Não se desfaz |
| `recriar_tabela` | regra, dono | — | — | não | Não precisa: recria o que já devia estar lá |
| `isolar_servidor` | dono | — | minutos: int | sim | Expira sozinho no kernel; /soltar_tudo |
| `soltar_tudo` | dono | — | — | não | Não se desfaz |

## 8. Perguntas

O modelo responde só `{"r": "<letra>"}`. Com duas leituras diferentes vale a mais branda (ordem em `brandura`).

### P-00 prontidao: Teste de saúde do cérebro

- Lê: Texto fixo, sem dado do servidor (até 0 caracteres); alto impacto: não
- Depende de: —; brandura: A > B; agrava: —
- Efeito: Só teste de saúde; não agrava nada
  - A (pronto, gravidade —): resposta esperada
  - B (nao_pronto, gravidade —): resposta errada

### P-01 comando: A linha de comando é maliciosa?

- Lê: Linha de comando de processo, linha de cron ou ExecStart (até 400 caracteres); alto impacto: sim
- Depende de: —; brandura: A > B > C; agrava: DPR, DPE, DAU
- Efeito: Agrava eventos de processo e de agendamento
  - A (benigno, gravidade —): benigno
  - B (suspeito, gravidade alta): suspeito
  - C (malicioso, gravidade critica): malicioso

### P-02 tipo_do_comando: Que tipo de comando malicioso é?

- Lê: O mesmo dado de P-01 (até 400 caracteres); alto impacto: não
- Depende de: {'pergunta': 'P-01', 'letra': 'C'}; brandura: ; agrava: —
- Efeito: Só escolhe o texto do alerta
  - A (shell_remoto, gravidade —): shell remoto
  - B (baixar_e_executar, gravidade —): baixar e executar
  - C (minerador, gravidade —): minerador
  - D (persistencia, gravidade —): persistência
  - E (outro, gravidade —): outro

### P-03 arquivo_web: O arquivo enviado é um webshell?

- Lê: Primeiros 1.500 bytes de arquivo em pasta de upload (até 1500 caracteres); alto impacto: sim
- Depende de: —; brandura: A > B > C; agrava: DWE, DFE
- Efeito: Agrava evento de arquivo web
  - A (normal, gravidade —): código normal
  - B (ofuscado, gravidade alta): ofuscado
  - C (webshell, gravidade critica): webshell

