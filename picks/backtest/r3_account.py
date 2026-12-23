exec(open('r2.py').read().split("if __name__")[0])
W=(~E.large)&E.cell.notna()&E.boss;e=E[W&(E.day<days[-13])].sort_values(['i','t'])
iwm=pd.read_pickle('iwm.pkl').reindex(days).ffill()
def sim(cost,slots=10,hold=10,entry='open',order=None,ev=e):
    by={k:g.j.values for k,g in ev.groupby('i')};c=C.ffill().values;o=O.values;cash=1.;pos=[];eq=[];n=skip=0
    for a in range(ev.i.min(),len(days)):
        for jj in by.get(a-1,[]):
            px=o[a,jj]
            if not px>0 or abs(c[a,jj]/px-1)>1:continue
            if len(pos)>=slots:skip+=1;continue
            val=min(cash,eq[-1]/slots);cash-=val;pos.append([jj,val*(1-cost/2)/px,a+hold-1]);n+=1
        for p in[p for p in pos if p[2]<=a]:cash+=p[1]*c[a,p[0]]*(1-cost/2);pos.remove(p)
        eq.append(cash+sum(p[1]*c[a,p[0]] for p in pos))
    s=pd.Series(eq,index=days[ev.i.min():]);return s,n,skip
def sm(s):
    y=(s.index[-1]-s.index[0]).days/365.25;r=s.pct_change();return f'{(s.iloc[-1]/s.iloc[0])**(1/y)*100-100:+.1f}%/yr drop {(s/s.cummax()-1).min()*100:.0f}% sharpe {r.mean()/r.std()*252**.5:.2f}'
b=iwm[days[e.i.min()]:]
print('IWM price only',sm(b),'| 2013-19',sm(b['2013':'2019']),'| 2020+',sm(b['2020':]))
for co in(.003,.006,.01,.015):
    s,n,k=sim(co);print(f'cost {co:.1%} trades {n} skipped {k}',sm(s),'| 2006-12',sm(s[:'2012']),'| 2013-19',sm(s['2013':'2019']),'| 2020+',sm(s['2020':]))
