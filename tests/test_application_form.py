"""신청서 작성(application_form): 수정계약서 값 → 신청서 칸, 양식 채우기. 개인정보 없는 가짜 값."""
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import application_form as af  # noqa: E402
import hwp_fill  # noqa: E402
import paths  # noqa: E402

D = dt.date


def contract(rows):
    return af.Contract(dong="101", ho="202", name="홍길동", signed=D(2026, 12, 10), rows=rows)


def test_reduce_second_time():
    """두 번째 감액: 당초 = 윗줄, 감액신청액 = 늘어난 감액, 전환이율 = 월임대료 증가×12÷감액."""
    c = contract([af.Row(D(2026, 10, 1), D(2026, 11, 10), 42525000, 48525000, -6000000, 0, 264020, 17500, 281520),
                  af.Row(D(2026, 11, 11), D(2028, 9, 30), 39525000, 48525000, -9000000, 0, 264020, 26250, 290270)])
    assert af.guess_form(c) == af.REDUCE
    v = af.values(c, af.REDUCE, "가나1", "가나1관리소")
    assert v["당초_보증금"] == "42,525,000" and v["당초_월"] == "281,520"
    assert v["신청액"] == "3,000,000" and v["변경_보증금"] == "39,525,000" and v["변경_월"] == "290,270"
    assert v["변경_이율"] == "3.5" and v["기존감액"] == "6,000,000" and v["합계"] == "3,000,000"
    assert v["계약자"] == "홍 길 동" and v["계약기간"].startswith("2026년 11월 11일부터")
    assert af.problems(c, af.REDUCE) == []


def test_reduce_first_time_uses_base():
    """수정 줄이 하나뿐이면 당초 = 기본 임대보증금·기본 월임대료(표준서식 예시와 같은 값)."""
    c = contract([af.Row(D(2026, 12, 2), D(2028, 7, 31), 3980000, 19980000, -16000000, 0, 117000, 46660, 163660)])
    v = af.values(c, af.REDUCE)
    assert (v["당초_보증금"], v["당초_증액"], v["당초_이율"], v["당초_월"]) == ("19,980,000", "-", "-", "117,000")
    assert (v["신청액"], v["변경_보증금"], v["변경_이율"], v["변경_월"]) == ("16,000,000", "3,980,000", "3.5", "163,660")


def test_return_increase():
    """증액보증금 반환: 표준서식 예시(25,000,000 반환, 전환이율 7)."""
    c = contract([af.Row(D(2026, 1, 1), D(2026, 8, 27), 71215000, 46215000, 0, 25000000, 251450, -145840, 105610),
                  af.Row(D(2026, 8, 28), D(2026, 8, 31), 46215000, 46215000, 0, 0, 251450, 0, 251450)])
    assert af.guess_form(c) == af.RETURN
    v = af.values(c, af.RETURN)
    assert (v["당초_보증금"], v["당초_증액"], v["당초_이율"], v["당초_월"]) == ("46,215,000", "25,000,000", "7", "105,610")
    assert (v["변경_보증금"], v["변경_증액"], v["변경_이율"], v["변경_월"]) == ("46,215,000", "-", "-", "251,450")
    assert v["신청액"] == "25,000,000"
    e = af.values(c, af.EASE)
    assert e["당초_이율"] == "-" and e["기본인상금"] == "-"


def test_make_fills_every_token(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "bundle_dir", lambda: os.path.join(os.path.dirname(__file__), ".."))
    c = contract([af.Row(D(2026, 12, 2), D(2028, 7, 31), 3980000, 19980000, -16000000, 0, 117000, 46660, 163660)])
    for form in af.FORMS:
        v = af.values(c, form, "가나1", "가나1관리소")
        out = af.make(form, v, str(tmp_path))
        text = "\n".join(hwp_fill.texts(out))
        assert "{{" not in text and "홍 길 동" in text and "가나1관리소장" in text
