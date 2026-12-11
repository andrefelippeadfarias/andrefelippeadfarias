"""Monte Carlo dos dias de semana de fevereiro/2027 (17 noites), Moinhos e Mansão, por canal.
Blocos (noites de fevereiro): B1 01-04 (4), B2 10-11 (2, pós-Carnaval), B3 14-18 (5), B4 21-25 (5), B5 28 (1).
Canais: (1) grupo/empresa fecha o bloco inteiro da suíte (prob. q por bloco de 4-5 noites);
(2) estadias longas (unidade x bloco inteiro), Poisson(lam) por bloco;
(3) diária avulsa nas OTAs nas unidades que sobram: ocupação pelo modelo de preço (elasticidade sorteada), teto 85%.
Receita em faturamento (o que o hóspede paga)."""
import random, statistics as st
BL=[4,2,5,5,1]; GRUPO_OK=[True,False,True,True,False]
def sim(S, n=20000, seed=3):
    random.seed(seed); occs=[]; recs=[]; cheio=0
    for _ in range(n):
        e=random.uniform(*S['elast']); occ0=random.betavariate(S['occ0']*12,(1-S['occ0'])*12)*random.uniform(*S['mult_ota'])
        p_ota=min(.85, occ0*(S['vitrine']/S['p0'])**e)
        q=random.uniform(*S['q_grupo']); lam=random.uniform(*S['lam_longa'])
        rn=0; rec=0
        for nb,gok in zip(BL,GRUPO_OK):
            if S['grupo'] and gok and random.random()<q:
                rn+=S['U']*nb; rec+=S['U']*nb*S['p_grupo']; continue
            k=0
            if S['longa']:
                # Poisson simples
                L=pow(2.718281828,-lam*nb/5); p=1; 
                while True:
                    p*=random.random()
                    if p<L: break
                    k+=1
                k=min(k,S['U'])
            rn+=k*nb; rec+=k*nb*S['p_longa']
            for _n in range(nb):
                livres=S['U']-k; v=sum(1 for _ in range(livres) if random.random()<p_ota)
                rn+=v; rec+=v*S['vitrine']*S['pago_sobre_vitrine']
        cap=S['U']*sum(BL); occs.append(rn/cap); recs.append(rec); cheio+= rn==cap
    occs.sort(); recs.sort()
    q_=lambda v,p: v[int(p*(len(v)-1))]
    return {'occ_med':q_(occs,.5),'p70':sum(o>=.7 for o in occs)/n,'p85':sum(o>=.85 for o in occs)/n,'p100':cheio/n,
            'rec_med':q_(recs,.5),'rec_p10':q_(recs,.1),'rec_p90':q_(recs,.9)}
base_mo=dict(U=7,p0=691,occ0=.17,elast=(-2.5,-.8),mult_ota=(1.0,1.0),pago_sobre_vitrine=0.85,q_grupo=(.1,.35),lam_longa=(.5,2.5),p_longa=350,p_grupo=320)
base_ma=dict(U=6,p0=527,occ0=.10,elast=(-2.5,-.8),mult_ota=(1.0,1.0),pago_sobre_vitrine=0.69,q_grupo=(.1,.35),lam_longa=(.7,3.0),p_longa=300,p_grupo=280)
cen=[('1 só OTA, preço de hoje',dict(grupo=False,longa=False,keep=True)),
     ('2 só OTA, preço baixo',dict(grupo=False,longa=False)),
     ('3 OTA + estadia longa',dict(grupo=False,longa=True)),
     ('4 OTA + longa + grupos',dict(grupo=True,longa=True)),
     ('5 tudo + visibilidade (+20-50% OTA)',dict(grupo=True,longa=True,mult_ota=(1.2,1.5)))]
for nome,B,v_baixo in (('Moinhos',base_mo,400),('Mansão',base_ma,350)):
    print(f'\n== {nome}: {B["U"]} unidades x 17 noites = {B["U"]*17} diárias ==')
    for cn,c in cen:
        S=dict(B); S.update({k:v for k,v in c.items() if k!='keep'})
        S['vitrine']=B['p0'] if c.get('keep') else v_baixo
        r=sim(S)
        print(f"{cn:38} ocupação mediana {r['occ_med']:4.0%} | P(≥70%) {r['p70']:4.0%} P(≥85%) {r['p85']:4.0%} P(100%) {r['p100']:4.0%} | faturamento semana R$ {r['rec_med']:,.0f} ({r['rec_p10']:,.0f}-{r['rec_p90']:,.0f})")
