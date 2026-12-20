# Teste de ponta a ponta do painel

Este teste abre o painel num navegador de verdade (Chromium, pelo Playwright). Ele **não** faz parte da bateria unittest e não roda com `python3 -m unittest`.

1. Suba a demonstração, só em 127.0.0.1 (dados de mentira, senha `demonstracao`, nenhum pedido é aplicado):
   `PYTHONDONTWRITEBYTECODE=1 python3 -B -m guardiao.painel --demonstracao --porta 18788`
2. Em outro terminal, com o Playwright já instalado no Node:
   `node tests/e2e/painel.e2e.js http://127.0.0.1:18788 /tmp/fotos-painel`
3. O script entra (senha errada e certa), passa pelas 8 telas, usa a conversa, pede "Testar o alerta" e "Soltar tudo", confere uma mudança de configuração, troca o tema e tira fotos das telas nos dois tamanhos e nos dois temas.
4. Falha se abrir qualquer diálogo nativo (sinal de texto do invasor executado), erro na página ou violação de CSP.
5. No fim imprime `{passos_ok, falhas, fotos}` em JSON e sai com 0 só sem falhas. Pare a demonstração quando terminar.
