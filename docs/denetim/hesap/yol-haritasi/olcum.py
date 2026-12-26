"""Yol haritasının sayıları (docs/YOL-HARITASI.md): istemcinin kapalı sistemleri ve sunucunun boş cevapları.

    python docs/denetim/hesap/yol-haritasi/olcum.py

Okunan: assets/ZGame.109338.swf (turkce/araclar/abc.py ile bayt kodu), assets/29oct2012/gameSettings_with_fixes.xml,
empires-server.py (call_response içindeki functionName dalları; zincirde ilk dal geçerli) ve assets/ altındaki dosyalar.
Hiçbir şey yazmaz.

Sınırlar: dosya listesi yalnızca istemci kodunda düz metin olarak geçen yollardır (birleştirilerek kurulan yollar ve
XML'den gelenler sayılmaz). "Boş cevap" = dalın tek satırı dummy_response(); bu bir sistemin bozuk olduğunu tek başına
kanıtlamaz (bazı çağrılar yalnızca "gördüm" bildirimidir), yalnızca sunucuda karşılığı olmadığını gösterir.
"""
import importlib.util
import os
import re
import sys
from collections import defaultdict

TOP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))
sys.path.insert(0, os.path.join(TOP, "turkce", "araclar"))  # abc.py imports swf
_spec = importlib.util.spec_from_file_location("rte_abc", os.path.join(TOP, "turkce", "araclar", "abc.py"))
abc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(abc)

# A system of the client: a regular expression over its class names.
SISTEMLER = {
    "Dünya Hakimiyeti": "Domination",
    "Ölüm Maçı": "DeathMatch",
    "İttifak / Klan": "Clan|Alliance",
    "Esir Kampı": "Prison",
    "Liderlik tablosu": "Leaderboard",
    "İstihbarat Karargâhı": "Espionage",
    "Gizemli birim": "UnitDrop|MysteryUnit",
    "Süper maden": "SuperOre",
    "Enerji vericisi": "Energi[sz]er|EnergyBooster",
    "Kara Borsa": "BlackMarket",
    "Z-Çarpıştırıcı / Üreteç": "ZCollider|ZGenerat",
    "Harikalar": "Wonder",
    "Çekiliş": "Raffle",
    "Kavga ölçer": "FightMeter",
}


def main():
    texts = {}
    for unit in abc.load(os.path.join(TOP, "assets", "ZGame.109338.swf")):
        for m, code in unit.bodies.items():
            texts[unit.owner.get(m, ("?", "m%d" % m))] = "\n".join(abc.disasm(unit, code))

    # 1. experiments: the constants of ExperimentsManager, and those the server sends at login
    const = dict(re.findall(r"findproperty (\w+)\n\s+\d+ pushstring '([^']+)'", texts[("ExperimentsManager", "<cinit>")]))
    srv = open(os.path.join(TOP, "empires-server.py"), encoding="utf-8").read().replace("\r\n", "\n")
    block = srv[srv.find('"experiments": {'):srv.find('"completedQuests"')]
    sent = set(re.findall(r'"(empires?_\w+)"', block))
    print("1. İstemcinin deney sabiti: %d; empires-server.py'nin girişteki sabit bloğu: %d" % (len(const), len(sent)))
    extra = sorted(f for f in os.listdir(os.path.join(TOP, "sunucu")) if f.endswith(".py") and re.search(
        r'setdefault\("experiments"|\["experiments"\]\[|experiments\[', open(os.path.join(TOP, "sunucu", f),
                                                                          encoding="utf-8").read()))
    print("   Girişte ayrıca anahtar ekleyen modüller (bazıları bayrakla): %s" % ", ".join(extra))

    # 2. the server's answers to the client's AMF calls
    client_calls = {s for t in texts.values() for s in re.findall(r"pushstring '([A-Z]\w+Service\.\w+)'", t)}
    body = srv[srv.find("def call_response"):]
    body = body[:body.find("\ndef ", 10)]
    default = body[body.rfind("\n    else:"):]
    body = body[:body.rfind("\n    else:")]  # the last elif must not take in the else and what follows
    handler = {}
    for branch in re.split(r"\n    (?:el)?if reqq\.functionName == ", body)[1:]:
        name = branch.split("'")[1]
        lines = [l.strip() for l in branch.split("\n")[1:] if l.strip() and not l.strip().startswith("#")]
        handler.setdefault(name, lines)  # the first branch of the elif chain answers
    empty = sorted(n for n, lines in handler.items() if len(lines) == 1 and "dummy_response()" in lines[0])
    assert "dummy_response()" in default.split("\n")[2], default[:200]  # a call without a branch: empty answer
    print("2. İstemcinin çağrısı: %d; sunucuda dalı olan: %d; dalı olmayan: %s" % (
        len(client_calls), len(client_calls & set(handler)), ", ".join(sorted(client_calls - set(handler)))))
    unanswered = (client_calls - set(handler))
    print("   Boş cevap (dummy_response): dalı olan %d, dalsız (else) %d; istemcinin çağrısından boş cevaplanan %d" % (
        len(empty), len(unanswered), len(client_calls & set(empty)) + len(unanswered)))
    by_service = defaultdict(list)
    for n in empty:
        by_service[n.split(".")[0]].append(n.split(".")[1])
    for service, names in sorted(by_service.items(), key=lambda kv: -len(kv[1])):
        print("   %-26s %2d  %s" % (service, len(names), " ".join(names)))

    # 3. the systems: client code, files the code names and whether they are in assets/, XML
    names = set()
    for folder, _, files in os.walk(os.path.join(TOP, "assets")):
        names.update(f.lower() for f in files)

    def present(path):
        m = re.search(r"([^/]+\.swf)/", path)
        return (m.group(1) if m else os.path.basename(path)).lower() in names

    lines_of, strings_of = defaultdict(int), defaultdict(set)
    for (cls, _), t in texts.items():
        lines_of[cls] += t.count("\n")
        strings_of[cls].update(re.findall(r"pushstring '([^']+)'", t))
    print("3. Sistem                    sınıf  satır  dosya(var/istenen)  eksik")
    for name, rx in SISTEMLER.items():
        classes = [c for c in lines_of if re.search(rx, c)]
        files = sorted({s for c in classes for s in strings_of[c]
                        if "/" in s and re.search(r"\.(swf|png|jpg|mp3)$", s, re.I)})
        missing = [f for f in files if not present(f)]
        print("   %-24s %4d %6d   %2d/%-2d   %s" % (name, len(classes), sum(lines_of[c] for c in classes),
                                                  len(files) - len(missing), len(files),
                                                  ", ".join(os.path.basename(f) for f in missing)))

    # 4. World Domination's rules in the game's settings
    xml = open(os.path.join(TOP, "assets", "29oct2012", "gameSettings_with_fixes.xml"), encoding="utf-8").read()
    attrs = set(re.findall(r"\b(Domina\w+)=", xml))
    print("4. Dünya Hakimiyeti verisi: rütbe %d; Domina*/Dominance* adlı ayar %d (%d denge değeri, %d simge yolu)" % (
        len(re.findall(r"requiredDominance=", xml)), len(attrs),
        len([a for a in attrs if not a.endswith("Icon")]), len([a for a in attrs if a.endswith("Icon")])))

    # 5. who invades the player: writes into the player's own pvp.invaders
    print("5. pvp.invaders'a işgal yazan satırlar (empires-server.py):")
    for i, line in enumerate(srv.split("\n"), 1):
        if re.search(r'\["invaders"\]\[[^\]]+\]\s*=\s*\{', line):
            print("   %d: %s" % (i, line.strip()[:110]))


if __name__ == "__main__":
    main()
