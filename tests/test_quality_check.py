import quality_check as qc


def test_split_score():
    assert qc.split_score("유지\n관리\n(27)") == ("유지관리", "27")
    assert qc.split_score("공동체활성화\n(４)") == ("공동체활성화", "4")
    assert qc.split_score("가감점") == ("가감점", "")


def test_tasks_kinds():
    t = qc.tasks("• 입.퇴거 시 세대 내 시설물 체크 서류\n• 퇴거 세대 점검 대장")
    assert [x.line for x in t] == ["입.퇴거 시 세대 내 시설물 체크 서류 준비(별첨)", "퇴거 세대 점검 대장 준비(별첨)"]
    t = qc.tasks("• 안전.환경관리 기본계획 수립 증빙자료(문서 등)\n • COTIS 접수 후 이관 처리 결과는 본사 주관부서에서 일괄 통보")
    assert [x.kind for x in t] == ["공문", "안내"]
    assert t[0].line.startswith("공문 첨부: ")


def test_tasks_wrap_inline_and_details():
    t = qc.tasks("• 승강기 계약서류, 승강기 유지 \n  보수용역업체 계약서류\n• CCTV 동의서,       • 소방시설 결과서\n"
                 " - 세부 설명 줄")
    assert t[0].text == "승강기 계약서류, 승강기 유지 보수용역업체 계약서류"
    assert [x.text for x in t[1:]] == ["CCTV 동의서", "소방시설 결과서"]
    assert t[2].details == ["- 세부 설명 줄"]


def test_store_roundtrip(tmp_path):
    qc.save_store(str(tmp_path), {"a|1-1|1": ["x.pdf"], "b": []})
    assert qc.load_store(str(tmp_path)) == {"a|1-1|1": ["x.pdf"]}


def test_entry_migrates_old_list():
    store = {"a": ["x.pdf"]}
    e = qc.entry(store, "a")
    assert e == {"files": ["x.pdf"], "materials": []}
    assert qc.files_of({"b": ["y"]}, "b") == ["y"] and qc.materials_of({"b": ["y"]}, "b") == []


class _T:
    def __init__(self, label, title="", body=""):
        self.label, self.title, self.body = label, title, body
        self.group = self.bundle = self.area = ""
        self.sort_key = label
        self.file_name = label


def test_best_template_needs_title_word():
    ts = [_T("16. 갱신계약 체결안내", "갱신계약 체결 안내"), _T("37. 입주민 간담회 실시 및 결과홍보", "입주민 간담회 실시 및 결과"),
          _T("22. 소명결과", "소명결과", "퇴거 세대 점검 대장 퇴거 세대")]
    assert qc.best_template(ts, "갱신계약체결 안내 공문 증빙").label.startswith("16.")
    assert qc.best_template(ts, "상시 재난대응훈련 실시 및 결과제출 증빙자료") is None
    assert qc.best_template(ts, "퇴거 세대 점검 대장") is None          # 본문만 닮으면 두지 않음


def test_related_docs_monthly_once():
    basis = "\n".join([
        "광주양림2- 728(26.04.16) 상반기 지하저수조 청소 홍보 실시 보고",
        "3월-126(26.01.19) 2026년 3월 갱신계약 대상세대 계약 체결 안내문",
        "7월-972(26.05.22) 2026년 7월 갱신계약 대상세대 계약 체결 안내",
        "1월-2166(26.11.19) 갱신계약 체결 안내(2027년 1월 갱신)",
        "광주양림2- 505 (26.03.18) 2026년 1/4분기(해빙기) 안전점검 시행",
        "광주양림2- 1307 (26.07.10) 2026년 2/4분기(우기) 안전점검 시행",
        "55, 625,", "코넥스 화면 캡쳐", "✗ 작년에 있고 올해 없음: 3분기",
        "316(26.02.13) 2026년 안전·환경관리 기본계획 수립",
        "1374(26.07.21) 2026년 안전·환경관리 기본계획 재수립",
    ])
    docs = qc.related_docs(basis)
    lines = [d.line for d in docs]
    assert lines[0] == "728(26.04.16) 상반기 지하저수조 청소 홍보 실시 보고"
    renew = [d for d in docs if "갱신" in d.title]
    assert len(renew) == 1 and renew[0].no == "2166" and renew[0].more == 2      # 달마다 → 가장 최근 하나
    assert sum("안전점검 시행" in x for x in lines) == 2                            # 분기는 따로
    assert sum("기본계획" in x for x in lines) == 1 and not any("재수립" in x for x in lines)   # 재수립은 뺀다
    assert len(docs) == 5


BASIS = "\n".join([
    "광주양림2- 728(26.04.16) 상반기 지하저수조 청소 홍보 실시 보고",
    "광주양림2- 812(26.04.30) 지하저수조 청소 결과 보고(상반기)",
    "광주양림2- 817(26.04.30) 2026년 소방시설물 종합점검 실시 홍보",
    "광주양림2- 1323(26.07.14) 2026년 소방시설물 종합점검 지적사항 보수 완료 보고",
    "광주양림2- 505(26.03.18) 2026년 1/4분기(해빙기) 안전점검 시행",
    "광주양림2- 1307(26.07.10) 2026년 2/4분기(우기) 안전점검 시행",
    "광주양림2- 37(26.01.08) 전기안전관리자 선해임 변경 신고",
] + [f"{m}월-{100 + m}(26.{m:02d}.10) 2026년 {m}월 관리비정산 보고" for m in range(1, 11)])


def test_bundles_group_related():
    bs = qc.bundles(qc.related_docs(BASIS))
    names = [[d.no for d in b.docs] for b in bs]
    assert ["728", "812"] in names                     # 저수조 청소 홍보 + 결과 보고
    assert ["817", "1323"] in names                    # 소방 종합점검 홍보 + 지적사항 보수 완료
    assert ["505"] in names and ["1307"] in names      # 분기는 따로
    by = {b.docs[0].no: b for b in bs}
    assert by["728"].cycle == "반기" and by["505"].cycle == "분기" and by["37"].cycle == "연간"
    monthly = next(b for b in bs if "관리비정산" in b.name)
    assert monthly.cycle == "월별" and monthly.months == list(range(1, 11))


class _It:
    def __init__(self, basis):
        self.part, self.no, self.seq, self.text, self.basis = "유지관리", "1-4", 1, "공용시설물", basis


def test_done_and_schedule():
    it = _It(BASIS)
    store = {}
    bs = qc.bundles(qc.related_docs(BASIS))
    assert not qc.item_done(store, it)
    for b in bs:
        qc.set_done(store, qc.key(it), b.id, True)
    assert qc.item_done(store, it)
    qc.set_done(store, qc.key(it), bs[0].id, False)
    assert not qc.item_done(store, it)
    qc.set_done(store, qc.key(it), "*", True)          # 항목 체크
    assert qc.item_done(store, it)

    part = qc.Part("유지관리", "27", [qc.Area("시설물관리", "12", [qc.Indicator("1-4", "공용", "4", [it])])])
    tasks = qc.schedule_tasks([part], {})
    q1 = next(t for t in tasks if t["name"].startswith("2026년 1/4분기"))
    assert q1["cycle"] == "분기" and q1["window"] == (1, 2, 3) and not q1["done"]
    half = next(t for t in tasks if "저수조" in t["name"])
    assert half["window"] == tuple(range(1, 7))


def test_fetch_for_templates_uses_ledger(tmp_path, monkeypatch):
    import datetime as dt
    import os
    import pii_guard
    import quality_draft as qd
    monkeypatch.setattr(pii_guard.tempfile, "gettempdir", lambda: str(tmp_path))
    it = _It("광주양림2- 728(26.04.16) 상반기 지하저수조 청소 홍보 실시 보고\n999(26.05.01) 없는 공문")
    docs = qc.related_docs(it.basis)
    led = {2026: [qd.Doc(728, "광주양림2-728", "상반기 지하저수조 청소 홍보 실시 보고", dt.date(2026, 4, 16))]}
    monkeypatch.setattr(qd, "load_ledgers", lambda *a, **k: (led, []))

    def fake_save(driver, doc, path, pw, log=print):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "w").close()
        return ""
    monkeypatch.setattr(qc, "save_doc_pdf", fake_save)
    res = qc.fetch_for_templates(None, [(it, d) for d in docs], 2026, str(tmp_path), log=lambda m: None)
    assert [(k, no) for k, no, _t, _p in res["got"]] == [(qc.key(it), "728")]
    pdf = res["got"][0][3]
    assert pdf.startswith(str(tmp_path / pii_guard.TEMP_NAME))       # KODAS 데이터가 아니라 임시 폴더
    assert res["not_found"] == ["999(26.05.01) 없는 공문"]


def test_template_for_prefers_made_template():
    class T:
        def __init__(self, f, label, title=""):
            self.file_name, self.label, self.title = f, label, title or label
            self.body, self.group, self.bundle, self.area, self.sort_key = "", "", "", "", label
    ts = [T("made", "상반기 지하저수조 청소 홍보 실시 보고")]
    it = _It("광주양림2- 728(26.04.16) 상반기 지하저수조 청소 홍보 실시 보고")
    d = qc.related_docs(it.basis)[0]
    store = {}
    assert qc.template_for(store, [], qc.key(it), d) is None
    assert qc.docs_without_template(store, [], [it]) == [(it, d)]
    qc.set_tpl(store, qc.key(it), d.no, "made")
    assert qc.template_for(store, ts, qc.key(it), d).file_name == "made"
    assert qc.docs_without_template(store, ts, [it]) == []


def test_monthly_checks():
    import datetime as dt
    basis = "\n".join(f"{m}월-{100 + m}(26.{m:02d}.10) 2026년 {m}월 관리비정산 보고" for m in (1, 2, 3, 5))
    it = _It(basis)
    b = qc.bundles(qc.related_docs(basis))[0]
    assert b.cycle == "월별"
    store = {}
    k = qc.key(it)
    today = dt.date(2026, 5, 20)
    assert qc.due_months(b, today) == [1, 2, 3, 4, 5]
    checks = qc.month_checks(store, k, b)
    assert [m for m in range(1, 13) if checks[m]] == [1, 2, 3, 5]      # 대장에서 나간 달은 자동 체크
    assert not qc.bundle_done(store, k, b, today)                     # 4월이 빠짐
    qc.set_month(store, k, b.id, 4, True)
    assert qc.bundle_done(store, k, b, today)
    qc.set_month(store, k, b.id, 2, False)                             # 사용자가 끈 달
    assert not qc.bundle_done(store, k, b, today)


def test_bundled_defaults(tmp_path):
    import json
    b = tmp_path / "b"
    b.mkdir()
    (b / qc.STORE).write_text(json.dumps({"x|1-1|1": {"tpl": {"1": "a"}}}), encoding="utf-8")
    (b / qc.SHEET).write_bytes(b"xlsx")
    d = tmp_path / "d"
    d.mkdir()
    assert qc.load_store(str(d), str(b)) == {"x|1-1|1": {"tpl": {"1": "a"}}}      # 처음·초기화 뒤: 기본값
    assert qc.default_sheet(str(d), str(b)) == str(d / qc.SHEET)
    assert (d / qc.SHEET).read_bytes() == b"xlsx"
    (d / qc.STORE).write_text("{}", encoding="utf-8")
    assert qc.load_store(str(d), str(b)) == {}                                       # 내 기록이 있으면 그것
