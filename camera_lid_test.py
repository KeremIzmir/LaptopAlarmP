#!/usr/bin/env python3
"""
Camera + lid test  /  Kamera + kapak testi
==========================================
EN: With the lid closed (machine awake), does the camera STILL deliver frames,
    and does the image GO DARK? If it darkens, we can catch the battery+lid
    theft case via camera-darkness.
TR: Kapak kapalıyken (makine uyanıkken) kamera HÂLÂ kare üretiyor mu, ve görüntü
    KARARIYOR mu? Kararıyorsa, pil+kapak senaryosunu kamera-kararma ile yakalarız.

EN: Logs brightness every ~0.3s to the screen AND to camera_log.txt (you can't
    see the screen with the lid closed).
TR: Her ~0.3 sn'de parlaklığı ekrana VE camera_log.txt dosyasına yazar (kapak
    kapalıyken ekranı göremezsin).

STEPS / ADIMLAR:
  1) python camera_lid_test.py   (close the Camera app first / önce Kamera uygulamasını kapat)
  2) When you see "Ready", CLOSE THE LID ~15s. / "Hazır"da kapağı kapat ~15 sn.
  3) Open the lid. / Kapağı aç.
  4) Ctrl+C -> result. / Ctrl+C -> sonuç.
"""
import time
import platform
import cv2
import alarm  # helper functions from alarm.py / alarm.py'deki yardımcı fonksiyonlar

sistem = platform.system()
tutamac = alarm.uyumayi_engelle(sistem)
orijinal_kapak = alarm.kapak_yonet_kur(sistem)

cap = cv2.VideoCapture(alarm.CAMERA_INDEX)
kayit = []  # (seconds, brightness, ok) / (saniye, parlaklik, ok)
log = open("camera_log.txt", "w", encoding="utf-8")

print("\n🟢 Ready. CLOSE the lid now (~15s), then open. Ctrl+C to finish. / "
      "Hazır. Kapağı kapat (~15 sn), sonra aç. Bitince Ctrl+C.\n")
t0 = time.time()
try:
    while True:
        ok, kare = cap.read()
        if ok:
            gri = cv2.cvtColor(kare, cv2.COLOR_BGR2GRAY)
            parlaklik = float(gri.mean())
        else:
            parlaklik = -1.0
        dt = time.time() - t0
        kayit.append((dt, parlaklik, ok))
        satir = f"{dt:6.1f}s  brightness/parlaklik={parlaklik:6.1f}  frame_ok/kare_ok={ok}"
        print(satir)
        log.write(satir + "\n"); log.flush()
        time.sleep(0.3)
except KeyboardInterrupt:
    pass
finally:
    cap.release()
    log.close()
    alarm.kapak_yonet_coz(sistem, orijinal_kapak)
    alarm.uyumaya_izin_ver(sistem, tutamac)

# --- Analysis / Analiz ---
okumalar = [p for _, p, ok in kayit if ok]
basarisiz = sum(1 for _, _, ok in kayit if not ok)
en_dusuk = min(okumalar) if okumalar else -1
en_yuksek = max(okumalar) if okumalar else -1
karanlik_var = any(p < alarm.DARK_NOW for p in okumalar)

print(f"\nTotal samples / Toplam ölçüm  : {len(kayit)}")
print(f"Failed reads / Başarısız read  : {basarisiz}")
print(f"Brightness range / Parlaklık aralığı: {en_dusuk:.0f} .. {en_yuksek:.0f}")
if kayit and basarisiz > len(kayit) * 0.3:
    print("\n⚠️ Camera STOPPED delivering frames when the lid closed. / "
          "Kapak kapanınca kamera kare ÜRETMEYİ BIRAKTI.")
    print("   -> Camera-darkness is unreliable for the lid here. / "
          "-> Kamera-kararma kapak için bu makinede güvenilmez.")
elif karanlik_var:
    print(f"\n✅ Camera WENT DARK when the lid closed (brightness < {alarm.DARK_NOW}). / "
          f"Kapak kapanınca kamera KARARDI.")
    print("   -> Lid-darkness trigger WORKS. Thresholds can be tuned. / "
          "-> Kapak-kararma tetikleme ÇALIŞIR. Eşikler kalibre edilebilir.")
else:
    print("\nℹ️ Camera delivered frames but didn't get dark enough. / "
          "Kamera kare üretti ama yeterince kararmadı.")
    print(f"   -> Tune DARK_NOW (now {alarm.DARK_NOW}) to the lowest value above. / "
          f"-> DARK_NOW eşiğini yukarıdaki en düşük değere göre ayarla.")
