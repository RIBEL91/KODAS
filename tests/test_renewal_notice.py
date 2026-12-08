"""붙임2 국민임대 갱신계약 사전 서류제출 안내문: 사용자의 '머지전용(최종).hwp' 그대로, 날짜·월만 바꾼다."""
import datetime as dt
import os
import sys
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import hwp_fill  # noqa: E402
import hwpx_fill  # noqa: E402
import olefile  # noqa: E402
import pytest  # noqa: E402
import renewal_notice as rn  # noqa: E402

ASSET = os.path.join(os.path.dirname(__file__), "data", "붙임2 국민임대 갱신계약 사전 서류제출 안내문.hwp")   # 광주양림2 '머지전용(최종).hwp' 


def _run(tmp_path, dates):
    t0 = hwp_fill.texts(ASSET)
    edit, found = rn.editor(t0, dates)
    out = str(tmp_path / "붙임.hwp")
    hwp_fill.replace(ASSET, out, edit)
    return t0, hwp_fill.texts(out), found, out


def test_template_plan():
    """양식(5월 갱신, '26.11.2. 시행) → 기준 갱신월 2027년 5월. 갱신월이 안 적힌 양식은 절차표 마지막 칸."""
    assert rn.plan(hwp_fill.texts(ASSET)) == 2027 * 12 + 4
    assert rn.plan(["'25.5.2～5.30", "'25. 7월 말", "'25.\x008월 초", "'25.\x0010월말"]) == 2025 * 12 + 9


def test_june_renewal(tmp_path):
    t0, t1, found, out = _run(tmp_path, {"갱신월": dt.date(2027, 6, 1), "안내문시행일": dt.date(2026, 12, 2),
                                         "제출기한": dt.date(2026, 12, 18)})
    assert all(n for k, n in found.items() if k not in ("제출기한", "못 바꾼 글")) and rn.warning(found) == ""
    assert len(t0) == len(t1)
    text = "\n".join(t1)
    assert "(6월 갱신)" in text and "신청서 (6월)" in text
    assert text.count("'26.12.2.(수요일) ∼ 12.18.(금요일)") == 2
    assert "'26.12.2～12.18" in text
    assert "'27.\x003월 말" in text and "'27.\x004월 중" in text and "'27.\x006월말" in text
    assert "시행일('26.12.2.)" in text
    changed = [(a, b) for a, b in zip(t0, t1) if a != b]
    assert len(changed) == 9                  # 바뀐 문단은 날짜·월 칸뿐
    with olefile.OleFileIO(out) as ole:       # 다른 스트림(그림 등)은 그대로
        with olefile.OleFileIO(ASSET) as src:
            for name in ("DocInfo", "BinData/BIN0006.png", "BodyText/Section1"):
                assert ole.openstream(name).read() == src.openstream(name).read()


def test_year_crossing(tmp_path):
    _, t1, found, _ = _run(tmp_path, {"갱신월": dt.date(2027, 7, 1), "안내문시행일": dt.date(2027, 1, 4),
                                      "제출기한": dt.date(2027, 1, 20)})
    text = "\n".join(t1)
    assert "'27.1.4.(월요일) ∼ 1.20.(수요일)" in text
    assert "'27.\x004월 말" in text and "'27.\x007월말" in text
    assert "2027년     월     일" in text and "2026년     월     일" not in text


DATES = {"갱신월": dt.date(2027, 6, 1), "안내문시행일": dt.date(2026, 12, 4), "제출기한": dt.date(2026, 12, 21)}


def _edit(*texts, **dates):
    edit, found = rn.editor(list(texts), {**DATES, **dates})
    out = []
    for t in texts:
        for a, b, new in sorted(edit(t), reverse=True):
            t = t[:a] + new + t[b:]
        out.append(t)
    return (out[0] if len(out) == 1 else out), found


@pytest.mark.parametrize("old, new", [
    ("□ 신청기간(온라인 접수 시) : '25.5.2.(금요일) ∼ 5.30.(금요일) 09:00 ∼16:00",
     "□ 신청기간(온라인 접수 시) : '26.12.4.(금요일) ∼ 12.21.(월요일) 09:00 ∼16:00"),
    ("신청기간 : '26.11.2.(월요일) ∼ 10.16.(금요일)", "신청기간 : '26.12.4.(금요일) ∼ 12.21.(월요일)"),   # 양식이 틀려 있어도
    ("'25. 5. 2～5. 30", "'26. 12. 4～12. 21"),
    ("’26.11.02 ~ ’26.11.16", "’26.12.04 ~ ’26.12.21"),
    ("접수기간: 2026년 11월 2일(월)부터 2026년 11월 16일(월)까지", "접수기간: 2026년 12월 4일(금)부터 2026년 12월 21일(월)까지"),
    ("서류제출 : 2026.11.2.(월) 09:00 ~ 2026.11.16.(월) 18:00", "서류제출 : 2026.12.4.(금) 09:00 ~ 2026.12.21.(월) 18:00"),
    ("접수기간 : 11월 2일 ~ 11월 16일", "접수기간 : 12월 4일 ~ 12월 21일"),
    ("제출기한 : 2026. 11. 16.(월)", "제출기한 : 2026. 12. 21.(월)"),
    ("구비서류를 11월 16일(월)까지 제출하여 주시기 바랍니다.", "구비서류를 12월 21일(월)까지 제출하여 주시기 바랍니다."),
    ("안내문 시행일('25. 5. 2.) 이후 발급받은 것", "안내문 시행일('26. 12. 4.) 이후 발급받은 것"),
    ("2027년 5월 국민임대 갱신계약 안내", "2027년 6월 국민임대 갱신계약 안내"),
    ("임대차 갱신계약 신청서 ( 5월 )", "임대차 갱신계약 신청서 ( 6월 )"),
])
def test_other_complex_styles(old, new):
    """단지마다 다르게 쓴 날짜도 찾아 숫자·요일만 바꾼다."""
    got, found = _edit(old)
    assert got == new and rn.warning(found) == ""


@pytest.mark.parametrize("text", [
    "규칙(시행 ’18.12.11)」 개정으로 신청하신 입주자모집 공고의 일자에 따라", "[별지 제5호서식] <개정 2025. 10. 31.>",
    "가. 2024년 1월 1일부터 2025년 12월 31일까지 취득(생애 최초)한 주택", "’23.3.28 이후 출산한 미성년자녀",
    "종전 임대료에서 4.5% 증액", "계약기간 : 2025.6.1. ~ 2027.5.31.", "6,12월에 시행하는 소방시설 점검", "운영시간 10:00 ~ 16:00"])
def test_other_dates_untouched(text):
    got, found = _edit(text)
    assert got == text and not found["못 바꾼 글"]


def test_period_into_next_year():
    got, _ = _edit("신청기간 '26.11.2.(월요일) ∼ 11.16.(금요일)", "'26.11.2～11.16",
                   안내문시행일=dt.date(2026, 12, 21), 제출기한=dt.date(2027, 1, 5))
    assert got == ["신청기간 '26.12.21.(월요일) ∼ '27.1.5.(화요일)", "'26.12.21～'27.1.5"]


def test_warning():
    _, found = _edit("갱신계약에 필요한 서식입니다")
    assert "바꿀 날짜가 없습니다" in rn.warning(found)
    _, found = _edit("신청기간 : 26/11월 둘째 주", "안내문 시행일('26.11.2.)")
    assert "신청기간" in rn.warning(found) and "그대로" in rn.warning(found)


def test_needs_dates():
    with pytest.raises(ValueError):
        rn.values({"갱신월": dt.date(2027, 1, 1)})


def test_make(tmp_path, monkeypatch):
    monkeypatch.setattr(rn, "template_path", lambda name=rn.NAME: ASSET)
    out, found = rn.make({"갱신월": dt.date(2027, 6, 1), "안내문시행일": dt.date(2026, 12, 2),
                            "제출기한": dt.date(2026, 12, 18)}, str(tmp_path))
    assert os.path.basename(out) == "붙임1 국민임대 갱신계약 사전 서류제출 안내문.hwp" and rn.warning(found) == ""


def test_small_section(tmp_path):
    """4096바이트가 안 되는 구역(미니 스트림)에 있는 글자도 바꾼다."""
    with olefile.OleFileIO(ASSET) as ole:
        small = [n for n in hwp_fill._sections(ole) if ole.get_size(n) < ole.minisectorcutoff]
    if not small:
        pytest.skip("작은 구역이 없는 파일")
    t0, out = hwp_fill.texts(ASSET), str(tmp_path / "o.hwp")
    hwp_fill.replace(ASSET, out, lambda t: [(0, 0, "가")] if t.strip("\0 \r\n") and "\0" not in t else [])
    assert len(hwp_fill.texts(out)) == len(t0)


def test_make_needs_file(tmp_path, monkeypatch):
    monkeypatch.setattr(rn, "template_path", lambda name=rn.NAME: str(tmp_path / "없음.hwp"))
    with pytest.raises(ValueError):
        rn.make({"갱신월": dt.date(2027, 6, 1), "제출기한": dt.date(2026, 12, 18)}, str(tmp_path))


def test_install(tmp_path, monkeypatch):
    monkeypatch.setattr(rn.paths, "sub_dir", lambda _n: str(tmp_path))
    name = "붙임1 영구임대 갱신계약 사전 서류제출 안내문"
    assert not rn.has_template(name)
    saved = rn.install(ASSET, name)
    assert rn.has_template(name) and os.path.basename(saved) == name + ".hwp"
    bad = tmp_path / "x.hwp"
    bad.write_bytes(b"not ole")
    with pytest.raises(ValueError):
        rn.install(str(bad), name)


def test_old_name_kept(tmp_path, monkeypatch):
    """예전 이름(붙임2 …)으로 넣어 둔 단지 파일은 붙임1로 이어 쓴다. 고친 서식의 머리말이 붙임2여도 같다."""
    monkeypatch.setattr(rn.paths, "sub_dir", lambda _n: str(tmp_path))
    (tmp_path / "붙임2 국민임대 안내문.hwp").write_bytes(b"x")
    assert rn.has_template("붙임2 국민임대 안내문") and rn.has_template("붙임1 국민임대 안내문")
    assert [p.name for p in tmp_path.iterdir()] == ["붙임1 국민임대 안내문.hwp"]


def test_notice_name():
    assert rn.notice_name("붙임2 영구임대 갱신계약 사전 서류제출 안내문") == "붙임 영구임대 갱신계약 사전 서류제출 안내문"


def _hwpx(path, body):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/hwp+zip")
        z.writestr("Contents/section0.xml", f"<hs:sec><hp:t>{body}</hp:t></hs:sec>")


def test_hwpx_fill(tmp_path):
    src, out = tmp_path / "양식.hwpx", tmp_path / "out" / "붙임.hwpx"
    _hwpx(src, "신청기간 : {신청기간} &amp; 끝")
    assert hwpx_fill.fill(str(src), str(out), {"신청기간": "x"}) == []
    with zipfile.ZipFile(out) as z:
        assert z.namelist()[0] == "mimetype"


def test_copy_for_notice(tmp_path):
    src = tmp_path / (rn.NAME + rn.EXT)
    src.write_bytes(b"x")
    out = rn.copy_for_notice(str(src))
    assert os.path.basename(out) == "붙임 국민임대 갱신계약 사전 서류제출 안내문.hwp" and src.exists()
