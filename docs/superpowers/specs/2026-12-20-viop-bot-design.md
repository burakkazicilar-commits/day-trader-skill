# VİOP günlük analiz ve işlem botu — tasarım

Tarih: 2026-12-20. Durum: kullanıcı kurguyu ve otomatik sabah analizini onayladı ("otomatik olsun, botu yazmaya başla").

## Amaç ve neden

Kullanıcı Windows bilgisayarında çalışan, VİOP'ta (önce BIST 30 endeks vadelisi F_XU030; ayrıca altın ve dolar/TL
vadelileri) kendi kurgusuyla çalışan bir bot istiyor. Bot her sabah haberleri ve takvimi okuyup günün yönünü tahmin
etmeli, kullanıcının teknik stratejisiyle giriş/çıkış aramalı, üst zaman dilimlerini kontrol etmeli, genel gidişata
asla ters işlem açmamalı, kârı korumakta ısrarcı, zararı kesmekte tereddütsüz olmalı. Çalışmasını telefonuna
(Telegram) ve tarayıcıdaki "Trade ofisi" ekranına (animasyonlu ajan masaları) göstermeli.

Araştırma sonuçları (repo `ios-app/reports/`) bu tasarımın sınırlarını belirliyor: XU030'da en iyi aday
kullanıcının "Süper Trend + tüm dalgayı yutan mum, seans sonunda kapat" kuralı (3 yılda 87 işlem, Halk masrafıyla
işlem başı ≈ +90 TL, maxDD ≈ 5.200 TL); kâr payı ince ve komisyona çok duyarlı. Altın ve dolar için gün içi işe yarayan
kural bulunamadı. Sabah yön tahmininin isabeti geçmişte test edilemiyor (haber arşivi yok).

## Kullanıcının kurgusu (aynen)

1. Günlük haberleri ve takvimi incele.
2. Önceki gün durumu ve genel gidişata bak.
3. Borsanın o günkü yönünü tahmin et.
4. O gün için XU030, altın ve döviz kontratı için tahminde bulun.
5. Belirlenen strateji ile giriş ve çıkış noktası bul.
6. Strateji çalışırken üst zaman dilimlerini de kontrol et.
7. Genel gidişata asla ters yönde işleme girme.
8. Kârda kalma konusunda ısrarcı ol, zarar kesme konusunda tereddüt etme.

## Hedefler

- Her işlem günü 09:00'da otomatik sabah raporu (adım 1–4): her kontrat için yön (yükseliş/düşüş/nötr), güven
  (0–100), gerekçeler, o günün riskli saatleri. Rapor Telegram'a ve ofis ekranına gider, `trader/state/` altına kaydedilir.
- Seans boyunca 1 saatlik mum kapanışlarında strateji taraması (adım 5), 4 saatlik ve günlük Süper Trend onayı
  (adım 6), sabah yönüyle uyum zorunluluğu (adım 7).
- Pozisyon yönetimi (adım 8): stop girişte konur ve asla genişletilmez; kâr 1R'ye ulaşınca stop girişe; 1R sonrası
  stop tepe kârın %50'sini korur; hedef 4 ATR; seans sonunda kapat; günlük zarar limiti.
- **Kâğıt işlem (paper) modu varsayılan ve v1'in ana çıktısı** (kullanıcının 2026-12-20 isteği): bot gerçekte emir
  göndermez; kararlarını canlı fiyatlarla verir, işlemleri yaklaşık komisyonla bir deftere (kart) yazar ve gün sonunda
  "bugün ne kazandık/kaybettik" kartını gösterir: işlemler, brüt kâr/zarar, komisyon, net kâr/zarar, birikimli toplam,
  günlük ve toplam en büyük düşüş. Kart Telegram'a ve ofis ekranına gider, `trader/state/ledger.json`'da birikir.
  - Dolumlar: giriş, sinyal mumunun kapanışından sonraki ilk fiyat (sonraki mumun açılışı); stop/hedef, fiyat o
    seviyeye değdiğinde o seviyeden (stop boşlukla geçilirse açılış fiyatından); aynı mumda ikisi de değerse stop.
    Kayma: yapılandırmadan, varsayılan 1 fiyat adımı/yön.
  - Komisyon: yapılandırmadan, varsayılan GCM benzeri yön başına %0,05 + borsa payı %0,004 + BSMV (%5 × komisyon).
  - Fiyat kaynağı: MT5 (GCM demo hesabının canlı VİOP fiyatları; emir gönderilmez). MT5 yoksa Yahoo (XU030.IS spot,
    yaklaşık 15 dk gecikmeli) — kartta "gecikmeli spot veriyle" uyarısı.
- MT5 demo hesabına gerçek emir gönderimi v1'de kapalı bir seçenek (`execution: "mt5_demo"`); gerçek hesapta emir
  yalnızca kullanıcının açıkça açtığı `live_trading_enabled` anahtarı ve MT5'ten doğrulanan hesap türüyle.
- Her sabah tahmini akşam gerçekleşenle karşılaştırılır; isabet oranı birikir ve raporda gösterilir.
- Gölge mod: altın ve dolar kontratlarında (ve XU030 kırılım stratejisinde) sinyaller hesaplanır ve kaydedilir,
  emir gönderilmez.
- Ofis ekranı botun gerçek durumunu gösterir (hangi masa çalışıyor, son rapor, açık pozisyon, günlük).

## Hedef olmayanlar (v1)

- day-trader-skill'deki 11 ABD odaklı Claude skill'inin tamamını yeniden yazmak (sonraki iş; v1 botun kendisi).
- Gerçek parayla otomatik işlem (yalnızca açık anahtarla, kullanıcı kararı).
- Kripto, ABD piyasaları, opsiyonlar, gece taşınan pozisyonlar.
- Haber puanının geçmişe dönük testi (veri yok); makine öğrenmesi.

## Anti-hedefler (çalışsa bile başarısızlık sayılacaklar)

- Botun gerçek hesapta kullanıcının açık anahtarı olmadan emir göndermesi.
- Stopun genişletilmesi, stopsuz pozisyon, gece taşınan pozisyon.
- Sabah yönüne ters ya da nötr günde işlem açılması.
- API anahtarı, MT5 şifresi gibi sırların koda, kayda ya da sohbete düşmesi.
- Masrafların ve test sınırlarının raporda gizlenmesi; tahminin "kesin" gibi sunulması.

## Kısıtlar

- Windows; MT5 Python paketi (`MetaTrader5`) yalnızca Windows'ta çalışır. Kurumsal hesap: VİOP'u MT5 ile veren kurum
  (GCM Yatırım doğrulandı; demo hesabı var). Sembol adları kuruma göre değişir → yapılandırmada ön ek, bot en yakın
  vadeyi seçer, vade sonundan `roll_days_before_expiry` gün önce sonraki vadeye geçer.
- Sözleşme çarpanı, fiyat adımı, teminat MT5 sembol bilgisinden okunur, koda sabit yazılmaz (kaynaklar 10/100 ve
  0,25/1,00 konusunda çelişkili).
- Bu ortamda MT5 yok: MT5 katmanı bir arayüz arkasında; testler sahte (fake) MT5 ile çevrimdışı koşar.
- Sabah analizi Claude API ile (kullanıcı onayladı): anahtar ortam değişkeninde (`ANTHROPIC_API_KEY`), asla
  yapılandırma dosyasında ya da kayıtta değil. API'ye ulaşılamazsa bot o gün "nötr" sayar ve işlem açmaz.
- Python 3.10+; bağımlılıklar az: `MetaTrader5` (Windows), `anthropic`. Geri kalan standart kütüphane.
- Seans: VİOP gündüz seansı 09:30–18:10/18:15; bot 09:30 öncesi sabah raporunu bitirir, yeni girişleri
  `no_entries_after` (17:00) sonrası açmaz, `flat_by` (17:55) saatinde her şeyi kapatır. Akşam seansında işlem yok.

## Değerlendirilen yaklaşımlar

1. **Bağımsız Python botu + yerel ofis ekranı (seçilen).** Bot Windows'ta sürekli çalışır, MT5'e Python ile bağlanır,
   sabah analizini Claude API ile yapar, durumu JSON dosyalarına yazar; küçük bir yerel web sunucusu (standart
   kütüphane) ofis sayfasını ve `/api/state` uç noktasını sunar. Otomatik sabah analizi, otomatik emir ve görsel
   ekran isteklerinin hepsini karşılar.
2. **Claude Code skill'leri, her sabah elle.** Kullanıcı otomatik analizi seçtiği için elendi.
3. **MT5 içinde MQL5 uzman danışmanı (EA).** Emir tarafı sağlam ama haber okuma, Claude ile puanlama ve ofis ekranı
   MQL5'te zahmetli; Python geliştirmesi ve testi daha kolay. Elendi.

## Bileşenler (seçilen yaklaşım)

Repo: `burakkazicilar-commits/day-trader-skill`, yeni paket `viop_bot/` (mevcut skill klasörleri değişmez).

- `config.py` + `config.example.json`: tüm parametreler (aşağıda). Kullanıcının dosyası `trader/config.json`.
- `mt5_client.py`: MT5 arayüzü (bağlan, hesap bilgisi demo mu, sembol bilgisi, mumlar, pozisyonlar, emir gönder,
  stop/hedef değiştir, kapat). `fake_mt5.py`: testler için bellek içi sahte uygulama.
- `indicators.py`: ATR (Wilder 14), Süper Trend (10, 3), mum toplama (1s → 4s, günlük).
- `strategy.py`: kullanıcının kuralı — 1 saatlik kapanmış mumlarda Süper Trend yönünde, trende ters ≥ 2 mumluk
  dalga, ardından yönde ve tüm dalgayı yutan mum (kapanışı dalganın ilk mumunun açılışının ötesinde, açılışı önceki
  mumun kapanışına yakın). Sinyal = yön + giriş referansı + ATR. Ayrıca gölge için kapanış teyitli kırılım (k=0,3).
- `context.py`: piyasa durumu — önceki gün kapanış ve aralığı, günlük/4 saatlik Süper Trend, günlük SMA20/50,
  gece ES (S&P vadeli), USD/TRY, ons altın hareketi (Yahoo, `query1/2.finance.yahoo.com`) + MT5 kontrat fiyatları.
- `news.py`: haber toplama — yapılandırmadaki RSS adresleri (ör. AA ekonomi, Bloomberg HT, KAP duyuruları varsa),
  son 24 saat; başlık + özet; zaman aşımına dayanıklı, başarısız kaynak atlanır.
- `calendar.py`: `viop_bot/data/calendar_2027.json` (TCMB PPK, TÜİK TÜFE, FOMC, ABD istihdam vb. tarih ve saatleri;
  kullanıcı düzenleyebilir) + vade sonu günleri. Olay saatinin ± `event_blackout_minutes` aralığında yeni giriş yok.
- `analyst.py`: Claude API çağrısı — bağlam + takvim + haberler → her kontrat için JSON (yön, güven, gerekçeler,
  riskli saatler). Yapılandırılmış çıktı (şema) ile; model yapılandırmadan; hata/boş cevapta "nötr".
- `bias.py`: nihai günlük yön = Claude yönü ile günlük teknik trendin (günlük Süper Trend) birleşimi: ikisi aynı
  yönde ve güven ≥ `min_bias_confidence` ise o yön; aksi halde "nötr" (işlem yok). (Adım 7'nin "genel gidişat" tanımı.)
- `risk.py`: işlem öncesi kontroller (GEÇER/ENGELLE + neden): yön uyumu, üst zaman dilimi uyumu (4s ve günlük
  Süper Trend), saat penceresi, olay yasağı, günlük işlem sayısı, günlük zarar limiti, tek açık pozisyon/kontrat,
  pozisyon büyüklüğü (kontrat = floor(işlem başı risk TL / (stop mesafesi × çarpan)), en az 1, en çok
  `max_contracts`; 1 kontrat bile riski aşıyorsa işlem yok), teminat yeterliliği.
- `manager.py`: açık pozisyon yönetimi (her `manage_seconds`): stop 2 ATR, hedef 4 ATR; kâr ≥ 1R → stop girişe;
  1R sonrası stop = giriş + %50 × tepe kâr; stop yalnızca kârlı yöne taşınır; `flat_by` saatinde kapat.
- `paper.py` (varsayılan yürütücü): kâğıt işlem defteri — dolum kuralları, kayma, komisyon kalemleri, açık/kapalı
  işlemler, gün sonu kartı ve birikimli istatistik (işlem sayısı, kazanma oranı, ortalama kazanç/kayıp, net TL,
  en büyük düşüş). Her olay `trader/state/journal.jsonl`'a.
- `executor.py`: (isteğe bağlı, v1'de kapalı) MT5 emir gönderimi; demo koruması (hesap demo değilse ve
  `live_trading_enabled` değilse emir yok). Gölge semboller için yalnızca kayıt.
- `scorekeeper.py`: akşam 18:30 — sabah tahminleri ile gün sonu gerçekleşen yönü karşılaştır, isabet tablosunu güncelle;
  günün işlem özeti.
- `notify.py`: Telegram (isteğe bağlı; token ortam değişkeninde).
- `state.py`: `trader/state/*.json` yazımı (atomik), ofis ekranı için tek `office.json` özeti.
- `office/`: animasyonlu ofis sayfası (mevcut "Trade ofisi" artefaktından uyarlanır; masalar bu bileşenlere eşlenir,
  `/api/state`'i birkaç saniyede bir okur; bot çalışmıyorsa "çevrimdışı" gösterir). `server.py`: yerel sunucu,
  yalnızca `127.0.0.1`.
- `main.py`: zamanlayıcı döngüsü (09:00 sabah raporu, 09:30–17:00 her saatlik mum kapanışında tarama, sürekli pozisyon
  yönetimi, 17:55 kapanış, 18:30 değerlendirme); `--once`, `--dry-run`, `--fake` seçenekleri.
- `tests/`: çevrimdışı birim testleri (göstergeler, sinyal, risk, yönetici, demo koruması, bias, analist JSON
  ayrıştırma, sahte MT5 ile uçtan uca bir gün).

Ofis masaları ↔ bileşenler: Haber Takipçisi ↔ news; Takvim Takipçisi (eski Pelosi) ↔ calendar; Grafik Tarayıcı ↔
context; Bilanço Analisti → Sabah Analisti ↔ analyst; Giriş Zamanlayıcı ↔ strategy; Çıkış Planlayıcı ↔ manager;
Zaman Makinesi ↔ scorekeeper (tahmin isabeti); Bütçe ↔ risk boyutlama; Risk ↔ risk kontrolleri; Emir Yürütücü ↔
executor; Fiyat Alarmları ↔ notify.

## Yapılandırma (varsayılanlar)

```
execution: "paper"          # paper | mt5_demo (kapalı) ; gerçek hesap ayrıca live_trading_enabled ister
price_source: "mt5"         # mt5 | yahoo (gecikmeli spot)
paper: {start_equity_tl: 50000, commission_per_side_pct: 0.05, exchange_fee_pct: 0.004, bsmv_pct_of_commission: 5,
        slippage_ticks: 1}
account: {live_trading_enabled: false}
contracts:
  XU030: {mt5_prefix: "F_XU030", trade: true}
  GOLD:  {mt5_prefix: "F_XAUTRY", trade: false}   # gölge
  USD:   {mt5_prefix: "F_USDTRY", trade: false}   # gölge
roll_days_before_expiry: 2
session: {morning_report: "09:00", first_entry: "10:30", no_entries_after: "17:00", flat_by: "17:55", evaluate: "18:30"}
strategy: {timeframe: "H1", supertrend: [10, 3], min_wave: 2, engulf: "whole_wave", stop_atr: 2.0, target_atr: 4.0,
           breakeven_at_r: 1.0, lock_after_r: 1.0, lock_fraction: 0.5}
higher_timeframes: ["H4", "D1"]
bias: {min_bias_confidence: 55, require_daily_trend_agreement: true}
risk: {risk_per_trade_tl: 1000, max_daily_loss_tl: 2000, max_trades_per_day: 2, max_contracts: 1}
events: {event_blackout_minutes: 30}
costs: {commission_per_side_pct: 0.05}   # yalnızca raporlama/beklenti için
analyst: {model: (claude-api skill'e göre güncel model), max_headlines: 60}
news_feeds: [...]
telegram: {enabled: false}
office: {port: 8765}
```

## Kararlaştırılanlar (kullanıcı)

- Kurgu adımları 1–8, yukarıdaki gibi. Sabah analizi otomatik, Claude API ile.
- Deneme hesabında emirler onaysız, otomatik gider. Sonra (2026-12-20) netleşti: önce gerçek emir yok, kâğıt
  işlem defteri tutulsun; gün sonunda yaklaşık komisyonlarla net kâr/zarar kartı gösterilsin.
- Strateji: 1 saatlik Süper Trend + trende ters dalga + tüm dalgayı yutan mum; giriş mum kapanışında; stop/hedef ATR
  ile (kullanıcının 5/2 ve 2/0,5 önerileri test edildi; seans sonu kapanışla 3–5 ATR hedefleri aynı sonucu verdiği için
  4 ATR hedef / 2 ATR stop varsayılan, yapılandırmadan değişir).
- Kâr kilidi: "90'dan dönerse 45'te çık" → tepe kârın %50'sini koru.
- Görsel ofis ekranı.

## Yapımcıya bırakılanlar

- RSS kaynaklarının listesi (çalışan, ücretsiz, Türkçe ekonomi kaynakları; erişilemeyen atlanır).
- 2027 takvim dosyasının içeriği (resmî kaynaklardan bilinen tarihler; bilinmeyenler boş bırakılır, kullanıcı ekler).
- Claude istem metni ve JSON şeması; model seçimi (claude-api skill'ine göre).
- Ofis sayfasının uyarlanması (mevcut tasarımı koruyarak).
- Windows kurulum belgesi (`viop_bot/KURULUM.md`, Türkçe): Python, MT5, GCM demo hesabı, ortam değişkenleri,
  çalıştırma, Görev Zamanlayıcı ile otomatik başlatma.

## Riskler ve açık noktalar

- MT5'te GCM sembol adları ve vadeli sözleşme ayrıntıları çalışma anında doğrulanmalı; ilk çalıştırmada `--check`
  komutu sembolleri, çarpanı, fiyat adımını ve hesabın demo olduğunu yazdırır.
- Yahoo spot verisi ile MT5 vadeli verisi farklıdır; strateji MT5 verisiyle çalışır, Yahoo yalnızca bağlam içindir.
- Sabah tahmininin isabeti bilinmiyor; scorekeeper ile ölçülecek.
- İşlem sayısı düşük (ayda 1–3); demo değerlendirmesi aylar sürer.
