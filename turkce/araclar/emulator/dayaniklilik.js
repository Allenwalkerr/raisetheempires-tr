// Dayanıklılık ölçümü: oyunu Ruffle ile açık tutar, her ARALIK saniyede kare hızını, tarayıcı belleğini, hataları ve
// sunucu yanıt sürelerini yazar. Donma (kare hızı 0'a düşmesi), bellek şişmesi ve hataları görmek için.
// Kullanım (sunucu açıkken): NODE_PATH=$(npm root -g) node dayaniklilik.js <oturum> [dakika] [aralik_sn]
// Not: bulutta ekran kartı yok, kare hızının kendisi kullanıcının bilgisayarını göstermez; eğilimi (düşüş, artış) gösterir.
const { chromium } = require("playwright");
const { execSync } = require("child_process");

const OTURUM = process.argv[2];
const DAKIKA = Number(process.argv[3] || 5);
const ARALIK = Number(process.argv[4] || 15);
const ADRES = "http://127.0.0.1:5055";
const bekle = (ms) => new Promise((r) => setTimeout(r, ms));

function tarayiciBellegiMB() {
  // Bütün Chromium süreçlerinin RSS toplamı (Ruffle'ın WASM belleği de içinde).
  const cikti = execSync("ps -eo rss,comm | grep -i chrom || true").toString();
  return Math.round(cikti.split("\n").reduce((t, s) => t + (parseInt(s, 10) || 0), 0) / 1024);
}

(async () => {
  const tarayici = await chromium.launch({ args: ["--autoplay-policy=no-user-gesture-required"] });
  const baglam = await tarayici.newContext({ viewport: { width: 1100, height: 900 } });
  if (OTURUM) await baglam.addCookies([{ name: "session", value: OTURUM, url: ADRES }]);
  const sayfa = await baglam.newPage();
  const hatalar = [];
  sayfa.on("console", (m) => {
    const t = m.text();
    if (/ERROR|Error #|failed/i.test(t) && !/GL Driver|StatsManager\.count/.test(t)) hatalar.push(t.slice(0, 300));
  });
  sayfa.on("pageerror", (e) => hatalar.push("SAYFA HATASI " + e.message));
  sayfa.on("crash", () => hatalar.push("SAYFA ÇÖKTÜ"));
  let sureler = [];
  sayfa.on("requestfinished", (q) => {
    if (q.method() === "POST" && q.timing().responseEnd > 0) sureler.push(Math.round(q.timing().responseEnd));
  });
  await sayfa.route("**/ruffle.html", async (r) => {
    const cevap = await r.fetch();
    let metin = await cevap.text();
    metin = metin.replace('{autoplay: "on", LogLevel: "debug"}', '{autoplay: "on", unmuteOverlay: "hidden", LogLevel: "debug"}');
    metin = metin.replace('https://unpkg.com/@ruffle-rs/ruffle"', 'https://unpkg.com/@ruffle-rs/ruffle@0.7.1/ruffle.js"');
    r.fulfill({ response: cevap, body: metin });
  });
  await sayfa.goto(`${ADRES}/ruffle.html`, { timeout: 60000 });
  // Kare sayacı: requestAnimationFrame her çizimde artar (Ruffle da her karede çizer).
  await sayfa.evaluate(() => {
    window.__kare = 0;
    const say = () => { window.__kare++; requestAnimationFrame(say); };
    requestAnimationFrame(say);
  });
  console.log("sn\tkare/sn\tbellek_MB\thata\tistek\tortanca_ms\ten_uzun_ms");
  const baslangic = Date.now();
  let oncekiKare = await sayfa.evaluate(() => window.__kare);
  let oncekiZaman = Date.now();
  while (Date.now() - baslangic < DAKIKA * 60000) {
    await bekle(ARALIK * 1000);
    const kare = await sayfa.evaluate(() => window.__kare).catch(() => -1);
    const simdi = Date.now();
    const fps = kare < 0 ? "YOK" : ((kare - oncekiKare) * 1000 / (simdi - oncekiZaman)).toFixed(1);
    oncekiKare = kare;
    oncekiZaman = simdi;
    const s = [...sureler].sort((a, b) => a - b);
    console.log([Math.round((simdi - baslangic) / 1000), fps, tarayiciBellegiMB(), hatalar.length, s.length,
      s.length ? s[Math.floor(s.length / 2)] : "-", s.length ? s[s.length - 1] : "-"].join("\t"));
    sureler = [];
  }
  console.log(hatalar.length ? "--- hatalar ---\n" + hatalar.slice(0, 20).join("\n") : "Hata yok.");
  await tarayici.close();
})();
