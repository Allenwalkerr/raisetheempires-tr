import math
def t3(x): return int(x*1000)/1000
def f3(x): return math.floor(x*1000)/1000
def finish(d, up, mult):
    d, up = math.ceil(d*mult), math.ceil(up*mult)
    if d - up == 0: d += 1
    return d
def server(base, S):
    d = base + max(-S, -base)
    s = d*(1+25/100); return f3(s), f3(s-d)
def client(base, S):
    d = max(base - S, 0)
    c = t3(d + d*25/100); return t3(c), t3(c-d)
n=0
for A in range(10, 301):
  for D in range(10, 301):
    for L in range(1, D+1):
        base = 25*(3*A+L)/(3*L+A)/100*D
        if 5 < base < 5.02:
            a=finish(*server(base,5),1); b=finish(*client(base,5),1)
            if a!=b:
                n+=1
                if n<6: print('A',A,'D',D,'L',L,'base',repr(base),'server',a,'client',b, server(base,5), client(base,5))
print(n)
