exec(open('r2.py').read().split("if __name__")[0])
P={'2006-12':E.day<'2013-01-01','2020-26':E.day>='2020-01-01'};P['pooled']=P['2006-12']|P['2020-26']
for h,L,k in((5,True,'all'),(10,False,'CEO/CFO'),(5,True,'$1M+')):
    for en in('open','close'):
        x=pd.Series(excess(h,en),index=E.index);w=(E.large==L)&E.cell.notna()&V[k](E)
        for p,m in P.items():
            n,g,tg,md=stat(x[w&m]);_,c,tc,_=stat(x[w&m]-COST[L]);print(h,'large' if L else 'small',k,'buy at',en,p,f'n={n} gross {g:+.2f}% t={tg:.2f} | net {c:+.2f}% t={tc:.2f} median {md:+.2f}%')
