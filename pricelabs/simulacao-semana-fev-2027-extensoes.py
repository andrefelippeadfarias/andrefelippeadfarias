import random
from simulacao_semana_fev_2027 import BL, GRUPO_OK, base_mo, base_ma
DOM={2:[0],3:[0],4:[0]}  # domingos: 1ª noite de B3 (14), B4 (21) e B5 (28)
def sim(S, n=20000, seed=5):
    random.seed(seed); occs=[]; recs=[]; m95=0
    for _ in range(n):
        e=random.uniform(*S['elast']); occ0=random.betavariate(S['occ0']*12,(1-S['occ0'])*12)*random.uniform(*S['mult_ota'])
        p_ota=min(.85, occ0*(S['vitrine']/S['p0'])**e)
        q=random.uniform(*S['q_grupo']); lam=random.uniform(*S['lam_longa'])
        c_carn=random.uniform(*S['ext_carn']); c_dom=random.uniform(*S['ext_dom'])
        hosp_carn=sum(1 for _ in range(S['U']) if random.random()<random.uniform(.7,.95))
        hosp_sab=lambda: sum(1 for _ in range(S['U']) if random.random()<random.uniform(.6,.9))
        rn=0; rec=0
        for b,(nb,gok) in enumerate(zip(BL,GRUPO_OK)):
            if gok and random.random()<q:
                rn+=S['U']*nb; rec+=S['U']*nb*S['p_grupo']; continue
            # estadia longa (bloco inteiro)
            k=0; L=pow(2.718281828,-lam*nb/5); p=1
            while True:
                p*=random.random()
                if p<L: break
                k+=1
            k=min(k,S['U']); rn+=k*nb; rec+=k*nb*S['p_longa']
            ext_b=0
            if b==1:  # B2: 10-11/02, extensão do Carnaval
                ext_b=min(S['U']-k, sum(1 for _ in range(hosp_carn) if random.random()<c_carn))
                rn+=ext_b*nb; rec+=ext_b*nb*S['p_ext']
            for ni in range(nb):
                ext=0
                if b in DOM and ni==0:  # domingo estendido
                    ext=min(S['U']-k, sum(1 for _ in range(hosp_sab()) if random.random()<c_dom)); rn+=ext; rec+=ext*S['p_ext']
                livres=S['U']-k-ext_b-ext
                v=sum(1 for _ in range(livres) if random.random()<p_ota); rn+=v; rec+=v*S['vitrine']*S['pago_sobre_vitrine']
        cap=S['U']*sum(BL); o=rn/cap; occs.append(o); recs.append(rec); m95+= o>=.95
    occs.sort(); recs.sort(); q_=lambda v,p: v[int(p*(len(v)-1))]
    return q_(occs,.5), sum(o>=.7 for o in occs)/n, sum(o>=.85 for o in occs)/n, m95/n, q_(recs,.5), q_(recs,.1), q_(recs,.9)
for nome,B,v in (('Moinhos',base_mo,400),('Mansão',base_ma,350)):
    for cn,extra in (('tudo, sem extensões',dict(ext_carn=(0,0),ext_dom=(0,0))),('tudo + extensões',dict(ext_carn=(.2,.5),ext_dom=(.15,.35))),
                     ('tudo + extensões + grupos fortes (q 30-60%)',dict(ext_carn=(.2,.5),ext_dom=(.15,.35),q_grupo=(.3,.6)))):
        S=dict(B); S.update(dict(vitrine=v,mult_ota=(1.2,1.5),p_ext=250 if nome=='Moinhos' else 220)); S.update(extra)
        r=sim(S)
        print(f"{nome:8} {cn:44} ocupação {r[0]:4.0%} | P≥70% {r[1]:4.0%} P≥85% {r[2]:4.0%} P≥95% {r[3]:4.0%} | faturamento R$ {r[4]:,.0f} ({r[5]:,.0f}-{r[6]:,.0f})")
