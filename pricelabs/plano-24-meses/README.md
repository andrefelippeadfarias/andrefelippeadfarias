# Plano de 24 meses (dez/2026 a dez/2028): dados e scripts

O plano está em `.claude/skills/gestao-receita-pousadas/references/plano-24-meses.md` (versão 3, 08/12/2026) e os dados estruturados em `.claude/skills/gestao-receita-pousadas/dados/plano_24_meses.json`. Onde o plano divergir de `regras.md`, `quartos.json`, `ordens_dono.json` ou `sazonalidade.json`, valem eles.

## Como foi feito
- Pesquisa só de leitura (PriceLabs, Booking e arquivos da skill) em 08/12/2026: `dados/` (mercado, desempenho, concorrentes, configuração, calendário 2027-2028, agregados da Booking em `dados/agg/`, mercado diário em `dados/raw/`).
- Versão 1 revisada por dois revisores independentes (regras e números): `revisoes-v1.txt`. Metas infladas (feriados de 2026 contados duas vezes, sem elasticidade, Natal a preço de Réveillon) e pontos contra ordens do dono.
- Versão 2 corrigida, revisada de novo; versão 3 fechou os achados; conferência final: `revisoes-v2-v3.json`.

## Como refazer (revisão de 04/01 e trimestrais)
`python3 scripts/modelo.py <pasta_dados> <pasta_skill> <saida> <pasta_raw>` e depois `python3 scripts/escrever.py <pasta_dados> <pasta_skill> <saida>`.
`<pasta_raw>` precisa de `mercado_diario_recanto.json`, `mercado_diario_villa.json` (aqui em `dados/raw/`) e `pms_reservations_all.json` (lista de reservas do PriceLabs, `get_pms_reservations`; não fica no repositório: tem códigos de reserva). Confira depois: nenhuma linha do md com `{` ou `}`.
