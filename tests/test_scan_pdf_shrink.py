import io
import os
import time

import pymupdf
from PIL import Image

import scan_lock
import scan_resident


def _scan_pdf(path, pages=2):
    """300dpi 컬러 스캔 같은 PDF(쪽마다 큰 JPEG)."""
    im = Image.effect_noise((2480, 3508), 40).convert("RGB")
    doc = pymupdf.open()
    for _ in range(pages):
        b = io.BytesIO()
        im.save(b, "JPEG", quality=95)
        pg = doc.new_page(width=595, height=842)
        pg.insert_image(pg.rect, stream=b.getvalue())
    doc.save(path)


def test_shrink_pdf_under_limit(tmp_path):
    p = str(tmp_path / "s.pdf")
    _scan_pdf(p)
    old = os.path.getsize(p)
    r = scan_lock.shrink_pdf(p, old // 3)
    assert r and r[0] == old and r[1] < old * 0.6 and os.path.getsize(p) == r[1]
    with pymupdf.open(p) as d:
        assert d.page_count == 2
    assert scan_lock.shrink_pdf(p, os.path.getsize(p) + 1) is None      # 이미 작으면 그대로


def test_watcher_shrinks_then_locks(tmp_path):
    p = str(tmp_path / "w.pdf")
    _scan_pdf(p, 1)
    old = os.path.getsize(p)
    logs = []
    w = scan_lock.ScanWatcher(str(tmp_path), "1234", time.time() - 60, log=logs.append, pdf_bytes=old // 3)
    w.scan_once()
    assert w.scan_once() == [p]
    assert scan_lock.is_encrypted(p) and os.path.getsize(p) < old
    assert any("용량을 줄였습니다" in m for m in logs) and any("암호" in m for m in logs)


def test_pdf_shrink_only_without_password(tmp_path):
    p = str(tmp_path / "x.pdf")
    _scan_pdf(p, 1)
    old = os.path.getsize(p)
    w = scan_lock.ScanWatcher(str(tmp_path), "", time.time() - 60, pdf_bytes=old // 3)
    w.scan_once()
    w.scan_once()
    assert not scan_lock.is_encrypted(p) and os.path.getsize(p) < old


def test_cfg_pdf_kb():
    assert scan_resident.cfg_pdf_kb({"pdf_shrink_on": True, "pdf_shrink_kb": 800}) == 800
    assert scan_resident.cfg_pdf_kb({"pdf_shrink_on": False, "pdf_shrink_kb": 800}) == 0


def test_limit_counts_password_and_pixel_pages(tmp_path):
    """스캐너가 쪽 크기를 픽셀=pt로 적은 PDF(dpi로 재면 72)도 줄이고, 암호를 건 뒤의 크기로 맞춘다."""
    p = str(tmp_path / "big.pdf")
    im = Image.effect_noise((1240, 1754), 30).convert("RGB")
    doc = pymupdf.open()
    for _ in range(2):
        b = io.BytesIO()
        im.save(b, "JPEG", quality=90)
        pg = doc.new_page(width=1240, height=1754)
        pg.insert_image(pg.rect, stream=b.getvalue())
    doc.save(p)
    limit = os.path.getsize(p) // 3
    r = scan_lock.shrink_pdf(p, limit, "1234")
    assert r and r[1] <= limit and os.path.getsize(p) <= limit
    assert scan_lock.is_encrypted(p)


def test_no_duplicate_images_left(tmp_path):
    """줄인 뒤에도 쪽마다 이미지는 하나 — 예전엔 사본이 남아 100KB 설정에 241KB가 됐다."""
    p = str(tmp_path / "d.pdf")
    _scan_pdf(p, 3)
    limit = os.path.getsize(p) // 6
    r = scan_lock.shrink_pdf(p, limit, "1234")
    assert r and r[1] <= limit
    with pymupdf.open(p) as d:
        d.authenticate("1234")
        assert [len(pg.get_images()) for pg in d] == [1, 1, 1]
