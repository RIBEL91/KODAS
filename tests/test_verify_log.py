import datetime as dt

import verify_log as vl


def test_parse_date():
    t = dt.date(2026, 11, 18)
    assert vl.parse_date("2026. 11. 18.", t) == t
    assert vl.parse_date("2026-11-18", t) == t
    assert vl.parse_date("11. 18.", t) == t
    assert vl.parse_date("8월 25일", t) == dt.date(2026, 8, 25)
    assert vl.parse_date("", t) == ""
    assert vl.parse_date("미정", t) == "미정"


def test_from_excel_and_total():
    date_f, num_f = vl.Field("요청일", "date"), vl.Field("세대주", "num")
    assert vl.from_excel(date_f, 46344.0) == dt.date(2026, 11, 18)
    assert vl.from_excel(date_f, "8월 25일") == "8월 25일"
    assert vl.from_excel(num_f, 25.0) == 25
    assert vl.total_of({"세대주": 25, "배우자": 8, "세대원": 20}) == 53
    assert vl.total_of({"세대주": "", "배우자": "", "세대원": ""}) == ""


def test_next_label_and_cells():
    assert vl.next_label([{"입주자격검색": "26-11월"}, {"입주자격검색": "명의변경"}]) == "26-12월"
    assert vl.next_label([{"입주자격검색": "26-12월"}]) == "27-1월"
    assert vl.to_cell(vl.Field("요청일", "date"), dt.date(2026, 1, 2)) == {"t": "date", "v": "2026-01-02"}
    assert vl.to_cell(vl.Field("차수", "text"), "") == {"t": "empty"}
    # 화면 칸: 갱신완료와 기록사항 사이에 소명안내·소명완료일(KODAS에만 있음)
    # 탭: 갱신 · 명의변경(요청일 옆 명의변경 신청일) · 예비자정기 · 주택정기
    assert [s.key for s in vl.SHEETS] == ["갱신", "명의변경", "예비자정기", "주택정기"]
    assert [len(s.fields) for s in vl.SHEETS] == [13, 14, 13, 12]
    assert [f.key for f in vl.NAME_CHANGE.fields][1:3] == ["요청일", "명의변경 신청일"]
    assert [f.key for f in vl.RENEW.fields][-4:] == ["갱신완료", "소명안내", "소명완료일", "자격검증 기록사항"]
    # 관계철 엑셀은 예전 칸 그대로: B~L(갱신·명의변경), B~K(주택정기)
    assert [len(s.excel_fields) for s in vl.EXCEL_SHEETS] == [11, 11, 10]
    assert vl.RENEW.last_col == 12 and vl.REGULAR.last_col == 11
    assert vl.RENEW.fields[-1].key == vl.REGULAR.fields[-1].key == "자격검증 기록사항"


def test_done_and_remap():
    assert vl.is_done(vl.RENEW, {"갱신완료": "계약완료"})
    assert vl.is_done(vl.OTHER, {"갱신완료": "부적격자 예비자 제외 확정"})
    assert not vl.is_done(vl.RENEW, {"갱신완료": "소명완료"})
    assert vl.is_done(vl.REGULAR, {"검증완료": "확정"})              # 주택정기는 확정이면 숨긴다
    assert not vl.is_done(vl.REGULAR, {"검증완료": "소명안내"})
    rows = [{"_row": r, "n": r} for r in range(5, 11)]
    vl.remap_rows(rows, 9, 6)                    # 9줄을 6줄 자리로 끼워 넣음
    assert [(r["_row"], r["n"]) for r in rows] == [(5, 5), (6, 9), (7, 6), (8, 7), (9, 8), (10, 10)]
    assert vl.status_col(vl.RENEW) == 11 and vl.status_col(vl.REGULAR) == 10


def test_book_split_need():
    rows = {"갱신": [{"입주자격검색": "26-1월", "_row": 5}, {"입주자격검색": "명의변경", "_row": 6}],
            "명의변경·예비자정기": [], "주택정기": []}
    b = vl.Book(rows, True, ("명의변경·예비자정기",), ())
    assert b.to_move() == [6] and b.needs_split()
    assert not vl.Book({**rows, "갱신": rows["갱신"][:1]}, True, (), ()).needs_split()


def test_fix_years():
    rec = {"입주자격검색": "26-12월", "요청일": "8월 25일", "범정부 송신": "8월 26일",
           "조사완료일": dt.date(2026, 10, 8)}
    vl.fix_years(vl.RENEW, rec)
    assert rec["요청일"] == dt.date(2026, 8, 25) and rec["범정부 송신"] == dt.date(2026, 8, 26)
    rec = {"입주자격검색": "27-1월", "요청일": "12월 20일", "조사완료일": ""}
    vl.fix_years(vl.RENEW, rec)                  # 다른 날짜가 없으면 달(27년 1월) 기준 → 지난해 12월
    assert rec["요청일"] == dt.date(2026, 12, 20)


def test_store_write_move_delete(tmp_path, monkeypatch):
    monkeypatch.setattr(vl, "KIND", vl.NAT)
    monkeypatch.setattr(vl, "store_path", lambda kind="": str(tmp_path / "기록.json"))
    assert not vl.store_exists() and vl.store_book().rows["갱신"] == []
    for m, st in (("26-1월", "계약완료"), ("26-2월", "소명안내"), ("26-3월", "소명안내")):
        vl.store_write(vl.RENEW, {"입주자격검색": m, "갱신완료": st, "세대주": 2, "배우자": 1}, 0)
    rows = vl.store_load()["갱신"]
    assert [r["_row"] for r in rows] == [1, 2, 3] and rows[0]["총계"] == 3
    w = vl.store_write(vl.RENEW, {**rows[2], "갱신완료": "계약완료", "요청일": dt.date(2026, 1, 5)}, 3,
                       status_changed=True)
    assert (w.moved_from, w.moved_to) == (3, 2)        # 끝난 줄 바로 아래로
    rows = vl.store_load()["갱신"]
    assert [r["입주자격검색"] for r in rows] == ["26-1월", "26-3월", "26-2월"]
    assert rows[1]["요청일"] == dt.date(2026, 1, 5)    # 날짜는 날짜로 되살린다
    vl.store_delete(vl.RENEW, 1)
    assert [(r["_row"], r["입주자격검색"]) for r in vl.store_load()["갱신"]] == [(1, "26-3월"), (2, "26-2월")]


def test_export_import_xlsx_roundtrip(tmp_path, monkeypatch):
    """[엑셀로 받기]한 파일을 고쳐 [엑셀 올려 적용]하면 그 내용으로 바뀐다(없는 시트는 그대로)."""
    import paths
    from openpyxl import load_workbook
    monkeypatch.setattr(vl, "KIND", vl.NAT)
    monkeypatch.setattr(vl, "store_path", lambda kind="": str(tmp_path / "기록.json"))
    monkeypatch.setattr(paths, "sub_dir", lambda *a: str(tmp_path))
    vl.store_write(vl.RENEW, {"입주자격검색": "26-1월", "요청일": dt.date(2026, 1, 5), "세대주": 2, "배우자": 1,
                              vl.MEMO: "소명 1건"}, 0)
    vl.store_write(vl.REGULAR, {"입주자격검색": "26-2월", "세대주": 3}, 0)
    out = tmp_path / "받기.xlsx"
    assert vl.store_export_xlsx(str(out)) == 2
    wb = load_workbook(out)
    ws = wb[vl.RENEW.name]
    assert ws.cell(vl.HEAD_ROW, vl.FIRST_COL).value == "입주자격검색"
    ws.cell(vl.FIRST_ROW, vl.FIRST_COL + 5).value = 4          # 배우자 1 → 4
    ws.cell(vl.FIRST_ROW + 1, vl.FIRST_COL).value = "26-2월"
    ws.cell(vl.FIRST_ROW + 1, vl.FIRST_COL + 1).value = "2026. 2. 3."
    del wb[vl.REGULAR.name]
    wb.save(out)
    counts = vl.store_import_xlsx(str(out))
    assert counts[vl.RENEW.key] == 2
    data = vl.store_load()
    r1, r2 = data[vl.RENEW.key]
    assert r1["총계"] == 6 and r1["요청일"] == dt.date(2026, 1, 5) and r1[vl.MEMO] == "소명 1건"
    assert r2["요청일"] == dt.date(2026, 2, 3)
    assert data[vl.REGULAR.key][0]["세대주"] == 3              # 파일에 없던 시트는 그대로


def test_call_check_sets_due_date():
    rec = {}
    vl.set_call(rec, True, dt.date(2026, 11, 24), 10)
    assert rec[vl.CALL] == vl.CHECK_MARK and rec[vl.CALL_DUE] == dt.date(2026, 12, 4)
    vl.set_call(rec, False)
    assert rec[vl.CALL] == "" and rec[vl.CALL_DUE] == ""


def test_old_export_without_call_columns(tmp_path):
    """소명 칸이 없던 예전 [엑셀로 받기] 파일도 칸 제목으로 맞춰 읽는다(기록사항이 소명안내로 밀리지 않게)."""
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = vl.RENEW.name[:31]
    for i, f in enumerate(vl.RENEW.excel_fields):
        ws.cell(vl.HEAD_ROW, vl.FIRST_COL + i, f.key)
    ws.cell(vl.FIRST_ROW, vl.FIRST_COL, "26-1월")
    ws.cell(vl.FIRST_ROW, vl.FIRST_COL + len(vl.RENEW.excel_fields) - 1, "메모")
    p = tmp_path / "old.xlsx"
    wb.save(p)
    rec = vl.read_xlsx(str(p))[vl.RENEW.key][0]
    assert rec[vl.MEMO] == "메모" and rec[vl.CALL] == "" and rec[vl.CALL_DUE] == ""


def test_old_store_splits_name_change(tmp_path, monkeypatch):
    """예전 '명의변경·예비자정기' 탭 기록은 읽을 때 명의변경 / 예비자정기 탭으로 나뉜다."""
    import json
    path = tmp_path / "기록.json"
    monkeypatch.setattr(vl, "KIND", vl.NAT)
    monkeypatch.setattr(vl, "store_path", lambda kind="": str(path))
    path.write_text(json.dumps({"갱신": [], "주택정기": [], "명의변경·예비자정기": [
        {"입주자격검색": "명의변경", "차수": "2차"}, {"입주자격검색": "예비자정기", "차수": "4차"},
        {"입주자격검색": "명의변경(정순자)", "차수": "23차"}, {"입주자격검색": "상반기 예비자정기"}]},
        ensure_ascii=False), encoding="utf-8")
    data = vl.store_load()
    assert [r["차수"] for r in data["명의변경"]] == ["2차", "23차"]
    assert [r["입주자격검색"] for r in data["예비자정기"]] == ["예비자정기", "상반기 예비자정기"]
    vl.store_write(vl.NAME_CHANGE, {**data["명의변경"][0], vl.NAME_CHANGE_DATE: dt.date(2026, 1, 5)}, 1)
    again = vl.store_load()
    assert "명의변경·예비자정기" not in json.loads(path.read_text(encoding="utf-8"))
    assert again["명의변경"][0][vl.NAME_CHANGE_DATE] == dt.date(2026, 1, 5) and len(again["예비자정기"]) == 2


def test_month_due_for_home():
    D, t = dt.date, dt.date(2026, 12, 4)

    def rec(month, asked="", sent="", done="", status="주민등록 검증"):
        return {"입주자격검색": month, "요청일": asked, "범정부 송신": sent, "조사완료일": done, "갱신완료": status}
    rows = [rec("27-4월", D(2026, 11, 11), D(2026, 11, 12)),              # 송신 + 40일 = 12-22
            rec("27-5월", D(2026, 12, 3)),                               # 요청 + 7일 = 12-10
            rec("27-3월", D(2026, 10, 6), D(2026, 10, 9), D(2026, 11, 12)),  # 다 적음
            rec("27-6월"), rec("27-7월", D(2026, 11, 2), "-"),              # 요청 전 / 송신 안 하는 줄
            rec("27-8월", D(2026, 12, 1), D(2026, 12, 2)),                # 1-11: 아직 멀다
            rec("26-1월", D(2026, 9, 2), status="계약완료")]
    got = vl.month_due({vl.RENEW.key: rows}, t)
    assert [(x["title"], x["date"], x["verify"]["col"]) for x in got] == [
        ("5월 갱신 범정부 송신 기록", D(2026, 12, 10), "범정부 송신"),
        ("4월 갱신 조사완료일 확인", D(2026, 12, 22), "조사완료일")]
    assert vl.month_due({vl.RENEW.key: rows}, D(2026, 12, 12))[0]["urgency"] == "over"
    assert "8월 갱신 조사완료일 확인" in [x["title"] for x in vl.month_due({vl.RENEW.key: rows}, D(2027, 1, 2))]
    assert vl.month_due({}, t) == []


def test_kinds_split_store(tmp_path, monkeypatch):
    """영구임대·국민임대 기록은 파일이 따로이고, 영구임대 갱신계약은 한 달에 두 줄(윗줄 수급자·밑줄 비수급자, 2026-12-08)."""
    import datetime as dt
    import json
    import paths
    monkeypatch.setattr(paths, "data_dir", lambda: str(tmp_path))
    monkeypatch.setattr(vl, "KIND", vl.NAT)
    old = {"갱신": [{"입주자격검색": "26-12월", "요청일": "날짜:2026-12-01", "조사완료일": "날짜:2026-12-05"}]}
    (tmp_path / vl.STORE_NAME).write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")
    data = vl.store_load()                                   # 예전 파일 → 지금 유형(국민임대) 파일로 옮김
    assert not (tmp_path / vl.STORE_NAME).exists() and (tmp_path / "자격검증기록(국민임대).json").exists()
    assert data["갱신"][0]["조사완료일"] == dt.date(2026, 12, 5)
    keys = [f.key for f in vl.views(vl.PERM)[0].sheet.fields]
    assert keys[:2] == ["입주자격검색", vl.GRADE] and "조사완료일" in keys
    assert vl.GRADE not in [f.key for f in vl.views(vl.NAT)[0].sheet.fields]
    assert vl.store_load(vl.PERM)["갱신"] == []               # 영구임대는 따로(비어 있음)
    vl.store_write(vl.RENEW_PERM, {"입주자격검색": "26-12월", vl.GRADE: "수급자", "요청일": dt.date(2026, 12, 1),
                                   "범정부 송신": dt.date(2026, 12, 2)}, 0, kind=vl.PERM)
    rows = vl.store_load(vl.PERM)["갱신"]                    # 밑줄(비수급자)이 자동으로 붙는다
    assert [r[vl.GRADE] for r in rows] == ["수급자", "비수급자"] and rows[1]["입주자격검색"] == "26-12월"
    vl.store_write(vl.RENEW_PERM, {**rows[1], "범정부 송신": dt.date(2026, 12, 2)}, 2, kind=vl.PERM)
    assert len(vl.store_load(vl.PERM)["갱신"]) == 2
    due = vl.month_due(vl.store_load(vl.PERM), dt.date(2027, 1, 5))
    assert [x["title"] for x in due] == ["12월 갱신 (수급자) 조사완료일 확인", "12월 갱신 (비수급자) 조사완료일 확인"]
    assert len(vl.store_load(vl.NAT)["갱신"]) == 1
    assert vl.kind_of_cfg({"complex_info": {"공급유형": "국민임대"}}) == vl.NAT
    assert vl.kind_of_cfg({"rent_kind": "영구임대", "임대유형": "국민임대"}) == vl.PERM
    assert vl.kind_of_title("08_입주자격심사 결과 및 소명 안내(영구임대)") == vl.PERM
    assert vl.kind_of_title("입주자격심사 결과(…)(국민)") == vl.NAT


def test_pair_rows_fills_missing():
    rows = vl.pair_rows([{"입주자격검색": "26-12월", "수급자 조사완료일": ""},
                         {"입주자격검색": "27-1월", vl.GRADE: "비수급자"}])
    assert [(r["입주자격검색"], r[vl.GRADE]) for r in rows] == [
        ("26-12월", "수급자"), ("26-12월", "비수급자"), ("27-1월", "수급자"), ("27-1월", "비수급자")]
    assert "수급자 조사완료일" not in rows[0]


def test_extra_row_insert(tmp_path, monkeypatch):
    """[추가세대 행 추가]: 고른 달 두 줄 밑에 월 칸 'YY-M월 추가세대' 두 줄(수급자·비수급자)."""
    monkeypatch.setattr(vl, "store_path", lambda kind="": str(tmp_path / "기록.json"))
    monkeypatch.setattr(vl, "KIND", vl.PERM)
    for m in ("26-11월", "26-12월"):
        vl.store_write(vl.RENEW_PERM, {"입주자격검색": m, vl.GRADE: "수급자"}, 0)
    new = [{"입주자격검색": vl.extra_label("26-11월"), vl.GRADE: g} for g in vl.GRADES]
    row = vl.store_insert(vl.RENEW_PERM, new, 2)
    rows = vl.store_load()["갱신"]
    assert row == 3 and [(r["입주자격검색"], r[vl.GRADE]) for r in rows] == [
        ("26-11월", "수급자"), ("26-11월", "비수급자"), ("26-11월 추가세대", "수급자"), ("26-11월 추가세대", "비수급자"),
        ("26-12월", "수급자"), ("26-12월", "비수급자")]
    assert vl.is_month("26-11월 추가세대") and vl.base_month("26-11월 추가세대") == "26-11월"
    old = vl.pair_rows([{"입주자격검색": "26-12월", vl.GRADE: vl.EXTRA}])     # 예전 한 줄짜리 → 두 줄
    assert [(r["입주자격검색"], r[vl.GRADE]) for r in old] == [("26-12월 추가세대", "수급자"), ("26-12월 추가세대", "비수급자")]
    vl.store_delete(vl.RENEW_PERM, [5, 6])                   # 두 줄을 한 번에 지우면 짝이 다시 생기지 않는다
    assert [r["입주자격검색"] for r in vl.store_load()["갱신"]] == ["26-11월", "26-11월", "26-11월 추가세대", "26-11월 추가세대"]


def test_pair_rows_shares_round():
    """영구임대 두 줄: 차수도 하나(윗줄 값, 윗줄이 비었으면 밑줄 값)."""
    rows = vl.pair_rows([{"입주자격검색": "26-12월", vl.GRADE: "수급자", "차수": ""},
                         {"입주자격검색": "26-12월", vl.GRADE: "비수급자", "차수": 45}])
    assert [r["차수"] for r in rows] == [45, 45] and "차수" in vl.SHARED


def test_export_xlsx_permanent(tmp_path, monkeypatch):
    """영구임대 기록(수급자/비수급자 'fixed' 칸)도 [엑셀로 받기]가 된다 — 예전엔 칸 너비 표에 없어 'fixed' 오류."""
    import paths
    from openpyxl import load_workbook
    monkeypatch.setattr(vl, "store_path", lambda kind="": str(tmp_path / "기록.json"))
    monkeypatch.setattr(paths, "sub_dir", lambda *a: str(tmp_path))
    kind = vl.PERM
    out = tmp_path / "영구.xlsx"
    assert vl.store_export_xlsx(str(out), kind) >= 0
    assert load_workbook(out).sheetnames


def test_permanent_pair_merged_and_reimport(tmp_path, monkeypatch):
    """영구임대 수급자·비수급자 두 줄: 받은 엑셀에서 입주자격검색·요청일·차수는 한 칸(합침),
    아랫칸이 빈 채로 올려도 윗줄 값을 이어받아 그대로 돌아온다(2026-12-10)."""
    import paths
    from openpyxl import load_workbook
    monkeypatch.setattr(vl, "store_path", lambda kind="": str(tmp_path / "기록.json"))
    monkeypatch.setattr(paths, "sub_dir", lambda *a: str(tmp_path))
    kind = vl.PERM
    data = vl.store_load(kind)
    d = dt.date
    data[vl.RENEW.key] = [
        {"입주자격검색": "26-12월", vl.GRADE: "수급자", "요청일": d(2026, 12, 8), "차수": 15, "세대주": 1},
        {"입주자격검색": "26-12월", vl.GRADE: "비수급자", "요청일": d(2026, 12, 8), "차수": 15, "세대주": 11},
        {"입주자격검색": "27-1월", vl.GRADE: "수급자"},
        {"입주자격검색": "27-1월", vl.GRADE: "비수급자"}]
    vl.store_save(data, kind)
    out = tmp_path / "영구.xlsx"
    vl.store_export_xlsx(str(out), kind)
    wb = load_workbook(out)
    ws = wb[vl.RENEW_PERM.name[:31]]
    merged = {str(m) for m in ws.merged_cells.ranges}
    assert "B5:B6" in merged and "D5:D6" in merged and "B7:B8" in merged     # 입주자격검색·요청일
    ws.cell(7, vl.FIRST_COL + 2).value = "2027. 1. 6."                        # 새 달 요청일은 (합친) 윗칸에만
    wb.save(out)
    vl.store_import_xlsx(str(out), kind)
    rows = vl.store_load(kind)[vl.RENEW.key]
    assert len(rows) == 4
    assert [r[vl.GRADE] for r in rows] == ["수급자", "비수급자"] * 2
    assert rows[1]["입주자격검색"] == "26-12월" and rows[1]["요청일"] == d(2026, 12, 8) and rows[1]["세대주"] == 11
    assert rows[3]["입주자격검색"] == "27-1월" and rows[3]["요청일"] == d(2027, 1, 6)
