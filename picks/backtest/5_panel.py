import duckdb,time;T=time.time()
d=duckdb.connect('bt.db');d.sql("set timezone='America/New_York';set memory_limit='11GB'")
Z="read_parquet('hf/zi/data/pit/knowledge_year=*/**/*.parquet',hive_partitioning=true,union_by_name=true)"
F="read_parquet('hf/fu/data/fundamentals_wide/**/*.parquet',union_by_name=true,hive_partitioning=true)"
d.sql(f"""create or replace table tx as select issuer_cik::bigint cik,event_date e,knowledge_date::timestamptz k,upper(trim(insider_name)) who,primary_role role,(is_officer or is_director) insider,is_ten_percent_owner own,transaction_code c,shares sh,price p,shares*price v,logical_transaction_id l,revision rev,operation op,accession_number acc
 from {Z} where transaction_code in('P','S') and not is_derivative and shares>0 and price>0 and knowledge_date>='2012-06-01'""")
d.sql(f"""create or replace table fy as select cik::bigint cik,period_end pe,accepted_at::timestamptz k,revenue rev,coalesce(net_income_to_common,net_income) ni,operating_cash_flow ocf from {F} where period_kind='year' and form like '10-K%' and accepted_at::date-period_end<500""")
d.sql(f"""create or replace table so as select cik::bigint cik,accepted_at::timestamptz k,period_end pe,shares_outstanding s from {F} where shares_outstanding>1000 and not isnan(shares_outstanding) and shares_outstanding_quality not in('understated_1e3','understated_1e6','invalid') and accepted_at::date-period_end<200""")
print(d.sql("select op,c,count(*) from tx group by all").df(),time.time()-T)
d.sql("create or replace table qs as select distinct q,(q::varchar||' 16:00:00')::timestamptz t from px")
d.sql("""create or replace table fq as select * from (select qs.q,f.*exclude(k),row_number() over(partition by qs.q,f.cik order by f.pe desc,f.k desc) n from qs join fy f on f.k<=qs.t and f.pe>qs.q-460) where n=1""")
d.sql("""create or replace table sq as select * from (select qs.q,s.cik,s.s,row_number() over(partition by qs.q,s.cik order by s.pe desc,s.k desc) n from qs join so s on s.k<=qs.t and s.pe>qs.q-300) where n=1""")
d.sql("""create or replace table u as select * from (select r.*,greatest(s.s,px.held)*r.p cap,f.rev,f.ni,f.ocf,pp.p pprev,row_number() over(partition by r.cik,r.q order by r.n desc) rn
 from ret r join px on px.cusip=r.cusip and px.q=r.q join fq f on f.cik=r.cik and f.q=r.q join sq s on s.cik=r.cik and s.q=r.q left join px pp on pp.cusip=r.cusip and pp.q=last_day(r.q-interval 3 month)) where rn=1 and p>=3 and cap between 3e8 and 1e10 and rev>0 and ni>0 and ocf>0""")
print(d.sql("select q,count(*) n,sum((r is null)::int) gone from u group by 1 order by 1").df().iloc[::5].to_string(),time.time()-T)
d.sql(r"""create or replace table it as select distinct on(q,cik,e,c,sh,p) * from (select qs.q,x.*,row_number() over(partition by qs.q,x.l order by x.rev desc,x.k desc) rr from tx x join qs on x.k<=qs.t and x.e between qs.q-90 and qs.q and x.op='UPSERT') where rr=1 and insider
 and not regexp_matches(who,'\b(l\.?\s?l\.?\s?c|l\.?\s?p|inc|ltd|corp|trust|fund|partners|holdings|capital|company|gp|group|management|foundation)\b','i') order by q,cik,e,c,sh,p,own""")
print(d.sql("select count(*) from it").fetchall(),time.time()-T)
