"""WISE 갱신대상생성 엑셀(갱신계약대상자) → 홈넷 수신자 업로드 엑셀.

엑셀 모양(첫 시트, 내려받아 바로 열면 저장 안 된 'Sheet1' 통합문서)
- 1줄: 갱신계약대상자 / 2줄: 총N
- 5줄: 칸 제목 — 순번 · 진행상태 · 계약정보(묶음) …
- 6줄: 아래 칸 제목 — 계약번호 · 계약차수 · … · 단지 · 동 · 호 · 형별 · 전용면적 · 계약자성명 · 주민등록번호 …
- 7줄부터: 한 세대 한 줄

수신자는 계약자 이름 대신 '입주자'로 쓴다: '광주양림2 201동 205호 입주자 귀하'.
주민등록번호 등은 읽지 않고, 열린 엑셀(저장 안 한 통합문서 포함)에서 그대로 읽는다.
"""
import ctypes
import datetime as dt
import os
import re

import explain_list
import roster

TITLE = "갱신계약대상자"
QUALIFIED_TITLE = "자격자확정처리"   # WISE 자격자 확정처리 엑셀(갱신계약 체결안내 수신자, 2026-12-02)
RESIDENT = "입주자"


def _norm(v) -> str:
    return re.sub(r"\s+", "", roster._cell(v))


def _sub_head(rows: list[list]):
    """동·호·계약자성명이 있는 아래 칸 제목 줄 번호."""
    for i, r in enumerate(rows[:12]):
        cells = [_norm(c) for c in r]
        if "동" in cells and "호" in cells and ("계약자성명" in cells or "계약자" in cells):
            return i
    return None


def _top(rows: list[list]) -> str:
    return " ".join(_norm(c) for r in rows[:3] for c in r if c not in (None, ""))


def is_target_list(rows: list[list]) -> bool:
    return TITLE in _top(rows) and _sub_head(rows) is not None


def is_qualified_list(rows: list[list]) -> bool:
    """WISE 자격자 확정처리 엑셀: 1줄 '자격자확정처리', 4·5줄 칸 제목(동·호·계약자성명 …), 6줄부터 세대."""
    return QUALIFIED_TITLE in _top(rows) and _sub_head(rows) is not None


def parse(rows: list[list], with_name: bool = False) -> list[explain_list.Household]:
    """세대 목록. with_name=False 이면 계약자 이름 대신 '입주자'(갱신대상), True 이면 계약자성명(자격자 확정처리)."""
    si = _sub_head(rows)
    if si is None:
        raise ValueError("동·호·계약자성명 칸을 찾지 못했습니다. WISE 갱신대상생성에서 받은 엑셀인지 확인해 주세요.")
    head = [_norm(c) for c in rows[si]]
    dong_c, ho_c = head.index("동"), head.index("호")
    cx_c = head.index("단지") if "단지" in head else None
    nm_c = next((head.index(k) for k in ("계약자성명", "계약자") if k in head), None)
    out = []
    for r in rows[si + 1:]:
        r = list(r) + [None] * (len(head) - len(r))
        dong, ho = roster._cell(r[dong_c]), roster._cell(r[ho_c])
        if not dong or not ho:
            continue
        name = roster._cell(r[nm_c]) if with_name and nm_c is not None else ""
        out.append(explain_list.Household(no=str(len(out) + 1), name=name or RESIDENT, dong=dong, ho=ho,
                                          complex=roster._cell(r[cx_c]) if cx_c is not None else ""))
    if not out:
        raise ValueError("동·호가 있는 세대가 한 줄도 없습니다.")
    return out


# ---------------- 열린 엑셀(저장 안 한 통합문서 포함) ----------------
class _GUID(ctypes.Structure):
    _fields_ = [("a", ctypes.c_ulong), ("b", ctypes.c_ushort), ("c", ctypes.c_ushort), ("d", ctypes.c_ubyte * 8)]


_IID_IDISPATCH = _GUID(0x00020400, 0, 0, (ctypes.c_ubyte * 8)(0xC0, 0, 0, 0, 0, 0, 0, 0x46))


def _excel_apps(diag=None):
    """실행 중인 엑셀 창마다 Application 객체(같은 프로세스는 한 번만)."""
    import pythoncom
    import win32com.client
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cls(h) -> str:
        buf = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(h, buf, 64)
        return buf.value

    def collect(parent, name):
        found = []

        def cb(h, _):
            if cls(h) == name:
                found.append(h)
            return True
        f = proc(cb)
        if parent:
            user32.EnumChildWindows(parent, f, 0)
        else:
            user32.EnumWindows(f, 0)
        return found

    apps, seen = [], set()
    tops = collect(0, "XLMAIN")
    if diag is not None:
        diag.append(f"엑셀 창 {len(tops)}개")
    for top in tops:
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(top, ctypes.byref(pid))
        if pid.value in seen:
            continue
        for h in collect(top, "EXCEL7"):
            p = ctypes.c_void_p()
            try:
                ok = ctypes.oledll.oleacc.AccessibleObjectFromWindow(
                    h, ctypes.c_long(-16), ctypes.byref(_IID_IDISPATCH), ctypes.byref(p)) == 0
            except OSError as ex:
                ok = False
                if diag is not None:
                    diag.append(f"창 연결 실패 {ex}")
            if ok and p.value:
                obj = pythoncom.ObjectFromAddress(p.value, pythoncom.IID_IDispatch)
                apps.append(win32com.client.Dispatch(obj).Application)
                seen.add(pid.value)
                break
    return apps


def _sheet_rows(ws) -> list[list]:
    v = ws.UsedRange
    r0, c0 = v.Row, v.Column
    vals = v.Value
    if not isinstance(vals, tuple):
        vals = ((vals,),)
    rows = [[] for _ in range(r0 - 1)]
    for row in vals:
        rows.append([None] * (c0 - 1) + list(row))
    return rows


def open_target_lists(diag=None, check=None) -> list[tuple[str, list[list]]]:
    """지금 엑셀에 열린 갱신대상 엑셀들: [(통합문서 이름, 첫 시트 줄들)]. diag: 못 찾았을 때 까닭을 모을 목록.
    check: 고를 엑셀 판별 함수(기본 is_target_list, 자격자 확정처리는 is_qualified_list)."""
    check = check or is_target_list
    out = []
    for app in _excel_apps(diag):
        try:
            for wb in app.Workbooks:
                try:
                    rows = _sheet_rows(wb.Worksheets(1))
                except Exception as ex:
                    if diag is not None:
                        diag.append(f"{wb.Name}: {type(ex).__name__} {ex}")
                    continue
                if check(rows):
                    out.append((wb.FullName or wb.Name, rows))
                elif diag is not None:
                    diag.append(f"{wb.Name}: 갱신대상 엑셀 아님")
        except Exception as ex:
            if diag is not None:
                diag.append(f"{type(ex).__name__} {ex}")
    return out


ATTACH_PASSWORD = "981101"      # 붙임 엑셀 열기 암호(사용자 지정, 2026-12-01)


def attachment_name(month, password: str = ATTACH_PASSWORD) -> str:
    """붙임 파일 이름(붙임1은 한글 안내문): '붙임2. 2027년 6월 갱신계약 대상자(981101).xlsx'"""
    when = f"{month.year}년 {month.month}월 " if month else ""
    return f"붙임2. {when}갱신계약 대상자({password}).xlsx"


def _live_workbook(name: str):
    for app in _excel_apps():
        try:
            for wb in app.Workbooks:
                if (wb.FullName or wb.Name) == name:
                    return wb
        except Exception:
            continue
    return None


def make_attachment(source: str, month, folder: str, password: str = ATTACH_PASSWORD, name: str = "",
                    edit=None) -> str:
    """갱신대상 엑셀을 열기 암호를 건 붙임 파일(.xlsx)로 만든다. source: 열린 통합문서 이름 또는 파일 경로.
    원본 서식 그대로 숨은 엑셀에서 '다른 이름으로 저장(암호)'한다. 돌려주는 값: 만든 파일 경로.
    개인정보가 든 파일이라 pii_guard 임시 폴더에 두고, 홈넷에 올린 뒤 지운다."""
    import shutil
    import win32com.client
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, (name + ".xlsx") if name else attachment_name(month, password))
    if os.path.isfile(out):
        os.remove(out)
    wb = None if os.path.isfile(source) else _live_workbook(source)
    if wb is not None:                      # 저장 안 한 통합문서도 그대로 사본을 뜬다
        ext = {56: ".xls", 52: ".xlsm"}.get(int(getattr(wb, "FileFormat", 51) or 51), ".xlsx")
        tmp = os.path.join(folder, "_갱신대상_사본" + ext)
        wb.SaveCopyAs(tmp)
    elif os.path.isfile(source):
        tmp = os.path.join(folder, "_갱신대상_사본" + os.path.splitext(source)[1])
        shutil.copyfile(source, tmp)
    else:
        raise ValueError("갱신대상 엑셀을 찾지 못했습니다(엑셀을 닫으셨으면 다시 넣어 주세요).")
    xl = win32com.client.DispatchEx("Excel.Application")
    try:
        xl.Visible = False
        xl.DisplayAlerts = False
        try:
            xl.AutomationSecurity = 3
        except Exception:
            pass
        book = xl.Workbooks.Open(tmp, 0, True)
        try:
            if edit is not None:                  # 저장 전에 고친다(예: 소명결과 비고 칸)
                edit(book)
            book.SaveAs(out, 51, password)        # 51 = .xlsx, 세 번째 인수 = 열기 암호
        finally:
            book.Close(False)
    finally:
        xl.Quit()
        try:
            os.remove(tmp)
        except OSError:
            pass
    return out


def load_rows(path: str) -> list[list]:
    rows, _live = explain_list._rows(path)
    return rows


def load_file(path: str) -> list[explain_list.Household]:
    return parse(load_rows(path))


AFTER_GROUP = "갱신계약후임대조건"
START = ("임대시작일", "임대시작")     # 갱신대상 / 자격자 확정처리


def _as_date(v):
    if v is None or v == "":
        return None
    if hasattr(v, "year") and hasattr(v, "month"):
        return dt.date(v.year, v.month, getattr(v, "day", 1) or 1)
    m = re.search(r"(\d{4})\D+(\d{1,2})\D+(\d{1,2})", str(v))
    return dt.date(int(m[1]), int(m[2]), int(m[3])) if m else None


def renewal_month(rows: list[list]):
    """갱신월(그 달 1일): '갱신계약 후 임대조건'의 임대시작일(가장 많은 날짜)에서 한 달 뺀 달.
    예: 임대시작일 2027-07-01 → 2027년 6월 갱신. 찾지 못하면 None."""
    si = _sub_head(rows) if rows else None
    if not si:
        return None
    head = [_norm(c) for c in rows[si]]
    top = [_norm(c) for c in rows[si - 1]] + [""] * len(head)
    group = next((c for c, v in enumerate(top) if v == AFTER_GROUP), None)
    cols = [c for c, v in enumerate(head) if v in START]
    if not cols:
        return None
    col = next((c for c in cols if group is not None and c >= group), cols[-1])
    seen: dict = {}
    for r in rows[si + 1:]:
        d = _as_date(r[col]) if col < len(r) else None
        if d:
            seen[d] = seen.get(d, 0) + 1
    if not seen:
        return None
    start = max(seen, key=seen.get)
    y, m = (start.year, start.month - 1) if start.month > 1 else (start.year - 1, 12)
    return dt.date(y, m, 1)


def write_upload(people: list[explain_list.Household], folder: str, prefix: str = "") -> str:
    return explain_list.write_upload(people, os.path.join(folder, "갱신대상_수신자.xlsx"), prefix)


# ---------------- WISE 자격검색 요청관리 > 주택소유정기 엑셀 → 세대주·배우자·세대원 수 ----------------
def household_counts(rows: list[list]) -> dict | None:
    """'관계'(본인·배우자·자·모…) 칸으로 센다: 세대주 = 본인(계약자), 배우자, 세대원 = 나머지.
    요청일(가장 많은 날짜)도 돌려준다. 그런 엑셀이 아니면 None. 이름·주민번호는 읽지 않는다."""
    hi = next((i for i, r in enumerate(rows[:12])
               if "관계" in [_norm(c) for c in r] and ({"계약자여부", "세대주와의관계"} & {_norm(c) for c in r})),
              None)
    if hi is None:
        return None
    head = [_norm(c) for c in rows[hi]]
    rel = head.index("관계")
    who = head.index("계약자여부") if "계약자여부" in head else None
    req = next((c for r in rows[max(0, hi - 1):hi + 1] for c, v in enumerate(r) if _norm(v) == "요청일"), None)
    counts = {"세대주": 0, "배우자": 0, "세대원": 0}
    days: dict = {}
    for r in rows[hi + 1:]:
        r = list(r) + [None] * (len(head) - len(r))
        v = _norm(r[rel])
        if not v:
            continue
        if v == "본인" or (who is not None and _norm(r[who]).upper() == "Y"):
            counts["세대주"] += 1
        elif v == "배우자":
            counts["배우자"] += 1
        else:
            counts["세대원"] += 1
        d = _as_date(r[req]) if req is not None and req < len(r) else None
        if d:
            days[d] = days.get(d, 0) + 1
    if not sum(counts.values()):
        return None
    counts["요청일"] = max(days, key=days.get) if days else None
    return counts


def workbook_rows(source: str) -> list[list]:
    """열린 통합문서 이름이면 그 화면(저장 안 한 값 포함), 파일 경로면 파일에서 첫 시트 줄들."""
    wb = None if os.path.isfile(source) else _live_workbook(source)
    if wb is not None:
        return _sheet_rows(wb.Worksheets(1))
    return load_rows(source)
