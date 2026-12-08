import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import doc_template as dtpl  # noqa: E402
import renewal_targets as rt  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")


def _sheet():
    return [["갱신계약대상자"], ["         총2"], [], [],
            ["순번", "진행상태", "계약정보", None, None, None, None],
            [None, None, "계약번호", "단지", "동", "호", "계약자성명", "주민등록번호"],
            [1.0, "미생성", "66190000903", "광주양림2", "201", "205", "가가가", "900411-2****"],
            [2.0, "미생성", "66210000628", "광주양림2", 201.0, 703.0, "나나나", "741007-2****"],
            [None, None, None, None, None, None, None, None]]


def test_resident_receivers_without_names():
    rows = _sheet()
    assert rt.is_target_list(rows)
    people = rt.parse(rows)
    assert [p.receiver() for p in people] == ["광주양림2 201동 205호 입주자 귀하", "광주양림2 201동 703호 입주자 귀하"]


def test_other_sheet_is_not_target_list():
    assert not rt.is_target_list([["갱신계약완료처리"], ["순번", "동", "호", "계약자성명"]])


def test_template06_has_converter(tmp_path):
    t = dtpl.load(os.path.join(ROOT, "서식", "06_갱신계약 사전서류 제출 안내(국민임대).txt"))
    assert t.receiver_convert == "갱신대상생성"
    assert dtpl.parse(dtpl.dump(t), t.path).receiver_convert == "갱신대상생성"
    out = rt.write_upload(rt.parse(_sheet()), str(tmp_path))
    import roster
    assert roster.upload_names(out) == ["광주양림2 201동 205호 입주자 귀하", "광주양림2 201동 703호 입주자 귀하"]


def test_renewal_month_is_month_before_new_start():
    import datetime as dt
    rows = [["갱신계약대상자"], [], [], [],
            ["순번", "계약정보", None, None, None, "갱신전", None, "갱신계약 후 임대조건", None],
            [None, "단지", "동", "호", "계약자성명", "임대시작일", "임대종료일", "임대시작일", "임대종료일"],
            [1, "광주양림2", "201", "205", "가", dt.datetime(2025, 7, 1), "2027-06-30", dt.datetime(2027, 7, 1), "x"],
            [2, "광주양림2", "201", "703", "나", "2025-07-01", "2027-06-30", "2027-07-01 00:00:00", "x"],
            [3, "광주양림2", "202", "101", "다", "2025-01-01", "2026-12-31", "2027-01-01", "x"]]
    assert rt.renewal_month(rows) == dt.date(2027, 6, 1)        # 가장 많은 임대시작일 2027-07-01의 전달
    rows[6][7] = rows[7][7] = "2027-01-01"
    assert rt.renewal_month(rows) == dt.date(2026, 12, 1)       # 1월 시작이면 지난해 12월


def test_template05_has_converter_too():
    t = dtpl.load(os.path.join(ROOT, "서식", "05_갱신계약 사전서류 제출 안내(영구임대).txt"))
    assert t.receiver_convert == "갱신대상생성" and t.first


def test_attachment_name():
    import datetime as dt
    assert rt.attachment_name(dt.date(2027, 6, 1)) == "붙임2. 2027년 6월 갱신계약 대상자(981101).xlsx"


def _qualified_rows():
    """WISE 자격자 확정처리 엑셀 모양(1줄 제목, 4·5줄 칸 제목, 6줄부터 세대). BS = 갱신 후 임대시작."""
    import datetime as _dt
    w = 72
    r1 = ["자격자확정처리"] + [None] * (w - 1)
    r4 = [None] * w
    r5 = [None] * w
    r4[0], r4[3] = "순번", "계약정보"
    r5[4], r5[5], r5[6], r5[8], r5[9] = "단지", "동", "호", "계약자성명", "주민등록번호"
    r4[63], r5[64] = "갱신계약전임대조건", "임대시작"
    r4[69], r5[70] = "갱신계약후임대조건", "임대시작"
    rows = [r1, [None] * w, [None] * w, r4, r5]
    for i, (dong, ho, name) in enumerate([("201", "1704", "김종열"), ("202", "203", "최연상"), ("202", "805", "신금례")]):
        r = [None] * w
        r[0], r[4], r[5], r[6], r[8], r[9] = i + 1, "광주양림2", dong, ho, name, "430712-1******"
        r[64], r[70] = _dt.datetime(2025, 2, 1), _dt.datetime(2027, 2, 1)
        rows.append(r)
    return rows


def test_qualified_list():
    import datetime as _dt
    rows = _qualified_rows()
    assert rt.is_qualified_list(rows) and not rt.is_target_list(rows)
    people = rt.parse(rows, with_name=True)
    assert [p.receiver() for p in people][0] == "광주양림2 201동 1704호 김종열 귀하"
    assert len(people) == 3
    assert rt.renewal_month(rows) == _dt.date(2027, 1, 1)     # BS 2027-02-01의 전달


def test_household_counts():
    """WISE 자격검색 요청관리(주택소유정기): 관계 칸으로 세대주(본인)·배우자·세대원을 센다."""
    import datetime as _dt
    head1 = ["순번", "입주자격검증기준", "요청일", "계약자정보"] + [None] * 8
    head2 = [None, None, None, "계약자성명", "계약자주민등록번호", "성명", "주민등록번호", "계약자신분", None,
             "관계", "계약자여부", "세대주와의관계"]
    rel = [("본인", "Y"), ("배우자", "N"), ("본인", "Y"), ("자", "N"), ("모", "N"), ("본인", "Y")]
    rows = [head1, head2] + [[i, None, _dt.datetime(2026, 12, 2), "x", "x", "x", "x", "국민임대", "일반", r, y, r]
                             for i, (r, y) in enumerate(rel, 1)]
    c = rt.household_counts(rows)
    assert (c["세대주"], c["배우자"], c["세대원"]) == (3, 1, 2)
    assert c["요청일"] == _dt.date(2026, 12, 2)
    assert rt.household_counts([["가", "나"], [1, 2]]) is None
