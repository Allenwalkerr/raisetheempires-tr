import sys, importlib.util
sys.path.insert(0, '<REPO>/turkce/araclar')
spec = importlib.util.spec_from_file_location('abcdis', '<REPO>/turkce/araclar/abc.py')
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
def traits(self, r):
    out = []
    for _ in range(r.u30()):
        name = self.mname(r.u30()); kind = r.u8(); k = kind & 0x0F
        t = {"name": name, "kind": k}
        if k in (0, 6):
            r.u30(); t["type"] = self.mname(r.u30()); vi = r.u30()
            if vi:
                vk = r.u8(); t["val"] = (vk, vi)
        elif k in (1, 2, 3):
            r.u30(); t["method"] = r.u30(); t["kind"] = ("method", "getter", "setter")[k - 1]
        elif k == 4: r.u30(); r.u30()
        elif k == 5: r.u30(); t["method"] = r.u30()
        if kind & 0x40:
            for _ in range(r.u30()): r.u30()
        out.append(t)
    return out
m.ABC.traits = traits
import re
rx = re.compile(sys.argv[1])
for abc in m.load('<REPO>/assets/ZGame.109338.swf'):
    for i, inst in enumerate(abc.instances):
        if rx.search(inst["name"]):
            for st, ts in (("", inst["traits"]), ("static ", abc.classes[i]["traits"])):
                for t in ts:
                    if "val" in t:
                        vk, vi = t["val"]
                        v = {0x03: lambda: abc.ints[vi], 0x04: lambda: abc.uints[vi], 0x06: lambda: abc.doubles[vi], 0x01: lambda: abc.strings[vi]}.get(vk, lambda: (vk, vi))()
                        print(inst["name"], st + t["name"], repr(v))
