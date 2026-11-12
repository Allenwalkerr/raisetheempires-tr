// Oyunu tarayıcıda Ruffle (Flash öykünücüsü) ile açar ve verilen adımları uygular.
// Kullanım (sunucu açıkken, bkz. BENIOKU.md):
//   NODE_PATH=$(npm root -g) node turkce/araclar/emulator/oyun_ac.js <adimlar.json> <cikti_klasoru>
// adimlar.json: {"oturum": "<session çerezi>", "adres": "http://127.0.0.1:5055", "ruffle": "0.7.1",
//                "bekle": 15000, "adimlar": [["tikla", x, y], ["bekle", ms], ["resim", "ad"], ["surukle", x1, y1, x2, y2]]}
// x, y oyun alanının (1000x750) içindeki noktadır. Konsoldaki hatalar ve sayfa hataları en sonda yazılır.
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");

const ayar = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const cikti = process.argv[3] || ".";
const ADRES = ayar.adres || "http://127.0.0.1:5055";
const bekle = (ms) => new Promise((r) => setTimeout(r, ms));

(async () => {
  const tarayici = await chromium.launch({ args: ["--autoplay-policy=no-user-gesture-required"] });
  const baglam = await tarayici.newContext({ viewport: { width: 1100, height: 900 } });
  if (ayar.oturum) await baglam.addCookies([{ name: "session", value: ayar.oturum, url: ADRES }]);
  const sayfa = await baglam.newPage();
  const hatalar = [];
  sayfa.on("console", (m) => {
    const t = m.text();
    if (/ERROR|Error #|failed/i.test(t) && !/GL Driver|StatsManager\.count/.test(t)) hatalar.push(t);
  });
  sayfa.on("pageerror", (e) => hatalar.push("SAYFA HATASI " + e.message));
  // Sunucu istekleri (AMF) ne kadar sürdü: donma/kasma sunucudan mı, ölçmek için.
  const sureler = [];
  sayfa.on("requestfinished", (q) => {
    if (q.method() !== "POST") return;
    const t = q.timing();
    if (t.responseEnd > 0) sureler.push(Math.round(t.responseEnd));
  });
  // Sabit Ruffle sürümü; ses katmanı tıklamaları yuttuğu için gizlenir.
  await sayfa.route("**/ruffle.html", async (r) => {
    const cevap = await r.fetch();
    let metin = await cevap.text();
    metin = metin.replace('{autoplay: "on", LogLevel: "debug"}', '{autoplay: "on", unmuteOverlay: "hidden", LogLevel: "debug"}');
    metin = metin.replace('https://unpkg.com/@ruffle-rs/ruffle"', `https://unpkg.com/@ruffle-rs/ruffle@${ayar.ruffle || "0.7.1"}/ruffle.js"`);
    r.fulfill({ response: cevap, body: metin });
  });
  await sayfa.goto(`${ADRES}/ruffle.html`, { timeout: 60000 });
  const oyuncu = sayfa.locator("#ruffle > *").first();
  await oyuncu.waitFor({ timeout: 60000 });
  await oyuncu.scrollIntoViewIfNeeded();
  await bekle(ayar.bekle || 15000);
  const nokta = async (x, y) => {
    const k = await oyuncu.boundingBox();
    return [k.x + x, k.y + y];
  };
  // Ruffle olayları kare başına işler: basma ve bırakma ayrı karelere düşsün.
  const tikla = async (x, y) => {
    await sayfa.mouse.move(...(await nokta(x, y)), { steps: 5 });
    await bekle(150);
    await sayfa.mouse.down();
    await bekle(150);
    await sayfa.mouse.up();
  };
  // Ruffle'da ilk tıklama yalnızca odağı alır, oyuna ulaşmaz: boş bir köşeye bir kez tıkla.
  await tikla(995, 745);
  await bekle(1000);
  for (const [tur, ...a] of ayar.adimlar || []) {
    if (tur === "tikla") await tikla(a[0], a[1]);
    else if (tur === "bekle") await bekle(a[0]);
    else if (tur === "resim") await oyuncu.screenshot({ path: path.join(cikti, `${a[0]}.png`) });
    else if (tur === "surukle") {
      await sayfa.mouse.move(...(await nokta(a[0], a[1])));
      await sayfa.mouse.down();
      for (let i = 1; i <= 10; i++) await sayfa.mouse.move(...(await nokta(a[0] + ((a[2] - a[0]) * i) / 10, a[1] + ((a[3] - a[1]) * i) / 10)));
      await sayfa.mouse.up();
    } else throw new Error("bilinmeyen adım: " + tur);
    console.log("adım:", tur, a.join(","));
  }
  if (sureler.length) {
    const sirali = [...sureler].sort((a, b) => a - b);
    console.log(`Sunucu istekleri: ${sirali.length}, ortanca ${sirali[Math.floor(sirali.length / 2)]} ms, en uzun ${sirali[sirali.length - 1]} ms`);
  }
  console.log(hatalar.length ? "--- hatalar ---\n" + hatalar.join("\n") : "Konsolda hata yok.");
  await tarayici.close();
})();
