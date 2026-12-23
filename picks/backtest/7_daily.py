import duckdb,numpy as np,pandas as pd,time;T=time.time()
d=duckdb.connect('bt.db',read_only=True);d.sql("set timezone='America/New_York'")
# events: first day (filing known) the rule turns on, none in the prior 90 days; survivors with Yahoo prices
x=d.sql(r"""select x.cik,e,k,who,c,sh,p from tx x where op='UPSERT' and rev=1 and insider and k>='2013-01-01' and not regexp_matches(who,'\b(l\.?\s?l\.?\s?c|l\.?\s?p|inc|ltd|corp|trust|fund|partners|holdings|capital|company|gp|group|management|foundation)\b','i') and cik in (select cik from u)""").df().drop_duplicates(['cik','e','c','sh','p'])
uu=d.sql("select u.cik,u.q,u.p,u.cap,cu.t from u join cu using(cusip) where cu.t in (select distinct s from yh)").df()
P=d.sql("select s,d,o,c from yh where s in (select t from cu join u using(cusip)) and o>0 and c>0").df()
C=P.pivot_table(index='d',columns='s',values='c');O=P.pivot_table(index='d',columns='s',values='o').reindex_like(C);days=C.index;print('px',C.shape,time.time()-T)
x['day']=x.k.dt.tz_convert('America/New_York').dt.tz_localize(None).dt.normalize();x['v']=x.sh*x.p
ev=[];ref={k:g.sort_values('q') for k,g in uu.groupby('cik')}
for cik,g in x.groupby('cik'):
    if cik not in ref or not (g.c=='P').any():continue
    last=None
    for D in np.unique(g[g.c=='P'].day.values):
        z=ref[cik];z=z[(z.q<D)&(z.q>=D-np.timedelta64(100,'D'))]
        if not len(z):continue
        z=z.iloc[-1];h=g[(g.day<=D)&(g.e>=D-np.timedelta64(90,'D'))&(g.p.between(.5*z.p,2*z.p))]
        b=h[h.c=='P'].groupby('who').v.sum();on=len(b)and b.sum()>h[h.c=='S'].v.sum() and((b>=25e3).sum()>=2 or b.max()>=250e3)
        if on:
            if last is None or D-last>np.timedelta64(90,'D'):ev.append((z.t,D,z.q))
            last=D
ev=pd.DataFrame(ev,columns=['t','D','q']).drop_duplicates();print('events',len(ev),time.time()-T)
by=uu.groupby('q').t.apply(lambda s:[a for a in set(s) if a in C]).to_dict();res=[]
for h in(5,21,63):
    F=(C.shift(-h)/O.shift(-1)-1).where(lambda v:v.abs()<3);r=[]     # buy next open, sell close h days later
    for t,D,q in ev.itertuples(index=False):
        i=days.searchsorted(D,'right')-1
        if t in F and F[t].iloc[i]==F[t].iloc[i]:r.append((days[i],F[t].iloc[i]-F.iloc[i][by[q]].mean()))
    r=pd.DataFrame(r,columns=['d','x']);m=r.groupby(r.d.dt.to_period('M')).x.mean()
    print(h,'days: n',len(r),f'mean {r.x.mean()*100:+.2f}% median {r.x.median()*100:+.2f}% | month-by-month {m.mean()*100:+.2f}% t={m.mean()/m.std()*len(m)**.5:.2f} months={len(m)} | <2020 {m[m.index<"2020-01"].mean()*100:+.2f}% after {m[m.index>="2020-01"].mean()*100:+.2f}%')
print(time.time()-T)
