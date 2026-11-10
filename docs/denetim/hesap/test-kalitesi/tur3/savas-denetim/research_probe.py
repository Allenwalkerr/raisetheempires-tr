import math
def t3(x): return int(x*1000)/1000
def f3(x): return math.floor(x*1000)/1000
def finish(d, up, mult):
    d, up = math.ceil(d*mult), math.ceil(up*mult)
    if d - up == 0: d += 1
    return d
found=0
for A in range(20, 400):
  for D in (100,150,200,225,250,300):
    for L in range(1, D+1):
        d = 25*(3*A+L)/(3*L+A)/100*D
        # server
        s = d*(1+25/100); s = s*(1+25/100)
        sd, su = f3(s), f3(s-d)
        # client
        c = t3(d + d*25/100); c = t3(c + c*25/100)
        cd, cu = t3(c), t3(c-d)
        for mult,name in ((1,'direct'),(1.5,'crit'),(0.1,'glance')):
            a, b = finish(sd,su,mult), finish(cd,cu,mult)
            if a!=b:
                found+=1
                if found<=6: print(name, 'A',A,'L',L,'D',D,'d',repr(d),'server',a,'client',b, sd,su,cd,cu)
print('found',found)
