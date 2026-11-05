import sys,re
sys.path.insert(0,'<REPO>/test')
import client_settings as c
x=open('<REPO>/assets/29oct2012/gameSettings_with_fixes.xml',encoding='utf-8').read()
seen=set()
for code,mult in re.findall(r'<strength code="([^"]+)" mult="([^"]+)"',x):
    u=c.settings()['units'].get(code)
    if not u or not u['strength']: continue
    s=int(u['strength']); v=s*float(mult)
    if v!=int(v) and (code,mult) not in seen:
        seen.add((code,mult)); print(code, s, mult, 'server', v, 'client', int(v))
