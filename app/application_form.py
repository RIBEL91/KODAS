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
# 신청서 작성 창 왼쪽 메뉴(WISE 메뉴 모양): (큰 분류, ((묶음, ((신청서, 메뉴 이름), …)), …))
MENU = (
    ("계약", (
        ("보증금 감액·반환", (
            (REDUCE, "감액 임대보증금 환급"),
            (RETURN, "증액 임대보증금 반환"),
            (EASE, "소득완화 증액보증금 반환"),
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
    m = re.search(r"임대주택의\s*표시\s*:\s*(.+?)(\d+)\s*동\s*(\d+)\s*호", flat)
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
    return f"{r.start.year}년 {r.start.month}월 {r.start.day}일부터  {r.end.year}년 {r.end.month}월 {r.end.day}일까지"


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
            "전환환불": money(back), "감액환급": money(ask), "기존감액": money(abs(old.reduce)), "합계": money(ask + back)})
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
    return COMMON + TABLE[form] + TAIL


def template(form: str) -> str:
    return os.path.join(paths.bundle_dir(), "assets", "신청서", form + ".hwp")


def make(form: str, vals: dict, folder: str) -> str:
    """양식의 {{칸}}을 vals로 채운 한글 파일을 folder에 만든다. 돌려주는 값: 경로."""
    import hwp_fill
    src = template(form)
    if not os.path.isfile(src):
        raise FileNotFoundError(f"신청서 양식이 없습니다: {src}")
    os.makedirs(folder, exist_ok=True)
    who = "-".join(x for x in (vals.get("동", ""), vals.get("호", "")) if x)
    out = os.path.join(folder, f"{form}{(' ' + who) if who else ''}.hwp")
    left = []

    def edit(t: str):
        edits = []
        for m in TOKEN.finditer(t):
            key = m.group(1)
            if key not in vals:
                left.append(key)
            edits.append((m.start(), m.end(), str(vals.get(key, "")).strip() or " "))
        return edits
    hwp_fill.replace(src, out, edit)
    if left:
        raise ValueError("채우지 못한 칸: " + ", ".join(dict.fromkeys(left)))
    return out


def print_file(path: str) -> None:
    """윈도 '인쇄' 명령(한글 HwpPrnMng)으로 기본 프린터에 출력한다."""
    os.startfile(path, "print")
