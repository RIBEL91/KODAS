"""홈 '이달의 업무'에서 담당자가 ✕로 숨긴 일(사용자 요청 2026-12-03).

홈에서만 안 보일 뿐 일정표·예비입주자 기록은 그대로다. [모두 보기]에는 나오고 거기서 다시 보이게 할 수 있다.
한 일의 한 기한만 숨긴다: 매월 하는 일은 다음 달에, 기한이 바뀌거나 계약 → 입주로 넘어가면 다시 나온다.
저장: KODAS 데이터\\이달의업무_숨김.json {열쇠: 기한}. 이름은 넣지 않는다.
"""
import datetime as dt
import json
import os
import safe_io

STORE_NAME = "이달의업무_숨김.json"
KEEP_DAYS = 400               # 이보다 오래 지난 기한은 지운다(홈에 다시 나올 일이 없는 것)


def key_of(item: dict) -> str:
    rec = item.get("rec")
    who = f"{rec.get('동', '')}-{rec.get('호', '')}|{item.get('label', '')}" if rec is not None \
        else str(item["task"].get("id") or item["title"])
    return f"{item['board']}|{who}|{item['date'].isoformat()}"


def _path() -> str:
    import paths
    return os.path.join(paths.data_dir(), STORE_NAME)


def load(path: str = "") -> dict:
    try:
        with open(path or _path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def mark(items: list[dict], path: str = "") -> list[dict]:
    """항목마다 'hidden'(숨겼는지)을 적어 돌려준다."""
    got = load(path)
    for it in items:
        it["hidden"] = key_of(it) in got
    return items


def set_hidden(item: dict, on: bool, path: str = "", today: dt.date | None = None) -> None:
    path = path or _path()
    old = ((today or dt.date.today()) - dt.timedelta(days=KEEP_DAYS)).isoformat()
    data = {k: v for k, v in load(path).items() if str(v) >= old}
    if on:
        data[key_of(item)] = max(item["date"], today or dt.date.today()).isoformat()
    else:
        data.pop(key_of(item), None)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    safe_io.replace(tmp, path)
    item["hidden"] = on
