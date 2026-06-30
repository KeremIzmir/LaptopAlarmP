#!/usr/bin/env python3
"""
Laptop Hırsız Alarmı  (v2 — çoklu dedektör)
===========================================
Bilgisayarı bırakıp alarmı "kurarsın". Aşağıdaki dedektörler AYNI ANDA
çalışır; hangisi tehlikeyi önce yakalarsa yüksek sesli siren başlar.
Sireni susturmanın tek yolu doğru PIN'i girmektir.

  📷 Kamera   : önünde hareket OLURSA  -> alarm
                kapak kapanıp kararırsa -> alarm  (ekranı kapatıp kaçma senaryosu)
  🔌 Şarj     : prize takılıyken kablo ÇEKİLİRSE -> alarm (masaüstü senaryosu)
  📐 İvmeölçer: cihaz fiziksel olarak KALDIRILIRSA -> alarm
               (DENEYSEL — donanıma bağlı; varsayılan KAPALI)

ÖNEMLİ: Alarm kuruluyken sistemi uyanık tutuyoruz ki kapak kapansa bile
program çalışmaya devam etsin (Windows away-mode / Linux systemd-inhibit).
Mac'te pille kapak kapanınca uyku zorla engellenemez — prize takılı tut.

Kurulum:   pip install opencv-python psutil
Çalıştır:  python alarm.py        (gerçek bir terminalden, PIN girişi için)
İptal:     Alarm kurulduktan sonra beklerken Ctrl+C ile çıkabilirsin.
"""

import os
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
IVME_ESIK    = 80      # Hareket eşiği. DİKKAT: platforma göre kalibre et!

SIREN_FILE   = "siren.wav"
# =========================================================================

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
    """Alarm kuruluyken sistemin (kapak kapansa bile) uyumasını engeller."""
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
    # Linux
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


def ivme_dedektoru(stop):
    """DENEYSEL: cihaz fiziksel olarak hareket ederse yakalar.
    Donanıma bağlıdır; eşik (IVME_ESIK) platforma göre kalibre edilmelidir."""
    sistem = platform.system()
    oku = None
    if sistem == "Windows":
        try:
            from winsdk.windows.devices.sensors import Accelerometer
            acc = Accelerometer.get_default()
            if acc is None:
                raise RuntimeError("sensör bulunamadı")
            def oku():
                r = acc.get_current_reading()
                # Windows g birimi verir (~ -1..1); eşiği ona göre küçült (örn. 0.3)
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
                    return int(f.read().strip())  # ham değer; eşik büyük olmalı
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
        if sapma > IVME_ESIK:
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
    print("=" * 46)
    print("       LAPTOP HIRSIZ ALARMI  (v2)")
    print("=" * 46)

    if not os.path.exists(SIREN_FILE):
        print("🔧 Siren sesi hazırlanıyor...")
        siren_uret(SIREN_FILE)

    pin = pin_belirle()
    sistem = platform.system()
    alarm = Alarm(SIREN_FILE)
    tutamac = None

    try:
        while True:
            input("\n✅ Hazır. Alarmı kurmak için ENTER'a bas (Ctrl+C iptal)...")
            trigger.clear()
            trigger_sebep["v"] = None
            stop = threading.Event()
            tutamac = uyumayi_engelle(sistem)

            dedektorler = [
                threading.Thread(target=kamera_dedektoru, args=(stop,), daemon=True),
                threading.Thread(target=sarj_dedektoru, args=(stop,), daemon=True),
            ]
            if IVME_KULLAN:
                dedektorler.append(
                    threading.Thread(target=ivme_dedektoru, args=(stop,), daemon=True))
            for d in dedektorler:
                d.start()

            print("🔒 ALARM KURULDU. (Kapak kapansa bile uyumayacak şekilde ayarlandı.)")
            trigger.wait()                 # bir dedektör yakalayana kadar bekle
            stop.set()

            print(f"\n🚨🚨  {trigger_sebep['v']} — ALARM!  🚨🚨")
            alarm.baslat()
            while True:
                if getpass.getpass("Durdurmak için PIN gir: ") == pin:
                    alarm.durdur()
                    print("🔓 Alarm kapatıldı.")
                    break
                print("❌ Yanlış PIN!")

            uyumaya_izin_ver(sistem, tutamac); tutamac = None
            if input("Tekrar kurmak ister misin? (e/h): ").strip().lower() != "e":
                break
    except KeyboardInterrupt:
        print("\nİptal edildi.")
    finally:
        trigger.set()
        alarm.durdur()
        uyumaya_izin_ver(sistem, tutamac)
        cv2.destroyAllWindows()
        print("Çıkılıyor. 👋")


if __name__ == "__main__":
    main()
