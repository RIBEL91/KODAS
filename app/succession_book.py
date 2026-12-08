"""권리의무승계 작업 통합문서: 보이지 않는 엑셀 하나가 양식의 작업 사본을 열어 두고, 화면(succession_view)이
시트를 엑셀과 똑같이 그리도록 칸 크기·병합·테두리·글꼴·값을 넘겨주고, 고친 칸을 써 넣는다.

- 엑셀(COM)은 한 작업 스레드에서만 다룬다(Book.call / Book.submit).
- 작업 사본은 %TEMP%\\KODAS_권리의무승계\\ 아래 — 개인정보가 들어가므로 창을 닫으면 지운다(남은 것도 다음에 지움).
- 칸 크기(포인트)·숨김·값·표시 글자는 엑셀에서, 테두리·글꼴·채우기·맞춤은 openpyxl로 같은 파일에서 읽는다
  (엑셀에 칸마다 물으면 시트 하나에 수십 초 걸린다).
- 인쇄는 엑셀이 그대로 한다(PrintOut). 미리보기는 엑셀이 만든 PDF를 그림으로.
"""
from __future__ import annotations

import glob
import os
import queue
import re
import shutil
import tempfile
import threading
import time
from dataclasses import dataclass, field

import succession as sc

WORK_DIR = os.path.join(tempfile.gettempdir(), "KODAS_권리의무승계")
SHEETS = (sc.INPUT, "승인원(상속)", "승인원(결혼,이혼)", "협의분할", sc.MISSING, sc.DEPOSIT, sc.AREA)
FOLD_SHEETS = ("협의분할", sc.MISSING)     # [빈 칸 숨기기]가 있는 시트(엑셀 양식의 토글 단추와 같은 일)
FOLD_FLAG = "보이기"
FOLD_FROM = 19

THEME = ("FFFFFF", "000000", "E7E6E6", "44546A", "4472C4", "ED7D31", "A5A5A5", "FFC000", "5B9BD5", "70AD47")


def cleanup_old():
    """지난번에 지우지 못한 작업 사본을 지운다."""
    for p in glob.glob(os.path.join(WORK_DIR, "*")):
        try:
            os.remove(p)
        except OSError:
            pass


# ---------------- 주소 ----------------
def col_num(letters: str) -> int:
    n = 0
    for ch in letters.upper():
        n = n * 26 + ord(ch) - 64
    return n


def col_letters(n: int) -> str:
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def parse_addr(a: str) -> tuple[int, int]:
    m = re.fullmatch(r"\$?([A-Za-z]+)\$?(\d+)", a.strip())
    return int(m.group(2)), col_num(m.group(1))


def parse_area(a: str) -> tuple[int, int, int, int]:
    a = a.split("!")[-1].replace("$", "")
    if ":" in a:
        p, q = a.split(":")
    else:
        p = q = a
    r1, c1 = parse_addr(p)
    r2, c2 = parse_addr(q)
    return r1, c1, r2, c2


# ---------------- 색 ----------------
def _tint(hex6: str, t: float) -> str:
    r, g, b = (int(hex6[i:i + 2], 16) for i in (0, 2, 4))
    if t < 0:
        r, g, b = (round(x * (1 + t)) for x in (r, g, b))
    elif t > 0:
        r, g, b = (round(x + (255 - x) * t) for x in (r, g, b))
    return f"#{r:02x}{g:02x}{b:02x}"


def color_of(c, default: str | None) -> str | None:
    """openpyxl 색 → '#rrggbb'(없으면 default)."""
    if c is None:
        return default
    try:
        if c.type == "rgb" and isinstance(c.rgb, str) and len(c.rgb) >= 6:
            if c.rgb in ("00000000",) and default is not None:
                return default
            return "#" + c.rgb[-6:].lower()
        if c.type == "theme" and c.theme is not None and c.theme < len(THEME):
            return _tint(THEME[c.theme], c.tint or 0)
        if c.type == "indexed" and c.indexed is not None:
            from openpyxl.styles.colors import COLOR_INDEX
            if c.indexed < len(COLOR_INDEX):
                v = COLOR_INDEX[c.indexed]
                if c.indexed in (64, 65):          # 시스템 앞/뒤 색
                    return default
                return "#" + v[-6:].lower()
    except Exception:
        pass
    return default


# ---------------- 시트 모양 ----------------
@dataclass
class CellStyle:
    font: str = "맑은 고딕"
    size: float = 11
    bold: bool = False
    italic: bool = False
    underline: bool = False
    color: str = "#000000"
    fill: str | None = None
    h: str = "general"
    v: str = "bottom"
    wrap: bool = False
    indent: int = 0
    shrink: bool = False
    borders: dict = field(default_factory=dict)    # {"left": (style, color), …}


@dataclass
class Layout:
    sheet: str
    area: tuple                 # (r1, c1, r2, c2)
    col_w: list                 # 포인트(숨김 0)
    row_h: list
    merges: list                # [(r1, c1, r2, c2)]
    styles: dict                # (r, c) → CellStyle (기본 모양이 아닌 칸만)
    formulas: dict              # (r, c) → 처음 수식(되돌리기용)
    breaks: list                # 쪽 나눔 행(그 행 위에서 나뉨)
    fold_rows: list             # 빈 칸 숨기기 대상 행(K열 수식)


_DEFAULT = CellStyle()


def _style_of(cell) -> CellStyle:
    f, a, b = cell.font, cell.alignment, cell.border
    st = CellStyle(font=f.name or "맑은 고딕", size=float(f.sz or 11), bold=bool(f.b), italic=bool(f.i),
                   underline=bool(f.u), color=color_of(f.color, "#000000") or "#000000",
                   h=a.horizontal or "general", v=a.vertical or "bottom", wrap=bool(a.wrap_text),
                   indent=int(a.indent or 0), shrink=bool(a.shrink_to_fit))
    if cell.fill is not None and cell.fill.patternType == "solid":
        st.fill = color_of(cell.fill.fgColor, None)
    for side in ("left", "right", "top", "bottom"):
        s = getattr(b, side)
        if s is not None and s.style:
            st.borders[side] = (s.style, color_of(s.color, "#000000") or "#000000")
    return st


def read_styles(path: str, sheet: str, area: tuple) -> tuple[dict, list]:
    """openpyxl로 칸 모양과 병합을 읽는다."""
    import warnings

    import openpyxl
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        wb = openpyxl.load_workbook(path, keep_vba=False, data_only=False)
    ws = wb[sheet]
    r1, c1, r2, c2 = area
    styles = {}
    for row in ws.iter_rows(min_row=r1, max_row=r2, min_col=c1, max_col=c2):
        for cell in row:
            try:
                st = _style_of(cell)
            except Exception:
                continue
            styles[(cell.row, cell.column)] = st
    merges = []
    for m in ws.merged_cells.ranges:
        if m.max_row >= r1 and m.min_row <= r2 and m.max_col >= c1 and m.min_col <= c2:
            merges.append((m.min_row, m.min_col, m.max_row, m.max_col))
    wb.close()
    return styles, merges


# ---------------- 엑셀 작업 스레드 ----------------
class Book:
    """보이지 않는 엑셀 + 작업 사본. 모든 엑셀 일은 self 스레드에서."""

    def __init__(self, template: str):
        self.template = template
        os.makedirs(WORK_DIR, exist_ok=True)
        self.path = os.path.join(WORK_DIR, f"작업_{int(time.time() * 1000)}.xlsm")
        self.jobs: queue.Queue = queue.Queue()
        self.xl = self.wb = None
        self.ready = threading.Event()
        self.error: Exception | None = None
        self.dirty = False
        self.layouts: dict[str, Layout] = {}
        self.th = threading.Thread(target=self._loop, daemon=True)
        self.th.start()

    # --- 스레드 ---
    def _loop(self):
        import pythoncom
        pythoncom.CoInitialize()
        try:
            shutil.copyfile(self.template, self.path)
            self.xl = sc._new_excel()
            self.wb = self.xl.Workbooks.Open(self.path, UpdateLinks=0)
        except Exception as e:
            self.error = e
            self.ready.set()
            self._quit()
            pythoncom.CoUninitialize()
            return
        self.ready.set()
        while True:
            job = self.jobs.get()
            if job is None:
                break
            fn, box, done = job
            try:
                box["r"] = fn(self.wb)
            except Exception as e:
                box["e"] = e
            done.set()
        self._quit()
        pythoncom.CoUninitialize()

    def _quit(self):
        if self.wb is not None:
            try:
                self.wb.Close(False)
            except Exception:
                pass
        if self.xl is not None:
            try:
                self.xl.Quit()
            except Exception:
                pass
        self.wb = self.xl = None
        for _ in range(10):
            try:
                if os.path.exists(self.path):
                    os.remove(self.path)
                break
            except OSError:
                time.sleep(0.3)

    def call(self, fn, timeout: float = 120):
        """fn(wb)를 엑셀 스레드에서 돌리고 결과를 돌려준다(오류는 그대로 올림)."""
        if not self.ready.wait(60):
            raise sc.SuccessionError("엑셀이 열리지 않습니다.")
        if self.error:
            raise sc.SuccessionError(f"양식을 열 수 없습니다: {self.error}")
        box, done = {}, threading.Event()
        self.jobs.put((fn, box, done))
        if not done.wait(timeout):
            raise sc.SuccessionError("엑셀이 응답하지 않습니다.")
        if "e" in box:
            raise box["e"]
        return box.get("r")

    def close(self):
        self.jobs.put(None)
        self.th.join(20)

    # --- 시트 ---
    def layout(self, sheet: str) -> Layout:
        if sheet in self.layouts:
            return self.layouts[sheet]

        def job(wb):
            ws = wb.Worksheets(sheet)
            pa = ws.PageSetup.PrintArea
            if pa:
                area = parse_area(pa)
            else:
                r1, c1, r2, c2 = parse_area(ws.UsedRange.Address)
                area = (1, 1, r2, c2)
            r1, c1, r2, c2 = area
            col_w = [0.0 if ws.Columns(c).Hidden else float(ws.Columns(c).Width) for c in range(c1, c2 + 1)]
            row_h = [float(ws.Rows(r).Height) for r in range(r1, r2 + 1)]     # 숨긴 행은 0
            rng = ws.Range(ws.Cells(r1, c1), ws.Cells(r2, c2))
            forms = rng.Formula
            formulas = {}
            for i, row in enumerate(forms):
                for j, f in enumerate(row):
                    if isinstance(f, str) and f.startswith("="):
                        formulas[(r1 + i, c1 + j)] = f
            breaks = []
            try:
                for k in range(1, ws.HPageBreaks.Count + 1):
                    breaks.append(int(ws.HPageBreaks(k).Location.Row))
            except Exception:
                pass
            fold = []
            if sheet in FOLD_SHEETS:
                kf = ws.Range(f"K1:K{r2}").Formula
                # 19행부터가 상속인 칸(15~18행 날짜·[상속인 전원] 줄은 언제나 보인다)
                fold = [i + 1 for i, (f,) in enumerate(kf)
                        if i + 1 >= FOLD_FROM and isinstance(f, str) and FOLD_FLAG in f]
            return area, col_w, row_h, formulas, breaks, fold

        area, col_w, row_h, formulas, breaks, fold = self.call(job)
        styles, merges = read_styles(self.template, sheet, area)
        lay = Layout(sheet, area, col_w, row_h, merges, styles, formulas, breaks, fold)
        self.layouts[sheet] = lay
        return lay

    def texts(self, sheet: str) -> tuple[dict, dict, list]:
        """(표시 글자, 원래 값, 행 높이) — 값이 바뀔 때마다 다시 읽는다."""
        lay = self.layout(sheet)

        def job(wb):
            ws = wb.Worksheets(sheet)
            r1, c1, r2, c2 = lay.area
            wb.Application.Calculate()
            vals = ws.Range(ws.Cells(r1, c1), ws.Cells(r2, c2)).Value2
            shown, raw = {}, {}
            for i, row in enumerate(vals):
                for j, v in enumerate(row):
                    if v is None or v == "":
                        continue
                    r, c = r1 + i, c1 + j
                    raw[(r, c)] = v
                    t = ws.Cells(r, c).Text
                    if t and set(t) == {"#"}:              # 칸이 좁아 ###로 보이면 값으로
                        t = str(v)
                    shown[(r, c)] = t
            heights = [float(ws.Rows(r).Height) for r in range(r1, r2 + 1)]
            return shown, raw, heights
        return self.call(job)

    def put(self, sheet: str, addr: str, value, kind: str):
        def job(wb):
            sc._put(wb.Worksheets(sheet), addr, value, kind)
        self.call(job)
        self.dirty = True

    def restore(self, sheet: str, r: int, c: int):
        f = self.layout(sheet).formulas.get((r, c))
        if not f:
            return False

        def job(wb):
            wb.Worksheets(sheet).Cells(r, c).Formula = f
        self.call(job)
        self.dirty = True
        return True

    def fold(self, sheet: str, hide: bool):
        """[빈 칸 숨기기]: K열 '보이기' 수식이 빈 줄을 숨기거나 모두 보인다."""
        lay = self.layout(sheet)

        def job(wb):
            ws = wb.Worksheets(sheet)
            wb.Application.Calculate()
            for r in lay.fold_rows:
                show = ws.Cells(r, 11).Text == FOLD_FLAG
                ws.Rows(r).Hidden = bool(hide and not show)
        self.call(job)

    def fill_data(self, data: dict, areas: list | None):
        self.call(lambda wb: sc.fill(wb, data, areas))
        self.dirty = True

    def read_values(self, cells: list[tuple[str, str]]) -> dict:
        def job(wb):
            return {(s, a): wb.Worksheets(s).Range(a).Value2 for s, a in cells}
        return self.call(job)

    def save_as(self, out: str):
        def job(wb):
            wb.Application.Calculate()
            wb.SaveCopyAs(os.path.abspath(out))
        self.call(job)
        self.dirty = False

    def print_sheet(self, sheet: str, printer: str, copies: int = 1):
        def job(wb):
            ws = wb.Worksheets(sheet)
            xl = wb.Application
            xl.Calculate()
            if printer:
                # 엑셀은 프린터를 '이름 on Ne01:' 꼴로만 받는 경우가 있다 → 차례로 맞춰 본다
                ok = False
                for name in [printer] + [f"{printer} on Ne{n:02d}:" for n in range(0, 20)]:
                    try:
                        xl.ActivePrinter = name
                        ok = True
                        break
                    except Exception:
                        continue
                if not ok:
                    raise sc.SuccessionError(f"엑셀에서 프린터를 고를 수 없습니다: {printer}")
            ws.PrintOut(Copies=copies)
        self.call(job, timeout=300)

    def pdf(self, sheet: str) -> str:
        out = os.path.join(WORK_DIR, f"미리보기_{int(time.time() * 1000)}.pdf")

        def job(wb):
            wb.Application.Calculate()
            wb.Worksheets(sheet).ExportAsFixedFormat(0, out, 0, True, False)
        self.call(job, timeout=180)
        return out
