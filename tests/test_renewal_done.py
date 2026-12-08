import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import doc_template as dtpl  # noqa: E402
import renewal_done as rd  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")


def _sheet():
    head = ["순번", "갱신계약일", "진행상태", "계약방법", "계약정보", None, None, None, None]
    sub = [None, None, None, None, "단지", "동", "호", "형별", "계약자성명"]
    data = [
        [1.0, "2026-11-30", "갱신계약완료", "자동갱신", "광주양림2", "201", "606", "87", "가가가"],
        [2.0, "2026-11-02", "갱신계약완료", "서면계약", "광주양림2", "201", "903", "87", "나나나"],
        [3.0, "2026-12-01", "자격자확정처리완료", "자동갱신", "광주양림2", "202", "604", "100", "다다다"],
        [4.0, None, "자격검증중", "서면계약", "광주양림2", "203", "101", "87", "라라라"],
        [None, None, None, None, None, None, None, None, None],
    ]
    return [["갱신계약완료처리"], [], [], head, sub] + data


def test_counts_and_pending():
    rows = rd.parse(_sheet())
    assert len(rows) == 4
    assert rd.counts(rows) == {"자동": "2", "서면": "2", "갱신완료": "2"}
    who = rd.pending(rows)          # 갱신완료를 뺀 나머지 전부
    assert [(h.dong, h.ho, h.name, h.no) for h in who] == [("202", "604", "다다다", "3"),
                                                          ("203", "101", "라라라", "4")]
    assert who[0].receiver() == "광주양림2 202동 604호 다다다 귀하"


def test_not_renewal_sheet():
    import pytest
    with pytest.raises(ValueError):
        rd.parse([["순번", "동", "호"], [1, 2, 3]])


def test_completion_report_has_reminder_button():
    t = dtpl.load(os.path.join(ROOT, "서식", "34_갱신계약 완료 보고.txt"))
    assert t.options == ["18_갱신계약 체결 촉구안내"] and t.option_button == "미갱신세대 계약체결 촉구안내"
    assert os.path.isfile(os.path.join(ROOT, "서식", "18_갱신계약 체결 촉구안내.txt"))
    assert dtpl.parse(dtpl.dump(t), t.path).option_button == t.option_button
    assert set(t.input_fields()) == {"자동", "서면", "갱신완료"}
