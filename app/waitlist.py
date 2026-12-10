"""예비입주자 관리 — 해약 세대에 예비자를 안내하고 계약·입주까지 적는 표의 자료(사용자 요청 2026-12-03).

칸은 관계철 엑셀 '해약 및 계약안내' 시트와 같다. 저장: KODAS 데이터\\예비입주자.json
개인정보: 화면에는 이름을 다 보이되(사용자 요청 2026-12-03), 파일에는 가린 이름(남ㅇ순)과 이 PC에서만 풀리는 암호로 저장한다.
다른 PC로 옮기면 가린 이름으로 보인다. 비고의 전화번호·주민번호는 가리고, 현관 비밀번호는 적지 않도록 묻고 엑셀에서 가져올 때는 뺀다.
"""
import calendar
import datetime as dt
import json
import os
import safe_io
import re
from dataclasses import dataclass

import verify_log as vl
from doc_template import mask_name

STORE_NAME = "예비입주자.json"
NOTICE_DAYS = 14                  # 계약 체결기한 = 계약 안내일 + 14일(엑셀에서 가장 많은 간격)
RED, DONE = "빨강", "완료"         # 칸이 아닌 줄 표시: 공사·보류(빨간 줄), 끝난 줄


@dataclass(frozen=True)
class Col:
    key: str
    kind: str                     # type(평형 목록) · text · date · check(담당자 확인 목록)
    width: int
    head: str = ""                # 화면 제목(두 줄)


COLS = (
    Col("평형", "type", 66), Col("전용면적", "text", 70), Col("동", "text", 54), Col("호", "text", 58),
    Col("해약일", "date", 92), Col("명도일", "date", 92), Col("예비자 순번", "text", 64, "예비자\n순번"),
    Col("이름", "text", 78), Col("예비자 전화안내일", "date", 92, "예비자 전화\n안내일"),
    Col("공사신청일", "date", 92), Col("계약 안내일", "date", 92), Col("계약 체결기한", "date", 92, "계약\n체결기한"),
    Col("계약일", "date", 92), Col("입주일", "date", 92), Col("담당자 확인", "check", 150), Col("비고", "text", 170),
)
KEYS = tuple(c.key for c in COLS)
NAME, SECRET = "이름", "이름암호"
CHECK, MOVED = "담당자 확인", "입주완료"      # 예전 '전입' 칸(사용자 요청 2026-12-03)
CHECKS = {MOVED: "", "보수공사 지연": "보수공사 지연", "잔금만 납부 입주지연": "잔금만 납부",
          "잔금 미납 입주지연": "잔금 미납"}          # 고를 것 → 홈 '이달의 업무'에 보일 짧은 이유
OLD_MOVED, MOVED_DAY = "전입", "전입일"         # 예전 칸에 적은 날짜는 '전입일'로 남겨 둔다(화면에는 없음)
SPLIT = KEYS.index("공사신청일")     # 이 칸 앞에 굵은 세로줄(왼쪽: 해약·예비자 / 오른쪽: 계약·입주)

RE_PHONE = re.compile(r"(?<!\d)01[016789][-. ]?\d{3,4}[-. ]?\d{4}(?!\d)")
RE_RRN = re.compile(r"(?<!\d)(\d{6})[-\s]?[1-8]\d{6}(?!\d)")
RE_DOOR = re.compile(r"(?:현관|도어락|문)?\s*(?:비밀\s*번호|비번)\s*(?:은|는|:|=)?\s*[\d*#]{3,}\s*[,·/]?\s*")


# ---------------- 개인정보 ----------------
def has_door_code(text) -> bool:
    return bool(RE_DOOR.search(str(text or "")))


def drop_door_code(text) -> str:
    return RE_DOOR.sub("", str(text or "")).strip(" ,·/")


def clean(key: str, value):
    """적은 값을 다듬는다: 비고의 전화번호·주민번호는 가리고 평형은 한 모양으로."""
    if key == NAME:
        return str(value or "").strip()
    if key == "평형":
        return type_name(value)
    if key == "비고":
        return RE_RRN.sub(r"\1-*******", RE_PHONE.sub("010-****-****", str(value or "").strip()))
    return value


def seal(rec: dict) -> dict:
    """파일에 적을 줄: 이름은 가린 글자와 암호(이 PC에서만 풀림)로 나눈다. 암호를 만들 수 없으면 가린 이름만."""
    out = dict(rec)
    name = str(out.get(NAME) or "")
    masked = mask_name(name)
    if not name or name != masked:
        out.pop(SECRET, None)                 # 새로 적은 이름(또는 지움): 예전 암호는 버린다
    if name != masked:
        try:
            from app_config import encrypt
            out[SECRET] = encrypt(name)
        except Exception:
            pass
    out[NAME] = masked
    return out


def unseal(rec: dict) -> dict:
    """파일에서 읽은 줄: 암호를 풀어 이름을 되살린다. 다른 PC라 못 풀면 가린 이름 그대로(암호는 남겨 둔다)."""
    if rec.get(SECRET):
        try:
            from app_config import decrypt
            name = decrypt(rec[SECRET])
        except Exception:
            name = ""
        if name and mask_name(name) == rec.get(NAME):
            rec[NAME] = name
            rec.pop(SECRET)
    return rec


def fill_names(rows: list[dict], source: list[dict]) -> int:
    """가려진 이름(남ㅇ순)을 엑셀 줄의 이름으로 채운다. 동·호와 가린 이름이 같은 짝이 하나일 때만. 채운 수."""
    n = 0
    for r in rows:
        name = str(r.get(NAME) or "")
        if not name or mask_name(name) != name:
            continue
        hit = {s[NAME] for s in source if all(str(s.get(k) or "") == str(r.get(k) or "") for k in ("동", "호"))
               and mask_name(s[NAME]) == name and s[NAME] != name}
        if len(hit) == 1:
            r[NAME] = hit.pop()
            n += 1
    return n


# ---------------- 날짜·상태 ----------------
def add_month(d: dt.date) -> dt.date:
    y, m = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
    return dt.date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def is_date(v) -> bool:
    return isinstance(v, dt.date)


def quick_date(text: str, today: dt.date | None = None):
    """숫자만 쳐도 올해 날짜로: 124 → 12월 4일, 1204 → 12월 4일, 315 → 3월 15일(사용자 요청 2026-12-04).
    세 자리는 앞 두 자리가 10~12월이면 그달로 먼저 읽는다(1월 24일은 0124). 261204·20261204도 읽는다. 나머지는 parse_date."""
    s = str(text or "").strip()
    if not re.fullmatch(r"[0-9]{2,4}|[0-9]{6}|[0-9]{8}", s):
        return vl.parse_date(s, today)
    year, md = (today or dt.date.today()).year, s
    if len(s) >= 6:
        year, md = int(s[:-4]) + (2000 if len(s) == 6 else 0), s[-4:]
    for cut in ((2, 1) if len(md) == 3 else (len(md) // 2,)):
        try:
            return dt.date(year, int(md[:cut]), int(md[cut:]))
        except ValueError:
            pass
    return s


def set_value(rec: dict, key: str, value) -> list[str]:
    """칸 하나를 고친다. 이어지는 칸이 비어 있으면 채운다. 돌려주는 값: 자동으로 채운 칸 이름."""
    rec[key] = clean(key, value)
    auto = []

    def put(k, v):
        if v and not rec.get(k):
            rec[k] = v
            auto.append(k)
    if key == "평형":
        m = re.match(r"\d+", str(value or ""))
        put("전용면적", m.group(0) if m else "")
    elif key == "계약 안내일" and is_date(value):
        put("계약 체결기한", value + dt.timedelta(days=NOTICE_DAYS))
    elif key == "계약일" and is_date(value):
        put("입주일", add_month(value))
    return auto


def is_done(rec: dict) -> bool:
    return bool(rec.get(DONE) or rec.get(CHECK) == MOVED)


def from_old(rec: dict) -> dict:
    """예전 '전입' 칸이 채워진 줄 → 담당자 확인 '입주완료'."""
    old = rec.pop(OLD_MOVED, "")
    if old:
        rec[MOVED_DAY] = old
        rec[CHECK] = rec.get(CHECK) or MOVED
    return rec


def is_blank(rec: dict) -> bool:
    return not any(rec.get(k) for k in KEYS if k not in ("평형", "전용면적"))


def next_cell(rec: dict, today: dt.date | None = None) -> str:
    """노란 칸: 지금 기다리는 다음 일. 안내했으면 계약일, 계약했으면 입주일(입주일이 지나면 없음)."""
    today = today or dt.date.today()
    if is_done(rec) or rec.get(RED):
        return ""
    if rec.get("계약일"):
        d = rec.get("입주일")
        return "입주일" if not d or (is_date(d) and d >= today) else ""
    return "계약일" if rec.get("계약 안내일") else ""


CALL = "예비자 전화안내일"
STEPS = ((("해약일",), "명도일"), (("해약일",), CALL), ((CALL, "명도일"), "계약 안내일"))      # (적은 칸들, 다음 칸)


def hot_cells(rec: dict, today: dt.date | None = None) -> set[str]:
    """색칠할 칸(사용자 요청 2026-12-04): 해약일을 적으면 빈 명도일·예비자 전화안내일, 그 둘을 다 적으면 빈 계약 안내일.
    그다음은 next_cell(계약일·입주일)."""
    if is_done(rec) or rec.get(RED):
        return set()
    return {k for need, k in STEPS if all(map(rec.get, need)) and not rec.get(k)} | ({next_cell(rec, today)} - {""})


def overdue(rec: dict, today: dt.date | None = None) -> bool:
    """계약 체결기한이 지났는데 계약일이 비었는지."""
    d = rec.get("계약 체결기한")
    return bool(is_date(d) and d < (today or dt.date.today()) and not rec.get("계약일")
                and not is_done(rec) and not rec.get(RED))


BOARD = "예비입주자 관리"


def due_of(rec: dict) -> tuple | None:
    """그 세대에서 기다리는 일과 기한: ("계약", 체결기한) · ("입주", 입주기한) · 없으면 None.
    계약일이 비었으면 계약 체결기한(비었으면 안내일 + 14일), 계약했으면 입주일(비었으면 계약일 + 한 달)까지.
    담당자 확인에서 '입주완료'를 고르거나 완료로 보낼 때까지 남는다(지연이면 이유를 함께 보인다). 빨간 줄(공사·보류)은 뺀다."""
    if is_done(rec) or rec.get(RED):
        return None
    if rec.get("계약일"):
        d = rec.get("입주일") or (add_month(rec["계약일"]) if is_date(rec["계약일"]) else None)
        return ("입주", d) if is_date(d) else None
    d = rec.get("계약 체결기한")
    if not d and is_date(rec.get("계약 안내일")):
        d = rec["계약 안내일"] + dt.timedelta(days=NOTICE_DAYS)
    return ("계약", d) if is_date(d) else None


def month_due(rows: list[dict], today: dt.date | None = None) -> list[dict]:
    """[홈 → 이달의 업무]에 넣을 계약·입주 기한: 지난 것, 이번 달 것, 달이 넘어가도 7일 안인 것. 기한 빠른 순."""
    import work_schedule as ws
    today = today or dt.date.today()
    last = max(dt.date(today.year, today.month, calendar.monthrange(today.year, today.month)[1]),
               today + dt.timedelta(days=7))
    out = []
    for r in rows:
        due = due_of(r)
        if due is None or due[1] > last:
            continue
        what, d = due
        home = "-".join(str(r[k]) for k in ("동", "호") if r.get(k))
        why = CHECKS.get(r.get(CHECK), "") or what
        out.append({"title": " ".join(x for x in (home, r.get("이름"), why) if x), "date": d,
                    "label": "계약 체결기한" if what == "계약" else "입주기한", "urgency": ws.urgency(d, today),
                    "task": {}, "board": BOARD, "rec": r, "col": CHECK if r.get("입주일") and what == "입주" else what + "일"})
    out.sort(key=lambda x: x["date"])
    return out


def counts(rows: list[dict], today: dt.date | None = None) -> dict:
    live = [r for r in rows if not is_done(r) and not is_blank(r)]
    return {"진행": len(live), "계약 대기": sum(next_cell(r, today) == "계약일" for r in live),
            "입주 예정": sum(next_cell(r, today) == "입주일" for r in live),
            "기한 지남": sum(overdue(r, today) for r in live), "완료": sum(is_done(r) for r in rows)}


# ---------------- 줄 ----------------
def type_key(v) -> tuple:
    m = re.match(r"\s*(\d+)", str(v or ""))
    return (0, int(m.group(1)), str(v)) if m else (1, 0, str(v or ""))


def arrange(rows: list[dict]) -> None:
    """평형끼리 모은다(같은 평형 안의 차례는 그대로, 평형이 빈 줄은 맨 아래)."""
    rows.sort(key=lambda r: type_key(r.get("평형")))


def type_name(v) -> str:
    """'36'·'36.0' → '36형'(숫자만 적힌 평형을 한 가지 모양으로). 그 밖의 글자는 그대로."""
    s = str(v or "").strip()
    m = re.fullmatch(r"(\d+)(?:\.\d+)?(?:㎡)?", s)
    return f"{int(m.group(1))}형" if m else s


def type_choices(info: dict | None) -> list[str]:
    """고를 평형: 단지기본정보에 적은 평형만(36.72 → 36형). 적지 않았으면(처음·초기화 뒤) 빈 목록."""
    got = set()
    for k, v in (info or {}).items():
        m = re.match(r"\s*(\d+)", str(v or "")) if re.fullmatch(r"평형\d+", k) else None
        if m:
            got.add(f"{int(m.group(1))}형")
    return sorted(got, key=type_key)


def new_row(kind: str = "") -> dict:
    rec = {k: "" for k in KEYS}
    if kind:
        set_value(rec, "평형", kind)
    return rec


# ---------------- 저장 ----------------
def store_path() -> str:
    import paths
    return os.path.join(paths.data_dir(), STORE_NAME)


def load(path: str = "") -> list[dict]:
    """기록. 파일이 없으면 빈 목록. 깨진 파일은 덮어쓰지 않도록 오류를 그대로 올린다."""
    path = path or store_path()
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    return [unseal(from_old({k: clean(k, vl._dec(v)) for k, v in r.items()})) for r in raw.get("줄", []) if isinstance(r, dict)]


def save(rows: list[dict], path: str = "") -> None:
    path = path or store_path()
    out = [{k: vl._enc(clean(k, v)) for k, v in r.items() if v not in ("", None, False)}
           for r in map(seal, rows)]
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"줄": out}, f, ensure_ascii=False, indent=1)
    safe_io.replace(tmp, path)


def backup() -> str:
    """지금 기록을 백업 폴더에 복사해 둔다(없으면 '')."""
    import shutil
    import paths
    src = store_path()
    if not os.path.isfile(src):
        return ""
    dst = os.path.join(paths.sub_dir("백업", "예비입주자"), f"예비입주자_{dt.datetime.now():%Y%m%d_%H%M%S}.json")
    shutil.copy2(src, dst)
    return dst


# ---------------- 엑셀 ----------------
def _norm(v) -> str:
    return re.sub(r"\s+", "", str(v or ""))


def _head(ws) -> tuple[int, dict]:
    """제목 줄과 {칸: 열}. 동·호·해약일·이름이 한 줄에 있어야 한다."""
    want = {_norm(k): k for k in KEYS + (OLD_MOVED,)}
    for r in range(1, min(ws.max_row, 12) + 1):
        cols = {}
        for c in range(1, min(ws.max_column, 40) + 1):
            k = want.get(_norm(ws.cell(r, c).value))
            if k and k not in cols:
                cols[k] = c
        if {"동", "호", "해약일", "이름"} <= cols.keys():
            return r, cols
    return 0, {}


def _value(key: str, v):
    kind = next((c.kind for c in COLS if c.key == key), "date")       # 예전 엑셀의 '전입'은 날짜
    if isinstance(v, dt.datetime):
        v = v.date()
    if v is None or (isinstance(v, str) and v.strip() in ("", ".")):
        return ""
    if kind == "date":
        if isinstance(v, (int, float)) and 20000 < v < 80000:      # 날짜 서식이 없는 엑셀 날짜 숫자
            return dt.date(1899, 12, 30) + dt.timedelta(days=int(v))
        return v if is_date(v) else vl.parse_date(str(v))
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return v.isoformat() if is_date(v) else str(v).strip()


def read_xlsx(path: str) -> tuple[list[dict], int]:
    """엑셀 → (줄 목록, 뺀 현관 비밀번호 수). 빨간 줄은 공사·보류, 숨긴 줄은 완료로 읽는다."""
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True)
    try:
        for ws in wb.worksheets:
            top, cols = _head(ws)
            if top:
                break
        else:
            raise ValueError("'동·호·해약일·이름' 제목이 있는 시트를 찾지 못했습니다.")
        rows, doors = [], 0
        for r in range(top + 1, ws.max_row + 1):
            rec = new_row()
            for k, c in cols.items():
                rec[k] = _value(k, ws.cell(r, c).value)
            from_old(rec)
            if is_blank(rec):              # 평형만 있는 빈 줄은 가져오지 않는다
                continue
            if has_door_code(rec["비고"]):
                doors += 1
                rec["비고"] = drop_door_code(rec["비고"])
            for k in ("평형", "이름", "비고"):
                rec[k] = clean(k, rec[k])
            fill = ws.cell(r, cols["동"]).fill
            rec[RED] = fill.fill_type == "solid" and fill.start_color.rgb == "FFFF0000"
            rec[DONE] = bool(ws.row_dimensions[r].hidden) and not rec[RED]
            rows.append(rec)
    finally:
        wb.close()
    arrange(rows)
    return rows, doors


def write_xlsx(rows: list[dict], path: str) -> int:
    """화면과 같은 모양의 엑셀(끝난 줄은 숨김 — 다시 가져오면 완료로 읽는다)."""
    import openpyxl
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "예비입주자 관리"
    thin, thick = Side(style="thin", color="999999"), Side(style="thick", color="000000")
    blue, red, yellow = (PatternFill("solid", start_color=c) for c in ("FF4472C4", "FFFF0000", "FFFFE699"))
    mid = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for c, col in enumerate(COLS, 1):
        ws.column_dimensions[get_column_letter(c)].width = col.width / 7
        ws.cell(1, c, col.key).fill = blue
        ws.cell(1, c).font = Font(bold=True, color="FFFFFFFF")
    ws.row_dimensions[1].height = 32
    for r, rec in enumerate(rows, 2):
        hot = hot_cells(rec)
        for c, col in enumerate(COLS, 1):
            v = rec.get(col.key, "")
            cell = ws.cell(r, c, int(v) if isinstance(v, str) and re.fullmatch(r"[1-9]\d{0,8}", v) else (v or None))
            if isinstance(cell.value, str):
                cell.data_type = "s"        # '='로 시작하는 글자가 계산식이 되지 않게
            if is_date(v):
                cell.number_format = "yyyy-mm-dd"
            if rec.get(RED):
                cell.fill = red
            elif col.key in hot:
                cell.fill = yellow
        ws.row_dimensions[r].hidden = is_done(rec)
    for row in ws.iter_rows(min_row=1, max_row=len(rows) + 1, max_col=len(COLS)):
        for c, cell in enumerate(row):
            cell.alignment = mid
            cell.border = Border(left=thick if c == SPLIT else thin, right=thin, top=thin, bottom=thin)
    ws.freeze_panes = "B2"
    wb.save(path)
    return len(rows)
