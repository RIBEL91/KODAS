import datetime as dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import waitlist as wl  # noqa: E402

D = dt.date


def rec(**kw):
    r = wl.new_row()
    r.update(kw)
    return r


def test_auto_fill_only_when_empty():
    r = wl.new_row("36형")
    assert r["전용면적"] == "36"
    assert wl.set_value(r, "계약 안내일", D(2026, 11, 18)) == ["계약 체결기한"]
    assert r["계약 체결기한"] == D(2026, 12, 2)
    wl.set_value(r, "계약일", D(2026, 1, 31))
    assert r["입주일"] == D(2026, 2, 28)
    assert wl.set_value(r, "계약일", D(2026, 3, 1)) == [] and r["입주일"] == D(2026, 2, 28)


def test_next_cell_and_overdue():
    t = D(2026, 12, 3)
    a = rec(**{"계약 안내일": D(2026, 11, 18), "계약 체결기한": D(2026, 12, 2)})
    assert wl.next_cell(a, t) == "계약일" and wl.overdue(a, t)
    assert wl.next_cell(rec(계약일=D(2026, 11, 11), 입주일=D(2026, 12, 11)), t) == "입주일"
    assert wl.next_cell(rec(계약일=D(2026, 11, 18)), t) == "입주일"
    assert wl.next_cell(rec(계약일=D(2026, 9, 23), 입주일=D(2026, 10, 23)), t) == ""
    assert wl.next_cell(rec(동="1"), t) == ""
    assert wl.is_done(rec(**{wl.CHECK: "입주완료"})) and not wl.is_done(rec(**{wl.CHECK: "보수공사 지연"}))


def test_hot_cells():
    t, d, call, guide = D(2026, 12, 4), D(2026, 12, 3), "예비자 전화안내일", "계약 안내일"
    assert wl.hot_cells(rec(동="1"), t) == set()
    assert wl.hot_cells(rec(해약일=d), t) == {"명도일", call}
    assert wl.hot_cells(rec(해약일=d, 명도일=d), t) == {call}
    assert wl.hot_cells(rec(해약일=d, 명도일=d, **{call: d}), t) == {guide}
    assert wl.hot_cells(rec(해약일=d, **{call: d}), t) == {"명도일"}          # 둘 다 적어야 계약 안내일
    assert wl.hot_cells(rec(해약일=d, 명도일=d, **{call: d, guide: d}), t) == {"계약일"}
    assert wl.hot_cells(rec(해약일=d, **{wl.RED: True}), t) == set() == wl.hot_cells(rec(해약일=d, **{wl.DONE: True}), t)


def test_quick_date():
    t = D(2026, 12, 4)
    for s, want in {"124": t, "1204": t, "12.4": t, "261204": t, "20261204": t, "0124": D(2026, 1, 24), "124 ": t,
                    "315": D(2026, 3, 15), "120": D(2026, 1, 20), "111": D(2026, 11, 1), "45": D(2026, 4, 5),
                    "": "", "미정": "미정", "999": "999", "1332": "1332", "5": "5"}.items():
        assert wl.quick_date(s, t) == want, s


def test_private_info_not_saved(tmp_path):
    p = str(tmp_path / "w.json")
    r = rec(동="209", 호="1006", 이름="홍길동", 비고="010-1234-5678 통화", 해약일=D(2026, 7, 8))
    wl.save([r], p)
    raw = open(p, encoding="utf-8").read()
    assert "홍길동" not in raw and "1234" not in raw and "홍ㅇ동" in raw
    back = wl.load(p)
    assert back[0]["해약일"] == D(2026, 7, 8) and back[0]["이름"] == "홍길동"      # 이 PC 화면에는 다 보인다
    wl.save(back, p)
    assert wl.load(p)[0]["이름"] == "홍길동" and "홍길동" not in open(p, encoding="utf-8").read()
    back[0]["이름"] = ""
    wl.save(back, p)
    assert wl.SECRET not in open(p, encoding="utf-8").read()


def test_other_pc_sees_masked_name(tmp_path, monkeypatch):
    import app_config
    p = str(tmp_path / "w.json")
    wl.save([rec(동="1", 이름="홍길동")], p)
    good = app_config.decrypt

    def bad(_t):
        raise ValueError
    monkeypatch.setattr(app_config, "decrypt", bad)
    rows = wl.load(p)
    assert rows[0]["이름"] == "홍ㅇ동"
    wl.save(rows, p)                                   # 못 푼 채 저장해도 암호는 남는다
    monkeypatch.setattr(app_config, "decrypt", good)
    assert wl.load(p)[0]["이름"] == "홍길동"


def test_fill_masked_names():
    rows = [rec(동="1", 호="1", 이름="홍ㅇ동"), rec(동="1", 호="2", 이름="김ㅇ수"), rec(동="1", 호="3", 이름="이영희"), rec(동="1")]
    src = [rec(동="1", 호="1", 이름="홍길동"), rec(동="1", 호="1", 이름="박민수"),
           rec(동="1", 호="2", 이름="김철수"), rec(동="1", 호="2", 이름="김민수")]
    assert wl.fill_names(rows, src) == 1                # 짝이 둘이면 채우지 않는다
    assert [r["이름"] for r in rows] == ["홍길동", "김ㅇ수", "이영희", ""]


def test_door_code():
    assert wl.has_door_code("비번 0000") and wl.drop_door_code("비번 0000") == ""
    assert wl.drop_door_code("비번 4204, 누수공사") == "누수공사"
    assert wl.drop_door_code("누수공사, 현관 비밀번호: 1234") == "누수공사"
    assert not wl.has_door_code("12일 이사하기로 하심")


def test_xlsx_round_trip(tmp_path):
    p = str(tmp_path / "w.xlsx")
    rows = [rec(평형="36형", 전용면적="36", 동="209", 호="1006", 이름="홍ㅇ동", 해약일=D(2026, 7, 8)),
            rec(평형="51형", 동="202", 호="2201", 비고="비번 4204, 누수공사", **{wl.RED: True}),
            rec(평형="59형", 동="202", 호="1403", **{wl.DONE: True}), wl.new_row("59형")]
    wl.write_xlsx(rows, p)
    got, doors = wl.read_xlsx(p)
    assert [r["호"] for r in got] == ["1006", "2201", "1403"] and doors == 1
    assert got[0]["해약일"] == D(2026, 7, 8) and got[1]["비고"] == "누수공사"
    assert [bool(r[wl.RED]) for r in got] == [False, True, False]
    assert [wl.is_done(r) for r in got] == [False, False, True]


def test_types_and_order():
    rows = [rec(평형="59형"), rec(), rec(평형="36형", 동="1"), rec(평형="36형", 동="2")]
    wl.arrange(rows)
    assert [(r["평형"], r["동"]) for r in rows] == [("36형", "1"), ("36형", "2"), ("59형", ""), ("", "")]
    assert wl.type_choices({"평형1": "59.59", "평형2": "46.9", "평형3": "59.76", "평형1세대수": "300"}) == ["46형", "59형"]
    assert wl.type_choices({}) == [] and wl.type_choices(None) == []      # 초기화 뒤엔 아무것도 없음


def test_type_name_is_one_shape(tmp_path):
    assert [wl.type_name(x) for x in ("36", "36.0", 36, "36형", "", "복층")] == ["36형", "36형", "36형", "36형", "", "복층"]
    p = tmp_path / "w.json"
    p.write_text('{"줄": [{"평형": "36"}, {"평형": "36형"}]}', encoding="utf-8")     # 예전에 숫자만 저장된 평형
    assert [r["평형"] for r in wl.load(str(p))] == ["36형", "36형"]


def test_month_due_for_home():
    t = D(2026, 12, 3)
    rows = [rec(동="209", 호="1006", 이름="홍ㅇ동", **{"계약 안내일": D(2026, 11, 18), "계약 체결기한": D(2026, 12, 2)}),
            rec(동="1", 호="1", 계약일=D(2026, 11, 11), 입주일=D(2026, 12, 11)),
            rec(동="1", 호="2", 계약일=D(2026, 11, 18)),                                # 입주일 빈칸 → 계약일 + 한 달
            rec(동="1", 호="3", **{"계약 안내일": D(2026, 12, 1)}),                       # 체결기한 빈칸 → 안내일 + 14일
            rec(동="1", 호="4", 계약일=D(2026, 12, 2)),                                  # 다음 달 2일 → 아직 아님
            rec(동="1", 호="5", 계약일=D(2026, 10, 1), **{wl.CHECK: "입주완료"}),
            rec(동="1", 호="6", **{"계약 체결기한": D(2026, 12, 5), wl.RED: True}), rec(동="1", 호="7")]
    got = wl.month_due(rows, t)
    assert [(x["title"], x["label"], x["date"], x["urgency"]) for x in got] == [
        ("209-1006 홍ㅇ동 계약", "계약 체결기한", D(2026, 12, 2), "over"),
        ("1-1 입주", "입주기한", D(2026, 12, 11), None),
        ("1-3 계약", "계약 체결기한", D(2026, 12, 15), None),
        ("1-2 입주", "입주기한", D(2026, 12, 18), None)]
    assert "1-4 입주" in [x["title"] for x in wl.month_due(rows, D(2026, 12, 28))]      # 달이 넘어가도 7일 안이면
    rows[0]["계약일"] = t
    assert "209-1006 홍ㅇ동 계약" not in [x["title"] for x in wl.month_due(rows, t)]


def test_check_column_and_old_move_in(tmp_path):
    t = D(2026, 12, 3)
    r = rec(동="202", 호="1403", 계약일=D(2026, 9, 23), 입주일=D(2026, 10, 23), **{wl.CHECK: "잔금만 납부 입주지연"})
    got = wl.month_due([r], t)[0]
    assert got["title"] == "202-1403 잔금만 납부" and got["col"] == wl.CHECK
    p = tmp_path / "w.json"                                  # 예전 '전입' 날짜 → 입주완료, 날짜는 남긴다
    p.write_text('{"줄": [{"동": "1", "전입": "%s2026-10-01"}, {"동": "2"}]}' % wl.vl._DATE_TAG, encoding="utf-8")
    rows = wl.load(str(p))
    assert rows[0][wl.CHECK] == "입주완료" and rows[0]["전입일"] == D(2026, 10, 1) and not wl.is_done(rows[1])
    rows[0][wl.CHECK] = ""
    wl.save(rows, str(p))
    assert not wl.is_done(wl.load(str(p))[0])                # 지운 뒤 다시 열어도 되살아나지 않음


def test_old_excel_move_in_column(tmp_path):
    import openpyxl
    wb = openpyxl.Workbook()
    wb.active.append(["평형", "동", "호", "해약일", "이름", "전입"])
    wb.active.append(["36형", 209, 1, D(2026, 7, 8), "홍길동", D(2026, 8, 1)])
    wb.active.append(["36형", 209, 2, D(2026, 7, 8), "홍길동", None])
    p = str(tmp_path / "o.xlsx")
    wb.save(p)
    assert [r[wl.CHECK] for r in wl.read_xlsx(p)[0]] == ["입주완료", ""]
    rows = [rec(동="1", 호="1", **{wl.CHECK: "잔금 미납 입주지연"})]
    wl.write_xlsx(rows, p)
    assert wl.read_xlsx(p)[0][0][wl.CHECK] == "잔금 미납 입주지연"
