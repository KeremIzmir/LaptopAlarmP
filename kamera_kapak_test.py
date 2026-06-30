#!/usr/bin/env python3
"""
Kamera + kapak testi
====================
SORU: Kapak kapalıyken (makine uyanıkken) kamera HÂLÂ kare üretiyor mu,
ve görüntü KARARIYOR mu? Kararıyorsa, pil+kapak senaryosunu kamera-kararma
ile yakalayabiliriz.

NASIL: Her ~0.3 sn'de kamera parlaklığını ölçer ve hem ekrana hem
kamera_log.txt dosyasına yazar (kapak kapalıyken ekranı göremezsin, o yüzden
dosyaya da yazıyoruz).

ADIMLAR:
  1) python kamera_kapak_test.py
  2) "Hazır" yazınca KAPAĞI KAPAT, ~15 saniye bekle.
  3) Kapağı AÇ.
  4) Ctrl+C ile bitir → sonucu yazar (kamera_log.txt'de de tüm iz var).
"""
import time
import platform
import cv2
import alarm3  # aynı klasördeki yardımcı fonksiyonlar

sistem = platform.system()
tutamac = alarm3.uyumayi_engelle(sistem)
orijinal_kapak = alarm3.kapak_yonet_kur(sistem)

cap = cv2.VideoCapture(alarm3.CAMERA_INDEX)
kayit = []  # (saniye, parlaklik, ok)
log = open("kamera_log.txt", "w", encoding="utf-8")

print("\n🟢 Hazır. ŞİMDİ kapağı kapat (~15 sn), sonra aç. Bitince Ctrl+C.\n")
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
        satir = f"{dt:6.1f} sn  parlaklik={parlaklik:6.1f}  kare_ok={ok}"
        print(satir)
        log.write(satir + "\n"); log.flush()
        time.sleep(0.3)
except KeyboardInterrupt:
    pass
finally:
    cap.release()
    log.close()
    alarm3.kapak_yonet_coz(sistem, orijinal_kapak)
    alarm3.uyumaya_izin_ver(sistem, tutamac)

# --- Analiz ---
okumalar = [p for _, p, ok in kayit if ok]
basarisiz = sum(1 for _, _, ok in kayit if not ok)
en_dusuk = min(okumalar) if okumalar else -1
en_yuksek = max(okumalar) if okumalar else -1
karanlik_var = any(p < alarm3.DARK_NOW for p in okumalar)

print(f"\nToplam ölçüm    : {len(kayit)}")
print(f"Başarısız read  : {basarisiz}")
print(f"Parlaklık aralığı: {en_dusuk:.0f} .. {en_yuksek:.0f}")
if kayit and basarisiz > len(kayit) * 0.3:
    print("\n⚠️ Kapak kapanınca kamera kare ÜRETMEYİ BIRAKTI (donanım beslemeyi kesiyor).")
    print("   → Kamera-kararma yöntemi bu makinede kapak için güvenilmez.")
elif karanlik_var:
    print(f"\n✅ Kapak kapanınca kamera KARARDI (parlaklık < {alarm3.DARK_NOW}).")
    print("   → Kapak-kararma tetikleme ÇALIŞIR. Eşikler kalibre edilebilir.")
else:
    print("\nℹ️ Kamera kare üretti ama yeterince kararmadı.")
    print(f"   → DARK_NOW (şu an {alarm3.DARK_NOW}) eşiğini yukarıdaki en düşük değere göre ayarla.")
