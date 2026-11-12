"""Emülatör denemesi için kaydın bir kopyasını hazırlar: denenecek binaları ve eşyaları doğrudan kayda ekler.

Kullanım (depo kökünden): python turkce/araclar/emulator/kayit_kur.py <kaynak save.db> <hedef save.db> <kur.json>
kur.json: {"oturum": "<session id>",
           "nesneler": [{"itemName": "Neighborhood", "position": "52,58,0", "state": "20"}, ...],
           "esyalar": {"B655": 5}, "oyuncu": {"energy": 40},
           "bosalt": [x1, y1, x2, y2]}
"bosalt": kare içindeki (x1 <= x <= x2, y1 <= y <= y2) nesneleri siler; bina koymak için yer açar.
Her nesneye kaydın globalObjectId sayacından yeni bir numara verilir (sunucunun "place" adımı gibi). Kaynak dosya
değişmez; hedef üzerine yazılır. Yazdığı numaraları ekrana basar.
"""
import json
import pickle
import shutil
import sqlite3
import sys


def main(kaynak, hedef, kur_yolu):
    kur = json.load(open(kur_yolu, encoding="utf-8"))
    if kaynak != hedef:
        shutil.copyfile(kaynak, hedef)
    baglanti = sqlite3.connect(hedef)
    anahtar = "session:" + kur["oturum"]
    veri = pickle.loads(baglanti.execute("select data from sessions where session_id=?", (anahtar,)).fetchone()[0])
    bilgi = veri["user_object"]["userInfo"]
    dunya = bilgi["world"]
    if kur.get("bosalt"):
        x1, y1, x2, y2 = kur["bosalt"]
        kalan = []
        for nesne in dunya["objects"]:
            x, y = (int(float(v)) for v in str(nesne.get("position", "0,0")).split(",")[:2])
            if x1 <= x <= x2 and y1 <= y <= y2:
                print("silindi:", nesne["id"], nesne["itemName"], nesne["position"])
            else:
                kalan.append(nesne)
        dunya["objects"] = kalan
    for nesne in kur.get("nesneler", []):
        dunya["globalObjectId"] += 1
        yeni = {"id": dunya["globalObjectId"], "referenceItem": None, "lastUpdated": 0}
        yeni.update(nesne)
        dunya["objects"].append(yeni)
        print("eklendi:", yeni["id"], yeni["itemName"], yeni["position"], "durum", yeni.get("state"))
    esyalar = bilgi["player"]["inventory"]["items"]
    for kod, sayi in kur.get("esyalar", {}).items():
        esyalar[kod] = esyalar.get(kod, 0) + sayi
    bilgi["player"].update(kur.get("oyuncu", {}))
    baglanti.execute("update sessions set data=? where session_id=?", (pickle.dumps(veri), anahtar))
    baglanti.commit()
    baglanti.close()


if __name__ == "__main__":
    main(*sys.argv[1:4])
