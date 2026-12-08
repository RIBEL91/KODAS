import quality_draft as qd


def test_ledger_rows_keep_produced_or_received():
    rows = [{"text": ["", "광주양림2관리소-728", "상반기 지하저수조 청소 홍보 실시 보고", "담당", "null", "공개", "생산"],
             "userdata": "<CREATE_REG_DATE>20260416093000</CREATE_REG_DATE>"},
            {"text": ["", "광주양림2관리소-729", "보고서 접수", "담당", "주택관리실", "공개", "접수"],
             "userdata": "<CREATE_REG_DATE>20260416093000</CREATE_REG_DATE>"}]
    docs = qd.parse_ledger_rows(rows)
    assert [d.kind for d in docs] == ["생산", "접수"]
    back = qd.docs_from_json(qd.docs_to_json(docs))
    assert [d.kind for d in back] == ["생산", "접수"]
    assert qd.docs_from_json([[1, "x-1", "t", "2026-01-01", ""]])[0].kind == ""      # 예전 저장 목록
