import sys
sys.path.insert(0,'<REPO>/test')
import client_settings as c
s=c.settings(); ch=s['chains']
tys={tuple(u['types']) for u in s['units'].values()}
bad=0
for a in tys:
    ks=[k for k in a if k in ch]
    if len(ks)<2: continue
    for d in tys:
        g=set()
        for k in ks:
            great,poor=ch[k]
            g.add('poor' if set(poor)&set(d) else 'great' if set(great)&set(d) else 'good')
        if len(g)>1: bad+=1; print(a,d,g)
print('ambiguous pairs',bad)
