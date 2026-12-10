"""서식(txt) 읽기 · 빈칸 채우기 · 웹한글 본문용 HTML 만들기.

서식 파일 형식 (UTF-8):
    제목: 갱신계약 체결 안내({날짜:갱신월|월} 갱신)
    수신자: {주소} {이름} 귀하          ← '내부결재'면 수신자를 넣지 않는다
    구분: 재임대·갱신계약
    이름칸: 받는 분 이름                 ← (선택) 이름 입력칸에 보일 설명
    1안: 갱신계약 사전서류 제출 안내(내부결재)  ← (선택) 서식\\1안 폴더의 내부결재 서식을 1안으로,
                                           이 서식을 2안으로 함께 작성한다(수신자는 2안에만)
    메모: LH-WISE > … > 출력              ← (선택) 작성자에게만 보이는 메모
    분야: 시설                           ← (선택) 시작 화면 분야(임대·시설·주거복지·주택관리). 없으면 임대
    주기: 매월                           ← (선택) 목록의 '매월 작성'('매주'면 '매주 작성') 묶음에 둔다. 없으면 '수시 작성'
    입력: {숫자:전월누적=0}               ← (선택) 본문에 안 나오고 계산에만 쓰는 입력칸(여러 줄 가능)
    이월: 전월누적 <- 누적                 ← (선택) 작성을 마치면 '누적' 값을 다음 작성 때 '전월누적' 처음 값으로
    묶음: 갱신계약                        ← (선택) 서식 고르기의 펼침 묶음(갱신계약·예비입주자·기타 …)
    순서: 99                             ← (선택) 묶음 안 차례. 없으면 파일 번호 차례
    선택안: 1_가; 2_나                   ← (선택) 서식\선택안 폴더의 서식을 골라 2안·3안…으로 함께 작성
    없음표시: 소명대상 없음               ← (선택) 선택안 옆에 이 체크칸을 두고, 체크하면 선택안을 빼고
                                           1안 제목 끝 괄호 안에 ', 소명대상 없음'을 붙인다
    선택안버튼: 미갱신세대 계약체결 촉구안내 ← (선택) 선택안을 체크칸 대신 이 단추로 2안에 붙인다(처음엔 안 붙음).
                                           선택안 이름은 서식\선택안 폴더 또는 목록의 서식 이름
    ---
    본문 …

빈칸
- {이름} {주소}                       : 공문마다 입력
- {관리소} {단지명} {담당자} {전화번호}  : 기본정보(처음 한 번 입력)
- {날짜:항목|형식}                     : 같은 항목은 한 번만 입력. 형식은 아래 FORMATS
- {입력:항목}                         : 글자로 직접 적는 칸(예: 날짜를 2026. 10. 25.처럼 수기로)
- {입력:항목=처음값}                   : 처음 값이 들어 있는 입력칸
- {선택:항목=36|46|51}                 : 체크해서 고르는 칸(여러 개 가능). 고른 것을 '36, 51'처럼 넣는다
- {선택값:항목}                        : 표 줄에 쓰면 고른 것마다 그 줄을 하나씩 만들고 이 자리에 그 값을 넣는다
- {선택:형별=단지:평형|형}              : 고를 것을 단지기본정보의 평형1~6에서 가져온다. '|' 뒤는 넣는 모양:
                                       형 51 · 면적 51.93 · 형별 51형(전용면적 51.93㎡) · (없으면) 51.93
                                       {선택값:형별|형}처럼 표 줄에서도 쓴다
- {선택:형별=단지:형}                  : 단지기본정보 평형을 형으로 묶어 고른다(59.59·59.76 → 59 하나). 36, 59처럼 넣는다
- {숫자:항목} {숫자:항목=3200}          : 숫자 칸(1,234처럼 쉼표를 넣어 보여 준다)
- {금액:항목}                         : 금액 칸. 113560 → 금113,560원(금일십일만삼천오백육십원)
- {계산:이름=식}                       : 다른 칸으로 계산한 값. 예: {계산:금액=수량*단가}
                                       + - * / ( )와 내림(x,10)·반올림·올림·합, 단지기본정보는 단지:평형1
- {단지:항목}                         : 단지기본정보(파일 → 단지기본정보)의 값. 예: {단지:관리소명}
- {기록:항목=0}                        : 자격검증 기록(관계철)에서 그 달(갱신월·검색월) 줄의 값. 예: {기록:총계=0}
                                       항목: 총계·세대주·배우자·세대원·차수. 기록이 없으면 '=' 뒤 값
- {문서링크}                          : 자동 작성 때 홈넷 [문서링크]로 '{입력:차수}차' 결과 통보 문서를 넣는 자리
- {심사결과링크}                       : 같은 차수의 '입주자격심사 결과' 문서를 넣는 자리
- {소명안내링크}                       : 같은 갱신월의 '소명 안내' 문서를 넣는 자리
- {중복입주링크}                       : {선택:분기=1|2|3|4}로 고른 분기의 '중복입주 검색결과 통보' 문서를 넣는 자리
꾸밈(원본 공문 모양 그대로 옮길 때)
- [굵게]…[/굵게]  [밑줄]…[/밑줄]  [빨강]…[/빨강]  [형광]…[/형광] : 글자 꾸밈(겹쳐 써도 된다)
- 표 칸 맨 앞 [배경:#FFF2CC]                      : 칸 배경색, [선없음] : 칸 테두리 없음(절차표 화살표 칸)
- 본문에 [빨강]을 직접 쓴 서식은 중요한 날짜를 저절로 빨갛게 하지 않는다(원본 그대로)
표
- '|'로 시작하는 줄이 이어지면 표. 첫 줄(또는 '|---|' 위의 줄들)이 머리글.
- 칸 안 줄바꿈은 <br>, '^'는 위 칸과 합치기, '<'는 왼쪽 칸과 합치기.
"""
import datetime as dt
import os
import re
from dataclasses import dataclass, field
from html import escape
from html.parser import HTMLParser

WEEKDAYS = "월화수목금토일"
DATE_RE = re.compile(r"\{날짜:([^{}|]+)(?:\|([^{}]+))?\}")
INPUT_RE = re.compile(r"\{입력:([^{}|=]+)(?:=([^{}]*))?\}")      # 수기 입력 칸: 적은 글자 그대로 들어간다
NUM_RE = re.compile(r"\{(숫자|금액):([^{}|=]+)(?:=([^{}]*))?\}")  # 숫자·금액 칸(값은 '입력:이름'에 담긴다)
CHOICE_RE = re.compile(r"\{선택:([^{}|=]+)=([^{}]*)\}")           # 체크해서 고르는 칸: {선택:형별=36|46|51}
CHOICE_ROW_RE = re.compile(r"\{선택값:([^{}|=]+)(?:\|([^{}]+))?\}")   # 고른 것마다 줄을 되풀이하는 자리
CHOICE_SEP = ", "
CALC_RE = re.compile(r"\{계산:([^{}=]+)=([^{}]+)\}")
COMPLEX_RE = re.compile(r"\{단지:([^{}|=]+)\}")
RECORD_RE = re.compile(r"\{기록:([^{}|=]+)(?:=([^{}]*))?\}")   # 자격검증 기록(관계철) 값: values['기록:총계']
RECORD_PREFIX = "기록:"
TYPE_RE = re.compile(r"\{유형:([^{}]+)\}")     # {유형:영구=제10조|국민·행복=제9조}: 기본정보의 임대유형에 맞는 글자만
FIELD_RE = re.compile(r"\{([^{}:|]+)\}")
COMPLEX_PREFIX = "단지:"
# 단지기본정보 값(이름 → 값). 프로그램이 시작할 때와 단지기본정보를 저장할 때 set_complex로 채운다.
COMPLEX: dict[str, str] = {}


def choice_source(spec: str) -> list[str]:
    """{선택:이름=…}의 고를 것들. '36|46|51'은 그대로, '단지:평형'은 단지기본정보 평형칸의 값,
    '단지:형'은 그 평형을 형 숫자로 묶은 것(59.59·59.76 → 59)."""
    s = (spec or "").strip()
    if s.startswith(COMPLEX_PREFIX):
        name = s[len(COMPLEX_PREFIX):].split("|")[0].strip()
        if name in ("평형", "형"):
            vals = [COMPLEX.get(f"평형{i}", "").strip() for i in range(1, 21)]     # 평형 추가로 20칸까지
            if name == "형":
                vals = list(dict.fromkeys(fmt_choice(v, "형") for v in vals))
        else:
            vals = COMPLEX.get(name, "").split(",")
        return [v.strip() for v in vals if v.strip()]
    return [x.strip() for x in s.split("|") if x.strip()]


def choice_style(spec: str) -> str:
    """'단지:평형|형' → '형' (넣는 모양). 글자로 늘어놓은 것('36|46')에는 모양이 없다."""
    s = (spec or "").strip()
    return s.split("|", 1)[1].strip() if s.startswith(COMPLEX_PREFIX) and "|" in s else ""


def fmt_choice(value: str, style: str = "") -> str:
    """고른 평형 값을 넣는 모양으로: '51.93' → 형 '51' · 면적 '51.93' · 형별 '51형(전용면적 51.93㎡)'."""
    v = str(value or "").strip()
    if style in ("형", "형별"):
        m = re.match(r"\d+", v)
        n = m.group(0) if m else v
        if style == "형":
            return n
        area = re.sub(r"[^\d.]", "", v)
        return f"{n}형(전용면적 {area}㎡)" if area and area != n else f"{n}형"
    if style == "면적":
        return re.sub(r"[^\d.]", "", v) or v
    return v


def choice_label(value: str, suffix: str = "") -> str:
    """체크칸 글자: 형별에서 평형 값(51.93)이면 '51형(51.93㎡)', 아니면 '36형'처럼."""
    if suffix == "형" and re.fullmatch(r"\d+\.\d+", str(value).strip()):
        return f"{fmt_choice(value, '형')}형({value}㎡)"
    return f"{value}{suffix}"


def set_complex(values: dict) -> None:
    COMPLEX.clear()
    COMPLEX.update({str(k): str(v or "") for k, v in (values or {}).items()})
PERSON_KEYS = ("이름", "주소")
INFO_KEYS = ("관리소", "단지명", "담당자", "전화번호")
INTERNAL = "내부결재"
COLLECTED_DIR = "수집한 서식"   # 서식 폴더 안: 홈넷 대장에서 모아 자동으로 만든 서식(목록에 보임)
FIRST_DIR = "1안"      # 서식 폴더 안: 다른 서식의 1안으로만 쓰는 내부결재 서식(목록에는 안 보임)
OPTION_DIR = "선택안"   # 서식 폴더 안: 다른 서식에 2안·3안…으로 골라 붙이는 서식(목록에는 안 보임)

# 아직 고치지 않은 서식 표시(0000년, 00월, OOO, ○○ 등)를 찾는다.
# 숫자 바로 뒤의 0(10,000원·1,200세대처럼 계산·입력한 값)은 서식 표시가 아니다.
_UNFILLED_RE = re.compile(r"(?<![\d,])(?:0000|00월|00일|00세대|00차|0,000|000(?![0-9]))|OOO|ooo|○○|0\*0")


def fmt_date(d: dt.date, style: str = "") -> str:
    """2025 공문서 작성법: 연월일은 숫자 뒤에 마침표, '일' 뒤에도 마침표를 찍는다.
    형식: (기본)요일 2026. 11. 6.(금) / 일 2026. 11. 6. / 월 2026년 11월 /
    월만 11월 / 년월 26년 11월 / 년 2026년 / 분기 2026년 4분기 / 점·점요일은 일·요일과 같다(옛 서식 호환)
    관리업무(월별·주별) 서식 형식: 공문 2026. 11. 6. / 공문요일 2026. 11. 6.(금) / 일자 2026년 11월 6일 /
    일요일 2026년 11월 6일(금) / 월일 11월 6일 / 월일요일 11월 6일(금) / 년월점 2026. 11. / 점월 2026. 11월 /
    짧은월 '26. 11월 / 짧은년 '26년 / 두자리년 26년 / 짧은년월 '26년 11월 / 분기만 4분기"""
    wd = WEEKDAYS[d.weekday()]
    style = (style or "요일").strip()
    if style in ("요일", "점요일"):
        return f"{d.year}. {d.month}. {d.day}.({wd})"
    if style == "표점":      # 칸이 좁은 표 안: 2026.8.25
        return f"{d.year}.{d.month}.{d.day}"
    if style in ("일", "점"):
        return f"{d.year}. {d.month}. {d.day}."
    if style == "월":
        return f"{d.year}년 {d.month}월"
    if style == "월만":
        return f"{d.month}월"
    if style == "년월":
        return f"{d.year % 100}년 {d.month}월"
    if style == "년":
        return f"{d.year}년"
    if style == "분기":
        return f"{d.year}년 {(d.month - 1) // 3 + 1}분기"
    yy = f"{d.year % 100:02d}"
    more = {
        "공문": f"{d.year}. {d.month}. {d.day}.",
        "공문요일": f"{d.year}. {d.month}. {d.day}.({wd})",
        "일자": f"{d.year}년 {d.month}월 {d.day}일",
        "일요일": f"{d.year}년 {d.month}월 {d.day}일({wd})",
        "월일": f"{d.month}월 {d.day}일",
        "월일요일": f"{d.month}월 {d.day}일({wd})",
        "년월점": f"{d.year}. {d.month}.",
        "점월": f"{d.year}. {d.month}월",
        "짧은월": f"'{yy}. {d.month}월",
        "짧은년": f"'{yy}년",
        "두자리년": f"{yy}년",                              # 26년 (예비자 정기 심사결과 제목)
        "짧은년월": f"'{yy}년 {d.month}월",
        "분기만": f"{(d.month - 1) // 3 + 1}분기",
        "짧은일": f"'{yy}. {d.month}. {d.day}.",          # '26. 12. 7.
        "짧은붙은일": f"'{yy}.{d.month}.{d.day}.",         # '26.12.7.
        "붙은일": f"{d.year}.{d.month:02d}.{d.day:02d}.",      # 2026.12.07. (임대운영 안내문 서식 표의 0000.00.00.)
        "짧은점일": f"’{yy}.{d.month:02d}.{d.day:02d}.",
        "월일점": f"{d.month}.{d.day}.",                   # 12.24.
        "일긴요일": f"{d.year}년 {d.month}월 {d.day}일({wd}요일)",
    }
    if style in more:
        return more[style]
    raise ValueError(f"알 수 없는 날짜 형식입니다: {style}")


DATE_STYLES = ("요일", "일", "월", "월만", "년월", "년", "분기", "점", "점요일",
               "공문", "공문요일", "일자", "일요일", "월일", "월일요일",
               "년월점", "점월", "짧은월", "짧은년", "짧은년월", "분기만", "표점",
               "짧은일", "짧은붙은일", "월일점", "일긴요일", "붙은일", "짧은점일", "두자리년")
# 날짜 칸이 달만 고르는 칸이 되는 형식. 월·월만·년월은 칸 이름이 '…월'일 때만(임대 서식 그대로),
# 아래 형식은 이름과 상관없이 달만 고른다(관리업무 서식).
MONTH_STYLES = ("년월점", "점월", "짧은월", "짧은년", "짧은년월", "분기만")
DAY_STYLES = ("요일", "일", "점", "점요일", "공문", "공문요일", "일자", "일요일", "월일", "월일요일",
              "짧은일", "짧은붙은일", "월일점", "일긴요일")

# ---------------- 금액·숫자·계산 ----------------
_DIGITS = "영일이삼사오육칠팔구"
_SMALL = ["", "십", "백", "천"]
_BIG = ["", "만", "억", "조"]


def korean_number(n: int) -> str:
    """113560 → 일십일만삼천오백육십 (공문 금액 표기)."""
    if n == 0:
        return "영"
    out, b = [], 0
    while n:
        n, chunk = divmod(n, 10000)
        if chunk:
            s = ""
            for i, ch in enumerate(f"{chunk:04d}"):
                if ch != "0":
                    s += _DIGITS[int(ch)] + _SMALL[3 - i]
            out.append(s + _BIG[b])
        b += 1
    return "".join(reversed(out))


def fmt_amount(text: str) -> str:
    digits = re.sub(r"[^\d]", "", str(text or ""))
    if not digits:
        return ""
    n = int(digits)
    return f"금{n:,}원(금{korean_number(n)}원)"


def to_number(text) -> float:
    s = re.sub(r"[^\d.\-]", "", str(text or ""))
    try:
        return float(s) if s not in ("", "-", ".") else 0.0
    except ValueError:
        return 0.0


def fmt_number(x: float) -> str:
    return f"{int(round(x)):,}" if abs(x - round(x)) < 1e-9 else f"{x:,.2f}"


_FUNCS = {
    # 39.85*3200 = 127519.99999… 같은 소수 오차로 한 단위 내려가지 않게 먼저 반올림해 둔다
    "내림": lambda x, unit=1: (round(x, 6) // unit) * unit,
    "반올림": lambda x, unit=1: round(round(x, 6) / unit) * unit,
    "올림": lambda x, unit=1: -((-round(x, 6)) // unit) * unit,
    "합": lambda *xs: sum(xs),
}


def evaluate(expr: str, env: dict[str, float]) -> float:
    """계산식을 안전하게 계산한다. 칸 이름(공백·괄호가 있어도 됨), + - * / ( ), 내림·반올림·올림·합."""
    import ast
    names = sorted(env, key=len, reverse=True)
    py, local = expr, {}
    for i, n in enumerate(names):
        if n in py:
            py = py.replace(n, f" _v{i} ")
            local[f"_v{i}"] = env[n]
    py = py.replace("×", "*").replace("÷", "/").strip()
    tree = ast.parse(py, mode="eval")

    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.Name):
            if node.id in local:
                return float(local[node.id])
            raise ValueError(f"모르는 칸 이름: {node.id}")
        if isinstance(node, ast.BinOp):
            a, b = ev(node.left), ev(node.right)
            ops = {ast.Add: a + b, ast.Sub: a - b, ast.Mult: a * b}
            if type(node.op) in ops:
                return ops[type(node.op)]
            if isinstance(node.op, (ast.Div, ast.FloorDiv)):
                return 0.0 if b == 0 else (a / b if isinstance(node.op, ast.Div) else a // b)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -ev(node.operand)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS:
            return float(_FUNCS[node.func.id](*[ev(a) for a in node.args]))
        raise ValueError("계산식에 쓸 수 없는 글자가 있습니다")
    return ev(tree)


def compute(calcs: dict[str, str], values: dict) -> dict[str, str]:
    """계산 칸들의 값을 구한다(이름 → 쉼표 넣은 글자). 계산 칸끼리 서로 참조해도 되도록 몇 번 되풀이한다.
    입력칸 값은 values의 '입력:이름'에서, 단지기본정보는 '단지:평형1'처럼 쓴다."""
    env = {COMPLEX_PREFIX + k: to_number(v) for k, v in COMPLEX.items()}
    env.update({k[3:]: to_number(v) for k, v in values.items() if k.startswith("입력:")})
    out: dict[str, str] = {}
    for _ in range(len(calcs) + 1):
        changed = False
        for name, expr in calcs.items():
            try:
                x = evaluate(expr, env)
            except (ValueError, SyntaxError, ZeroDivisionError, TypeError):
                s = "(계산식 오류)"
            else:
                s = fmt_number(x)
                if env.get(name) != x:
                    env[name], changed = x, True
            if out.get(name) != s:
                out[name], changed = s, True
        if not changed:
            break
    return out


def calcs_in(text: str) -> dict[str, str]:
    return {m.group(1).strip(): m.group(2).strip() for m in CALC_RE.finditer(text)}


EXTERNAL_RECEIVER = "외부유통문서"


@dataclass
class Template:
    path: str
    title: str
    receiver: str
    group: str
    body: str
    name_hint: str = ""
    first: str = ""         # 1안으로 함께 작성할 내부결재 서식 이름(서식\1안 폴더)
    memo: str = ""          # 작성자에게만 보이는 메모(공문 본문에는 들어가지 않음)
    area: str = "임대"      # 시작 화면의 분야(임대·시설·주거복지·주택관리)
    cycle: str = "수시"     # 서식 목록 묶음: 매월 작성 / 수시 작성
    options: list = field(default_factory=list)   # 골라서 2안·3안…으로 붙일 서식 이름(서식\선택안 폴더)
    none_label: str = ""    # 선택안 대상이 없을 때 체크하는 칸 이름(예: 소명대상 없음)
    receiver_convert: str = ""   # 머리말 '수신자변환: 갱신대상생성' — WISE 갱신대상 엑셀을 '동 호 입주자 귀하' 수신자 엑셀로 바꿔 넣는 단추
    attach_hwp: str = ""     # 머리말 '붙임한글: 붙임1 국민임대 갱신계약 사전 서류제출 안내문' — 날짜를 채운 한글 안내문을 첨부파일로 올린다(renewal_notice)
    attach_hint: str = ""    # 머리말 '붙임엑셀안내: …' — [📎 붙임 엑셀 넣기] 옆에 보일 안내 글(어디서 받은 엑셀인지)
    upload_hint: str = ""    # 머리말 '수신자엑셀안내: …' — [📎 업로드할 엑셀 고르기] 옆에 보일 안내 글
    attach_excel: str = ""   # 머리말 '붙임엑셀: 붙임 정기주택 검색' — 엑셀을 넣으면 열기 암호를 건 사본을 이 이름으로 1안 첨부파일에 올린다
    options_hidden: bool = False  # 머리말 '선택안가림: 예' — 선택안(2안·3안…)을 화면에서 가리고 쓰지 않는다
    option_button: str = ""  # 머리말 '선택안버튼: …' — 선택안을 체크칸 대신 이 이름의 단추로 붙였다 뗐다 한다(처음엔 안 붙음)
    bundle: str = ""        # 서식 고르기의 펼침 묶음 이름(없으면 구분으로 묶는다)
    order: int = 0          # 묶음 안 차례(0이면 파일 번호 차례)
    extras: list = field(default_factory=list)   # 본문에 안 나오고 계산에만 쓰는 입력칸(머리말 '입력:')
    carry: list = field(default_factory=list)    # 작성 후 다음 기본값으로 넘길 값 [(받을 칸, 줄 칸)]
    external_receiver: bool = False   # 머리말 '수신자찾기: 외부유통문서' — 수신자를 외부유통문서에서 검색해 넣는다
    multi_receiver: bool = False   # 머리말 '수신자행추가: 예' — 동·호 칸 대신 [행추가]로 수신자 2, 3 …을 더 넣는다
    name_after: str = ""    # 머리말 '이름칸뒤: 회신기한' — 받는 분 이름 칸을 이 칸 바로 아래에 둔다
    front: list = field(default_factory=list)    # 머리말 '앞칸: 계약자' — 이 입력칸을 받는 분 이름 칸 위에 둔다
    masks: list = field(default_factory=list)    # 머리말 '가림: 이름, 양도인' — 공문에 넣을 때 이름 가운데를 가린다(오영철 → 오ㅇ철)

    @property
    def _number(self) -> str:
        """파일 이름 앞 번호: '01_…' → '01', 관리업무 서식 '월별13_…' → '13'"""
        return re.sub(r"^(월별|주별|분기별|연도별|수시)", "", self.file_name.partition("_")[0])

    @property
    def sort_key(self) -> int:
        """묶음 안에서 놓이는 차례: '순서:'가 있으면 그것, 없으면 파일 번호."""
        no = self._number
        return self.order or (int(no) if no.isdigit() else 0)

    @property
    def file_name(self) -> str:
        return os.path.splitext(os.path.basename(self.path))[0]

    @property
    def label(self) -> str:
        """목록 표시 이름: '01_예비입주자 …' → '01. 예비입주자 …', '월별13_저장품 구입' → '13. 저장품 구입'"""
        _, _, rest = self.file_name.partition("_")
        return f"{self._number}. {rest}" if rest else self.file_name

    def _all_text(self) -> str:
        return "\n".join((self.title, self.receiver, self.body))

    def date_fields(self) -> list[tuple[str, str]]:
        """[(항목, 대표 형식)] 처음 나온 순서. 같은 항목은 한 번만.
        달 형식으로 먼저 나왔어도 하루 날짜 형식이 함께 쓰이면 하루를 고르는 칸으로 한다."""
        seen: dict[str, str] = {}
        for m in DATE_RE.finditer(self._all_text() + chr(10) + chr(10).join(self.extras)):   # 머리말 '입력:'의 날짜 칸도
            name, style = m.group(1).strip(), (m.group(2) or "요일").strip()
            if name not in seen or (seen[name] not in DAY_STYLES and style in DAY_STYLES
                                    and seen[name] in MONTH_STYLES):
                seen[name] = style
        return list(seen.items())

    def _input_matches(self):
        text = self._all_text() + "\n" + "\n".join(self.extras)
        found = [(m.start(), m.group(1).strip(), "입력", m.group(2)) for m in INPUT_RE.finditer(text)]
        found += [(m.start(), m.group(2).strip(), m.group(1), m.group(3)) for m in NUM_RE.finditer(text)]
        found += [(m.start(), m.group(1).strip(), "선택", "") for m in CHOICE_RE.finditer(text)]
        return sorted(found)

    def input_options(self) -> dict[str, list[str]]:
        """{선택:항목=36|46|51} 칸 이름 → 고를 것들(처음 나온 것 기준)."""
        out: dict[str, list[str]] = {}
        for m in CHOICE_RE.finditer(self._all_text() + "\n" + "\n".join(self.extras)):
            out.setdefault(m.group(1).strip(), choice_source(m.group(2)))
        return out

    def input_fields(self) -> list[str]:
        """{입력:항목}·{숫자:항목}·{금액:항목} 칸 이름. 처음 나온 순서, 같은 항목은 한 번만."""
        return list(dict.fromkeys(name for _, name, _, _ in self._input_matches()))

    def input_kinds(self) -> dict[str, str]:
        """칸 이름 → 입력·숫자·금액"""
        out: dict[str, str] = {}
        for _, name, kind, _ in self._input_matches():
            out.setdefault(name, kind)
        return out

    def input_defaults(self) -> dict[str, str]:
        """칸 이름 → 처음 값({숫자:단가=3200}의 3200). 처음 값이 있는 칸만."""
        out: dict[str, str] = {}
        for _, name, _, default in self._input_matches():
            if default and default.strip() and name not in out:
                out[name] = default.strip()
        return out

    def uses(self, key: str) -> bool:
        return "{" + key + "}" in self._all_text()

    @property
    def internal(self) -> bool:
        return self.receiver.strip() in ("", INTERNAL)

    @property
    def hangul_html(self) -> str:
        """'임대운영 관련 안내문 서식' 한글파일에서 그대로 복사한 본문(서식\\한글본문\\…html). 없으면 ''."""
        return hangul_path(self.path)


# ---------------- 한글파일 그대로 넣는 본문 ----------------
# 한글에서 본문을 복사하면 클립보드 HTML 안에 한글 원본 데이터(<!--[data-hwpjson]…-->)가 함께 들어간다.
# 웹한글은 이것으로 문단·표·글자 모양을 원본 그대로 살린다(사용자가 복사·붙여넣기 해 보니 깔끔했다, 2026-12-08).
# 서식\한글본문\<서식 이름>.html에 그 HTML을 두고, 칸({날짜:…} 등)은 HTML과 원본 데이터 양쪽에서 채운다.
HANGUL_DIR = "한글본문"
HANGUL_MARK = "<!--KODAS-HANGUL-->"
_HWPJSON = "<!--[data-hwpjson]"
_SPLIT_TOKEN_RE = re.compile(r"\{(?:[^{}<>]|<[^<>]*>)*?\}")
_TAG_IN_TOKEN_RE = re.compile(r"<[^<>]*>")


def hangul_path(tpl_path: str) -> str:
    """서식 파일(…\\서식\\1안\\x.txt) → …\\서식\\한글본문\\1안\\x.html (있을 때만)."""
    if not tpl_path:
        return ""
    d = os.path.dirname(os.path.abspath(tpl_path))
    rel = [os.path.splitext(os.path.basename(tpl_path))[0]]
    while d and os.path.basename(d) != "서식":
        rel.insert(0, os.path.basename(d))
        parent = os.path.dirname(d)
        if parent == d:
            return ""
        d = parent
    p = os.path.join(d, HANGUL_DIR, *rel) + ".html"
    return p if os.path.isfile(p) else ""


def is_hangul(body_html: str) -> bool:
    return body_html.startswith(HANGUL_MARK)


def _hangul_parts(raw: str) -> tuple[str, str, str]:
    """(HTML 앞부분, 한글 원본 데이터 JSON, 뒷부분)."""
    i = raw.find(_HWPJSON)
    if i < 0:
        return raw, "", ""
    a = i + len(_HWPJSON)
    b = raw.find("-->", a)
    return raw[:a], raw[a:b], raw[b:]


def _escaped_values(values: dict, esc) -> dict:
    return {k: esc(v) if isinstance(v, str) else v for k, v in values.items()}


_P_RE = re.compile(r"<p\b[^>]*>.*?</p>", re.S | re.I)
_ATTACH_HEAD_RE = re.compile(r"^\s*붙임(?![과을의이에은])")
_ITEM_NO_RE = re.compile(r"^\d+\.\s*")
_WS = " \t\xa0\u3000"


def _p_text(p_html: str) -> str:
    import html as _html
    t = re.sub(r"<!\[if[^>]*>.*?<!\[endif\]>", "", p_html, flags=re.S)
    return _html.unescape(re.sub(r"<[^>]*>", "", t))


class _PChars:
    """문단 HTML의 글자(태그 밖)를 한 글자씩 다루고, 고친 뒤 태그는 그대로 두고 다시 짓는다."""

    def __init__(self, p_html: str):
        import html as _html
        self.parts = re.split(r"(<!\[if[^>]*>.*?<!\[endif\]>|<[^>]*>)", p_html, flags=re.S)
        self.chars = []                    # [글자, 조각 번호]
        for i, part in enumerate(self.parts):
            if i % 2 == 0 and part:
                self.chars += [[c, i] for c in _html.unescape(part)]

    @property
    def text(self) -> str:
        return "".join(c for c, _ in self.chars)

    def owner(self, k: int) -> int:
        if self.chars:
            return self.chars[min(max(k, 0), len(self.chars) - 1)][1]
        return next((i for i in range(0, len(self.parts), 2) if i > 0), 0)

    def delete(self, a: int, b: int) -> None:
        del self.chars[a:b]

    def insert(self, k: int, s: str, like: int | None = None) -> None:
        o = self.owner(k if like is None else like)
        self.chars[k:k] = [[c, o] for c in s]

    def html(self) -> str:
        import html as _html
        out = list(self.parts)
        for i in range(0, len(out), 2):
            out[i] = ""
        for c, i in self.chars:
            out[i] += c
        for i in range(0, len(out), 2):
            out[i] = _html.escape(out[i], quote=False).replace(" ", "&nbsp;")
        return "".join(out)


def fix_attach_block(body: str, tab: str | None = None) -> str:
    """한글 본문의 붙임 줄을 공문서 모양으로 맞춘다(사용자 요청 2026-12-08).
    붙임은 왼쪽 끝 + 두 칸, 둘째 줄부터 탭(1. 아래에 맞춤), 마지막 줄 끝에 두 칸 + '끝.',
    하나뿐이면 번호 없이 '붙임  ○○ 1부.  끝.', 문서수령증은 뺀다."""
    tab = TAB_MARK if tab is None else tab
    ps = list(_P_RE.finditer(body))
    out, pos, k = [], 0, 0
    while k < len(ps):
        m = ps[k]
        if not _ATTACH_HEAD_RE.match(_p_text(m.group(0))) or not _p_text(m.group(0)).strip()[2:].strip():
            k += 1
            continue
        block = [m]
        if "끝." not in _p_text(m.group(0)):
            j = k + 1
            while j < len(ps) and body[block[-1].end():ps[j].start()].strip() == "":
                t = _p_text(ps[j].group(0))
                if not t.strip() or _ATTACH_HEAD_RE.match(t):
                    break
                if not (t[:1] in _WS or _ITEM_NO_RE.match(t)) and t.strip() != "끝.":
                    break
                block.append(ps[j])
                j += 1
                if "끝." in t:
                    break
        keep = [b for i, b in enumerate(block) if i == 0 or "문서수령증" not in _p_text(b.group(0))]
        n = len(keep)
        new = []
        for i, b in enumerate(keep):
            pc = _PChars(b.group(0))
            t = pc.text
            e = t.rfind("끝.")                       # 끝.과 그 앞 빈칸을 지우고 마지막 줄에 다시 붙인다
            if e >= 0:
                s0 = e
                while s0 > 0 and t[s0 - 1] in _WS:
                    s0 -= 1
                pc.delete(s0, e + 2)
            t = pc.text
            r = len(t)
            while r > 0 and t[r - 1] in _WS:
                r -= 1
            pc.delete(r, len(t))
            t = pc.text
            l = 0
            while l < len(t) and t[l] in _WS:
                l += 1
            pc.delete(0, l)
            start = 0
            if i == 0:                               # '붙임' 뒤 빈칸 → 두 칸
                t = pc.text
                q = 2
                while q < len(t) and t[q] in _WS:
                    q += 1
                pc.delete(2, q)
                pc.insert(2, "  ", like=1)
                start = 4
            t = pc.text
            mno = _ITEM_NO_RE.match(t[start:])
            if mno:
                pc.delete(start, start + mno.end())
            if n > 1:
                pc.insert(start, f"{i + 1}. ", like=start)
            if i > 0:
                pc.insert(0, tab, like=0)
            if i == n - 1:
                pc.insert(len(pc.text), "  끝.", like=len(pc.text) - 1)
            h_ = pc.html()
            h_ = re.sub(r"(margin-left|text-indent)\s*:\s*-?[\d.]+\w*;?", "", h_[:h_.find(">") + 1]) + h_[h_.find(">") + 1:]
            new.append(h_)
        out.append(body[pos:block[0].start()])
        out.append("".join(new))
        pos = block[-1].end()
        k = ps.index(block[-1]) + 1
    out.append(body[pos:])
    return "".join(out)


_ITEM_HEAD_RE = re.compile(r"^([ \t\xa0　]*)([가-하]\.)([ \t\xa0　]*)(?=\S)")


def fix_item_space(body: str) -> str:
    """'가. 나. 다.' 항목은 앞 두 칸·뒤 한 칸: '  가. 제출서류'(사용자 요청 2026-12-09)."""
    def one(m):
        pc = _PChars(m.group(0))
        mm = _ITEM_HEAD_RE.match(pc.text)
        if not mm or (mm.group(1) == "\xa0\xa0" and mm.group(3) == "\xa0"):
            return m.group(0)
        a = mm.end(2)
        pc.delete(a, mm.end(3))
        pc.insert(a, "\xa0", like=a - 1)
        pc.delete(0, mm.end(1))                      # 앞은 두 칸: '  가. 제출서류'
        pc.insert(0, "\xa0\xa0", like=0)
        return pc.html()
    body = _P_RE.sub(one, body)
    return _P_RE.sub(_num_item_lead, body)


_NUM_ITEM_RE = re.compile(r"^([ \t\xa0\u3000]*)(\d{1,2}\))(?=[ \t\xa0]*\S)")


def _num_item_lead(m):
    """'1) 2)' 항목은 앞에 네 칸: '    1) 최종월 …'(사용자 요청 2026-12-09)."""
    pc = _PChars(m.group(0))
    mm = _NUM_ITEM_RE.match(pc.text)
    if not mm or mm.group(1) == "\xa0" * 4:
        return m.group(0)
    pc.delete(0, mm.end(1))
    pc.insert(0, "\xa0" * 4, like=0)
    return pc.html()


_LEAD_SPACE_RE = re.compile(r"(</(?:span|a)>\s*(?:<a\b[^>]*>\s*)?(?:<span\b[^>]*>)+)( +)")
HANGUL_FONT = "굴림체"
_FONT_DECL_RE = re.compile(r"(?:mso-[a-z-]*-)?font-family\s*:\s*[^;\"]*;?", re.I)
_STYLED_TAG_RE = re.compile(r"<(span|p|td)\b([^>]*)>", re.I)


def unify_font(body: str, font: str = HANGUL_FONT) -> str:
    """본문 글씨체를 모두 굴림체로(사용자 요청 2026-12-08). 한글 원본은 영문·숫자 조각에
    글꼴이 빠져 웹한글 기본 글꼴로 나오므로, 글자 칸(span·p·td)마다 굴림체를 준다."""
    def one(m):
        tag, attrs = m.group(1), m.group(2)
        decl = f"font-family:{font};mso-fareast-font-family:{font};mso-ascii-font-family:{font};"
        sm = re.search(r'style="([^"]*)"', attrs)
        if sm:
            st = _FONT_DECL_RE.sub("", sm.group(1))
            attrs = attrs[:sm.start()] + f'style="{decl}{st}"' + attrs[sm.end():]
        else:
            attrs += f' style="{decl}"'
        return f"<{tag}{attrs}>"
    return _STYLED_TAG_RE.sub(one, body)


def table_font_sizes(raw: str) -> list:
    """한글 본문 HTML의 맨 위 표마다 가장 많이 쓴 글자 크기(pt). 안쪽 표는 바깥 표에 넣어 센다.
    기안 창(웹한글)에서 고쳐 저장한 본문(한글 원본 데이터 없음)은 글자 크기가 그대로 들어가므로 []
    — 칸마다 다른 크기(예: '(미제출 포함)' 7pt)를 지킨다."""
    import collections
    if _HWPJSON not in raw:
        return []
    i = raw.find("<body")
    j = raw.find(_HWPJSON)
    body = raw[i if i >= 0 else 0:j if j >= 0 else len(raw)]
    out, depth, start = [], 0, 0
    for m in re.finditer(r"<(/?)table\b", body, re.I):
        if not m.group(1):
            if depth == 0:
                start = m.start()
            depth += 1
        elif depth:
            depth -= 1
            if depth == 0:
                seg = body[start:m.end()]
                c = collections.Counter(re.findall(r"font-size:\s*([\d.]+)pt", seg))
                out.append(float(c.most_common(1)[0][0]) if c else 0)
    return out


def unify_font_json(js: str, font: str = HANGUL_FONT) -> str:
    """한글 원본 데이터(JSON)의 글자 모양 글꼴(f1~f7: 한글·영문·한자·일어·외국어·기호·사용자)을 모두 굴림체로.
    웹한글은 이 데이터로 글꼴을 그린다(칸을 채운 자리가 맑은 고딕으로 나오던 것)."""
    import json as _json
    try:
        data = _json.loads(js)
    except ValueError:
        return js
    for cp in (data.get("cp") or {}).values():
        for k in range(1, 8):
            if f"f{k}" in cp:
                cp[f"f{k}"] = font
                cp[f"t{k}"] = 1
    return _json.dumps(data, ensure_ascii=False)


def fill_hangul(raw: str, values: dict, dates: dict, extras: list | None = None) -> str:
    """한글 본문 HTML의 칸을 채운다. HTML 쪽은 HTML 이스케이프, 원본 데이터(JSON) 쪽은 JSON 문자열로."""
    import html as _html
    import json as _json
    head, js, tail = _hangul_parts(raw)
    i = head.find("<body")
    pre, body = (head[:i], head[i:]) if i >= 0 else ("", head)
    # 한글은 글자 모양이 바뀌는 곳마다 span을 나눠 '{', '단지명', '}'처럼 칸 하나가 조각나기도 한다.
    # 칸 안의 태그는 칸 뒤로 옮겨(지우지 않으므로 짝은 그대로) 칸을 한 덩어리로 만든다.
    body = _SPLIT_TOKEN_RE.sub(
        lambda m: _TAG_IN_TOKEN_RE.sub("", m.group(0)) + "".join(_TAG_IN_TOKEN_RE.findall(m.group(0))), body)
    if not js:      # 기안 창에서 고쳐 저장한 본문: 글자 조각 맨 앞 빈칸이 넣을 때 사라져('결과를다음과') 고정 빈칸으로
        body = _LEAD_SPACE_RE.sub(lambda m: m.group(1) + "&nbsp;" * len(m.group(2)), body)
    body = fix_attach_block(body)
    body = fix_item_space(body)
    body = unify_font(body)
    hv = _escaped_values(values, lambda v: _html.escape(v, quote=False))
    jv = _escaped_values(values, lambda v: _json.dumps(v, ensure_ascii=False)[1:-1])
    out = pre + fill(body, hv, dates, extras)
    if js:
        out += fill(unify_font_json(js), jv, dates, extras) + tail
    return HANGUL_MARK + out


def hangul_replace(raw: str, old: str, new: str) -> str:
    """HTML과 원본 데이터에서 처음 나오는 old를 하나씩 바꾼다(문서링크 표식 넣기)."""
    head, js, tail = _hangul_parts(raw)
    return head.replace(old, new, 1) + js.replace(old, new, 1) + tail


def _bundle_name(b: str) -> str:
    """예전 묶음 이름을 지금 이름으로: PDF로 넣은 서식 → 나의 업로드 공문(서식 파일은 그대로 둔다)."""
    b = b.strip()
    return "나의 업로드 공문" if b == "PDF로 넣은 서식" else b


def parse(text: str, path: str = "") -> Template:
    head, sep, body = text.replace("\r\n", "\n").partition("\n---\n")
    if not sep:
        raise ValueError(f"서식에 '---' 구분줄이 없습니다: {os.path.basename(path)}")
    meta, extras, carry = {}, [], []
    for line in head.splitlines():
        k, colon, v = line.partition(":")
        if not colon:
            continue
        k, v = k.strip(), v.strip()
        if k == "입력":             # 여러 줄 쓸 수 있다
            extras += [m.group(0) for m in re.finditer(r"\{[^{}]+\}", v)]
        elif k == "이월":
            a, arrow, b = v.partition("<-")
            if arrow:
                carry.append((a.strip(), b.strip()))
        else:
            meta[k] = v
    if not meta.get("제목"):
        raise ValueError(f"서식에 '제목:' 줄이 없습니다: {os.path.basename(path)}")
    cycle = meta.get("주기", "").strip()
    return Template(path=path, title=meta["제목"], receiver=meta.get("수신자", INTERNAL),
                    group=meta.get("구분", "기타"), body=body.strip("\n"),
                    name_hint=meta.get("이름칸", ""), first=meta.get("1안", ""),
                    memo=meta.get("메모", ""), area=meta.get("분야", "") or "임대",
                    cycle=cycle if cycle in ("매월", "매주") else "수시",
                    options=[x.strip() for x in meta.get("선택안", "").split(";") if x.strip()],
                    none_label=meta.get("없음표시", ""), option_button=meta.get("선택안버튼", ""),
                    receiver_convert=meta.get("수신자변환", ""), attach_excel=meta.get("붙임엑셀", "").strip(),
                    attach_hwp=meta.get("붙임한글", "").strip(), upload_hint=meta.get("수신자엑셀안내", "").strip(),
                    attach_hint=meta.get("붙임엑셀안내", "").strip(),
                    options_hidden=meta.get("선택안가림", "").strip() in ("예", "1", "true", "True"), bundle=_bundle_name(meta.get("묶음", "")),
                    order=int(meta["순서"]) if meta.get("순서", "").isdigit() else 0,
                    extras=extras, carry=carry,
                    external_receiver=meta.get("수신자찾기", "") == EXTERNAL_RECEIVER,
                    multi_receiver=meta.get("수신자행추가", "").strip() in ("예", "1", "true", "True"),
                    name_after=meta.get("이름칸뒤", ""),
                    front=[x.strip() for x in re.split(r"[,，;]", meta.get("앞칸", "")) if x.strip()],
                    masks=[x.strip() for x in re.split(r"[,，;]", meta.get("가림", "")) if x.strip()])


def load(path: str) -> Template:
    with open(path, encoding="utf-8-sig") as f:
        return parse(f.read(), path)


def load_all(folder: str) -> tuple[list[Template], list[str]]:
    """폴더의 서식을 모두 읽는다. (서식 목록, 읽지 못한 파일 설명)"""
    items, errors = [], []
    for name in sorted(os.listdir(folder)):
        if not name.lower().endswith(".txt") or name.startswith(("_", "~")):
            continue
        try:
            items.append(load(os.path.join(folder, name)))
        except (OSError, ValueError, UnicodeDecodeError) as ex:
            errors.append(f"{name}: {ex}")
    return items, errors


def dump(t: Template) -> str:
    head = [f"제목: {t.title}", f"수신자: {t.receiver}", f"구분: {t.group}"]
    if t.name_hint:
        head.append(f"이름칸: {t.name_hint}")
    if t.external_receiver:
        head.append(f"수신자찾기: {EXTERNAL_RECEIVER}")
    if t.first:
        head.append(f"1안: {t.first}")
    if t.memo:
        head.append(f"메모: {t.memo}")
    if t.area != "임대":
        head.append(f"분야: {t.area}")
    if t.options:
        head.append("선택안: " + "; ".join(t.options))
    if t.none_label:
        head.append(f"없음표시: {t.none_label}")
    if t.option_button:
        head.append(f"선택안버튼: {t.option_button}")
    if t.receiver_convert:
        head.append(f"수신자변환: {t.receiver_convert}")
    if t.attach_excel:
        head.append(f"붙임엑셀: {t.attach_excel}")
    if t.attach_hwp:
        head.append(f"붙임한글: {t.attach_hwp}")
    if t.upload_hint:
        head.append(f"수신자엑셀안내: {t.upload_hint}")
    if t.attach_hint:
        head.append(f"붙임엑셀안내: {t.attach_hint}")
    if t.options_hidden:
        head.append("선택안가림: 예")
    if t.cycle in ("매월", "매주"):
        head.append(f"주기: {t.cycle}")
    if t.bundle:
        head.append(f"묶음: {t.bundle}")
    if t.order:
        head.append(f"순서: {t.order}")
    if t.multi_receiver:
        head.append("수신자행추가: 예")
    if t.name_after:
        head.append(f"이름칸뒤: {t.name_after}")
    if t.front:
        head.append("앞칸: " + ", ".join(t.front))
    if t.masks:
        head.append("가림: " + ", ".join(t.masks))
    head += [f"입력: {s}" for s in t.extras]
    head += [f"이월: {a} <- {b}" for a, b in t.carry]
    return "\n".join(head) + "\n---\n" + t.body.strip("\n") + "\n"


def save(t: Template) -> None:
    with open(t.path, "w", encoding="utf-8") as f:
        f.write(dump(t))


def set_default(t: Template, name: str, value: str) -> bool:
    """{숫자:이름=옛값}·{입력:이름=옛값}의 처음 값을 새 값으로 바꾼다(제목·본문·머리말 입력칸 모두)."""
    pat = re.compile(r"\{(숫자|입력):" + re.escape(name) + r"(?:=[^{}]*)?\}")

    def sub(m):
        return "{" + m.group(1) + ":" + name + "=" + value + "}"
    changed = False
    for attr in ("title", "body"):
        s = getattr(t, attr)
        s2 = pat.sub(sub, s)
        changed |= s2 != s
        setattr(t, attr, s2)
    extras = [pat.sub(sub, s) for s in t.extras]
    changed |= extras != t.extras
    t.extras = extras
    return changed


# ---------------- 빈칸 채우기 ----------------

def _input_value(values: dict, name: str, default) -> str:
    """입력칸 값. 화면에 그 칸이 없으면(values에 키가 없으면) 처음 값을 쓴다."""
    key = "입력:" + name
    return str(values[key] if key in values else (default or "")).strip()


RENT_TYPES = ("국민임대", "영구임대", "행복주택", "공공임대", "도시공사")   # 기본정보의 임대유형
_OLD_RENT = {"영구": "영구임대", "국민": "국민임대", "행복": "행복주택", "공공": "공공임대"}


def normalize_rent_type(v) -> str:
    """예전에 저장한 값(영구·국민·행복)을 지금 이름으로."""
    v = str(v or "").strip()
    return _OLD_RENT.get(v, v)


def _type_sub(spec: str, rent_type: str) -> str:
    """임대유형에 맞는 글자. 유형을 고르지 않았으면 모두 '값(유형)'으로 적는다."""
    pairs = [x.split('=', 1) for x in spec.split('|') if '=' in x]
    for keys, val in pairs:
        if rent_type and rent_type in keys.split('·'):
            return val.strip()
    return ', '.join(f'{v.strip()}({k.strip()})' for k, v in pairs)

MASK_CHAR = "ㅇ"


def mask_name(text: str) -> str:
    """이름 가운데 글자를 가린다: 오영철 → 오ㅇ철, 남궁민수 → 남ㅇㅇ수, 김철 → 김ㅇ.
    여러 명(쉼표·띄어쓰기로 나눔)이면 한 명씩 가린다. 한글 이름이 아닌 글자는 그대로."""
    def one(m):
        w = m.group(0)
        if len(w) == 2:
            return w[0] + MASK_CHAR
        return w[0] + MASK_CHAR * (len(w) - 2) + w[-1]
    return re.sub(r"[가-힣]{2,}", one, text or "")


def masked_values(t: "Template", values: dict) -> dict:
    """서식 머리말 '가림:'에 적은 칸(이름 또는 입력칸 이름)의 값을 가려서 돌려준다."""
    if not t.masks:
        return values
    out = dict(values)
    for key in t.masks:
        for k in (key, "입력:" + key):
            if out.get(k):
                out[k] = mask_name(str(out[k]))
    return out


def fill(text: str, values: dict, dates: dict, extras: list | None = None) -> str:
    """{날짜:…}와 {이름} 등을 채운다. 값이 없는 빈칸은 그대로 둔다(미리보기에서 보이도록).
    {계산:…}은 여기서 계산한다. extras: 계산에만 쓰는 머리말 입력칸(처음 값을 쓰려고 받는다)."""
    def date_sub(m):
        d = dates.get(m.group(1).strip())
        return fmt_date(d, m.group(2) or "") if d else m.group(0)

    def field_sub(m):
        v = str(values.get(m.group(1).strip(), "") or "").strip()
        return v if v else m.group(0)

    def input_sub(m):
        v = _input_value(values, m.group(1).strip(), m.group(2))
        return v if v else m.group(0)

    def choice_sub(m):
        picks = chosen(values, m.group(1).strip())
        if not picks:
            return "{" + m.group(1).strip() + "}"             # 안 골랐으면 미리보기에 {형별}처럼
        style = choice_style(m.group(2))
        return CHOICE_SEP.join(fmt_choice(p, style) for p in picks)

    def num_sub(m):
        v = _input_value(values, m.group(2).strip(), m.group(3))
        if not v:
            return m.group(0)
        return fmt_amount(v) if m.group(1) == "금액" else fmt_number(to_number(v))

    def complex_sub(m):
        return COMPLEX.get(m.group(1).strip(), "").strip() or m.group(0)

    text = TYPE_RE.sub(lambda m: _type_sub(m.group(1), normalize_rent_type(values.get("임대유형"))), text)
    text = CHOICE_RE.sub(choice_sub, repeat_choice_rows(text, values))
    calcs = calcs_in(text)
    if calcs:
        results = compute(calcs, _calc_env([text] + list(extras or []), values))
        text = CALC_RE.sub(lambda m: results.get(m.group(1).strip(), m.group(0)), text)
    def record_sub(m):
        v = str(values.get(RECORD_PREFIX + m.group(1).strip(), "") or "").strip()
        return v or (m.group(2) if m.group(2) is not None else m.group(0))

    text = RECORD_RE.sub(record_sub, text)
    text = COMPLEX_RE.sub(complex_sub, NUM_RE.sub(num_sub, DATE_RE.sub(date_sub, text)))
    return FIELD_RE.sub(field_sub, INPUT_RE.sub(input_sub, text))


def chosen(values: dict, name: str) -> list[str]:
    """{선택:이름=…} 칸에서 고른 것들."""
    raw = str(values.get("입력:" + name, "") or "")
    return [x.strip() for x in raw.split(",") if x.strip()]


def repeat_choice_rows(text: str, values: dict) -> str:
    """{선택값:이름}이 든 줄을 고른 것마다 한 줄씩 되풀이한다. 아무것도 안 골랐으면 그대로 둔다.
    예: '| {선택값:형별} | | |' + 형별 36, 51 → '| 36 | | |' / '| 51 | | |'"""
    if "{선택값:" not in text:
        return text
    out = []
    for line in text.split("\n"):
        names = list(dict.fromkeys(m.group(1).strip() for m in CHOICE_ROW_RE.finditer(line)))
        picks = chosen(values, names[0]) if names else []
        if not picks:
            out.append(line)
            continue
        for v in picks:
            out.append(CHOICE_ROW_RE.sub(
                lambda m, v=v: fmt_choice(v, (m.group(2) or "").strip()) if m.group(1).strip() == names[0]
                else m.group(0), line))
    return "\n".join(out)


def _calc_env(texts: list[str], values: dict) -> dict:
    """계산에 쓸 입력칸 값: values에 없는 칸은 서식의 처음 값."""
    env = dict(values)
    for spec in texts:
        for m in INPUT_RE.finditer(spec):
            env.setdefault("입력:" + m.group(1).strip(), m.group(2) or "")
        for m in NUM_RE.finditer(spec):
            env.setdefault("입력:" + m.group(2).strip(), m.group(3) or "")
    return env


def computed(t: Template, values: dict) -> dict[str, str]:
    """서식의 계산 칸 값 전부(이월할 값을 꺼낼 때 쓴다)."""
    text = "\n".join([t.title, t.body])
    return compute(calcs_in(text), _calc_env([text] + list(t.extras), values))


def add_title_note(title: str, note: str) -> str:
    """제목 끝 괄호 안에 ', 메모'를 붙인다. 괄호가 없으면 '(메모)'를 붙인다.
    예: 주택소유 심사 결과(26년 10월 입주자정기, 40차) → …(26년 10월 입주자정기, 40차, 소명대상 없음)"""
    if title.endswith(")"):
        return f"{title[:-1]}, {note})"
    return f"{title}({note})"


def fill_receiver(text: str, values: dict) -> str:
    """수신자 줄. 주소는 선택 입력이라 비어 있으면 빼고 공백을 정리한다."""
    v = dict(values)
    for m in INPUT_RE.finditer(text):     # 수신자 칸을 비우면 처음 값({입력:수신자=…})으로
        key = "입력:" + m.group(1).strip()
        if m.group(2) and not str(v.get(key, "") or "").strip():
            v[key] = m.group(2).strip()
    if not str(v.get("주소", "") or "").strip():
        text = text.replace("{주소}", "")
    return " ".join(fill(text, v, {}).split())


def leftovers(text: str) -> list[str]:
    """채우지 않은 빈칸({…})과 서식 표시(0000, OOO …)를 중복 없이 돌려준다."""
    found = [m.group(0) for m in re.finditer(r"\{[^{}]+\}", text)]
    found += [m.group(0) for m in _UNFILLED_RE.finditer(text)]
    return list(dict.fromkeys(found))


# ---------------- 웹한글용 HTML ----------------
# LeavePromotion(draft_content.py)에서 웹한글(HwpCtrl) HTML 가져오기로 검증한 서식 규칙:
# - 상대 너비는 무시되므로 표 칸 너비를 pt로 고정한다.
# - 정렬을 안 주면 앞 문단 정렬을 이어받으므로 모든 문단·칸에 정렬을 명시한다.
# - 글꼴은 문단(p)+span(+font)에 지정해야 표 칸 안에도 적용된다.

FONT_FAMILY = "굴림"
FONT_PT = 13
TABLE_PT = 11          # 표 안 글자 크기(기본). 칸이 본문 폭에 안 들어가면 표 전체를 함께 줄인다
TABLE_MIN_PT = 8       # 표 안 글자 최소 크기
CELL_PAD_PT = 12       # 칸 좌우 안쪽 여백 + 테두리(웹한글 기본 칸 여백 포함)
BODY_WIDTH_PT = 470    # A4 본문 폭 이내


def _font(pt: int) -> str:
    return f"font-family:'{FONT_FAMILY}',Gulim;font-size:{pt}pt;"


LINE_HEIGHT = "160%"   # 공문 본문 줄 간격. 모든 문단에 같게 주어 누름틀 첫 문단만 벌어지지 않게 한다
CELL_LINE_HEIGHT = "130%"   # 표 칸 안 줄 간격


def _p(text_html: str, align: str = "justify", pt: int = FONT_PT, left: float = 0, first: float = 0,
       lh: str = LINE_HEIGHT, pre: bool = False) -> str:
    """문단 하나. left: 왼쪽 여백(pt), first: 첫 줄 들여쓰기(pt, 음수면 내어쓰기).
    pre: 빈칸을 &nbsp; 대신 그대로 살린다(브라우저 미리보기 — 굴림 &nbsp;은 빈칸보다 넓다)."""
    f = _font(pt)
    indent = (f"margin-left:{left:g}pt;text-indent:{first:g}pt;" if left or first else "")
    ws = "white-space:pre-wrap;" if pre else ""
    return (f'<p align="{align}" style="text-align:{align};margin-top:0;margin-bottom:0;'
            f'margin-right:0;{indent}{ws}line-height:{lh};{f}">'
            f'<span style="{f}"><font face="{FONT_FAMILY}">{text_html}</font></span></p>')


_BLANK = _p("&nbsp;", "left")

# 공문 항목 기호(1. 가. 1) 가) (1) (가) ① ㉮)와 글머리(- * ※ □ ○ …), '붙임  1.'
_MARK_RE = re.compile(
    r"(?:붙임 +(?:\d+\. +)?"
    r"|(?:\d+\.|[가-하]\.|\d+\)|[가-하]\)|\(\d+\)|\([가-하]\)|[①-⑳]|[㉮-㉻])(?: +|$)"
    r"|(?:[-*※□■○◦ㅇ•▶]|\*+)(?: +|$))")


_GULIM = {  # 굴림 글자 너비(1/1024 em, C:\Windows\Fonts\gulim.ttc에서 읽음). 없는 글자는 전각 1024, 반각 512로 본다
    ' ': 341, '!': 341, '"': 384, '#': 768, '$': 612, '%': 896, '&': 704, "'": 290, '(': 384, ')': 384,
    '*': 512, '+': 640, ',': 342, '-': 640, '.': 342, '/': 427, '0': 588, '1': 588, '2': 588, '3': 588,
    '4': 588, '5': 588, '6': 588, '7': 588, '8': 588, '9': 588, ':': 342, ';': 342, '<': 640, '=': 640,
    '>': 640, '?': 555, '@': 1024, 'A': 661, 'B': 693, 'C': 735, 'D': 739, 'E': 640, 'F': 610, 'G': 788,
    'H': 748, 'I': 276, 'J': 512, 'K': 650, 'L': 556, 'M': 832, 'N': 716, 'O': 788, 'P': 652, 'Q': 792,
    'R': 682, 'S': 648, 'T': 596, 'U': 728, 'V': 614, 'W': 916, 'X': 640, 'Y': 640, 'Z': 640, '[': 512,
    '\\': 939, ']': 512, '^': 555, '_': 512, '`': 341, 'a': 576, 'b': 620, 'c': 586, 'd': 620, 'e': 581,
    'f': 350, 'g': 620, 'h': 585, 'i': 247, 'j': 247, 'k': 512, 'l': 237, 'm': 882, 'n': 594, 'o': 620,
    'p': 620, 'q': 620, 'r': 341, 's': 538, 't': 321, 'u': 584, 'v': 512, 'w': 768, 'x': 512, 'y': 512,
    'z': 512, '{': 512, '|': 512, '}': 512, '~': 811, '□': 911, '■': 911, '○': 1024, '◦': 384, '●': 1024,
    '•': 384, '▶': 1024, '※': 1024, '·': 384, 'ㆍ': 1024, '‘': 341, '’': 341, '“': 512, '”': 512,
    '\u00a0': 341,     # &nbsp; = 빈칸과 같은 너비
}


def _wide(ch: str) -> bool:
    o = ord(ch)
    return (0x1100 <= o <= 0x11FF or 0x2460 <= o <= 0x24FF or 0x25A0 <= o <= 0x25FF or o == 0x203B
            or 0x2E80 <= o <= 0xA4CF or 0xAC00 <= o <= 0xD7A3 or 0xF900 <= o <= 0xFAFF or 0xFF00 <= o <= 0xFF60)


def _char_pt(ch: str, pt: float = FONT_PT) -> float:
    """굴림에서 글자 한 자의 실제 너비(pt). 빈칸은 한글의 1/3쯤, 숫자는 0.57쯤이다."""
    return pt * _GULIM.get(ch, 1024 if _wide(ch) else 512) / 1024


def _width_pt(s: str, pt: float = FONT_PT) -> float:
    return sum(_char_pt(c, pt) for c in s)


def _lead_pt(lead: str, pt: float = FONT_PT) -> float:
    """줄 앞 들여쓰기: 공문 규칙대로 빈칸 2개 = 한글 1자(2타)로 본다(실제 빈칸 너비가 아니라)."""
    return len(lead) * pt / 2


def _units(s: str) -> int:
    """고정폭으로 본 글자 칸 수(한글 2, 반각 1). 서식 txt에서 빈칸으로 맞춘 열을 찾을 때 쓴다."""
    return sum(2 if _wide(c) else 1 for c in s)


# 웹한글(HwpCtrl)은 HTML의 margin-left·text-indent를 제대로 옮기지 못한다(한글 2020으로 확인:
# 들여쓰기는 2배가 되고 왼쪽 여백은 음수가 되기도 한다). 그래서 웹한글로 보낼 HTML에는 여백을 쓰지 않고
# 문단 맨 앞에 이 표식을 넣는다. 본문을 넣은 뒤 표식마다 [문단 모양]으로 여백을 주고 표식은 지운다
# (homnet_draft.apply_para_marks). 값은 HWPUNIT(1pt = 100).
PARA_MARK_RE = re.compile(r"【문단:(\d+):(-?\d+)(?::(\d):(\d+))?】")   # 【】는 완성형(KS X 1001)에도 있어 어디서나 깨지지 않는다


# 표식 뒤 둘(있으면): 글자 단위 줄 나눔 1/0, 줄 간격 %(0이면 그대로).
# 서식 본문 맨 앞의 문단 모양 지시(원본 공문 줄 위치 그대로 옮길 때). 한 줄에 하나:
#   [줄간격:130]  본문 줄 간격(%)      [표줄간격:120]  표 칸 줄 간격(%)
#   [줄나눔:글자]  한글을 글자 단위로 나눔(기본은 어절)   [정렬:양쪽]  양쪽 정렬
_LAYOUT_RE = re.compile(r"^\[(줄간격|표줄간격|줄나눔|정렬|빨간날짜):([^\]]+)\]\s*$")
_LAYOUT = {}      # _to_html이 본문을 바꾸는 동안만 쓰는 값


def para_mark(left_pt: float, indent_pt: float, lsp: int = 0) -> str:
    """한글 문단 모양: 첫 줄은 왼쪽 여백에서, 나머지 줄은 |내어쓰기|만큼 더 들어가서 시작한다."""
    base = f"【문단:{round(left_pt * 100)}:{round(indent_pt * 100)}"
    if _LAYOUT.get("char_break") or lsp:
        return base + f":{1 if _LAYOUT.get('char_break') else 0}:{lsp}】"
    return base + "】"


# 웹한글은 HTML 표 칸의 '문단 끝' 글자 모양을 기본(함초롬바탕 10pt)으로 둔다. 그래서 칸 글자를 지우고
# 새로 적으면 함초롬바탕으로 바뀐다. 표마다 첫 칸 앞에 이 표식을 넣고, 본문을 넣은 뒤 표 전체 칸을
# 블록으로 잡아 굴림·표 글자 크기를 준다(homnet_draft.apply_table_fonts). 번호는 표 순서, 값은 pt.
TABLE_MARK_RE = re.compile(r"【표:(\d+):(\d+)】")


def table_mark(no: int, pt: int) -> str:
    return f"【표:{no}:{pt}】"


def _body_p(line: str, pt: int = FONT_PT, lh: str | None = None, hwp: bool = False,
            lead_w: float | None = None, cell: bool = False, force: bool = False) -> str:
    """본문(또는 표 칸) 한 줄. 둘째 줄부터는 항목 기호 뒤 글자에 맞춰 줄이 바뀌게(내어쓰기) 한다.
    예) '  가. 무주택 …'  → 왼쪽 여백 = '  ' (한글 1자), 첫 줄 뒤 줄은 '가. ' 실제 너비만큼 더 들어간다.
    lead_w: 들여쓰기 너비를 직접 줄 때(붙임 둘째 줄을 '붙임  ' 뒤 열에 맞출 때).
    hwp=True면 여백 대신 문단 앞에 para_mark 표식을 넣는다(웹한글용)."""
    lh = lh or _LAYOUT.get("lh") or LINE_HEIGHT
    align = "justify" if _LAYOUT.get("justify") and not cell else "left"
    stripped = line.lstrip(" ")
    lead = line[:len(line) - len(stripped)]
    m = _MARK_RE.match(stripped)
    head = m.group(0) if m else ""
    lead_w = _lead_pt(lead, pt) if lead_w is None else lead_w
    head_w = _width_pt(plain(head), pt)
    if hwp:
        # 웹한글은 &nbsp;를 보통 빈칸으로 바꿔 넣는다(한글 2020으로 확인) → 너비 계산과 맞는다
        # 웹한글의 굴림은 숫자·마침표·빈칸도 모두 반각(0.5em)으로 찍힌다 → 기호 폭은 칸 수로 계산
        if cell:    # 표 칸은 지금 모양을 유지한다(적용 때 2배가 되므로 절반으로 넘긴다)
            lead_w, head_w = lead_w / 2, head_w / 2
        elif re.fullmatch(r"\d+\.\s+", head):
            # '2. ' 같은 번호: 웹한글 굴림에서 숫자 0.5em + 마침표·빈칸 0.74em(사용자가 Shift+Tab으로 맞춘 값,
            # 13pt '2. ' = 16.1pt) → 둘째 줄이 번호 뒤 글자에 맞는다(2026-12-08)
            head_w = (len(head.strip()) - 1) * pt / 2 + pt * 0.74
        else:
            head_w = _units(head) * pt / 2
        lsp = int(str(lh).rstrip("%")) if _LAYOUT.get("lh") or _LAYOUT.get("cell_lh") else 0
        mark = para_mark(lead_w, -head_w, lsp)   # 기호 없는 줄도 표식을 넣어 어절 단위 줄 나눔을 준다
        return _p(mark + (_line_html(stripped, force) or "&nbsp;"), align, pt, lh=lh)
    return _p(decorate(emphasize(escape(stripped, quote=False), force)) or "&nbsp;", align, pt, left=lead_w + head_w, first=-head_w, lh=lh, pre=True)


# ---------------- 중요한 날짜는 빨간 글씨 ----------------
# 기한·기간·까지·마감·만료 등이 있는 줄(표는 그런 제목이 붙은 열도)의 날짜를 빨간 글씨로 쓴다.
# '~'로 잇는 기간(2026. 11. 1. ~ 2026. 11. 30.)과 '…까지'는 한 덩어리로 칠한다.
EMPH_COLOR = "#FF0000"
EMPH_WORDS_RE = re.compile(r"기한|기간|까지|마감|만료|일시|일정|납부일|계약일|체결일|기일|퇴거|명도|유효")
_WD = r"(?:\s?\([월화수목금토일]\))?"
_TIME = r"(?:\s?\d{1,2}:\d{2})?"
_ONE_DATE = (r"(?:\d{4}\.\s?\d{1,2}\.\s?\d{1,2}\.?|\d{4}년\s?\d{1,2}월\s?\d{1,2}일|"
             r"(?<![\d.])\d{1,2}월\s?\d{1,2}일)" + _WD + _TIME)
EMPH_DATE_RE = re.compile(_ONE_DATE + r"(?:\s*~\s*" + _ONE_DATE + r")?(?:\s?까지)?")


def emphasize(text_html: str, force: bool = False) -> str:
    """(이미 escape한) 한 줄에서 중요한 날짜를 빨간 글씨로 감싼다. force: 표에서 '기한' 열 칸."""
    hot = force or bool(EMPH_WORDS_RE.search(text_html))

    def sub(m):
        t = m.group(0)
        if not (hot or "~" in t or t.endswith("까지")):
            return t
        return (f'<font color="{EMPH_COLOR}"><span style="color:{EMPH_COLOR};">{t}</span></font>')
    return EMPH_DATE_RE.sub(sub, text_html)


_DECO = {"굵게": ('<b style="font-weight:bold;">', "</b>"),
         "밑줄": ('<u style="text-decoration:underline;">', "</u>"),
         # 자동 빨간 날짜(emphasize)와 감싸는 순서를 달리해 emph=False 때 지워지지 않게 한다
         "빨강": (f'<span style="color:{EMPH_COLOR};"><font color="{EMPH_COLOR}">', "</font></span>"),
         # 형광펜(글자 음영) — 임대운영 안내문 서식의 노란 칠
         "형광": ('<span style="background-color:#FFFFCC;background:#FFFFCC;">', "</span>")}
_DECO_RE = re.compile(r"\[줄바꿈\]|\[/?(?:굵게|밑줄|빨강|형광)\]|\[(?:크기|자간):-?\d+(?:\.\d+)?\]|\[/(?:크기|자간)\]")
_TAG_RE = re.compile(r"\[(/?)(굵게|밑줄|빨강|형광|크기|자간)(?::(-?\d+(?:\.\d+)?))?\]")
_LINEBREAK_RE = re.compile(r"[ 	]*\[줄바꿈\][ 	]*")
_SPACING_OPEN_RE = re.compile(r"\[자간:(-?\d+(?:\.\d+)?)\]")     # [자간:-2] = 글자 사이 -2%
_CLOSE_SPACE_RE = re.compile(r"((?:</b>|</u>|</span>|</font>)+(?:<(?:b|u|span|font)[^>]*>)*) ")   # 꾸밈 경계 바로 뒤 빈칸
_SIZE_OPEN_RE = re.compile(r"\[크기:(\d+(?:\.\d+)?)\]")
# 문단 전체가 [크기:N]…[/크기]이면 그 문단을 N pt로(들여쓰기·줄 간격도 그 크기로 맞춘다)
_PARA_SIZE_RE = re.compile(r"^( *)\[크기:(\d+(?:\.\d+)?)\](.*)\[/크기\]\s*$")
_CELL_OPT_RE = re.compile(r"^\[(배경:#?[0-9A-Fa-f]{6}|선없음|폭:\d+|표글자:\d+)\]\s*")


def decorate(text_html: str) -> str:
    """[굵게]…[/굵게] 같은 꾸밈 표시를 HTML로 바꾼다(escape한 뒤에)."""
    # [줄바꿈] = 문단 안에서 여기서 줄을 넘긴다(한글 Shift+Enter). 앞뒤 빈칸은 버린다.
    text_html = _LINEBREAK_RE.sub("<br>", text_html)
    for name, (a, b) in _DECO.items():
        text_html = text_html.replace(f"[{name}]", a).replace(f"[/{name}]", b)
    text_html = _SIZE_OPEN_RE.sub(lambda m: f'<span style="font-size:{m.group(1)}pt;">', text_html)
    text_html = _SPACING_OPEN_RE.sub(lambda m: f'<span style="letter-spacing:{float(m.group(1)) / 100:g}em;">', text_html)
    text_html = text_html.replace("[/크기]", "</span>").replace("[/자간]", "</span>")
    # 꾸밈이 끝난 바로 뒤의 빈칸은 웹한글이 지운다('까지 관리소에' → '까지관리소에') → &nbsp;로 남긴다
    return _CLOSE_SPACE_RE.sub(lambda m: m.group(1) + "&nbsp;", text_html)


def balance_parts(parts: list[str]) -> list[str]:
    """칸 안 줄(<br>)마다 따로 문단이 되므로, 여러 줄에 걸친 [굵게]…[/굵게]를 줄마다 열고 닫는다."""
    out, open_ = [], []          # open_: (이름, 여는 표시 그대로)
    for x in parts:
        pre = "".join(t for _n, t in open_)
        for m in _TAG_RE.finditer(x):
            name = m.group(2)
            if m.group(1):
                for i in range(len(open_) - 1, -1, -1):
                    if open_[i][0] == name:
                        del open_[i]
                        break
            else:
                open_.append((name, m.group(0)))
        lead = len(x) - len(x.lstrip(" "))
        out.append(x[:lead] + pre + x[lead:] + "".join(f"[/{n}]" for n, _t in reversed(open_)))
    return out


def plain(text: str) -> str:
    """꾸밈 표시와 칸 옵션을 뺀 글자(너비 계산·글 미리보기용)."""
    return _DECO_RE.sub("", cell_options(text)[0])


def cell_options(cell: str) -> tuple[str, dict]:
    """칸 맨 앞 [배경:#FFF2CC] [선없음]을 떼어 (나머지, {'bg': '#FFF2CC', 'noline': True})."""
    opts = {}
    while True:
        m = _CELL_OPT_RE.match(cell)
        if not m:
            return cell, opts
        v = m.group(1)
        if v == "선없음":
            opts["noline"] = True
        elif v.startswith("폭:"):
            opts["w"] = int(v[2:])
        elif v.startswith("표글자:"):
            opts["pt"] = int(v[4:])
        else:
            opts["bg"] = "#" + v.split(":")[1].lstrip("#").upper()
        cell = cell[m.end():]


def _line_html(line: str, force: bool = False) -> str:
    """들여쓰기와 중간의 연속 공백('붙임  1.')을 &nbsp;로 바꿔 살린다. 중요한 날짜는 빨간 글씨."""
    stripped = line.lstrip(" ")
    inner = re.sub(r" {2,}", lambda m: " " + "&nbsp;" * (len(m.group(0)) - 1),
                   emphasize(escape(stripped, quote=False), force))
    return "&nbsp;" * (len(line) - len(stripped)) + decorate(inner)


_PIPE_OUTSIDE_RE = re.compile(r"\|(?![^{}]*\})")    # 빈칸 {날짜:일|공문} 안의 '|'는 칸 구분이 아니다


def _split_row(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in _PIPE_OUTSIDE_RE.split(s)]


def _is_sep(line: str) -> bool:
    return bool(re.fullmatch(r"\|\s*-{3,}\s*\|?", line.strip()))


def _table(lines: list[str], hwp: bool = False, no: int = 1) -> str:
    header_rows = 1
    rows: list[list[str]] = []
    for ln in lines:
        if _is_sep(ln):
            header_rows = len(rows)
            continue
        rows.append(_split_row(ln))
    ncol = max(len(r) for r in rows)
    opts = [[cell_options(c)[1] for c in r] for r in rows]
    rows = [[cell_options(c)[0] for c in r] for r in rows]
    for r, o in zip(rows, opts):
        r += [""] * (ncol - len(r))
        o += [{}] * (ncol - len(o))

    # 글자 크기: 표 하나는 한 크기(굴림)로 통일한다. TABLE_PT부터 1pt씩 줄여 가며
    # 합치지 않은 칸의 글자가 줄바꿈 없이 본문 폭에 들어가는 가장 큰 크기를 고른다.
    def need(pt: float, hard: bool) -> list[float]:
        """hard=True: 꼭 필요한 폭(10자 이하 짧은 칸은 한 줄, 긴 글 칸은 한글 6자).
        hard=False: 폭을 나눌 비율(긴 글 칸은 한글 13자까지)."""
        w = [2 * pt] * ncol
        for ri, r in enumerate(rows):
            for c, cell in enumerate(r):
                if cell in ("^", "<") or (c + 1 < ncol and r[c + 1] == "<"):   # 합친 칸은 빼고
                    continue
                parts = plain(cell).split("<br>")
                bold = 1.08 if ri < header_rows else 1.0
                longest = max((_width_pt(x.strip(), pt) * bold for x in parts), default=0)
                short = max(len(x.strip()) for x in parts) <= 10    # 숫자·짧은 이름은 한 줄로 둔다
                cap = 13 * pt if not hard else (longest if short else 6 * pt)
                w[c] = max(w[c], min(longest, cap))
        return [x + CELL_PAD_PT for x in w]

    fixed_pt = [x["pt"] for o in opts for x in o if x.get("pt")]
    pt = fixed_pt[0] if fixed_pt else TABLE_PT          # [표글자:N]이면 그 크기 그대로(원본 공문 모양)
    while not fixed_pt and pt > TABLE_MIN_PT and sum(need(pt, True)) > BODY_WIDTH_PT:
        pt -= 1
    sized = any("[크기:" in c for r in rows for c in r)  # 칸마다 크기를 정한 표는 웹한글에서 크기를 덮어쓰지 않는다
    hard, soft = need(pt, True), need(pt, False)
    if sum(soft) <= BODY_WIDTH_PT or sum(hard) >= BODY_WIDTH_PT:
        base = soft if sum(soft) <= BODY_WIDTH_PT else hard
        widths = [round(BODY_WIDTH_PT * w / sum(base)) for w in base]   # 남는 폭은 비율대로 나눈다
    else:   # 짧은 칸은 한 줄 폭을 지키고, 남는 폭은 긴 글 칸에 나눈다
        extra = [s - h for s, h in zip(soft, hard)]
        room = BODY_WIDTH_PT - sum(hard)
        widths = [round(h + room * e / sum(extra)) for h, e in zip(hard, extra)]

    fixed = {}       # [폭:N]으로 정한 열 너비(pt). 나머지 열은 남는 폭을 비율대로 나눈다
    for o in opts:
        for c, x in enumerate(o):
            if x.get("w"):
                fixed[c] = x["w"]
    if fixed:
        free = [c for c in range(ncol) if c not in fixed]
        room = max(BODY_WIDTH_PT - sum(fixed.values()), 0)
        tot = sum(widths[c] for c in free) or 1
        widths = [fixed[c] if c in fixed else round(room * widths[c] / tot) for c in range(ncol)]
    frame = 0 if any(x.get("noline") for o in opts for x in o) else 1   # 테두리 없는 칸이 있으면 바깥 선은 칸 선으로만
    out = [f'<table align="center" border="{frame}" cellspacing="0" cellpadding="4" '
           f'width="{sum(widths)}pt" style="border-collapse:collapse;margin:0 auto;'
           f'width:{sum(widths)}pt;">']
    f = _font(pt)
    marked = False
    # 머리글에 기한·기간 등이 적힌 열(합친 칸은 그 열들 모두)
    hot_cols = set()
    for r in rows[:header_rows]:
        for c, cell in enumerate(r):
            if cell not in ("^", "<") and EMPH_WORDS_RE.search(cell):
                hot_cols.add(c)
                k = c + 1
                while k < ncol and r[k] == "<":
                    hot_cols.add(k)
                    k += 1
    for ri, r in enumerate(rows):
        head = ri < header_rows
        out.append("<tr>")
        for c, cell in enumerate(r):
            if cell in ("^", "<"):
                continue
            colspan = 1
            while c + colspan < ncol and r[c + colspan] == "<":
                colspan += 1
            rowspan = 1
            while ri + rowspan < len(rows) and rows[ri + rowspan][c] == "^":
                rowspan += 1
            parts = [(f"[굵게]{x}[/굵게]" if head and x.strip() and "[굵게]" not in cell else x)
                     for x in balance_parts(cell.split("<br>"))]
            hot = not head and any(k in hot_cols for k in range(c, c + colspan))
            longest = max((len(plain(x).strip()) for x in parts), default=0)
            # 여러 칸을 합친 한 줄 제목(예: '2026년도 도시근로자 가구당 월평균 소득')도 가운데로
            align = ("center" if head or (longest <= 16 and len(parts) <= 3)
                     or (colspan > 1 and len(parts) == 1 and longest <= 30) else "left")
            w = sum(widths[c:c + colspan])
            o = opts[ri][c]
            color = o.get("bg") or ("#e8e8e8" if head else "")
            bg = f'bgcolor="{color}" ' if color else ""
            bgs = (f"background:{color};" if color else "") + ("font-weight:bold;" if head else "")
            line_css = "border:none;" if o.get("noline") else "border:1px solid #000;"
            span_attr = (f' colspan="{colspan}"' if colspan > 1 else "") + \
                        (f' rowspan="{rowspan}"' if rowspan > 1 else "")
            if align == "left":
                # 왼쪽 정렬 칸은 줄마다 문단으로: 넘치는 줄이 □·*·- 기호 뒤 글자에 맞춰 바뀐다
                body = "".join(_body_p(x, pt, _LAYOUT.get("cell_lh") or CELL_LINE_HEIGHT, hwp, cell=True, force=hot)
                               for x in parts)
            elif _LAYOUT.get("cell_lh"):
                # [표줄간격:N]이면 가운데 칸도 줄마다 문단으로 나눠 줄 간격 표식을 단다(웹한글은 <br>에 줄 간격을 안 줌)
                lh = _LAYOUT["cell_lh"]
                mark = para_mark(0, 0, int(str(lh).rstrip("%"))) if hwp else ""
                body = "".join(f'<p align="{align}" style="text-align:{align};margin:0;line-height:{lh};{f}">'
                               f'<span style="{f}"><font face="{FONT_FAMILY}">{mark}'
                               f'{_line_html(x, hot) or "&nbsp;"}</font></span></p>' for x in parts)
            else:
                inner = "<br>".join(f'<span style="{f}"><font face="{FONT_FAMILY}">'
                                    f'{_line_html(x, hot) or "&nbsp;"}</font></span>' for x in parts)
                body = f'<p align="{align}" style="text-align:{align};margin:0;{f}">{inner}</p>'
            if hwp and not marked:     # 첫 칸 앞에 표 글꼴 표식(apply_table_fonts가 지운다)
                tag = f'<font face="{FONT_FAMILY}">'
                body = body.replace(tag, tag + table_mark(no, 0 if sized else pt), 1)
                marked = True
            out.append(
                f'<td{span_attr} align="{align}" valign="middle" width="{w}pt" {bg}'
                f'style="width:{w}pt;text-align:{align};vertical-align:middle;'
                f'{line_css}padding:3pt 3pt;{bgs}{f}">{body}</td>')
        out.append("</tr>")
    out.append("</table>")
    return f'<div align="center" style="text-align:center;">{"".join(out)}</div>'


ATTACH_GAP = 4    # 미리보기에서 '붙임' 뒤 빈칸 수: 굴림 빈칸 4개 ≈ 한글 1.33자
# 웹한글용 HTML의 탭 자리. HTML로는 탭이 빈칸이 되므로 본문을 넣은 뒤 찾아 바꾸기로 탭으로 바꾼다
# (homnet_draft.apply_tab_marks). 【】는 완성형에도 있어 깨지지 않는다
TAB_MARK = "【탭】"


_EMPH_WRAP_RE = re.compile(r'<font color="#FF0000"><span style="color:#FF0000;">(.*?)</span></font>')


# 본문 날짜 '2026. 11. 12.'가 띄어쓰기 자리에서 줄이 바뀌지 않게 '2026.11.12.'로 붙인다(2026-11-20 요청).
# 웹한글은 &nbsp;(줄바꿈 없는 빈칸)를 보통 빈칸으로 바꿔 버려서 붙여 쓴다.
_GAP = r"(?:\s|&nbsp;|&#160;)+"
_DATE_FULL_RE = re.compile(r"(?<!\d)(\d{4})\." + _GAP + r"(\d{1,2})\." + _GAP + r"(\d{1,2})\.")
_DATE_YM_RE = re.compile(r"(?<!\d)(\d{4})\." + _GAP + r"(\d{1,2})\.(?![\d.])")


def keep_dates_together(html: str) -> str:
    html = _DATE_FULL_RE.sub(lambda m: f"{m[1]}.{m[2]}.{m[3]}.", html)
    return _DATE_YM_RE.sub(lambda m: f"{m[1]}.{m[2]}.", html)


def to_html(body: str, hwp: bool = False, emph: bool = True) -> str:
    """채운 본문 텍스트를 HTML로 바꾼다. hwp=True면 웹한글에 넣을 HTML(여백 대신 para_mark 표식).
    emph=False면 중요한 날짜도 빨간 글씨로 쓰지 않는다(내부결재). 날짜는 한 줄에 들어가게 붙여 쓴다."""
    if "[빨강]" in body or re.search(r"(?m)^\[빨간날짜:끔\]", body):   # 원본 꾸밈 그대로인 서식은 날짜를 저절로 빨갛게 하지 않는다
        emph = False
    html = keep_dates_together(_to_html(body, hwp))
    return html if emph else _EMPH_WRAP_RE.sub(lambda m: m.group(1), html)


def _to_html(body: str, hwp: bool = False) -> str:
    """본문 맨 앞의 [줄간격:…] 같은 문단 모양 지시를 읽고 본문을 HTML로 바꾼다."""
    lines = body.split(chr(10))
    lay = {"justify": True}      # 본문은 기본 양쪽 정렬(오른쪽 공백 없이, 사용자 요청 2026-12-07). [정렬:왼쪽]이면 끈다
    while lines and _LAYOUT_RE.match(lines[0].strip()):
        k, v = _LAYOUT_RE.match(lines[0].strip()).groups()
        v = v.strip().rstrip("%")
        if k == "줄간격" and v.isdigit():
            lay["lh"], lay["lh_hwp"] = f"{v}%", int(v)
        elif k == "표줄간격" and v.isdigit():
            lay["cell_lh"] = f"{v}%"
        elif k == "줄나눔":
            lay["char_break"] = v == "글자"
        elif k == "정렬":
            lay["justify"] = v == "양쪽"
        lines.pop(0)
    _LAYOUT.clear()
    _LAYOUT.update(lay)
    try:
        return _to_html_body(chr(10).join(lines), hwp)
    finally:
        _LAYOUT.clear()


def _to_html_body(body: str, hwp: bool = False) -> str:
    html, table = [], []
    n_table = 0
    attach = None      # (칸 수, 실제 너비) — 바로 위 '붙임  '
    for line in body.split("\n") + [""]:
        if line.strip().startswith("|"):
            table.append(line)
            continue
        if table:
            n_table += 1
            html.append(_table(table, hwp, n_table))
            table = []
        # 붙임 둘째 줄부터('      2. …')는 서식 txt에서 빈칸으로 '붙임  ' 뒤 열에 맞춰 둔 것이므로
        # 빈칸 수 대신 '붙임  '의 실제 너비로 들여 써서 1. 2. 3.이 같은 열에 오게 한다
        # 임대운영 안내문 서식은 '  붙임  1.'처럼 붙임 앞에 빈칸을 둔다 — 그 빈칸은 둘째 줄 칸 수에만 더하고
        # 붙임은 줄 처음에 둔다(탭 위치를 맞추려고)
        m = re.match(r"( *)(붙임 +)", line)
        if m:
            units = _units(m.group(1)) + _units(m.group(2))
            line = line[len(m.group(1)):]
            m = re.match(r"붙임 +", line)
            if hwp:
                # 웹한글: '붙임' 뒤와 2. 3. 앞에 탭을 넣어 같은 탭 위치에 맞춘다(글꼴·빈칸 너비와 상관없다)
                html.append(_p("붙임" + TAB_MARK + _line_html(line[m.end():]), "left"))
                attach = (units, 0)
                continue
            # 미리보기: '붙임'과 1. 사이는 늘 빈칸 ATTACH_GAP개(굴림 빈칸은 좁아 서식의 두 칸으로는 붙어 보인다)
            line = "붙임" + " " * ATTACH_GAP + line[m.end():]
            attach = (units, _width_pt("붙임" + " " * ATTACH_GAP))
        elif not line.startswith(" "):
            attach = None
        lead = len(line) - len(line.lstrip(" "))
        lead_w = attach[1] if attach and lead == attach[0] and line.strip() else None
        if hwp and lead_w is not None:
            html.append(_p(TAB_MARK + _line_html(line.strip()), "left"))
            continue
        m = _PARA_SIZE_RE.match(line) if line.strip() else None
        if m and "[크기:" not in m.group(3):
            size = float(m.group(2))
            html.append(_body_p(m.group(1) + m.group(3), pt=size, hwp=hwp, lead_w=lead_w))
            continue
        blank = _p("&nbsp;", "left", lh=_LAYOUT["lh"]) if _LAYOUT.get("lh") else _BLANK
        html.append(_body_p(line, hwp=hwp, lead_w=lead_w) if line.strip() else blank)
    while html and html[-1] in (_BLANK, _p("&nbsp;", "left", lh=_LAYOUT.get("lh") or LINE_HEIGHT)):
        html.pop()
    return "".join(html)


def to_preview_text(body: str) -> str:
    """화면 미리보기용: 표 표시(| ^ < <br> |---|)를 읽기 쉬운 글로 바꾼다."""
    out = []
    for line in body.split("\n"):
        if _LAYOUT_RE.match(line.strip()):
            continue
        if not line.strip().startswith("|"):
            out.append(_DECO_RE.sub("", line))
            continue
        if _is_sep(line):
            continue
        cells = [("" if c in ("^", "<") else plain(c).replace("<br>", " ")) for c in _split_row(line)]
        out.append("    ▏" + "  │  ".join(cells))
    return "\n".join(out)


def preview_html(title: str, receiver: str, body_html: str) -> str:
    """브라우저 미리보기용 전체 문서."""
    f = _font(FONT_PT)
    return (f'<!doctype html><html lang="ko"><head><meta charset="utf-8">'
            f'<title>{escape(title)}</title></head>'
            f'<body style="background:#eee;margin:0;padding:24px;">'
            f'<div style="background:#fff;width:493pt;margin:0 auto;padding:40pt 51pt;'
            f'box-shadow:0 1px 4px rgba(0,0,0,.2);">'
            f'<p style="{f}margin:0 0 4pt;">수신자 : {escape(receiver)}</p>'
            f'<p style="{f}margin:0 0 4pt;">(경유)</p>'
            f'<p style="{f}margin:0 0 12pt;"><b>제&nbsp;&nbsp;목 : {escape(title)}</b></p>'
            f'{body_html}</div></body></html>')


# ---------------- 홈넷 대장에서 모은 문서 → 서식 ----------------
# 수집 도구(collector)가 저장한 {제목}.txt(+같은 이름의 .html)를 서식으로 바꾼다.
# 이름·주소·날짜·금액·전화번호 등은 빈칸({…})이나 0000 같은 자리표시로 바꾼다.

KNOWN_INFO: dict = {}          # 기본정보(관리소·단지명·담당자·전화번호). GUI가 채워 준다 → 해당 글자를 {…}로 바꾼다.


class _Html2Lines(HTMLParser):
    """웹한글이 내보낸 HTML을 줄 목록으로. 표는 서식의 '|' 표 문법으로 바꾼다."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lines: list[str] = []
        self.cur: list[str] = []
        self.skip = 0
        self.depth = 0
        self.rows: list[list[dict]] = []
        self.row: list[dict] | None = None
        self.cell: dict | None = None

    def _flush(self):
        text = "".join(self.cur).replace("\xa0", " ")
        self.cur = []
        text = re.sub(r"[ \t]*\n[ \t]*", " ", text).rstrip()
        self.lines.append(text)

    def _put(self, s: str):
        if self.cell is not None:
            self.cell["parts"].append(s)
        else:
            self.cur.append(s)

    def _flush_before_block(self):
        """문단·표가 시작되기 전 남은 글자를 내보낸다. HTML 줄바꿈 공백뿐이면 빈 줄로 만들지 않고 버린다
        (진짜 빈 문단은 &nbsp;로 들어온다)."""
        raw = "".join(self.cur)
        if raw.strip(" \t\r\n"):
            self._flush()
        else:
            self.cur = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("style", "script", "head", "title"):
            self.skip += 1
        elif tag == "table":
            self.depth += 1
            if self.depth == 1:
                if self.cur:
                    self._flush_before_block()
                self.rows = []
        elif tag == "tr" and self.depth == 1:
            self.row = []
        elif tag in ("td", "th") and self.depth == 1:
            def num(k):
                try:
                    return max(1, int(re.sub(r"\D", "", a.get(k) or "1") or 1))
                except ValueError:
                    return 1
            self.cell = {"parts": [], "rs": num("rowspan"), "cs": num("colspan"), "th": tag == "th"}
        elif tag == "br":
            self._put("\n") if self.cell is not None else self._flush()
        elif tag in ("p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6"):
            if self.cell is not None:
                if self.cell["parts"] and self.cell["parts"][-1] != "\n":
                    self.cell["parts"].append("\n")
            elif self.cur:
                self._flush_before_block()

    def handle_endtag(self, tag):
        if tag in ("style", "script", "head", "title"):
            self.skip = max(0, self.skip - 1)
        elif tag in ("td", "th") and self.depth == 1 and self.cell is not None:
            if self.row is not None:
                self.row.append(self.cell)
            self.cell = None
        elif tag == "tr" and self.depth == 1 and self.row is not None:
            self.rows.append(self.row)
            self.row = None
        elif tag == "table":
            if self.depth == 1:
                self.lines += _table_lines(self.rows)
                self.rows = []
            self.depth = max(0, self.depth - 1)
        elif tag in ("p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6") and self.cell is None:
            self._flush()

    def handle_data(self, data):
        if not self.skip:
            self._put(data)

    def result(self) -> list[str]:
        if self.cur:
            self._flush()
        return self.lines


def _cell_text(cell: dict) -> str:
    text = "".join(cell["parts"]).replace("\xa0", " ")
    parts = [re.sub(r"[ \t]*\r?\n[ \t]*", " ", p).strip() for p in text.split("\n")]
    out = "<br>".join(p for p in parts if p)
    return out.replace("|", "/")


def _table_lines(rows: list[list[dict]]) -> list[str]:
    """표를 서식의 '|' 문법으로: 위 칸과 합치기 '^', 왼쪽 칸과 합치기 '<'."""
    if not rows:
        return []
    occupied: dict = {}
    grid: list[list[str]] = []
    for r, row in enumerate(rows):
        out, c = [], 0
        for cell in row:
            while (r, c) in occupied:
                out.append("^")
                c += 1
            out.append(_cell_text(cell))
            out += ["<"] * (cell["cs"] - 1)
            for rr in range(r + 1, r + cell["rs"]):
                for kk in range(cell["cs"]):
                    occupied[(rr, c + kk)] = True
            c += cell["cs"]
        while (r, c) in occupied:
            out.append("^")
            c += 1
        grid.append(out)
    width = max(len(g) for g in grid)
    lines = ["| " + " | ".join(g + [""] * (width - len(g))) + " |" for g in grid]
    header = 0
    for row in rows:                       # <th>로만 된 맨 위 줄들이 머리글
        if row and all(c["th"] for c in row):
            header += 1
        else:
            break
    if header > 1:
        lines.insert(header, "|---|")
    return [""] + lines + [""]


def html_to_lines(html: str) -> list[str]:
    p = _Html2Lines()
    p.feed(html)
    p.close()
    return p.result()


def _norm(s: str) -> str:
    return re.sub(r"[\s|]+", "", s or "")


_PHONE_LABELS = {"연락처", "전화", "전화번호", "문의", "문의처", "담당", "담당자", "휴대폰", "핸드폰", "대표번호", "팩스"}


def _anonymize(text: str, dates: dict) -> str:
    """사람·건물·돈·날짜 같은 개별 정보를 빈칸·자리표시로 바꾼다. dates는 날짜 칸 이름표를 문서 전체에서 공유."""
    for key in ("관리소", "단지명", "담당자", "전화번호"):
        val = (KNOWN_INFO.get(key) or "").strip()
        if len(val) >= 2:
            text = text.replace(val, "{" + key + "}")
    text = re.sub(r"(?<![\d-])\d{6}-[1-4]\d{6}(?!\d)", "000000-0000000", text)          # 주민등록번호
    text = re.sub(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", "○○○@○○○", text)                     # 전자우편
    # 받는 분 이름·동호수·연락처는 입력칸으로: {이름} · {주소}(동·호) · {입력:연락처}
    import privacy
    labels = "|".join(re.escape(x).replace(r"\ ", r"\s*") for x in privacy.NAME_LABELS)
    text = re.sub(r"((?:" + labels + r")\s*[:：]\s*)([가-힣]{2,4})(?![가-힣])",           # '성명: 홍길동'
                  lambda m: m.group(1) + "{이름}" if privacy._name_ok(m.group(2)) else m.group(0), text)
    text = re.sub(r"(\d{1,4}\s*동\s*\d{1,4}\s*호\s*)([가-힣]{2,4})(?![가-힣])",          # '105동 814호 홍길동'
                  lambda m: m.group(1) + "{이름}" if privacy._name_ok(m.group(2), True) else m.group(0), text)
    text = re.sub(r"(?<![가-힣{])([가-힣]{2,4})(\s*(?:귀하|님)(?![가-힣]))",                  # '홍길동 귀하'
                  lambda m: "{이름}" + m.group(2) if privacy._name_ok(m.group(1), True) else m.group(0), text)
    text = re.sub(r"(?<![\d-])01[016789][-. ]?\d{3,4}[-. ]?\d{4}(?!\d)", "{입력:연락처}", text)  # 휴대전화
    text = re.sub(r"(?<![\d-])0\d{1,2}-\d{3,4}-\d{4}(?!\d)", "{입력:연락처}", text)     # 전화번호(관리소 번호는 위에서)
    text = re.sub(r"(?<![가-힣{])([가-힣]{2,4})(\s*(?:\(\s*)?\{(?:전화번호|입력:연락처)\})",  # '홍길동 010-…'의 이름
                  lambda m: "000" + m.group(2) if privacy._name_ok(m.group(1), True) else m.group(0), text)
    text = re.sub(r"(\{관리소\}-|[가-힣]+(?:관리소|지사|본부|사업소|실|부|처|센터)-)\d{3,5}", r"\g<1>0000", text)  # 문서번호
    text = re.sub(r"\d{1,4}\s*동\s*\d{1,4}\s*호", "{주소}", text)                       # 동·호
    text = re.sub(r"((?:동\s*[·.,/]?\s*호(?:수)?)\s*[:：]\s*)\d{1,4}\s*-\s*\d{1,4}(?![\d-])",  # '동호수: 105-814'
                  r"\g<1>{주소}", text)

    def date_field(label_prefix, key, style):
        label = dates.setdefault(key, f"{label_prefix}{sum(1 for k in dates if k[0] == key[0]) + 1}")
        return "{날짜:" + label + "|" + style + "}"

    def dotted(m):
        try:
            y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
            dt.date(y, mo, d)
        except ValueError:
            return m.group(0)
        return date_field("날짜", ("d", y, mo, d), "요일" if m.group(4) else "일")

    def korean(m):
        try:
            y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
            dt.date(y, mo, d)
        except ValueError:
            return m.group(0)
        return date_field("날짜", ("d", y, mo, d), "요일" if m.group(4) else "일")

    def ym(m):
        y, mo = int(m.group(1)), int(m.group(2))
        if not 1 <= mo <= 12:
            return m.group(0)
        return date_field("해당월", ("m", y, mo), "월")

    wd = r"(\([월화수목금토일]\))?"
    text = re.sub(r"(?<![\d.])(\d{4})\s*[.\-/]\s*(\d{1,2})\s*[.\-/]\s*(\d{1,2})\.?" + wd, dotted, text)
    text = re.sub(r"(?<![\d.])(\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일" + wd, korean, text)
    text = re.sub(r"(?<![\d.])(\d{4})\s*년\s*(\d{1,2})\s*월(?!\s*\d)(?![가-힣]*일)", ym, text)
    text = re.sub(r"(?<![\d.])((?:19|20)\d{2})\s*\.\s*(\d{1,2})(?:\s*월|\.)?(?![\d.]|\s*\d)", ym, text)   # 2026. 10. · 2025.12 · 2026.10월
    text = re.sub(r"\d{1,3}(?:,\d{3})+", lambda m: re.sub(r"\d", "0", m.group(0)), text)   # 금액 → 0,000,000
    text = re.sub(r"\(주\)\s*[가-힣A-Za-z0-9&]+", "(주)○○○", text)                       # 업체명
    text = re.sub(r"주식회사\s*[가-힣A-Za-z0-9&]+", "주식회사 ○○○", text)
    return text


_RE_TITLE = re.compile(r"^\s*제\s*목\s*[:：]?\s*(.*)$")
_RE_RECV = re.compile(r"^\s*수\s*신\s*자?\s*[:：]?\s*(.*)$")


def _value_at(lines: list[str], i: int, rest: str) -> tuple[str, int]:
    """'제 목 …'처럼 같은 줄에 값이 있으면 그것을, '제 목' 글자만 있으면 다음 빈 줄이 아닌 줄을 값으로."""
    rest = rest.strip()
    if rest:
        return rest, i
    j = i + 1
    while j < len(lines) and not lines[j].strip():
        j += 1
    return (lines[j].strip(), j) if j < len(lines) else ("", i)


def split_header(lines: list[str]) -> tuple[str, str, int | None]:
    """수집한 글의 머리에서 (제목, 수신자, 제목 값이 있는 줄 번호)를 읽는다. 못 찾으면 줄 번호 None."""
    head = lines[:60]
    t_label = next((i for i, l in enumerate(head) if re.match(r"^\s*제\s*목(?:\s|[:：]|$)", l)), None)
    if t_label is None:
        return "", "", None
    title, t_idx = _value_at(lines, t_label, _RE_TITLE.match(lines[t_label]).group(1))
    receiver = ""
    for i, l in enumerate(lines[:t_label]):
        if not re.match(r"^\s*수\s*신(?:\s|[:：]|자|$)", l):
            continue
        value, _ = _value_at(lines, i, _RE_RECV.match(l).group(1))
        if value and not re.match(r"^\(?\s*경\s*유|^참\s*조|^제\s*목", value) and i + 1 <= t_label:
            receiver = value
        break
    return title, receiver, t_idx


_NAME_HEAD_RE = re.compile(r"^(성\s*명|이\s*름|대상자|수령인|계약자|세대주|신청인|입주자|참석자|받는\s*분)")


# 본문 뒤 홈넷 서식 부분: 발신명의(…관리소장), 결재란(기안자·검토자), 시행·접수·우·전화 줄. 서식 본문에서는 뺀다
_SENDER_RE = re.compile(r"주택관리공단\s*\S*\s*(?:관리소장|사업소장|지사장|본부장|센터장|사장)\s*$|"
                        r"^\S*(?:관리소장|사업소장|지사장|본부장|센터장)\s*$")
_FOOTER_WORDS = ("시행", "접수", "기안자", "검토자", "결재권자", "협조자", "전결", "대결")


def _cut_footer(lines: list[str]) -> list[str]:
    """본문 아래 발신명의·결재란·시행 줄부터 끝까지 뺀다(표로 들어온 경우 그 표 처음부터)."""
    for i, line in enumerate(lines):
        if i == 0:
            continue
        if line.strip().startswith("|"):
            cells = [c for c in _split_row(line) if c not in ("", "^", "<")]
        else:
            cells = [line.strip()] if line.strip() else []
        sender = any(_SENDER_RE.search(c) for c in cells)
        footer = sum(1 for c in cells if c in _FOOTER_WORDS) >= 1 and line.strip().startswith("|")
        if sender or footer:
            j = i
            if line.strip().startswith("|"):          # 그 표의 첫 줄부터
                while j > 0 and lines[j - 1].strip().startswith("|"):
                    j -= 1
            out = lines[:j]
            while out and not out[-1].strip():
                out.pop()
            return out
    return lines


def _hide_names_in_tables(lines: list[str]) -> list[str]:
    """표에서 머리글이 성명·이름·대상자 … 인 열의 사람 이름(한글 2~4자)을 000으로 바꾼다."""
    out = list(lines)
    i = 0
    while i < len(out):
        if not out[i].strip().startswith("|"):
            i += 1
            continue
        j = i
        while j < len(out) and out[j].strip().startswith("|"):
            j += 1
        rows = [_split_row(l) for l in out[i:j]]
        cols = [c for c, h in enumerate(rows[0]) if _NAME_HEAD_RE.match(h.replace("<br>", ""))]
        if cols:
            for r in range(1, len(rows)):
                if _is_sep(out[i + r]):
                    continue
                for c in cols:
                    if c < len(rows[r]) and re.fullmatch(r"[가-힣]{2,4}", rows[r][c].strip()):
                        rows[r][c] = "000"
                out[i + r] = "| " + " | ".join(rows[r]) + " |"
        i = j
    return out


def from_collected(text: str, path: str = "", area: str = "주택관리") -> str:
    """수집한 문서(글자 + 같은 이름의 .html)를 서식 파일 글자('제목:… --- 본문')로 바꾼다.
    area: 서식이 놓일 분야(임대·시설·주거복지·주택관리). 서식 고르기의 '기타 공문 → 수집한 서식' 묶음에 보인다."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x0c", "\n")
    lines = [re.sub(r"^\t+", lambda m: "  " * len(m.group(0)), l.rstrip()).replace("\t", "  ")
             for l in text.split("\n")]
    stem = os.path.splitext(os.path.basename(path))[0] if path else "수집한 서식"
    title, receiver, t_idx = split_header(lines)
    title = title or stem
    receiver = receiver or INTERNAL
    body = lines[t_idx + 1:] if t_idx is not None else lines

    html_path = os.path.splitext(path)[0] + ".html" if path else ""
    if html_path and os.path.isfile(html_path):      # 표 모양을 살리려면 HTML이 낫다
        try:
            with open(html_path, encoding="utf-8-sig") as f:
                hl = html_to_lines(f.read())
            key = _norm(title)[:24]
            pos = next((i for i, l in enumerate(hl) if key and key in _norm(l)), None)
            if pos is not None:
                body = hl[pos + 1:]
        except (OSError, UnicodeDecodeError):
            pass

    while body and not body[0].strip():
        body.pop(0)
    last = max((i for i, l in enumerate(body) if re.search(r"끝\.\s*$", l)), default=None)
    if last is not None:                               # '끝.' 뒤에는 안내문구(「…」·※)만 남긴다
        keep = []
        for l in body[last + 1:]:
            if not l.strip() or l.lstrip().startswith(("「", "※", "*")):
                keep.append(l)
            else:
                break
        body = body[:last + 1] + keep
    while body and not body[-1].strip():
        body.pop()
    body = ["—" if l.strip() == "---" else l for l in body]
    # 양쪽 정렬 때문에 생긴 긴 공백은 하나로(줄 앞 들여쓰기와 '붙임  '·'  끝.'의 두 칸은 그대로)
    body = [re.match(r"^\s*", l).group(0) + re.sub(r"(?<=\S) {3,}(?=\S)", " ", l.lstrip()) for l in body]
    body = _cut_footer(body)
    body = _hide_names_in_tables(body)
    in_attach = False                                   # 붙임 아래 둘째 항목은 첫 항목 숫자에 맞춰 6칸
    for i, l in enumerate(body):
        if re.match(r"^\s*붙\s*임", l):
            in_attach = True
        elif not l.strip():
            in_attach = False
        elif in_attach and re.match(r"^\s*\d+\.\s", l):
            body[i] = "      " + l.strip()
    out: list[str] = []
    for l in body:                                      # 연속 빈 줄은 하나로
        if l == "" and out and out[-1] == "":
            continue
        out.append(l)
    body = out

    dates: dict = {}
    title = _anonymize(title, dates).replace("\n", " ")
    body_text = _anonymize("\n".join(body), dates)
    group = "수집한 서식" if receiver == INTERNAL else "수집한 서식(수신자 있음)"
    if receiver != INTERNAL:
        receiver = _anonymize(receiver, dates)
    binder = ""
    meta_path = os.path.splitext(path)[0] + ".meta.json" if path else ""
    if meta_path and os.path.isfile(meta_path):         # 수집할 때 함께 저장한 편철
        try:
            import json
            with open(meta_path, encoding="utf-8-sig") as f:
                binder = str(json.load(f).get("편철", "") or "").strip()
        except (OSError, ValueError):
            binder = ""
    memo = "홈넷 대장에서 모은 문서로 만든 서식 — 쓰기 전에 남은 개인정보가 없는지 확인하세요."
    bundle = group
    if binder:
        memo += f" 원본 편철: {binder}"
        bundle = f"편철 · {binder}"                       # 서식 고르기에서 편철별로 묶어 보인다
    head = (f"제목: {title}\n수신자: {receiver}\n구분: {group}\n분야: {area or '주택관리'}\n"
            f"묶음: {bundle}\n메모: {memo}\n")
    return f"{head}---\n{body_text}\n"
