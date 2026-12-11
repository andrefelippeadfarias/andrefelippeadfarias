import random, itertools, json, statistics as st
random.seed(11)
def beta(m,k):
    m=min(max(m,1e-3),.999); return random.betavariate(m*k,(1-m)*k)
def amostras_tipo(T, U, p_pub, fator_env, fat_rng, escada, mult_rng, n=3000):
    """receita (faturamento) de um tipo de noite, n sorteios; ocupação limitada pelo teto do mercado."""
    out=[]; rn=[]
    for _ in range(n):
        occ0=beta(T['occ0'],T['k0'])*random.uniform(*mult_rng)
        e=random.uniform(*T['elast']); fat=random.uniform(*fat_rng)
        occ=min(T['teto'], occ0*(p_pub/T['p0'])**e)
        env=p_pub/fator_env; tot=0; r=0
        for vend in T['ja']:
            o=beta(occ,25); alvo=sum(1 for _ in range(U) if random.random()<o)
            novas=max(0,min(U-vend,alvo-vend))
            for i in range(novas):
                pos=vend+i+1; mult=(1.15 if pos>=5 else 1.08 if pos>=3 else 1.0) if escada else 1.0
                tot+=env*mult*fat
            r+=novas
        out.append(tot); rn.append(r)
    return out, rn
def otimizar(S, grade, mult_rng=(1.0,1.0), escada=True, meta=50000):
    tab={}
    for t,T in S['tipos'].items():
        for p in grade[t]:
            tab[(t,p)]=amostras_tipo(T,S['U'],p,S['fator_env'],S['fat'],escada,mult_rng)
    melhores=[]
    for ps,pf,pc in itertools.product(grade['sem'],grade['fds'],grade['carn']):
        a,b,c=tab[('sem',ps)][0],tab[('fds',pf)][0],tab[('carn',pc)][0]
        tot=[S['ja_receita']+x+y+z for x,y,z in zip(a,b,c)]
        p=sum(v>=meta for v in tot)/len(tot)
        rn=st.median([x+y+z for x,y,z in zip(tab[('sem',ps)][1],tab[('fds',pf)][1],tab[('carn',pc)][1])])+S['ja_rn']
        melhores.append((p,st.mean(tot),ps,pf,pc,rn,sorted(tot)[len(tot)//2]))
    melhores.sort(reverse=True)
    return melhores
MO={'U':7,'fator_env':0.575,'fat':(0.47,0.55),'ja_receita':4040,'ja_rn':5,
    'tipos':{'sem':{'occ0':.17,'k0':12,'elast':(-2.5,-.8),'p0':691,'teto':.70,'ja':[1]+[0]*16},
             'fds':{'occ0':.42,'k0':10,'elast':(-2.5,-.8),'p0':900,'teto':.95,'ja':[1,1,0,0,0,0]},
             'carn':{'occ0':.65,'k0':10,'elast':(-1.5,-.5),'p0':1103,'teto':.97,'ja':[1,1,0,0,0]}}}
MA={'U':6,'fator_env':0.67,'fat':(0.44,0.52),'ja_receita':3940,'ja_rn':5,
    'tipos':{'sem':{'occ0':.10,'k0':12,'elast':(-2.5,-.8),'p0':527,'teto':.60,'ja':[0]*17},
             'fds':{'occ0':.25,'k0':10,'elast':(-2.5,-.8),'p0':760,'teto':.95,'ja':[1,0,0,0,0,0]},
             'carn':{'occ0':.55,'k0':10,'elast':(-1.5,-.5),'p0':1244,'teto':.97,'ja':[1,1,1,1,0]}}}
GM={'sem':[400,450,500,550,625,700],'fds':[500,550,600,700,800,900],'carn':[850,950,1000,1100,1250]}
GA={'sem':[300,350,400,450,527],'fds':[450,500,550,600,700,760],'carn':[800,900,1000,1100,1244]}
res={}
for nome,S,G in (('Moinhos',MO,GM),('Mansão',MA,GA)):
    for cen,mult in (('só preço',(1.0,1.0)),('preço + ações de demanda (+10 a +40%)',(1.1,1.4))):
        m=otimizar(S,G,mult)
        top=m[:3]; maxrec=max(m,key=lambda x:x[1])
        print(f'\n{nome} — {cen}')
        for p,mean,ps,pf,pc,rn,med in top: print(f'  P(≥50k) {p:4.0%}  mediana R$ {med:,.0f}  média R$ {mean:,.0f}  diárias ~{rn:.0f}  vitrine semana {ps} / sex-sáb {pf} / Carnaval {pc}')
        p,mean,ps,pf,pc,rn,med=maxrec; print(f'  (maior receita média: R$ {mean:,.0f} em {ps}/{pf}/{pc}, P {p:.0%})')
        res[f'{nome}|{cen}']=[list(x) for x in m[:10]]
json.dump(res,open('otimizacao.json','w'),ensure_ascii=False)
