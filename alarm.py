#!/usr/bin/env python3
"""
Laptop Anti-Theft Alarm  /  Laptop Hırsız Alarmı   (multi-detector)
===================================================================
EN: You leave the laptop somewhere and "arm" the alarm. The detectors below
    run AT THE SAME TIME; whichever catches the threat first starts a loud
    siren. The only way to silence it is the correct PIN.
TR: Bilgisayarı bırakıp alarmı "kurarsın". Aşağıdaki dedektörler AYNI ANDA
    çalışır; hangisi tehlikeyi önce yakalarsa yüksek sesli siren başlar.
    Sireni susturmanın tek yolu doğru PIN'i girmektir.

  📷 Camera / Kamera : motion in front  -> alarm  (hareket olursa)
                       lid closed / goes dark -> alarm  (kapak kapanıp kararırsa)
  🔌 Charger / Şarj  : plugged in, cable pulled -> alarm  (kablo çekilirse)
  📐 Accelerometer / İvmeölçer : device physically lifted -> alarm
                       (EXPERIMENTAL / DENEYSEL — hardware dependent; default OFF)

LID POWER MANAGEMENT (Windows) / KAPAK GÜÇ YÖNETİMİ:
EN: On this kind of machine the lid-close action may default to Sleep/Hibernate;
    then closing the lid puts the machine to sleep and the alarm DIES without
    sounding (away-mode alone cannot stop this). So while armed we temporarily
    set the lid action to "Do nothing" and RESTORE it when the alarm stops.
    (powercfg, no admin required.)
TR: Bu makinelerde kapak kapatma eylemi varsayılan "Uyku/Hazırda Beklet" olabilir;
    o durumda kapağı kapatınca makine uyur ve alarm ÇALMADAN ölür (away-mode bunu
    engelleyemez). Bu yüzden alarm kuruluyken kapak eylemini geçici "Hiçbir şey
    yapma" yapıp, alarm kapatılınca ESKİ HALİNE döndürüyoruz.

ZERO-DETECTOR GUARD / SIFIR-DEDEKTÖR KORUMASI:
EN: If no detector can arm (no camera + not plugged + accelerometer off), the
    program says "NOT ARMED" instead of waiting forever.
TR: Hiçbir dedektör kurulamazsa program sonsuza kadar beklemek yerine
    "ALARM KURULMADI" der.

Setup / Kurulum:   pip install opencv-python psutil
Run / Çalıştır:    python alarm.py   (from a real terminal / gerçek terminalden)
Cancel / İptal:    while waiting after arming, Ctrl+C  /  kurduktan sonra Ctrl+C

NOTE / NOT: The lid setting is restored only on NORMAL exit (PIN stop / Ctrl+C).
If you force-kill the window it stays "Do nothing"; fix it on the next normal run
or manually.  /  Kapak ayarı yalnızca NORMAL çıkışta eski haline döner.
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

# ====== SETTINGS / AYARLAR (change as you like / istediğin gibi değiştir) ==
CAMERA_INDEX = 0       # If you have multiple cameras try 1, 2 ... / Birden fazla kamera varsa
SENSITIVITY  = 9000    # LOWER = more sensitive. Raise on false alarms. / DÜŞÜK = daha hassas
ARM_DELAY    = 5       # Seconds before it goes live (time to walk away) / devreye girme gecikmesi

DARK_BASE    = 50      # Min start brightness to count as "bright" / başta "aydınlık" sayılması için
DARK_NOW     = 12      # Max brightness to count as "dark" (0-255) / "karardı" sayılması için
DARK_FRAMES  = 20      # Frames of darkness => lid closed / bu kadar karanlık kare = kapak kapandı

IVME_KULLAN  = False   # Enable accelerometer detector (Windows: needs winsdk) / ivmeölçer aç
IVME_ESIK    = None    # None = auto per platform / platforma göre otomatik. Number = manual.

YONET_KAPAK  = True    # Auto-manage lid action on Windows (recommended) / kapak eylemini yönet

SIREN_FILE   = "siren.wav"
# =========================================================================

# Power setting GUIDs (Windows) / Güç ayarı GUID'leri
SUB_BUTTONS = "4f971e89-eebd-4455-a8de-9e59040e7347"
LID_GUID    = "5ca83367-6e45-459f-a27b-476b1d01c936"

# Set when any detector catches a threat / bir dedektör tehlikeyi yakalayınca set edilir
trigger = threading.Event()
trigger_sebep = {"v": None}   # reason / sebep


def tetikle(sebep):
    """Fire the trigger with a reason. / Sebeple birlikte tetikle."""
    if not trigger.is_set():
        trigger_sebep["v"] = sebep
        trigger.set()


# ---------------------------------------------------------------- SOUND / SES
def siren_uret(path, sure=2.0, ornekleme=44100):
    """EN: Generate a rising-falling siren using only the standard library.
    TR: Sadece standart kütüphane ile iniş-çıkışlı bir siren sesi üretir."""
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
    """EN: Cross-platform siren that needs no extra install.
    TR: Platformdan bağımsız, ekstra kurulum gerektirmeyen sesli alarm."""

    def __init__(self, dosya):
        self.dosya = dosya
        self.sistem = platform.system()
        self._dur = threading.Event()
        self._proc = None

    def _komut(self):
        # Pick an available audio player / Mevcut bir oynatıcı seç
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
        if komut is None:                       # no player -> terminal bell / oynatıcı yok -> zil
            while not self._dur.is_set():
                sys.stdout.write("\a"); sys.stdout.flush(); time.sleep(0.4)
            return
        while not self._dur.is_set():
            self._proc = subprocess.Popen(komut, stdout=subprocess.DEVNULL,
                                          stderr=subprocess.DEVNULL)
            self._proc.wait()

    def baslat(self):
        """Start the siren (loops). / Sireni başlat (döngüde)."""
        if self.sistem == "Windows":
            import winsound
            winsound.PlaySound(self.dosya, winsound.SND_FILENAME |
                               winsound.SND_LOOP | winsound.SND_ASYNC)
        else:
            self._dur.clear()
            threading.Thread(target=self._dongu, daemon=True).start()

    def durdur(self):
        """Stop the siren. / Sireni durdur."""
        if self.sistem == "Windows":
            import winsound
            winsound.PlaySound(None, winsound.SND_PURGE)
        else:
            self._dur.set()
            if self._proc:
                try: self._proc.terminate()
                except Exception: pass


# ---------------------------------------------------- KEEP AWAKE / UYKU ENGELLE
def uyumayi_engelle(sistem):
    """EN: Prevent the system from sleeping while idle. NOTE: this alone does
       NOT stop 'sleep on lid close' — for that we manage the lid action below.
    TR: Boşta uykuyu engeller. DİKKAT: tek başına 'kapak kapatınca uyku'yu
       engellemez — onun için kapak eylemini ayrıca yönetiyoruz."""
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
                "--why=Alarm active / Alarm aktif", "sleep", "999999"])
        except Exception:
            return None
    return None


def uyumaya_izin_ver(sistem, tutamac):
    """Release the keep-awake lock. / Uyanık-tutmayı serbest bırak."""
    if sistem == "Windows":
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)  # ES_CONTINUOUS
    elif tutamac is not None:
        try: tutamac.terminate()
        except Exception: pass


# ------------------------------------------------ LID POWER MANAGEMENT / KAPAK
def _aktif_scheme_guid():
    """Active power scheme GUID. / Aktif güç planı GUID'i."""
    try:
        out = subprocess.run(["powercfg", "/getactivescheme"],
                             capture_output=True, text=True)
        m = re.search(r"([0-9a-fA-F]{8}-[0-9a-fA-F-]{27})", out.stdout)
        return m.group(1) if m else None
    except Exception:
        return None


def kapak_oku():
    """EN: Read the lid action (AC, DC) of the active scheme; None if unreadable.
    TR: Aktif güç planının kapak eylemini (AC, DC) okur. Okunamazsa None."""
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
    """Write the lid action (0 = Do nothing). / Kapak eylemini yazar (0 = Hiçbir şey)."""
    for bayrak, val in (("/setacvalueindex", ac), ("/setdcvalueindex", dc)):
        subprocess.run(["powercfg", bayrak, "SCHEME_CURRENT", "SUB_BUTTONS",
                        LID_GUID, str(val)],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["powercfg", "/setactive", "SCHEME_CURRENT"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def kapak_yonet_kur(sistem):
    """EN: Temporarily set lid action to 'Do nothing'; return original.
    TR: Kapak eylemini geçici 'Hiçbir şey yapma' yapar; orijinali döndürür."""
    if sistem != "Windows" or not YONET_KAPAK:
        return None
    orig = kapak_oku()
    if orig is None:
        print("ℹ️  Lid power setting unreadable; not managed. / "
              "Kapak güç ayarı okunamadı; yönetilmiyor.")
        print("    Manual / Elle: Control Panel → Power Options → "
              "'When I close the lid → Do nothing'.")
        return None
    if orig == (0, 0):
        return None  # already 'Do nothing' / zaten 'hiçbir şey yapma'
    kapak_yaz(0, 0)
    print(f"🔧 Lid action set to 'Do nothing' while armed / Kapak eylemi geçici "
          f"'Hiçbir şey yapma' yapıldı (orig AC/DC={orig[0]}/{orig[1]}).")
    return orig


def kapak_yonet_coz(sistem, orig):
    """Restore the original lid action. / Kapak eylemini eski haline döndürür."""
    if sistem != "Windows" or orig is None:
        return
    kapak_yaz(orig[0], orig[1])
    print("↩️  Lid power setting restored. / Kapak güç ayarı eski haline döndürüldü.")


# ----------------------------------------------------- DETECTORS / DEDEKTÖRLER
def kamera_dedektoru(stop):
    """EN: Detect motion in front OR the lid closing (going dark).
    TR: Önünde hareket VEYA kapak kapanması (kararma) yakalar."""
    cap = cv2.VideoCapture(CAMERA_INDEX)
    if not cap.isOpened():
        print("ℹ️  No camera / can't open — other detectors active. / "
              "Kamera yok/açılamadı — diğer dedektörler devrede.")
        return
    try:
        for _ in range(15):            # warm up the camera / kamera ısınsın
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

            # 1) Motion / Hareket
            fark = cv2.absdiff(onceki, grib)
            esik = cv2.threshold(fark, 25, 255, cv2.THRESH_BINARY)[1]
            esik = cv2.dilate(esik, None, iterations=2)
            onceki = grib
            if cv2.countNonZero(esik) > SENSITIVITY:
                tetikle("📷 Camera: motion detected / Kamera: hareket algılandı")
                break

            # 2) Lid closed: bright at start, now continuously dark
            #    Kapak kapanması: başta aydınlıktı, şimdi sürekli karanlık
            if bas_aydinlik and bas_aydinlik > DARK_BASE and ort < DARK_NOW:
                karanlik += 1
                if karanlik > DARK_FRAMES:
                    tetikle("📷 Lid closed (camera went dark) / Kapak kapatıldı (kamera karardı)")
                    break
            else:
                karanlik = 0
    finally:
        cap.release()


def sarj_dedektoru(stop):
    """EN: Detect the charger cable being pulled while plugged in.
    TR: Prize takılıyken şarj kablosu çekilirse yakalar."""
    try:
        import psutil
    except ImportError:
        print("ℹ️  psutil missing — charger detector off (pip install psutil). / "
              "psutil yok — şarj dedektörü pasif.")
        return
    bat = psutil.sensors_battery()
    if bat is None:
        print("ℹ️  No battery/charge info — charger detector off. / "
              "Pil/şarj bilgisi okunamadı — şarj dedektörü pasif.")
        return
    if not bat.power_plugged:
        print("ℹ️  Not plugged in now — charger detector off. / "
              "Şu an prize takılı değil — şarj dedektörü pasif.")
        return
    while not stop.is_set() and not trigger.is_set():
        b = psutil.sensors_battery()
        if b is not None and not b.power_plugged:
            tetikle("🔌 Charger cable pulled / Şarj kablosu çekildi")
            break
        time.sleep(0.4)


def _ivme_esik(sistem):
    """EN: Reasonable default accelerometer threshold per platform.
    TR: Platforma göre makul varsayılan ivmeölçer eşiği."""
    if IVME_ESIK is not None:
        return IVME_ESIK
    # Windows winsdk gives g-units (~ -1..1); Linux iio gives raw integers.
    # Windows g-birimi (~ -1..1); Linux iio ham sayı verir.
    return 0.3 if sistem == "Windows" else 50000


def ivme_dedektoru(stop):
    """EN: EXPERIMENTAL — fire if the device physically moves. Hardware
       dependent; threshold must be calibrated per platform.
    TR: DENEYSEL — cihaz fiziksel hareket ederse yakalar. Donanıma bağlıdır;
       eşik platforma göre kalibre edilmelidir."""
    sistem = platform.system()
    esik = _ivme_esik(sistem)
    oku = None
    if sistem == "Windows":
        try:
            from winsdk.windows.devices.sensors import Accelerometer
            acc = Accelerometer.get_default()
            if acc is None:
                raise RuntimeError("no sensor / sensör bulunamadı")
            def oku():
                r = acc.get_current_reading()
                return (r.acceleration_x, r.acceleration_y, r.acceleration_z)
        except Exception as e:
            print(f"ℹ️  Accelerometer unavailable ({e}). Try 'pip install winsdk'. / "
                  f"İvmeölçer kullanılamadı.")
            return
    elif sistem == "Linux":
        import glob
        yol = None
        for d in glob.glob("/sys/bus/iio/devices/iio:device*"):
            if os.path.exists(os.path.join(d, "in_accel_x_raw")):
                yol = d; break
        if yol is None:
            print("ℹ️  Accelerometer (iio) not found. / İvmeölçer (iio) bulunamadı.")
            return
        def oku():
            def g(ax):
                with open(os.path.join(yol, f"in_accel_{ax}_raw")) as f:
                    return int(f.read().strip())
            return (g("x"), g("y"), g("z"))
    else:
        print("ℹ️  No accelerometer support on this OS. / "
              "Bu işletim sisteminde ivmeölçer desteği yok.")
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
            tetikle("📐 Accelerometer: device moved / İvmeölçer: cihaz hareket etti")
            break
        time.sleep(0.1)


# ----------------------------------------------------------- FLOW / AKIŞ -----
def pin_belirle():
    """Set and confirm a PIN. / PIN belirle ve doğrula."""
    while True:
        p1 = getpass.getpass("Set a PIN / Bir PIN belirle: ")
        if not p1:
            print("PIN cannot be empty. / PIN boş olamaz."); continue
        p2 = getpass.getpass("Repeat PIN / PIN tekrar: ")
        if p1 != p2:
            print("PINs did not match, try again. / PIN'ler uyuşmadı, tekrar dene.\n"); continue
        return p1


def main():
    print("=" * 52)
    print("     LAPTOP ANTI-THEFT ALARM / LAPTOP HIRSIZ ALARMI")
    print("       🔗 github.com/KeremIzmir/LaptopAlarmP")
    print("=" * 52)
    print("🔊 Make sure system volume is ON. / Sistem sesinin AÇIK olduğundan emin ol.")

    if not os.path.exists(SIREN_FILE):
        print("🔧 Preparing siren sound... / Siren sesi hazırlanıyor...")
        siren_uret(SIREN_FILE)

    pin = pin_belirle()
    sistem = platform.system()
    alarm = Alarm(SIREN_FILE)
    tutamac = None
    orijinal_kapak = None

    try:
        while True:
            input("\n✅ Ready. Press ENTER to arm (Ctrl+C to cancel). / "
                  "Hazır. Kurmak için ENTER (Ctrl+C iptal)...")
            trigger.clear()
            trigger_sebep["v"] = None
            stop = threading.Event()

            # Prepare detectors as (name, thread) / Dedektörleri (ad, thread) hazırla
            dedektorler = [
                ("📷 Camera/Kamera",
                 threading.Thread(target=kamera_dedektoru, args=(stop,), daemon=True)),
                ("🔌 Charger/Şarj",
                 threading.Thread(target=sarj_dedektoru, args=(stop,), daemon=True)),
            ]
            if IVME_KULLAN:
                dedektorler.append(
                    ("📐 Accel/İvme",
                     threading.Thread(target=ivme_dedektoru, args=(stop,), daemon=True)))

            # Keep awake + temporarily change lid action / Uyanık tut + kapak eylemini değiştir
            tutamac = uyumayi_engelle(sistem)
            orijinal_kapak = kapak_yonet_kur(sistem)

            for _, d in dedektorler:
                d.start()

            # Give inactive detectors time to exit / camera to warm up
            # Pasif dedektörlerin ölmesi / kameranın ısınması için süre tanı
            time.sleep(2.0)
            aktif = [ad for ad, d in dedektorler if d.is_alive()]

            if not aktif:
                print("⚠️  No detector could arm (no camera + not plugged + accel off). "
                      "NOT ARMED. / Hiçbir dedektör kurulamadı. ALARM KURULMADI.")
                stop.set()
                kapak_yonet_coz(sistem, orijinal_kapak); orijinal_kapak = None
                uyumaya_izin_ver(sistem, tutamac); tutamac = None
                if input("Try again? (y/n) / Tekrar denemek ister misin? (e/h): "
                         ).strip().lower() not in ("e", "y"):
                    break
                continue

            print("🔒 ARMED. Active detectors / ALARM KURULDU. Aktif dedektörler: "
                  + ", ".join(aktif))

            # Wait until a detector fires OR all detectors unexpectedly die
            # Bir dedektör yakalayana KADAR ya da hepsi beklenmedik şekilde ölene kadar bekle
            while not trigger.is_set() and any(d.is_alive() for _, d in dedektorler):
                time.sleep(0.2)
            stop.set()

            if not trigger.is_set():
                print("⚠️  Active detectors stopped unexpectedly. ALARM CANCELLED. / "
                      "Aktif dedektörler beklenmedik şekilde durdu. ALARM İPTAL.")
                kapak_yonet_coz(sistem, orijinal_kapak); orijinal_kapak = None
                uyumaya_izin_ver(sistem, tutamac); tutamac = None
                if input("Try again? (y/n) / Tekrar denemek ister misin? (e/h): "
                         ).strip().lower() not in ("e", "y"):
                    break
                continue

            print(f"\n🚨🚨  {trigger_sebep['v']} — ALARM!  🚨🚨")
            alarm.baslat()
            while True:
                if getpass.getpass("Enter PIN to stop / Durdurmak için PIN gir: ") == pin:
                    alarm.durdur()
                    print("🔓 Alarm off. / Alarm kapatıldı.")
                    break
                print("❌ Wrong PIN! / Yanlış PIN!")

            kapak_yonet_coz(sistem, orijinal_kapak); orijinal_kapak = None
            uyumaya_izin_ver(sistem, tutamac); tutamac = None
            if input("Arm again? (y/n) / Tekrar kurmak ister misin? (e/h): "
                     ).strip().lower() not in ("e", "y"):
                break
    except KeyboardInterrupt:
        print("\nCancelled. / İptal edildi.")
    finally:
        trigger.set()
        alarm.durdur()
        kapak_yonet_coz(sistem, orijinal_kapak)
        uyumaya_izin_ver(sistem, tutamac)
        cv2.destroyAllWindows()
        print("Exiting. / Çıkılıyor. 👋")


if __name__ == "__main__":
    main()
