"""유용한 기능 [신청서 작성](사용자 요청 2026-12-10): WISE 임대차 수정계약서 PDF를 읽어
임대업무 표준서식(2024.12.)의 신청서 3가지를 채운 한글 파일을 만든다.

- 감액 임대보증금 환급 신청서(서식 46)
- 증액 임대보증금 반환 신청서(서식 47)
- 소득완화로 인한 증액 임대보증금 반환 신청서(서식 47)

양식: assets/신청서/{이름}.hwp — 표준서식 모음에서 한 장씩 떼어 예시 값을 {{칸}}으로 바꾼 것(개인정보 없음).
수정계약서 PDF는 글자 위치로 표를 읽는다(한 줄 = 임대차기간 시작일·끝일 사이의 숫자 7개:
계 · 기본 임대보증금 · 감액보증금 환급액 · 증액보증금 납부액 · 기본 월임대료 · 월임대료 증감액 · 증감 후 월임대료).
맨 아래 줄이 이번 수정(변경), 그 위 줄이 당초(없으면 기본 임대보증금·기본 월임대료).
고객 정보는 KODAS 데이터에 저장하지 않는다(만든 한글 파일은 윈도 임시 폴더).
"""
import datetime as dt
import os
import re
from dataclasses import dataclass, field

import paths

FORMS = ("감액 임대보증금 환급 신청서", "증액 임대보증금 반환 신청서", "소득완화로 인한 증액 임대보증금 반환 신청서")
REDUCE, RETURN, EASE = FORMS
DRAFT = "임대차 수정가계약서"           # 서식 81(2026-12-10 추가) — 전환보증금 수정가계약서
# 신청서 작성 창 왼쪽 메뉴(WISE 메뉴 모양): (큰 분류, ((묶음, ((신청서, 메뉴 이름), …)), …))
MENU = (
    ("계약", (
        ("보증금 감액·반환", (
            (REDUCE, "감액 임대보증금 환급"),
            (RETURN, "증액 임대보증금 반환"),
            # (EASE, "소득완화 증액보증금 반환"),   # 2026-12-10 사용자 요청으로 우선 메뉴에서 뺌(서식·코드는 남김)
        )),
        ("수정가계약서", (
            (DRAFT, "임대차 수정가계약서"),
        )),
    )),
)
TOKEN = re.compile(r"\{\{([^{}]+)\}\}")

# 화면에 보일 칸(차례대로): (칸 이름, 설명)
COMMON = (("단지", "단지명"), ("동", "동"), ("호", "호"), ("계약자", "계약자"), ("계약기간", "계약기간"))
TABLE = {
    REDUCE: (("당초_보증금", "당초 임대보증금"), ("당초_증액", "당초 증액보증금"), ("당초_이율", "당초 전환이율"),
             ("당초_월", "당초 월임대료"), ("신청액", "감액신청액"), ("변경_보증금", "변경 임대보증금"),
             ("변경_이율", "변경 전환이율"), ("변경_월", "변경 월임대료"),
             ("전환환불", "전환보증금 환불"), ("감액환급", "감액 임대보증금"), ("기존감액", "기존 감액보증금"), ("합계", "총 환급액 합계")),
    RETURN: (("당초_보증금", "당초 임대보증금"), ("당초_증액", "당초 증액보증금"), ("당초_이율", "당초 전환이율"),
             ("당초_월", "당초 월임대료"), ("변경_보증금", "변경 임대보증금"), ("변경_증액", "변경 증액보증금"),
             ("변경_이율", "변경 전환이율"), ("변경_월", "변경 월임대료"), ("신청액", "증액보증금 반환신청액")),
    EASE: (("당초_보증금", "당초 임대보증금"), ("당초_증액", "당초 증액보증금"), ("당초_이율", "당초 전환이율"),
           ("당초_월", "당초 월임대료"), ("변경_보증금", "변경 임대보증금"), ("기본인상금", "변경 (기본인상금)"),
           ("변경_증액", "변경 증액보증금"), ("변경_이율", "변경 전환이율"), ("변경_월", "변경 월임대료"),
           ("신청액", "증액보증금 반환신청액")),
}
TAIL = (("신청일", "신청일"), ("신청인", "신청인"), ("관리소", "관리소"))
_ROW = (("계", "보증금 계"), ("기본", "기본 임대보증금"), ("감액", "감액보증금 환급액"), ("증액", "증액보증금 납부액"),
        ("기본월", "기본 월임대료"), ("증감", "월임대료 증감액"), ("월", "증감 후 월임대료"))
DRAFT_FIELDS = (
    (("주소표시", "임대주택의 표시"), ("방수", "방의 수"), ("전용", "주거전용면적"), ("주거공용", "주거공용면적"),
     ("기타공용", "그밖의 공용면적"), ("면적합계", "면적 합계"), ("당초_시작", "당초 기간 시작"), ("당초_끝", "당초 기간 끝"))
    + tuple((f"당초_{k}", f"당초 {t}") for k, t in _ROW)
    + (("변경_시작", "변경 기간 시작"), ("변경_끝", "변경 기간 끝"))
    + tuple((f"변경_{k}", f"변경 {t}") for k, t in _ROW)
    + (("납부기한", "특약 증액보증금 납부기한"), ("계약_년", "수정계약일 년"), ("계약_월", "수정계약일 월"),
       ("계약_일", "수정계약일 일"), ("임차인", "임차인 성명"), ("주민번호", "임차인 주민등록번호"),
       ("임차인주소", "임차인 주소"), ("전화", "임차인 전화번호"), ("단지", "대리인 관리소(단지명)")))


class ContractError(Exception):
    pass


@dataclass
class Row:
    start: dt.date
    end: dt.date
    total: int          # 계
    base: int           # 기본 임대보증금
    reduce: int         # 감액보증금 환급액(보통 음수)
    add: int            # 증액보증금 납부액
    base_rent: int      # 기본 월임대료
    rent_diff: int      # 월임대료 증감액
    rent: int           # 증감 후 월임대료


@dataclass
class Contract:
    dong: str = ""
    ho: str = ""
    name: str = ""
    signed: dt.date | None = None       # 수정계약일
    rows: list = field(default_factory=list)

    def before_after(self) -> tuple[Row, Row]:
        new = self.rows[-1]
        if len(self.rows) >= 2:
            return self.rows[-2], new
        old = Row(new.start, new.end, new.base, new.base, 0, 0, new.base_rent, 0, new.base_rent)
        return old, new


# ---------------- 수정계약서 PDF 읽기 ----------------
DATE = re.compile(r"^(\d{4})\.(\d{1,2})\.(\d{1,2})\.?$")
END_DATE = re.compile(r"^[~∼～](\d{4})\.(\d{1,2})\.(\d{1,2})\.?$")
NUM = re.compile(r"^-?[\d,]+$")


def _date(m) -> dt.date:
    return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))


def _int(s: str) -> int:
    return int(s.replace(",", "") or 0)


def read_contract(pdf: str) -> Contract:
    """WISE 임대차 수정계약서 PDF → Contract. 못 읽으면 ContractError."""
    import pymupdf
    try:
        doc = pymupdf.open(pdf)
    except Exception as ex:
        raise ContractError(f"PDF를 열지 못했습니다: {ex}") from ex
    with doc:
        if doc.needs_pass:
            raise ContractError("암호가 걸린 PDF입니다. 암호를 푼 PDF를 넣어 주세요.")
        page = doc[0]
        text = page.get_text("text")
        words = page.get_text("words")
    if "수정계약서" not in text.replace(" ", ""):
        raise ContractError("임대차 수정계약서 PDF가 아닌 것 같습니다(제목 '임대차 수정계약서'를 찾지 못함).\n"
                            "WISE에서 출력한 수정계약서 PDF를 넣어 주세요.")
    c = Contract()
    flat = " ".join(text.split())
    m = re.search(r"임대주택의\s*표시\s*:\s*(.+?)(\d+)\s*동\s*(\d+)\s*호", flat) \
        or re.search(r"()(\d+)\s*동\s*(\d+)\s*호", flat)
    if m:
        c.dong, c.ho = m.group(2), m.group(3)
    c.name = _tenant_name(words)
    m = re.search(r"수정계약일\s*:\s*(\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일", flat)
    if m:
        c.signed = _date(m)
    c.rows = _rows(words)
    if not c.rows:
        raise ContractError("수정계약서의 임대차기간·보증금 표를 읽지 못했습니다.")
    return c


def _tenant_name(words) -> str:
    """임차인 '성 명 :' 줄의 이름(임대인보다 위에 있는 첫 '성명' 줄, 같은 높이에서 ':' 오른쪽 첫 한글 단어)."""
    heads = sorted((w for w in words if w[4] in ("성", "성명")), key=lambda w: w[1])
    for h in heads:
        line = sorted((w for w in words if abs((w[1] + w[3]) / 2 - (h[1] + h[3]) / 2) < 4 and w[0] > h[0]),
                      key=lambda w: w[0])
        colon = next((i for i, w in enumerate(line) if w[4].startswith(":") or w[4].endswith(":")), None)
        if colon is None:
            continue
        after = line[colon:] if line[colon][4] != ":" else line[colon + 1:]
        for w in after:
            name = w[4].lstrip(":").strip()
            if re.fullmatch(r"[가-힣]{2,5}", name) and name not in ("서명", "한국토지주택공사"):
                return name
    return ""


def _rows(words) -> list[Row]:
    """표의 줄: 시작일 단어와 그 아래 '~끝일' 단어 사이 높이에 있는 숫자 7개(왼쪽부터)."""
    starts = [(w, DATE.match(w[4])) for w in words if DATE.match(w[4])]
    ends = [(w, END_DATE.match(w[4])) for w in words if END_DATE.match(w[4])]
    rows = []
    for w, m in sorted(starts, key=lambda it: it[0][1]):
        below = [(e, em) for e, em in ends if e[1] >= w[1] - 1 and abs(e[0] - w[0]) < 40]
        if not below:
            continue
        e, em = min(below, key=lambda it: it[0][1])
        top, bottom = w[1] - 2, e[3] + 2
        nums = sorted((x for x in words if NUM.match(x[4]) and x[0] > max(w[2], e[2])
                       and top <= (x[1] + x[3]) / 2 <= bottom), key=lambda x: x[0])
        if len(nums) != 7:
            raise ContractError(f"{_date(m):%Y.%m.%d} 줄의 금액을 7칸으로 읽지 못했습니다({len(nums)}칸).")
        v = [_int(x[4]) for x in nums]
        rows.append(Row(_date(m), _date(em), *v))
    return rows


# ---------------- 신청서 값 ----------------
def money(n) -> str:
    return f"{n:,}" if n else "-"


def rate_text(rent_change: int, deposit_change: int) -> str:
    """전환이율(%) = 월임대료 변화 × 12 ÷ 보증금 변화 × 100. 3.5 · 7처럼."""
    if not deposit_change or not rent_change:
        return "-"
    r = round(abs(rent_change) * 12 / abs(deposit_change) * 100, 2)
    return (f"{r:.2f}".rstrip("0").rstrip("."))


def spaced(name: str) -> str:
    """표준서식처럼 '박 두 수'."""
    return " ".join(name) if 2 <= len(name) <= 4 else name


def period_text(r: Row) -> str:
    """신청서 계약기간 = 수정계약서 맨 아래 줄의 끝날까지 2년(사용자 지정 2026-12-10).
    예) ~2027.01.31 → 2025년 2월 1일부터 2027년 1월 31일까지."""
    end = r.end
    try:
        two_ago = end.replace(year=end.year - 2)
    except ValueError:                       # 2월 29일
        two_ago = end.replace(year=end.year - 2, day=28)
    start = two_ago + dt.timedelta(days=1)
    return f"{start.year}년 {start.month}월 {start.day}일부터  {end.year}년 {end.month}월 {end.day}일까지"


def date_text(d: dt.date | None) -> str:
    return f"{d.year}년 {d.month}월 {d.day}일" if d else "      년     월     일"


def guess_form(c: Contract) -> str:
    old, new = c.before_after()
    if abs(new.reduce) > abs(old.reduce):
        return REDUCE
    return RETURN


def values(c: Contract, form: str, complex_name: str = "", office: str = "") -> dict:
    """신청서 칸 값(글자). 화면에서 고칠 수 있다."""
    old, new = c.before_after()
    v = {"단지": complex_name, "동": c.dong, "호": c.ho, "계약자": spaced(c.name), "계약기간": period_text(new),
         "신청일": date_text(c.signed), "신청인": spaced(c.name), "관리소": office or (complex_name + "관리소")}
    if form == REDUCE:
        ask = abs(new.reduce) - abs(old.reduce)
        back = max(0, old.add - new.add)               # 증액보증금도 함께 돌려받으면 전환보증금 환불
        v.update({
            "당초_보증금": money(old.total), "당초_증액": money(old.add),
            "당초_이율": rate_text(old.rent_diff, abs(old.reduce) + old.add), "당초_월": money(old.rent),
            "신청액": money(ask), "변경_보증금": money(new.total),
            "변경_이율": rate_text(new.rent - old.rent, ask + back), "변경_월": money(new.rent),
            "전환환불": money(back), "감액환급": money(ask), "기존감액": money(abs(old.reduce)),
            "합계": money(ask + back + abs(old.reduce))})          # 합계 = 전환환불 + 감액 + 기존 감액(사용자 지정 2026-12-10)
    else:
        ask = old.add - new.add
        ease = form == EASE                             # 소득완화 인상분은 전환이 아니라 전환이율이 없다(표준서식 예시)
        v.update({
            "당초_보증금": money(old.total - old.add), "당초_증액": money(old.add),
            "당초_이율": "-" if ease else rate_text(old.rent_diff, abs(old.reduce) + old.add), "당초_월": money(old.rent),
            "변경_보증금": money(new.total - new.add), "변경_증액": money(new.add),
            "변경_이율": "-" if ease or not new.add else rate_text(new.rent_diff, abs(new.reduce) + new.add),
            "변경_월": money(new.rent), "신청액": money(ask)})
        if ease:
            v["기본인상금"] = "-"
    return v


# ---------------- 수정가계약서: WISE 화면 캡처 2장에서 읽기(사용자 요청 2026-12-10) ----------------
# 수정가계약서는 수정계약서 PDF가 아직 없을 때 쓰므로, ① 고객상담관리 ② 전환보증금계산기 화면을
# 사용자가 직접 캡처하면 윈도 한국어 OCR로 글자를 읽어 칸을 채운다. 캡처 그림은 윈도 임시 폴더에만 둔다.
# WISE 글씨가 작아 9를 3으로 읽는 일이 잦다 → 확대·흑백 기준을 바꾼 여러 장을 읽어 칸마다 다수결.
CAPTURES = (("상담", "고객상담관리"), ("계산기", "전환보증금계산기"))
_VARIANTS = ((3, 190), (4, 150), (4, 210), (2, 170), (3, 170))
_DATE = r"(\d{4})[.\-]\s?(\d{1,2})[.\-]\s?(\d{1,2})"
_NUM = r"-?\d{1,3}(?:[,.]\s?\d{3})+|-?\d+"


def read_capture(path: str) -> list:
    """캡처 그림(파일 경로 또는 메모리의 PIL 그림) → 여러 방식으로 읽은 OCR 결과 목록(각각 wise_ocr.Line 목록)."""
    from PIL import Image, ImageOps
    import wise_ocr
    if isinstance(path, str):
        with Image.open(path) as im:
            g = ImageOps.grayscale(im.convert("RGB"))
    else:
        g = ImageOps.grayscale(path.convert("RGB"))
    out = []
    for scale, th in _VARIANTS:
        b = g.resize((g.width * scale, g.height * scale), Image.LANCZOS).point(lambda p, th=th: 255 if p > th else 0)
        lines = wise_ocr.read_image(b.convert("RGB"), 1)
        for ln in lines:                       # 좌표를 원래 그림 기준으로
            for w in ln.words:
                w.left, w.right, w.top, w.bottom = (w.left // scale, w.right // scale, w.top // scale, w.bottom // scale)
                w.x, w.y = (w.left + w.right) // 2, (w.top + w.bottom) // 2
        out.append(sorted(lines, key=lambda ln: (ln.y, ln.left)))
    return out


def _c(s: str) -> str:
    return "".join(s.split())


def _vote(found: list) -> str:
    vals = [v for v in found if v]
    if not vals:
        return ""
    best = max(set(vals), key=lambda v: (vals.count(v), -vals.index(v)))
    return best


def _right_of(lines, starts: tuple, pattern: str) -> str:
    """이름표(compact 글자가 starts 중 하나로 시작) 오른쪽 같은 높이에서 pattern에 맞는 첫 값."""
    for ln in lines:
        t = _c(ln.text)
        hit = next((s for s in starts if s in t), None)
        if not hit:
            continue
        rest = t[t.find(hit) + len(hit):]
        m = re.search(pattern, rest)
        if m:
            return m.group(0)
        h = max(6, ln.words[0].bottom - ln.words[0].top)
        for o in sorted((o for o in lines if o is not ln and abs(o.y - ln.y) <= h and o.left > ln.right - 2),
                        key=lambda o: o.left):
            m = re.search(pattern, _c(o.text))
            if m:
                return m.group(0)
    return ""


def _all_right(lines, starts: tuple, pattern: str) -> list[str]:
    """이름표 오른쪽 같은 높이의 값 모두(왼쪽부터)."""
    for ln in lines:
        t = _c(ln.text)
        hit = next((s for s in starts if s in t), None)
        if not hit:
            continue
        h = max(6, ln.words[0].bottom - ln.words[0].top)
        out = re.findall(pattern, t[t.find(hit) + len(hit):])
        for o in sorted((o for o in lines if o is not ln and abs(o.y - ln.y) <= h and o.left > ln.right - 2),
                        key=lambda o: o.left):
            out += re.findall(pattern, _c(o.text))
        if out:
            return out
    return []


def _num(s: str) -> int | None:
    if not s:
        return None
    d = re.sub(r"[^\d\-]", "", s)
    return int(d) if d not in ("", "-") else None


def _consult_one(lines) -> dict:
    v = {}
    texts = [ln.text for ln in lines]
    flat = " ".join(texts)
    m = re.search(r"([가-힣]{2,4})\s*/\s*만\s*\d+\s*세", flat)
    v["임차인"] = m.group(1) if m else ""
    m = re.search(r"\d{6}\s?-\s?\d{7}", flat)                       # 고객정보 칸의 주민번호(위쪽 검색칸은 ******)
    v["주민번호"] = re.sub(r"\s", "", m.group(0)) if m else ""
    m = re.search(r"01\d-\d{3,4}-\d{4}", flat)                      # 휴대폰번호1(본인)이 먼저 나온다
    v["전화"] = m.group(0) if m else ""
    for t in texts:                                                  # 고객주소: 우편번호 5자리 + 주소 … 동 … 호
        m = re.search(r"(?:^|\s)\d{5}\s+(.+?(\d+)\s*동\s*(\d+)\s*호)", t)
        if m:
            v["주소"], v["동"], v["호"] = " ".join(m.group(1).split()), m.group(2), m.group(3)
            break
    if not v.get("주소"):           # 다른 PC: 우편번호·주소가 따로 읽히면 '고객주소' 이름표 오른쪽 글자를 이어 붙임(2026-12-10)
        addr = re.sub(r"^\d{5}\s*", "", _label_text(lines, "고객주소", exclude="고객주소2"))
        m = re.search(r"^(.+?(\d+)\s*동\s*(\d+)\s*호)", addr)
        if m:
            v["주소"], v["동"], v["호"] = " ".join(m.group(1).split()), m.group(2), m.group(3)
        elif len(addr) >= 6:
            v["주소"] = " ".join(addr.split())
    v["계약면적"] = _right_of(lines, ("계약면적",), r"\d+\.\d+")
    areas = _all_right(lines, ("전용/공용",), r"\d+\.\d+")[:2]       # 전용 / 주거공용
    v["전용"], v["주거공용"] = (areas + ["", ""])[:2]
    v["기본보증금"] = _right_of(lines, ("기본임대보증",), _NUM)
    v["기본임대료"] = _right_of(lines, ("기본임대료",), _NUM)
    v["납부전환"] = _right_of(lines, ("납부전환보증금",), _NUM)
    v["기간"] = _last_period(lines)
    return v


def _label_text(lines, label: str, exclude: str = "") -> str:
    """이름표(label로 시작하는 줄)의 나머지 + 같은 높이 오른쪽 줄 글자를 왼쪽부터 이어 붙인 것."""
    for ln in lines:
        t = _c(ln.text)
        if not t.startswith(label) or (exclude and t.startswith(exclude)):
            continue
        rest = re.sub(r"^\s*" + r"\s*".join(map(re.escape, label)), "", ln.text).strip()
        h = max(6, ln.words[0].bottom - ln.words[0].top)
        edge = min((o.left for o in lines if any(k in _c(o.text) for k in ("계약정보", "계약면적", "최초계약"))
                    and o.left > ln.left), default=10 ** 6)          # 오른쪽 계약정보 칸은 빼고
        right = sorted((o for o in lines if o is not ln and abs(o.y - ln.y) <= h and ln.left < o.left < edge - 5),
                       key=lambda o: o.left)
        return " ".join(x for x in [rest] + [o.text.strip() for o in right] if x).strip()
    return ""


def _last_period(lines) -> str:
    """계약이력 표에서 맨 아래(보이는 마지막) 줄의 계약기간 '2027.01.01|2028.12.31'. 없으면 ''.
    (사용자 요청 2026-12-10: 계약이력을 맨 밑으로 내려 캡처하면 마지막 계약기간을 넣고, 안 보이면 비움)"""
    head = next((ln for ln in lines if "약이력" in _c(ln.text) or "계약이" in _c(ln.text)), None)
    if head is None:
        return ""
    pat = _DATE + r"\s*~\s*" + _DATE
    found = []
    for ln in lines:
        if ln.y <= head.y:
            continue
        m = re.search(pat, _c(ln.text))             # 글자 읽기가 '201 1-1 1-04'처럼 띄우기도 함
        if m:
            g = m.groups()
            found.append((ln.y, "{}.{:0>2}.{:0>2}|{}.{:0>2}.{:0>2}".format(*g)))
    return max(found)[1] if found else ""


def _calc_one(lines) -> dict:
    extra = ""
    for ln in lines:                                    # 납부·환불 탭 모두 금액 칸은 'N 백만원'
        m = re.search(r"(\d+)\s*백\s*만\s*원", ln.text)
        if m:
            extra = m.group(1)
            break
    return {"현재보증금": _right_of(lines, ("현재보증",), _NUM), "현재임대료": _right_of(lines, ("현재임대",), _NUM),
            "기존감액": _right_of(lines, ("기존감액",), _NUM), "추가납부": extra,
            "예상보증금": _right_of(lines, ("예상보증",), _NUM), "예상임대료": _right_of(lines, ("예상임대",), _NUM),
            "증액이율": _right_of(lines, ("증액이",), r"\d+(?:\.\d+)?"),
            "감액이율": _right_of(lines, ("감액이",), r"\d+(?:\.\d+)?")}


def calc_is_refund(path, variants) -> bool:
    """전환보증금계산기 캡처에서 [환불] 탭이 골라져 있으면 True(골라진 탭은 파란 바탕).
    탭은 증액이율 줄과 현재 보증금 줄 사이에 있다. 색으로 못 가리면 '환불가능'·'환불액' 같은 글자로."""
    lines = (variants or [[]])[0]
    top = next((ln for ln in lines if "증액이" in _c(ln.text)), None)
    bot = next((ln for ln in lines if "현재보증" in _c(ln.text)), None)
    try:
        from PIL import Image
        if isinstance(path, str):
            with Image.open(path) as f:
                im = f.convert("RGB")
        else:
            im = path.convert("RGB")
        y0 = top.words[-1].bottom + 2 if top else 0
        y1 = bot.words[0].top - 2 if bot else im.height // 3
        if y1 > y0:
            px = im.load()
            xs = [x for y in range(y0, y1) for x in range(im.width)
                  if (lambda r, g, b: b > 150 and b - r > 70 and b - g > 30)(*px[x, y])]
            if len(xs) > 50:
                cx = sum(xs) / len(xs)              # 파란(골라진) 탭의 가운데
                tabs = {}                           # 탭 글자(안 골라진 탭은 회색 바탕이라 잘 읽힘)
                for ln in lines:
                    if y0 <= ln.y <= y1:
                        for w in ln.words:
                            for name in ("납부", "환불"):
                                if name in _c(w.text):
                                    tabs[name] = w.x
                if len(tabs) == 2:
                    return abs(tabs["환불"] - cx) < abs(tabs["납부"] - cx)
                if "환불" in tabs:
                    return abs(tabs["환불"] - cx) < 25
                if "납부" in tabs:
                    return abs(tabs["납부"] - cx) >= 25
                return cx > im.width * 0.25
    except (OSError, AttributeError, IndexError):
        pass
    words = "".join(_c(ln.text) for ln in lines)
    return any(w in words for w in ("환불가능", "환불액", "환불금액", "환불요청", "예상환불"))


def _voted(variants, one) -> dict:
    rows = [one(lines) for lines in variants or []]
    keys = {k for r in rows for k in r}
    return {k: _vote([r.get(k) if not isinstance(r.get(k), tuple) else "|".join(r[k]) for r in rows]) for k in keys}


def _rate(s: str, default: float) -> float:
    try:
        return float(s or 0) or default
    except ValueError:
        return default


def draft_from_captures(consult, calc, today: dt.date | None = None, complex_name: str = "",
                        refund: bool = False) -> tuple[dict, list[str]]:
    """고객상담관리·전환보증금계산기 캡처(read_capture 결과) → (수정가계약서 칸 값, 확인할 점).
    refund: 계산기 캡처에서 [환불] 탭이 골라져 있음(calc_is_refund)."""
    today = today or dt.date.today()
    v, notes = {}, []
    a = _voted(consult, _consult_one) if consult else {}
    b = _voted(calc, _calc_one) if calc else {}
    if consult:
        v.update({"임차인": a.get("임차인", ""), "주민번호": a.get("주민번호", ""), "전화": a.get("전화", ""),
                  "주소표시": a.get("주소", ""), "임차인주소": a.get("주소", "")})
        total, use, pub = a.get("계약면적", ""), a.get("전용", ""), a.get("주거공용", "")
        v.update({"전용": use, "주거공용": pub, "면적합계": total, "방수": ""})
        try:
            v["기타공용"] = f"{float(total) - float(use) - float(pub):.4f}".rstrip("0").rstrip(".")
        except ValueError:
            v["기타공용"] = ""
        notes.append("주소는 글자 읽기가 틀릴 수 있어 확인해 주세요.")
        for k, label in (("임차인", "임차인 성명"), ("주민번호", "주민등록번호"), ("주소", "주소"), ("전화", "휴대폰번호")):
            if not a.get(k):
                notes.append(f"{label}를 읽지 못했습니다.")
    if consult or calc:
        dep = _num(b.get("현재보증금")) or _num(a.get("기본보증금")) or 0
        rent = _num(b.get("현재임대료")) or _num(a.get("기본임대료")) or 0
        base = _num(a.get("기본보증금")) or dep
        brent = _num(a.get("기본임대료")) or rent
        red = abs(_num(b.get("기존감액")) or 0)
        add0 = max(0, dep - base + red)
        v.update({"당초_계": f"{dep:,}", "당초_기본": f"{base:,}", "당초_감액": f"{-red:,}" if red else "0",
                  "당초_증액": f"{add0:,}", "당초_기본월": f"{brent:,}", "당초_증감": f"{rent - brent:,}",
                  "당초_월": f"{rent:,}"})
        # 계산기 캡처의 납부·환불 탭과 금액(백만원)으로 판단(사용자 요청 2026-12-10, 입력칸 없이)
        new_dep, new_rent = _num(b.get("예상보증금")), _num(b.get("예상임대료"))
        extra = (_num(b.get("추가납부")) or 0) * 1_000_000
        up = _rate(b.get("증액이율"), 6.0)
        down = _rate(b.get("감액이율"), 3.5)
        word = "환불금액" if refund else "추가 납부액"
        if new_dep is not None and new_dep != dep:        # [계산하기]를 눌렀으면 WISE 예상 금액이 기준
            delta = new_dep - dep
            ch = draft_change(v, pay=max(0, delta), refund=max(0, -delta), up=up, down=down)
            if new_rent is not None:
                ch["변경_증감"] = f"{new_rent - brent:,}"
        elif extra:                                       # [계산하기] 전이면 금액 × 이율로 계산
            ch = draft_change(v, pay=0 if refund else extra, refund=extra if refund else 0, up=up, down=down)
            notes.append(f"계산기 {word} {extra // 1_000_000}백만원으로 계산했습니다"
                         f"(증액이율 {up:g}%·감액이율 {down:g}%, 10원 미만 버림). WISE [계산하기] 결과와 맞는지 확인해 주세요.")
        else:
            ch = draft_change(v, up=up, down=down)
            notes.append("계산기 캡처에 추가 납부액·환불금액이 0이라 현재 금액 그대로 넣었습니다. "
                         "계산기에서 금액을 넣고 다시 캡처해 주세요([환불]이면 환불 탭을 고른 채로).")
        v.update(ch)
        v.update({"변경_기본": f"{base:,}", "변경_기본월": f"{brent:,}"})
    for k in PERIOD_KEYS:
        v[k] = ""
    period = a.get("기간", "") if consult else ""
    if period:                                  # 끝날이 오늘 전이면 맨 밑까지 안 내린 것 → 넣지 않음
        m = re.match(_DATE, period.split("|")[1])
        try:
            if m and dt.date(*map(int, m.groups())) < today:
                period = ""
        except ValueError:
            period = ""
    if period:                                  # 계약이력 맨 아래 줄 계약기간 → 당초·변경 기간 모두
        s, e = period.split("|")
        v.update({"당초_시작": s, "당초_끝": e})
        notes.append(f"당초 임대차기간은 계약이력 마지막 줄({s} ~ {e})로 넣었습니다.")
    else:
        notes.append("계약이력에서 계약기간을 못 읽었습니다. 계약이력을 맨 밑까지 내려 캡처하거나 임대차기간을 직접 넣어 주세요.")
    v["납부기한"] = ""
    notes.append("방의 수·변경 기간(시작·끝)·특약 납부기한·사업자등록번호는 한글 파일에 형광펜 빈칸으로 두니 직접 써 주세요.")
    v.update({"계약_년": str(today.year), "계약_월": str(today.month), "계약_일": str(today.day)})
    v["단지"] = complex_name                    # 위 대리인 주택관리공단(주) {단지} 관리소장
    out = {k: v.get(k, "") for k, _ in DRAFT_FIELDS}
    out.update(draft_recalc(out))
    return out, notes


PERIOD_KEYS = ("당초_시작", "당초_끝", "변경_시작", "변경_끝")
# 수정가계약서에서 작성자가 직접 쓰는 칸(사용자 요청 2026-12-10: 값은 넣지 말고 자리만 표시)
# 한글 양식에서 이 칸들은 형광펜(노랑)이 칠해져 있어 빈칸도 눈에 띈다.
HAND_MARKS = {"변경_시작": "      .     .     ", "변경_끝": "~      .     .     ", "납부기한": "        .      .      .",
              "방수": "        ", "사업자번호": "                        "}


def _rent_of(amount: int, rate: float) -> int:
    """보증금 amount를 rate%로 바꾼 월임대료(10원 미만 버림)."""
    return int(amount * rate / 100 / 12) // 10 * 10


def draft_change(v: dict, pay: int = 0, refund: int = 0, up: float = 6.0, down: float = 3.5) -> dict:
    """현재(당초) 보증금·임대료에 추가 납부액·환불금액을 반영한 변경 칸(사용자 요청 2026-12-10).
    납부: 기존 감액보증금부터 감액이율로 메우고, 나머지는 증액이율로 증액보증금(임대료 내림).
    환불: 증액보증금은 증액이율(기적용 전환이율)로 돌려주고, 넘는 몫은 감액이율로 감액보증금(임대료 올림)."""
    add0 = _num(v.get("당초_증액", "")) or 0
    red0 = abs(_num(v.get("당초_감액", "")) or 0)
    inc0 = _num(v.get("당초_증감", "")) or 0
    add, red, inc = add0, red0, inc0
    pay, refund = max(0, pay or 0), max(0, refund or 0)
    if pay:
        fill_red = min(pay, red)
        red -= fill_red
        inc -= _rent_of(fill_red, down)
        add += pay - fill_red
        inc -= _rent_of(pay - fill_red, up)
    if refund:
        back = min(refund, add)
        add -= back
        inc += _rent_of(back, up)
        red += refund - back
        inc += _rent_of(refund - back, down)
    out = {"변경_증액": f"{add:,}", "변경_감액": f"{-red:,}" if red else "0", "변경_증감": f"{inc:,}"}
    for k in ("기본", "기본월"):
        if v.get(f"당초_{k}"):
            out[f"변경_{k}"] = v[f"당초_{k}"]
    merged = dict(v)
    merged.update(out)
    out.update({k: val for k, val in draft_recalc(merged).items() if k.startswith("변경_")})
    return out


def draft_recalc(v: dict) -> dict:
    """수정가계약서 표의 계·증감 후 월임대료를 나머지 칸에서 다시 계산(칸을 고치면 바로).
    계 = 기본 임대보증금 + 증액보증금 납부액 + 감액보증금 환급액(음수), 증감 후 = 기본 월임대료 + 증감액."""
    out = {}
    for p in ("당초", "변경"):
        nums = {k: _num(v.get(f"{p}_{k}", "")) for k in ("기본", "증액", "감액", "기본월", "증감")}
        if nums["기본"] is not None:
            out[f"{p}_계"] = f"{nums['기본'] + (nums['증액'] or 0) - abs(nums['감액'] or 0):,}"
        if nums["기본월"] is not None:
            out[f"{p}_월"] = f"{nums['기본월'] + (nums['증감'] or 0):,}"
    return out


def problems(c: Contract, form: str) -> list[str]:
    """고른 신청서와 수정계약서가 맞지 않아 보이는 점."""
    old, new = c.before_after()
    out = []
    if not c.name:
        out.append("임차인 성명을 찾지 못했습니다.")
    if not (c.dong and c.ho):
        out.append("동·호를 찾지 못했습니다.")
    if form == REDUCE and abs(new.reduce) <= abs(old.reduce):
        out.append("수정계약서에서 감액보증금이 늘지 않았습니다(감액 환급 신청서가 맞는지 확인).")
    if form in (RETURN, EASE) and new.add >= old.add:
        out.append("수정계약서에서 증액보증금이 줄지 않았습니다(반환 신청서가 맞는지 확인).")
    return out


def fields(form: str) -> tuple:
    if form == DRAFT:
        return DRAFT_FIELDS
    return COMMON + TABLE[form] + TAIL


def template(form: str) -> str:
    return os.path.join(paths.bundle_dir(), "assets", "신청서", form + ".hwp")


def _free_path(path: str) -> str:
    """같은 이름 파일이 한글에 열려 있으면(지울 수 없으면) '… (2).hwp'처럼 새 이름을 쓴다."""
    stem, ext = os.path.splitext(path)
    n = 1
    while os.path.exists(path):
        try:
            os.remove(path)
            break
        except OSError:
            n += 1
            path = f"{stem} ({n}){ext}"
    return path


def make(form: str, vals: dict, folder: str) -> str:
    """양식의 {{칸}}을 vals로 채운 한글 파일을 folder에 만든다. 돌려주는 값: 경로."""
    import hwp_fill
    src = template(form)
    if not os.path.isfile(src):
        raise FileNotFoundError(f"신청서 양식이 없습니다: {src}")
    os.makedirs(folder, exist_ok=True)
    m = re.search(r"(\d+)\s*동\s*(\d+)\s*호", vals.get("주소표시", ""))
    who = "-".join(x for x in (vals.get("동", ""), vals.get("호", "")) if x) or (f"{m[1]}-{m[2]}" if m else "")
    out = _free_path(os.path.join(folder, f"{form}{(' ' + who) if who else ''}.hwp"))
    left = []
    vals = dict(vals)
    for k in ("당초_끝", "변경_끝"):                     # 양식 칸은 '~2027.01.31' 모양
        if vals.get(k, "").strip() and not vals[k].strip().startswith("~"):
            vals[k] = "~" + vals[k].strip()
    if form == DRAFT:                                   # 작성자가 손으로 쓰는 칸: 비어 있으면 자리(점)만 표시(2026-12-10)
        for k, mark in HAND_MARKS.items():
            if not vals.get(k, "").strip():
                vals[k] = mark

    def edit(t: str):
        edits = []
        for m in TOKEN.finditer(t):
            key = m.group(1)
            if key not in vals:
                left.append(key)
            val = str(vals.get(key, ""))
            edits.append((m.start(), m.end(), val if val in HAND_MARKS.values() else (val.strip() or " ")))
        return edits
    hwp_fill.replace(src, out, edit)
    if left:
        raise ValueError("채우지 못한 칸: " + ", ".join(dict.fromkeys(left)))
    return out
