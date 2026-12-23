import re
src=open(__import__('pathlib').Path(__file__).with_name('6_test.py')).read();pre=src[src.index('def ex('):src.index("S=u.sig\n")]
import duckdb,numpy as np,pandas as pd
d=duckdb.connect('bt.db',read_only=True);u=pd.read_pickle('u.pkl2');u['sz']=u.sz
exec(pre);S=u.sig
y=d.sql("select u.cusip,u.q,b.c/a.c-1 yr from u join cu on cu.cusip=u.cusip join yq a on a.s=cu.t and a.q=u.q join yq b on b.s=cu.t and b.q=last_day(u.q+interval 3 month) where a.c>0").df()
u=u.merge(y,on=['cusip','q'],how='left');S=u.sig
ok=(u.yr-u.f1).abs()<.25;u.loc[~ok,'yr']=np.nan
x=d.sql(r"""with t as(select cik::bigint cik,tx_date::date e,filed_at::date f,upper(insider_name) who,insider_title ti,tx_code c,shares::double sh,price_per_share::double p from read_csv('dl/xoo.csv',all_varchar=true) where tx_code in('P','S') and price_per_share<>'' and shares<>''),
j as(select distinct u.q,u.cik,t.who,t.c,t.e,t.sh,t.p from t join u on u.cik=t.cik and t.e between u.q::date-90 and u.q::date and t.f<=u.q::date and t.p between .5*least(u.p,coalesce(u.pprev,u.p)) and 2*greatest(u.p,coalesce(u.pprev,u.p)) where not regexp_matches(who,'\b(llc|lp|l\.p|inc|ltd|corp|trust|fund|partners|holdings|capital|company|gp|group|management|foundation)\b','i') and not (ti ilike '%10%%' and not ti ilike '%dir%')),
w as(select q,cik,who,sum(sh*p) v from j where c='P' group by all) select q,cik,sum(v) b,count(*) filter(v>=25000) n,max(v) m from w group by all""").df()
so=u.merge(x,on=['q','cik'],how='left');xs=(so.n_y>=2)|(so.m>=250e3)
m=so.q>='2013-06-30';a=so.sig&m
print('our signals',a.sum(),'also in other dataset',(a&xs).sum()/a.sum()); so2=(xs&(so.b>so.sold));print('signals built from other dataset',so2.sum(),st(ex(pd.Series(so2.values,index=u.index)))) 

sg=ex(S);print('CI per quarter',[round(100*(sg.mean()+k*sg.std()/len(sg)**.5),2) for k in(-2,2)])
print('placebo: random same-size picks, share with |t|>2:',np.mean([abs((lambda z:z.mean()/z.std()*len(z)**.5)(ex(pd.Series(np.random.default_rng(i).random(len(u))<S.mean(),index=u.index))))>2 for i in range(60)]))
z=u[S].groupby('q').f1.mean();
yr=so.q.astype(str).str[:4];a=so.sig
print(pd.DataFrame({'ours':a.groupby(yr).sum(),'other':so2.groupby(yr).sum(),'both':(a&so2).groupby(yr).sum()}).T.to_string())
r=so.q>='2020-06-30';print('since mid-2020: ours in other',(a&so2&r).sum()/(a&r).sum(),'other in ours',(a&so2&r).sum()/(so2&r).sum())
zz=sg[sg.index>='2020-06-30'];print('same quarters ours',st(zz),'| other',st(ex(pd.Series((so2&r).values,index=u.index))))
