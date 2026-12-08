"""컴퓨터를 켜면 KODAS 본 창도 켜지게: 시작프로그램 폴더의 'KODAS.lnk' 바로가기를 만들거나 지운다.
켜짐/꺼짐은 바로가기가 있는지로만 정한다(설정 파일에 남기지 않음 → 다른 PC·초기화해도 PC마다 따로)."""
import os
import sys

from scan_resident import launch_cmd

LINK_NAME = "KODAS.lnk"


def link_path() -> str:
    folder = os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup")
    return os.path.join(folder, LINK_NAME)


def enabled() -> bool:
    return os.path.isfile(link_path())


def enable() -> None:
    import win32com.client
    cmd = launch_cmd([])
    sc = win32com.client.Dispatch("WScript.Shell").CreateShortcut(link_path())
    sc.TargetPath = cmd[0]
    sc.Arguments = " ".join(f'"{a}"' if " " in a else a for a in cmd[1:])
    sc.WorkingDirectory = os.path.dirname(cmd[0] if getattr(sys, "frozen", False) else cmd[1])
    sc.IconLocation = cmd[0]
    sc.Save()


def disable() -> None:
    try:
        os.remove(link_path())
    except FileNotFoundError:
        pass


def set_enabled(on: bool) -> None:
    enable() if on else disable()
