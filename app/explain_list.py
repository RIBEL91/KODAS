"""소명대상 명단 엑셀(홈넷 '자격검색 소명관리' 내려받기) → 소명 안내문(선택안)별 수신자 엑셀.

엑셀 모양(첫 시트)
- 1줄: 묶음 제목 — 주택(P) · 소득(R) · 총자산(W) · 자동차(Y) (병합 칸이라 왼쪽 첫 칸에만 글자)
- 2줄: 칸 제목 — 각 묶음 아래 '소명대상', 그리고 동 · 호 · 세대주명 · 단지/지자체
- 3줄부터: 한 세대 한 줄. 소명대상 칸이 1이면 그 묶음의 소명대상자

나누기
- 주택소유 안내문: 주택 소명대상(1)인 세대
- 소득·자산 안내문: 소득·총자산·자동차 중 하나라도 소명대상인 세대 — 여럿이어도 한 세대 1건
  (주택+소득 같은 세대는 두 안내문에 1건씩 들어간다)

엑셀에서 고치고 아직 저장하지 않았을 수 있어, 그 파일이 엑셀에 열려 있으면 열린 화면의 값을 읽는다.
"""
import os
import re
from dataclasses import dataclass, field

import roster

GROUPS = ("주택", "소득", "총자산", "자동차")
HOUSE = "주택"
MONEY = ("소득", "총자산", "자동차")
TARGET = "소명대상"
NAME_COLS = ("세대주명", "세대주", "계약자", "계약자명", "이름", "성명")
COMPLEX_COLS = ("단지/지자체", "단지명", "단지")


@dataclass
class Household:
    no: str
    name: str
    dong: str = ""
    ho: str = ""
    complex: str = ""
    flags: set = field(default_factory=set)

    def receiver(self, prefix: str = "") -> str:
        """홈넷 수기입력 한 줄: '광주양림2 204동 502호 홍길동 귀하'."""
        where = " ".join(x for x in (self.complex or prefix,
                                     roster._unit(self.dong, "동"), roster._unit(self.ho, "호")) if x)
        return f"{where} {self.name} 귀하".strip()


def _norm(v) -> str:
    return re.sub(r"\s+", "", roster._cell(v))


def kind_of(option_name: str) -> str:
    """선택안 이름 → 넣을 명단: '주택' / '소득자산' / ''(엑셀로 나누지 않음)."""
    if "중복입주" in option_name or "상속" in option_name:
        return ""
    if "주택소유" in option_name:
        return "주택"
    if "소득" in option_name or "자산" in option_name or "범정부" in option_name:
        return "소득자산"
    return ""


# ---------------- 읽기 ----------------
def _open_in_excel(path: str):
    """그 파일이 엑셀에 열려 있으면 열린 통합문서(없으면 None). 열려 있지 않은 파일은 새로 열지 않는다."""
    try:
        import pythoncom
        import win32com.client
    except ImportError:
        return None
    want = os.path.normcase(os.path.abspath(path))
    try:
        rot = pythoncom.GetRunningObjectTable()
        ctx = pythoncom.CreateBindCtx(0)
        for m in rot.EnumRunning():
            try:
                name = m.GetDisplayName(ctx, None)
            except Exception:
                continue
            if os.path.normcase(name) == want:
                return win32com.client.GetObject(name)
    except Exception:
        return None
    return None


def open_workbooks() -> list[str]:
    """지금 엑셀에 열려 있는 파일 경로들."""
    try:
        import pythoncom
    except ImportError:
        return []
    out = []
    try:
        rot = pythoncom.GetRunningObjectTable()
        ctx = pythoncom.CreateBindCtx(0)
        for m in rot.EnumRunning():
            try:
                name = m.GetDisplayName(ctx, None)
            except Exception:
                continue
            if name.lower().endswith((".xlsx", ".xlsm", ".xls")) and os.path.isfile(name):
                out.append(name)
    except Exception:
        pass
    return out


def _rows(path: str) -> tuple[list[list], bool]:
    """(첫 시트의 줄들, 열린 엑셀에서 읽었는지)."""
    wb = _open_in_excel(path)
    if wb is not None:
        try:
            v = wb.Worksheets(1).UsedRange
            r0, c0 = v.Row, v.Column
            vals = v.Value
            if not isinstance(vals, tuple):
                vals = ((vals,),)
            rows = [[] for _ in range(r0 - 1)]
            for row in vals:
                rows.append([None] * (c0 - 1) + list(row))
            return rows, True
        except Exception:
            pass
    ext = os.path.splitext(path)[1].lower()
    if ext == ".xls":
        return roster._rows_xls(path), False
    if ext == ".csv":
        return roster._rows_csv(path), False
    return roster._rows_xlsx(path), False


def is_explain_list(path: str) -> bool:
    try:
        rows, _ = _rows(path)
    except Exception:
        return False
    return any(sum(_norm(c) == TARGET for c in r) >= 2 for r in rows[:10])


def parse(rows: list[list]) -> list[Household]:
    hi = next((i for i, r in enumerate(rows[:10]) if sum(_norm(c) == TARGET for c in r) >= 1), None)
    if hi is None or hi == 0:
        raise ValueError("'소명대상' 칸을 찾지 못했습니다. 홈넷 자격검색 소명관리에서 받은 엑셀인지 확인해 주세요.")
    head, top = [_norm(c) for c in rows[hi]], [_norm(c) for c in rows[hi - 1]]
    width = max(len(head), len(top))
    head += [""] * (width - len(head))
    top += [""] * (width - len(top))
    # 소명대상 칸마다 위 줄(병합 제목)에서 왼쪽으로 가장 가까운 묶음 이름
    targets = {}
    for c, h in enumerate(head):
        if h != TARGET:
            continue
        g = next((top[k] for k in range(c, -1, -1) if top[k]), "")
        if g in GROUPS:
            targets[c] = g
    if not targets:
        raise ValueError("주택·소득·총자산·자동차 아래 '소명대상' 칸을 찾지 못했습니다.")

    def find(names):
        for n in names:
            for c in range(width):
                if head[c] == n or (top[c] == n and not head[c]):
                    return c
        return None

    name_c, dong_c, ho_c = find(NAME_COLS), find(("동",)), find(("호", "호수"))
    cx_c, no_c = find(COMPLEX_COLS), find(("순번",))
    if name_c is None:
        raise ValueError("세대주명(이름) 칸을 찾지 못했습니다.")
    out = []
    for r in rows[hi + 1:]:
        r = list(r) + [None] * (width - len(r))
        name = roster._cell(r[name_c])
        if not name:
            continue
        flags = set()
        for c, g in targets.items():
            v = roster._cell(r[c])
            if v and v not in ("0", "N", "-"):
                flags.add(g)
        out.append(Household(no=roster._cell(r[no_c]) if no_c is not None else str(len(out) + 1), name=name,
                             dong=roster._cell(r[dong_c]) if dong_c is not None else "",
                             ho=roster._cell(r[ho_c]) if ho_c is not None else "",
                             complex=roster._cell(r[cx_c]) if cx_c is not None else "", flags=flags))
    return out


def load(path: str) -> tuple[list[Household], bool]:
    rows, live = _rows(path)
    return parse(rows), live


def split(people: list[Household]) -> dict[str, list[Household]]:
    return {"주택": [p for p in people if HOUSE in p.flags],
            "소득자산": [p for p in people if p.flags & set(MONEY)]}


def assign(options: list[str], picked: list[str], available: set, people: list[Household]) -> dict:
    """선택안마다 넣을 세대와 새 체크 목록.

    - 주택소유 안내문 ← 주택 소명대상, 소득·자산 안내문 ← 소득·총자산·자동차 소명대상(한 세대 1건)
    - 소득·자산 안내문이 여럿(소득기준 초과 / 재계약기준 초과)이면 이미 체크한 것, 없으면 첫 번째에 넣는다
    - 중복입주·상속 같은 안내문은 건드리지 않는다(체크는 그대로, 엑셀은 직접 고르기)
    - 넣을 세대가 없는 안내문은 체크를 푼다
    돌려주는 값: {"fill": {안내문: [세대]}, "pick": [체크할 안내문(원래 순서)]}"""
    groups = split(people)
    money = [n for n in options if kind_of(n) == "소득자산" and n in available]
    money_use = [n for n in money if n in picked] or money[:1]
    fill, pick = {}, []
    for name in options:
        kind = kind_of(name)
        if not kind or name not in available or (kind == "소득자산" and name not in money_use):
            if name in picked:
                pick.append(name)
            continue
        fill[name] = groups[kind]
        if groups[kind]:
            pick.append(name)
    return {"fill": fill, "pick": pick}


def table_counts(people: list[Household], total=None) -> dict[str, str]:
    """내부결재 표 값: {'소명_주택': '2', '제외_주택': '3', …}.
    소명대상이 0이면 '-'. 소명제외(ⓑ)는 자격검색 세대수(ⓐ, total) − 소명대상(ⓒ) — ⓐ를 모르면 넣지 않는다."""
    try:
        a = int(float(str(total).replace(",", ""))) if total not in (None, "") else None
    except ValueError:
        a = None
    out = {}
    for g in GROUPS:
        c = sum(g in p.flags for p in people)
        out["소명_" + g] = str(c) if c else "-"
        if a is not None:
            out["제외_" + g] = str(max(a - c, 0))
    return out


def write_upload(people: list[Household], path: str, prefix: str = "") -> str:
    """홈넷 [업로드]용 엑셀: 첫 시트 첫 열에 수신자 한 줄씩."""
    from openpyxl import Workbook
    os.makedirs(os.path.dirname(path), exist_ok=True)
    wb = Workbook()
    for p in people:
        wb.active.append([p.receiver(prefix)])
    wb.save(path)
    return path


def nums(people: list[Household]) -> str:
    return ", ".join(f"{p.no}번" for p in people) or "없음"
