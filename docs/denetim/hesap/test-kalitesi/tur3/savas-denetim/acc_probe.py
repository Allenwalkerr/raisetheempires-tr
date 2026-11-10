def t3(x): return int(x*1000)/1000
hv={'poor':(1.11,0.75),'good':(0.99,0.25),'great':(0.75,0.0)}
rolls=[int(i)/1000 for i in range(0,1001)]
bad=0
for g,(c0,d0) in hv.items():
  for research in ([],[10],[10,10]):
    for th in (-198,-99,0,99,198):
        # server
        c,d=c0,d0
        for a in research: c-=float(a)/100; d-=float(a)/100
        acc=th*0.01; sc,sd=c-acc,d-acc
        # client
        m=0
        for a in research: m=t3(m+float(a)*0.01)
        if th!=0: m+=th*0.01
        m=t3(m)
        cc,cd=(c0-m,d0-m) if m!=0 else (c0,d0)
        for r in rolls:
            s=('g' if r<sd else 'c' if r>=sc else 'd'); k=('g' if r<cd else 'c' if r>=cc else 'd')
            if s!=k: bad+=1; print(g,research,th,r,s,k,sc,sd,cc,cd)
print('bad',bad)
