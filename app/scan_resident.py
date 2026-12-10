"""스캔파일 관리 — KODAS.exe --scan 으로 켜지는 상주 모드(화면 오른쪽 아래 알림 영역 아이콘).

- 유용한 기능 [스캔파일 관리하기]를 처음 누르면 설치(install): 시작프로그램에 'KODAS 스캔파일 관리' 바로가기(--scan)를 만들고
  바로 켠다. 이후 PC를 켤 때마다 자동으로 켜져 KODAS 본 창 없이 스캔 폴더를 지켜본다.
- 설정은 KODAS 설정(settings.json의 scan_lock)을 그대로 쓴다. 설정 파일이 바뀌면 몇 초 안에 다시 읽는다.
- 아이콘 오른쪽 클릭: 설정 열기(KODAS를 열고 스캔파일 관리하기 창) / 스캔 폴더 열기 / 기록 보기 / 제거 / 종료.
- 하는 일은 scan_lock(PDF 비밀번호 · 이미지 용량 줄이기).
"""
import ctypes
import datetime as dt
import json
import os
import subprocess
import sys
import threading
from ctypes import wintypes

import paths
import scan_lock

MUTEX = "Local\\KODAS_스캔파일관리"
LINK_NAME = "KODAS 스캔파일 관리.lnk"
OPEN_FLAG = "스캔파일관리_열기.flag"      # 아이콘 [설정 열기] → KODAS 본 창이 이 표시를 보고 설정 창을 연다
TITLE = "KODAS 스캔파일 관리"


# ---------------- 바깥(KODAS 본 창)에서 쓰는 것 ----------------
def launch_cmd(args: list[str]) -> list[str]:
    """이 KODAS를 args로 다시 켜는 명령(exe면 KODAS.exe, 소스면 python gui.py)."""
    if getattr(sys, "frozen", False):
        return [sys.executable, *args]
    exe = sys.executable.replace("python.exe", "pythonw.exe")
    return [exe if os.path.isfile(exe) else sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "gui.py"), *args]


def startup_link() -> str:
    folder = os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup")
    return os.path.join(folder, LINK_NAME)


def installed() -> bool:
    return os.path.isfile(startup_link())


def running() -> bool:
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenMutexW.restype = wintypes.HANDLE
    k32.OpenMutexW.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)
    h = k32.OpenMutexW(0x00100000, False, MUTEX)      # SYNCHRONIZE
    if h:
        k32.CloseHandle(h)
        return True
    return False


def start() -> None:
    """상주 모드를 켠다(이미 켜져 있으면 그대로)."""
    if not running():
        subprocess.Popen(launch_cmd(["--scan"]), cwd=paths.program_dir() if hasattr(paths, "program_dir") else None,
                         creationflags=getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0))


def install() -> None:
    """시작프로그램 바로가기를 만들고 바로 켠다."""
    import win32com.client
    cmd = launch_cmd(["--scan"])
    sc = win32com.client.Dispatch("WScript.Shell").CreateShortcut(startup_link())
    sc.TargetPath = cmd[0]
    sc.Arguments = " ".join(f'"{a}"' if " " in a else a for a in cmd[1:])
    sc.WorkingDirectory = os.path.dirname(cmd[0] if getattr(sys, "frozen", False) else cmd[1])
    sc.IconLocation = cmd[0]
    sc.Save()
    start()


def stop_running() -> None:
    """켜져 있는 상주 모드에 끝내라고 알린다(표시 파일)."""
    try:
        open(os.path.join(paths.data_dir(), "스캔파일관리_끝.flag"), "w").close()
    except OSError:
        pass


def uninstall() -> None:
    try:
        os.remove(startup_link())
    except OSError:
        pass
    stop_running()


def log_path() -> str:
    return os.path.join(paths.sub_dir("logs"), "스캔파일관리.log")


def cfg_shrink_kb(sc: dict) -> int:
    """설정의 최대 용량(KB). 예전 설정(MB)도 KB로 바꿔 읽는다."""
    try:
        if sc.get("shrink_kb"):
            return max(0, int(float(sc["shrink_kb"])))
        if sc.get("shrink_mb"):
            return max(0, int(float(sc["shrink_mb"]) * 1024))
    except (TypeError, ValueError):
        pass
    return 0


# ---------------- 상주 모드 본체 ----------------
def cfg_pdf_kb(sc: dict) -> int:
    """PDF 줄이기 최대 용량(KB). 켜져 있지 않으면 0."""
    try:
        return max(0, int(float(sc.get("pdf_shrink_kb") or 0))) if sc.get("pdf_shrink_on") else 0
    except (TypeError, ValueError):
        return 0


def _log(msg: str) -> None:
    try:
        p = log_path()
        if os.path.isfile(p) and os.path.getsize(p) > 1_000_000:
            os.replace(p, p + ".old")
        with open(p, "a", encoding="utf-8") as f:
            f.write(f"[{dt.datetime.now():%Y-%m-%d %H:%M:%S}] {msg}\n")
    except OSError:
        pass


def _read_cfg() -> tuple[dict, str]:
    import settings_store
    try:
        with open(settings_store.PATH, encoding="utf-8") as f:
            sc = dict((json.load(f) or {}).get("scan_lock") or {})
    except (OSError, ValueError, AttributeError):
        sc = {}
    pw = ""
    if sc.get("on") and sc.get("pw"):
        try:
            from app_config import decrypt
            pw = decrypt(sc["pw"])
        except Exception:
            pw = ""
    return sc, pw


def _msgbox(text: str, yesno: bool = False) -> bool:
    # MB_YESNO · MB_ICONINFORMATION · MB_SETFOREGROUND(앞으로 나와 바로 눌리게) · MB_TOPMOST
    flags = (0x4 if yesno else 0x0) | 0x40 | 0x10000 | 0x40000
    return ctypes.windll.user32.MessageBoxW(None, text, TITLE, flags) in (1, 6)


_ASKING = threading.Lock()


def _ask_async(text: str, on_yes) -> None:
    """아이콘 메뉴에서 묻는 창: 아이콘 처리와 따로(별도 스레드) 띄우고, 이미 떠 있으면 또 띄우지 않는다.
    (메뉴 처리 안에서 띄우면 창이 두 개 겹쳐 뜨고 예·아니요가 안 눌리던 문제, 2026-12-10)"""
    if not _ASKING.acquire(blocking=False):
        return

    def work():
        try:
            yes = _msgbox(text, yesno=True)
        finally:
            _ASKING.release()
        if yes:
            on_yes()
    threading.Thread(target=work, daemon=True).start()


class Resident:
    def __init__(self):
        self.watcher = None
        self.sig = None
        self.stop = threading.Event()
        self.icon = None

    def _settings_sig(self):
        import settings_store
        try:
            st = os.stat(settings_store.PATH)
            return st.st_mtime, st.st_size
        except OSError:
            return None

    def _apply(self):
        """설정을 읽어 지켜보기를 다시 켠다."""
        sc, pw = _read_cfg()
        kb = cfg_shrink_kb(sc) if sc.get("shrink_on") else 0
        pdf_kb = cfg_pdf_kb(sc)
        folder = sc.get("folder", "")
        old = self.watcher
        new_key = (folder, pw, kb, pdf_kb, sc.get("since", 0))
        if old is not None and getattr(self, "_key", None) == new_key:
            return
        if old:
            old.stop()
        self.watcher, self._key = None, new_key
        if folder and (pw or kb or pdf_kb) and os.path.isdir(folder):
            self.watcher = scan_lock.ScanWatcher(folder, pw, sc.get("since", 0), log=_log, shrink_bytes=kb * 1024,
                                                 pdf_bytes=pdf_kb * 1024)
            self.watcher.start()
        elif folder and (pw or kb or pdf_kb):
            _log(f"⚠️ 스캔 폴더가 없습니다: {folder}")
        if self.icon:
            self.icon.title = TITLE + (" — 지켜보는 중" if self.watcher else " — 꺼짐")

    def _loop(self):
        end_flag = os.path.join(paths.data_dir(), "스캔파일관리_끝.flag")
        try:
            os.remove(end_flag)
        except OSError:
            pass
        while not self.stop.wait(3):
            if os.path.isfile(end_flag):
                try:
                    os.remove(end_flag)
                except OSError:
                    pass
                self.quit()
                return
            sig = self._settings_sig()
            if sig != self.sig:
                self.sig = sig
                self._apply()

    # ---- 메뉴 ----
    def open_settings(self, *_a):
        try:
            open(os.path.join(paths.data_dir(), OPEN_FLAG), "w").close()
        except OSError:
            pass
        subprocess.Popen(launch_cmd([]))          # KODAS가 열려 있으면 그 창이 앞으로 오고 표시를 보고 설정 창을 연다

    def open_folder(self, *_a):
        sc, _ = _read_cfg()
        if os.path.isdir(sc.get("folder", "")):
            os.startfile(sc["folder"])

    def open_log(self, *_a):
        if os.path.isfile(log_path()):
            os.startfile(log_path())

    def remove(self, *_a):
        def yes():
            try:
                os.remove(startup_link())
            except OSError:
                pass
            _log("제거함")
            self.quit()
        _ask_async("스캔파일 관리를 제거할까요?\n(PC를 켤 때 자동으로 실행되지 않습니다. 설정과 처리한 파일은 그대로)\n"
                   "다시 쓰려면 KODAS 유용한 기능 → 스캔파일 관리하기를 누르세요.", yes)

    def ask_quit(self, *_a):
        _ask_async("끝내면 스캔파일을 처리하지 않습니다.\n(다음에 PC를 켜면 다시 실행되고, 그동안 스캔한 파일도 처리합니다)\n\n끝낼까요?",
                   self.quit)

    def quit(self):
        self.stop.set()
        if self.watcher:
            self.watcher.stop()
        if self.icon:
            self.icon.stop()

    def run(self):
        import pystray
        from PIL import Image
        self.sig = self._settings_sig()
        img = Image.open(os.path.join(paths.bundle_dir(), "assets", "app.ico"))
        menu = pystray.Menu(
            pystray.MenuItem("설정 열기", self.open_settings, default=True),
            pystray.MenuItem("스캔 폴더 열기", self.open_folder),
            pystray.MenuItem("기록 보기", self.open_log),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("제거", self.remove),
            pystray.MenuItem("종료", self.ask_quit))
        self.icon = pystray.Icon("kodas_scan", img, TITLE, menu)
        self._apply()
        threading.Thread(target=self._loop, daemon=True).start()
        self.icon.run()


def run() -> None:
    """KODAS.exe --scan 의 시작점. 하나만 켠다."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = wintypes.HANDLE
    k32.CreateMutexW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
    global _HANDLE
    _HANDLE = k32.CreateMutexW(None, False, MUTEX)
    if ctypes.get_last_error() == 183:
        return
    _log("스캔파일 관리 시작")
    Resident().run()
