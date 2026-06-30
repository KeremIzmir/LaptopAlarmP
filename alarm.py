#!/usr/bin/env python3
"""
Laptop Hırsız Alarmı
--------------------
Bilgisayarı bir yere bırakırsın, alarmı "kurarsın". Kamera bir hareket
algıladığı an (biri yaklaşır ya da dizüstünü kaldırırsa) yüksek sesli bir
siren çalmaya başlar. Sireni susturmanın tek yolu doğru PIN'i girmektir.

Kurulum:   pip install opencv-python
Çalıştır:  python alarm.py
(Gerçek bir terminalden çalıştır — PIN girişi için gerekli.
 Linux'ta ses için aplay/paplay/ffplay'den biri kurulu olmalı; genelde vardır.)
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

# ---- Ayarlar (istediğin gibi değiştir) ----------------------------------
CAMERA_INDEX = 0      # Birden fazla kamera varsa 1, 2 ... dene
SENSITIVITY  = 9000   # DÜŞÜK = daha hassas. Yanlış alarm olursa ARTIR.
ARM_DELAY    = 5      # Alarmı kurduktan kaç saniye sonra devreye girsin
SIREN_FILE   = "siren.wav"
# -------------------------------------------------------------------------


def siren_uret(path, sure=2.0, ornekleme=44100):
    """Sadece standart kütüphane ile yükselip alçalan bir siren sesi üretir."""
    n = int(sure * ornekleme)
    genlik = 32767
    with wave.open(path, "w") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(ornekleme)
        veri = bytearray()
        for i in range(n):
            t = i / ornekleme
            frekans = 700 + 500 * math.sin(2 * math.pi * 1.5 * t)  # iniş-çıkış
            ornek = genlik * math.sin(2 * math.pi * frekans * t)
            veri += struct.pack("<h", int(ornek))
        w.writeframes(bytes(veri))


class Alarm:
    """Platformdan bağımsız, ekstra kurulum gerektirmeyen sesli alarm."""

    def __init__(self, dosya):
        self.dosya = dosya
        self.sistem = platform.system()
        self._dur = threading.Event()
        self._proc = None
        self._thread = None

    def _komut(self):
        if self.sistem == "Darwin":            # macOS
            return ["afplay", self.dosya]
        for p in ("paplay", "aplay"):          # Linux
            if shutil.which(p):
                return [p, self.dosya]
        if shutil.which("ffplay"):
            return ["ffplay", "-nodisp", "-autoexit",
                    "-loglevel", "quiet", self.dosya]
        return None

    def _dongu(self):
        komut = self._komut()
        if komut is None:                      # hiç oynatıcı yoksa terminal zili
            while not self._dur.is_set():
                sys.stdout.write("\a"); sys.stdout.flush()
                time.sleep(0.4)
            return
        while not self._dur.is_set():
            self._proc = subprocess.Popen(
                komut, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
            self._proc.wait()

    def baslat(self):
        if self.sistem == "Windows":
            import winsound
            winsound.PlaySound(
                self.dosya,
                winsound.SND_FILENAME | winsound.SND_LOOP | winsound.SND_ASYNC,
            )
        else:
            self._dur.clear()
            self._thread = threading.Thread(target=self._dongu, daemon=True)
            self._thread.start()

    def durdur(self):
        if self.sistem == "Windows":
            import winsound
            winsound.PlaySound(None, winsound.SND_PURGE)
        else:
            self._dur.set()
            if self._proc:
                try:
                    self._proc.terminate()
                except Exception:
                    pass


def hareket_bekle():
    """Kamerayı izler; belirgin bir hareket görene kadar bekler.
    Hareket algılanırsa True, kamera açılamazsa False döner."""
    cap = cv2.VideoCapture(CAMERA_INDEX)
    if not cap.isOpened():
        print("⚠️  Kamera açılamadı. CAMERA_INDEX değerini değiştirmeyi dene.")
        return False

    try:
        for _ in range(15):        # kamera ısınsın diye ilk kareleri at
            cap.read()

        onceki = None
        print(f"⏳ {ARM_DELAY} saniye içinde alarm devreye giriyor, uzaklaş...")
        devreye = time.time() + ARM_DELAY

        while True:
            ok, kare = cap.read()
            if not ok:
                continue
            gri = cv2.cvtColor(kare, cv2.COLOR_BGR2GRAY)
            gri = cv2.GaussianBlur(gri, (21, 21), 0)

            # Kurulum süresi dolana kadar referansı tazele, hareketi sayma
            if onceki is None or time.time() < devreye:
                onceki = gri
                continue

            fark = cv2.absdiff(onceki, gri)
            esik = cv2.threshold(fark, 25, 255, cv2.THRESH_BINARY)[1]
            esik = cv2.dilate(esik, None, iterations=2)
            onceki = gri

            if cv2.countNonZero(esik) > SENSITIVITY:
                return True
    finally:
        cap.release()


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
    print("=" * 44)
    print("        LAPTOP HIRSIZ ALARMI")
    print("=" * 44)

    if not os.path.exists(SIREN_FILE):
        print("🔧 Siren sesi hazırlanıyor...")
        siren_uret(SIREN_FILE)

    pin = pin_belirle()
    alarm = Alarm(SIREN_FILE)

    try:
        while True:
            input("\n✅ Hazır. Alarmı kurmak için ENTER'a bas...")
            if not hareket_bekle():
                break  # kamera yoksa çık

            print("\n🚨🚨  HAREKET ALGILANDI — ALARM!  🚨🚨")
            alarm.baslat()

            while True:
                girilen = getpass.getpass("Durdurmak için PIN gir: ")
                if girilen == pin:
                    alarm.durdur()
                    print("🔓 Alarm kapatıldı.")
                    break
                print("❌ Yanlış PIN!")

            if input("Tekrar kurmak ister misin? (e/h): ").strip().lower() != "e":
                break
    except KeyboardInterrupt:
        pass
    finally:
        alarm.durdur()
        cv2.destroyAllWindows()
        print("\nÇıkılıyor. 👋")


if __name__ == "__main__":
    main()
