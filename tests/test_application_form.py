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
    assert v["변경_이율"] == "3.5" and v["기존감액"] == "6,000,000" and v["합계"] == "9,000,000"
    assert v["계약자"] == "홍 길 동" and v["계약기간"] == "2026년 10월 1일부터  2028년 9월 30일까지"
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



def _line(text, left, y, h=12):
    import wise_ocr
    w = wise_ocr.Word(text, left + 20, y, left, y - h // 2, left + 8 * len(text), y + h // 2)
    return wise_ocr.Line(text, [w])


def test_draft_from_captures(monkeypatch):
    """고객상담관리·전환보증금계산기 캡처(가짜 OCR 줄) → 수정가계약서 칸. 여러 장 중 다수결."""
    consult = [_line("가나다 / 만60세 /", 265, 214), _line("600101-1234567", 596, 214),
               _line("12345 가나시 다라로 1 (마바아파트) 101동 202호", 147, 239),
               _line("010-1111-2222", 203, 298), _line("계약면적", 823, 217), _line("87.0226", 959, 216),
               _line("전용/공용면적", 1114, 217), _line("51.93 /", 1213, 218), _line("20.42", 1264, 217),
               _line("기본임대보증", 854, 423),
               _line("37,105,000", 990, 424), _line("기본임대료", 1091, 423), _line("209,750", 1239, 424)]
    wrong = [_line("가나다 / 만60세 /", 265, 214), _line("12345 가나시 다라로 1 101동 202호", 147, 239),
             _line("계약면적", 823, 217), _line("81.0226", 959, 216)]
    calc = [_line("현재 보증금", 54, 176), _line("37,105,000", 219, 176), _line("현재 임대료", 54, 203),
            _line("209,750", 235, 203), _line("예상 보증금", 55, 417), _line("62,105,000", 219, 417),
            _line("예상 임대료", 55, 444), _line("84,750", 235, 444)]
    v, notes = af.draft_from_captures([consult, consult, wrong], [calc], D(2026, 12, 10))
    assert v["임차인"] == "가나다" and v["주민번호"] == "600101-1234567" and v["전화"] == "010-1111-2222"
    assert v["주소표시"].endswith("101동 202호") and v["면적합계"] == "87.0226"
    assert (v["전용"], v["주거공용"], v["기타공용"]) == ("51.93", "20.42", "14.6726")
    assert v["당초_계"] == "37,105,000" and v["당초_월"] == "209,750"
    assert v["변경_계"] == "62,105,000" and v["변경_증액"] == "25,000,000" and v["변경_증감"] == "-125,000"
    assert all(v[k] == "" for k in af.PERIOD_KEYS) and v["납부기한"] == ""      # 계약이력이 안 보이면 비움
    assert any("방의 수" in n for n in notes)


def test_draft_period_and_refund():
    """계약이력 맨 아래 줄 계약기간(끝날이 오늘 이후일 때만) + 계산기 [환불] 탭의 'N 백만원'."""
    head = [_line("계약이력", 16, 380), _line("입주지정기간 2014-11-11 ~ 2014-12-11", 815, 275)]
    rows = [_line("2023-01-01 ~ 2024-12-31", 317, 453), _line("2025-01-01 ~ 2026-12-31", 317, 480)]
    bottom = head + rows + [_line("2027-0 1-01 ~ 2028-1 2-31", 317, 507)]
    calc = [_line("현재 보증금", 54, 176), _line("33,544,000", 219, 176), _line("현재 임대료", 54, 203),
            _line("138,090", 235, 203), _line("추가 납부액", 54, 330), _line("2 백만원", 230, 330)]
    consult_base = [_line("기본임대보증", 854, 423), _line("28,544,000", 990, 424),
                    _line("기본임대료", 1091, 423), _line("163,090", 1239, 424)]
    v, notes = af.draft_from_captures([bottom + consult_base], [calc], D(2026, 12, 10), refund=True)
    assert (v["당초_시작"], v["당초_끝"]) == ("2027.01.01", "2028.12.31")
    assert v["변경_시작"] == v["변경_끝"] == v["납부기한"] == ""          # 작성자가 직접 씀
    assert (v["변경_계"], v["변경_증액"], v["변경_월"]) == ("31,544,000", "3,000,000", "148,090")
    v, _ = af.draft_from_captures([head + rows[:1] + consult_base], [calc], D(2026, 12, 10))  # 맨 밑 아님
    assert v["당초_시작"] == "" and (v["변경_계"], v["변경_월"]) == ("35,544,000", "128,090")


def test_draft_template_fills(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "bundle_dir", lambda: os.path.join(os.path.dirname(__file__), ".."))
    vals = {k: "1" for k, _ in af.fields(af.DRAFT)}
    vals["주소표시"] = "가나시 101동 202호"
    out = af.make(af.DRAFT, vals, str(tmp_path))
    assert out.endswith("임대차 수정가계약서 101-202.hwp") and "{{" not in "\n".join(hwp_fill.texts(out))


def test_return_last_row_only_and_two_year_period():
    """맨 아래 줄에서 환불한 금액만 반영, 계약기간은 마지막 날까지 2년(사용자 예시)."""
    c = contract([af.Row(D(2025, 2, 1), D(2026, 3, 23), 46830000, 28830000, 0, 18000000, 164710, -90000, 74710),
                  af.Row(D(2026, 3, 24), D(2026, 11, 26), 36830000, 28830000, 0, 8000000, 164710, -40000, 124710),
                  af.Row(D(2026, 11, 27), D(2027, 1, 31), 28830000, 28830000, 0, 0, 164710, 0, 164710)])
    assert af.guess_form(c) == af.RETURN
    v = af.values(c, af.RETURN)
    assert v["계약기간"] == "2025년 2월 1일부터  2027년 1월 31일까지"
    assert (v["당초_보증금"], v["당초_증액"], v["당초_이율"], v["당초_월"]) == ("28,830,000", "8,000,000", "6", "124,710")
    assert (v["변경_보증금"], v["변경_증액"], v["변경_월"], v["신청액"]) == ("28,830,000", "-", "164,710", "8,000,000")


def test_draft_recalc_total():
    """증액보증금 납부액을 5백 → 7백으로 고치면 계도 바뀐다(납부기한은 작성자가 직접 씀)."""
    v = {"변경_기본": "28,830,000", "변경_증액": "7,000,000", "변경_감액": "0", "변경_기본월": "164,710",
         "변경_증감": "-35,000", "변경_끝": "2027.1.31"}
    r = af.draft_recalc(v)
    assert r["변경_계"] == "35,830,000" and r["변경_월"] == "129,710" and "납부기한" not in r


def test_draft_change_pay_refund():
    """현재 33,544,000/138,090(기본 28,544,000/163,090, 전환 5백) + 추가 납부·환불."""
    v = {"당초_기본": "28,544,000", "당초_증액": "5,000,000", "당초_감액": "0", "당초_기본월": "163,090",
         "당초_증감": "-25,000"}
    r = af.draft_change(v, pay=4_000_000)
    assert (r["변경_계"], r["변경_증액"], r["변경_월"]) == ("37,544,000", "9,000,000", "118,090")
    r = af.draft_change(v, refund=5_000_000)                  # 기본 조건으로 원복
    assert (r["변경_계"], r["변경_증액"], r["변경_월"]) == ("28,544,000", "0", "163,090")
    r = af.draft_change(v, refund=6_000_000)                  # 넘는 1백은 감액이율 3.5%
    assert (r["변경_계"], r["변경_감액"], r["변경_월"]) == ("27,544,000", "-1,000,000", "166,000")
    r = af.draft_change(v)                                    # 0이면 현재 그대로
    assert (r["변경_계"], r["변경_월"]) == ("33,544,000", "138,090")


def test_make_when_open_file_locked(tmp_path, monkeypatch):
    """같은 이름 파일이 열려 있어 지울 수 없으면 '(2)' 이름으로 만든다(WinError 32)."""
    monkeypatch.setattr(paths, "bundle_dir", lambda: os.path.join(os.path.dirname(__file__), ".."))
    vals = {k: "1" for k, _ in af.fields(af.DRAFT)}
    vals["주소표시"] = "가나시 101동 202호"
    first = af.make(af.DRAFT, vals, str(tmp_path))
    with open(first, "rb"):                 # 윈도에서는 열려 있는 파일을 지울 수 없다
        real_remove = os.remove

        def locked(p):
            if os.path.abspath(p) == os.path.abspath(first):
                raise PermissionError(32, "사용 중")
            real_remove(p)
        monkeypatch.setattr(os, "remove", locked)
        second = af.make(af.DRAFT, vals, str(tmp_path))
    assert second.endswith("101-202 (2).hwp") and os.path.isfile(second)
