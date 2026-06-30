#!/usr/bin/env python3
"""
Kapak hayatta-kalma testi
=========================
SORU: alarm3'ün 'Hiçbir şey yapma' + away-mode ayarı, bu laptopta kapağı
kapatınca makineyi UYANIK tutuyor mu, yoksa yine uyuyor/hazırda bekliyor mu?

NASIL: Bu betik her saniye bir zaman damgası tutar. Makine uyursa Python
donar ve o süre boyunca damga atlanır; uyanınca kaldığı yerden devam eder.
Sonunda en büyük 'boşluk' süresini ölçüp uyuyup uyumadığını söyler.

ADIMLAR:
  1) python kapak_test.py
  2) "Hazır" yazısını görünce KAPAĞI KAPAT, ~20-30 saniye bekle.
  3) Kapağı AÇ.
  4) Ctrl+C ile bitir → sonucu yazar.
"""
import time
import platform
import alarm3  # aynı klasördeki yardımcı fonksiyonları kullanır

sistem = platform.system()
log = []

tutamac = alarm3.uyumayi_engelle(sistem)
orijinal_kapak = alarm3.kapak_yonet_kur(sistem)

print("\n🟢 Hazır. ŞİMDİ kapağı kapat (~20-30 sn), sonra aç. Bitince Ctrl+C.\n")
try:
    while True:
        log.append(time.time())
        time.sleep(1.0)
except KeyboardInterrupt:
    pass
finally:
    alarm3.kapak_yonet_coz(sistem, orijinal_kapak)
    alarm3.uyumaya_izin_ver(sistem, tutamac)

# --- Analiz ---
bosluklar = [log[i] - log[i - 1] for i in range(1, len(log))]
en_buyuk = max(bosluklar) if bosluklar else 0.0
print(f"\nToplam kayıt : {len(log)} saniye")
print(f"En büyük boşluk: {en_buyuk:.1f} sn")
if en_buyuk > 4:
    print(f"\n❌ Makine kapak kapalıyken ~{en_buyuk:.0f} sn boyunca UYUDU.")
    print("   'Hiçbir şey yapma' bu donanımda tutmuyor → kapak kapanınca alarm")
    print("   sadece güç kesilmeden önceki ANDA (instant tetikleme) çalabilir.")
else:
    print("\n✅ Makine kapak kapalıyken UYANIK kaldı!")
    print("   'Hiçbir şey yapma' çalışıyor → kapak kapansa bile alarm yaşar.")
