"""Monte Carlo da receita de fevereiro/2027 nas suítes de entrada (Moinhos e Mansão).

Modelo (por suíte):
- noites: semana (17), sex/sáb (6), Carnaval (5); unidades U.
- ocupação final por tipo a preço p: occ(p) = min(0,97, occ0 * (p/p0) ** e), onde occ0 = ocupação final esperada no preço
  de hoje (p0), sorteada de uma Beta (incerteza do ponto de partida), e e = elasticidade-preço sorteada (Uniform).
- cada noite: vendidas ~ Binomial(U - ja_vendidas, occ_noite), com occ_noite ~ Beta em torno de occ(p) (variação entre noites).
- receita (faturamento) = preço enviado × fator de faturamento (sorteado) × escada (+8% da 3ª à 4ª venda, +15% da 5ª em diante).
- já vendidas entram pelo preço de hoje.
Saída: P(≥ meta), mediana, p10-p90, diárias, e o ganho sobre o cenário atual.
"""
import json, sys, random, statistics as st

def beta_mean(m, k):  # Beta com média m e "concentração" k
    m = min(max(m, 1e-3), 0.999)
    return random.betavariate(m * k, (1 - m) * k)

def simular(cfg, cen, n=20000, seed=7):
    random.seed(seed)
    U = cfg['unidades']; tipos = cfg['tipos']
    res = []; rn_l = []
    for _ in range(n):
        fat = random.uniform(*cfg['fator_fat'])
        total = cfg['receita_ja_vendida']; rn_tot = 0
        for t, T in tipos.items():
            occ0 = beta_mean(T['occ0'], T['k0'])
            e = random.uniform(*T['elast'])
            p0 = T['p0_publico']; p = cen[t]['publico']
            occ = min(0.97, occ0 * (p / p0) ** e)
            for vend in T['ja_vendidas']:
                livres = U - vend
                o = beta_mean(occ, 25)
                # quantas unidades a mais vende (binomial nas livres, mas a ocupação é sobre U)
                alvo = sum(1 for _ in range(U) if random.random() < o)
                novas = max(0, min(livres, alvo - vend))
                env = cen[t]['enviado']
                for i in range(novas):
                    pos = vend + i + 1  # posição da venda na noite
                    mult = 1.0
                    if cen.get('escada'):
                        mult = 1.15 if pos >= 5 else (1.08 if pos >= 3 else 1.0)
                    total += env * mult * fat
                rn_tot += novas
        res.append(total); rn_l.append(rn_tot)
    res.sort()
    q = lambda p: res[int(p * (len(res) - 1))]
    return {'p_meta': sum(r >= cfg['meta'] for r in res) / len(res), 'p_40': sum(r >= 40000 for r in res) / len(res),
            'mediana': q(.5), 'p10': q(.1), 'p90': q(.9), 'media': st.mean(res), 'diarias_med': st.median(rn_l)}

if __name__ == '__main__':
    cfg = json.load(open(sys.argv[1]))
    for suite, c in cfg.items():
        print(f"\n== {suite} (meta R$ {c['meta']:,}) ==")
        base = None
        for nome, cen in c['cenarios'].items():
            r = simular(c, cen)
            if base is None: base = r['media']
            print(f"{nome:34} P(≥meta) {r['p_meta']:5.0%}  P(≥40k) {r['p_40']:5.0%}  mediana R$ {r['mediana']:>7,.0f}  "
                  f"(p10 {r['p10']:>6,.0f} - p90 {r['p90']:>6,.0f})  diárias novas ~{r['diarias_med']:.0f}  "
                  f"vs atual {r['media'] - base:+,.0f}")
