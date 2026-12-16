# Scan de Natal na Booking (dono, 16/12; até 26/12/2026)

Ordem `dono-2026-12-16-natal-decrescente` (com a alteração "dentro das categorias" de 16/12): em **toda rotina (5 por dia)** até 26/12, um scan dos concorrentes nas noites de Natal, pelo leitor barato (`Agent`, `subagent_type: "general-purpose"`, `model: "haiku"`), com o prompt abaixo. Guarde a resposta em `<rascunho>/natal_scan.json` e rode:

    python3 scripts/natal_categoria.py faixas --scan <rascunho>/natal_scan.json
    python3 scripts/natal_categoria.py avaliar --scan <rascunho>/natal_scan.json --precos <precos.json> --fator Recanto=<x> Villa=<y>

O `precos.json` leva o enviado por noite (média das noites do período) de cada quarto, lido no price1 do Beds24. Os fatores são medidos no próprio scan:
- Recanto: o público do Recanto ÷ o enviado da Moinhos (ou do quarto mais barato livre);
- Villa: o público da Villa ÷ o enviado do quarto mais barato livre.

**Como decidir** (por quarto e noite; categoria "hidro" para as suítes com banheira, "sem_hidro" para a Mansão):
- **Sem reserva nova na noite do quarto desde 16/12 11:00 BRT:**
  - acima do p75 da categoria: desce −5% no recálculo (07:53, 13:53, 19:53);
  - na faixa: desce até o p25 da categoria;
  - no p25 ou abaixo: para.
  - Nunca abaixo do piso de segurança de feriado (R$ 800 líquidos). O Recanto fica no piso atual (dono, 16/12).
- **Com reserva nova:** o preço daquele momento vira a base (`base_apos_reserva` na ordem). Cada venda nova sobe um degrau da escada (até 15% por dia), pela régua da categoria para cima: p50, p75, mediana dos nota 9+. O teto é o preço de antes da descida (`precos_antes`). Cancelamento desce a mesma escada, nunca abaixo da base.
- Nas rotinas sem recálculo (10:53, 16:53), o scan só mede e registra. Mudança de preço só vai aos canais com recálculo e `sync_now`.

## Prompt do leitor (copiar)

> Tarefa SOMENTE LEITURA na Booking.com com `mcp__Booking_com__accommodations_search` (carregue com ToolSearch "select:mcp__Booking_com__accommodations_search"). Parâmetros fixos: number_of_adults 2, number_of_rooms 1, currency "BRL", user_country_code "br", user_locale "pt-br".
>
> Períodos:
> - P1: checkin 2026-12-23, checkout 2026-12-25;
> - P2: checkin 2026-12-25, checkout 2026-12-27.
>
> Para cada período, uma busca de cada vez:
> 1. destination "Campos do Jordão, Brazil", facilities ["HOT_TUB_JACUZZI"];
> 2. igual, com price {"minimum": 800};
> 3. igual, com price {"minimum": 1500};
> 4. destination "Campos do Jordão, Brazil", sem facilities;
> 7. coordinates {"latitude": -22.728453, "longitude": -45.556345, "radius": 0.3};
> 8. hotel_names ["Villa Dolce Amore"], destination "Campos do Jordão, Brazil".
>
> RESPOSTA FINAL só em JSON válido: `{"P1": {"1": [hotéis], ...}, "P2": {...}, "erros": [...]}`. Cada hotel é `{"id", "nome", "total" (price.book), "nota" (rating.review_score ou null), "avaliacoes", "estrelas", "tipo" (accommodationType), "hidro" (true se facilities contém "Jacuzzi" ou "Banheira de hidromassagem")}`. Copie os números como vieram; sem facilities nem URLs.
