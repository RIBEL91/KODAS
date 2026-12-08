"""권리의무승계 서류: '권리의무승계 양식.xlsm'의 입력시트 칸에 값을 넣어 새 엑셀 파일로 저장한다.

양식 구조(2026-12-01, 사용자 '권리의무승계 양식.xlsm'): 노란 칸만 입력, 나머지 시트는 수식으로 입력시트를 읽는다.
- 입력시트: D2 승계일 · D3 관리소명 · F3~I3 도/도로명/행정동/건물명 · D4~D16 양도자·세대 정보 ·
  21행 양도자(계약자) · 22행 양수자(승계자) · D23 양수자 주민번호 · 30~47행 상속인(30행은 양수자 수식).
  H열 미성년 여부는 ○ 또는 빈칸(드롭다운 =$O$15:$O$18).
- 승인원(상속) / 승인원(결혼,이혼) / 협의분할 / 협의분할(행불 등) / 확약서(공탁): 수식만.
  다만 협의분할(행불 등) K5:K12(행불 등 상속인 이름)와 확약서(공탁) K5(이름 외 n명)·K7(법적상속분)은 그 시트 노란 칸.
- 형별현황 A3:D14: 구분(형별)·전용·주거공용·기타 → 승인원의 면적 칸이 VLOOKUP으로 읽는다.

개인정보: 입력값(이름·주민번호·연락처)은 KODAS에 저장하지 않는다. 만든 엑셀은 사용자가 고른 곳에만 남는다.
KODAS 설정에는 단지 값(관리소 주소·형별현황)과 마지막 저장 폴더만 남긴다.
엑셀은 회사 문서보안(DRM) 때문에 파일을 직접 못 읽어서, 언제나 엑셀(COM)로 열고 쓴다.
"""
from __future__ import annotations

import datetime as dt
import os
import re
import shutil

import paths

TEMPLATE_NAME = "권리의무승계 양식.xlsm"
INPUT = "입력시트"
MISSING = "협의분할(행불 등)"
DEPOSIT = "확약서(공탁)"
AREA = "형별현황"
REASONS = ("사망", "혼인", "이혼")
MARK = "○"                    # 미성년 여부
HEIR_FIRST, HEIR_LAST = 30, 47    # 상속인 표 행(30행 = 양수자, 수식)
AREA_FIRST, AREA_LAST = 3, 14

# (키, 이름표, 칸, 종류) — 종류: date 날짜 · money 금액 · num 숫자로 넣기 · area 형별 · text
UNIT = (   # 단지 값: KODAS 설정에 기억
    ("관리소명", "관리소명", "D3", "text"),
    ("도", "도(광역시)", "F3", "text"),
    ("도로명", "시군구+도로명", "G3", "text"),
    ("행정동", "행정동", "H3", "text"),
    ("건물명", "건물명", "I3", "text"),
)
HOUSE = (   # 세대 값: 저장 안 함
    ("승계일", "승계일", "D2", "date"),
    ("양도자", "양도자(계약자)", "D4", "text"),
    ("양도자주민", "양도자 주민등록번호", "D5", "text"),
    ("동", "동", "D6", "num"),
    ("호", "호", "D7", "num"),
    ("형별", "형별", "D8", "area"),
    ("보증금", "임대차보증금", "D9", "money"),
    ("최초계약일", "최초계약일", "D10", "date"),
    ("최종계약일", "최종계약일", "D11", "date"),
    ("최종계약시작일", "최종 계약시작일", "D12", "date"),
    ("계약종료일", "계약 종료일", "D13", "date"),
    ("승계사유", "승계사유", "D14", "reason"),
    ("사유일", "사망일(혼인·이혼일)", "D15", "date"),
    ("등록기준지", "등록기준지", "D16", "text"),
)
GIVER = (   # 21행 양도자(계약자) — 성명은 D4 수식
    ("양도자연락처", "연락처", "F21", "text"),
    ("양도자주소", "주소", "G21", "text"),
    ("양도자미성년", "미성년", "H21", "mark"),
    ("양도자대리인", "대리인 성명", "I21", "text"),
    ("양도자대리인주민", "대리인 주민번호", "J21", "text"),
    ("양도자대리인연락처", "대리인 연락처", "K21", "text"),
)
TAKER = (   # 22·23행 양수자(승계자)
    ("양수자", "성명", "D22", "text"),
    ("양수자주민", "주민등록번호", "D23", "text"),
    ("양수자관계", "관계", "E22", "text"),
    ("양수자연락처", "연락처", "F22", "text"),
    ("양수자주소", "주소", "G22", "text"),
    ("양수자미성년", "미성년", "H22", "mark"),
    ("양수자대리인", "대리인 성명", "I22", "text"),
    ("양수자대리인주민", "대리인 주민번호", "J22", "text"),
    ("양수자대리인연락처", "대리인 연락처", "K22", "text"),
)
# 상속인 표 열: (키, 이름표, 열, 종류). 30행은 C~G가 양수자 수식이라 H~K만 넣는다.
HEIR_COLS = (
    ("성명", "성명", "C", "text"),
    ("주민", "주민등록번호", "D", "text"),
    ("관계", "관계", "E", "text"),
    ("연락처", "연락처", "F", "text"),
    ("주소", "주소", "G", "text"),
    ("미성년", "미성년", "H", "mark"),
    ("대리인", "대리인 성명", "I", "text"),
    ("대리인주민", "대리인 주민번호", "J", "text"),
    ("대리인연락처", "대리인 연락처", "K", "text"),
)
HEIR_FIXED = ("C", "D", "E", "F", "G")       # 30행에서 수식인 열
AREA_COLS = (("구분", "형별(구분)", "A"), ("전용", "전용면적", "B"), ("공용", "주거공용면적", "C"), ("기타", "기타", "D"))
MISSING_CELLS = tuple(f"K{r}" for r in range(5, 13))     # 행불 등 상속인 이름 8칸
DEPOSIT_CELLS = (("공탁대상", "공탁 대상(예: 홍길동 외 1명)", "K5", "text"),
                 ("법적상속분", "법적상속분 금액(원)", "K7", "money"))

SINGLE = UNIT + HOUSE + GIVER + TAKER


class SuccessionError(Exception):
    pass


# ---------------- 값 다듬기 ----------------
def parse_date(s) -> dt.date | None:
    """'2026-06-29', '2026.6.29', '26.6.29', '20260629', '2026년 6월 29일' → 날짜. 빈칸은 None, 틀리면 ValueError."""
    if isinstance(s, dt.datetime):
        return s.date()
    if isinstance(s, dt.date):
        return s
    s = str(s or "").strip()
    if not s:
        return None
    if re.fullmatch(r"\d{8}", s):
        return dt.date(int(s[:4]), int(s[4:6]), int(s[6:]))
    nums = re.findall(r"\d+", s)
    if len(nums) != 3:
        raise ValueError(f"날짜를 알아볼 수 없습니다: {s}")
    y, m, d = (int(n) for n in nums)
    if y < 100:
        y += 2000
    return dt.date(y, m, d)


def fmt_date(d: dt.date | None) -> str:
    return d.strftime("%Y-%m-%d") if d else ""


def parse_money(s) -> int | None:
    if isinstance(s, (int, float)) and not isinstance(s, bool):
        return int(round(s))                 # 엑셀에서 읽은 숫자(18175000.0)
    s = str(s or "").replace(",", "").strip()
    m = re.search(r"-?\d+(\.\d+)?", s)
    return int(round(float(m.group()))) if m else None


def fmt_money(v) -> str:
    n = parse_money(v)
    return f"{n:,}" if n is not None else ""


def _serial(d: dt.date) -> int:
    """엑셀 날짜 일련번호(1900 날짜 체계)."""
    return (d - dt.date(1899, 12, 30)).days


def _from_serial(v) -> dt.date | None:
    if isinstance(v, dt.datetime):
        return v.date()
    try:
        return dt.date(1899, 12, 30) + dt.timedelta(days=int(float(v)))
    except (TypeError, ValueError):
        return None


def _num_text(v) -> str:
    """엑셀에서 읽은 숫자(209.0)를 글자로(209). 형별처럼 소수는 그대로."""
    if v is None:
        return ""
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else repr(v).rstrip("0").rstrip(".")
    return str(v).strip()


def check(data: dict) -> list[str]:
    """만들기 전에 고쳐야 할 것들(빈 목록이면 통과)."""
    errs = []
    for key, label, _cell, kind in SINGLE:
        v = data.get(key, "")
        if kind == "date" and str(v).strip():
            try:
                parse_date(v)
            except ValueError:
                errs.append(f"{label}: 날짜를 알아볼 수 없습니다 ({v})")
        if kind == "reason" and str(v).strip() and v not in REASONS:
            errs.append(f"{label}: {'·'.join(REASONS)} 중 하나여야 합니다")
    for key, label in (("양도자주민", "양도자 주민등록번호"), ("양수자주민", "양수자 주민등록번호")):
        v = str(data.get(key, "")).strip()
        if v and not re.match(r"\d{6}", v):
            errs.append(f"{label}: 앞 6자리(생년월일)가 숫자여야 승인원 생년월일이 나옵니다")
    if not str(data.get("양도자", "")).strip():
        errs.append("양도자(계약자) 이름을 넣어 주세요")
    if not str(data.get("양수자", "")).strip():
        errs.append("양수자(승계자) 이름을 넣어 주세요")
    return errs


def target_sheet(reason: str) -> str:
    """승계사유에 맞는 승인원 시트(만든 파일을 열면 이 시트가 보인다)."""
    return "승인원(결혼,이혼)" if reason in ("혼인", "이혼") else "승인원(상속)"


def default_name(data: dict) -> str:
    bits = ["권리의무승계"]
    dong, ho = str(data.get("동", "")).strip(), str(data.get("호", "")).strip()
    if dong or ho:
        bits.append(f"{dong}-{ho}")
    if str(data.get("양수자", "")).strip():
        bits.append(str(data["양수자"]).strip())
    name = "_".join(bits)
    return re.sub(r'[\\/:*?"<>|]', "", name) + ".xlsm"


# ---------------- 양식 ----------------
def bundled_template() -> str:
    return os.path.join(paths.bundle_dir(), "assets", "양식", TEMPLATE_NAME)


def template_path() -> str:
    """사용자 양식(KODAS 데이터\\양식). 없으면 번들 빈 양식을 꺼내 둔다 — 사용자가 고친 양식은 덮지 않는다."""
    folder = paths.sub_dir("양식")
    path = os.path.join(folder, TEMPLATE_NAME)
    if not os.path.isfile(path):
        src = bundled_template()
        if not os.path.isfile(src):
            raise SuccessionError(f"기본 양식이 없습니다: {src}")
        shutil.copy2(src, path)
    return path


# ---------------- 엑셀 ----------------
def _com():
    try:
        import pythoncom
        import win32com.client
    except ImportError as e:
        raise SuccessionError("엑셀 연결 모듈(pywin32)이 없습니다.") from e
    return pythoncom, win32com.client


def _new_excel():
    """사용자가 쓰는 엑셀과 따로 노는 보이지 않는 엑셀."""
    _pc, client = _com()
    try:
        xl = client.DispatchEx("Excel.Application")
    except Exception as e:
        raise SuccessionError("엑셀을 열 수 없습니다. 엑셀이 설치돼 있는지 확인해 주세요.") from e
    xl.Visible = False
    xl.DisplayAlerts = False
    try:
        xl.AutomationSecurity = 3          # 매크로는 실행하지 않는다(파일 안 매크로는 그대로 남음)
    except Exception:
        pass
    return xl


def _put(ws, cell: str, value, kind: str):
    rng = ws.Range(cell)
    s = "" if value is None else str(value).strip()
    if s == "":
        rng.Value2 = None
        return
    if kind == "date":
        rng.Value2 = _serial(parse_date(s))
    elif kind == "money":
        n = parse_money(s)
        rng.Value2 = n if n is not None else s
    elif kind in ("num", "area"):
        try:
            f = float(s)
            rng.Value2 = int(f) if f.is_integer() and "." not in s else f
        except ValueError:
            rng.Value2 = s
    elif kind == "mark":
        rng.Value2 = MARK if s in (MARK, "O", "o", "0", "예", "Y", "y", "1", "true", "True") else None
    else:
        # 0으로 시작하는 숫자(전화번호 등)·긴 숫자가 숫자로 바뀌지 않게 글자로 넣는다
        rng.Value2 = "'" + s if re.fullmatch(r"[\d.]+", s) else s


def _input_cells() -> list[tuple[str, str]]:
    """입력시트에서 지울 노란 칸 전체(시트, 칸)."""
    out = [(INPUT, c) for _k, _l, c, _t in SINGLE]
    out += [(INPUT, f"{col}{HEIR_FIRST}") for _k, _l, col, _t in HEIR_COLS if col not in HEIR_FIXED]
    out += [(INPUT, f"{col}{r}") for r in range(HEIR_FIRST + 1, HEIR_LAST + 1) for _k, _l, col, _t in HEIR_COLS]
    out += [(MISSING, c) for c in MISSING_CELLS]
    out += [(DEPOSIT, c) for _k, _l, c, _t in DEPOSIT_CELLS]
    return out


def fill(wb, data: dict, areas: list[dict]):
    """열린 통합문서 wb의 입력 칸을 data로 채운다(빈 값은 지운다)."""
    try:
        ws = wb.Worksheets(INPUT)
        wm = wb.Worksheets(MISSING)
        wd = wb.Worksheets(DEPOSIT)
        wa = wb.Worksheets(AREA)
    except Exception as e:
        raise SuccessionError("양식 시트(입력시트·형별현황 등)를 찾지 못했습니다. 양식 파일을 확인해 주세요.") from e
    for _k, _l, c, kind in SINGLE:
        _put(ws, c, data.get(_k, ""), kind)
    heirs = data.get("상속인") or []
    for i, r in enumerate(range(HEIR_FIRST, HEIR_LAST + 1)):
        row = heirs[i] if i < len(heirs) else {}
        for key, _l, col, kind in HEIR_COLS:
            if r == HEIR_FIRST and col in HEIR_FIXED:
                continue
            _put(ws, f"{col}{r}", row.get(key, ""), kind)
    # 상속인 연번: 31행은 양식에 수식이 비어 있어 32행부터 오류가 났다 → 수식을 채운다
    ws.Range(f"B{HEIR_FIRST + 1}").Formula = f'=IF(C{HEIR_FIRST + 1}="","",B{HEIR_FIRST}+1)'
    missing = data.get("행불") or []
    for i, c in enumerate(MISSING_CELLS):
        _put(wm, c, missing[i] if i < len(missing) else "", "text")
    for key, _l, c, kind in DEPOSIT_CELLS:
        _put(wd, c, data.get(key, ""), kind)
    if areas is not None:
        for i, r in enumerate(range(AREA_FIRST, AREA_LAST + 1)):
            row = areas[i] if i < len(areas) else {}
            for key, _l, col in AREA_COLS:
                _put(wa, f"{col}{r}", row.get(key, ""), "area" if key == "구분" else "num")
            # 계약면적(E) = 합계 수식(E9 아래는 양식에 수식이 없어 채운다)
            wa.Range(f"E{r}").Formula = f'=IF(A{r}="","",SUM(B{r}:D{r}))'
        # 형별 드롭다운이 12줄 모두 고르게
        try:
            v = ws.Range("D8").Validation
            v.Delete()
            v.Add(3, 1, 1, f"={AREA}!$A${AREA_FIRST}:$A${AREA_LAST}")
        except Exception:
            pass


def make(data: dict, areas: list[dict], out_path: str, template: str | None = None) -> str:
    """양식을 out_path로 복사하고 칸을 채워 저장한다. 승계사유에 맞는 승인원 시트를 펼쳐 둔다."""
    errs = check(data)
    if errs:
        raise SuccessionError("\n".join(errs))
    src = template or template_path()
    if os.path.abspath(src).lower() == os.path.abspath(out_path).lower():
        raise SuccessionError("양식 파일 자체에는 저장할 수 없습니다. 다른 이름으로 골라 주세요.")
    pythoncom, _client = _com()
    pythoncom.CoInitialize()
    xl = wb = None
    try:
        shutil.copyfile(src, out_path)
        xl = _new_excel()
        wb = xl.Workbooks.Open(os.path.abspath(out_path), UpdateLinks=0)
        fill(wb, data, areas)
        xl.Calculate()
        try:
            wb.Worksheets(target_sheet(data.get("승계사유", ""))).Activate()
        except Exception:
            pass
        wb.Save()
        return out_path
    except SuccessionError:
        raise
    except PermissionError as e:
        raise SuccessionError(f"파일을 저장할 수 없습니다(같은 이름 파일이 열려 있나요?): {out_path}") from e
    except Exception as e:
        raise SuccessionError(f"엑셀에 쓰는 중 문제가 생겼습니다: {e}") from e
    finally:
        if wb is not None:
            try:
                wb.Close(False)
            except Exception:
                pass
        if xl is not None:
            try:
                xl.Quit()
            except Exception:
                pass
        pythoncom.CoUninitialize()


def _open_books():
    """지금 사용자 엑셀에 열린 통합문서 중 권리의무승계 양식(입력시트+승인원 시트가 있는 것)."""
    _pc, client = _com()
    try:
        xl = client.GetActiveObject("Excel.Application")
    except Exception:
        return []
    out = []
    try:
        for wb in xl.Workbooks:
            names = {s.Name for s in wb.Worksheets}
            if INPUT in names and AREA in names and ("승인원(상속)" in names or "승인원(결혼,이혼)" in names):
                out.append(wb)
    except Exception:
        pass
    return out


def read_open() -> tuple[str, dict, list[dict]]:
    """열려 있는 권리의무승계 엑셀의 입력값을 읽는다 → (파일 이름, 값, 형별현황). 없으면 SuccessionError."""
    pythoncom, _client = _com()
    pythoncom.CoInitialize()
    try:
        books = _open_books()
        if not books:
            raise SuccessionError("엑셀에 열린 권리의무승계 양식이 없습니다.\n양식 파일을 엑셀로 연 뒤 다시 눌러 주세요.")
        wb = books[0]
        ws = wb.Worksheets(INPUT)

        def val(sheet, cell, kind):
            v = sheet.Range(cell).Value2
            if v is None or v == "":
                return ""
            if kind == "date":
                if isinstance(v, (int, float)):
                    return fmt_date(_from_serial(v))
                try:
                    return fmt_date(parse_date(v))
                except ValueError:
                    return str(v)
            if kind == "money":
                return fmt_money(v)
            if kind == "mark":
                return MARK if str(v).strip() else ""
            return _num_text(v)

        data = {k: val(ws, c, t) for k, _l, c, t in SINGLE}
        heirs = []
        for r in range(HEIR_FIRST, HEIR_LAST + 1):
            heirs.append({k: val(ws, f"{col}{r}", t) for k, _l, col, t in HEIR_COLS})
        data["상속인"] = heirs
        wm = wb.Worksheets(MISSING)
        data["행불"] = [val(wm, c, "text") for c in MISSING_CELLS]
        wd = wb.Worksheets(DEPOSIT)
        for k, _l, c, t in DEPOSIT_CELLS:
            data[k] = val(wd, c, t)
        wa = wb.Worksheets(AREA)
        areas = []
        for r in range(AREA_FIRST, AREA_LAST + 1):
            areas.append({k: val(wa, f"{col}{r}", "text") for k, _l, col in AREA_COLS})
        return wb.Name, data, areas
    except SuccessionError:
        raise
    except Exception as e:
        raise SuccessionError(f"엑셀을 읽는 중 문제가 생겼습니다: {e}") from e
    finally:
        pythoncom.CoUninitialize()


def make_blank(src: str, dst: str):
    """사용자 양식(src)에서 노란 입력 칸과 형별현황을 모두 비운 빈 양식(dst)을 만든다(번들용)."""
    pythoncom, _client = _com()
    pythoncom.CoInitialize()
    xl = wb = None
    try:
        shutil.copyfile(src, dst)
        xl = _new_excel()
        wb = xl.Workbooks.Open(os.path.abspath(dst), UpdateLinks=0)
        for sheet, cell in _input_cells():
            wb.Worksheets(sheet).Range(cell).Value2 = None
        fill(wb, {}, [])
        wb.Worksheets(INPUT).Activate()
        wb.Worksheets(INPUT).Range("D2").Select()
        wb.Save()
    finally:
        if wb is not None:
            try:
                wb.Close(False)
            except Exception:
                pass
        if xl is not None:
            try:
                xl.Quit()
            except Exception:
                pass
        pythoncom.CoUninitialize()
