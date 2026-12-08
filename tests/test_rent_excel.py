"""WISE 임대조건관리 엑셀(면적 자동으로 작성하기) 읽기."""
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import pytest  # noqa: E402
import rent_excel  # noqa: E402

H6 = ["순번", "형별", "세대수", "공급면적(㎡)", None, None, "기타면적(㎡)", None, None, "계약면적(㎡)",
      "임대조건산정\n년도 차수", "임대시작일범위", None, "임대조건\n생성구분", "신분", "임대보증금", "임대료"]
H7 = [None, None, None, "전용", "주거공용", "계", "기타공용", "지하주차장", "계", None, None, "첫날", "마지막날"]


def _row(no, area, units, excl, start, dep, rent):
    return [no, area, units, excl, "1", "2", "3", "4", "5", area, "년 차", start, dt.datetime(2028, 7, 31),
            "인상생성", "일반", dep, rent]


def _sheet():
    new, old = dt.datetime(2026, 8, 1), dt.datetime(2024, 8, 1)
    return [["임대조건"],
            ["단지 : 광주양림2(C00060)", None, "임대조건유형 : 국민임대", None, "임대기간 : 2024-12-01 ~ 2028-12-01"],
            ["금액단위 : 원"], [], [], H6, H7,
            _row(1, "100.1438", 82, "59.7600", new, 48525000, 264020),
            _row(2, "61.4502", 96, "36.6700", new, 19980000, 117000),
            _row(3, "100.1438", 82, "59.7600", old, 46215000, 251450),
            _row(4, "61.4502", 96, "36.6700", old, 19029000, 111430)]


def test_header_columns():
    last, col = rent_excel.find_header(_sheet())
    assert last == 6
    assert col["type"] == 1 and col["units"] == 2 and col["excl"] == 3 and col["start"] == 11
    assert col["dep"] == 15 and col["rent"] == 16


def test_parse_latest_start_and_exclusive_area():
    r = rent_excel.parse(_sheet(), dt.date(2026, 12, 2))
    assert r.start == "2026-08-01"
    assert r.complex_name == "광주양림2(C00060)" and r.rent_type == "국민임대"
    assert r.types == [("36.67", 96, "19,980,000", "117,000", "61.45"),
                       ("59.76", 82, "48,525,000", "264,020", "100.14")]


def test_parse_before_new_conditions_uses_old_rows():
    r = rent_excel.parse(_sheet(), dt.date(2025, 1, 1))
    assert r.start == "2024-08-01"
    assert r.types[0][2] == "19,029,000"


def test_not_rent_excel():
    with pytest.raises(ValueError):
        rent_excel.parse([["이름", "주소"], ["가", "나"]])
