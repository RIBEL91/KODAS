"""개인정보 지킴이 — KODAS 원칙: 개인정보는 KODAS에 저장하지 않고, 밖으로 새지 않게 한다.

- 수신자 엑셀 등 개인정보가 든 파일은 KODAS 데이터에 두지 않고 윈도 임시 폴더의 'KODAS_임시'에만
  잠깐 만들고, 홈넷에 올린 뒤(성공·실패 모두) 바로 지운다. KODAS를 켤 때·끌 때도 남은 것을 지운다.
- 진행 기록 파일·작성 이력에는 이름·동호수·연락처·주민번호를 000으로 가려 적는다.
- 홈넷에 올릴 명단에 주민등록번호·전화번호가 섞여 있으면 올리지 않고 멈춘다(PrivacyStop).
"""
import os
import shutil
import tempfile

import privacy

TEMP_NAME = "KODAS_임시"
# 예전 버전이 KODAS 데이터 안에 남긴 개인정보 파일·폴더(켤 때 지운다)
LEGACY_DIRS = (("output", "upload"), ("output", "소명수신자"))
PROBE_FILES = ("recv_upload_probe.html", "recv_external_probe.html", "doclink_probe.html", "doclink_probe.png",
               "attach_probe.html")


class PrivacyStop(Exception):
    """개인정보가 샐 수 있어 작업을 멈춤."""


def temp_dir() -> str:
    """개인정보 파일을 잠깐 두는 곳(윈도 임시 폴더 — KODAS 데이터 밖, 백업·내려받기에 안 들어감)."""
    path = os.path.join(tempfile.gettempdir(), TEMP_NAME)
    os.makedirs(path, exist_ok=True)
    return path


def remove(path: str) -> None:
    try:
        if path and os.path.isfile(path):
            os.remove(path)
    except OSError:
        pass


def purge(data_dir: str | None = None) -> list[str]:
    """임시 폴더와 예전 버전이 남긴 개인정보 파일을 지운다. 지운 것 목록."""
    gone = []
    t = os.path.join(tempfile.gettempdir(), TEMP_NAME)
    if os.path.isdir(t):
        shutil.rmtree(t, ignore_errors=True)
        gone.append(t)
    if data_dir:
        for parts in LEGACY_DIRS:
            p = os.path.join(data_dir, *parts)
            if os.path.isdir(p):
                shutil.rmtree(p, ignore_errors=True)
                gone.append(p)
        for name in PROBE_FILES:
            p = os.path.join(data_dir, "logs", name)
            if os.path.isfile(p):
                remove(p)
                gone.append(p)
    return gone


def mask(text: str) -> str:
    """파일에 적기 전에 이름·동호수·연락처·주민번호를 가린다."""
    try:
        return privacy.mask_text(str(text or ""))[0]
    except Exception:
        return str(text or "")


def check_upload(names: list[str]) -> None:
    """홈넷 수신자로 올릴 명단 검사: 주민등록번호·전화번호가 있으면 멈춘다."""
    bad = []
    for i, n in enumerate(names, 1):
        kinds = {k for _s, _r, k in privacy.find_private(n) if k in ("주민번호", "연락처")}
        if kinds:
            bad.append(f"{i}번째 줄({', '.join(sorted(kinds))})")
    if bad:
        raise PrivacyStop("수신자 명단에 주민등록번호·전화번호가 들어 있어 올리지 않고 멈췄습니다.\n"
                          + ", ".join(bad[:5]) + (" …" if len(bad) > 5 else "")
                          + "\n엑셀 첫 열에는 '동 호 이름 귀하'만 두고 다시 해 주세요.")
