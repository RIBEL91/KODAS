import explain_list as el

OPTS = ["1_주택소유 검색에 따른 소명 안내", "2_범정부(소득·자산) 검색에 따른 소명 안내(소득기준 초과)",
        "3_범정부(소득·자산) 검색에 따른 재계약기준 초과 세대 소명 안내", "4_중복입주에 따른 소명 안내",
        "5_상속주택 처분유예기간에 따른 소명 안내"]


def _rows():
    top = ["순번", "확정여부", "해약여부", "요청세대"] + [None] * 11 + ["주택", None, "소득", None, None, None, None,
                                                                "총자산", None, "자동차", None]
    head = [None, None, None, "단지/지자체", "주소", "동", "(구)동번호", "호", "계약자신분", None, "세대주명",
            "주민등록번호", None, "제출여부", "제출일자", "소명대상", "접수", "소명대상", "접수", "일용소득",
            "가구원수", "소득금액", "소명대상", "접수", "소명대상", "접수"]

    def row(no, name, p, r, w, y):
        return [no, "0", "N", "광주양림2", "주소", "204", "", "50" + str(no), "국민임대", "일반공급", name, "x",
                "N", "N", "", p, p, r, r, "0", 1, 0, w, w, y, y]
    return [top, head,
            row(1, "가가가", "1", "1", "0", "0"),
            row(2, "나나나", "0", "1", "0", "0"),
            row(3, "다다다", "0", "0", "1", "0"),
            row(4, "라라라", "0", "1", "1", "0"),
            row(5, "마마마", "1", "1", "1", "0"),
            row(6, "바바바", "0", "0", "0", "0")]


def test_parse_and_split():
    people = el.parse(_rows())
    assert [p.flags for p in people[:2]] == [{"주택", "소득"}, {"소득"}]
    g = el.split(people)
    assert [p.no for p in g["주택"]] == ["1", "5"]
    assert [p.no for p in g["소득자산"]] == ["1", "2", "3", "4", "5"]      # 한 세대 1건, 6번(모두 0)은 빠짐
    assert people[0].receiver() == "광주양림2 204동 501호 가가가 귀하"


def test_assign_options():
    people = el.parse(_rows())
    plan = el.assign(OPTS, [OPTS[0]], set(OPTS), people)
    assert [p.no for p in plan["fill"][OPTS[0]]] == ["1", "5"]
    assert [p.no for p in plan["fill"][OPTS[1]]] == ["1", "2", "3", "4", "5"]
    assert OPTS[2] not in plan["fill"] and OPTS[3] not in plan["fill"]
    assert plan["pick"] == OPTS[:2]
    # 재계약기준 초과 안내문을 체크해 두었으면 그쪽에 넣는다
    plan = el.assign(OPTS, [OPTS[2], OPTS[3]], set(OPTS), people)
    assert OPTS[1] not in plan["fill"] and plan["pick"] == [OPTS[0], OPTS[2], OPTS[3]]


def test_no_house_target_unchecks():
    rows = _rows()
    for r in rows[2:]:
        r[15] = "0"
    plan = el.assign(OPTS, [OPTS[0]], set(OPTS), el.parse(rows))
    assert plan["fill"][OPTS[0]] == [] and OPTS[0] not in plan["pick"]


def test_write_upload(tmp_path):
    import roster
    people = el.parse(_rows())
    out = el.write_upload(el.split(people)["주택"], str(tmp_path / "a" / "x.xlsx"))
    assert roster.upload_names(out) == ["광주양림2 204동 501호 가가가 귀하", "광주양림2 204동 505호 마마마 귀하"]


def test_table_counts():
    people = el.parse(_rows())
    c = el.table_counts(people, "10")
    assert (c["소명_주택"], c["제외_주택"]) == ("2", "8")
    assert (c["소명_소득"], c["제외_소득"]) == ("4", "6")
    assert (c["소명_총자산"], c["제외_총자산"]) == ("3", "7")
    assert (c["소명_자동차"], c["제외_자동차"]) == ("-", "10")
    assert "제외_주택" not in el.table_counts(people, None)       # 자격검색 세대수를 모르면 넣지 않음
