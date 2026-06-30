#!/usr/bin/env python3
"""
Laptop Hırsız Alarmı  (v3 — çoklu dedektör + kapak güç yönetimi)
================================================================
Bilgisayarı bırakıp alarmı "kurarsın". Aşağıdaki dedektörler AYNI ANDA
çalışır; hangisi tehlikeyi önce yakalarsa yüksek sesli siren başlar.
Sireni susturmanın tek yolu doğru PIN'i girmektir.

  📷 Kamera   : önünde hareket OLURSA  -> alarm
                kapak kapanıp kararırsa -> alarm  (ekranı kapatıp kaçma senaryosu)
  🔌 Şarj     : prize takılıyken kablo ÇEKİLİRSE -> alarm (masaüstü senaryosu)
  📐 İvmeölçer: cihaz fiziksel olarak KALDIRILIRSA -> alarm
               (DENEYSEL — donanıma bağlı; varsayılan KAPALI)

v3'te eklenenler / düzeltilenler:
  • KAPAK GÜÇ YÖNETİMİ (Windows): Bu makinede kapak kapatma eylemi varsayılan
    olarak "Uyku/Hazırda Beklet" olabilir; o durumda kapağı kapatınca makine
    uyur ve alarm ÇALMADAN ölür (away-mode bunu engelleyemez). Bu yüzden alarm
    kuruluyken kapak eylemini geçici olarak "Hiçbir şey yapma" yapıp, alarm
    kapatılınca ESKİ HALİNE döndürüyoruz. (powercfg, admin gerektirmez.)
  • SIFIR-DEDEKTÖR KORUMASI: Hiçbir dedektör (kamera yok + prizde değil +
    ivmeölçer kapalı) kurulamazsa, program sonsuza kadar beklemek yerine
    "ALARM KURULMADI" der ve geri döner.
  • İVMEÖLÇER EŞİĞİ artık platforma göre otomatik (Windows g-birimi vs Linux ham).

Kurulum:   pip install opencv-python psutil
Çalıştır:  python alarm3.py     (gerçek bir terminalden, PIN girişi için)
İptal:     Alarm kurulduktan sonra beklerken Ctrl+C ile çıkabilirsin.

NOT: Kapak ayarı yalnızca NORMAL çıkışta (PIN ile kapatma / Ctrl+C) eski haline
döner. Pencereyi zorla kapatırsan ayar "Hiçbir şey yapma" kalır; sonraki normal
çalıştırmada ya da elle düzeltebilirsin.
"""

import os
import re
import sys
import cv2
import time
import math
import wave
import struct
import shutil
import getpass
import platform
import threading
import subprocess

# ====== AYARLAR (istediğin gibi değiştir) ================================
CAMERA_INDEX = 0       # Birden fazla kamera varsa 1, 2 ... dene
SENSITIVITY  = 9000    # DÜŞÜK = daha hassas hareket. Yanlış alarm olursa ARTIR.
ARM_DELAY    = 5       # Kurduktan kaç saniye sonra devreye girsin (uzaklaşma payı)

DARK_BASE    = 50      # Başlangıçta "aydınlık" sayılması için min ortalama parlaklık
DARK_NOW     = 12      # "Karardı" sayılması için max ortalama parlaklık (0-255)
DARK_FRAMES  = 20      # Bu kadar kare sürekli karanlıksa kapak kapandı say

IVME_KULLAN  = False   # İvmeölçer dedektörünü aç (Windows: winsdk gerekir)
IVME_ESIK    = None    # None = platforma göre otomatik. Sayı verirsen elle kalibre.

YONET_KAPAK  = True    # Windows'ta kapak eylemini otomatik yönet (önerilir)

SIREN_FILE   = "siren.wav"
# =========================================================================

# Güç ayarı GUID'leri (Windows)
SUB_BUTTONS = "4f971e89-eebd-4455-a8de-9e59040e7347"
LID_GUID    = "5ca83367-6e45-459f-a27b-476b1d01c936"

# Herhangi bir dedektör tehlikeyi yakalayınca bu işaret set edilir
trigger = threading.Event()
trigger_sebep = {"v": None}


def tetikle(sebep):
    if not trigger.is_set():
        trigger_sebep["v"] = sebep
        trigger.set()


# ---------------------------------------------------------------- SES -----
def siren_uret(path, sure=2.0, ornekleme=44100):
    """Sadece standart kütüphane ile iniş-çıkışlı bir siren sesi üretir."""
    n = int(sure * ornekleme)
    genlik = 32767
    with wave.open(path, "w") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(ornekleme)
        veri = bytearray()
        for i in range(n):
            t = i / ornekleme
            frekans = 700 + 500 * math.sin(2 * math.pi * 1.5 * t)
            veri += struct.pack("<h", int(genlik * math.sin(2 * math.pi * frekans * t)))
        w.writeframes(bytes(veri))


class Alarm:
    """Platformdan bağımsız, ekstra kurulum gerektirmeyen sesli alarm."""

    def __init__(self, dosya):
        self.dosya = dosya
        self.sistem = platform.system()
        self._dur = threading.Event()
        self._proc = None

    def _komut(self):
        if self.sistem == "Darwin":
            return ["afplay", self.dosya]
        for p in ("paplay", "aplay"):
            if shutil.which(p):
                return [p, self.dosya]
        if shutil.which("ffplay"):
            return ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", self.dosya]
        return None

    def _dongu(self):
        komut = self._komut()
        if komut is None:
            while not self._dur.is_set():
                sys.stdout.write("\a"); sys.stdout.flush(); time.sleep(0.4)
            return
        while not self._dur.is_set():
            self._proc = subprocess.Popen(komut, stdout=subprocess.DEVNULL,
                                          stderr=subprocess.DEVNULL)
            self._proc.wait()

    def baslat(self):
        if self.sistem == "Windows":
            import winsound
            winsound.PlaySound(self.dosya, winsound.SND_FILENAME |
                               winsound.SND_LOOP | winsound.SND_ASYNC)
        else:
            self._dur.clear()
            threading.Thread(target=self._dongu, daemon=True).start()

    def durdur(self):
        if self.sistem == "Windows":
            import winsound
            winsound.PlaySound(None, winsound.SND_PURGE)
        else:
            self._dur.set()
            if self._proc:
                try: self._proc.terminate()
                except Exception: pass


# ---------------------------------------------------- UYKUYU ENGELLEME ----
def uyumayi_engelle(sistem):
    """Alarm kuruluyken sistemin (boşta) uyumasını engeller.
    DİKKAT: Bu tek başına 'kapak kapatınca uyku'yu engellemez — onun için
    kapak güç ayarını ayrıca yönetiyoruz (aşağıdaki kapak_yonet_kur)."""
    if sistem == "Windows":
        import ctypes
        ES_CONTINUOUS = 0x80000000
        ES_SYSTEM_REQUIRED = 0x00000001
        ES_AWAYMODE_REQUIRED = 0x00000040
        ctypes.windll.kernel32.SetThreadExecutionState(
            ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_AWAYMODE_REQUIRED)
        return None
    if sistem == "Darwin":
        try:
            return subprocess.Popen(["caffeinate", "-dimsu"])
        except Exception:
            return None
    if shutil.which("systemd-inhibit"):
        try:
            return subprocess.Popen([
                "systemd-inhibit", "--what=sleep:idle:handle-lid-switch",
                "--why=Alarm aktif", "sleep", "999999"])
        except Exception:
            return None
    return None


def uyumaya_izin_ver(sistem, tutamac):
    if sistem == "Windows":
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)  # ES_CONTINUOUS
    elif tutamac is not None:
        try: tutamac.terminate()
        except Exception: pass


# ------------------------------------------------ KAPAK GÜÇ YÖNETİMİ ------
def _aktif_scheme_guid():
    try:
        out = subprocess.run(["powercfg", "/getactivescheme"],
                             capture_output=True, text=True)
        m = re.search(r"([0-9a-fA-F]{8}-[0-9a-fA-F-]{27})", out.stdout)
        return m.group(1) if m else None
    except Exception:
        return None


def kapak_oku():
    """Aktif güç planının kapak eylemini (AC, DC) okur. Okunamazsa None."""
    guid = _aktif_scheme_guid()
    if not guid:
        return None
    try:
        import winreg
        alt = (rf"SYSTEM\CurrentControlSet\Control\Power\User\PowerSchemes"
               rf"\{guid}\{SUB_BUTTONS}\{LID_GUID}")
        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, alt)
        ac, _ = winreg.QueryValueEx(key, "ACSettingIndex")
        dc, _ = winreg.QueryValueEx(key, "DCSettingIndex")
        winreg.CloseKey(key)
        return (int(ac), int(dc))
    except OSError:
        return None


def kapak_yaz(ac, dc):
    """Aktif plana kapak eylemini yazar (0 = Hiçbir şey yapma)."""
    for bayrak, val in (("/setacvalueindex", ac), ("/setdcvalueindex", dc)):
        subprocess.run(["powercfg", bayrak, "SCHEME_CURRENT", "SUB_BUTTONS",
                        LID_GUID, str(val)],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["powercfg", "/setactive", "SCHEME_CURRENT"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def kapak_yonet_kur(sistem):
    """Windows'ta kapak eylemini geçici 'Hiçbir şey yapma' yapar; orijinali döndürür."""
    if sistem != "Windows" or not YONET_KAPAK:
        return None
    orig = kapak_oku()
    if orig is None:
        print("ℹ️  Kapak güç ayarı okunamadı; otomatik yönetilmiyor.")
        print("    Güvenlik için elle: Denetim Masası → Güç Seçenekleri →")
        print("    'Kapağı kapattığımda → Hiçbir şey yapma'.")
        return None
    if orig == (0, 0):
        return None  # zaten 'hiçbir şey yapma'; dokunma
    kapak_yaz(0, 0)
    print(f"🔧 Kapak eylemi geçici olarak 'Hiçbir şey yapma' yapıldı "
          f"(orijinal AC/DC={orig[0]}/{orig[1]}, çıkışta geri alınacak).")
    return orig


def kapak_yonet_coz(sistem, orig):
    if sistem != "Windows" or orig is None:
        return
    kapak_yaz(orig[0], orig[1])
    print("↩️  Kapak güç ayarı eski haline döndürüldü.")


# ----------------------------------------------------- DEDEKTÖRLER --------
def kamera_dedektoru(stop):
    """Önünde hareket VEYA kapak kapanması (kararma) yakalar."""
    cap = cv2.VideoCapture(CAMERA_INDEX)
    if not cap.isOpened():
        print("ℹ️  Kamera yok/açılamadı — diğer dedektörler devrede.")
        return
    try:
        for _ in range(15):           # kamera ısınsın
            cap.read()
        onceki = None
        bas_aydinlik = None
        karanlik = 0
        devreye = time.time() + ARM_DELAY
        while not stop.is_set() and not trigger.is_set():
            ok, kare = cap.read()
            if not ok:
                time.sleep(0.05); continue
            gri = cv2.cvtColor(kare, cv2.COLOR_BGR2GRAY)
            ort = float(gri.mean())
            grib = cv2.GaussianBlur(gri, (21, 21), 0)

            if onceki is None or time.time() < devreye:
                onceki = grib
                if bas_aydinlik is None:
                    bas_aydinlik = ort
                continue

            # 1) Hareket
            fark = cv2.absdiff(onceki, grib)
            esik = cv2.threshold(fark, 25, 255, cv2.THRESH_BINARY)[1]
            esik = cv2.dilate(esik, None, iterations=2)
            onceki = grib
            if cv2.countNonZero(esik) > SENSITIVITY:
                tetikle("📷 Kamera: hareket algılandı")
                break

            # 2) Kapak kapanması: başta aydınlıktı, şimdi sürekli karanlık
            if bas_aydinlik and bas_aydinlik > DARK_BASE and ort < DARK_NOW:
                karanlik += 1
                if karanlik > DARK_FRAMES:
                    tetikle("📷 Kapak kapatıldı (kamera karardı)")
                    break
            else:
                karanlik = 0
    finally:
        cap.release()


def sarj_dedektoru(stop):
    """Prize takılıyken şarj kablosu çekilirse yakalar."""
    try:
        import psutil
    except ImportError:
        print("ℹ️  psutil yok — şarj dedektörü pasif (pip install psutil).")
        return
    bat = psutil.sensors_battery()
    if bat is None:
        print("ℹ️  Pil/şarj bilgisi okunamadı — şarj dedektörü pasif.")
        return
    if not bat.power_plugged:
        print("ℹ️  Şu an prize takılı değil — şarj dedektörü pasif.")
        return
    while not stop.is_set() and not trigger.is_set():
        b = psutil.sensors_battery()
        if b is not None and not b.power_plugged:
            tetikle("🔌 Şarj kablosu çekildi")
            break
        time.sleep(0.4)


def _ivme_esik(sistem):
    """IVME_ESIK None ise platforma göre makul varsayılan eşik döndürür."""
    if IVME_ESIK is not None:
        return IVME_ESIK
    # Windows winsdk g-birimi verir (~ -1..1); Linux iio ham sayı verir.
    return 0.3 if sistem == "Windows" else 50000


def ivme_dedektoru(stop):
    """DENEYSEL: cihaz fiziksel olarak hareket ederse yakalar.
    Donanıma bağlıdır; eşik platforma göre kalibre edilmelidir."""
    sistem = platform.system()
    esik = _ivme_esik(sistem)
    oku = None
    if sistem == "Windows":
        try:
            from winsdk.windows.devices.sensors import Accelerometer
            acc = Accelerometer.get_default()
            if acc is None:
                raise RuntimeError("sensör bulunamadı")
            def oku():
                r = acc.get_current_reading()
                return (r.acceleration_x, r.acceleration_y, r.acceleration_z)
        except Exception as e:
            print(f"ℹ️  İvmeölçer kullanılamadı ({e}). 'pip install winsdk' deneyebilirsin.")
            return
    elif sistem == "Linux":
        import glob
        yol = None
        for d in glob.glob("/sys/bus/iio/devices/iio:device*"):
            if os.path.exists(os.path.join(d, "in_accel_x_raw")):
                yol = d; break
        if yol is None:
            print("ℹ️  İvmeölçer (iio) bulunamadı.")
            return
        def oku():
            def g(ax):
                with open(os.path.join(yol, f"in_accel_{ax}_raw")) as f:
                    return int(f.read().strip())
            return (g("x"), g("y"), g("z"))
    else:
        print("ℹ️  Bu işletim sisteminde ivmeölçer desteği yok.")
        return

    ref = None
    while not stop.is_set() and not trigger.is_set():
        try:
            v = oku()
        except Exception:
            time.sleep(0.2); continue
        if ref is None:
            ref = v; time.sleep(0.1); continue
        sapma = sum(abs(a - b) for a, b in zip(v, ref))
        if sapma > esik:
            tetikle("📐 İvmeölçer: cihaz hareket etti")
            break
        time.sleep(0.1)


# ----------------------------------------------------------- AKIŞ ---------
def pin_belirle():
    while True:
        p1 = getpass.getpass("Bir PIN belirle: ")
        if not p1:
            print("PIN boş olamaz."); continue
        p2 = getpass.getpass("PIN tekrar: ")
        if p1 != p2:
            print("PIN'ler uyuşmadı, tekrar dene.\n"); continue
        return p1


def main():
    print("=" * 48)
    print("       LAPTOP HIRSIZ ALARMI  (v3)")
    print("=" * 48)
    print("🔊 Sistem sesinin AÇIK olduğundan emin ol — siren ses seviyene bağlı.")

    if not os.path.exists(SIREN_FILE):
        print("🔧 Siren sesi hazırlanıyor...")
        siren_uret(SIREN_FILE)

    pin = pin_belirle()
    sistem = platform.system()
    alarm = Alarm(SIREN_FILE)
    tutamac = None
    orijinal_kapak = None

    try:
        while True:
            input("\n✅ Hazır. Alarmı kurmak için ENTER'a bas (Ctrl+C iptal)...")
            trigger.clear()
            trigger_sebep["v"] = None
            stop = threading.Event()

            # Dedektörleri hazırla (ad, thread)
            dedektorler = [
                ("📷 Kamera",
                 threading.Thread(target=kamera_dedektoru, args=(stop,), daemon=True)),
                ("🔌 Şarj",
                 threading.Thread(target=sarj_dedektoru, args=(stop,), daemon=True)),
            ]
            if IVME_KULLAN:
                dedektorler.append(
                    ("📐 İvmeölçer",
                     threading.Thread(target=ivme_dedektoru, args=(stop,), daemon=True)))

            # Uyanık tut + kapak eylemini geçici değiştir
            tutamac = uyumayi_engelle(sistem)
            orijinal_kapak = kapak_yonet_kur(sistem)

            for _, d in dedektorler:
                d.start()

            # Pasif dedektörlerin ölmesi / kameranın ısınması için kısa süre tanı
            time.sleep(2.0)
            aktif = [ad for ad, d in dedektorler if d.is_alive()]

            if not aktif:
                print("⚠️  Hiçbir dedektör kurulamadı (kamera yok + prizde değil "
                      "+ ivmeölçer kapalı). ALARM KURULMADI.")
                stop.set()
                kapak_yonet_coz(sistem, orijinal_kapak); orijinal_kapak = None
                uyumaya_izin_ver(sistem, tutamac); tutamac = None
                if input("Tekrar denemek ister misin? (e/h): ").strip().lower() != "e":
                    break
                continue

            print("🔒 ALARM KURULDU. Aktif dedektörler: " + ", ".join(aktif))

            # Bir dedektör yakalayana KADAR ya da hepsi beklenmedik şekilde
            # ölene kadar bekle (sonsuz kilitlenmeyi önler)
            while not trigger.is_set() and any(d.is_alive() for _, d in dedektorler):
                time.sleep(0.2)
            stop.set()

            if not trigger.is_set():
                print("⚠️  Aktif dedektörler beklenmedik şekilde durdu. ALARM İPTAL.")
                kapak_yonet_coz(sistem, orijinal_kapak); orijinal_kapak = None
                uyumaya_izin_ver(sistem, tutamac); tutamac = None
                if input("Tekrar denemek ister misin? (e/h): ").strip().lower() != "e":
                    break
                continue

            print(f"\n🚨🚨  {trigger_sebep['v']} — ALARM!  🚨🚨")
            alarm.baslat()
            while True:
                if getpass.getpass("Durdurmak için PIN gir: ") == pin:
                    alarm.durdur()
                    print("🔓 Alarm kapatıldı.")
                    break
                print("❌ Yanlış PIN!")

            kapak_yonet_coz(sistem, orijinal_kapak); orijinal_kapak = None
            uyumaya_izin_ver(sistem, tutamac); tutamac = None
            if input("Tekrar kurmak ister misin? (e/h): ").strip().lower() != "e":
                break
    except KeyboardInterrupt:
        print("\nİptal edildi.")
    finally:
        trigger.set()
        alarm.durdur()
        kapak_yonet_coz(sistem, orijinal_kapak)
        uyumaya_izin_ver(sistem, tutamac)
        cv2.destroyAllWindows()
        print("Çıkılıyor. 👋")


if __name__ == "__main__":
    main()
