exec(open('r2.py').read().split("if __name__")[0])
import duckdb
W=(~E.large)&E.cell.notna()&E.boss;L=E.large&E.cell.notna()
def path(sh=0):          # average excess by piece, using event day i+sh
    ii=np.clip(i+sh,0,len(days)-25);out={}
    for n,(A,B) in {'day before filing':(C.shift(1),C),'filing day close to next open':(C,O.shift(-1)),'next open to close':(O.shift(-1),C.shift(-1)),'days 2-5':(C.shift(-1),C.shift(-5)),'days 6-10':(C.shift(-5),C.shift(-10)),'next open to day 10':(O.shift(-1),C.shift(-10)),'days 11-21':(C.shift(-10),C.shift(-21))}.items():
        F=(B/A-1);F=F.where(F.abs()<1).values;y=F[ii,j];c=cell[ii,j];m=np.full(len(E),np.nan)
        for a in np.unique(ii):
            L_=np.where(ii==a)[0]
            for k in np.unique(c[L_][~np.isnan(c[L_])]):
                g=(cell[a]==k)&~np.isnan(F[a]);m[L_[c[L_]==k]]=F[a][g].mean() if g.sum()>=5 else np.nan
        out[n]=pd.Series(y-m,index=E.index)
    return out
a=path()
for nm,w in(('SMALL CEO/CFO',W),('LARGE all',L)):
    print(nm)
    for k,x in a.items():
        r=[stat(x[w&p]) for p in(E.day<'2013',(E.day>='2013')&(E.day<'2020'),E.day>='2020')];print(f'  {k:32}',' | '.join(f'{b[1]:+.2f}% t={b[2]:.1f}' for b in r))
print('PLACEBO same stocks, shifted days, next open to day 10 (small boss) / next open to close')
for sh in(-120,-60,40,80):
    q_=path(sh);print('  shift',sh,[f'{stat(q_[k][W])[1]:+.2f}% t={stat(q_[k][W])[2]:.1f}' for k in('next open to day 10','next open to close')])
d=duckdb.connect()
X=z['X'];X=X[X.c=='P'].copy();xo=d.sql("select ticker t,tx_date::date e,filed_at::date f,shares::double sh from read_csv('dl/xoo.csv',all_varchar=true) where tx_code='P' and shares<>'' and ticker<>'' and filed_at>='2020-06-01'").df()
X['e']=pd.to_datetime(X.e.astype(str),errors='coerce');xo['e']=pd.to_datetime(xo.e.astype(str),errors='coerce');mm=X[X.k>='2020-06-01'].merge(xo,on=['t','e','sh']);print('my date minus other dataset filed date, days:',(mm.k-pd.to_datetime(mm.f)).dt.days.value_counts(normalize=True).head(5).round(4).to_dict(),len(mm))
x=a['next open to day 10'][W].dropna();print('trim: drop top 1%:',f"{x[x<x.quantile(.99)].mean()*100:.2f}",'mean',f'{x.mean()*100:.2f}','win rate',f'{(x>0).mean():.2f}')
yr=a['next open to day 10'][W].groupby(E.day.dt.year).agg(['mean','median','count']);yr[['mean','median']]*=100;print(yr.round(2).T.to_string())
v=DV.values[i,j];x=a['next open to day 10']
for lo,hi in((2e6,5e6),(5e6,15e6),(15e6,50e6)):print('daily volume',lo/1e6,hi/1e6,stat(x[W&(v>=lo)&(v<hi)]))
