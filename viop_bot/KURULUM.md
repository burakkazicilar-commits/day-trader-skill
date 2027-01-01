# Trade botu: Windows kurulum rehberi

Bot iki biçimde çalışır, ikisi de **kâğıt üzerinde**: gerçek emir göndermez.

- **Portföy (varsayılan):** Bitcoin ve Ethereum'da Turtle, S&P 500 ve Nasdaq vadelilerinde IBS. Günlük mumlarla
  çalışır, Python dışında bir şey istemez. Bilgisayar kapalıyken geçen günler sonradan işlenir.
  `python -m viop_bot --office` ile başlar. Ayarlar: `trader\config.json` içinde `portfolio`.
- **XU030 1 saatlik bot:** senin ilk stratejin (Süper Trend + dalgayı yutan mum). `python -m viop_bot --mode viop
  --office` ile başlar. MetaTrader 5 ve sabah analizi bölümleri bu biçim içindir.

Yatırım tavsiyesi değildir. Kâğıt işlem sonuçları gerçek işlemde aynı çıkmayabilir (kayma, dolum, likidite).

## 1. Python'u kur

1. https://www.python.org/downloads/ adresinden Python 3.12 veya daha yenisini indir.
2. Kurulumun ilk ekranında **"Add python.exe to PATH"** kutusunu işaretle.
3. Komut İstemi'ni (cmd) aç ve kontrol et: `python --version`

## 2. Botu indir

```
git clone https://github.com/burakkazicilar-commits/day-trader-skill.git
cd day-trader-skill
git checkout claude/upbeat-franklin-7wb8mv
python -m pip install -r viop_bot\requirements.txt
```

Git yoksa GitHub sayfasından "Code > Download ZIP" ile indirip bir klasöre açabilirsin.

## 3. Önce demoyu gör (internet, MT5 ve anahtar gerekmez)

```
python -m viop_bot --fake --office
```

Tarayıcıda http://127.0.0.1:8765 adresini aç. Kayıtlı son 120 günü hızlandırılmış oynatır: ofisteki masalar
çalışır, işlemler ve gün sonu kartları görünür. Kapatmak için komut penceresinde Ctrl+C.

## 4. MetaTrader 5 ve GCM demo hesabı (canlı VİOP fiyatları için)

1. GCM Yatırım'ın sitesinden VİOP için MetaTrader 5'i indir ve kur.
2. Ücretsiz VİOP **demo** hesabı aç ve MT5'e bu hesapla giriş yap.
3. MT5'te piyasa gözleminde BIST 30 vadeli kontratını (F_XU030...) görebildiğini kontrol et. Bot emir göndermediği
   için "Algoritmik işlemlere izin ver" ayarına gerek yok.
4. MT5 açık kalsın. Bot açık terminale bağlanır; istersen giriş bilgilerini ortam değişkeni olarak da verebilirsin
   (aşağıda), şifreyi asla bir dosyaya yazma.

MT5 yoksa bot Yahoo'nun yaklaşık 15 dakika gecikmeli spot verisiyle de çalışır; gün sonu kartında bunun uyarısı yazar.

## 5. Claude ile sabah analizi

Varsayılan yol **Claude Code**: senin Claude üyeliğinle (Pro/Max) çalışır, ek ücret yoktur.

1. PowerShell'de: `irm https://claude.ai/install.ps1 | iex`
2. Yeni bir pencerede `claude` yaz, açılan ekranda `/login` ile üyeliğinle giriş yap.
3. `python -m viop_bot --check` (veya Kontrol.bat) giriş bilgisini ve ne zaman yenilenmesi gerektiğini gösterir.

Bot Claude Code'u çağırırken bilgisayardaki API anahtarlarını gizler; böylece her zaman üyeliğin kullanılır.
Claude Code cevap veremezse (kurulu değil, giriş süresi dolmuş, kullanım limiti) o günün yönü yalnızca günlük
trendden belirlenir (`analyst.fallback: "technical"`; `"none"` yaparsan o gün işlem açılmaz).

Diğer seçenekler (`trader\config.json` içinde `analyst.backend`):
- `"api"`: Claude API (Console hesabı, kullandıkça ücret; 2 haftalık test için yaklaşık 1-2 $), anahtar
  `ANTHROPIC_API_KEY` ortam değişkeninde.
- `"none"`: Claude'suz; yön yalnızca günlük trendden.

## 6. Telegram bildirimleri (isteğe bağlı)

1. Telegram'da @BotFather ile yeni bir bot oluştur, verdiği belirteci (token) al.
2. Botuna bir mesaj yaz; sohbet numaranı öğrenmek için @userinfobot'u kullanabilirsin.
3. Ortam değişkenlerini kaydet:
   `setx TELEGRAM_BOT_TOKEN "belirteç"` ve `setx TELEGRAM_CHAT_ID "sohbet numarası"`
4. `trader\config.json` içinde `"telegram": {"enabled": true}` yap.

## 7. Ayarlar

`viop_bot\config.example.json` dosyasını `trader\config.json` olarak kopyala ve gerekirse değiştir:

- `risk.risk_per_trade_tl` (2500): tek işlemde göze alınan en fazla zarar. 2 ATR stop ile 1 F_XU030 kontratı
  genelde 1.500-2.500 TL risk taşır; bu değerin altına inersen bot çoğu işlemi açamaz.
- `risk.max_daily_loss_tl` (5000), `risk.max_trades_per_day` (2), `risk.max_contracts` (1)
- `paper.commission_per_side_pct` (0.05): aracı kurumunun komisyonu (onbinde 5 = 0.05). Kendi oranını yaz.
- `paper.start_equity_tl` (50000): kâğıt hesabın başlangıç parası.
- `higher_timeframes` (["H4", "D1"]): üst zaman dilimi kontrolü.
- `contracts.GOLD.trade` / `contracts.USD.trade` (false): altın ve dolar şimdilik sadece gölge kaydı.
- `mt5.server_utc_offset_hours` (3): MT5 sunucusunun saat farkı. `--check` çıktısındaki "son kapanmış saatlik mum"
  saati bir saat kaymışsa bu değeri 2 ya da 4 yap.
- `yahoo_delay_minutes` (15): Yahoo verisinin gecikmesi; MT5 yoksa mumlar ancak bu kadar sonra kapanmış sayılır.

## 8. Kontrol et

```
python -m viop_bot --check
```

Sembolleri (örneğin F_XU0301226), sözleşme çarpanını, fiyat adımını, hesabın DEMO olup olmadığını, Claude ve
Telegram ayarlarını yazdırır. Bir hata varsa çalıştırmadan önce düzelt.

## 9. Çalıştır

```
python -m viop_bot --office
```

veya `viop_bot\baslat.bat` dosyasına çift tıkla. Ofis ekranı: http://127.0.0.1:8765

Bir günün akışı:
- 09:00 sabah raporu (Telegram'a ve ekrana)
- 10:30-17:00 her saatlik mum kapanışında strateji taraması; uygunsa kâğıt işlem
- pozisyon açıkken stop, hedef ve kâr koruma takibi; 17:55'te açık her şey kapanır
- 18:30 gün sonu kartı ve sabah tahmininin isabeti

Bot kapanıp açılırsa kaldığı yerden devam eder; kayıtlar `trader\state` klasöründedir. Bot seans sonunda kapalıysa,
ertesi gün açılır açılmaz önceki günden kalan kâğıt pozisyonu kapatır (pozisyon geceye taşınmaz).

## 10. Her sabah otomatik başlasın (Görev Zamanlayıcı)

1. Başlat menüsünde **Görev Zamanlayıcı**'yı aç > "Temel Görev Oluştur".
2. Ad: VİOP botu. Tetikleyici: Haftalık, Pazartesi-Cuma, saat 08:50.
3. Eylem: Program başlat > `baslat.bat` dosyasını seç; "Başlangıç yeri" olarak `day-trader-skill` klasörünü yaz.
4. Görevin "Özellikler > Ayarlar" sekmesinde "Görev başarısız olursa yeniden başlat" seçeneğini aç ve
   "Görevi şu süreden uzun çalışırsa durdur" kutusunun işaretini kaldır.
5. Bilgisayarın o saatte açık olması ve MT5'in açılmış olması gerekir (MT5'i de Görev Zamanlayıcı ile 08:45'te
   başlatabilirsin).

## Bu bot ne YAPMAZ

- Gerçek ya da demo hesaba emir göndermez (v1). Gerçek emir için ayrı ve açık bir karar gerekir.
- Pozisyonu geceye taşımaz.
- Sabah yönüne ters işlem açmaz; Claude analizi alınamayan gün işlem açmaz.
