import sys
sys.path.insert(0,'<REPO>/test')
import client_settings as c
s=c.settings()
chains=s['chains']
from collections import Counter
multi=Counter()
for code,u in s['units'].items():
    ks=[k for k in u['types'] if k in chains]
    if len(ks)>1: multi[tuple(u['types'])]+=1
    if any(t.startswith('mega_') for t in u['types']): print('mega', code, u['types'])
for k,v in multi.items(): print('multi-chain', k, v)
