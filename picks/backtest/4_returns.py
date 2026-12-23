import duckdb,numpy as np,pandas as pd,time
d=duckdb.connect('bt.db')
C=sorted({a/b for a in(1,2,3,4,5,6,7,8,9,10,12,15,20,25,30,35,40,50,60,75,80,100,125,150,200,250) for b in(1,2,3,4,5,6,7,8,9,10,12,15,20,25,30,35,40,50,60,75,80,100,125,150,200,250) if (a==1 or b==1 or (a,b) in((3,2),(4,3),(5,4),(6,5),(5,2),(2,3),(2,5))) and a!=b})
C=np.array(C)
x=d.sql("""select a.cusip,a.q,a.cik,a.p,a.p25,a.p75,a.n,coalesce(b.p,c.p) p2,coalesce(b.n,c.n) n2,case when b.p is not null then s.r else u.r end m,case when b.p is not null then s.n else u.n end mn,b.p is null and c.p is not null linked,u.c2
 from px a left join px b on a.cusip=b.cusip and b.q=last_day(a.q+interval 3 month) left join sp s on s.cusip=a.cusip and s.q=a.q
 left join succ u on u.cusip=a.cusip and u.q=a.q left join px c on c.cusip=u.c2 and c.q=last_day(a.q+interval 3 month) where a.q<'2026-06-30'""").df()
l=d.sql("select cusip,q,same,l from s1").df();
def best(l):
    l=np.asarray(l);h=(np.abs(l[:,None]/C[None]-1)<.01).mean(0);i=h.argmax();return h[i],C[i]
z=[best(v) for v in l.l];l['h']=[a for a,_ in z];l['cand']=[b for _,b in z]
x=x.merge(l[['cusip','q','same','h','cand']],on=['cusip','q'],how='left')
use=((x.same<.05)&(x.h>=.12)&(np.abs(np.log(x.m/x.cand))<.25)).values;cand=x.cand.fillna(1).values
# a new cusip with an unrecognised ratio is a merger into something else: treat it as gone
bad=x.linked&~use&(np.abs(np.log(x.m.fillna(1)))>.05)
x['f']=np.where(use,cand,1.);x['r']=np.where(bad,np.nan,x.p2*x.f/x.p-1);x.loc[bad,'linked']=False
x['c2']=x.c2.where(x.linked)
d.register('xx',x);d.sql("create or replace table ret as select * from xx")
v=d.sql("""select r.*,a.c yc,b.c yc2,b.c/a.c-1 yr,cu.t from ret r join cu on cu.cusip=r.cusip join yq a on a.s=cu.t and a.q=r.q join yq b on b.s=cu.t and b.q=last_day(r.q+interval 3 month) where a.c>0 and r.p>=3 and r.r is not null""").df()
e=(v.r-v.yr).abs();print('checked',len(v),'within 1pt',(e<.01).mean(),'5pt',(e<.05).mean(),'>25pt',(e>.25).mean(),'corr',v.r.clip(-1,3).corr(v.yr.clip(-1,3)),'mean',v.r.clip(-1,3).mean(),v.yr.clip(-1,3).mean())
print('by yr',e.gt(.05).groupby(v.q.astype(str).str[:4]).mean().round(3).to_dict())
print(v[e>.25][['t','q','p','p2','m','mn','f','r','yc','yc2','yr']].sample(25,random_state=1).to_string())
print('split used',use.sum(),'linked',x.linked.sum(),'gone',x.r.isna().sum(),len(x))
g=x[x.r.isna()&(x.p>=3)];print('gone per year',g.groupby(g.q.astype(str).str[:4]).size().to_dict())
