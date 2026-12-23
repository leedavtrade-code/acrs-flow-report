import duckdb,time;T=time.time()
d=duckdb.connect('bt.db');d.sql("set memory_limit='11GB';set preserve_insertion_order=false;set timezone='America/New_York'")
H="read_parquet('hf/f13/data/holdings/**/*.parquet',hive_partitioning=true,union_by_name=true)"
d.sql(f"""create or replace table m as select cusip,period_of_report q,manager_cik::bigint mgr,max(issuer_cik)::bigint cik,sum(shares_or_principal) sh,sum(value_usd) v
 from (select *,rank() over(partition by manager_cik,period_of_report order by accepted_at,accession_number) r from
   (select cusip,period_of_report,manager_cik,issuer_cik,shares_or_principal,value_usd,accepted_at,accession_number from {H}
    where shares_or_principal_type='SH' and put_call is null and not value_flagged and shares_or_principal>0 and value_usd>0 and length(cusip)=9 and issuer_cik is not null
    and period_of_report between '2013-06-30' and '2026-06-30' and period_of_report=last_day(period_of_report) and month(period_of_report)%3=0)) where r=1
 group by all""")
print('m',d.sql("select count(*) from m").fetchall(),time.time()-T)
d.sql("""create or replace table px as select cusip,q,mode(cik) cik,median(v/sh) p,quantile_cont(v/sh,.25) p25,quantile_cont(v/sh,.75) p75,count(*) n,sum(sh) held from m where v>=50000 group by all having count(*)>=3""")
d.sql("""create or replace table sp as select a.cusip,a.q,median(b.sh/a.sh) r,count(*) n from m a join m b on a.cusip=b.cusip and a.mgr=b.mgr and b.q=last_day(a.q+interval 3 month) group by all having count(*)>=3""")
print('sp',time.time()-T)
# successor cusip: same company, old one gone, new one just appeared
d.sql("""create or replace table succ as with g as(select a.cusip,a.q,a.cik from px a left join px b on a.cusip=b.cusip and b.q=last_day(a.q+interval 3 month) where b.cusip is null and a.q<'2026-06-30'),
 c as(select g.*,x.cusip c2 from g join px x on x.cik=g.cik and x.q=last_day(g.q+interval 3 month) and x.cusip<>g.cusip left join px y on y.cusip=x.cusip and y.q=g.q where y.cusip is null)
 select c.cusip,c.q,c.c2,median(b.sh/a.sh) r,count(*) n from c join m a on a.cusip=c.cusip and a.q=c.q join m b on b.cusip=c.c2 and b.mgr=a.mgr and b.q=last_day(c.q+interval 3 month) group by all having count(*)>=3""")
print('succ',d.sql("select count(*) from succ").fetchall(),time.time()-T)
d.sql("""create or replace table yh as select symbol s,report_date::date d,open::double o,close::double c,volume v from 'hf/db/data/US/stock_prices.parquet' where report_date>='2012-06-01'""")
d.sql("create or replace table yq as select s,last_day(d) q,arg_max(c,d) c,max(d) d from yh where month(d)%3=0 group by all having max(d)>=last_day(max(d))-5")
d.sql("create or replace table cu as select cusip,arg_max(ticker,last_seen) t,max(looks_like_fund::int) fund from 'hf/sm/data/cusip_map/*.parquet' group by 1")
print(d.sql("select q,count(*) n,count(distinct cik) c,sum((cik is null)::int) from px group by 1 order by 1").df().iloc[::6].to_string(),time.time()-T)
