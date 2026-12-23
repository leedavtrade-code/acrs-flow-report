import numpy as np,pandas as pd,sys,time;T0=time.time()
z=pd.read_pickle('ev_in.pkl');C=z['C'];O=z['O'];DV=z['DV'];raw=z['raw'];E=pd.read_pickle('events.pkl');days=C.index
elig=(raw>=3)&(DV>=2e6);big=DV>=50e6;r21=C/C.shift(21)-1;up=(C>C.rolling(50).mean())&(C>C.rolling(200).mean())
q=r21.where(elig).rank(axis=1,pct=True);cell=(np.ceil(q*5).clip(1,5)+5*big).where(elig&q.notna()).values      # 1-5 small, 6-10 large
E['i']=days.searchsorted(E.D.values,'right')-1;col={c:j for j,c in enumerate(C.columns)};E=E[E.t.isin(col)];E['j']=E.t.map(col);i,j=E.i.values,E.j.values
E['cell']=cell[i,j];E['drop']=r21.values[i,j]<=-.10;E['up']=up.values[i,j];E['large']=E.cell>5;E['day']=days[i]
def excess(h,entry='open'):
    B=O.shift(-1) if entry=='open' else C.shift(-1)
    F=(C.shift(-h-(entry!='open'))/B-1);F=F.where(F.abs()<1).values;y=F[i,j].copy();m=np.full(len(E),np.nan)
    ev={}
    for n,a in enumerate(i):ev.setdefault(a,[]).append(n)
    for a,L in ev.items():
        f=F[a];c=cell[a];s={}
        for n in L:
            k=c[j[n]]
            if k!=k:continue
            if k not in s:
                g=(c==k)&~np.isnan(f);g[[j[x] for x in L]]=False;s[k]=f[g].mean() if g.sum()>=5 else np.nan
            m[n]=s[k]
    return y-m
V={'all':lambda e:e.D==e.D,'2+ insiders':lambda e:e.multi,'CEO/CFO':lambda e:e.boss,'$1M+':lambda e:e.mil,'after 10% fall':lambda e:e['drop'],'uptrend':lambda e:e.up}
def stat(x):
    x=x.dropna();m=x.groupby(E.day[x.index].dt.to_period('M')).mean();return len(x),m.mean()*100,m.mean()/m.std()*len(m)**.5,x.median()*100
COST={True:.0010,False:.0060}
if __name__=='__main__':
    ex=E.day.between('2013-01-01','2019-12-31');R=[]
    for h in(5,10,21):
        x=pd.Series(excess(h),index=E.index)
        for L in(False,True):
            for k,f in V.items():
                w=ex&(E.large==L)&E.cell.notna()&f(E);n,m,t,md=stat(x[w]);_,mc,tc,_=stat(x[w]-COST[L]);R.append((h,'large' if L else 'small',k,n,m,t,mc,tc,md))
    print(pd.DataFrame(R,columns='hold size version n gross% t net% t_net median%'.split()).round(2).sort_values('t_net',ascending=False).to_string(index=False),time.time()-T0)
