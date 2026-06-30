#!/usr/bin/env python3
"""
Lid survival test  /  Kapak hayatta-kalma testi
===============================================
EN: Does alarm.py's "Do nothing" + away-mode actually keep THIS laptop awake
    when the lid is closed, or does it still sleep/hibernate?
TR: alarm.py'nin 'Hiçbir şey yapma' + away-mode ayarı, bu laptopta kapağı
    kapatınca makineyi UYANIK tutuyor mu, yoksa yine uyuyor/hazırda bekliyor mu?

EN: This script stamps the time every second. If the machine sleeps, Python
    freezes and the stamp is skipped; on wake it resumes. At the end it reports
    the largest gap to decide whether it slept.
TR: Bu betik her saniye bir zaman damgası tutar. Makine uyursa Python donar ve
    o süre atlanır; uyanınca devam eder. Sonunda en büyük 'boşluk' süresini
    ölçüp uyuyup uyumadığını söyler.

STEPS / ADIMLAR:
  1) python lid_test.py
  2) When you see "Ready", CLOSE THE LID, wait ~20-30s. / "Hazır"da kapağı kapat.
  3) Open the lid. / Kapağı aç.
  4) Ctrl+C to finish -> result. / Ctrl+C ile bitir -> sonuç.
"""
import time
import platform
import alarm  # uses helper functions from alarm.py / alarm.py'deki yardımcı fonksiyonlar

sistem = platform.system()
log = []

tutamac = alarm.uyumayi_engelle(sistem)
orijinal_kapak = alarm.kapak_yonet_kur(sistem)

print("\n🟢 Ready. CLOSE the lid now (~20-30s), then open. Ctrl+C to finish. / "
      "Hazır. Kapağı kapat (~20-30 sn), sonra aç. Bitince Ctrl+C.\n")
try:
    while True:
        log.append(time.time())
        time.sleep(1.0)
except KeyboardInterrupt:
    pass
finally:
    alarm.kapak_yonet_coz(sistem, orijinal_kapak)
    alarm.uyumaya_izin_ver(sistem, tutamac)

# --- Analysis / Analiz ---
bosluklar = [log[i] - log[i - 1] for i in range(1, len(log))]
en_buyuk = max(bosluklar) if bosluklar else 0.0
print(f"\nTotal records / Toplam kayıt : {len(log)} s")
print(f"Largest gap / En büyük boşluk : {en_buyuk:.1f} s")
if en_buyuk > 4:
    print(f"\n❌ The machine SLEPT ~{en_buyuk:.0f}s with the lid closed. / "
          f"Makine kapak kapalıyken ~{en_buyuk:.0f} sn UYUDU.")
    print("   'Do nothing' does not hold here -> alarm can only sound in the / "
          "'Hiçbir şey yapma' tutmuyor -> alarm sadece")
    print("   instant before power is cut. / güç kesilmeden önceki ANDA çalabilir.")
else:
    print("\n✅ The machine STAYED AWAKE with the lid closed! / "
          "Makine kapak kapalıyken UYANIK kaldı!")
    print("   'Do nothing' works -> the alarm survives a lid close. / "
          "'Hiçbir şey yapma' çalışıyor -> kapak kapansa bile alarm yaşar.")
