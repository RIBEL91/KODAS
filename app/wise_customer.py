"""권리의무승계: WISE 고객상담관리에서 동·호로 계약자를 찾아 화면을 읽고 입력시트에 넣는다.

순서: WISE 창 앞으로(최대화 1920×1032 기준 위치) → 고객상담관리 화면인지 확인(아니면 [메뉴 검색]으로 연다)
      → 검색 칸(고객명·생년월일·납부자번호·주민번호·전화번호) 비우기 → 동·호 넣기 → [검색]
      → 고객주소에 그 동·호가 나오면 화면을 한 장 찍어 읽는다 → 계약이력 표는 휠로 맨 아래(최근 계약)까지.
조회만 한다. 저장·수정 단추는 누르지 않는다. Esc를 누르면 멈춘다.

읽는 법: WISE 글씨는 돋움 12px 비트맵이라 Windows OCR이 9를 3으로 잘못 읽는다 → 숫자(주민번호·전화·날짜·면적·
보증금)는 돋움 글꼴로 떠 둔 글자 모양과 픽셀 그대로 맞춰 읽는다(wise_glyph, 굵은 글씨 포함).
이름·관계처럼 한글만 OCR로 읽는다. 주소는 단지 주소(관리소 설정)+동·호로 만들고, 없을 때만 OCR 주소를 쓴다.

입력시트에 넣는 칸: 양도자(D4)·주민번호(D5)·동(D6)·호(D7)·형별(D8, 형별현황에서 계약면적으로 찾음)·
임대차보증금(D9, 기본임대보증금)·최초계약일(D10)·최종계약일(D11)·최종 계약시작일(D12)·계약 종료일(D13)·
양도자 연락처(F21)·양도자 주소(G21). 개인정보는 KODAS에 저장하지 않는다(작업 사본에만 넣음).
"""
from __future__ import annotations

import re
import time

from PIL import Image, ImageDraw, ImageFont

import succession as sc
import wise_glyph
import wise_glyphs
import wise_input as win

WISE_TITLE, WISE_CLASS = "LH-WISE", "CyWindowClass"
SCREEN = "고객상담관리"
SIZE = (1920, 1032)

# ---- WISE 창 왼쪽 위 기준 위치(최대화 1920×1032, 2026-12-01 광주양림2 WISE에서 잼) ----
MENU_SEARCH = (125, 165)
HEAD_BOX = (255, 160, 900, 184)                 # 화면 제목
F_NAME = (410, 224)                             # 검색: 고객명
F_BIRTH = (530, 224)                            # 검색: 생년월일(고객번호)
F_PAYER = (750, 224)                            # 검색: 납부자번호
F_RRN = (937, 224)                              # 검색: 주민번호
F_TEL = (1144, 224)                             # 검색: 전화번호
F_DONG = (727, 255)
F_HO = (774, 255)
SEARCH_BTN = (1845, 224)
MSG_BOX = (560, 1006, 1625, 1026)               # 아래 Message 줄
NAME_BOX = (332, 214, 492, 234)                 # 검색 결과 고객명(칸 안 글자)
# 읽는 칸 (x0, x1, 가운데 y)
C_RRN = (730, 1025, 372)                        # 고객정보: 주민번호 전체
C_ZIP = (380, 432, 399)
ADDR_BOX = (436, 389, 1026, 409)                # 고객주소(OCR)
C_REL1 = (380, 432, 457)
C_TEL1 = (437, 545, 457)
C_REL2 = (380, 432, 484)
C_TEL2 = (437, 545, 484)
C_HOME = (380, 545, 511)
C_AREA = (1167, 1245, 376)                      # 계약면적
C_EXCL = (1446, 1484, 376)                      # 전용
C_COMMON = (1497, 1535, 376)                    # 공용
C_FIRST = (1167, 1247, 408)                     # 최초계약일
C_DEPOSIT = (1185, 1300, 582)                   # 기본임대보증금(굵은 글씨)
HIST_ROWS = (607, 634, 661)                     # 계약이력 표 줄(가운데 y)
H_SIGN = (330, 400)                             # 계약체결일
H_TERM = (556, 706)                             # 계약기간
H_ROUND = (712, 756)                            # 계약차수
HIST_DOWN = (1025, 673)                         # 계약이력 표 세로 스크롤 ▼
CHARS = "0123456789-.,~:/%ABCDEFGHIJKLMNOPQRSTUVWXYZ"
C_COMPLEX = (332, 413, 255)                     # 검색: 단지코드(C00060) — 입력칸이라 테두리 안쪽만 읽는다
C_DONG = (708, 746, 255)
C_HO = (755, 793, 255)
F_COMPLEX = (373, 255)
COMPLEX_NAME_BOX = (422, 247, 538, 264)         # 단지코드 옆 단지명(광주양림2)


class WiseCustomerError(Exception):
    pass


# ---------------- 글자 모양 ----------------
_TABLES: dict = {}


def _render(ch: str, bold: bool) -> Image.Image:
    f = ImageFont.truetype(r"C:\Windows\Fonts\gulim.ttc", 12, index=2)      # 돋움
    img = Image.new("L", (30, 24), 255)
    d = ImageDraw.Draw(img)
    d.fontmode = "1"
    d.text((4, 5), ch, font=f, fill=0)
    if bold:                                    # 윈도 굵게 = 오른쪽으로 1픽셀 번짐
        b = img.copy()
        src, px = img.load(), b.load()
        for y in range(img.height):
            for x in range(1, img.width):
                if src[x - 1, y] == 0:
                    px[x, y] = 0
        img = b
    return img.convert("RGB")


def table(bold: bool = False) -> dict:
    """돋움 12px 글자 모양 열쇠 → 글자. 보통 글씨는 미리 떠 둔 표(wise_glyphs)에 더한다."""
    if bold in _TABLES:
        return _TABLES[bold]
    t = {} if bold else dict(wise_glyphs.GLYPHS)
    top = wise_glyph._Cell(_render("0", bold)).top
    for ch in CHARS:
        try:
            c = wise_glyph._Cell(_render(ch, bold))
        except OSError:
            break
        c.top = top
        runs = c.runs()
        if runs:
            t.setdefault(c.key(runs[0][0], runs[-1][1]), ch)
    _TABLES[bold] = t
    return t


def read_cell(img: Image.Image, box, bold: bool = False, loose: bool = False, half: int = 9) -> str | None:
    """창 그림 img의 칸 (x0, x1, y) 숫자 글자. loose면 모르는 모양을 '?'로 두고 이어 읽는다.
    입력칸은 half=7로 위아래 테두리를 뺀다."""
    x0, x1, y = box
    crop = img.crop((x0 + (2 if half < 9 else 0), y - half, x1 - (2 if half < 9 else 0), y + half))
    tb = table(bold)
    if not loose:
        return wise_glyph.read(crop, tb)
    cell = wise_glyph._Cell(crop)
    out = []
    for s, e in cell.runs():
        part = wise_glyph._split(cell, s, e, tb, {})
        out += part if part is not None else ["?"]
    return "".join(out)


def read_any(img, box) -> str:
    """보통·굵은 글씨 어느 쪽이든 읽히는 대로."""
    for bold in (False, True):
        v = read_cell(img, box, bold)
        if v:
            return v
    return ""


def _ocr(img: Image.Image, box, scale: int = 3) -> str:
    """한글 OCR. 배율에 따라 아무것도 못 읽는 때가 있어 2·3배를 차례로 해 본다."""
    import asyncio

    import wise_ocr
    base = img.crop(box)
    for s in (scale, 2 if scale != 2 else 3):
        crop = base.resize((base.width * s, base.height * s), Image.LANCZOS)
        res = asyncio.run(wise_ocr._recognize(crop))
        text = " ".join(ln.text for ln in res.lines).strip()
        if text:
            return text
    return ""


# ---------------- WISE 다루기 ----------------
class _Wise:
    def __init__(self, log):
        self.log = log
        self.h = win.find_window(WISE_TITLE, WISE_CLASS)
        if not self.h:
            raise WiseCustomerError("WISE가 켜져 있지 않습니다. WISE에 로그인한 뒤 다시 눌러 주세요.")
        win.activate(self.h)
        time.sleep(0.6)
        if not win.is_maximized(self.h):
            win.maximize(self.h)
            time.sleep(1.2)
        l, t, r, b = win.window_rect(self.h)
        if (r - l, b - t) != SIZE:
            raise WiseCustomerError(f"WISE 창 크기가 {r - l}×{b - t}입니다. 1920×1032(최대화, 배율 100%) 화면에서만 읽을 수 있습니다.")
        self.L, self.T = l, t

    def check(self):
        if win.esc_pressed():
            raise WiseCustomerError("Esc를 눌러 멈췄습니다.")

    def at(self, x, y):
        self.check()
        win.click(self.L + x, self.T + y)
        time.sleep(0.25)

    def shot(self) -> Image.Image:
        from PIL import ImageGrab
        win.activate(self.h)
        time.sleep(0.2)
        return ImageGrab.grab((self.L, self.T, self.L + SIZE[0], self.T + SIZE[1]), all_screens=True)

    def head(self) -> str:
        return _ocr(self.shot(), HEAD_BOX)

    def open_screen(self):
        if SCREEN in self.head().replace(" ", ""):
            return
        self.log("WISE: 고객상담관리 화면을 엽니다…")
        for _ in range(3):
            self.at(*MENU_SEARCH)
            win.key("ctrl+a")
            win.type_text(SCREEN)
            time.sleep(1.8)
            win.key("down")
            time.sleep(0.4)
            win.key("enter")
            end = time.time() + 8
            while time.time() < end:
                time.sleep(1)
                if SCREEN in self.head().replace(" ", ""):
                    time.sleep(1)
                    return
        raise WiseCustomerError("WISE에서 고객상담관리 화면을 열지 못했습니다. 화면을 직접 연 뒤 다시 눌러 주세요.")

    def clear(self, pos):
        self.at(*pos)
        win.key("ctrl+a")
        win.key("delete")
        time.sleep(0.1)

    def put(self, pos, text):
        self.at(*pos)
        win.key("ctrl+a")
        win.type_text(text)
        time.sleep(0.15)


def _norm(s: str) -> str:
    """OCR이 9를 3으로, 0을 O로 읽는 것까지 같게 본다."""
    return re.sub(r"\s", "", s).replace("9", "3").replace("O", "0").replace("o", "0")


ALERT_BOX = (757, 432, 1163, 600)               # WISE 알림 창(가운데)
ALERT_OK = (963, 569)


def _alert_text(img) -> str:
    t = _ocr(img, ALERT_BOX, 2)
    return t if "확인" in t and len(t) > 6 else ""


def lookup(dong: str, ho: str, log=None, complex_code: str = "") -> dict:
    """WISE 고객상담관리에서 dong동 ho호 계약자 정보를 읽는다. 결과에 '단지코드'도 넣는다."""
    log = log or (lambda _m: None)
    dong, ho = str(dong).strip(), str(ho).strip()
    w = _Wise(log)
    img = w.shot()
    if _alert_text(img):                         # 지난번 알림 창이 떠 있으면 닫는다
        w.at(*ALERT_OK)
        time.sleep(0.6)
    w.open_screen()
    img = w.shot()
    code = read_cell(img, C_COMPLEX, half=7) or ""
    if not re.fullmatch(r"[A-Z]\d{4,6}", code):
        code = (complex_code or "").strip().upper()
    if not code:
        raise WiseCustomerError("WISE 고객상담관리의 '단지' 칸이 비어 있어 단지코드를 알 수 없습니다.\n"
                                "WISE에서 단지를 한 번 고르거나 아무 세대나 한 번 조회한 뒤 다시 눌러 주세요.")
    log(f"WISE: 단지 {code} · {dong}동 {ho}호를 검색합니다…")
    for pos in (F_NAME, F_BIRTH, F_PAYER, F_RRN, F_TEL):     # 고객명을 지우면 WISE가 검색 칸을 모두 비운다
        w.clear(pos)
    # 조회에는 단지코드가 꼭 있어야 한다. 단지코드를 넣고 Enter → 단지명이 채워지면서 동·호가 비워진다
    w.put(F_COMPLEX, code)
    win.key("enter")
    end = time.time() + 8
    while True:
        time.sleep(0.7)
        img = w.shot()
        if _alert_text(img):
            w.at(*ALERT_OK)
            raise WiseCustomerError(f"WISE에서 단지코드 {code}를 넣지 못했습니다. 단지를 직접 고른 뒤 다시 눌러 주세요.")
        if re.sub(r"\s", "", _ocr(img, COMPLEX_NAME_BOX, 2)):
            break
        if time.time() > end:
            raise WiseCustomerError(f"WISE에서 단지코드 {code}의 단지명이 나오지 않습니다. 단지를 직접 고른 뒤 다시 눌러 주세요.")
    time.sleep(0.6)
    for _try in range(3):                        # 동·호를 넣고 그대로 남아 있는지 확인한 뒤 [검색]
        w.put(F_DONG, dong)
        w.put(F_HO, ho)
        win.key("tab")
        time.sleep(0.5)
        img = w.shot()
        if read_cell(img, C_DONG, half=7) == dong and read_cell(img, C_HO, half=7) == ho:
            break
    else:
        raise WiseCustomerError("WISE 동·호 칸에 값을 넣지 못했습니다.")
    w.at(*SEARCH_BTN)
    want = _norm(f"{dong}동{ho}호")
    img = None
    end = time.time() + 15
    while time.time() < end:
        time.sleep(1.2)
        w.check()
        img = w.shot()
        alert = _alert_text(img)
        if alert:
            w.at(*ALERT_OK)
            raise WiseCustomerError(f"WISE에서 {dong}동 {ho}호를 조회하지 못했습니다.\nWISE 알림: {alert}")
        addr = _ocr(img, ADDR_BOX)
        if want in _norm(addr):
            break
    else:
        msg = _ocr(img, MSG_BOX) if img is not None else ""
        raise WiseCustomerError(f"WISE에서 {dong}동 {ho}호 계약자를 찾지 못했습니다."
                                + (f"\nWISE 메시지: {msg}" if msg else "") + "\nWISE 화면을 확인해 주세요.")
    time.sleep(0.8)                              # 아래 표까지 다 그려질 때
    img = w.shot()
    info = read_screen(img)
    info["주소OCR"] = addr
    # 계약이력: 맨 아래(최근 계약)까지 휠
    rows = info.get("이력") or []
    for _ in range(15):                          # 표 오른쪽 ▼ 단추로 내린다(휠은 이 표에서 안 먹음)
        w.check()
        for _k in range(2):
            w.at(*HIST_DOWN)
        time.sleep(0.3)
        more = read_history(w.shot())
        if not more or (rows and more[-1] == rows[-1]):
            break
        rows = _merge_rows(rows, more)
    info["이력"] = rows
    info["단지코드"] = code
    log("WISE: 화면을 읽었습니다.")
    return info


def _merge_rows(a: list, b: list) -> list:
    out = list(a)
    for r in b:
        if r not in out:
            out.append(r)
    return out


def read_history(img) -> list[dict]:
    rows = []
    for y in HIST_ROWS:
        sign = read_cell(img, (H_SIGN[0], H_SIGN[1], y)) or ""
        term = read_cell(img, (H_TERM[0], H_TERM[1], y), loose=True) or ""
        rnd = read_cell(img, (H_ROUND[0], H_ROUND[1], y)) or ""
        dates = re.findall(r"\d{4}-\d{2}-\d{2}", term)
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", sign) and not dates:
            continue
        rows.append({"체결일": sign, "시작": dates[0] if dates else "", "종료": dates[1] if len(dates) > 1 else "",
                     "차수": rnd})
    return rows


def read_screen(img: Image.Image) -> dict:
    """검색이 끝난 WISE 창 그림에서 값을 읽는다(숫자는 글자 모양, 한글은 OCR)."""
    name = _ocr(img, NAME_BOX)
    name = re.sub(r"[^가-힣]", "", name)
    info = {
        "이름": name,
        "주민": read_cell(img, C_RRN) or "",
        "우편": read_cell(img, C_ZIP) or "",
        "관계1": re.sub(r"[^가-힣]", "", _ocr(img, (C_REL1[0], C_REL1[2] - 10, C_REL1[1], C_REL1[2] + 10))),
        "전화1": read_cell(img, C_TEL1) or "",
        "관계2": re.sub(r"[^가-힣]", "", _ocr(img, (C_REL2[0], C_REL2[2] - 10, C_REL2[1], C_REL2[2] + 10))),
        "전화2": read_cell(img, C_TEL2) or "",
        "집전화": read_cell(img, C_HOME, loose=True) or "",
        "계약면적": read_cell(img, C_AREA) or "",
        "전용": read_cell(img, C_EXCL) or "",
        "공용": read_cell(img, C_COMMON) or "",
        "최초계약일": read_cell(img, C_FIRST) or "",
        "보증금": read_any(img, C_DEPOSIT),
        "이력": read_history(img),
    }
    return info


# ---------------- 입력시트로 ----------------
def to_input(info: dict, dong: str, ho: str) -> dict:
    """읽은 값 → 입력시트 키(succession.SINGLE). 못 읽은 것은 빈칸."""
    def ok_date(s):
        return s if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s or "") else ""

    # 최종 계약 = 계약체결일이 있는 마지막 줄(맨 아래 갱신 예정 줄은 체결일이 비어 있어 뺀다)
    hist = [r for r in info.get("이력") or [] if ok_date(r.get("체결일"))]
    last = hist[-1] if hist else {}
    tel = ""
    for rel, num in ((info.get("관계1"), info.get("전화1")), (info.get("관계2"), info.get("전화2"))):
        if num and "본인" in (rel or ""):
            tel = num
            break
    tel = tel or info.get("전화1") or info.get("집전화", "").replace("?", "")
    rrn = info.get("주민", "")
    data = {
        "양도자": info.get("이름", ""),
        "양도자주민": rrn if re.fullmatch(r"\d{6}-\d{7}", rrn) else "",
        "동": dong, "호": ho,
        "보증금": info.get("보증금", "") if re.fullmatch(r"[\d,]+", info.get("보증금", "") or "") else "",
        "최초계약일": ok_date(info.get("최초계약일")),
        "최종계약일": ok_date(last.get("체결일")),
        "최종계약시작일": ok_date(last.get("시작")),
        "계약종료일": ok_date(last.get("종료")),
        "양도자연락처": tel if re.fullmatch(r"[\d-]{9,14}", tel or "") else "",
        "_계약면적": info.get("계약면적", ""),
        "_전용": info.get("전용", ""),
        "_주소OCR": info.get("주소OCR", ""),
    }
    return data


def _num(v):
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None


def pick_area(areas: list[tuple], contract: str, excl: str) -> str:
    """형별현황 [(구분, 전용, 공용, 기타, 계약면적)]에서 WISE 계약면적·전용면적에 맞는 구분."""
    ca, ex = _num(contract), _num(excl)
    for key, tol in ((4, 0.001), (0, 0.001)):
        for row in areas:
            v = _num(row[key])
            if v is not None and ca is not None and abs(v - ca) <= tol:
                return sc._num_text(row[0])
    for row in areas:
        v = _num(row[0])
        b = _num(row[1])
        if ex is not None and ((v is not None and abs(v - ex) <= 0.001) or (b is not None and abs(b - ex) <= 0.005)):
            return sc._num_text(row[0])
    return ""


def write_input(wb, data: dict) -> dict:
    """작업 통합문서 입력시트에 읽은 값만 넣는다(다른 칸은 그대로). 넣은 칸 {키: 값}을 돌려준다."""
    ws = wb.Worksheets(sc.INPUT)
    wa = wb.Worksheets(sc.AREA)
    areas = [tuple(r) for r in wa.Range(f"A{sc.AREA_FIRST}:E{sc.AREA_LAST}").Value2 if r[0] not in (None, "")]
    put = {k: v for k, v in data.items() if not k.startswith("_") and v}
    form = pick_area(areas, data.get("_계약면적", ""), data.get("_전용", ""))
    if form:
        put["형별"] = form
    unit = {k: sc._num_text(ws.Range(c).Value2) for k, _l, c, _t in sc.UNIT}
    base = " ".join(x for x in (unit.get("도"), unit.get("도로명")) if x)
    if base:
        put["양도자주소"] = f"{base} {data['동']}동 {data['호']}호"
    elif data.get("_주소OCR"):
        a = re.sub(r"\d+\s*동\s*\d+\s*호", f"{data['동']}동 {data['호']}호", data["_주소OCR"])
        put["양도자주소"] = a
    cells = {k: (c, t) for k, _l, c, t in sc.SINGLE}
    for k, v in put.items():
        if k in cells:
            c, t = cells[k]
            sc._put(ws, c, v, t)
    return put
