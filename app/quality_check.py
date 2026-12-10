"""품질평가 체크하기 — 평가표(항목별평가표)를 가지(부문 › 영역 › 번호·지표 › 평가항목)로 펼치고,
항목마다 준비할 서류와 첨부할 공문을 정리한다.

- A열(평가부문) · B열(평가영역) · C열(평가지표)의 '(27)' 같은 점수를 그대로 보여 준다.
- C열은 D열 번호와 함께: '1-1 입·퇴거 시설관리 (2)'.
- H열(준비서류)의 '•' 줄마다
    · 공문(문서)이 필요한 줄 → '공문 첨부'
    · 그 밖의 서류(대장·일지·캡처·사진 …) → '퇴거 세대 점검 대장 준비(별첨)'
    · 안내 문구(본사 일괄 통보, ~해야 함 등) → 안내
- 첨부한 공문은 파일 경로만 KODAS 데이터의 '품질평가체크.json'에 둔다(파일 내용은 복사하지 않는다).
"""
import json
import os
import safe_io
import re
import unicodedata
from dataclasses import dataclass, field

import quality_eval as qe

STORE = "품질평가체크.json"
_SCORE = re.compile(r"\(\s*([\d.]+)\s*\)\s*$")


def split_score(raw: str) -> tuple[str, str]:
    """'유지\\n관리\\n(27)' → ('유지관리', '27'). 점수가 없으면 ''."""
    s = unicodedata.normalize("NFKC", qe._s(raw)).replace("\n", " ").strip()
    m = _SCORE.search(s)
    score = ""
    if m:
        score = m.group(1).rstrip("0").rstrip(".") if "." in m.group(1) else m.group(1)
        s = s[:m.start()]
    return re.sub(r"\s+", "", s), score


def _fmt(v) -> str:
    if v is None:
        return ""
    return f"{v:g}"


@dataclass
class Indicator:
    no: str
    name: str
    score: str
    items: list = field(default_factory=list)

    @property
    def label(self) -> str:
        return " ".join(x for x in (self.no, self.name, f"({self.score})" if self.score else "") if x)


@dataclass
class Area:
    name: str
    score: str
    indicators: list = field(default_factory=list)

    @property
    def label(self) -> str:
        return (self.name or "(영역 없음)") + (f" ({self.score})" if self.score else "")


@dataclass
class Part:
    name: str
    score: str
    areas: list = field(default_factory=list)

    @property
    def label(self) -> str:
        return self.name + (f" ({self.score})" if self.score else "")


def _raw_heads(path: str) -> dict:
    """평가항목 줄 → (A열, B열, C열) 원래 글자(점수 포함). 병합 칸은 위 칸 값을 이어 쓴다."""
    from openpyxl import load_workbook
    wb = load_workbook(path, read_only=False, data_only=True)
    ws = wb[qe.SHEET]
    out, a, b, c = {}, "", "", ""
    for r in range(5, ws.max_row + 1):
        va, vb, vc = (qe._s(ws.cell(r, i).value) for i in (1, 2, 3))
        if va and va not in ("평가점수", "총점"):
            a, b, c = va, "", ""
        if vb:
            b, c = vb, ""
        if vc:
            c = vc
        out[r] = (a, b, c)
    wb.close()
    return out


def open_draft() -> str:
    """지금 엑셀에 열려 있는 품질평가 초안(항목별평가표가 있는 파일). 없으면 ''.
    (Office 임시 사본 'INetCache'는 빼고, 평가 근거가 적힌 것을 먼저)"""
    try:
        import explain_list
        paths_ = [p for p in explain_list.open_workbooks() if "inetcache" not in p.lower()]
    except Exception:
        return ""
    found = []
    for p in paths_:
        try:
            if qe.is_sheet(p):
                items = qe.load(p)
                found.append((sum(bool(it.basis) for it in items), p))
        except Exception:
            continue
    found.sort(reverse=True)
    return found[0][1] if found else ""


def load_tree(path: str) -> list[Part]:
    items = qe.load(path)
    heads = _raw_heads(path)
    parts: list[Part] = []
    for it in items:
        ra, rb, rc = heads.get(it.row, ("", "", ""))
        pn, ps = split_score(ra) if ra else (it.part, "")
        an, as_ = split_score(rb) if rb else ("", "")
        cn, cs = split_score(rc) if rc else ("", "")
        if not parts or parts[-1].name != pn:
            parts.append(Part(pn, ps))
        p = parts[-1]
        if not p.areas or p.areas[-1].name != an:
            p.areas.append(Area(an, as_))
        a = p.areas[-1]
        if not a.indicators or (a.indicators[-1].no, a.indicators[-1].name) != (it.no, cn):
            a.indicators.append(Indicator(it.no, cn, cs))
        a.indicators[-1].items.append(it)
    return parts


def indicators(parts: list[Part]) -> list[tuple]:
    """(부문, 영역, 지표) 차례대로 — [다음 번호 ▶]에 쓴다."""
    return [(p, a, ind) for p in parts for a in p.areas for ind in a.indicators]


# ---------------- 준비서류(H열) → 할 일 ----------------
_OFFICIAL = re.compile(r"공문|문서|결과\s*보고|실적\s*보고|보고서|시행문")
_NOTICE = re.compile(r"일괄\s*통보|(?:하여야|해야)\s*함|확인\s*가능\s*하여야|예외\s*없이|에\s*한함|유효\)?$|인정$")


@dataclass
class Task:
    text: str           # 서류 이름(• 뒤 글자)
    kind: str           # '공문' / '별첨' / '안내'
    details: list = field(default_factory=list)   # 아래 '-', '*', '※' 줄

    @property
    def line(self) -> str:
        if self.kind == "공문":
            return f"공문 첨부: {self.text}"
        if self.kind == "별첨":
            return f"{self.text} 준비(별첨)"
        return self.text


def tasks(docs: str) -> list[Task]:
    """H열 글자를 '•' 단위 할 일로 나눈다."""
    out: list[Task] = []
    for raw in (docs or "").replace("\r", "").split("\n"):
        line = raw.strip()
        if not line:
            continue
        chunks = [x.strip() for x in line.split("•")]
        if not raw.lstrip().startswith("•"):
            head, chunks = chunks[0], chunks[1:]
            if head:
                if out and re.match(r"^[-*※]", head):
                    out[-1].details.append(head)
                elif out:                       # 앞 줄이 줄바꿈된 이어지는 글
                    out[-1].text = (out[-1].text + " " + head).strip()
                else:
                    out.append(Task(head, "안내"))
        else:
            chunks = chunks[1:]
        for ch in chunks:
            ch = re.sub(r"\s{2,}", " ", ch).strip().rstrip(",").strip()
            if ch:
                out.append(Task(ch, ""))
    for t in out:
        if t.kind:
            continue
        if _NOTICE.search(t.text):
            t.kind = "안내"
        elif _OFFICIAL.search(t.text):
            t.kind = "공문"
        else:
            t.kind = "별첨"
    return out


# ---------------- 평가 관련 공문: 초안 평가 근거(I열, 대장관리에서 찾아 적은 줄) ----------------
# 예) '광주양림2- 728(26.04.16) 상반기 지하저수조 청소 홍보 실시 보고', '3월-126(26.01.19) …', '264(26.2.9.) …'
_DOC_RE = re.compile(r"^(?:(?P<pre>[^()\s]*?)\s*[-_]\s*)?(?P<no>\d{1,5})\s*"
                     r"\((?P<date>\d{2,4}\s*\.\s*\d{1,2}\s*\.\s*\d{1,2}\s*\.?)\)\s*(?P<title>\S.*)$")


@dataclass
class Doc:
    no: str             # 문서번호(등록번호)
    date: str           # '26.04.16'
    title: str
    pre: str = ""       # 번호 앞 글자(단지 약칭·'3월' 등)
    more: int = 0       # 같은 공문이 달마다 되풀이되어 뺀 개수
    raw: str = ""       # 평가 근거의 원래 줄(대장에서 찾을 때 quality_draft.parse_refs로 읽는다)
    dates: list = field(default_factory=list)   # 되풀이된 공문까지 모든 날짜(일정 연동용)
    same: list = field(default_factory=list)    # 되풀이되어 뺀 공문들(원래 줄)

    @property
    def line(self) -> str:
        return f"{self.no}({self.date}) {self.title}"

    def sort_date(self) -> tuple:
        n = [int(x) for x in re.findall(r"\d+", self.date)]
        return tuple(n) if len(n) == 3 else (0, 0, 0)


_MONTH = re.compile(r"\d{1,2}\s*월")
_PERIOD = re.compile(r"(\d)\s*/\s*4\s*분기|(\d)\s*분기|(상|하)\s*반기")


def _period(title: str) -> tuple:
    """분기·반기 표시(다르면 서로 다른 공문으로 본다)."""
    return tuple(sorted("".join(x for x in m.groups() if x) for m in _PERIOD.finditer(title)))


def _repeat_key(title: str) -> str:
    """달마다 되풀이되는 공문을 하나로 묶는 열쇠: 연·월·차수·형·숫자를 빼고 '안내문'은 '안내'로."""
    s = _PERIOD.sub("", title)
    s = re.sub(r"\d{2,4}\s*년|\d{1,2}\s*월|\d+\s*차|\d+\s*형|\d+", "", s)
    s = re.sub(r"[\s()\[\]_.,·『』「」\-~‘’']+", "", s)
    return s.replace("안내문", "안내").replace("대상세대", "")


def _same_doc(a: str, b: str) -> bool:
    if a == b:
        return True
    import similar
    return similar._dice(similar._bigrams(a), similar._bigrams(b)) >= 0.8


SKIP_TITLE = re.compile(r"재수립")


def related_docs(basis: str) -> list[Doc]:
    """평가 근거 글에서 공문 줄만 뽑는다. 달마다 되풀이되는 공문은 가장 최근 하나만(나머지 개수는 more)."""
    docs: list[Doc] = []
    for line in (basis or "").replace("\r", "").split("\n"):
        line = line.strip()
        if not line or line.startswith(("✗", qe.MISS_MARK.strip())):
            continue
        m = _DOC_RE.match(line)
        if not m or not m.group("title").strip():
            continue
        if SKIP_TITLE.search(m.group("title")):          # 재수립 공문은 넣지 않는다(2026-11-26 사용자)
            continue
        date = re.sub(r"\s+", "", m.group("date")).rstrip(".")
        docs.append(Doc(no=m.group("no"), date=date, title=m.group("title").strip(),
                        pre=(m.group("pre") or "").strip(), raw=line, dates=[date]))
    groups: list = []                      # [(열쇠, 분기·반기, [공문])]
    for d in docs:
        k, per = _repeat_key(d.title), _period(d.title)
        monthly = bool(_MONTH.search(d.title))
        # 글자가 같으면 하나로, 조금 달라도(안내/안내문 등) 둘 다 'N월'이 든 달마다 공문이면 하나로
        g = next((g for g in groups if g[1] == per and (g[0] == k or (monthly and g[3] and _same_doc(g[0], k)))),
                 None)
        if g is None:
            groups.append((k, per, [d], monthly))
        else:
            g[2].append(d)
    out = []
    for _k, _p, g, _m in groups:
        g = sorted(g, key=Doc.sort_date)
        keep = g[-1]
        keep.more = len(g) - 1
        keep.dates = [d.date for d in g]
        keep.same = [d.raw for d in g[:-1]]
        out.append(keep)
    return out


# ---------------- 관련 공문 묶음: 홍보 → 실시 → 결과 보고처럼 한 일의 공문들 ----------------
# 제목에서 '단계' 말(홍보·실시·결과·보고·완료·지적사항·보수 …)을 빼면 같은 일인 공문끼리 하나로 묶는다.
# 예) '상반기 지하저수조 청소 홍보 실시 보고' + '지하저수조 청소 결과 보고(상반기)'
#     '소방시설물 종합점검 실시 홍보' + '소방시설물 종합점검 지적사항 보수 완료 보고'
_STAGE = re.compile(r"보고서|홍보물|홍보|실시|시행|결과|보고|완료|지적\s*사항|보수|안내|공고|게시|통보|알림|"
                    r"재수립|수립|계획|신청|접수|제출|개최|및|의|에\s*대한|에\s*따른|따른")


def topic_key(title: str) -> str:
    s = _PERIOD.sub("", title)
    s = re.sub(r"\d{2,4}\s*년|\d{1,2}\s*월|\d+\s*차|\d+\s*형|\d+|\(.*?\)|「|」|『|』", " ", s)
    s = _STAGE.sub(" ", s)
    return re.sub(r"[\s()\[\]_.,·\-~‘’'\"]+", "", s)


@dataclass
class Bundle:
    topic: str              # 묶음 열쇠(제목에서 단계 말을 뺀 것)
    period: tuple           # 분기·반기 표시
    docs: list              # [Doc] 날짜 차례

    @property
    def id(self) -> str:
        return f"{self.topic}|{''.join(self.period)}"

    @property
    def name(self) -> str:
        """화면에 보일 묶음 이름: 가장 짧은 제목."""
        return min((d.title for d in self.docs), key=len)

    @property
    def cycle(self) -> str:
        """되풀이 주기(일정 연동용): 월별 / 분기 / 반기 / 연간."""
        if any(d.more for d in self.docs) and any(_MONTH.search(d.title) for d in self.docs):
            return "월별"
        if any("반기" in d.title for d in self.docs):
            return "반기"
        if any("분기" in d.title for d in self.docs):
            return "분기"
        if sum(len(d.dates) for d in self.docs) >= 6:
            return "월별"
        return "연간"

    @property
    def months(self) -> list:
        """공문이 나간 달(일정 연동용) — 날짜 '26.04.16'의 4."""
        out = set()
        for d in self.docs:
            for x in d.dates:
                n = re.findall(r"\d+", x)
                if len(n) >= 2:
                    out.add(int(n[1]))
        return sorted(out)


def _same_topic(a: str, b: str) -> bool:
    if not a or not b:
        return a == b
    if a == b or (len(a) >= 4 and len(b) >= 4 and (a in b or b in a)):
        return True
    import similar
    return similar._dice(similar._bigrams(a), similar._bigrams(b)) >= 0.75


def bundles(docs: list) -> list[Bundle]:
    """관련 공문(related_docs 결과)을 같은 일끼리 묶는다. 분기·반기가 다르면 다른 묶음."""
    out: list[Bundle] = []
    for d in docs:
        k, per = topic_key(d.title), _period(d.title)
        b = next((b for b in out if b.period == per and _same_topic(b.topic, k)), None)
        if b is None:
            out.append(Bundle(k or d.title, per, [d]))
        else:
            b.docs.append(d)
    for b in out:
        b.docs.sort(key=Doc.sort_date)
    return out


# ---------------- 완료 체크 ----------------
def done_of(store: dict, k: str) -> set:
    e = store.get(k)
    return set((e or {}).get("done", [])) if isinstance(e, dict) else set()


def set_done(store: dict, k: str, bid: str, on: bool) -> None:
    e = entry(store, k)
    done = [x for x in e.get("done", []) if x != bid]
    if on:
        done.append(bid)
    e["done"] = done


# ---------------- 매달 작성해야 하는 공문: 달마다 작성했는지 ----------------
def doc_year(b) -> int:
    """묶음 공문들이 나간 해(날짜 '26.04.16' → 2026). 모르면 올해."""
    import datetime as _dt
    for d in b.docs:
        for x in d.dates:
            n = re.findall(r"\d+", x)
            if n:
                y = int(n[0])
                return y + 2000 if y < 100 else y
    return _dt.date.today().year


def due_months(b, today=None) -> list:
    """작성했어야 하는 달: 그 해 1월 ~ (올해면 이번 달, 지난해면 12월)."""
    import datetime as _dt
    today = today or _dt.date.today()
    y = doc_year(b)
    last = 12 if y < today.year else (today.month if y == today.year else 0)
    return list(range(1, last + 1))


def month_checks(store: dict, k: str, b) -> dict:
    """{달: 작성했는지}. 처음은 대장에서 그 달에 공문이 나갔는지(자동), 사용자가 누른 달은 그 값."""
    out = {m: (m in b.months) for m in range(1, 13)}
    e = store.get(k)
    over = (e.get("months", {}) if isinstance(e, dict) else {}).get(b.id, {})
    for m, v in over.items():
        try:
            out[int(m)] = bool(v)
        except ValueError:
            pass
    return out


def set_month(store: dict, k: str, bid: str, month: int, on: bool) -> None:
    e = entry(store, k)
    e.setdefault("months", {}).setdefault(bid, {})[str(int(month))] = bool(on)


def bundle_done(store: dict, k: str, b, today=None) -> bool:
    """묶음 완료: [완료]를 체크했거나, 월별 공문이면 작성했어야 하는 달을 모두 작성했을 때."""
    done = done_of(store, k)
    if b.id in done or "*" in done:
        return True
    if b.cycle == "월별":
        due = due_months(b, today)
        checks = month_checks(store, k, b)
        return bool(due) and all(checks[m] for m in due)
    return False


def item_done(store: dict, it) -> bool:
    """항목 완료: 항목 체크를 했거나, 묶음이 있고 묶음이 모두 완료일 때."""
    done = done_of(store, key(it))
    if "*" in done:
        return True
    bs = bundles(related_docs(it.basis))
    return bool(bs) and all(bundle_done(store, key(it), b) for b in bs)


# ---------------- 관련 공문 → KODAS 서식(공문 작성하기) ----------------
# 서식이 없는 관련 공문은 홈넷 대장에서 그 문서번호를 열어 [PC저장]으로 PDF를 받고,
# 그 PDF를 [나의 공문 업로드](pdf_import)에 넣어 서식을 만든다 → 그 공문 줄의 [공문 작성하기]가 켜진다.
# 받은 PDF는 개인정보 원칙대로 윈도 임시 폴더에 잠깐 두고 서식을 만든 뒤 바로 지운다.
def tpl_of(store: dict, k: str, doc_no: str) -> str:
    """그 공문으로 만든(또는 고른) 서식 파일 이름. 없으면 ''."""
    e = store.get(k)
    return (e.get("tpl", {}) if isinstance(e, dict) else {}).get(str(doc_no), "")


def set_tpl(store: dict, k: str, doc_no: str, file_name: str) -> None:
    e = entry(store, k)
    e.setdefault("tpl", {})[str(doc_no)] = file_name


def template_for(store: dict, templates: list, k: str, d) -> object:
    """공문 줄의 [공문 작성하기]에 쓸 서식: 대장 공문으로 만든 서식 → 제목이 맞는 KODAS 서식 → 없음."""
    name = tpl_of(store, k, d.no)
    if name:
        t = next((t for t in templates if t.file_name == name), None)
        if t is not None:
            return t
    return best_template(templates, d.title) if templates else None


def cycle_of(it, doc_no: str) -> str:
    """그 공문이 든 묶음의 주기(월별·분기·반기·연간). 모르면 '연간'."""
    if it is None:
        return "연간"
    for b in bundles(related_docs(it.basis)):
        if any(d.no == str(doc_no) for d in b.docs):
            return b.cycle
    return "연간"


def docs_without_template(store: dict, templates: list, items: list) -> list:
    """[(항목, Doc)] — [공문 작성하기]에 쓸 서식이 아직 없는 관련 공문."""
    return [(it, d) for it in items for d in related_docs(it.basis)
            if template_for(store, templates, key(it), d) is None]


def _pc_save_pdf(driver, handle: str, path: str, log=print) -> bool:
    """대장 문서 창의 [PC저장](nbutton_BtnSaveToLocal) → PDF로 받은 원본 공문 PDF를 path로. 안 되면 False.
    PC저장 단추는 doLocalSaveBt() → 형식 메뉴(SaveControl)를 띄우고, 메뉴의 PDF는
    g_dochandler.m_nfBaseDocHandler.DocSaveToLocalPC('pdf')를 부른다(2026-11-26 홈넷 화면에서 확인) — 그것을 바로 부른다."""
    import glob
    import tempfile
    import time
    import pii_guard
    tmp = tempfile.mkdtemp(prefix="pcsave_", dir=pii_guard.temp_dir())
    try:
        driver.execute_cdp_cmd("Browser.setDownloadBehavior", {"behavior": "allow", "downloadPath": tmp})
        driver.switch_to.window(handle)
        before = set(driver.window_handles)
        ok = driver.execute_script(
            "if(!document.getElementById('nbutton_BtnSaveToLocal-button')||!window.g_dochandler) return false;"
            "window.__kodasPc=null;"
            "setTimeout(function(){try{window.__kodasPc=g_dochandler.m_nfBaseDocHandler.DocSaveToLocalPC('pdf');}"
            "catch(e){window.__kodasPc='ERR '+e;}},10); return true;")
        if not ok:
            return False
        files, end = [], time.time() + 40
        while time.time() < end:
            time.sleep(1)
            try:                                          # 저장 중 안내 창이 뜨면 닫는다
                driver.switch_to.alert.accept()
            except Exception:
                pass
            files = glob.glob(os.path.join(tmp, "*.pdf"))
            if files and not glob.glob(os.path.join(tmp, "*.crdownload")):
                time.sleep(0.5)
                break
        for wh in set(driver.window_handles) - before:       # PDF 저장이 연 작은 창은 닫는다
            try:
                driver.switch_to.window(wh)
                driver.close()
            except Exception:
                pass
        driver.switch_to.window(handle)
        if not files:
            return False
        os.replace(files[0], path)
        log("     PC저장 → PDF")
        return True
    except Exception:
        return False
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)


def save_doc_pdf(driver, doc, path: str, homnet_pw: str, log=print) -> str:
    """대장에서 doc(등록번호)를 열어 PDF로 path에 둔다. 잘 되면 '', 아니면 까닭.
    [PC저장] PDF가 안 되면 같은 문서 본문을 글자가 살아 있는 PDF로 찍는다(이름·동호수·연락처는 000)."""
    import collector as co
    import evidence_fetch as ef
    kw, kind = str(doc.seq), "docnum"
    idx = ef._row_index(driver, doc, kw, kind)
    if idx is None:
        kind = "title"
        kw = re.sub(r"[\[\]()'\"%]", " ", doc.title).strip()[:40]
        idx = ef._row_index(driver, doc, kw)
    if idx is None:
        return "대장에서 등록번호로도 찾지 못함"
    known = frozenset(driver.window_handles)
    handle = co.open_first_doc(driver, kw, lambda _m: None, year=doc.date.year, password=homnet_pw,
                               start_row=idx, search_type=kind)
    try:
        driver.switch_to.window(handle)
        status, d = co.wait_new_doc(driver, "", log, password=homnet_pw, known=known)
        if status in ("encrypted", "same") or d is None:
            co.dismiss_password(driver)
            return "문서를 열지 못함(암호 문서)" if status == "encrypted" else "문서를 읽지 못함"
        if d.get("viewer") and d["viewer"] != handle:
            co._close_window(driver, handle)
            handle = d["viewer"]
            driver.switch_to.window(handle)
        if status == "view":
            return "본문 없는 '조회' 화면(접수 문서)"
        if d.get("unlocked"):
            d = co._mask_secure_doc(d)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if _pc_save_pdf(driver, handle, path, log):
            return ""
        html, _found = co.masked_pdf_html(d.get("html", ""), d.get("text", ""), doc.title)
        co.html_to_pdf(driver, html, path)
        log("     (PC저장 PDF 단추를 찾지 못해 문서 본문을 PDF로 찍음)")
        return ""
    finally:
        co._close_window(driver, handle)


def fetch_for_templates(driver, todo: list, year: int, cache_dir: str, homnet_pw: str = "", office: str = "",
                        log=print, stop=None, produced_only: bool = True) -> dict:
    """[(항목, Doc)]를 대장에서 PDF로 받는다(윈도 임시 폴더 KODAS_임시). 서식 만들기는 화면 쪽에서.
    돌려주는 값: {"got": [(항목 열쇠, 문서번호, 제목, PDF 경로)], "not_found": [..], "failed": [..]}"""
    import evidence_fetch as ef
    import pii_guard
    import quality_draft as qd
    res = {"got": [], "not_found": [], "failed": []}
    plan, seen = [], set()
    for it, d in todo:
        refs = qd.parse_refs(d.raw, default_year=year)
        if refs:
            plan.append((it, d, refs[0]))
        else:
            res["not_found"].append(d.line)
    years = {r.date.year for _it, _d, r in plan}
    if not years:
        return res
    log(f"대장 목록을 읽습니다({', '.join(map(str, sorted(years)))}년)…")
    ledgers, _missing = qd.load_ledgers(driver, years, cache_dir, log, stop, office)
    out_dir = os.path.join(pii_guard.temp_dir(), "대장공문")
    for it, d, ref in plan:
        if stop is not None and stop.is_set():
            break
        doc = ef.find_doc(ledgers, ref)
        if doc is None:
            res["not_found"].append(d.line)
            log(f"   ✗ 대장에서 못 찾음: {d.line}")
            continue
        if produced_only and doc.kind == "접수":          # 우리가 만든(생산) 공문만 — 받은(접수) 문서는 넣지 않는다
            res.setdefault("received", []).append(d.line)
            log(f"   - 접수 문서라 넣지 않음: {d.line}")
            continue
        path = os.path.join(out_dir, f"{d.no}. {ef._safe(d.title)}.pdf")
        if doc.number in seen and os.path.isfile(path):        # 같은 공문이 여러 항목에 — 한 번만 받는다
            res["got"].append((key(it), d.no, d.title, path))
            continue
        seen.add(doc.number)
        log(f"   ↓ {d.line}")
        try:
            note = save_doc_pdf(driver, doc, path, homnet_pw, log)
        except Exception as ex:
            note = f"{type(ex).__name__}: {ex}"[:120]
            try:
                import homnet
                driver.switch_to.window(homnet.main_window(driver))
                driver.switch_to.default_content()
            except Exception:
                pass
        if not note and os.path.isfile(path):
            res["got"].append((key(it), d.no, d.title, path))
        else:
            res["failed"].append(f"{d.line} ({note or '저장 안 됨'})")
    return res


# ---------------- 일정 연동 밑바탕 ----------------
QUARTER_MONTHS = {"1": (1, 2, 3), "2": (4, 5, 6), "3": (7, 8, 9), "4": (10, 11, 12)}
HALF_MONTHS = {"상": tuple(range(1, 7)), "하": tuple(range(7, 13))}


def schedule_tasks(parts: list, store: dict) -> list[dict]:
    """평가 관련 공문 묶음을 '해야 할 일'로: 나중에 업무 일정표(분기별·반기별 할 일)와 잇는 데 쓴다.
    [{key, part, no, seq, item, bundle, name, cycle, period, months, window, done}]
    - cycle: 월별/분기/반기/연간, period: ('1',)·('상',) 등, months: 지난번 공문이 나간 달
    - window: 그 일을 해야 하는 달 범위(분기·반기면 그 기간, 월별이면 1~12, 연간이면 공문이 나간 달)"""
    out = []
    for p in parts:
        for a in p.areas:
            for ind in a.indicators:
                for it in ind.items:
                    k = key(it)
                    for b in bundles(related_docs(it.basis)):
                        if b.cycle == "월별":
                            window = tuple(range(1, 13))
                        elif b.period and b.period[0] in QUARTER_MONTHS:
                            window = QUARTER_MONTHS[b.period[0]]
                        elif b.period and b.period[0] in HALF_MONTHS:
                            window = HALF_MONTHS[b.period[0]]
                        else:
                            window = tuple(b.months)
                        out.append({"key": k, "part": it.part, "no": it.no, "seq": it.seq, "item": it.text,
                                    "bundle": b.id, "name": b.name, "cycle": b.cycle, "period": b.period,
                                    "months": b.months, "window": window,
                                    "done": bundle_done(store, k, b),
                                    "month_checks": month_checks(store, k, b) if b.cycle == "월별" else {}})
    return out


def score_text(it) -> str:
    if it.max_score is None:
        return "감점"
    return f"배점 {_fmt(it.max_score)}점" + (f" · 평가 {_fmt(it.score)}점" if it.score is not None else "")


# ---------------- 항목별 기록: 넣은 공문(경로만) · 평가자료 목록 ----------------
# {열쇠: {"files": [공문 파일 경로], "materials": [{"name": 평가자료, "tpl": 서식 파일 이름}]}}
def key(it) -> str:
    return f"{it.part}|{it.no}|{it.seq}"


def entry(store: dict, k: str) -> dict:
    """그 항목의 기록(없으면 만들어 넣는다). 예전 모양(파일 목록만)도 바꿔 준다."""
    e = store.get(k)
    if isinstance(e, list):
        e = {"files": e}
    if not isinstance(e, dict):
        e = {}
    e.setdefault("files", [])
    e.setdefault("materials", [])
    store[k] = e
    return e


def files_of(store: dict, k: str) -> list:
    e = store.get(k)
    return list(e) if isinstance(e, list) else list((e or {}).get("files", []))


def materials_of(store: dict, k: str) -> list:
    e = store.get(k)
    return list((e or {}).get("materials", [])) if isinstance(e, dict) else []


def item_label(it) -> str:
    """'유지관리 1-1 ① 입·퇴거시 세대 내 …' (공문 넣기에서 고르는 줄)."""
    mark = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮"
    m = mark[it.seq - 1] if 0 < it.seq <= len(mark) else str(it.seq)
    text = it.text if len(it.text) <= 40 else it.text[:39] + "…"
    return f"{it.part} {it.no} {m} {text}"


# 평가자료 → 그 자료로 점수를 얻기 위한 공문 서식 찾기
_NOISE = re.compile(r"관련|공문|증빙|자료|서류|준비|별첨|문서|캡[쳐처]본?|사진|등$|\(.*?\)")


def match_templates(templates: list, material: str, limit: int = 5, least: float = 3.0) -> list:
    """평가자료 이름과 닮은 서식 [(점수, 서식)] 높은 차례(점수 least 이상)."""
    import similar
    q = re.sub(r"\s+", " ", _NOISE.sub(" ", material or "")).strip() or (material or "")
    found = similar.search(list(enumerate(templates)), q)
    return [(r[2], r[1]) for r in found if r[2] >= least][:limit]


def best_template(templates: list, material: str):
    """평가자료를 넣을 때 자동으로 둘 서식: 서식 이름·제목에 자료 낱말이 맞을 때만(본문만 닮으면 두지 않음)."""
    import similar
    q = re.sub(r"\s+", " ", _NOISE.sub(" ", material or "")).strip() or (material or "")
    found = similar.search(list(enumerate(templates)), q, 1)
    if not (found and found[0][3] == "제목" and found[0][2] >= 5):
        return None
    t = found[0][1]
    name = (t.label + t.title).replace(" ", "")
    # '실시·결과·보고' 같은 흔한 말만 맞은 것은 아니어야 한다(예: 재난대응훈련 ↛ 입주민 간담회 실시 및 결과)
    # 그리고 첫 알맹이 말(무엇에 관한 공문인지)이 서식 이름에 있어야 한다
    # (예: '전기안전관리자 선해임 변경 신고' ↛ '임대차 … 변경신고' — '변경신고'만 같다)
    words = [w for w in similar.tokens(re.sub(r"\d{2,4}\s*년|\d{1,2}\s*월", " ", q))
             if w not in _COMMON and len(w) >= 2 and not w.isdigit()]
    return t if words and words[0] in name else None


_COMMON = {"실시", "결과", "제출", "보고", "안내", "관리", "및", "등", "여부", "계획", "수립", "현황", "내역", "입주민", "세대"}


SHEET = "품질평가 평가표.xlsx"     # 기본 평가표(assets/품질평가에 함께 넣음, 2026-12-03 사용자 요청)


def default_sheet(folder: str, bundled: str) -> str:
    """기본 평가표: 기록 폴더에 없으면 함께 넣은 파일을 복사해 둔다(초기화해도 메뉴가 그대로 나오게)."""
    dst = os.path.join(folder, SHEET)
    src = os.path.join(bundled, SHEET)
    if not os.path.isfile(dst) and os.path.isfile(src):
        try:
            import shutil
            shutil.copyfile(src, dst)
        except OSError:
            return src
    return dst if os.path.isfile(dst) else ""


def load_store(folder: str, bundled: str = "") -> dict:
    """체크 기록(번호별 맞춘 서식·완료 등). 기록 폴더에 없으면(처음·초기화 뒤) 함께 넣은 기본값."""
    path = os.path.join(folder, STORE)
    if not os.path.isfile(path) and bundled and os.path.isfile(os.path.join(bundled, STORE)):
        path = os.path.join(bundled, STORE)
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _empty(v) -> bool:
    if isinstance(v, dict):
        return not (v.get("files") or v.get("materials") or v.get("done") or v.get("tpl") or v.get("months"))
    return not v


def save_store(folder: str, data: dict) -> None:
    os.makedirs(folder, exist_ok=True)
    tmp = os.path.join(folder, STORE + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({k: v for k, v in data.items() if not _empty(v)}, f, ensure_ascii=False, indent=1)
    safe_io.replace(tmp, os.path.join(folder, STORE))
