"""OneDrive가 파일을 잡고 있어 os.replace가 WinError 5로 실패해도 저장된다(2026-12-10 다른 PC 오류)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import safe_io  # noqa: E402


def _files(tmp_path):
    tmp, dst = tmp_path / "기록.json.tmp", tmp_path / "기록.json"
    dst.write_text("옛것", encoding="utf-8")
    tmp.write_text("새것", encoding="utf-8")
    return str(tmp), str(dst)


def test_retry_then_ok(tmp_path, monkeypatch):
    tmp, dst = _files(tmp_path)
    real, calls = os.replace, []

    def flaky(a, b):
        calls.append(1)
        if len(calls) < 3:
            raise PermissionError(5, "액세스가 거부되었습니다")
        real(a, b)
    monkeypatch.setattr(safe_io.time, "sleep", lambda s: None)
    monkeypatch.setattr(os, "replace", flaky)
    safe_io.replace(tmp, dst)
    assert open(dst, encoding="utf-8").read() == "새것" and not os.path.exists(tmp) and len(calls) == 3


def test_always_locked_falls_back_to_copy(tmp_path, monkeypatch):
    tmp, dst = _files(tmp_path)

    def locked(a, b):
        raise PermissionError(5, "액세스가 거부되었습니다")
    monkeypatch.setattr(safe_io.time, "sleep", lambda s: None)
    monkeypatch.setattr(os, "replace", locked)
    safe_io.replace(tmp, dst)
    assert open(dst, encoding="utf-8").read() == "새것" and not os.path.exists(tmp)
