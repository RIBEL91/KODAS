"""갱신계약 자격검색 소명결과(WISE 자격검증 소명결과 엑셀) → '붙임 자격검색 소명 결과.xlsx'.

원본 표(순번·요청세대·소명결과·주택·소득·총자산·자동차)를 그대로 두고 맨 오른쪽에 '비고' 칸을 붙여
세대마다 초과 여부를 적은 뒤 열기 암호(981101)를 걸어 저장한다. 세는 수는 14번 공문 표에 들어간다.
(사용자 요청 2026-12-07)

부적격 세대(사용자 지정 2026-12-08): 유주택 · 소득 150% 초과 · 총자산 초과 · 자동차 초과(최초계약 2024. 1. 5. 이후)
  화면 [부적격자 계약만료 통보] 목록에서 고른 세대(2회차 초과) = 퇴거안내(해지 안내문 2안~, 공문 표 퇴거),
  고르지 않은 세대 = 최초 1회 퇴거유예(공문 표 유예). 유주택은 언제나 퇴거안내.
비고 예: '소득 또는 총자산 2회 초과 퇴거안내' · '총자산 최초1회 초과 퇴거유예' · '주택소유 퇴거안내'
  - 소득 100~150% 초과는 적격('소득 104% 초과'), 자동차 법개정 이전 계약자는 '자동차가액 초과 퇴거유예(법개정 이전 계약자)'

개인정보(이름·동호)는 엑셀 안에만 있고 KODAS에는 세는 수만 남는다(파일은 pii_guard 임시 폴더).
"""
from __future__ import annotations

import datetime as dt
import math
import re
from dataclasses import dataclass, field

ATTACH_NAME = "붙임 자격검색 소명 결과"
INC_DEFER_PCT = 150                   # 소득이 기준의 150%를 넘으면 유예(그 아래 초과는 적격)
CAR_CUTOFF = dt.date(2024, 1, 5)      # 이날(포함) 이후 최초계약자는 자동차가액 초과 → 퇴거대상
NOTE_HEAD = "비고"

EVICT, DEFER = "퇴거안내", "최초1회 초과 퇴거유예"
INC_TOT_EVICT = "소득 또는 총자산 2회 초과 퇴거안내"      # 고른 세대(2회차)의 소득·총자산 비고(사용자 2026-12-08)
CAR_OLD_NOTE = "자동차가액 초과 퇴거유예(법개정 이전 계약자)"


def is_result_attach(name: str) -> bool:
    return re.sub(r"\s", "", name or "") == re.sub(r"\s", "", ATTACH_NAME)


def _key(v) -> str:
    return re.sub(r"\s", "", str(v or ""))


def _num(v) -> float:
    if v in (None, ""):
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    s = re.sub(r"[^\d.\-]", "", str(v))
    try:
        return float(s) if s not in ("", "-", ".") else 0.0
    except ValueError:
        return 0.0


def _flag(v) -> bool:
    s = str(v if v is not None else "").strip().upper()
    return s in ("1", "1.0", "Y", "O", "대상")


def _date(v):
    if v in (None, ""):
        return None
    if hasattr(v, "year") and hasattr(v, "month"):
        return dt.date(v.year, v.month, getattr(v, "day", 1) or 1)
    if isinstance(v, (int, float)) and 20000 < v < 80000:          # 엑셀 날짜 일련번호
        return dt.date(1899, 12, 30) + dt.timedelta(days=int(v))
    m = re.search(r"(\d{4})\D+(\d{1,2})\D+(\d{1,2})", str(v))
    return dt.date(int(m[1]), int(m[2]), int(m[3])) if m else None


@dataclass
class Columns:
    head_rows: int = 3
    first: int = 0          # 최초계약일
    start: int = -1         # 갱신계약시작일(하루 전 = 계약만료일)
    result: int = 0         # 검증결과(적격·부적격)
    receipt: int = -1       # 소명접수번호(적힌 세대 = 소명요청)
    complex: int = -1       # 단지/지자체
    dong: int = -1
    ho: int = -1
    house_flag: int = 0
    house_own: int = 0
    inc_flag: int = 0
    inc_base: int = 0
    inc_amt: int = 0
    tot_flag: int = 0
    tot_base: int = 0
    tot_amt: int = 0
    car_flag: int = 0
    car_base: int = 0
    car_amt: int = 0
    note: int = -1          # 이미 '비고' 칸이 있으면 그 칸(없으면 -1 → 맨 오른쪽에 붙인다)
    width: int = 0


def find_columns(rows: list[list]) -> Columns:
    """머리글 세 줄(1: 묶음 이름, 2: 칸 이름, 3: 아래 칸 이름)에서 칸 자리(0부터)를 찾는다."""
    if len(rows) < 3:
        raise ValueError("자격검증 소명결과 엑셀이 아닙니다(머리글이 없습니다).")
    width = max(len(r) for r in rows[:3])
    group, cur = [], ""
    for c in range(width):
        v = _key(rows[0][c] if c < len(rows[0]) else "")
        if v:
            cur = v
        group.append(cur)
    lab = [_key(rows[1][c] if c < len(rows[1]) else "") for c in range(width)]
    sub = [_key(rows[2][c] if c < len(rows[2]) else "") for c in range(width)]

    def find(g, *names, row=None):
        row = row or lab
        for c in range(width):
            if (g is None or group[c] == g) and row[c] in names:
                return c
        return -1

    col = Columns(width=width)
    col.first = find(None, "최초계약일", row=sub)
    col.start = find(None, "갱신계약시작일", row=sub)
    col.result = find(None, "검증결과")
    col.receipt = find(None, "소명접수번호")
    col.complex, col.dong, col.ho = find(None, "단지/지자체"), find(None, "동"), find(None, "호")
    col.house_flag, col.house_own = find("주택", "소명대상"), find("주택", "주택소유여부")
    col.inc_flag, col.inc_base, col.inc_amt = find("소득", "소명대상"), find("소득", "기준금액"), find("소득", "소득금액")
    col.tot_flag, col.tot_base, col.tot_amt = (find("총자산", "소명대상"), find("총자산", "기준가액"),
                                               find("총자산", "총자산가액"))
    col.car_flag, col.car_base, col.car_amt = (find("자동차", "소명대상"), find("자동차", "기준가액"),
                                               find("자동차", "자동차가액"))
    col.note = next((c for c in range(width) if lab[c] == NOTE_HEAD or _key(rows[0][c] if c < len(rows[0]) else "")
                     == NOTE_HEAD), -1)
    need = {"검증결과": col.result, "소득 기준금액": col.inc_base, "소득금액": col.inc_amt,
            "총자산 기준가액": col.tot_base, "총자산가액": col.tot_amt,
            "자동차 기준가액": col.car_base, "자동차가액": col.car_amt}
    miss = [k for k, v in need.items() if v < 0]
    if miss:
        raise ValueError("자격검증 소명결과 엑셀이 아닙니다(찾지 못한 칸: " + ", ".join(miss) + ").\n"
                         "WISE 자격검증 소명결과를 엑셀로 내려받은 파일을 넣어 주세요.")
    return col


@dataclass
class Household:
    start: int                       # 첫 줄(0부터)
    end: int                         # 마지막 줄(포함)
    flags: dict = field(default_factory=dict)        # 'house','inc','tot','car' → 소명대상
    over: dict = field(default_factory=dict)         # 'inc','tot','car' → 초과
    car_evict: bool = False          # 자동차 초과이고 최초계약이 법개정(2024. 1. 5.) 이후
    evict: bool = False              # 화면에서 고름(2회차 초과 → 퇴거안내). 유주택은 언제나 퇴거안내
    first_date: object = None        # 최초계약일(date)
    inc_defer: bool = False          # 소득 150% 초과
    house_own: bool = False
    requested: bool = False          # 소명접수번호가 적혀 있음 → 소명요청 1건
    amounts: dict = field(default_factory=dict)      # 'inc','tot','car' → (금액, 기준)
    start_date: object = None        # 갱신계약시작일(date)
    no: str = ""
    complex: str = ""
    dong: str = ""
    ho: str = ""

    @property
    def evict_reasons(self) -> list[str]:
        """부적격 이유: 주택소유 Y · 소득 150% 초과 · 총자산 초과 · 자동차 초과(법개정 이후 계약)."""
        out = []
        if self.house_own:
            out.append("주택소유")
        if self.inc_defer:
            out.append("소득기준 150% 초과")
        if self.over.get("tot"):
            out.append("총자산 초과")
        if self.over.get("car") and self.car_evict:
            out.append("자동차가액 초과")
        return out

    @property
    def unfit(self) -> bool:
        return bool(self.evict_reasons)

    @property
    def evicted(self) -> bool:
        """퇴거안내를 보내는 세대: 유주택이거나, 부적격이고 화면에서 고름."""
        return self.house_own or (self.unfit and self.evict)

    @property
    def notes(self) -> list[str]:
        """엑셀 비고 줄들."""
        out = []
        if self.house_own:
            out.append("주택소유 " + EVICT)
        if self.over.get("inc") and not (self.inc_defer and self.evicted):
            a, b = self.amounts["inc"]
            p = pct_text(a, b)
            out.append(f"소득 {p} {DEFER}" if self.inc_defer else f"소득 {p} 초과")
        if self.over.get("tot") and not self.evicted:
            out.append("총자산 " + DEFER)
        if self.evicted and (self.inc_defer or self.over.get("tot")):   # 소득 150% 초과·총자산 초과 2회차: 한 줄로
            out.append(INC_TOT_EVICT)
        if self.over.get("car"):
            if self.first_date is None:
                out.append("자동차가액 초과(최초계약일 확인 필요)")
            elif not self.car_evict:
                out.append(CAR_OLD_NOTE)
            else:
                out.append("자동차가액 초과 " + EVICT if self.evicted else "자동차가액 " + DEFER)
        return out

    @property
    def evict_kind(self) -> str:
        """해지 안내문 종류(한 세대 한 장): '주택' > '소득총자산' > '자동차'. 대상이 아니면 ''."""
        if self.house_own:
            return "주택"
        if self.inc_defer or self.over.get("tot"):
            return "소득총자산"
        if self.over.get("car"):
            return "자동차"
        return ""

    def over_text(self) -> str:
        """안내문 본문의 초과 내용(그 세대 값). 예: '소득금액 9,250,000원(기준금액 6,161,541원의 150% 초과)'"""
        parts = []
        kind = self.evict_kind
        if kind == "소득총자산":
            if self.inc_defer:
                a, b = self.amounts["inc"]
                parts.append(f"소득금액 {a:,.0f}원(기준금액 {b:,.0f}원의 {pct_text(a, b)})")
            if self.over.get("tot"):
                a, b = self.amounts["tot"]
                parts.append(f"총자산가액 {a:,.0f}원(기준가액 {b:,.0f}원)")
        elif kind == "자동차":
            a, b = self.amounts["car"]
            parts.append(f"자동차가액 {a:,.0f}원(기준가액 {b:,.0f}원)")
        return "과 ".join(parts)


def pct_text(amount: float, base: float) -> str:
    p = amount / base * 100
    whole = math.floor(p)
    if whole <= 100 or whole == INC_DEFER_PCT:   # 100.4%·150.1%처럼 기준을 조금 넘은 것은 소수 한 자리
        return f"{math.floor(p * 10) / 10:g}%"
    return f"{whole}%"


def households(rows: list[list], col: Columns) -> list[Household]:
    """머리글 아래에서 순번(A칸)이 있는 줄마다 한 세대. 세대는 다음 순번 앞까지(보통 두 줄)."""
    starts = [r for r in range(col.head_rows, len(rows))
              if rows[r] and str(rows[r][0] if rows[r][0] is not None else "").strip() != ""]
    out = []
    for i, r in enumerate(starts):
        end = (starts[i + 1] - 1) if i + 1 < len(starts) else r
        if i + 1 == len(starts):                         # 마지막 세대: 결과 칸이 이어지는 줄까지
            while end + 1 < len(rows) and str(_cell(rows, end + 1, col.result)).strip() != "":
                end += 1
        out.append(judge(rows, r, end, col))
    return out


def _txt(v) -> str:
    s = str(v if v is not None else "").strip()
    return s[:-2] if s.endswith(".0") and s[:-2].isdigit() else s


def _cell(rows, r, c):
    if c < 0 or r >= len(rows) or c >= len(rows[r]):
        return None
    return rows[r][c]


def judge(rows, r: int, end: int, col: Columns) -> Household:
    h = Household(r, end)
    g = lambda c: _cell(rows, r, c)                       # noqa: E731
    h.flags = {"house": _flag(g(col.house_flag)), "inc": _flag(g(col.inc_flag)),
               "tot": _flag(g(col.tot_flag)), "car": _flag(g(col.car_flag))}
    h.no, h.complex, h.dong, h.ho = _txt(g(0)), _txt(g(col.complex)), _txt(g(col.dong)), _txt(g(col.ho))
    h.requested = str(g(col.receipt) if col.receipt >= 0 else "").strip() not in ("", "None", "0")
    h.house_own = str(g(col.house_own) or "").strip().upper() in ("Y", "유", "소유")
    inc_b, inc_a = _num(g(col.inc_base)), _num(g(col.inc_amt))
    tot_b, tot_a = _num(g(col.tot_base)), _num(g(col.tot_amt))
    car_b, car_a = _num(g(col.car_base)), _num(g(col.car_amt))
    h.start_date = _date(g(col.start)) if col.start >= 0 else None
    h.amounts = {"inc": (inc_a, inc_b), "tot": (tot_a, tot_b), "car": (car_a, car_b)}
    h.over = {"inc": inc_b > 0 and inc_a > inc_b, "tot": tot_b > 0 and tot_a > tot_b,
              "car": car_b > 0 and car_a > car_b}
    if h.over["inc"]:
        h.inc_defer = inc_a / inc_b * 100 > INC_DEFER_PCT
    h.first_date = _date(g(col.first))
    if h.over["car"]:
        h.car_evict = h.first_date is not None and h.first_date >= CAR_CUTOFF
    h.evict = h.car_evict                 # 처음 값: 법개정 이후 자동차 초과는 퇴거안내(화면에서 뺄 수 있음)
    return h


def counts(hs: list[Household]) -> dict[str, int]:
    """14번 공문 표에 넣을 수({기록:이름}).
    소명요청 건수: 소명접수번호가 적힌 세대를 구분(소명대상 1 또는 초과)별로 센다(사용자 요청 2026-12-07).
    결과: 그 구분 대상 세대 가운데 초과 없음=적격, 초과는 유예·퇴거."""
    c = {k: 0 for k in ("소명총계", "주택소명", "무주택", "유주택",
                        "소득소명", "총자산소명", "자동차소명",
                        "소득적격", "총자산적격", "자동차적격",
                        "소득유예", "총자산유예", "자동차유예",
                        "소득퇴거", "총자산퇴거", "자동차퇴거")}
    c["소명총계"] = len(hs)
    names = {"inc": "소득", "tot": "총자산", "car": "자동차"}
    for h in hs:
        if h.flags.get("house"):
            c["주택소명"] += h.requested
            c["유주택" if h.house_own else "무주택"] += 1
        for k, n in names.items():
            if not (h.flags.get(k) or h.over.get(k)):
                continue
            if h.requested:
                c[n + "소명"] += 1
            if not h.over.get(k) or (k == "inc" and not h.inc_defer):
                c[n + "적격"] += 1
            elif h.evicted and (k != "car" or h.car_evict):     # 고른 부적격 세대(2회차) · 유주택 → 퇴거
                c[n + "퇴거"] += 1
            else:
                c[n + "유예"] += 1
    return c


def summary(c: dict) -> str:
    return (f"세대 {c['소명총계']} · 소명대상 소득 {c['소득소명']} · 총자산 {c['총자산소명']} · 자동차 {c['자동차소명']}\n"
            f"유예: 소득(150% 초과) {c['소득유예']} · 총자산 {c['총자산유예']} · 자동차 {c['자동차유예']}\n"
            f"퇴거: 소득 {c['소득퇴거']} · 총자산 {c['총자산퇴거']} · 자동차 {c['자동차퇴거']}")


# ---------------- 엑셀(COM) ----------------

def _sheet_values(ws) -> list[list]:
    ur = ws.UsedRange
    last_r, last_c = ur.Row + ur.Rows.Count - 1, ur.Column + ur.Columns.Count - 1
    v = ws.Range(ws.Cells(1, 1), ws.Cells(last_r, last_c)).Value
    if not isinstance(v, tuple):
        v = ((v,),)
    return [list(r) for r in v]


def expiry_and_month(hs: list[Household]):
    """계약만료일 = 갱신계약시작일 하루 전(가장 많은 날), 갱신월 = 그 만료일의 달(1일).
    예: 시작일 2027-02-01 → 만료일 2027-01-31 → 2027년 1월 갱신. 못 찾으면 (None, None)."""
    from collections import Counter
    starts = Counter(h.start_date for h in hs if h.start_date)
    if not starts:
        return None, None
    end = starts.most_common(1)[0][0] - dt.timedelta(days=1)
    return end, end.replace(day=1)


def evict_targets(hs: list[Household]) -> list[Household]:
    """해지 안내문(2안~)을 보낼 세대: 유주택 + 화면에서 고른 부적격 세대."""
    return [h for h in hs if h.evicted]


def unfit_list(hs: list[Household]) -> list[Household]:
    """[부적격자 계약만료 통보] 고르는 목록: 부적격 세대(유주택은 고를 필요 없이 언제나 퇴거안내라 뺀다)."""
    return [h for h in hs if h.unfit and not h.house_own]


def key(h: Household) -> str:
    return f"{h.no}|{h.dong}|{h.ho}"


def evict_reason_text(hs: list[Household]) -> str:
    """해지 사유 글: 대상 세대들의 이유를 한 번씩(차례 고정)."""
    seen = {r for h in hs for r in h.evict_reasons}
    order = ["주택소유", "소득기준 150% 초과", "총자산 초과", "자동차가액 초과"]
    return "입주자격 부적격(" + ", ".join(r for r in order if r in seen) + ")" if seen else ""


def edit_book(book, evict: set | None = None) -> tuple[dict, list]:
    """열린 통합문서(첫 시트)에 비고 칸을 붙이고 세대마다 초과 여부를 적는다. 돌려주는 값: (counts(), 세대들).
    evict: 화면에서 고른 세대(key) — 주면 그 세대만 퇴거안내, 안 주면 처음 값."""
    ws = book.Worksheets(1)
    rows = _sheet_values(ws)
    col = find_columns(rows)
    hs = households(rows, col)
    if evict is not None:
        for h in hs:
            h.evict = key(h) in evict
    if not hs:
        raise ValueError("소명결과 엑셀에 세대 줄이 없습니다.")
    nc = (col.note if col.note >= 0 else col.width) + 1           # 엑셀 칸 번호(1부터)
    ref = col.width                                                # 맨 오른쪽 칸(서식 본보기)
    if col.note < 0:
        head = ws.Range(ws.Cells(1, nc), ws.Cells(col.head_rows, nc))
        head.Merge()
        head.Value = NOTE_HEAD
        _like(head, ws.Cells(2, ref))
        ws.Columns(nc).ColumnWidth = 21
    for h in hs:
        rng = ws.Range(ws.Cells(h.start + 1, nc), ws.Cells(h.end + 1, nc))
        if h.end > h.start:
            rng.Merge()
        _like(rng, ws.Cells(h.start + 1, ref))
        rng.WrapText = True
        rng.Cells(1, 1).NumberFormat = "@"
        rng.Cells(1, 1).Value = "\n".join(h.notes)
    return counts(hs), hs


def _like(rng, model):
    """본보기 칸과 같은 글꼴·바탕·가운데 맞춤·테두리."""
    try:
        rng.Font.Name = model.Font.Name
        rng.Font.Size = model.Font.Size
        rng.Interior.Color = model.Interior.Color
    except Exception:
        pass
    rng.HorizontalAlignment = -4108          # 가운데
    rng.VerticalAlignment = -4108
    for edge in (7, 8, 9, 10):              # 왼·위·아래·오른쪽 테두리
        try:
            b = rng.Borders(edge)
            b.LineStyle = 1
            b.Weight = 2
        except Exception:
            pass


def make(source: str, folder: str, name: str = ATTACH_NAME, evict: set | None = None) -> tuple[str, dict, list]:
    """소명결과 엑셀 → 비고를 적고 암호를 건 '붙임 자격검색 소명 결과.xlsx'. 돌려주는 값: (경로, counts, 세대들)."""
    import renewal_targets
    got: dict = {}
    hs: list = []

    def edit(book):
        c, found = edit_book(book, evict)
        got.update(c)
        hs.extend(found)
    out = renewal_targets.make_attachment(source, None, folder, name=name, edit=edit)
    return out, got, hs
