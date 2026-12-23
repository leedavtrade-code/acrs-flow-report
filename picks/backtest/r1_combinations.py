import duckdb,numpy as np,pandas as pd,sys
d=duckdb.connect('bt.db',read_only=True);d.sql("set timezone='America/New_York'")
F="read_parquet('hf/fu/data/fundamentals_wide/**/*.parquet',union_by_name=true,hive_partitioning=true)"
u=pd.read_pickle('u.pkl2').drop(columns=['pt'],errors='ignore')
QE=pd.offsets.QuarterEnd
# momentum: chain four past quarterly returns; follow the share class back through cusip changes
R=d.sql("select cusip,q,r,c2 from ret").df();back={}
for a,q,r,c2 in zip(R.cusip,R.q,R.r,R.c2):
    if r==r: back[(c2 if isinstance(c2,str) else a,q+QE(1))]=(a,q,r)
def mom(c,q):
    v=1
    for _ in range(4):
        z=back.get((c,q))
        if z is None:return np.nan
        c,q,r=z;v*=1+r
    return v-1
u['mom']=[mom(c,q) for c,q in zip(u.cusip,u.q)]
a=d.sql(f"""with f as(select cik::bigint cik,accepted_at::timestamptz k,period_end pe,coalesce(net_income_to_common,net_income) ni,operating_cash_flow ocf,total_assets ta,share_repurchase rp,stock_issued si from {F} where period_kind='year' and form like '10-K%')
 select * from (select u.q,u.cik,f.*exclude(cik,k),row_number() over(partition by u.q,u.cik order by f.pe desc,f.k desc) n from u join f using(cik) where f.k<=(u.q::date::varchar||' 16:00:00')::timestamptz and f.pe>u.q::date-460) where n=1""").df()
u=u.merge(a.drop(columns=['n','pe']),on=['q','cik'],how='left')
e=d.sql(f"""with f as(select cik::bigint cik,accepted_at::timestamptz k,period_end::date pe,coalesce(net_income_to_common,net_income) ni from {F} where period_kind='quarter' and net_income is not null and not isnan(net_income)),
 k as(select u.q,u.cik,f.pe,f.ni,row_number() over(partition by u.q,u.cik,f.pe order by f.k desc) n from u join f using(cik) where f.k<=(u.q::date::varchar||' 16:00:00')::timestamptz and f.pe>u.q::date-600),
 z as(select * from k where n=1), l as(select q,cik,max(pe) pe from z group by all having max(pe)>q::date-200)
 select l.q,l.cik,arg_min(a.ni-b.ni,abs(l.pe-b.pe-365)) de from l join z a on a.q=l.q and a.cik=l.cik and a.pe=l.pe join z b on b.q=l.q and b.cik=l.cik and l.pe-b.pe between 350 and 380 group by all""").df()
u=u.merge(e,on=['q','cik'],how='left')
h=d.sql("select cusip,q,n from px").df();N={(c,q):n for c,q,n in zip(h.cusip,h.q,h.n)}
u['br']=[np.log(N[(c,q-QE(1))]/N[(c,q-QE(2))]) if (c,q-QE(1)) in N and (c,q-QE(2)) in N else np.nan for c,q in zip(u.cusip,u.q)]
rk=lambda s:s.groupby(u.q).rank(pct=True)
u['Momentum']=rk(u.mom);u['Value']=rk(rk(u.ni_y if 'ni_y' in u else u.ni)/1 if 0 else rk((u.ni_y if 'ni_y' in u else u.ni)/u.cap)+rk((u.ocf_y if 'ocf_y' in u else u.ocf)/u.cap))
u['Quality']=rk(rk(u.ni/u.ta)+rk(u.ocf/u.ta));u['Buyback']=rk((u.rp.fillna(0)-u.si.fillna(0))/u.cap);u['Earnings improving']=rk(u.de/u.cap);u['Funds arriving']=rk(u.br)
six=['Momentum','Value','Quality','Buyback','Earnings improving','Funds arriving'];cov=u[six].notna().sum(axis=1)
u['All-round']=rk(u[six].mean(axis=1).where(cov>=4))
print('coverage',u[six+['All-round']].notna().mean().round(2).to_dict())
# insider rule without routine buyers
t=d.sql("""select it.q,it.cik,it.who,it.c,it.v,it.p,it.e from it join u using(q,cik) where it.p between .5*least(u.p,coalesce(u.pprev,u.p)) and 2*greatest(u.p,coalesce(u.pprev,u.p))""").df()
Z="read_parquet('hf/zi/data/pit/knowledge_year=*/**/*.parquet',hive_partitioning=true,union_by_name=true)"
H=d.sql(f"select distinct issuer_cik::bigint cik,upper(trim(insider_name)) who,year(event_date) y,month(event_date) m from {Z} where transaction_code='P' and not is_derivative and event_date>='2010-01-01' and issuer_cik::bigint in(select cik from u)").df()
H=set(zip(H.cik,H.who,H.y,H.m));b=t[t.c=='P'].copy()
b['rout']=[all((c,w,x.year-k,x.month) in H for k in(1,2,3)) for c,w,x in zip(b.cik,b.who,b.e)];print('routine share of buys',b.rout.mean())
w=b[~b.rout].groupby(['q','cik','who']).v.sum().reset_index();g=w.groupby(['q','cik']).agg(ob=('v','sum'),ot=('v','max'),on=('v',lambda x:(x>=25e3).sum())).reset_index()
u=u.merge(g,on=['q','cik'],how='left');u['opp']=(u.ob.fillna(0)>u.sold)&((u.on>=2)|(u.ot>=250e3))
S=u.sig;inten=(u.bought/u.cap).where(S);u['heavy']=S&(inten>=inten.groupby(u.q).transform('median'))
G={}
for k in six+['All-round']:G[k]=u[k]>2/3
for k in six+['All-round']:G[k+' + insiders']=(u[k]>2/3)&S
G['Insiders, no routine']=u.opp;G['Insiders, heavy']=u.heavy
def ex(m,col='f1',base=None):
    b=(~m if base is None else base);b=u[b&u[col].notna()].groupby(['q','sz'])[col].mean().rename('m')
    y=u[m&u[col].notna()].join(b,on=['q','sz']);return (y[col]-y.m).groupby(y.q).mean()
def T(z):return z.mean()/z.std()*len(z)**.5
def turn(m):
    s=u[m].groupby('q').cusip.apply(set);return np.mean([len(s.iloc[i]-s.iloc[i-1])/len(s.iloc[i]) for i in range(1,len(s))])
if __name__=='__main__':
    A=[]
    for k,m in G.items():
        z=ex(m);z=z[z.index<'2020-01-01'];A.append((k,int((m&(u.q<'2020-01-01')).sum()),z.mean()*100,T(z),(z>0).mean()))
    print('EXPLORE 2013-2019 only');print(pd.DataFrame(A,columns=['group','n','excess %/q','t','pos']).round(2).sort_values('t',ascending=False).to_string(index=False))
    u.to_pickle('u3.pkl');pd.to_pickle(G,'G.pkl')
