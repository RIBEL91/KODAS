"""갱신계약 완료처리 엑셀(WISE '갱신계약완료처리' 내려받기) → 완료 보고 표 세대수 · 미갱신 촉구 안내문 수신자.

엑셀 모양(첫 시트)
- 4줄: 칸 제목 — 순번 · 갱신계약일 · 진행상태 · 계약방법 · … · 계약정보(묶음)
- 5줄: 아래 칸 제목 — 계약정보 아래 단지 · 동 · 호 · 형별 · 계약자성명 …
- 6줄부터: 한 세대 한 줄

세기
- 자동 / 서면: 계약방법이 '자동갱신'인 세대 / 그 밖(서면계약 등) 세대
- 갱신완료: 진행상태가 '갱신계약완료'인 세대
- 미갱신 촉구 안내문 수신자: 진행상태가 '갱신계약완료'가 아닌 나머지 세대 전부

엑셀에 열려 있으면 열린 화면의 값(저장 안 한 값까지)을 읽는다. 명단은 메모리에만 둔다(개인정보 원칙).
"""
import re
from dataclasses import dataclass

import explain_list
import roster

STATUS, METHOD = "진행상태", "계약방법"
DONE = "갱신계약완료"
AUTO = "자동갱신"
NAME_COLS = ("계약자성명", "계약자", "계약자명", "성명")


@dataclass
class Row:
    status: str
    method: str
    house: explain_list.Household


def _norm(v) -> str:
    return re.sub(r"\s+", "", roster._cell(v))


def _head(rows: list[list]):
    """(칸 제목 줄 번호, 아래 칸 제목 줄 번호)"""
    for i, r in enumerate(rows[:12]):
        cells = [_norm(c) for c in r]
        if STATUS in cells and METHOD in cells:
            return i, i + 1
    return None, None


def is_renewal_done(path: str) -> bool:
    try:
        rows, _ = explain_list._rows(path)
    except Exception:
        return False
    return _head(rows)[0] is not None


def parse(rows: list[list]) -> list[Row]:
    hi, si = _head(rows)
    if hi is None:
        raise ValueError("'진행상태'·'계약방법' 칸을 찾지 못했습니다. WISE 갱신계약완료처리에서 받은 엑셀인지 확인해 주세요.")
    top = [_norm(c) for c in rows[hi]]
    sub = [_norm(c) for c in rows[si]] if si < len(rows) else []
    width = max(len(top), len(sub))
    top += [""] * (width - len(top))
    sub += [""] * (width - len(sub))

    def find(names, prefer_sub=True):
        for n in names:
            for c in range(width):
                if (sub[c] == n) if prefer_sub else (top[c] == n):
                    return c
        for n in names:
            for c in range(width):
                if top[c] == n or sub[c] == n:
                    return c
        return None

    st_c, me_c = top.index(STATUS), top.index(METHOD)
    name_c, dong_c, ho_c = find(NAME_COLS), find(("동",)), find(("호",))
    cx_c, no_c = find(("단지",)), find(("순번",), prefer_sub=False)
    if name_c is None or dong_c is None or ho_c is None:
        raise ValueError("계약자성명·동·호 칸을 찾지 못했습니다.")
    out = []
    for r in rows[si + 1:]:
        r = list(r) + [None] * (width - len(r))
        name = roster._cell(r[name_c])
        status = _norm(r[st_c])
        if not name or not status:
            continue
        no = roster._cell(r[no_c]) if no_c is not None else ""
        no = re.sub(r"\.0$", "", no) or str(len(out) + 1)
        out.append(Row(status=status, method=_norm(r[me_c]),
                       house=explain_list.Household(no=no, name=name, dong=roster._cell(r[dong_c]),
                                                    ho=roster._cell(r[ho_c]),
                                                    complex=roster._cell(r[cx_c]) if cx_c is not None else "")))
    return out


def load(path: str) -> tuple[list[Row], bool]:
    rows, live = explain_list._rows(path)
    return parse(rows), live


def counts(rows: list[Row]) -> dict[str, str]:
    """완료 보고 표 입력칸 값: 자동 · 서면 · 갱신완료."""
    auto = sum(r.method == AUTO for r in rows)
    return {"자동": str(auto), "서면": str(len(rows) - auto), "갱신완료": str(sum(r.status == DONE for r in rows))}


def pending(rows: list[Row]) -> list[explain_list.Household]:
    """미갱신 촉구 안내문 수신자: 갱신완료 세대를 뺀 나머지 전부."""
    return [r.house for r in rows if r.status != DONE]
