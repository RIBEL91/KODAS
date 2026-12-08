import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import complex_list as cl  # noqa: E402

GRID = [
    ["광주아름마을1", None, "정호근"],
    [6.0, 6.0, "최상길"],
    ["062)962-6776", None, "김성식"],
    ["fax.962-6226", None, "조경호"],
    ["(국민)", 632.0, "정은혜"],
    [None, None, None],
    ["광주쌍촌", None, "조천종"],
    [11.0, 11.0, "x"],
    ["062)371-1510", None, "x"],
    ["fax.372-3504", None, "x"],
    ["(영구)", 1416.0, "x"],
    ["(상가)", 19.0, "x"],
]


def test_parse_block():
    items = cl.parse(GRID, "광주전남지사")
    a = items[0]
    assert (a["단지명"], a["전화번호"], a["임대유형"], a["세대수"]) == ("광주아름마을1", "062-962-6776", "국민임대", 632)
    b = items[1]
    assert (b["임대유형"], b["세대수"]) == ("영구임대", 1416)     # 상가는 세대수에서 뺀다
    assert all("정호근" not in str(d) for d in items)              # 직원 이름은 읽지 않음


def test_local_phone_gets_area_code():
    g = [["제주아라", None], [4.0, 4.0], ["702-9741", None], ["fax.1", None], ["(영구)", 696.0]]
    assert cl.parse(g, "제주지사")[0]["전화번호"] == "064-702-9741"
    assert cl.parse(g, "")== []      # 지역번호를 모르면 전화로 보지 않음


def test_search_order():
    items = [{"단지명": n} for n in ("광주양림2", "양림1", "광주쌍촌")]
    assert [d["단지명"] for d in cl.search(items, "양림")] == ["양림1", "광주양림2"]
    assert [d["단지명"] for d in cl.search(items, " 쌍 촌")] == ["광주쌍촌"]
    assert len(cl.search(items, "")) == 3


def test_bundled_list():
    here = os.path.join(os.path.dirname(__file__), "..", "assets")
    items = cl.load(os.path.join(here, "없음"), here)
    d = next(x for x in items if x["단지명"] == "광주아름마을1")
    assert (d["전화번호"], d["임대유형"], d["세대수"]) == ("062-962-6776", "국민임대", 632)
    assert any(x["단지명"] == "광주양림2" for x in items)


def test_home_region_first():
    items = [{"단지명": "제주아라", "지사": "제주지사"}, {"단지명": "광주아름마을1", "지사": "광주전남지사"},
             {"단지명": "분당아름", "지사": "경기지사"}]
    assert [d["지사"] for d in cl.search(items, "")][0] == "광주전남지사"
    assert [d["단지명"] for d in cl.search(items, "아름")] == ["광주아름마을1", "분당아름"]
