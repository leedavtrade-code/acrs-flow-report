import numpy as np,pandas as pd,duckdb,time;T0=time.time()
z=pd.read_pickle('ev_in.pkl')
d=duckdb.connect('tr.db',read_only=True);D=d.sql("select * from calls where L>5000 order by s,d").df();pr=d.sql("select symbol s,industry from (select *,row_number() over(partition by symbol order by report_date desc) r from 'hf/db/data/US/stock_profile.parquet') where r=1").df()
# universe here needs every stock with calls, not only insider filers
q=duckdb.connect();P=q.sql("select symbol s,report_date::date::timestamp d,open::double o,close::double c,volume::double v from 'hf/db/data/US/stock_prices.parquet' where report_date>='2006-06-01' and open>0 and close>0").df();P=P[P.s.isin(set(D.s))].drop_duplicates(['s','d'])
C=P.pivot(index='d',columns='s',values='c');keep=C.count(axis=1)>500;C=C[keep];O=P.pivot(index='d',columns='s',values='o').loc[C.index];DV=(P.assign(x=P.c*P.v).pivot(index='d',columns='s',values='x')).loc[C.index].rolling(63,min_periods=40).mean();days=C.index
sp=q.sql("select * from 'hf/db/data/US/stock_split_events.parquet'").df();f=pd.DataFrame(1.,index=C.index,columns=C.columns)
for s,dt,r in zip(sp.symbol,pd.to_datetime(sp.report_date),sp.split_factor):
    a,b=map(float,r.split(':'))
    if s in f and a>0 and b>0:f.loc[f.index<dt,s]*=a/b
el=(C*f>=3)&(DV>=2e6);r63=C/C.shift(63)-1;qq=r63.where(el).rank(axis=1,pct=True);cell=(np.ceil(qq*5).clip(1,5)+5*(DV>=50e6)).where(el&qq.notna()).values
F=(C.shift(-64)/O.shift(-2)-1);F=F.where(F.abs()<3).values
D['d']=pd.to_datetime(D.d.astype(str));D=D[D.s.isin(C.columns)].merge(pr,on='s',how='left').sort_values(['s','d']).reset_index(drop=True)
D['prev']=D.groupby('s').n.transform(lambda x:x.shift(1).rolling(4).mean());D['B1']=(D.n>=2)&(D.n>=2*D.prev)&D.prev.notna()
D['any']=D.n>0;D['B2']=False
for ind,g in D[D.industry.notna()].groupby('industry'):
    t=g.d.values;s=g.s.values;a=g['any'].values;o=np.argsort(t,kind='stable');t,s,a,ix=t[o],s[o],a[o],g.index.values[o];D60=np.timedelta64(60,'D');Y=np.timedelta64(365,'D')
    def share(hi,ex=None):
        l,r=np.searchsorted(t,hi-D60),np.searchsorted(t,hi);S=set(s[l:r]);A=set(s[l:r][a[l:r]]);return len(A),len(A)/len(S) if S else 0,len(S)
    for k in range(len(t)):
        n,x,m=share(t[k])                      # calls before this company's own call
        if n>=3 and x>=.2:
            n0,x0,m0=share(t[k]-Y)
            if m0>=3 and x>=1.5*x0:D.loc[ix[k],'B2']=True
i=days.searchsorted(D.d.values,'right')-1;j=D.s.map({c:k for k,c in enumerate(C.columns)}).values;D['i']=i;D['cell']=cell[i,j];D['y']=F[i,j]
m=pd.Series(np.nan,index=D.index)
for a,g in D[(D.B1|D.B2)&D.cell.notna()].groupby('i'):
    for k in g.cell.unique():
        w=(cell[a]==k)&~np.isnan(F[a]);w[[j[x] for x in g.index]]=False
        if w.sum()>=5:m[g.index[g.cell==k]]=F[a][w].mean()
D['x']=D.y-m;D['big']=D.cell>5;D['m']=D.d.dt.to_period('M')
def nw(x):
    e=x-x.mean();v=(e**2).mean()
    for l in(1,2):v+=2*(1-l/3)*(e.values[l:]*e.values[:-l]).mean()
    return x.mean()/np.sqrt(v/len(x))
def st(w,c=0):
    x=D[w&D.x.notna()];mm=(x.x-c).groupby(x.m).mean();return f'n={len(x)} {mm.mean()*100:+.2f}% t={nw(mm):.2f} median {x.x.median()*100:+.2f}%',mm.mean(),nw(mm)
print('ready',C.shape,time.time()-T0);go=[]
for b in('B1','B2'):
    for big in(False,True):
        c=.001 if big else .006;w=D[b]&(D.big==big)&D.cell.notna();e=w&D.d.between('2013-01-01','2019-12-31');a,g,t=st(e);print('EXPLORE',b,'large' if big else 'small',a,f'after cost {g*100-c*100:+.2f}%')
        if g-c>0 and t>=2:go.append((b,big,w,c))
for b,big,w,c in go:
    for nme,p in{'2008-12':D.d<'2013-01-01','2020-26':D.d>='2020-01-01','pooled':(D.d<'2013-01-01')|(D.d>='2020-01-01')}.items():print('CONFIRM',b,big,nme,st(w&p,c)[0])
if not go:print('nothing goes forward')
print(time.time()-T0)
