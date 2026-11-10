import math, random
def t3(x): return int(x*1000)/1000
def f3(x): return math.floor(x*1000)/1000
def finish(d, up, mult):
    d, up = math.ceil(d*mult), math.ceil(up*mult)
    if d - up == 0: d += 1
    return d
rng=random.Random(1); found=0
for i in range(2000000):
    d = rng.choice([rng.uniform(0,3), rng.uniform(0,400)])
    s = d*(1+25/100); sd, su = f3(s), f3(s-d)
    c = t3(d + d*25/100); cd, cu = t3(c), t3(c-d)
    for mult in (1,1.5,0.1):
        if finish(sd,su,mult)!=finish(cd,cu,mult):
            found+=1
            if found<5: print(repr(d), mult, finish(sd,su,mult), finish(cd,cu,mult), sd,su,cd,cu)
print('found', found)
