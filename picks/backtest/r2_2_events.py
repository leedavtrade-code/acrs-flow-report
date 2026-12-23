import numpy as np,pandas as pd,time;from multiprocessing import Pool;T=time.time()
def one(a):
    t,g,px,idx=a;g=g.sort_values('k');out=[];last=None;k=g.k.values;e=g.e.values.astype('datetime64[ns]');D90=np.timedelta64(90,'D')
    g=g.assign(v=g.sh*g.p,e=e);pos=np.clip(idx.searchsorted(e,'right')-1,0,None);ref=px[pos];ok=np.abs(g.p.values/ref-1)<=.15
    g=g[(g.c=='S')|ok];
    for D in np.unique(g[g.c=='P'].k.values):
        h=g[(g.k.values<=D)&(g.e.values>=D-D90)];pb=h[h.c=='P'];b=pb.groupby('who').v.sum();r=b[b>=25e3]
        if len(b) and b.sum()>h[h.c=='S'].v.sum() and(len(r)>=2 or b.max()>=250e3):
            if last is None or D-last>D90:out.append((t,D,len(r)>=2,bool(pb[pb.who.isin(r.index)].role.isin(['CEO','CFO']).any()),b.sum()>=1e6))
            last=D
    return out
if __name__=='__main__':
    z=pd.read_pickle('ev_in.pkl');C=z['C'];raw=z['raw'];X=z['X'];X['k']=X.k.astype('datetime64[ns]');X['e']=X.e.astype('datetime64[s]');X=X[(X.e>=pd.Timestamp('2003-01-01'))&(X.e<=pd.Timestamp('2027-01-01'))];X['e']=X.e.astype('datetime64[ns]');X=X[(X.e<=X.k)&(X.e>=X.k-pd.Timedelta(days=90))&X.t.isin(C.columns)];print(len(X),time.time()-T)
    J=[(t,g,raw[t].ffill().values,C.index) for t,g in X.groupby('t') if (g.c=='P').any()]
    with Pool(4) as p:E=[z for r in p.imap_unordered(one,J,chunksize=20) for z in r]
    E=pd.DataFrame(E,columns=['t','D','multi','boss','mil']);E.to_pickle('events.pkl');print(len(E),E.groupby(E.D.dt.year).size().to_dict(),time.time()-T)
