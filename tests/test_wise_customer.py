import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import wise_customer as wc  # noqa: E402


def test_pick_area_by_contract_area_or_exclusive():
    areas = [(51.93, 51.93, 20.4236, 14.669, 87.0226), (61.4502, 36.67, 14.4219, 10.3583, 61.4502)]
    assert wc.pick_area(areas, "87.0226", "51.93") == "51.93"
    assert wc.pick_area(areas, "61.4502", "36.67") == "61.4502"
    assert wc.pick_area(areas, "", "36.67") == "61.4502"
    assert wc.pick_area(areas, "99.9", "88.8") == ""


def test_to_input_takes_last_signed_contract_and_own_phone():
    info = {"이름": "홍길동", "주민": "590101-1234567", "관계1": "배우자", "전화1": "010-1111-2222",
            "관계2": "본인", "전화2": "010-3333-4444", "보증금": "37,105,000", "최초계약일": "2007-10-24",
            "이력": [{"체결일": "2022-07-13", "시작": "2022-08-01", "종료": "2024-07-31"},
                   {"체결일": "2024-07-31", "시작": "2024-08-01", "종료": "2026-07-31"},
                   {"체결일": "", "시작": "2026-08-01", "종료": "2028-07-31"}]}
    d = wc.to_input(info, "203", "903")
    assert d["최종계약일"] == "2024-07-31" and d["최종계약시작일"] == "2024-08-01" and d["계약종료일"] == "2026-07-31"
    assert d["양도자연락처"] == "010-3333-4444"
    assert d["양도자주민"] == "590101-1234567" and d["보증금"] == "37,105,000"


def test_bad_reads_are_left_blank():
    d = wc.to_input({"주민": "5901?1-1", "보증금": "3?,000", "최초계약일": "2007-1"}, "1", "2")
    assert d["양도자주민"] == "" and d["보증금"] == "" and d["최초계약일"] == ""


def test_generated_digits_match_saved_table():
    t = wc.table(False)
    import wise_glyphs
    assert all(t[k] == v for k, v in wise_glyphs.GLYPHS.items())
    assert set("0123456789") <= set(wc.table(True).values())
