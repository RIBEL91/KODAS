"""면적 자동으로 작성하기: WISE 공급 > 임대조건관리에서 내려받은 엑셀을 읽는다.

엑셀 모양(시트 '임대조건'):
  1행 '임대조건' · 2행 '단지 : 광주양림2(C00060)', '임대조건유형 : 국민임대', '임대기간 : …'
  6·7행 제목(두 줄): 순번 | 형별 | 세대수 | 공급면적(㎡)[전용·주거공용·계] | … | 임대시작일범위[첫날·마지막날] | …
                    | 임대보증금 | 임대료 | …
  8행부터 형별마다 한 줄(임대시작일이 다른 묶음이 여러 개 — 지금 적용 중인 묶음만 쓴다).
칸 자리는 제목 글자로 찾는다(WISE가 열을 더하거나 빼도 되게).
평형은 전용면적으로 넣는다(wise_rent.to_types: 소수 둘째 자리, 전용면적 작은 순).
"""
import datetime as dt
import os
import re

from wise_rent import Result, Row, latest_rows, to_types

SHEET = "임대조건"


def _s(v) -> str:
    return "" if v is None else str(v).strip()


def _date(v) -> str:
    if isinstance(v, (dt.datetime, dt.date)):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, (int, float)) and 20000 < v < 80000:           # 엑셀 날짜 숫자(COM)
        return (dt.date(1899, 12, 30) + dt.timedelta(days=int(v))).isoformat()
    m = re.search(r"(\d{4})[-./]\s*(\d{1,2})[-./]\s*(\d{1,2})", _s(v))
    return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}" if m else ""


def _num(v) -> float | None:
    try:
        return float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def _money(v) -> str:
    n = _num(v)
    return f"{int(n):,}" if n is not None else ""


def load_rows(path: str) -> list[list]:
    """엑셀 파일의 '임대조건' 시트(없으면 첫 시트)를 값 표로 읽는다. xlsx는 openpyxl, 그 밖(xls)은 엑셀."""
    if os.path.splitext(path)[1].lower() in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
        try:
            ws = wb[SHEET] if SHEET in wb.sheetnames else wb.worksheets[0]
            return [list(r) for r in ws.iter_rows(values_only=True)]
        finally:
            wb.close()
    import win32com.client
    xl = win32com.client.DispatchEx("Excel.Application")
    try:
        xl.Visible = False
        xl.DisplayAlerts = False
        book = xl.Workbooks.Open(os.path.abspath(path), 0, True)
        try:
            names = [s.Name for s in book.Worksheets]
            ws = book.Worksheets(SHEET if SHEET in names else 1)
            return _com_rows(ws)
        finally:
            book.Close(False)
    finally:
        xl.Quit()


def _com_rows(ws) -> list[list]:
    ur = ws.UsedRange
    v = ur.Value
    if not isinstance(v, tuple):
        v = ((v,),)
    pad_r, pad_c = ur.Row - 1, ur.Column - 1          # UsedRange가 A1에서 시작하지 않을 수 있다
    return [[None] * 0 for _ in range(pad_r)] + [[None] * pad_c + list(r) for r in v]


def open_workbooks() -> list[tuple[str, list]]:
    """지금 엑셀에 열려 있는 임대조건 엑셀들 [(이름, 값 표)] — 저장하지 않은 화면 값 그대로."""
    import renewal_targets
    out = []
    for app in renewal_targets._excel_apps():
        try:
            books = list(app.Workbooks)
        except Exception:
            continue
        for wb in books:
            try:
                names = [s.Name for s in wb.Worksheets]
                ws = wb.Worksheets(SHEET) if SHEET in names else wb.Worksheets(1)
                rows = _com_rows(ws)
                if find_header(rows):
                    out.append((wb.FullName or wb.Name, rows))
            except Exception:
                continue
    return out


def find_header(rows: list[list]):
    """제목 줄 번호(0부터)와 칸 번호 {이름: 열}. 못 찾으면 None."""
    for i, row in enumerate(rows[:30]):
        cells = [_s(c).replace("\n", "") for c in row]
        if "형별" in cells and "세대수" in cells:
            col = {"type": cells.index("형별"), "units": cells.index("세대수")}
            sub = [_s(c).replace("\n", "") for c in rows[i + 1]] if i + 1 < len(rows) else []
            group = ""                                    # 두 줄 제목: 위 칸(묶음) 이름을 오른쪽으로 이어 본다
            for j in range(max(len(cells), len(sub))):
                top = cells[j] if j < len(cells) else ""
                low = sub[j] if j < len(sub) else ""
                if top:
                    group = top
                if "공급면적" in group and low == "전용" and "excl" not in col:
                    col["excl"] = j
                elif "전용면적" in (top or low) and "excl" not in col:
                    col["excl"] = j
                elif "임대시작일" in group and low in ("첫날", "") and "start" not in col:
                    col["start"] = j
                elif top == "임대보증금" and "dep" not in col:
                    col["dep"] = j
                elif top == "임대료" and "rent" not in col:
                    col["rent"] = j
            if "excl" in col:
                return (i + (1 if sub and any(sub) else 0)), col
    return None


def head_info(rows: list[list]) -> dict:
    """위쪽 '단지 : 광주양림2(C00060)' · '임대조건유형 : 국민임대'."""
    info = {"complex": "", "code": "", "rent_type": ""}
    for row in rows[:6]:
        for c in row:
            t = _s(c)
            m = re.match(r"단지\s*[:：]\s*(.+?)\s*(?:\((\w+)\))?$", t)
            if m:
                info["complex"], info["code"] = m.group(1).strip(), m.group(2) or ""
            m = re.match(r"임대조건유형\s*[:：]\s*(.+)$", t)
            if m:
                info["rent_type"] = m.group(1).strip()
    return info


def parse(rows: list[list], today: dt.date | None = None) -> Result:
    """값 표 → Result(지금 적용 중인 임대시작일 묶음의 평형(전용면적)·세대수)."""
    h = find_header(rows)
    if not h:
        raise ValueError("WISE 임대조건관리 엑셀이 아닙니다('형별'·'세대수'·'전용' 제목을 찾지 못했습니다).\n"
                         "WISE 건설임대 > 공급 > 임대조건관리에서 [엑셀]로 내려받은 파일을 넣어 주세요.")
    last, col = h
    out = []
    for row in rows[last + 1:]:
        get = lambda k: row[col[k]] if k in col and col[k] < len(row) else None
        area, units, excl = _num(get("type")), _num(get("units")), _num(get("excl"))
        if area is None or units is None or excl is None or excl <= 0:
            continue
        no = _num(row[0]) if row else None
        out.append(Row(int(no or len(out) + 1), f"{area:.4f}", int(units), f"{excl:.4f}",
                       _date(get("start")), _money(get("dep")), _money(get("rent"))))
    if not out:
        raise ValueError("엑셀에서 형별 줄을 찾지 못했습니다.")
    pick = latest_rows(out, today)
    info = head_info(rows)
    return Result(region="", complex_name=info["complex"] + (f"({info['code']})" if info["code"] else ""),
                  rent_type=info["rent_type"], start=pick[0].start if pick else "", types=to_types(pick),
                  total_rows=len(out))
