import datetime as dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import succession as sc  # noqa: E402


def test_parse_date_forms():
    want = dt.date(2026, 6, 29)
    for s in ("2026-06-29", "2026.6.29", "26.6.29", "20260629", "2026년 6월 29일", "2026. 6. 29."):
        assert sc.parse_date(s) == want
    assert sc.parse_date("") is None


def test_money():
    assert sc.parse_money("18,175,000원") == 18175000
    assert sc.fmt_money("18175000") == "18,175,000"
    assert sc.parse_money("") is None
    assert sc.parse_money(18175000.0) == 18175000          # 엑셀 숫자(소수점 .0을 자릿수로 읽으면 안 됨)
    assert sc.fmt_money(18175000.0) == "18,175,000"
    assert sc.parse_money("18175000.0") == 18175000


def test_check_needs_names_and_valid_values():
    errs = sc.check({})
    assert any("양도자" in e for e in errs) and any("양수자" in e for e in errs)
    ok = {"양도자": "가", "양수자": "나", "승계일": "2026-12-01", "승계사유": "사망", "양수자주민": "700101-1"}
    assert sc.check(ok) == []
    assert sc.check({**ok, "승계일": "언젠가"})
    assert sc.check({**ok, "승계사유": "매매"})


def test_target_sheet_and_name():
    assert sc.target_sheet("사망") == "승인원(상속)"
    assert sc.target_sheet("이혼") == "승인원(결혼,이혼)"
    assert sc.default_name({"동": "209", "호": "1605", "양수자": "홍/길동"}) == "권리의무승계_209-1605_홍길동.xlsm"


def test_input_cells_cover_every_yellow_cell():
    cells = set(sc._input_cells())
    assert ("입력시트", "D2") in cells and ("입력시트", "K47") in cells and ("입력시트", "H30") in cells
    assert ("입력시트", "C30") not in cells          # 30행 성명은 양수자 수식
    assert ("협의분할(행불 등)", "K12") in cells and ("확약서(공탁)", "K7") in cells


def test_bundled_template_exists():
    assert os.path.isfile(sc.bundled_template())
