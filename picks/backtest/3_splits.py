import duckdb
d=duckdb.connect('bt.db')
d.sql("""create or replace table s1 as select a.cusip,a.q,avg((abs(b.sh/a.sh-1)<.005)::int) same,mode(round(ln(b.sh/a.sh),2)) filter(abs(b.sh/a.sh-1)>=.03) mo,count(*) filter(abs(b.sh/a.sh-1)>=.03) nmo,list(b.sh/a.sh) l from m a join m b on a.cusip=b.cusip and a.mgr=b.mgr and b.q=last_day(a.q+interval 3 month) group by all having count(*)>=4 and avg((abs(b.sh/a.sh-1)<.005)::int)<.05
 union all select c.cusip,c.q,avg((abs(b.sh/a.sh-1)<.005)::int),null,null,list(b.sh/a.sh) from succ c join m a on a.cusip=c.cusip and a.q=c.q join m b on b.cusip=c.c2 and b.mgr=a.mgr and b.q=last_day(c.q+interval 3 month) group by all""")
