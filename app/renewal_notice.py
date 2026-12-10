"""갱신계약 사전서류 제출 안내(국민·영구임대)의 붙임 한글 파일(서식 머리말 '붙임한글: 이름').

양식: 단지마다 [한글파일 넣기]로 넣은 우리 단지 파일 그대로(KODAS 데이터\\양식\\이름.hwp).
      안의 날짜·월만 이번 공문에 맞게 바꾼다(한글을 띄우지 않는다). 못 찾은 곳은 make()가 알려 준다.
단지마다 쓰는 파일이 달라 글자 모양을 정해 두지 않고 찾고, 찾은 자리의 숫자·요일만 바꾼다(점·따옴표·띄어쓰기는 그대로).
  신청·접수·제출 기간   '26.11.2.(월요일) ∼ 11.16.(금) · '26. 11. 2～11. 16 · 2026년 11월 2일부터 11월 16일까지
                        → 안내문시행일 ∼ 제출기한 (석 달이 넘는 기간·계약기간은 건드리지 않는다)
  제출기한 하나만 있는 곳  제출기한 : 2026. 11. 16.(금) · 11월 16일(금)까지 제출   → 제출기한
  안내문 시행일('26. 11. 2.)                                               → 안내문시행일
  갱신월   (5월 갱신) · 갱신계약 신청서 ( 5월 ) · 2027년 5월 국민임대 갱신계약  → 갱신월
  절차표 월 칸  '27.2월 말 · '27. 3월 중 · 2027년 5월 말
                        → 양식의 갱신월(안 적혀 있으면 마지막 칸의 달)과의 간격 그대로 이번 갱신월에 맞춘다
  2026년   월   일 · 2026.  .  .       → 안내문시행일의 해
법령 날짜(’18.12.11. 이후, 개정 2025. 10. 31.)는 그대로 둔다. 바꿀 것 같은데 못 바꾼 글은 make()가 알려 준다.
"""
import datetime as dt
import os
import re
import shutil

import paths

NAME = "붙임1 국민임대 갱신계약 사전 서류제출 안내문"            # 1안(내부결재)에 붙이는 이름
EXT = ".hwp"
WEEK = "월화수목금토일"
S = r"[\s\0]*"                            # 띄어쓰기·고정폭 빈칸(컨트롤)
Q = "['’‘`´′＇]"
TILDE = "[～~∼〜∽–—-]"
CTX = re.compile("신청|접수|제출|서류")              # 이 글이 있는 문단의 기간만(또는 칸에 기간만 있을 때)
TITLE = re.compile(r"(?:신청|접수|제출)[^\d]{0,6}(?:기간|기한|일정)[^\d]{0,30}$")      # 날짜 바로 앞의 '신청기간(방문 접수 시) :'
NOT_PERIOD = re.compile("계약기간|임대기간|거주|취득|출산|출생|모집공고")
LAW = re.compile("개정|이후|이전|법|규칙|고시|공고|취득|출산|출생|기준일|규정")
MAX_DAYS = 92


def _date_re(p: str, year: str) -> str:
    """날짜 하나. 묶음: {p}q 따옴표 {p}y 해 {p}s 해 뒤 점 {p}m 달 {p}d 날 {p}w 요일. year: '' 꼭, '?' 없어도 됨."""
    return (rf"(?:(?P<{p}q>{Q}{{0,2}})(?P<{p}y>20\d\d|\d\d)(?P<{p}s>{S}(?:년|\.{{1,2}}|[-/]){S})){year}"
            rf"(?P<{p}m>\d{{1,2}}){S}(?:월|\.|[-/]){S}(?P<{p}d>\d{{1,2}})(?!\d)(?:{S}일|\.)?"
            rf"(?:{S}\({S}(?P<{p}w>[월화수목금토일])(?:요일)?{S}\))?")


HEAD = r"(?<![\d.,])"
RE_RANGE = re.compile(HEAD + _date_re("a", "?") + rf"(?:{S}\d{{1,2}}:\d\d)?{S}(?:{TILDE}|부터|에서){S}" + _date_re("b", "?")
                      + rf"(?!\d|{S}(?:%|원))")
RE_ISSUE = re.compile(rf"(?:시행일|발송일|안내일|통보일){S}[(:：]?{S}" + _date_re("a", ""))
RE_LIMIT = re.compile(rf"(?:제출|접수|신청)?{S}(?:기한|마감일?){S}[)\]]?{S}[(:：]?{S}" + _date_re("a", "?"))
RE_UNTIL = re.compile(HEAD + _date_re("a", "?") + rf"(?:{S}\d{{1,2}}:\d\d)?{S}까지")
YM = rf"(?:(?P<y>20\d\d|\d\d)(?P<s>{S}(?:년|\.){S}))?(?<!\d)(?P<m>\d{{1,2}}){S}월"
RE_GAENG = (re.compile(YM + rf"{S}(?:말{S})?(?:기간만료{S})?갱신"),
            re.compile(YM + rf"{S}(?:\S{{0,4}}임대(?:주택)?|행복주택){S}갱신"),
            re.compile(rf"갱신계약{S}신청서{S}\({S}" + YM + rf"{S}\)"),
            re.compile(rf"갱신{S}(?:예정)?월{S}[:：(]{S}" + YM))
RE_MONTH = re.compile(rf"^{S}{Q}{{0,2}}(?P<y>20\d\d|\d\d){S}(?:년|\.{{1,2}}){S}(?P<m>\d{{1,2}}){S}월"
                      rf"{S}(?:말|중순|중|초순|초|경|상순|하순){S}(?:경|까지)?{S}$")
RE_YEAR = re.compile(r"(20\d\d)(년\s+월\s+일|\.\s+\.\s+\.)")
RE_LEFT = re.compile(HEAD + rf"{Q}{{0,2}}(?P<y>20\d\d|\d\d){S}(?:년|\.){S}(?P<m>\d{{1,2}}){S}(?:월|\.)(?:{S}\d{{1,2}}(?:{S}일|\.)?)?")


def file_name(name: str) -> str:
    """한글 안내문은 늘 붙임1(엑셀이 붙임2, 2026-12-04). 고친 서식의 머리말이 예전 '붙임2 …'여도 맞춘다."""
    return re.sub(r"^붙임\s*2(?!\d)", "붙임1", name)


def template_path(name: str = NAME) -> str:
    """단지 한글 파일(KODAS 데이터\\양식\\이름.hwp). 사용자가 [한글파일 넣기]로 넣은 우리 단지 파일이다.
    (예전엔 광주양림2 안내문을 기본으로 꺼내 두었으나, 단지마다 내용이 달라 넣은 파일만 쓴다 — 2026-12-02)"""
    name = file_name(name)
    path = os.path.join(paths.sub_dir("양식"), name + EXT)
    old = os.path.join(os.path.dirname(path), re.sub(r"^붙임1", "붙임2", name) + EXT)
    if old != path and os.path.isfile(old) and not os.path.isfile(path):     # 예전 이름(붙임2 …)으로 넣어 둔 파일
        try:
            os.replace(old, path)
        except OSError:                    # 한글에서 열어 둔 동안은 예전 이름 그대로 쓴다
            return old
    return path


def has_template(name: str = NAME) -> bool:
    return os.path.isfile(template_path(name))


def to_hwp(src: str, folder: str) -> str:
    """.hwpx 등 다른 한글 형식을 한글 프로그램으로 열어 .hwp로 저장한다(요즘 한글은 기본이 .hwpx, 2026-12-10).
    돌려주는 값: folder에 만든 .hwp 경로."""
    import hwp_report
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, os.path.splitext(os.path.basename(src))[0] + EXT)
    h = hwp_report.Hwp()
    try:
        if not h.h.Open(os.path.abspath(src), "", "forceopen:true"):
            raise ValueError("한글에서 파일을 열지 못했습니다.")
        h.h.SaveAs(out, "HWP", "")
    finally:
        h.quit()
    if not os.path.isfile(out):
        raise ValueError("한글(.hwp) 파일로 바꾸지 못했습니다.\n한글에서 '다른 이름으로 저장' → 한글 문서(*.hwp)로 저장해 넣어 주세요.")
    return out


def install(src: str, name: str = NAME) -> str:
    """고른 한글 파일을 이 서식의 단지 파일(.hwp)로 저장한다(전 파일은 덮는다). .hwpx면 한글로 .hwp로 바꿔 넣는다.
    돌려주는 값: 저장한 경로."""
    import olefile
    import hwp_fill
    if not olefile.isOleFile(src):            # .hwpx(요즘 한글 기본 저장 형식, 압축 파일)
        import zipfile
        if not (src.lower().endswith(".hwpx") and zipfile.is_zipfile(src)):
            raise ValueError("한글 파일(.hwp·.hwpx)만 넣을 수 있습니다.")
        import pii_guard
        try:
            src = to_hwp(src, os.path.join(pii_guard.temp_dir(), "붙임한글변환"))
        except Exception as ex:
            raise ValueError(f".hwpx 파일을 .hwp로 바꾸지 못했습니다({ex}).\n"
                             "한글에서 '다른 이름으로 저장' → 한글 문서(*.hwp)로 저장해 넣어 주세요.") from ex
    with olefile.OleFileIO(src) as ole:      # 암호·배포용 문서는 본문이 잠겨 있어 글자를 찾을 수 없다
        flags = ole.openstream("FileHeader").read()[36] if ole.exists("FileHeader") else 0
    if flags & 0b110:
        raise ValueError("암호가 걸렸거나 배포용으로 저장한 한글 파일이라 날짜를 바꿀 수 없습니다.\n"
                         "한글에서 암호·배포용을 푼 파일을 넣어 주세요.")
    if not any(t.strip("\0 \r\n") for t in hwp_fill.texts(src)):
        raise ValueError("한글 파일에서 글자를 찾지 못했습니다(그림으로만 된 문서).")
    out = template_path(name)
    if os.path.abspath(src) != os.path.abspath(out):
        shutil.copy2(src, out)
    return out


def check(name: str = NAME, today: dt.date | None = None) -> tuple[dict, str]:
    """넣어 둔 파일에서 날짜를 얼마나 찾는지 미리 본다(넣을 때 바로 알려 주려고, 2026-12-10).
    돌려주는 값: (찾은 곳 수 = editor의 found, 물어볼 글 = warning)."""
    import hwp_fill
    today = today or dt.date.today()
    g = _month(_ym(today) + 6)
    texts = hwp_fill.texts(template_path(name))
    edit, found = editor(texts, {"갱신월": g, "안내문시행일": today, "제출기한": today + dt.timedelta(days=14)}, today)
    for t in texts:
        edit(t)
    return found, warning(found)


def notice_name(name: str = NAME) -> str:
    """안내문(2안)에 붙일 이름: '붙임1 …' → '붙임 …'."""
    return re.sub(r"^붙임\s*\d+\.?\s*", "붙임 ", name)


def _ym(d: dt.date) -> int:
    return d.year * 12 + d.month - 1


def _month(n: int) -> dt.date:
    return dt.date(n // 12, n % 12 + 1, 1)


def _year(y: str) -> int:
    return int(y) if len(y) == 4 else 2000 + int(y)


def _day(m, p: str, year: int | None = None) -> dt.date | None:
    try:
        return dt.date(_year(m[p + "y"]) if m[p + "y"] else year, int(m[p + "m"]), int(m[p + "d"]))
    except (TypeError, ValueError):
        return None


def _bare(t: str, m) -> bool:
    """문단(칸)에 이 날짜만 있는지."""
    return not re.sub(r"[\s\0()\[\]:：□○·\-*까지]", "", t[:m.start()] + t[m.end():])


def _periods(t: str):
    """문단 안의 신청·접수·제출 기간."""
    for m in RE_RANGE.finditer(t):
        a = _day(m, "a", 2000 if not m["ay"] else None)        # 해를 안 적었으면 길이만 본다
        b = _day(m, "b", a.year) if a else None
        if a and b and b < a and not m["by"]:
            b = _day(m, "b", a.year + 1)
        sure = TITLE.search(t[:m.start()])         # 신청기간이라고 적혀 있으면 양식의 날짜가 틀려 있어도(11.2 ∼ 10.16) 바꾼다
        if not (a and b) or not (sure or 0 <= (b - a).days <= MAX_DAYS) or NOT_PERIOD.search(t[max(0, m.start() - 20):m.start()]):
            continue
        if not m["ay"] and not (m["aw"] or "월" in m.group()):  # '1.5 ~ 2.5' 같은 숫자
            continue
        if CTX.search(t) or _bare(t, m):
            yield m, (a if m["ay"] else None)


def _renewals(t: str):
    """문단 안의 갱신월(겹치지 않게)."""
    got = []
    for rx in RE_GAENG:
        for m in rx.finditer(t):
            if 1 <= int(m["m"]) <= 12 and all(m.start("m") != g.start("m") for g in got):
                got.append(m)
    return got


def plan(texts: list[str]) -> int | None:
    """양식의 갱신월(달 번호 = 해*12+달-1). 절차표 월 칸의 간격을 재는 기준. 못 읽으면 None."""
    gm = start = None
    cells = []
    for t in texts:
        if gm is None:
            gm = next(((int(m["m"]), _year(m["y"]) if m["y"] else None) for m in _renewals(t)), None)
        if start is None:
            start = next((a for _m, a in _periods(t) if a), None) or next(
                (d for m in RE_ISSUE.finditer(t) if not LAW.search(t[max(0, m.start() - 15):m.start()])
                 and (d := _day(m, "a"))), None)
        if (m := RE_MONTH.match(t)) and 1 <= int(m["m"]) <= 12:
            cells.append(_year(m["y"]) * 12 + int(m["m"]) - 1)
    if gm and gm[1]:
        return gm[1] * 12 + gm[0] - 1
    if gm and start:                       # 시행일 뒤 첫 그 달
        return (start.year + (gm[0] <= start.month)) * 12 + gm[0] - 1
    return max(cells[:8]) if cells else None      # 절차표 마지막 칸 = 갱신계약 체결(갱신월)


def values(dates: dict, today: dt.date | None = None) -> dict:
    """공문 날짜. dates: 갱신월(그 달 아무 날)·안내문시행일·제출기한(date)."""
    g, end = dates.get("갱신월"), dates.get("제출기한")
    if not g or not end:
        raise ValueError("갱신월과 제출기한을 넣어 주세요(붙임 안내문의 날짜를 채웁니다).")
    return {"갱신월": g, "start": dates.get("안내문시행일") or today or dt.date.today(), "end": end}


def _num(old: str, n: int) -> str:
    return f"{n:02d}" if old.startswith("0") else str(n)


def _put(m, p: str, d: dt.date) -> list:
    """찾은 날짜 자리의 숫자·요일만 d로."""
    out = [(m.start(p + "m"), m.end(p + "m"), _num(m[p + "m"], d.month)),
           (m.start(p + "d"), m.end(p + "d"), _num(m[p + "d"], d.day))]
    if m[p + "y"]:
        out.append((m.start(p + "y"), m.end(p + "y"), str(d.year)[-len(m[p + "y"]):]))
    if m[p + "w"]:
        out.append((m.start(p + "w"), m.end(p + "w"), WEEK[d.weekday()]))
    return out


def editor(texts: list[str], dates: dict, today: dt.date | None = None):
    """hwp_fill.replace 에 넘길 문단별 바꾸기 함수와, 찾은 곳 수 dict('못 바꾼 글'은 목록)."""
    base, v = plan(texts), values(dates, today)
    g, start, end = v["갱신월"], v["start"], v["end"]
    found = {"갱신월": 0, "신청기간": 0, "제출기한": 0, "절차표 월": 0, "시행일": 0, "못 바꾼 글": []}

    def edit(t: str) -> list:
        out, spans = [], []

        def add(m, edits, what):
            if any(a < m.end() and m.start() < b for a, b in spans):
                return
            spans.append(m.span())
            out.extend(edits)
            found[what] += 1

        for m, _a in _periods(t):
            e = _put(m, "a", start) + _put(m, "b", end)
            if m["ay"] and not m["by"] and end.year != start.year:      # 해를 넘기면 끝 날짜에도 해를 적는다
                at = m.start("bm")
                sep = m["as"] if "\0" not in m["as"] else "."
                e = [x for x in e if x[0] != at] + [(at, m.end("bm"), f"{m['aq']}{str(end.year)[-len(m['ay']):]}{sep}"
                                                     + _num(m["bm"], end.month))]
            add(m, e, "신청기간")
        for m in RE_ISSUE.finditer(t):
            if _day(m, "a") and not LAW.search(t[max(0, m.start() - 15):m.start()]):
                add(m, _put(m, "a", start), "시행일")
        for rx in (RE_LIMIT, RE_UNTIL):
            for m in rx.finditer(t):
                near = t[max(0, m.start() - 25):m.end() + 25]
                if _day(m, "a", 2000) and CTX.search(near) and not LAW.search(near) and not NOT_PERIOD.search(near) \
                        and not re.search("부터|" + TILDE, t[max(0, m.start() - 4):m.start()]):
                    add(m, _put(m, "a", end), "제출기한")
        for m in _renewals(t):
            e = [(m.start("m"), m.end("m"), _num(m["m"], g.month))]
            if m["y"]:
                e.append((m.start("y"), m.end("y"), str(g.year)[-len(m["y"]):]))
            add(m, e, "갱신월")
        if base is not None and (m := RE_MONTH.match(t)) and 1 <= int(m["m"]) <= 12:
            d = _month(_ym(g) + _year(m["y"]) * 12 + int(m["m"]) - 1 - base)
            add(m, [(m.start("y"), m.end("y"), str(d.year)[-len(m["y"]):]),
                    (m.start("m"), m.end("m"), _num(m["m"], d.month))], "절차표 월")
        for m in RE_YEAR.finditer(t):
            out.append((m.start(1), m.end(1), str(start.year)))
        if (m := re.search(r"(?:신청|접수|제출)[\s\0]*(?:기간|기한)[^\d:：]{0,20}[:：][^\d]{0,6}\d", t)) and not any(
                a < m.end() + 12 and m.start() < b for a, b in spans):
            found["못 바꾼 글"].append(" ".join(t[m.start():m.end() + 25].replace("\0", " ").split()))
        for m in RE_LEFT.finditer(t):      # 요즘 날짜인데 안 바꾼 것(법령 날짜는 빼고)
            if any(a < m.end() and m.start() < b for a, b in spans) or not 1 <= int(m["m"]) <= 12:
                continue
            near = t[max(0, m.start() - 25):m.end() + 25]
            if abs(_year(m["y"]) * 12 + int(m["m"]) - 1 - _ym(start)) <= 18 and not LAW.search(near) \
                    and (_bare(t, m) or re.search("신청|접수|제출|갱신|기한|까지|시행일|체결", near)):
                text = " ".join(near.replace("\0", " ").split())
                if text not in found["못 바꾼 글"]:
                    found["못 바꾼 글"].append(text)
        return out

    return edit, found


def make(dates: dict, folder: str, today: dt.date | None = None, name: str = NAME) -> tuple[str, dict]:
    """이번 달 붙임 안내문을 folder에 만든다. 돌려주는 값: (만든 파일 경로, 찾은 곳 수·못 바꾼 글 = editor의 found)."""
    import hwp_fill
    src = template_path(name)
    if not os.path.isfile(src):
        raise ValueError(f"'{name}' 한글 파일을 아직 넣지 않았습니다.")
    out = os.path.join(folder, file_name(name) + EXT)
    edit, found = editor(hwp_fill.texts(src), dates, today)
    hwp_fill.replace(src, out, edit)
    return out, found


def warning(found: dict) -> str:
    """작성 전에 물어볼 글. 물을 것이 없으면 ''.
    단지마다 파일이 달라 없는 항목(갱신월·절차표 등)은 문제 삼지 않고, 안 바뀐 날짜가 보이거나 하나도 못 바꿨을 때만."""
    left = found["못 바꾼 글"]
    if not any(n for k, n in found.items() if k != "못 바꾼 글"):
        if not left:
            return "넣어 둔 한글 파일에는 바꿀 날짜가 없습니다(신청기간·갱신월 등).\n파일을 그대로 붙입니다."
        head = "넣어 둔 한글 파일에서 바꿀 날짜를 찾지 못했습니다."
    elif left:
        head = "날짜를 바꿨지만, 아래 글의 날짜는 그대로입니다."
    else:
        return ""
    return head + ("\n\n" + "\n".join(f"· {x}" for x in left[:6]) if left else "")


def summary(found: dict) -> str:
    return ", ".join(f"{k} {n}곳" for k, n in found.items() if k != "못 바꾼 글" and n) or "바꾼 날짜 없음"


def copy_for_notice(path: str, name: str = NAME) -> str:
    """같은 파일을 안내문(2안)용 이름('붙임 …')으로 옆에 복사한다."""
    out = os.path.join(os.path.dirname(path), notice_name(name) + EXT)
    shutil.copy2(path, out)
    return out
