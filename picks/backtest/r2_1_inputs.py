import duckdb,numpy as np,pandas as pd,time;from multiprocessing import Pool;T=time.time()
d=duckdb.connect();d.sql("set timezone='America/New_York'")
RX=r"'\b(l\.?\s?l\.?\s?c|l\.?\s?p|inc|ltd|corp|trust|fund|partners|holdings|capital|company|gp|group|management|foundation)\b'"
d.sql("create table yh as select symbol s,report_date::date d,open::double o,close::double c,volume::double v from 'hf/db/data/US/stock_prices.parquet' where report_date>='2004-12-01' and open>0 and close>0")
d.sql("create table mp as select cik::bigint cik,arg_max(ticker,last_seen) t from 'hf/sm/data/cusip_map/*.parquet' where cik is not null and ticker in(select distinct s from yh) and not looks_like_fund group by 1")
Z="read_parquet('hf/zi/data/pit/knowledge_year=*/**/*.parquet',hive_partitioning=true,union_by_name=true)"
X=d.sql(f"""select mp.t,event_date::date e,(knowledge_date::timestamptz)::date::timestamp k,upper(trim(insider_name)) who,primary_role role,transaction_code c,shares sh,price p from {Z} z join mp on mp.cik=z.issuer_cik::bigint
 where transaction_code in('P','S') and not is_derivative and shares>0 and price>0 and operation='UPSERT' and revision=1 and (is_officer or is_director) and not regexp_matches(insider_name,{RX},'i')""").df().drop_duplicates(['t','e','c','sh','p'])
P=d.sql("select yh.* from yh where s in(select t from mp)").df().drop_duplicates(['s','d'])
C=P.pivot(index='d',columns='s',values='c');keep=C.count(axis=1)>500;C=C[keep];O=P.pivot(index='d',columns='s',values='o').loc[C.index];V=(P.assign(x=P.c*P.v).pivot(index='d',columns='s',values='x')).loc[C.index]
sp=d.sql("select * from 'hf/db/data/US/stock_split_events.parquet'").df();print(sp.head(2).to_string())
f=pd.DataFrame(1.,index=C.index,columns=C.columns)
rc=[c for c in sp.columns if 'split' in c or 'ratio' in c][0]
for s,dt,r in zip(sp.symbol,pd.to_datetime(sp.report_date),sp[rc]):
    try:a,b=map(float,str(r).split(':'));k=a/b
    except Exception:continue
    if s in f:f.loc[f.index<dt,s]*=k
raw=C*f
pd.to_pickle(dict(C=C,O=O,DV=V.rolling(63,min_periods=40).mean(),raw=raw,X=X),'ev_in.pkl');print(C.shape,len(X),time.time()-T)
