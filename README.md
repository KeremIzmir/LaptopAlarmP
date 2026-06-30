# 🚨 Laptop Anti-Theft Alarm / Laptop Hırsız Alarmı

**EN:** A small Python tool that turns your laptop into a theft alarm. You set a
PIN and "arm" it; if someone unplugs the charger, closes the lid, or moves in
front of the camera, a loud siren goes off. The only way to silence it is the
correct PIN.

**TR:** Dizüstünü hırsız alarmına çeviren küçük bir Python aracı. Bir PIN
belirleyip "kurarsın"; biri şarjı çeker, kapağı kapatır ya da kameranın önünde
hareket ederse yüksek sesli bir siren çalar. Susturmanın tek yolu doğru PIN'dir.

> License: **MIT** · Platforms: **Windows / macOS / Linux** (best on Windows)

---

## ✨ Features / Özellikler

**EN — Three detectors run at the same time; whichever catches the threat first
starts the siren:**
- 🔌 **Charger** — plugged in and the cable is pulled → alarm.
- 📷 **Camera** — motion in front, or the lid closing (image goes dark) → alarm.
- 📐 **Accelerometer** — device physically lifted → alarm *(experimental, off by
  default, hardware dependent)*.
- 🔒 **Lid power management (Windows)** — while armed, the lid-close action is
  temporarily set to *"Do nothing"* so closing the lid does **not** put the
  machine to sleep (and the alarm keeps running). Restored on exit.
- 🔑 **PIN siren** — the siren is generated in pure Python (no extra files) and
  loops until the correct PIN is entered.

**TR — Üç dedektör aynı anda çalışır; tehlikeyi ilk yakalayan sireni başlatır:**
- 🔌 **Şarj** — prize takılıyken kablo çekilirse → alarm.
- 📷 **Kamera** — önünde hareket, ya da kapak kapanması (görüntü kararır) → alarm.
- 📐 **İvmeölçer** — cihaz fiziksel olarak kaldırılırsa → alarm *(deneysel,
  varsayılan kapalı, donanıma bağlı)*.
- 🔒 **Kapak güç yönetimi (Windows)** — alarm kuruluyken kapak eylemi geçici
  olarak *"Hiçbir şey yapma"* yapılır; böylece kapağı kapatınca makine
  **uyumaz** (alarm çalmaya devam eder). Çıkışta eski haline döner.
- 🔑 **PIN'li siren** — siren saf Python'la üretilir (ekstra dosya yok) ve doğru
  PIN girilene kadar çalar.

---

## 📦 Requirements / Gereksinimler

- Python 3.8+
- `opencv-python`, `psutil`
- *(Optional / Opsiyonel)* `winsdk` — only for the experimental accelerometer
  detector on Windows.

## ⚙️ Install / Kurulum

```bash
pip install -r requirements.txt
```

## ▶️ Usage / Kullanım

```bash
python alarm.py
```

**EN:** Run it from a **real terminal** (PIN entry needs it). Set a PIN, press
**ENTER** to arm, walk away. When a detector fires, enter your PIN to stop the
siren. Make sure system **volume is ON**.

**TR:** **Gerçek bir terminalden** çalıştır (PIN girişi için gerekli). PIN
belirle, **ENTER**'a basıp kur, uzaklaş. Bir dedektör tetiklenince sireni
durdurmak için PIN'ini gir. Sistem **sesinin AÇIK** olduğundan emin ol.

**Settings / Ayarlar:** Edit the variables at the top of `alarm.py`
(`SENSITIVITY`, `ARM_DELAY`, `CAMERA_INDEX`, `IVME_KULLAN`, ...). /
`alarm.py`'nin başındaki değişkenleri düzenle.

---

## 🛠️ How it works / Nasıl çalışır

**EN:** Each detector runs in its own thread and shares a single `trigger`
event. The first one to detect a threat sets the trigger (with a reason) and the
siren starts. A zero-detector guard prevents the program from hanging if no
detector can arm (e.g. no camera + on battery + accelerometer off).

**TR:** Her dedektör kendi thread'inde çalışır ve tek bir `trigger` olayını
paylaşır. Tehlikeyi ilk yakalayan trigger'ı (sebebiyle) set eder ve siren
başlar. Sıfır-dedektör koruması, hiçbir dedektör kurulamazsa (ör. kamera yok +
pilde + ivmeölçer kapalı) programın takılmasını önler.

---

## 💻 Platform notes / Platform notları

**Windows**
- Lid power management uses `powercfg` (no admin needed) and **restores** your
  original lid setting on normal exit. / Kapak güç yönetimi `powercfg` kullanır
  (admin gerekmez) ve normal çıkışta eski ayarını **geri yükler**.
- The camera must be enabled in **Settings → Privacy → Camera**; if it's off,
  OpenCV gets frozen frames. / Kamera **Ayarlar → Gizlilik → Kamera**'dan açık
  olmalı; kapalıysa OpenCV donmuş kare alır.

**macOS** — Keep-awake uses `caffeinate`. On battery, closing the lid still
sleeps the machine (the OS can't be forced otherwise) — keep it plugged in. /
Pille kapağı kapatınca macOS yine uyur — prize takılı tut.

**Linux** — Keep-awake uses `systemd-inhibit`; siren needs one of
`paplay` / `aplay` / `ffplay`. / Siren için bunlardan biri gerekir.

---

## ⚠️ Use at your own risk / Kendi riskinle kullan

**EN:** This is a hobby/educational project provided **AS IS** with no warranty
(see [LICENSE](LICENSE)). On Windows it **temporarily changes a system power
setting** (lid-close action) and restores it on normal exit — but if you
**force-kill** the window it stays on "Do nothing" until the next normal run or
a manual change. The camera-based detection has real limits (needs the screen
on, camera unobstructed, decent light). Do not rely on it as your only security.

**TR:** Bu bir hobi/eğitim projesidir, **OLDUĞU GİBİ** ve garantisiz sunulur
(bkz. [LICENSE](LICENSE)). Windows'ta **geçici bir sistem güç ayarını** (kapak
eylemi) değiştirir ve normal çıkışta geri alır — ama pencereyi **zorla
kapatırsan** ayar bir sonraki normal çalıştırmaya ya da elle düzeltmeye kadar
"Hiçbir şey yapma" kalır. Kamera tabanlı algılamanın gerçek sınırları vardır
(ekran açık, kamera kapanmamış, yeterli ışık). Tek güvenlik önlemin olarak
buna güvenme.

---

## 🧰 Extra tools / Ek araçlar

- `keep_awake.py` — keep the machine awake with the lid closed (standalone). /
  Kapak kapalıyken makineyi uyanık tutar (bağımsız araç).
- `lid_test.py` — does "Do nothing" actually keep this machine awake? /
  "Hiçbir şey yapma" bu makineyi gerçekten uyanık tutuyor mu?
- `camera_lid_test.py` — does the camera go dark when the lid closes? /
  Kapak kapanınca kamera kararıyor mu?
- `archive/` — earlier versions / eski sürümler.

---

## 🗺️ Roadmap / Yol haritası

- 📸 Save an **intruder photo** (timestamped) when the alarm fires. /
  Alarm anında **davetsiz misafir fotoğrafı** (zaman damgalı) kaydet.
- 📲 **Telegram** notification with the photo to your phone. /
  Fotoğrafla birlikte telefona **Telegram** bildirimi.
- 🙂 **Face recognition** (owner allowlist) so it doesn't alarm for you. /
  **Yüz tanıma** (sahip beyaz listesi) — sana ötmesin.
- 🔒 **Lock the workstation** on alarm. / Alarmda **ekranı kilitle**.
- 🪟 Simple **GUI** (Arm/Stop buttons, detector lights, PIN box). /
  Basit **GUI** (Kur/Durdur, dedektör ışıkları, PIN kutusu).

---

## 📄 License / Lisans

MIT — see [LICENSE](LICENSE). / MIT — bkz. [LICENSE](LICENSE).
