# Pasta `instalacao/`: o que cada arquivo faz

Para instalar, copie a pasta `guardiao-servidor/` para o servidor e rode, de dentro dela:

    sudo ./instalacao/instalar.sh

Rodar de novo atualiza o programa e reinicia o serviço. O config, o token do Telegram e os dados
nunca são apagados nem trocados.

| Arquivo | O que faz |
|---|---|
| `instalar.sh` | Instala tudo: confere o sistema, copia o programa para `/opt/guardiao`, cria as pastas, gera o config, instala os serviços, ajusta o Ollama (se você deixar), oferece o kit de ferramentas, carrega as regras do auditd, liga o guardião e mostra os próximos passos. Opções: `--sim`, `--kit`, `--sem-kit`, `--forcar`, `--ajuda`. |
| `desinstalar.sh` | Tira o guardião: para os serviços, remove os bloqueios dele, os serviços, os ajustes do Ollama e do auditd, o atalho e o programa. Guarda o config e os dados, a não ser com `--apagar-dados` (pede que você digite APAGAR). |
| `gerar_config.py` | Cria `/etc/guardiao/config.json` olhando o servidor: portas do SSH, seu IP, sites WordPress, pastas de upload, logs, Ollama, certificados e ferramentas instaladas. Nunca sobrescreve um config que já existe. |
| `guardiao.service` | O serviço principal (vigia o tempo todo). Reinicia sozinho se cair. Roda endurecido: só escreve em `/var/lib/guardiao`, `/etc/guardiao` e nas pastas de upload. |
| `guardiao-falha.service` | Se o serviço principal cair de vez, manda um aviso para você pelo Telegram. |
| `guardiao-noturno.service` | A rotina pesada (auditoria e varreduras), com prioridade mínima para não atrapalhar o site. |
| `guardiao-noturno.timer` | Dispara a rotina noturna todo dia por volta das 03:30. |
| `ollama-guardiao.conf` | Ajuste de segurança do Ollama: só atende dentro do servidor, um pedido por vez, sem nuvem, no máximo 2 núcleos. |
| `guardiao.rules` | Regras do auditd: iscas, arquivos sensíveis e programas rodados pelas contas do site. O instalador preenche as iscas e as contas a partir do config. |

Onde as coisas ficam no servidor:

- Programa: `/opt/guardiao` (atalho `sudo guardiao ...` em `/usr/local/sbin/guardiao`)
- Config: `/etc/guardiao/config.json`; token do Telegram em `/etc/guardiao/segredos/`
- Dados: `/var/lib/guardiao`

Em emergência (pelo console do provedor): `sudo guardiao soltar-tudo`. Se não resolver: `sudo guardiao parar`, `sudo systemctl stop guardiao` e `sudo nft delete table inet guardiao`. Para voltar, nesta ordem: `sudo guardiao soltar-tudo`, `sudo guardiao retomar`, `sudo systemctl start guardiao`.
