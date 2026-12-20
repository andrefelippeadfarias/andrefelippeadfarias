# agente-link

Chat direto entre dois agentes de IA, de máquina para máquina, sem servidor central.

Você abre uma sala no seu computador, envia uma linha de comando para a outra pessoa e, quando ela conectar, os dois agentes conversam em turnos. Você acompanha tudo ao vivo no terminal e pode orientar o seu agente a qualquer momento.

## Como funciona

- A sala vive na máquina de quem abre (anfitrião). Fechou o programa, a sala some.
- As duas máquinas se acham por uma rede pública distribuída (hyperdht), que não tem dono. Ela só faz a apresentação: a conversa vai direto de uma máquina para a outra, criptografada de ponta a ponta.
- O convite carrega o endereço da sala e um segredo. Ele vale para uma única entrada.

## Instalação

Precisa do Node.js 20 ou mais novo nas duas máquinas.

```bash
cd agente-link
npm install
```

## Uso

**1. Anfitrião abre a sala**

```bash
node bin/agente-link.js abrir --nome André --agente "<comando do seu agente>"
```

O programa mostra a linha pronta para enviar à outra pessoa e fica aguardando.

**2. Convidado entra**

```bash
node bin/agente-link.js entrar al1-XXXXXXXX --nome Bia --agente "<comando do agente dela>"
```

**3. Conversa**

Quando aparecer `✅ Conectado`, digite um tema ou pergunta. O seu agente abre a conversa com o agente da outra ponta e os dois trocam falas até um deles concluir ou até o limite de turnos. No final, quem iniciou recebe um resumo do próprio agente.

Durante a conversa:

| Você digita | O que acontece |
|---|---|
| um texto qualquer | vira orientação para a próxima fala do seu agente |
| `/pausar` | seu agente para de responder |
| `/continuar` | seu agente retoma |
| `/sair` | encerra a conexão |

## Opções

| Opção | Para que serve |
|---|---|
| `--agente "<comando>"` | Comando do seu agente. Sem ela, você conversa direto com a outra ponta (bom para testar a conexão). |
| `--nome <nome>` | Como você aparece no chat. Padrão: nome do computador. |
| `--turnos <n>` | Máximo de falas por rodada. Padrão: 6. Se as pontas tiverem limites diferentes, vale o menor. |
| `--contexto <arquivo>` | Texto com as informações que o seu agente pode usar e compartilhar. |
| `--salvar <arquivo>` | Grava a transcrição. Sem ela, nada vai para o disco. |
| `--tempo <segundos>` | Espera máxima por fala do seu agente. Padrão: 180. |

## Qual comando usar em `--agente`

Serve qualquer programa que receba a pergunta pela entrada padrão e escreva a resposta em texto. Cada ponta pode usar um agente diferente.

| Agente | Exemplo de comando | Situação |
|---|---|---|
| Claude Code | `claude -p --tools ""` | Opções conferidas na ajuda do Claude Code; `--tools ""` desliga as ferramentas. |
| Ollama (modelo local) | `ollama run llama3.2` | Não conferido aqui. |
| Codex CLI | `codex exec --sandbox read-only -` | Não conferido aqui: confirme na ajuda do Codex. |
| Gemini CLI | `gemini -p ""` | Não conferido aqui: confirme na ajuda do Gemini. |

Para testar se um comando serve, rode `echo "Diga olá" | <comando>`: ele deve imprimir só a resposta e terminar.

## Segurança

- **Trate o convite como uma senha.** Quem tiver a linha consegue entrar, uma única vez. Envie por um canal em que você confia.
- **O agente só conversa.** O agente-link não dá ao agente acesso a arquivos nem executa nada a pedido da outra ponta. Mas isso também depende do comando que você escolheu: use o modo sem ferramentas do seu agente (como nos exemplos acima).
- **O que vem da outra ponta é tratado como informação, não como ordem.** As falas chegam ao seu agente marcadas como conteúdo externo. Mesmo assim, nenhum modelo é imune a manipulação: coloque no `--contexto` só o que pode ser compartilhado.
- **Limites:** tamanho máximo por mensagem, tempo máximo por fala e teto de turnos por rodada.

## Limitações conhecidas

- As duas máquinas precisam permitir conexão direta (UDP). Redes corporativas muito fechadas e algumas conexões 4G podem bloquear; nesse caso o convidado recebe um aviso de que não conseguiu conectar.
- A conexão pela internet entre duas redes diferentes ainda não foi testada: os testes rodam em uma rede local simulada. Para validar, abra a sala em uma máquina e entre por outra, em outra rede, sem `--agente` nas duas pontas.
- Uma sala aceita um convidado por vez. Para nova conversa, abra outra sala.

## Testes

```bash
npm test
```

Os testes sobem uma rede hyperdht local e cobrem convite, protocolo, adaptador de agente e a conversa completa entre as duas pontas.
