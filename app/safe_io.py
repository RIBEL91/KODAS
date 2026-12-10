"""임시 파일(.tmp)을 원래 파일로 바꿔치기 — OneDrive 바탕화면에서도 되게(2026-12-10).

OneDrive·백신이 막 저장된 파일을 잠깐 잡고 있으면 os.replace가 'WinError 5 액세스가 거부되었습니다'
또는 'WinError 32 다른 프로세스가 사용 중'으로 실패한다. 잠깐씩 기다리며 다시 해 보고,
그래도 안 되면 원래 파일에 내용을 직접 덮어쓴 뒤 임시 파일을 지운다.
"""
import os
import shutil
import time

_WAITS = (0.05, 0.1, 0.2, 0.3, 0.5, 0.8)          # 모두 합쳐 2초 남짓


def replace(tmp: str, dst: str) -> None:
    last = None
    for w in (0,) + _WAITS:
        if w:
            time.sleep(w)
        try:
            os.replace(tmp, dst)
            return
        except PermissionError as ex:              # WinError 5·32 (잠김)
            last = ex
    try:                                           # 바꿔치기가 끝내 막히면 직접 덮어쓰기
        for w in (0,) + _WAITS:
            if w:
                time.sleep(w)
            try:
                shutil.copyfile(tmp, dst)
                break
            except PermissionError as ex:
                last = ex
        else:
            raise last
    finally:
        if os.path.exists(tmp) and os.path.exists(dst):
            try:
                os.remove(tmp)
            except OSError:
                pass
