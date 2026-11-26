import os

import pytest

import pii_guard
import roster


def test_check_upload_stops_on_rrn_and_phone():
    pii_guard.check_upload(["광주양림2 204동 502호 가가가 귀하"])              # 동호·이름만이면 통과
    with pytest.raises(pii_guard.PrivacyStop, match="주민등록번호"):
        pii_guard.check_upload(["가가가 귀하 900101-1234567"])
    with pytest.raises(pii_guard.PrivacyStop):
        pii_guard.check_upload(["204동 502호 가가가 010-1234-5678"])


def test_clean_copy_refuses_private(tmp_path):
    src = tmp_path / "a.csv"
    src.write_text("가나 101동 101호 가가가 귀하 010-1234-5678\n", encoding="utf-8")
    with pytest.raises(pii_guard.PrivacyStop):
        roster.clean_upload_copy(str(src), str(tmp_path / "up"))
    assert not (tmp_path / "up" / "upload_recipients.xlsx").exists()


def test_mask_for_files():
    out = pii_guard.mask("수신자: 101동 1001호 홍길동 귀하 (010-1234-5678)")
    assert "홍길동" not in out and "1234-5678" not in out and "1001호" not in out


def test_purge_removes_temp_and_legacy(tmp_path, monkeypatch):
    monkeypatch.setattr(pii_guard.tempfile, "gettempdir", lambda: str(tmp_path / "tmp"))
    t = pii_guard.temp_dir()
    open(os.path.join(t, "x.xlsx"), "w").close()
    data = tmp_path / "data"
    (data / "output" / "upload").mkdir(parents=True)
    (data / "output" / "소명수신자").mkdir(parents=True)
    (data / "output" / "selftest").mkdir(parents=True)
    (data / "logs").mkdir()
    (data / "logs" / "recv_upload_probe.html").write_text("x")
    (data / "logs" / "app_20261126.log").write_text("x")
    pii_guard.purge(str(data))
    assert not os.path.exists(t)
    assert not (data / "output" / "upload").exists() and not (data / "output" / "소명수신자").exists()
    assert not (data / "logs" / "recv_upload_probe.html").exists()
    assert (data / "output" / "selftest").exists() and (data / "logs" / "app_20261126.log").exists()
