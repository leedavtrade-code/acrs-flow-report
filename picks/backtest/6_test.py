import duckdb,numpy as np,pandas as pd
d=duckdb.connect('bt.db',read_only=True)
u=d.sql("select cusip,q,cik,p,pprev,r,cap,n,p2 from u").df()
# price sanity on each trade: within half to double the surrounding quarter-end prices
t=d.sql("""select it.* from it join u on u.cik=it.cik and u.q=it.q where it.p between .5*least(u.p,coalesce(u.pprev,u.p)) and 2*greatest(u.p,coalesce(u.pprev,u.p))""").df()
b=t[t.c=='P'];s=t[t.c=='S'];K=['q','cik']
w=b.groupby(K+['who']).agg(v=('v','sum'),boss=('role',lambda x:x.isin(['CEO','CFO']).any())).reset_index();real=w[w.v>=25e3]
g=pd.DataFrame({'bought':b.groupby(K).v.sum(),'nreal':real.groupby(K).size(),'top':w.groupby(K).v.max(),'boss':real.groupby(K).boss.any(),'sold':s.groupby(K).v.sum()}).reset_index()
for c in('bought','nreal','top','sold'):g[c]=g[c].fillna(0)
rb=b.merge(real[K+['who']],on=K+['who']);tog={}
for k,x in rb.groupby(K):
    e=x.e.values;o=x.who.values
    tog[k]=max(len(set(o[(e>=a)&(e<=a+np.timedelta64(30,'D'))])) for a in np.unique(e)) if len(set(o))>1 else 1
g['tog']=[tog.get((a,c),0) for a,c in zip(g.q,g.cik)]
u=u.merge(g,on=K,how='left');
for c in('bought','nreal','top','sold','tog'):u[c]=u[c].fillna(0)
u['boss']=u.boss.fillna(False).astype(bool)
u['sig']=(u.bought>u.sold)&((u.nreal>=2)|(u.top>=250e3))
u['sz']=u.groupby('q').cap.transform(lambda x:pd.qcut(x,3,labels=False))
R=d.sql("select cusip,q,r,c2 from ret").df();rd={(a,b):(c,e) for a,b,c,e in zip(R.cusip,R.q,R.r,R.c2)}
def fwd(h,gone):
    out=[]
    for c,q in zip(u.cusip,u.q):
        v=1.
        if q+pd.offsets.QuarterEnd(h)>pd.Timestamp('2026-06-30'):out.append(np.nan);continue
        for _ in range(h):
            r,c2=rd.get((c,q),(np.nan,None))
            if r!=r:v*=1+gone;break
            v*=1+r;q=q+pd.offsets.QuarterEnd(1);c=c2 if isinstance(c2,str) else c
        out.append(v-1)
    return np.array(out)
u['f1']=fwd(1,0);u['f1s']=fwd(1,-.3);u['f2']=fwd(2,0);u['f4']=fwd(4,0);u['past']=u.p/u.pprev-1
u.to_pickle('u.pkl2')
def ex(mask,col='f1',keys=('q','sz'),base=None):
    x=u[u[col].notna()];base=~x.sig if base is None else base
    m=x[~x.sig].groupby(list(keys))[col].mean().rename('m');y=x[mask[x.index]].join(m,on=list(keys));return (y[col]-y.m).groupby(y.q).mean()
def st(z,lag=0):
    z=z.dropna();n=len(z);e=z-z.mean();v=(e**2).sum()/n
    for l in range(1,lag+1):v+=2*(1-l/(lag+1))*(e.values[l:]*e.values[:-l]).sum()/n
    return f'{z.mean()*100:+.2f}% t={z.mean()/np.sqrt(v/(n-1)):.2f} quarters={n} positive={np.mean(z>0):.0%}'
S=u.sig
print('signals',S.sum(),'per quarter',S.groupby(u.q).sum().describe()[['min','50%','max']].tolist(),'gone within signals',(S&u.r.isna()).sum(),'others',(~S&u.r.isna()).sum(), (S&u.r.isna()).sum()/S.sum(),(~S&u.r.isna()).sum()/(~S).sum())
z=ex(S);print('MAIN',st(z));print('stress',st(ex(S,'f1s')));print('2013-19',st(z[z.index<'2020']),'| 2020-26',st(z[z.index>='2020']))
print('raw sig',u[S].groupby('q').f1.mean().mean(),'others',u[~S].groupby('q').f1.mean().mean(),'median excess per stock',(u.f1-u[~S].groupby(['q','sz']).f1.transform('mean').reindex(u.index)).describe()['50%'])
print('2q',st(ex(S,'f2'),1));print('4q',st(ex(S,'f4'),3))
u['pt']=u.groupby('q').past.transform(lambda x:pd.qcut(x,5,labels=False,duplicates='drop'))
few=u.n<=u.groupby('q').n.transform('median')
for n,m in {'2+ together':u.tog>=2,'1M+':u.bought>=1e6,'boss':u.boss,'<2B':u.cap<2e9,'few holders':few}.items():print(n,int((S&m).sum()),st(ex(S&m)))
print('match past',st(ex(S,keys=('q','sz','pt'))))
i=d.sql("select a.q,b.c/a.c-1 r from yq a join yq b on a.s='IWM' and b.s='IWM' and b.q=last_day(a.q+interval 3 month)").df().set_index('q').r
print('vs IWM',st(u[S].groupby('q').f1.mean()-i),'| others vs IWM',st(u[~S].groupby('q').f1.mean()-i))
print((z*100).round(1).to_dict().__repr__().replace("Timestamp",""))
