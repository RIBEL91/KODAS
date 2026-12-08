import datetime as dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import todo_hidden as th  # noqa: E402

D = dt.date


def test_hide_and_show_again(tmp_path):
    p = str(tmp_path / "h.json")
    monthly = {"title": "정기검색", "date": D(2026, 12, 10), "task": {"id": "a1"}, "board": "일정표"}
    home = {"title": "209-1006 홍ㅇ동 계약", "label": "계약 체결기한", "date": D(2026, 12, 2), "task": {},
            "board": "예비입주자 관리", "rec": {"동": "209", "호": "1006", "이름": "홍ㅇ동"}}
    assert [x["hidden"] for x in th.mark([monthly, home], p)] == [False, False]
    th.set_hidden(monthly, True, p, D(2026, 12, 3))
    th.set_hidden(home, True, p, D(2026, 12, 3))
    assert [x["hidden"] for x in th.mark([monthly, home], p)] == [True, True]
    assert "홍" not in open(p, encoding="utf-8").read()
    nxt = dict(monthly, date=D(2027, 1, 10))                      # 다음 달 일은 다시 나온다
    move = dict(home, label="입주기한", date=D(2027, 1, 2))          # 계약 → 입주도 새 일
    assert [x["hidden"] for x in th.mark([nxt, move], p)] == [False, False]
    th.set_hidden(home, False, p, D(2026, 12, 3))
    assert [x["hidden"] for x in th.mark([monthly, home], p)] == [True, False]
    th.set_hidden(nxt, True, p, D(2028, 6, 1))                     # 오래된 숨김은 정리
    assert len(th.load(p)) == 1
