import datetime as dt

import explain_result as er

HEAD = [
    ["순번", "요청세대", None, None, None, None, None, None, None, None, "소명결과", None, "주택", None, "소득",
     None, None, None, None, "총자산", None, None, "자동차", None, None],
    [None, "단지/지자체", "주소", "동", "호", "신분", "세대주명", "갱신계약정보", None, None, "소명\n접수번호", "검증결과",
     "소명\n대상", "주택\n소유여부", "소명\n대상", "가구\n원수", "소득\n구분", "기준금액", "소득금액", "소명\n대상",
     "기준가액", "총자산가액", "소명\n대상", "기준가액", "자동차가액"],
    [None, None, None, None, None, None, None, "최초계약일", "갱신계약시작일", "갱신계약종료일", None, "소명결과"]
    + [None] * 13,
]


def row(no, first, inc=(100, 50), tot=(100, 50), car=(100, 50), flags=("0", "0", "0", "0"), own="N", rec=""):
    r = [no, "단지", "주소", "1", "1", "일반", "가", first, None, None, rec, "적격", flags[0], own, flags[1], 1, "70%",
         inc[0], inc[1], flags[2], tot[0], tot[1], flags[3], car[0], car[1]]
    return [r, [None] * 11 + r[11:]]


def test_notes_and_counts():
    rows = HEAD + row(1, dt.datetime(2017, 2, 13)) \
        + row(2, dt.datetime(2011, 2, 8), inc=(3432027, 3753500), flags=("0", "1", "0", "0"), rec="1") \
        + row(3, dt.datetime(2020, 1, 1), tot=(100, 150), flags=("0", "0", "1", "0")) \
        + row(4, dt.datetime(2023, 12, 1), car=(100, 200), flags=("0", "0", "0", "1")) \
        + row(5, dt.datetime(2024, 1, 5), car=(100, 200), flags=("1", "0", "0", "1"), own="Y", rec="3")         + row(6, dt.datetime(2020, 1, 1), inc=(100, 160), flags=("0", "1", "0", "0"), rec="2")
    col = er.find_columns(rows)
    hs = er.households(rows, col)
    assert [h.start for h in hs] == [3, 5, 7, 9, 11, 13] and hs[-1].end == 14
    assert hs[0].notes == []
    assert hs[1].notes == ["소득 109% 초과"]                       # 150% 이하 초과는 적격
    assert hs[2].notes == ["총자산 최초1회 초과 퇴거유예"]          # 고르지 않은 부적격 → 유예
    assert hs[3].notes == ["자동차가액 초과 퇴거유예(법개정 이전 계약자)"]
    assert hs[4].notes == ["주택소유 퇴거안내", "자동차가액 초과 퇴거안내"]   # 유주택은 언제나 퇴거안내
    assert hs[5].notes == ["소득 160% 최초1회 초과 퇴거유예"]
    c = er.counts(hs)
    assert c["소명총계"] == 6 and c["소득소명"] == 2
    assert c["소득적격"] == 1 and c["소득유예"] == 1          # 109%는 적격, 160%는 유예
    assert c["총자산소명"] == 0 and c["자동차소명"] == 1      # 소명접수번호가 적힌 세대만 소명요청
    assert c["총자산유예"] == 1 and c["자동차유예"] == 1 and c["자동차퇴거"] == 1
    assert [h.no for h in er.unfit_list(hs)] == ["3", "6"]          # 유주택(5)은 고를 필요 없음
    hs[5].evict = True                                          # 화면에서 고름(2회차 초과) → 퇴거안내
    assert hs[5].notes == ["소득 또는 총자산 2회 초과 퇴거안내"]
    c = er.counts(hs)
    assert c["소득유예"] == 0 and c["소득퇴거"] == 1
    assert [h.no for h in er.evict_targets(hs)] == ["5", "6"]
    hs[2].evict = True
    assert hs[2].notes == ["소득 또는 총자산 2회 초과 퇴거안내"]
    assert c["주택소명"] == 1 and c["유주택"] == 1


def test_pct_and_wrong_file():
    assert er.pct_text(4897983, 4693016) == "104%"
    assert er.pct_text(1004, 1000) == "100.4%"
    try:
        er.find_columns([["a"], ["b"], ["c"]])
    except ValueError as ex:
        assert "소명결과 엑셀이 아닙니다" in str(ex)
    else:
        raise AssertionError


def test_template14_uses_counts():
    import doc_template as d
    import os
    here = os.path.dirname(__file__)
    t = d.load(os.path.join(here, "..", "서식", "14_갱신계약 입주자격심사 소명결과(영구임대).txt"))
    assert er.is_result_attach(t.attach_excel)
    txt = d.fill(t.body, {"기록:소득소명": "2", "기록:자동차퇴거": "1"}, {})
    assert "| 2 |" in txt and "{기록:" not in txt



def test_evict_targets_and_option_template():
    import os

    import doc_template as d
    rows = HEAD + row(1, dt.datetime(2017, 2, 13))         + row(2, dt.datetime(2011, 2, 8), inc=(100, 120))         + row(3, dt.datetime(2011, 2, 8), inc=(6161541, 9250000), tot=(100, 150))         + row(4, dt.datetime(2020, 1, 1), own="Y", car=(100, 200))         + row(5, dt.datetime(2024, 2, 1), car=(45420000, 50000000))
    hs = er.households(rows, er.find_columns(rows))
    for h in hs:
        h.evict = True                                      # 부적격 세대를 모두 고름
    t = er.evict_targets(hs)
    assert [str(h.no) for h in t] == ["3", "4", "5"]
    assert [h.evict_kind for h in t] == ["소득총자산", "주택", "자동차"]     # 한 세대 한 장(주택 > 소득·총자산 > 자동차)
    assert t[0].over_text() == "소득금액 9,250,000원(기준금액 6,161,541원의 150.1%)과 총자산가액 150원(기준가액 100원)"
    assert t[2].over_text() == "자동차가액 50,000,000원(기준가액 45,420,000원)"
    assert t[0].dong == "1" and t[0].complex == "단지"
    assert er.evict_targets(hs[:2]) == []                    # 120%는 해지 대상 아님 → 1안만
    hs[2].evict = False
    assert [str(h.no) for h in er.evict_targets(hs)] == ["4", "5"]   # 고르지 않으면 유예(안내문 없음)
    here = os.path.join(os.path.dirname(__file__), "..", "서식")
    t14 = d.load(os.path.join(here, "14_갱신계약 입주자격심사 소명결과(영구임대).txt"))
    assert [n.split("_")[0] for n in t14.options] == ["8", "9", "10"] and t14.option_button
    for n in t14.options:
        opt = d.load(os.path.join(here, "선택안", n + ".txt"))
        assert list(dict(opt.date_fields())) == ["만료일"]           # 계약기간 ○○까지 해지 통보·자진명도(날짜 하나)
        txt = d.fill(opt.body, {"기록:초과내용": "자동차가액 1원(기준가액 0원)", "임대유형": "영구임대"},
                     {"만료일": dt.date(2027, 3, 31), "명도기한": dt.date(2027, 4, 30)})
        assert "{기록:" not in txt and "계약기간 2027년 3월 31일까지 임대차 계약 해지를 통보하오니 주택을 자진명도" in d.to_preview_text(txt) and "제7조 제3항과 제10조" in txt


def test_eviction_deadline_rule():
    import gui
    f = {"갱신월": "월", "만료일": "일자", "명도기한": "일자"}
    dates = {"갱신월": dt.date(2026, 7, 1)}
    assert gui.auto_date_rule("만료일", f)(dates, None) == dt.date(2026, 7, 31)
    assert gui.auto_date_rule("명도기한", f)(dates, None) == dt.date(2026, 7, 31)   # 만료일과 같은 날


def test_renewal_month_from_start_date():
    rows = HEAD + row(1, dt.datetime(2017, 2, 13)) + row(2, dt.datetime(2019, 2, 7))
    for r in (3, 5):
        rows[r][8] = dt.datetime(2027, 2, 1)             # 갱신계약시작일
    hs = er.households(rows, er.find_columns(rows))
    assert er.expiry_and_month(hs) == (dt.date(2027, 1, 31), dt.date(2027, 1, 1))   # 1월 31일 만료 → 1월 갱신
    assert er.expiry_and_month(er.households(HEAD + row(1, None), er.find_columns(HEAD))) == (None, None)
