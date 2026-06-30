#!/usr/bin/env python3
"""
Keep Awake  /  Uyanık Tut — stay on even when the lid is closed
===============================================================
EN: While this script runs:
  • It stops the system from sleeping while idle
    (Windows away-mode / macOS caffeinate / Linux systemd-inhibit).
  • On Windows it temporarily sets the LID action to "Do nothing", so closing
    the lid does NOT sleep / hibernate / power off the machine.
  • Press Ctrl+C to stop -> all settings are RESTORED.
TR: Bu betik çalışırken:
  • Sistemin boşta uyumasını engeller
    (Windows away-mode / macOS caffeinate / Linux systemd-inhibit).
  • Windows'ta KAPAK eylemini geçici olarak "Hiçbir şey yapma" yapar; böylece
    kapağı kapatınca makine UYUMAZ / HAZIRDA BEKLEMEZ / KAPANMAZ.
  • Durdurmak için Ctrl+C → tüm ayarlar ESKİ HALİNE döner.

Run / Çalıştır:  python keep_awake.py

NOTE 1 / NOT 1: Settings are restored only on NORMAL exit (Ctrl+C). If you
   force-kill the window, the lid action stays "Do nothing" — run again and exit
   with Ctrl+C to fix, or set it manually in Power Options.
   / Ayarlar yalnızca Ctrl+C ile normal çıkışta geri alınır.
NOTE 2 / NOT 2: On battery, keeping the lid closed drains it; the machine keeps
   running as long as this script is open.
   / Pilde kapağı kapalı tutmak pili tüketir; betik açık kaldıkça makine çalışır.
"""

import re
import time
import platform
import subprocess
from datetime import datetime

# Windows power-setting GUIDs (lid action) / Windows güç ayarı GUID'leri (kapak eylemi)
SUB_BUTTONS = "4f971e89-eebd-4455-a8de-9e59040e7347"
LID_GUID    = "5ca83367-6e45-459f-a27b-476b1d01c936"

# Lid action names / Kapak eylemi adları
KAPAK_AD = {0: "Do nothing/Hiçbir şey", 1: "Sleep/Uyku",
            2: "Hibernate/Hazırda beklet", 3: "Shut down/Kapat"}


# ---------------------------------------------------- KEEP AWAKE / UYKU ENGELLE
def uyku_engelle_baslat(sistem):
    """EN: Stop the system from sleeping while idle; return a handle.
    TR: Sistemin boşta uyumasını engeller; bir 'tutamaç' döndürür."""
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
    import shutil
    if shutil.which("systemd-inhibit"):
        try:
            return subprocess.Popen([
                "systemd-inhibit", "--what=sleep:idle:handle-lid-switch",
                "--why=Keep awake / Uyanik tut", "sleep", "999999"])
        except Exception:
            return None
    return None


def uyku_engelle_bitir(sistem, tutamac):
    """Release the keep-awake lock. / Uyanık-tutmayı serbest bırak."""
    if sistem == "Windows":
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)  # ES_CONTINUOUS
    elif tutamac is not None:
        try:
            tutamac.terminate()
        except Exception:
            pass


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


def kapak_override_baslat(sistem):
    """EN: Set lid action to 'Do nothing'; return original. /
    TR: Kapak eylemini 'Hiçbir şey yapma' yapar; orijinali döndürür."""
    if sistem != "Windows":
        return None
    orig = kapak_oku()
    if orig is None:
        print("ℹ️  Lid power setting unreadable; not managed. / "
              "Kapak güç ayarı okunamadı; yönetilemiyor.")
        print("    Manual / Elle: Power Options → 'When I close the lid → Do nothing'.")
        return None
    if orig == (0, 0):
        print("ℹ️  Lid action is already 'Do nothing'. No change. / "
              "Kapak eylemi zaten 'Hiçbir şey yapma'. Değişiklik yapılmadı.")
        return None
    kapak_yaz(0, 0)
    print(f"🔧 Lid action set to 'Do nothing' / Kapak eylemi geçici 'Hiçbir şey "
          f"yapma' yapıldı (orig: AC={KAPAK_AD.get(orig[0], orig[0])}, "
          f"DC={KAPAK_AD.get(orig[1], orig[1])}).")
    return orig


def kapak_override_bitir(sistem, orig):
    """Restore the original lid action. / Kapak eylemini eski haline döndürür."""
    if sistem != "Windows" or orig is None:
        return
    kapak_yaz(orig[0], orig[1])
    print(f"↩️  Lid action restored / Kapak eylemi eski haline döndürüldü "
          f"(AC={KAPAK_AD.get(orig[0], orig[0])}, DC={KAPAK_AD.get(orig[1], orig[1])}).")


# ----------------------------------------------------------- FLOW / AKIŞ -----
def main():
    sistem = platform.system()
    print("=" * 54)
    print("     KEEP AWAKE / UYANIK TUT — stays on with lid closed")
    print("       🔗 github.com/KeremIzmir/LaptopAlarmP")
    print("=" * 54)

    tutamac = uyku_engelle_baslat(sistem)
    orijinal_kapak = kapak_override_baslat(sistem)

    print("✅ System kept awake. You can close the lid now. / "
          "Sistem uyanık tutuluyor. Artık kapağı kapatabilirsin.")
    print("   Ctrl+C to stop (settings auto-restored). / "
          "Durdurmak için Ctrl+C (ayarlar otomatik geri alınır)\n")

    bas = time.time()
    try:
        while True:
            gecen = int(time.time() - bas)
            sa, kalan = divmod(gecen, 3600)
            dk, sn = divmod(kalan, 60)
            print(f"⏱️  Awake time / Uyanık süresi: {sa:02d}:{dk:02d}:{sn:02d}   "
                  f"(now/şu an {datetime.now().strftime('%H:%M:%S')})",
                  end="\r", flush=True)
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n\n⏹️  Stopping… / Durduruluyor…")
    finally:
        kapak_override_bitir(sistem, orijinal_kapak)
        uyku_engelle_bitir(sistem, tutamac)
        print("Done. / Bitti. 👋")


if __name__ == "__main__":
    main()
