"""홈넷 웹기안기(전자결재 → 문서작성 → 표준기안문) 자동 작성 — 상신은 하지 않는다.

LeavePromotion homnet_draft.py에서 실제 DOM으로 검증한 구조와 처리 방법을 그대로 쓴다.
- 홈넷 `gwLinkageGwMenus.jstl?target=draft` → iframe #linkageIframe(gw SSO 브리지)
  → iframe #contentview(양식함). 서식 '표준기안문'을 누르면 새 창 '기안신규'
  (formfolder_dochandler.jsp)가 열리고, 결재정보 창(nsancdocinfodlg.jsp)이 자동으로 뜬다.
- 결재정보 창: 제목 #editTitle, 공개여부 ComboPublicType, 비공개 호 #OpeLevel1~8,
  열람등급 ComboSecurity, 결재선 설정(btnSelSancline_onclick), 편철 설정(btnSelCabinet_onclick),
  확인 #nbutton_BtnSubmit-button.
- 결재선 창(nsanclinedlg)의 수신자 탭: 콤보 RecvCombo 항목 ID '3'이 수기입력,
  #deptNameEdit에 쓰고 inputHandRecvHandler()로 추가.
- 기안신규 창 본문은 웹한글 기안기(iframe#WordController_* 안의 window.HwpCtrl).
  #nbutton_BtnSancSend-button(결재올림)은 절대 누르지 않는다.
"""
from __future__ import annotations

import json
import re
import os
import time
from dataclasses import dataclass, field

DRAFT_URL = "https://homnet.kohom.or.kr/linkage/direct/gwLinkageGwMenus.jstl?target=draft"
FORM_NAME = "표준기안문"

PUBLIC_TYPES = ["공개", "비공개", "부분공개"]          # ComboPublicType 인덱스 1/2/3
SECURITY_GRADES = {"1등급[결재선+문서담당자열람]": "1", "2등급[부서열람]": "2",
                   "3등급[전체열람]": "3"}


class DraftError(Exception):
    """사용자에게 보여줄 수 있는 작성 실패."""


@dataclass
class DocInfo:
    """결재정보 창에 넣을 값."""
    title: str
    public_type: str = "비공개"           # 공개 / 비공개 / 부분공개
    closed_grades: list = field(default_factory=lambda: [6])   # 비공개 호(1~8)
    public_desc: str = ""                 # 부분공개 시 공개제한부분
    security: str = "1"                   # 열람등급 ID (1/2/3)
    binder: str = ""                      # 편철(기록물철명). 비우면 기본값 그대로


# ---------------- 공통 ----------------

def _wait(driver, cond, timeout=20, msg="화면 대기 시간 초과"):
    from selenium.common.exceptions import TimeoutException
    from selenium.webdriver.support.ui import WebDriverWait
    try:
        return WebDriverWait(driver, timeout, poll_frequency=0.3).until(cond)
    except TimeoutException:
        raise DraftError(msg) from None


def _switch_new_window(driver, before: set, title_part: str = "", timeout=20,
                       url_part: str = "") -> str:
    """새로 뜬 창(제목에 title_part 또는 주소에 url_part 포함)으로 전환하고 핸들을 돌려준다."""
    def found(d):
        for h in set(d.window_handles) - before:
            d.switch_to.window(h)
            title, url = d.title or "", d.current_url or ""
            if ((not title_part and not url_part)
                    or (title_part and title_part in title)
                    or (url_part and url_part in url)):
                return h
        return False
    return _wait(driver, found, timeout, f"'{title_part or '새'}' 창이 열리지 않았습니다.")


def _click(driver, css: str, timeout=15):
    from selenium.webdriver.common.by import By
    el = _wait(driver, lambda d: d.find_element(By.CSS_SELECTOR, css), timeout,
               f"버튼을 찾지 못했습니다: {css}")
    driver.execute_script("arguments[0].click();", el)
    return el


def _accept_alert(driver, refuse: tuple | None = None) -> str:
    """떠 있는 알림창을 [확인]한다. 글에 refuse(기본: ATTACH_REFUSE)의 말이 있으면 [취소]한다."""
    refuse = ATTACH_REFUSE if refuse is None else refuse
    try:
        a = driver.switch_to.alert
        t = a.text
        if any(w in re.sub(r"\s", "", t) for w in refuse):
            a.dismiss()
            return t.strip() + " → [취소]"
        a.accept()
        return t
    except Exception:
        return ""


# 첨부를 올릴 때 '모든안에 적용하시겠습니까?'가 뜨면 적용하지 않는다(안마다 따로 붙인다, 사용자 요청 2026-12-02)
ATTACH_REFUSE = ("모든안에적용",)


def _find_window(driver, url_part: str) -> str | None:
    for h in driver.window_handles:
        driver.switch_to.window(h)
        if url_part in (driver.current_url or ""):
            return h
    return None


# ---------------- 1. 표준기안문 열기 ----------------

def open_form(driver, log) -> str:
    """전자결재 → 문서작성(양식함)에서 '표준기안문'을 열어 기안신규 창 핸들을 돌려준다."""
    from selenium.common.exceptions import TimeoutException
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.webdriver.support.ui import WebDriverWait

    driver.switch_to.window(driver.window_handles[0])
    driver.switch_to.default_content()
    log("전자결재 → 문서작성(양식함)으로 이동합니다...")
    driver.get(DRAFT_URL)
    _wait(driver, EC.frame_to_be_available_and_switch_to_it((By.ID, "linkageIframe")), 30,
          "전자결재 화면(linkageIframe)이 열리지 않았습니다.")
    _wait(driver, EC.frame_to_be_available_and_switch_to_it((By.ID, "contentview")), 30,
          "양식함 화면(contentview)이 열리지 않았습니다.")

    xpath = (f"//td[contains(@class,'yui-dt-col-formName')]"
             f"//div[normalize-space(text())='{FORM_NAME}']")
    # 목록은 화면이 뜬 뒤 비동기로 채워진다. 먼저 충분히 기다리고, 그래도 없을 때만 검색.
    try:
        WebDriverWait(driver, 15, 0.3).until(lambda d: d.find_elements(By.XPATH, xpath))
    except TimeoutException:
        log(f"  목록에 '{FORM_NAME}'이 없어 서식명칭으로 검색합니다.")
        driver.execute_script(
            "document.getElementById('searchtitle').value = arguments[0]; ListNav_click();",
            FORM_NAME)
        _wait(driver, lambda d: d.find_elements(By.XPATH, xpath), 20,
              f"양식함에서 '{FORM_NAME}'을 찾지 못했습니다.")
    time.sleep(1)   # 목록 렌더링(이벤트 연결) 마무리 대기

    # 1) 양식함이 [열기]에 쓰는 함수(DoOpen)를 직접 부른다 — 마우스 클릭보다 확실하다.
    before = set(driver.window_handles)
    idx = driver.execute_script(_JS_OPEN_FORM, FORM_NAME)
    if idx is not None and idx >= 0:
        try:
            handle = _switch_new_window(driver, before, timeout=20, url_part="formfolder_dochandler")
            log(f"✅ '{FORM_NAME}' 기안 창이 열렸습니다.")
            return handle
        except DraftError:
            driver.switch_to.window(driver.window_handles[0])
            driver.switch_to.default_content()
            driver.switch_to.frame("linkageIframe")
            driver.switch_to.frame("contentview")
            log(f"  '{FORM_NAME}' 열기 재시도 (DoOpen 실패)")

    # 2) 안 되면 실제 마우스로 누른다.
    before = set(driver.window_handles)
    for how in ("click", "dblclick", "open", "click", "dblclick"):
        _click_form(driver, xpath, how)
        try:
            handle = _switch_new_window(driver, before, timeout=15,
                                        url_part="formfolder_dochandler")
            log(f"✅ '{FORM_NAME}' 기안 창이 열렸습니다.")
            return handle
        except DraftError:
            driver.switch_to.window(driver.window_handles[0])
            driver.switch_to.default_content()
            driver.switch_to.frame("linkageIframe")
            driver.switch_to.frame("contentview")
            log(f"  '{FORM_NAME}' 열기 재시도 ({how} 실패)")
    raise DraftError(f"'{FORM_NAME}'을 눌렀지만 기안 창이 열리지 않았습니다. "
                     "팝업 차단 여부를 확인하세요.")


_JS_OPEN_FORM = r"""
var name = arguments[0], cells = document.querySelectorAll('td.yui-dt-col-formName');
if (!window.DocumentList || typeof DoOpen !== 'function') return -2;
for (var i = 0; i < cells.length; i++) {
  if ((cells[i].innerText || '').trim() === name) {
    DocumentList.SetSelectedIndex(i);
    if (DocumentList.GetSelectedIndex() !== i) return -3;
    DoOpen();
    return i;
  }
}
return -1;
"""


def _click_form(driver, xpath: str, how: str) -> None:
    """양식 칸을 실제 마우스로 누른다. how: click / dblclick / open(선택 후 [열기])."""
    from selenium.webdriver.common.action_chains import ActionChains
    from selenium.webdriver.common.by import By
    cell = driver.find_element(By.XPATH, xpath)       # 매번 새로 찾는다(목록 갱신 대비)
    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", cell)
    actions = ActionChains(driver).move_to_element(cell)
    if how == "dblclick":
        actions.double_click(cell).perform()
    else:
        actions.click(cell).perform()
    if how == "open":
        time.sleep(0.3)
        ActionChains(driver).click(
            driver.find_element(By.ID, "nbutton_BtnOpen-button")).perform()


# ---------------- 2. 결재정보 ----------------

DOCINFO_URL = "nsancdocinfodlg"
SANCLINE_URL = "nsanclinedlg"
BINDER_URL = "spo_select_arrange_binder"
SEL_SANCLINE_BTN = "input[onclick^='btnSelSancline_onclick']"   # #imgSelSancLine
SEL_BINDER_BTN = "input[onclick^='btnSelCabinet_onclick']"      # #imgSelCabinet

_JS_DOCINFO = """
var a = arguments[0];
var t = document.getElementById('editTitle'); t.value = a.title;
ComboPublicType.SetCurSel(a.publicIdx); ComboPublicType_changed();
for (var i = 1; i <= 8; i++) {
  var c = document.getElementById('OpeLevel' + i);
  if (c && !c.disabled) c.checked = a.grades.indexOf(i) >= 0;
}
var d = document.getElementById('editPublicDesc');
if (d && !d.readOnly) d.value = a.desc;
var s = ComboSecurity.FindItemByID(a.security);
if (s >= 0) { ComboSecurity.SetCurSel(s); ComboSecurity_changed(); }
return [ComboPublicType.GetCurSelItemText(), ComboSecurity.GetCurSelItemText(),
        (document.getElementById('editCabinetName') || {}).value || ''];
"""


def find_or_open_docinfo(driver, draft_handle: str, log, wait_auto: float = 10) -> str:
    """서식을 열면 결재정보 창이 자동으로 뜬다. 그 창을 찾고, 없으면 [결재정보]로 연다."""
    end = time.time() + wait_auto
    while time.time() < end:
        h = _find_window(driver, DOCINFO_URL)
        if h:
            log("결재정보 창이 열렸습니다.")
            return h
        time.sleep(0.5)
    driver.switch_to.window(draft_handle)
    driver.switch_to.default_content()
    before = set(driver.window_handles)
    _click(driver, "#nbutton_BtnInfo-button")
    return _switch_new_window(driver, before, "결재정보", 20, url_part=DOCINFO_URL)


# 안이 둘 이상이면 결재정보 창 맨 위에 '안번호 | 제목' 목록이 생기고 1안 줄이 선택돼 있다.
# 제목·수신자는 선택된 안에 들어가므로 먼저 그 안의 줄을 누른다.
_JS_SUBCASE_ROW = r"""
var want = arguments[0] + '안', rows = document.querySelectorAll('tr');
for (var i = 0; i < rows.length; i++) {
  var c = rows[i].cells;
  if (c && c.length >= 2 && (c[0].innerText || '').replace(/\s+/g, '') === want) {
    return [rows[i], (c[1].innerText || '').trim(), /selected/.test(rows[i].className)];
  }
}
return null;
"""


def select_docinfo_subcase(driver, subcase: int, log) -> None:
    """결재정보 창의 안번호 목록에서 subcase(0이면 1안) 줄을 선택한다."""
    from selenium.webdriver.common.action_chains import ActionChains
    found = driver.execute_script(_JS_SUBCASE_ROW, subcase + 1)
    if not found:
        raise DraftError(f"결재정보 창에서 {subcase + 1}안 줄을 찾지 못했습니다.")
    row = found[0]
    if not found[2]:
        cell = row.find_elements("css selector", "td")[1]
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", cell)
        ActionChains(driver).move_to_element(cell).click(cell).perform()
        _wait(driver, lambda d: (d.execute_script(_JS_SUBCASE_ROW, subcase + 1) or [0, 0, False])[2], 10,
              f"결재정보 창에서 {subcase + 1}안을 선택하지 못했습니다.")
        time.sleep(0.5)
    log(f"  결재정보: {subcase + 1}안 선택")


def fill_docinfo(driver, handle: str, info: DocInfo, log, subcase: int = 0) -> None:
    """결재정보 창에 제목·공개여부·비공개 호·열람등급을 채운다. subcase: 채울 안(0이면 1안)."""
    from selenium.webdriver.common.by import By
    driver.switch_to.window(handle)
    _wait(driver, lambda d: d.find_element(By.ID, "editTitle"), 20, "결재정보 창을 읽지 못했습니다.")
    _wait(driver, lambda d: d.execute_script(
        "return !!window.ComboPublicType && !!window.ComboSecurity"),
        20, "결재정보 창이 준비되지 않았습니다.")
    if subcase:
        select_docinfo_subcase(driver, subcase, log)
    idx = PUBLIC_TYPES.index(info.public_type) + 1
    grades = info.closed_grades if info.public_type != "공개" else []
    pub, sec, binder = driver.execute_script(_JS_DOCINFO, {
        "title": info.title, "publicIdx": idx, "grades": grades,
        "desc": info.public_desc, "security": info.security})
    log(f"✅ 결재정보: 제목 「{info.title}」 · 공개여부({pub}"
        + (f" {','.join(f'{g}호' for g in grades)}" if grades else "") + f") · 열람등급({sec})")
    if binder:
        log(f"  현재 편철: {binder}")


_JS_RECV_ROWS = r"""
var out = [], rows = document.querySelectorAll('#recvList .yui-dt-data tr');
for (var i = 0; i < rows.length; i++) { out.push((rows[i].innerText || '').replace(/\s+/g, ' ').trim()); }
return out;
"""


def hand_receiver_text(receiver: str) -> str:
    """수기입력 칸은 쉼표를 받지 않으므로 가운뎃점으로 바꾼다."""
    return " ".join(receiver.replace(",", "·").split())


def _save_probe(driver, name: str) -> None:
    """(예전) 자동화가 막힌 화면을 진단용으로 logs에 남겼다.
    홈넷 화면에는 수신자 이름·동호수가 있어 개인정보가 파일로 남으므로 이제는 남기지 않는다."""
    return None


def upload_receivers(driver, sancline: str, path: str, log) -> None:
    """수신자 탭 '수기입력'의 [업로드]와 같은 일을 한다.

    [업로드](uploadExcel)는 수기입력일 때 숨은 파일 칸 #attachFileObj를 누르고, 파일을 고르면
    form1이 서버로 올라간 뒤 SendFileSuccess → 엑셀 sheet1 첫 열을 ';'로 이어 수기입력에 추가한다.
    파일 칸에 경로를 직접 넣으므로 윈도 파일 창은 뜨지 않는다.
    """
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        raise DraftError(f"수신자 엑셀 파일이 없습니다: {path}")
    # 원본 대신 명단만 담은 새 엑셀을 올린다(문서보안으로 서버가 원본을 못 읽는 경우 대비)
    original = os.path.basename(path)
    import pii_guard
    import roster
    try:
        # 명단 사본은 KODAS 데이터가 아니라 윈도 임시 폴더에 잠깐 만들고, 올린 뒤 바로 지운다
        path = roster.clean_upload_copy(path, pii_guard.temp_dir())
    except pii_guard.PrivacyStop as ex:
        raise DraftError(str(ex)) from None
    except Exception as ex:
        raise DraftError(f"수신자 엑셀을 읽지 못했습니다: {ex}") from None
    try:
        _upload_receivers(driver, sancline, path, original, log)
    finally:
        pii_guard.remove(path)


def _upload_receivers(driver, sancline: str, path: str, original: str, log) -> None:
    from selenium.webdriver.common.by import By
    driver.switch_to.window(sancline)
    driver.switch_to.default_content()
    # 수신자는 엑셀에 있는 사람만 — 이 안에 이미 들어 있던 수신자는 먼저 지운다([일괄삭제]).
    if driver.execute_script("return recvList.GetListCount();") > 0:
        driver.execute_script("BtnRecvRemoveAll_onclick();")
        end = time.time() + 10
        while time.time() < end and driver.execute_script("return recvList.GetListCount();") > 0:
            _accept_alert(driver)
            time.sleep(0.3)
        left = driver.execute_script("return recvList.GetListCount();")
        if left:
            raise DraftError(f"기존 수신자 {left}명을 지우지 못했습니다.")
        log("  기존 수신자를 지웠습니다(엑셀 명단만 넣음).")
    n0 = driver.execute_script("return recvList.GetListCount();")
    boxes = driver.find_elements(By.ID, "attachFileObj")
    if not boxes:
        _save_probe(driver, "recv_upload_probe.html")
        raise DraftError("수기입력 [업로드]의 파일 칸(attachFileObj)을 찾지 못했습니다.")
    boxes[0].send_keys(path)
    log(f"  수신자 엑셀 올림: {original} (명단만 새 파일로 옮겨 올림)")

    end = time.time() + 30
    n1 = n0
    while time.time() < end:
        msg = _accept_alert(driver)
        if msg:
            log(f"  업로드 메시지: {msg}")
        n1 = driver.execute_script("return recvList.GetListCount();")
        if n1 > n0:
            break
        time.sleep(0.5)
    if n1 <= n0:
        _save_probe(driver, "recv_upload_probe.html")
        raise DraftError("엑셀을 넣었지만 수신자 목록이 늘지 않았습니다. "
                         "홈넷 [샘플 다운로드] 양식에 맞는 파일인지 확인하세요.")
    # 명단이 다 들어올 때까지(수가 2초 동안 그대로일 때까지) 기다린다
    stable_since, end = time.time(), time.time() + 30
    while time.time() < end and time.time() - stable_since < 2:
        time.sleep(0.3)
        _accept_alert(driver)
        n = driver.execute_script("return recvList.GetListCount();")
        if n != n1:
            n1, stable_since = n, time.time()
    log(f"✅ 수신자(엑셀 업로드): {n1 - n0}명")


# 안이 둘 이상이면 결재선 창 수신자 목록 위에 안 선택 콤보(ComboSubcase)가 생긴다.
# 고르지 않으면 수신자가 1안에 들어가 "내부결재 문서는 1안에만 작성가능" 오류가 난다.
_JS_SUBCASE = r"""
var i = arguments[0];
if (!window.ComboSubcase) return [-1, -1, 'no combo'];
ComboSubcase.SetCurSel(i);
var fn = ['ComboSubcase_changed', 'ComboSubcase_onchange', 'OnChangeSubcase', 'ChangeSubCase']
  .filter(function (n) { return typeof window[n] === 'function'; })[0];
if (fn) window[fn]();
return [i, typeof m_nCurSubCase === 'undefined' ? -1 : Number(m_nCurSubCase), fn || 'no handler'];
"""


EXTERNAL_REGION = "전남광주통합특별시"     # 외부유통문서 트리에서 펼칠 상위 기관

_JS_TREE_FIND = r"""
var want = arguments[0], found = [];
function walk(n) {
  for (var i = 0; i < n.children.length; i++) {
    var c = n.children[i];
    if ((c.label || '').replace(/\s+/g, '') === want) found.push(c.id);
    walk(c);
  }
}
walk(ldapTree.tree.getRoot());
return found;
"""

# 펼쳐서 읽어 온 바로 아래 기관들: [노드 ID, 이름, 맞춰 볼 이름들]
_JS_TREE_CHILDREN = r"""
var n = ldapTree.GetTreeNodeByID(arguments[0]), out = [];
if (!n.expanded && !n.isLoading) n.expand();
for (var i = 0; i < n.children.length; i++) {
  var c = n.children[i], name = '';
  try { name = ldapTree.GetQueryUserData(c.id, './name') || ''; } catch (e) {}
  out.push([c.id, c.label, [c.label, name]]);
}
return out;
"""


def _squeeze(s: str) -> str:
    return "".join(s.split())


def external_target(wanted: str) -> str:
    """입력한 기관명에서 트리에서 찾을 이름만 남긴다: '전남광주통합특별시남구' → '남구'."""
    key = _squeeze(wanted)
    return key.removeprefix(EXTERNAL_REGION) or key


def pick_external_row(wanted: str, rows: list) -> list:
    """목록에서 입력한 이름과 띄어쓰기만 빼고 똑같은 기관 한 곳을 고른다.
    공문이 다른 기관으로 가면 안 되므로 없거나 여럿이면 고르지 않고 후보를 알린다."""
    key = _squeeze(wanted)
    same = [r for r in rows if any(_squeeze(x) == key for x in r[2] if x)]
    if len(same) == 1:
        return same[0]
    if not rows:
        raise DraftError(f"외부유통문서에서 '{wanted}'을(를) 찾지 못했습니다.")
    if same:
        names = ", ".join(r[1] for r in same[:8])
        raise DraftError(f"외부유통문서에 '{wanted}'이(가) {len(same)}곳 있어 고르지 못했습니다. 후보: {names}")
    similar = [r for r in rows if any(key in _squeeze(x) for x in r[2] if x)] or rows
    names = ", ".join(r[1] for r in similar[:8])
    raise DraftError(f"외부유통문서에 '{wanted}'과(와) 이름이 똑같은 기관이 없습니다. 비슷한 기관: {names}")


def add_external_receiver(driver, wanted: str, log) -> None:
    """수신자 탭 '외부유통문서' 트리에서 상위 기관을 펼쳐 그 아래 기관을 수신자로 추가한다."""
    target = external_target(wanted)
    regions, end = [], time.time() + 20      # 트리를 읽어 올 때까지 기다린다
    while time.time() < end and not regions:
        time.sleep(0.3)
        _accept_alert(driver)
        regions = driver.execute_script(_JS_TREE_FIND, EXTERNAL_REGION) or []
    if len(regions) != 1:
        _save_probe(driver, "recv_external_probe.html")
        raise DraftError(f"외부유통문서 트리에서 '{EXTERNAL_REGION}'을(를) "
                         f"{'찾지 못했습니다' if not regions else '하나로 정하지 못했습니다'}.")
    rows, end = [], time.time() + 20
    while time.time() < end and not rows:
        msg = _accept_alert(driver)
        if msg:
            log(f"  트리 메시지: {msg}")
        rows = driver.execute_script(_JS_TREE_CHILDREN, regions[0]) or []
        if not rows:
            time.sleep(0.3)
    node, name, _ = pick_external_row(target, rows)
    full = EXTERNAL_REGION + _squeeze(name)
    if any(_squeeze(r).endswith(full) for r in driver.execute_script(_JS_RECV_ROWS) or []):
        log(f"  - 수신자 '{full}': 이미 있음")
        return
    n0 = driver.execute_script("return recvList.GetListCount();")
    driver.execute_script("AddRecvWithOrgTree('24', false, ldapTree.GetUserDataDOM(arguments[0]));", node)
    n1, end = n0, time.time() + 5
    while time.time() < end and n1 <= n0:
        time.sleep(0.3)
        msg = _accept_alert(driver)
        if msg:
            log(f"  수신자 추가 메시지: {msg}")
        n1 = driver.execute_script("return recvList.GetListCount();")
    if n1 <= n0:
        _save_probe(driver, "recv_external_probe.html")
        raise DraftError(f"외부유통문서의 '{EXTERNAL_REGION} {name}'을(를) 수신자로 추가하지 못했습니다.")
    log(f"✅ 수신자(외부유통문서): {EXTERNAL_REGION} {name}")


def set_receiver(driver, docinfo: str, receiver: str, log, upload_path: str = "",
                 subcase: int = 0, external: bool = False) -> None:
    """결재선 창 → 수신자 탭에서 수신자를 넣고 [확인]한다.

    기본은 '수기입력' 한 줄 입력. upload_path가 있으면 [업로드]로 수신자 엑셀을 올리고,
    external이면 '외부유통문서' 트리에서 기관을 찾아 추가한다.
    subcase: 수신자를 넣을 안(0이면 1안).
    """
    from selenium.webdriver.common.by import By
    text = hand_receiver_text(receiver)
    driver.switch_to.window(docinfo)
    before = set(driver.window_handles)
    _click(driver, SEL_SANCLINE_BTN)
    win = _switch_new_window(driver, before, timeout=20, url_part=SANCLINE_URL)
    _wait(driver, lambda d: d.execute_script(
        "return !!(window.recvList && window.RecvCombo)"), 30, "결재선 창이 준비되지 않았습니다.")
    time.sleep(1)
    tab = driver.find_elements(By.CSS_SELECTOR, "a[href='#yuiRecvList']")
    if tab:
        driver.execute_script("arguments[0].click();", tab[0])
        time.sleep(0.5)
    if subcase:
        sel, cur, how = driver.execute_script(_JS_SUBCASE, subcase)
        time.sleep(0.5)
        if cur != subcase:
            raise DraftError(f"결재선 창에서 {subcase + 1}안을 고르지 못했습니다({how}, 현재 {cur + 1}안).")
        log(f"  수신자 목록: {subcase + 1}안 선택")
    driver.execute_script(
        "var i = RecvCombo.FindItemByID ? RecvCombo.FindItemByID(arguments[0]) : -1;"
        "RecvCombo.SetCurSel(i >= 0 ? i : Number(arguments[0]) - 1); RecvCombo_changed();",
        "2" if external else "3")
    if not external:
        _wait(driver, lambda d: d.find_element(By.ID, "deptNameEdit").is_displayed(), 10,
              "수신자 '수기입력' 칸이 열리지 않았습니다.")

    rows = driver.execute_script(_JS_RECV_ROWS) or []
    if external:
        add_external_receiver(driver, " ".join(receiver.split()), log)
    elif upload_path:
        upload_receivers(driver, win, upload_path, log)
    else:
        for one in [x.strip() for x in text.split(";") if x.strip()]:   # 수신자 여러 분: ';'로 나눠 한 분씩
            if any(one in r for r in rows):
                log(f"  - 수신자 '{one}': 이미 있음")
                continue
            n0 = driver.execute_script("return recvList.GetListCount();")
            driver.execute_script(
                "document.getElementById('deptNameEdit').value = arguments[0]; inputHandRecvHandler();",
                one)
            time.sleep(0.6)
            msg = _accept_alert(driver)
            n1 = driver.execute_script("return recvList.GetListCount();")
            if n1 <= n0:
                raise DraftError(f"수신자 '{one}'를 넣지 못했습니다{(' (' + msg + ')') if msg else ''}.")
            log(f"✅ 수신자(수기입력): {one}")
            rows = driver.execute_script(_JS_RECV_ROWS) or []

    # 결재정보 창에 반영됐는지 볼 표본: 목록 첫 줄에서 '구분'(외부 등)을 뺀 수신자 이름
    rows = driver.execute_script(_JS_RECV_ROWS) or []
    sample = rows[0].split(" ", 1)[-1] if rows else ""
    time.sleep(0.5)
    _click(driver, "#nbutton_BtnSubmit-button")
    end = time.time() + 20
    while time.time() < end and win in driver.window_handles:
        msg = _accept_alert(driver)
        if msg:
            log(f"  결재선 창 메시지: {msg}")
        time.sleep(0.5)
    if win in driver.window_handles:
        raise DraftError("결재선 창이 닫히지 않았습니다. 화면의 안내 메시지를 확인하세요.")
    log("✅ 결재선(수신자) [확인]")
    driver.switch_to.window(docinfo)
    if sample:
        try:
            _wait(driver, lambda d: sample in " ".join(
                (d.execute_script("return document.body.innerText") or "").split()), 15, "")
        except DraftError:
            raise DraftError("결재선 [확인] 뒤 결재정보 창에 수신자가 보이지 않습니다.") from None
        log("  결재정보 창에 수신자 반영 확인")


def _close_sancline(driver, docinfo: str) -> None:
    """자동 입력이 실패해 남은 결재선 창을 닫는다(바꾼 내용 버림). 사람이 처음부터 다시 하도록."""
    try:
        _accept_alert(driver)
        h = _find_window(driver, SANCLINE_URL)
        if h:
            driver.switch_to.window(h)
            _accept_alert(driver)
            driver.close()
    except Exception:
        pass
    driver.switch_to.window(docinfo)


def _cabinet(driver) -> str:
    return driver.execute_script(
        "return (document.getElementById('editCabinetName')||{}).value||'';") or ""


def set_binder(driver, docinfo: str, binder: str, log) -> None:
    """편철 [설정] → 기록물철 선택 창에서 철 이름으로 검색해 고른다."""
    from selenium.webdriver.common.action_chains import ActionChains
    from selenium.webdriver.common.by import By

    driver.switch_to.window(docinfo)
    if _cabinet(driver).strip() == binder:
        log(f"✅ 편철: 이미 '{binder}'")
        return
    before = set(driver.window_handles)
    _click(driver, SEL_BINDER_BTN)
    win = _switch_new_window(driver, before, timeout=20, url_part=BINDER_URL)
    _wait(driver, lambda d: d.find_elements(By.ID, "BINDERNAME"), 20, "기록물철 선택 창을 읽지 못했습니다.")
    time.sleep(1.5)
    driver.execute_script(
        "document.getElementById('BINDERNAME').value = arguments[0]; searchBinderGetList(1);", binder)
    xp_name = ("//div[@id='BinderList']//td[contains(@class,'yui-dt-col-NAME')]"
               f"//div[normalize-space(text())='{binder}']")

    def cancel():
        try:
            driver.execute_script("go_cancel();")
        except Exception:
            pass
        driver.switch_to.window(docinfo)

    try:
        _wait(driver, lambda d: d.find_elements(By.XPATH, xp_name), 15, "")
    except DraftError:
        cancel()
        raise DraftError(f"기록물철 '{binder}'을 찾지 못했습니다. 철 이름을 확인하세요.") from None
    time.sleep(0.5)
    cells = driver.find_elements(By.XPATH, xp_name)
    if len(cells) > 1:
        cancel()
        raise DraftError(f"기록물철 '{binder}'이 {len(cells)}개라 하나로 정할 수 없습니다.")
    row = cells[0].find_element(By.XPATH, "./ancestor::tr[1]")
    # 기록물철명 칸을 더블클릭하면 철 정보 창이 뜨므로 단위업무명 칸을 한 번만 클릭한다.
    target = (row.find_elements(By.CSS_SELECTOR, "td.yui-dt-col-UNITNAME") or [cells[0]])[0]
    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", target)
    ActionChains(driver).move_to_element(target).click(target).perform()
    _wait(driver, lambda d: d.find_element(By.ID, "nbutton_BtnSubmit-button").is_enabled(), 10,
          "기록물철을 선택했지만 [확인]이 활성화되지 않았습니다.")
    _click(driver, "#nbutton_BtnSubmit-button")
    end = time.time() + 15
    while time.time() < end and win in driver.window_handles:
        msg = _accept_alert(driver)
        if msg:
            log(f"  편철 메시지: {msg}")
        time.sleep(0.5)
    if win in driver.window_handles:
        raise DraftError("기록물철 선택 창이 닫히지 않았습니다.")
    driver.switch_to.window(docinfo)
    try:
        _wait(driver, lambda d: binder in _cabinet(d), 10, "")
    except DraftError:
        raise DraftError(f"편철이 '{_cabinet(driver)}'로 남아 있습니다.") from None
    log(f"✅ 편철: {_cabinet(driver)}")


def submit_docinfo(driver, docinfo: str, log) -> bool:
    """결재정보 창 [확인]. 창이 닫히면 True, 안내 메시지 등으로 남아 있으면 False."""
    driver.switch_to.window(docinfo)
    _click(driver, "#nbutton_BtnSubmit-button")
    end = time.time() + 15
    while time.time() < end:
        msg = _accept_alert(driver)
        if msg:
            log(f"  결재정보 메시지: {msg}")
        if docinfo not in driver.window_handles:
            log("✅ 결재정보 [확인]")
            return True
        time.sleep(0.5)
    return False


def wait_window_closed(driver, handle: str, timeout: float, log) -> None:
    """사용자가 창에서 작업을 마치고 [확인]으로 닫을 때까지 기다린다."""
    end = time.time() + timeout
    last = 0.0
    while time.time() < end:
        if handle not in driver.window_handles:
            return
        if time.time() - last > 60:
            log("  …결재정보 창에서 [확인]을 기다리는 중")
            last = time.time()
        time.sleep(1)
    raise DraftError("결재정보 창 [확인]을 기다리다 시간이 초과되었습니다(15분). "
                     "본문은 미리보기에서 복사해 직접 붙여 넣어 주세요.")


# ---------------- 3. 본문 (웹한글) ----------------

def _enter_hwp_frame(driver, timeout=60):
    """기안신규 창에서 HwpCtrl이 준비된 iframe(WordController_*)으로 들어간다."""
    from selenium.webdriver.common.by import By

    def ready(d):
        d.switch_to.default_content()
        frames = d.find_elements(By.CSS_SELECTOR, "iframe[id^='WordController_']")
        if not frames:
            return False
        d.switch_to.frame(frames[0])
        return d.execute_script(
            "return !!(window.HwpCtrl && typeof HwpCtrl.GetFieldList === 'function');")
    _wait(driver, ready, timeout, "웹한글 기안기가 준비되지 않았습니다.")


_JS_FIELDS = """
var h = window.HwpCtrl, out = {fields: ''};
try { out.fields = String(h.GetFieldList(0, 0) || ''); } catch (e) { out.fieldsErr = String(e); }
out.variants = {};
[[0,1],[0,2],[1,0],[1,1],[2,0]].forEach(function (a) {
  try { out.variants[a.join(',')] = String(h.GetFieldList(a[0], a[1]) || ''); }
  catch (e) { out.variants[a.join(',')] = 'ERR ' + e; }
});
return JSON.stringify(out);
"""

_JS_INSERT = r"""
var html = arguments[0], field = arguments[1], done = arguments[arguments.length - 1];
var h = window.HwpCtrl, info = {};
function ftext() { try { return String(h.GetFieldText(field) || ''); } catch (e) { return ''; } }
function tail(t) { t = t.replace(/\s+$/, ''); return t.slice(-40); }
function countEnd(t) { var m = t.match(/끝\./g); return m ? m.length : 0; }
try {
  info.before = tail(ftext());
  // 1) 본문 누름틀 안의 기존 내용(빈 줄·서식의 '끝.')을 전부 선택해 지운다.
  try { h.MoveToField(field, true, true, true); h.Run('Delete'); } catch (e) { info.delErr = String(e); }
  if (ftext().replace(/\s/g, '').length > 0) {
    try { h.PutFieldText(field, ''); } catch (e) { info.putErr = String(e); }
  }
  info.cleared = tail(ftext());
  // 2) 누름틀 시작 위치에 본문을 넣는다.
  h.MoveToField(field, true, true, false);
  h.SetTextFile(html, 'HTML', 'insertfile', function (r) {
    info.r = String(r);
    var t = ftext();
    info.ends = countEnd(t);
    // 3) 그래도 '끝.'이 2개 이상이면(서식이 다시 붙인 경우) 커서(본문 끝) 뒤를 누름틀 끝까지 지운다.
    if (info.ends > 1) {
      try {
        var p = h.GetPos();
        h.MoveToField(field, true, false, false);
        var q = h.GetPos();
        h.SelectText(p.para, p.pos, q.para, q.pos);
        h.Run('Delete');
        var t2 = ftext();
        if (t2.indexOf('붙임') < 0 && t2.indexOf('끝.') < 0) { h.Run('Undo'); info.undo = true; }
        info.endsAfterTrim = countEnd(ftext());
      } catch (e) { info.trimErr = String(e); }
    }
    info.after = tail(ftext());
    done({ok: true, info: info});
  });
} catch (e) { done({ok: false, err: String(e), info: info}); }
"""

BODY_FIELD_HINTS = ("본문", "내용", "body", "BODY")


def probe_hwp(driver) -> dict:
    """웹한글 누름틀(필드) 목록. 진단용으로 파일에도 남긴다."""
    info = json.loads(driver.execute_script(_JS_FIELDS))
    raw = info.get("fields", "") or next(
        (v for v in info.get("variants", {}).values() if v and not v.startswith("ERR")), "")
    info["field_list"] = list(dict.fromkeys(
        f for f in raw.replace("\x02", "\n").split("\n") if f.strip()))
    try:
        import paths
        with open(os.path.join(paths.sub_dir("logs"), "hwpctrl_probe.json"), "w",
                  encoding="utf-8") as f:
            json.dump(info, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
    return info


def insert_body(driver, draft_handle: str, body_html: str, log, subcase: int = 0,
                fit_spacing: bool = False) -> bool:
    """본문 HTML을 웹한글에 넣는다. 본문 누름틀이 없으면 False(사용자가 붙여넣기).

    subcase: 0이면 1안. 안마다 본문 누름틀이 따로 있으면 그 순서로 고른다.
    fit_spacing: [올바른 문서 만들기]를 눌렀으면 낱말이 끊긴 줄의 자간을 맞춘다.
    """
    driver.switch_to.window(draft_handle)
    log("웹한글 기안기 준비를 기다립니다...")
    _enter_hwp_frame(driver)
    info = probe_hwp(driver)
    fields = info["field_list"]
    log(f"  누름틀: {', '.join(fields) if fields else '(없음)'}")
    bodies = [f for f in fields if any(h in f for h in BODY_FIELD_HINTS)]
    target = bodies[min(subcase, len(bodies) - 1)] if bodies else ""
    if not target:
        driver.switch_to.default_content()
        log("⚠️ 본문 위치(누름틀)를 찾지 못했습니다. 미리보기의 본문을 직접 붙여 넣어 주세요.")
        return False
    driver.set_script_timeout(30)
    import doc_template as dtpl
    hangul = dtpl.is_hangul(body_html)       # 한글파일에서 복사한 본문: 원본 그대로(한글 원본 데이터 포함) 넣는다
    html = body_html[len(dtpl.HANGUL_MARK):] if hangul else f"<html><body>{body_html}</body></html>"
    res = driver.execute_async_script(_JS_INSERT, html, target)
    driver.switch_to.default_content()
    if not res or not res.get("ok"):
        log(f"⚠️ 본문 넣기 실패({(res or {}).get('err', '')}). 직접 붙여 넣어 주세요.")
        return False
    info = res.get("info") or {}
    log(f"✅ 본문 입력 ('{target}' 위치{', 한글파일 서식 그대로' if hangul else ''})")
    if (info.get("endsAfterTrim") or info.get("ends") or 0) > 1:
        log("⚠️ 본문 끝에 '끝.'이 2개 남았습니다. 아래쪽 '끝.'을 직접 지워 주세요.")
    _enter_hwp_frame(driver)
    try:
        apply_para_marks(driver, body_html, log)
        apply_tab_marks(driver, body_html, log, target)
        apply_attach_margin(driver, log, target)
        apply_table_fonts(driver, body_html, log)
        # 올린 뒤 한 번 더 검토(낱말 한 줄·벌어진 빈칸·표 한 장). 문서링크 표식(⟦…⟧)이 있으면
        # 링크를 넣은 뒤(refit_body) 한 번만 한다 — 링크 글자로 줄이 다시 바뀌므로
        if "⟦" not in body_html:
            review_body(driver, log, target, pull=not CHAR_BREAK_MARK_RE.search(body_html),
                        sizes=dtpl.table_font_sizes(body_html) if hangul else None)
    finally:
        driver.switch_to.default_content()
    return True


# 빈칸 줄이기(양쪽 정렬·어절 단위): 다음 줄 첫 낱말이 조금 넘쳐 내려가면 그 줄의 빈칸이 크게 벌어진다.
# 줄마다 자간을 1%씩(최대 PULL_MAX_PCT) 줄여 다음 줄 첫 낱말이 윗줄로 올라오면 그대로 두고, 안 올라오면 되돌린다.
# (사용자가 줄을 드래그해 Shift+Alt+N으로 줄이던 일. 2026-12-07 요청 — '재계약 기준을 초과하여 / 갱신계약을')
PULL_MAX_PCT = 8
# 그래도 안 올라오는 줄(다음 낱말이 아주 긴 줄, 예: '조사완료일(2026.12.8.)/(2026.12.18.)')은 글자를 넓히지 않고
# 그 문단만 '글자 단위 줄나눔'으로 바꿔 긴 낱말의 앞부분을 윗줄로 끌어온다. 그 바람에 다른 낱말이 가운데서 끊기면
# 자간을 조금(최대 FIT_MAX_PCT) 바꿔 한 줄에 넣고, 그래도 안 되면 문단을 원래대로(어절 단위) 되돌린다. (2026-12-08 요청)
PULL_PROBE = 5
CHAR_BREAK_MARK_RE = re.compile(r"【문단:\d+:-?\d+:1:")     # 글자 단위 줄나눔 문단(05번)은 건드리지 않는다
_JS_PULL_UP = r"""
var h = window.HwpCtrl, field = arguments[0], maxStep = arguments[1] || 8, pullOn = arguments[2] !== false;
var probe = arguments[3] || 5, fitMax = arguments[4] || 10;
var out = {pulled: [], split: [], diag: [], errs: []};
var LANG = ['SpacingHangul', 'SpacingLatin', 'SpacingHanja', 'SpacingJapanese', 'SpacingOther', 'SpacingSymbol', 'SpacingUser'];
function setBreak(p, b) {                      // 문단 줄나눔 [한글(0 어절, 1 글자), 영어·숫자(0 단어, 2 글자)]
  h.SetPos(0, p, 0);
  var a = h.CreateAction('ParagraphShape'), s = a.CreateSet(); a.GetDefault(s);
  s.SetItem('BreakNonLatinWord', b[0]); s.SetItem('BreakLatinWord', b[1]); a.Execute(s);
  try { h.Run('Cancel'); } catch (e) {}
}
function getBreak(p) {
  h.SetPos(0, p, 0);
  var a = h.CreateAction('ParagraphShape'), s = a.CreateSet(); a.GetDefault(s);
  return [Number(s.Item('BreakNonLatinWord')) || 0, Number(s.Item('BreakLatinWord')) || 0];
}
function bigGap(p, ls, ns, c) {               // 자간을 probe%만큼 넓혀도 넘치지 않으면 크게 빈 줄
  var e = ns - 1; while (e > ls && isGap(c[e])) e--;
  var lineNo = lineOf(p, ls);
  spacing(p, ls, ns, probe);
  var big = lineOf(p, e) === lineNo;
  spacing(p, ls, ns, -probe);
  return big;
}
function fixSplits(p, n, c, ws, we) {          // 긴 낱말(ws~we) 말고 가운데서 끊긴 낱말을 자간으로 맞춘다
  var skip = {};
  for (var guard = 0; guard < 40; guard++) {
    var st = lineStarts(p, n), bad = -1, li = -1;
    for (var j = 1; j < st.length; j++) {
      var b = st[j];
      if (b > ws && b < we) continue;
      if (!skip[b] && !isGap(c[b - 1]) && !isGap(c[b])) { bad = b; li = j; break; }
    }
    if (bad < 0) return true;
    var ls = st[li - 1], a = bad, z = bad;
    while (a > ls && !isGap(c[a - 1])) a--;
    while (z < n && !isGap(c[z])) z++;
    var lineNo = lineOf(p, ls), done = false;
    for (var k = 1; k <= fitMax && !done; k++) {
      spacing(p, ls, z, -k);
      if (lineOf(p, z - 1) === lineNo) { done = true; break; }
      spacing(p, ls, z, k);
      if (a > ls) {
        spacing(p, ls, a, k);
        if (lineOf(p, a) !== lineNo && lineOf(p, a - 1) === lineNo) { done = true; break; }
        spacing(p, ls, a, -k);
      }
    }
    if (!done) return false;
  }
  return true;
}
function lineOf(p, i) { h.SetPos(0, p, i); var k = h.KeyIndicator(); return k.prnpageno * 10000 + k.line; }
function chars(p, n) {
  var c = [];
  for (var i = 0; i < n; i++) {
    var t = '';
    try { h.SelectText(p, i, p, i + 1); t = String(h.GetTextFile('UNICODE', 'saveblock') || ''); } catch (e) {}
    c.push(t.replace(/[\r\n]/g, ''));
  }
  try { h.Run('Cancel'); } catch (e) {}
  return c;
}
function isGap(t) { return !t || /^\s+$/.test(t); }
function spacing(p, a, b, delta) {
  h.SelectText(p, a, p, b);
  var act = h.CreateAction('CharShape'), s = act.CreateSet(); act.GetDefault(s);
  try { s.RemoveItem('TextColor'); } catch (e) {}
  for (var k = 0; k < LANG.length; k++) { var v = Number(s.Item(LANG[k])) || 0; s.SetItem(LANG[k], v + delta); }
  act.Execute(s);
  try { h.Run('Cancel'); } catch (e) {}
}
function lineStarts(p, n) {
  var st = [0], prev = lineOf(p, 0);
  for (var i = 1; i <= n; i++) { var l = lineOf(p, i); if (l !== prev) { st.push(i); prev = l; } }
  return st;
}
try {
  h.MoveToField(field, true, true, false); var s0 = h.GetPos();
  h.MoveToField(field, true, false, false); var s1 = h.GetPos();
  for (var p = s0.para; p <= s1.para; p++) {
    h.SetPos(0, p, 99999); var n = h.GetPos().pos;
    if (n < 20) continue;
    var st0 = lineStarts(p, n);
    if (st0.length < 2) continue;                 // 한 줄짜리 문단은 그대로
    var c = chars(p, n), tried = {};
    for (var guard = 0; guard < 40; guard++) {
      var st = lineStarts(p, n), moved = false;
      for (var j = 1; j < st.length; j++) {
        var ls = st[j - 1], ns = st[j];
        if (tried[ls]) continue;                   // 한 줄은 한 번만(다시 하면 섞인 자간을 읽어 되돌려 버린다)
        tried[ls] = true;
        var ws = ns; while (ws < n && isGap(c[ws])) ws++;
        var we = ws; while (we < n && !isGap(c[we])) we++;
        if (!isGap(c[ns - 1]) && !isGap(c[ns])) continue;    // 낱말 가운데서 끊긴 줄(글자 단위)은 자간 맞춤이 맡는다
        if (pullOn && we > ws && we < n) {          // 다음 줄이 그 낱말뿐(문단 끝)이면 올리지 않는다
          var lineNo = lineOf(p, ls), k = 0, ok = false;
          while (k < maxStep) {
            spacing(p, ls, ns, -1); k++;
            if (lineOf(p, we - 1) === lineNo) { ok = true; break; }
          }
          if (ok) { out.pulled.push([c.slice(ws, we).join(''), -k]); moved = true; break; }
          spacing(p, ls, ns, k);                   // 안 올라오면 되돌린다
        }
        if (we > ws && bigGap(p, ls, ns, c)) {
          var word = c.slice(ws, we).join('');
          // 1) 날짜 묶음 '(2026.12.8.)/(2026.12.18.)': '/' 뒤에 빈칸을 넣어 거기서 줄을 바꾼다(빈칸은 줄 끝이라 안 보임).
          //    날짜는 끊지 않고 둘째 날짜만 아랫줄로. (2026-12-08 사용자 확인)
          var sl = -1;
          for (var q = ws; q < we - 1; q++) if (c[q] === '/' && c[q + 1] === '(') sl = q;
          if (sl >= 0) {
            h.SetPos(0, p, sl + 1);
            var ia = h.CreateAction('InsertText'), is = ia.CreateSet(); ia.GetDefault(is); is.SetItem('Text', ' '); ia.Execute(is);
            n++; c.splice(sl + 1, 0, ' ');
            var lineNo = lineOf(p, ls), k = 0;
            while (lineOf(p, sl) !== lineNo && k < maxStep) { spacing(p, ls, sl + 1, -1); k++; }
            if (lineOf(p, sl) === lineNo && lineOf(p, sl + 2) !== lineNo) {
              out.split.push(c.slice(ws, sl + 1).join('') + ' ↵ ' + c.slice(sl + 2, we + 1).join('')); moved = true; break;
            }
            if (k) spacing(p, ls, sl + 1, k);
            h.SelectText(p, sl + 1, p, sl + 2); h.Run('Delete'); try { h.Run('Cancel'); } catch (e) {}
            n--; c.splice(sl + 1, 1);
          }
          // 2) 아니면 문단을 한글만 글자 단위로 바꿔 앞부분을 끌어온다(영어·숫자·날짜는 끊지 않는다)
          var orig = getBreak(p);
          setBreak(p, [1, 0]);
          var up = lineOf(p, ws) === lineOf(p, ls);
          if (up && fixSplits(p, n, c, ws, we)) { out.split.push(word); moved = true; break; }
          setBreak(p, orig);                       // 못 끌어오거나 다른 낱말이 끊기면 원래대로
          out.diag.push(word.slice(0, 12) + (up ? ': 다른 낱말이 끊김' : ': 글자 단위로 바꿔도 안 올라옴') + ' [' + orig + ']');
        }
      }
      if (!moved) break;
    }
  }
  try { h.MovePos(2); } catch (e) {}
} catch (e) { out.errs.push(String(e)); }
return JSON.stringify(out);
"""


def refit_body(driver, draft_handle: str, log, subcase: int = 0, sizes: list | None = None) -> None:
    """본문을 옮겨 적고 문서링크까지 넣은 뒤 다시 한 번: 링크 글자(예: '주거복지실-1305(2026.06.01.)')가
    표식보다 길어 줄이 새로 나뉘면 빈칸이 벌어지므로, 그 줄을 다시 올리거나 넓혀 메운다."""
    driver.switch_to.window(draft_handle)
    _enter_hwp_frame(driver)
    try:
        fields = probe_hwp(driver)["field_list"]
        bodies = [f for f in fields if any(h in f for h in BODY_FIELD_HINTS)]
        if bodies:
            review_body(driver, log, bodies[min(subcase, len(bodies) - 1)], sizes=sizes)
    except Exception as ex:
        log(f"⚠️ 문서링크 뒤 다시 검토하지 못했습니다: {str(ex).splitlines()[0][:80]}")
    finally:
        driver.switch_to.default_content()


# 붙임 줄: 왼쪽 끝에서 시작(여백·내어쓰기 0). 한글 원본은 붙임 문단에 왼쪽 여백이 있어 들여 써졌다.
_JS_ATTACH_MARGIN = r"""
var h = window.HwpCtrl, f = arguments[0], out = {n: 0, errs: []};
function ptext(p) {
  h.SetPos(0, p, 99999); var n = h.GetPos().pos; if (!n) return '';
  var t = ''; try { h.SelectText(p, 0, p, n); t = String(h.GetTextFile('UNICODE', 'saveblock') || ''); } catch (e) {}
  try { h.Run('Cancel'); } catch (e) {}
  return t.replace(/[\r\n]/g, '');
}
try {
  h.MoveToField(f, true, true, false); var s0 = h.GetPos();
  h.MoveToField(f, true, false, false); var s1 = h.GetPos();
  for (var p = s0.para; p <= s1.para; p++) {
    var t = ptext(p);
    if (!/^\s*붙임(?![과을의이에은])/.test(t)) continue;
    var q = p;
    while (t.indexOf('끝.') < 0 && q + 1 <= s1.para) {
      var t2 = ptext(q + 1);
      if (!/^\t/.test(t2)) break;
      q++; t = t2;
    }
    h.SelectText(p, 0, q, 1);
    var a = h.CreateAction('ParagraphShape'), ps = a.CreateSet(); a.GetDefault(ps);
    ps.SetItem('LeftMargin', 0); ps.SetItem('Indentation', 0); a.Execute(ps);
    try { h.Run('Cancel'); } catch (e) {}
    out.n += q - p + 1; p = q;
  }
  try { h.MovePos(2); } catch (e) {}
} catch (e) { out.errs.push(String(e)); }
return JSON.stringify(out);
"""


def apply_attach_margin(driver, log, field: str) -> None:
    """붙임 줄(붙임 ~ 끝.)을 왼쪽 끝에서 시작하게 한다."""
    try:
        res = json.loads(driver.execute_script(_JS_ATTACH_MARGIN, field) or "{}")
    except Exception as ex:
        res = {"errs": [str(ex).splitlines()[0][:120]]}
    if res.get("errs"):
        log(f"⚠️ 붙임 줄을 왼쪽 끝으로 맞추지 못했습니다 {res['errs']}")
    elif res.get("n"):
        log("✅ 붙임 줄 왼쪽 끝 맞춤")


# 줄 맞춤(내어쓰기): '2. 귀하께서…'처럼 번호로 시작하는 문단은 둘째 줄부터 번호 다음 글자에 맞춘다.
# 사람이 하던 일: 첫 글자 왼쪽을 클릭하고 Shift+Tab(내어쓰기 위치 설정). 표 칸은 건드리지 않는다.
_JS_HANGING = r"""
var h = window.HwpCtrl, f = arguments[0], out = {n: 0, errs: []};
var HEAD = /^([\s ]*)(\d{1,2}\.|[가-하]\.|\d{1,2}\)|[※□○◦·\-*]|\(\d{1,2}\)|[①-⑳])[\s ]+/;
function ptext(p) {
  h.SetPos(0, p, 99999); var n = h.GetPos().pos; if (!n) return '';
  var t = ''; try { h.SelectText(p, 0, p, Math.min(n, 40)); t = String(h.GetTextFile('UNICODE', 'saveblock') || ''); } catch (e) {}
  try { h.Run('Cancel'); } catch (e) {}
  return t.replace(/[\r\n]/g, '');
}
try {
  h.MoveToField(f, true, true, false); var s0 = h.GetPos();
  h.MoveToField(f, true, false, false); var s1 = h.GetPos();
  for (var p = s0.para; p <= s1.para; p++) {
    var t = ptext(p), m = HEAD.exec(t);
    if (!m || /^\s*붙임/.test(t)) continue;
    var start = (p === s0.para ? s0.pos : 0);
    h.SetPos(0, p, start + m[0].length);
    h.Run('ParagraphShapeIndentAtCaret');
    out.n++;
  }
  try { h.MovePos(2); } catch (e) {}
} catch (e) { out.errs.push(String(e)); }
return JSON.stringify(out);
"""


def apply_hanging(driver, log, field: str) -> None:
    """번호로 시작하는 문단의 둘째 줄을 번호 다음 글자에 맞춘다(Shift+Tab 내어쓰기)."""
    try:
        res = json.loads(driver.execute_script(_JS_HANGING, field) or "{}")
    except Exception as ex:
        res = {"errs": [str(ex).splitlines()[0][:120]]}
    if res.get("errs"):
        log(f"⚠️ 줄 맞춤(내어쓰기)을 하지 못했습니다 {res['errs']}")
    elif res.get("n"):
        log(f"✅ 줄 맞춤(내어쓰기) {res['n']}문단")


def review_body(driver, log, field: str, pull: bool = True, sizes: list | None = None) -> None:
    """기안 창에 올린 뒤 한 번 더 검토한다(사용자 요청 2026-12-08).
    ① 낱말이 두 줄로 끊기면 자간을 조금 바꿔(Shift+Alt+N 좁게 / W 넓게) 한 줄에 넣고
    ② 글자 사이가 크게 벌어진 줄은 자간을 줄여 다음 줄 낱말을 끌어오고
    ③ 줄 간격(본문·표 안 모두 110~160%): 다 한 장에 들어가면 160%, 아니면 줄여서
       붙임 앞(가·나·다·라 항목)까지 첫 장에 들어가게 한다."""
    log("올린 공문을 한 번 더 검토합니다(낱말 한 줄 · 빈칸 · 줄 간격)…")
    apply_hanging(driver, log, field)
    apply_fit_spacing(driver, log, field)
    if pull:
        apply_pull_up(driver, log, field)
        apply_fit_spacing(driver, log, field, quiet=True)   # 끌어올린 뒤 새로 끊긴 낱말
    apply_table_size(driver, log, field, sizes or [])
    apply_cell_fit(driver, log, field)
    apply_page_fit(driver, log, field)


# 표 글자 크기: 웹한글에 붙이면 표 안 글자가 본문 크기(13pt)로 커져 칸에서 낱말이 끊긴다.
# 한글 원본 HTML의 표마다 가장 많이 쓴 글자 크기(pt)를 그 표의 모든 칸에 다시 준다.
TABLE_FONT = "맑은 고딕"    # 표 안 글자 글꼴(사용자 요청 2026-12-08)
_JS_TABLE_SIZE = r"""
var h = window.HwpCtrl, f = arguments[0], sizes = arguments[1], face = arguments[2], out = {n: 0, errs: []};

// 본문 누름틀 안의 표(맨 위 표 + 그 칸 안의 표)를 [{list, para, top}]로 찾는다. top: 맨 위 표 번호
function bodyTables(h, f) {
  h.MoveToField(f, true, true, false); var s0 = h.GetPos();
  h.MoveToField(f, true, false, false); var s1 = h.GetPos();
  var all = [], c = h.HeadCtrl;
  while (c) {
    if (String(c.CtrlID) == 'tbl') { var ap = c.GetAnchorPos(0); all.push({list: ap.Item('List'), para: ap.Item('Para')}); }
    c = c.Next;
  }
  var res = [], owner = {};
  for (var i = 0; i < all.length; i++)
    if (all[i].list == 0 && all[i].para >= s0.para && all[i].para <= s1.para) { all[i].top = res.length; res.push(all[i]); }
  for (var r = 0; r < res.length && r < 50; r++) {
    var cells = tableCells(h, res[r].list, res[r].para);
    for (var k = 0; k < cells.length; k++) owner[cells[k]] = res[r].top;
    for (var i = 0; i < all.length; i++)
      if (all[i].top === undefined && owner[all[i].list] !== undefined) { all[i].top = owner[all[i].list]; res.push(all[i]); }
  }
  return res;
}
function enterTable(h, L, P) {      // 표 첫 칸(또는 아무 칸)으로 들어가 그 목록 번호, 못 들어가면 -1
  h.SetPos(L, P, 0); h.Run('MoveDown');
  var g = h.GetPos().list;
  if (g !== L) return g;
  h.SetPos(L, P, 0); h.Run('MovePrevPosEx');      // 칸 안 표: 커서가 표 뒤에 서므로 한 칸 뒤로(마지막 칸)
  g = h.GetPos().list;
  return g !== L ? g : -1;
}
function tableCells(h, L, P) {      // 표의 칸 목록 번호들(상하좌우로 따라가며)
  var first = enterTable(h, L, P);
  if (first < 0) return [];
  var seen = {}, queue = [first]; seen[first] = true;
  var acts = ['TableRightCell', 'TableLowerCell', 'TableLeftCell', 'TableUpperCell'];
  for (var qi = 0; qi < queue.length && qi < 800; qi++)
    for (var ai = 0; ai < acts.length; ai++) {
      h.SetPos(queue[qi], 0, 0); h.Run(acts[ai]);
      var nl = h.GetPos().list;
      if (nl !== L && nl !== 0 && !seen[nl]) { seen[nl] = true; queue.push(nl); }
    }
  return queue;
}

try {
  var tb = bodyTables(h, f);
  var FACE = ['Hangul', 'Latin', 'Hanja', 'Japanese', 'Other', 'Symbol', 'User'];
  for (var k = 0; k < tb.length; k++) {
    if (enterTable(h, tb[k].list, tb[k].para) < 0) continue;
    h.Run('TableCellBlock'); h.Run('TableCellBlockExtend'); h.Run('TableCellBlockExtend');
    var act = h.CreateAction('CharShape'), st = act.CreateSet();
    if (sizes[tb[k].top]) st.SetItem('Height', Math.round(sizes[tb[k].top] * 100));
    for (var q = 0; q < FACE.length; q++) { st.SetItem('FaceName' + FACE[q], face); st.SetItem('FontType' + FACE[q], 1); }
    act.Execute(st);
    var pa = h.CreateAction('ParagraphShape'), ps = pa.CreateSet();   // 칸 줄 나눔: 어절 단위('(미제출 / 포함)')
    ps.SetItem('BreakNonLatinWord', 0); pa.Execute(ps);
    try { h.Run('Cancel'); } catch (e) {}
    out.n++;
  }
  try { h.MovePos(2); } catch (e) {}
} catch (e) { out.errs.push(String(e)); }
return JSON.stringify(out);
"""


def apply_table_size(driver, log, field: str, sizes: list) -> None:
    """표 안 글자 크기를 한글 원본대로(표마다 가장 많이 쓴 크기) 다시 준다."""
    try:
        res = json.loads(driver.execute_script(_JS_TABLE_SIZE, field, sizes or [], TABLE_FONT) or "{}")
    except Exception as ex:
        res = {"errs": [str(ex).splitlines()[0][:120]]}
    if res.get("errs"):
        log(f"⚠️ 표 글자 크기를 맞추지 못했습니다 {res['errs']}")
    elif res.get("n"):
        log(f"✅ 표 {res['n']}개: 글꼴 {TABLE_FONT}"
            + (", 글자 크기 원본대로 " + ", ".join(f"{v:g}pt" for v in sizes if v) if sizes else ""))


# 표 칸 낱말 한 줄(사용자 요청 2026-12-08 — '행복 e / 음'): 본문 표의 칸마다 낱말이 두 줄로 끊기면
# 그 문단 자간을 1%씩(최대 CELL_MAX_PCT) 줄여(Shift+Alt+N) 한 줄에 넣는다. 못 넣으면 되돌린다.
CELL_MAX_PCT = 20
_JS_CELL_FIT = r"""
var h = window.HwpCtrl, f = arguments[0], maxStep = arguments[1], out = {fixed: [], failed: [], errs: [], cells: 0};
var LANG = ['SpacingHangul', 'SpacingLatin', 'SpacingHanja', 'SpacingJapanese', 'SpacingOther', 'SpacingSymbol', 'SpacingUser'];
function lineOf(L, p, i) { h.SetPos(L, p, i); var k = h.KeyIndicator(); return k.prnpageno * 10000 + k.line; }
function spacing(L, p, n, delta) {
  h.SetPos(L, p, 0); h.SelectText(p, 0, p, n);
  var act = h.CreateAction('CharShape'), st = act.CreateSet(); act.GetDefault(st);
  try { st.RemoveItem('TextColor'); } catch (e) {}
  for (var k = 0; k < LANG.length; k++) { var v = Number(st.Item(LANG[k])) || 0; st.SetItem(LANG[k], v + delta); }
  act.Execute(st);
  try { h.Run('Cancel'); } catch (e) {}
}
function text(L, p, n) {
  h.SetPos(L, p, 0); var t = '';
  try { h.SelectText(p, 0, p, n); t = String(h.GetTextFile('UNICODE', 'saveblock') || ''); } catch (e) {}
  try { h.Run('Cancel'); } catch (e) {}
  return t.replace(/[\r\n]/g, '');
}
function broken(L, p, n, t) {      // 낱말 가운데서 줄이 바뀌는 자리가 있나
  var prev = lineOf(L, p, 0);
  for (var i = 1; i < n; i++) {
    var l = lineOf(L, p, i);
    if (l !== prev) {
      if (!/\s/.test(t.charAt(i - 1) || ' ') && !/\s/.test(t.charAt(i) || ' ')) return true;
      prev = l;
    }
  }
  return false;
}
function shortSpill(L, p, n) {     // 두 줄이고 둘째 줄이 짧을 때(낱말 하나 넘침)만 줄인다
  var first = lineOf(L, p, 0), second = -1, lines = 1;
  for (var i = 1; i < n; i++) { var l = lineOf(L, p, i); if (l !== first && second < 0) { second = i; lines = 2; } else if (second >= 0 && l !== lineOf(L, p, second)) return false; }
  return lines === 2 && (n - second) <= Math.max(4, Math.ceil(n * 0.3));
}
function fitList(L) {
  for (var p = 0; p < 30; p++) {
    if (!h.SetPos(L, p, 0)) break;
    var g = h.GetPos(); if (g.list !== L || g.para !== p) break;
    h.SetPos(L, p, 99999); var n = h.GetPos().pos;
    if (n < 2) continue;
    var t = text(L, p, n);
    if (t.length !== n || !broken(L, p, n, t) || (n > 16 && !shortSpill(L, p, n))) continue;   // 짧은 칸 글은 낱말이 안 끊길 때까지
    var done = 0;
    for (var k = 1; k <= maxStep; k++) {
      spacing(L, p, n, -1);
      if (!broken(L, p, n, t)) { done = k; break; }
    }
    if (done) out.fixed.push([t.slice(0, 20), -done]);
    else { spacing(L, p, n, maxStep); out.failed.push(t.slice(0, 20)); }
  }
}

// 본문 누름틀 안의 표(맨 위 표 + 그 칸 안의 표)를 [{list, para, top}]로 찾는다. top: 맨 위 표 번호
function bodyTables(h, f) {
  h.MoveToField(f, true, true, false); var s0 = h.GetPos();
  h.MoveToField(f, true, false, false); var s1 = h.GetPos();
  var all = [], c = h.HeadCtrl;
  while (c) {
    if (String(c.CtrlID) == 'tbl') { var ap = c.GetAnchorPos(0); all.push({list: ap.Item('List'), para: ap.Item('Para')}); }
    c = c.Next;
  }
  var res = [], owner = {};
  for (var i = 0; i < all.length; i++)
    if (all[i].list == 0 && all[i].para >= s0.para && all[i].para <= s1.para) { all[i].top = res.length; res.push(all[i]); }
  for (var r = 0; r < res.length && r < 50; r++) {
    var cells = tableCells(h, res[r].list, res[r].para);
    for (var k = 0; k < cells.length; k++) owner[cells[k]] = res[r].top;
    for (var i = 0; i < all.length; i++)
      if (all[i].top === undefined && owner[all[i].list] !== undefined) { all[i].top = owner[all[i].list]; res.push(all[i]); }
  }
  return res;
}
function enterTable(h, L, P) {      // 표 첫 칸(또는 아무 칸)으로 들어가 그 목록 번호, 못 들어가면 -1
  h.SetPos(L, P, 0); h.Run('MoveDown');
  var g = h.GetPos().list;
  if (g !== L) return g;
  h.SetPos(L, P, 0); h.Run('MovePrevPosEx');      // 칸 안 표: 커서가 표 뒤에 서므로 한 칸 뒤로(마지막 칸)
  g = h.GetPos().list;
  return g !== L ? g : -1;
}
function tableCells(h, L, P) {      // 표의 칸 목록 번호들(상하좌우로 따라가며)
  var first = enterTable(h, L, P);
  if (first < 0) return [];
  var seen = {}, queue = [first]; seen[first] = true;
  var acts = ['TableRightCell', 'TableLowerCell', 'TableLeftCell', 'TableUpperCell'];
  for (var qi = 0; qi < queue.length && qi < 800; qi++)
    for (var ai = 0; ai < acts.length; ai++) {
      h.SetPos(queue[qi], 0, 0); h.Run(acts[ai]);
      var nl = h.GetPos().list;
      if (nl !== L && nl !== 0 && !seen[nl]) { seen[nl] = true; queue.push(nl); }
    }
  return queue;
}
try {
  var tb = bodyTables(h, f), done = {};
  for (var k = 0; k < tb.length; k++) {
    var cells = tableCells(h, tb[k].list, tb[k].para);
    for (var qi = 0; qi < cells.length; qi++) { if (done[cells[qi]]) continue; done[cells[qi]] = 1; out.cells++; fitList(cells[qi]); }
  }
  try { h.MovePos(2); } catch (e) {}
} catch (e) { out.errs.push(String(e)); }
return JSON.stringify(out);
"""


def apply_cell_fit(driver, log, field: str) -> None:
    """표 칸에서 낱말이 두 줄로 끊기면 그 칸 글자 자간을 줄여 한 줄에 넣는다."""
    try:
        driver.set_script_timeout(180)
        res = json.loads(driver.execute_script(_JS_CELL_FIT, field, CELL_MAX_PCT) or "{}")
    except Exception as ex:
        res = {"errs": [str(ex).splitlines()[0][:120]]}
    if res.get("errs"):
        log(f"⚠️ 표 칸 자간 맞춤을 하지 못했습니다 {res['errs']}")
        return
    fixed = res.get("fixed", [])
    if fixed:
        log(f"✅ 표 칸 자간 맞춤 {len(fixed)}곳: " + ", ".join(f"'{w}' {p:+d}%" for w, p in fixed))
    for w in res.get("failed", []):
        log(f"⚠️ 표 칸 '{w}'은(는) 자간 -{CELL_MAX_PCT}%로도 한 줄에 들어가지 않습니다 — 직접 확인해 주세요.")


# 줄 간격 맞추기(사용자 요청 2026-12-08): 본문 글과 표 안 글 모두 110~160%.
# 한 장에 다 들어가면 160%, 아니면 160→110%로 10씩 줄여 ① 끝까지 ② 붙임 앞까지 ③ 마지막 가·나·다·라 항목까지
# 첫 장에 들어가는 가장 큰 값을 쓴다. 어느 것도 안 되면 110%.
LINE_STEPS = (160, 150, 140, 130, 120, 110)
_JS_PAGE_FIT = r"""
var h = window.HwpCtrl, f = arguments[0], steps = arguments[1], out = {errs: []};
function plen(p) { h.SetPos(0, p, 99999); return h.GetPos().pos; }
function ptext(p) {
  var n = plen(p); if (!n) return '';
  var t = ''; try { h.SelectText(p, 0, p, n); t = String(h.GetTextFile('UNICODE', 'saveblock') || ''); } catch (e) {}
  try { h.Run('Cancel'); } catch (e) {}
  return t.replace(/[\r\n]/g, '');
}
function pageEnd(p) { h.SetPos(0, p, plen(p)); return h.KeyIndicator().prnpageno; }
function shape(v) {
  var a = h.CreateAction('ParagraphShape'), s = a.CreateSet(); a.GetDefault(s);
  s.SetItem('LineSpacingType', 0); s.SetItem('LineSpacing', v); a.Execute(s);
  try { h.Run('Cancel'); } catch (e) {}
}
try {
  h.MoveToField(f, true, true, false); var s0 = h.GetPos();
  h.MoveToField(f, true, false, false); var s1 = h.GetPos();
  var tbl = [], c = h.HeadCtrl;
  while (c) {
    if (String(c.CtrlID) == 'tbl') {
      var ap = c.GetAnchorPos(0);
      if (ap.Item('List') == 0 && ap.Item('Para') >= s0.para && ap.Item('Para') <= s1.para) tbl.push(ap.Item('Para'));
    }
    c = c.Next;
  }
  var att = -1, item = -1;
  for (var p = s0.para; p <= s1.para; p++) {
    var t = ptext(p);
    if (att < 0 && /^\s*붙임(?![과을의이에은])/.test(t)) att = p;
    if (att < 0 && /^\s*[가-하]\./.test(t)) item = p;
  }
  var before = -1;
  if (att > s0.para) { before = att - 1; while (before > s0.para && !ptext(before).replace(/\s/g, '')) before--; }
  var targets = [s1.para]; if (before >= 0) targets.push(before); if (item >= 0) targets.push(item);
  function setAll(v) {
    h.SelectText(s0.para, s0.pos, s1.para, s1.pos); shape(v);
    for (var k = 0; k < tbl.length; k++) {
      h.SetPos(0, tbl[k], 0); h.Run('MoveDown');
      if (h.GetPos().list === 0) continue;
      h.Run('TableCellBlock'); h.Run('TableCellBlockExtend'); h.Run('TableCellBlockExtend'); shape(v);
    }
  }
  var pick = 0, hit = -1;
  for (var ti = 0; ti < targets.length && !pick; ti++) {
    for (var si = 0; si < steps.length; si++) {
      setAll(steps[si]);
      if (pageEnd(targets[ti]) <= 1) { pick = steps[si]; hit = ti; break; }
    }
  }
  if (!pick) { pick = steps[steps.length - 1]; setAll(pick); }
  out.pick = pick; out.hit = hit; out.pages = pageEnd(s1.para); out.tables = tbl.length;
  out.kind = hit < 0 ? '' : (targets[hit] === s1.para ? 'all' : (targets[hit] === before ? 'before' : 'item'));
  try { h.MovePos(2); } catch (e) {}
} catch (e) { out.errs.push(String(e)); }
return JSON.stringify(out);
"""


def apply_page_fit(driver, log, field: str) -> None:
    """본문·표 안 줄 간격을 110~160%로 맞춰 되도록 첫 장에 넣는다."""
    try:
        driver.set_script_timeout(120)
        res = json.loads(driver.execute_script(_JS_PAGE_FIT, field, list(LINE_STEPS)) or "{}")
    except Exception as ex:
        res = {"errs": [str(ex).splitlines()[0][:120]]}
    if res.get("errs"):
        log(f"⚠️ 줄 간격을 맞추지 못했습니다 {res['errs']}")
        return
    v, kind = res.get("pick"), res.get("kind")
    where = {"all": "한 장에 모두", "before": "붙임 앞까지 첫 장에", "item": "마지막 항목까지 첫 장에"}.get(kind)
    if where:
        log(f"✅ 줄 간격 {v}% — {where} 들어갑니다 (전체 {res.get('pages')}쪽)")
    else:
        log(f"⚠️ 줄 간격을 {v}%까지 줄여도 항목이 첫 장에 다 들어가지 않습니다 (전체 {res.get('pages')}쪽)")


def apply_pull_up(driver, log, field: str, pull: bool = True) -> None:
    """빈칸이 벌어진 줄: 자간을 줄여 다음 줄 첫 낱말을 윗줄로 올리고(못 올리면 되돌림),
    그래도 크게 비면(다음 낱말이 아주 길면) 그 낱말 앞부분을 끌어온다. pull=False면 끌어오기만(긴 낱말)."""
    try:
        driver.set_script_timeout(240)
        res = json.loads(driver.execute_script(_JS_PULL_UP, field, PULL_MAX_PCT, pull,
                                               PULL_PROBE, FIT_MAX_PCT) or "{}")
    except Exception as ex:
        res = {"errs": [str(ex).splitlines()[0][:120]]}
    if res.get("errs"):
        log(f"⚠️ 빈칸 줄이기를 하지 못했습니다 {res['errs']}. 빈칸이 큰 줄은 Shift+Alt+N으로 줄여 주세요.")
        return
    pulled = res.get("pulled", [])
    if pulled:
        log(f"✅ 빈칸 줄이기 {len(pulled)}곳(다음 줄 낱말을 윗줄로): "
            + ", ".join(f"'{w}' {p:+d}%" for w, p in pulled))
    split = res.get("split", [])
    if split:
        log(f"✅ 긴 낱말을 나눠 앞부분을 윗줄로 끌어옴 {len(split)}곳: " + ", ".join(f"'{w}'" for w in split))
    for d in res.get("diag", []):
        log(f"⚠️ 빈칸이 넓은 줄을 맞추지 못함: '{d}' — 그 줄을 골라 Alt+Shift+N으로 줄여 주세요.")
    if not pulled and not split and not res.get("diag"):
        log("  (빈칸이 넓은 줄 없음)")


# 자간으로 줄 맞추기: 웹한글은 '글자' 단위로 줄을 나눠 '관리비예 / 치금'처럼 낱말 가운데서 끊는다.
# 어절 단위로 바꾸면 빈칸이 크게 벌어지므로, 끊긴 줄만 골라 자간을 1%씩 줄이거나(낱말을 윗줄로)
# 늘려서(낱말을 아랫줄로) 덜 바꾸는 쪽으로 맞춘다. 줄 번호는 KeyIndicator()로 잰다.
# 본문 누름틀의 바깥 문단(list 0)만 다룬다 — 표 칸은 건드리지 않는다.
FIT_MAX_PCT = 10
_JS_FIT_SPACING = r"""
var h = window.HwpCtrl, field = arguments[0], maxStep = arguments[1] || 10;
var out = {fixed: [], failed: [], errs: []};
var LANG = ['SpacingHangul', 'SpacingLatin', 'SpacingHanja', 'SpacingJapanese', 'SpacingOther', 'SpacingSymbol', 'SpacingUser'];
function lineOf(p, i) { h.SetPos(0, p, i); var k = h.KeyIndicator(); return k.prnpageno * 10000 + k.line; }
function chars(p, n) {
  var c = [];
  for (var i = 0; i < n; i++) {
    var t = '';
    try { h.SelectText(p, i, p, i + 1); t = String(h.GetTextFile('UNICODE', 'saveblock') || ''); } catch (e) {}
    c.push(t.replace(/[\r\n]/g, ''));
  }
  try { h.Run('Cancel'); } catch (e) {}
  return c;
}
function isGap(t) { return !t || /^\s+$/.test(t); }
function spacing(p, a, b, delta) {          // [a, b) 글자의 자간을 delta(%)만큼 바꾼다
  h.SelectText(p, a, p, b);
  var act = h.CreateAction('CharShape'), s = act.CreateSet(); act.GetDefault(s);
  try { s.RemoveItem('TextColor'); } catch (e) {}    // 빨간 글씨(중요한 날짜)를 지키려고 색은 건드리지 않는다
  for (var k = 0; k < LANG.length; k++) { var v = Number(s.Item(LANG[k])) || 0; s.SetItem(LANG[k], v + delta); }
  act.Execute(s);
  try { h.Run('Cancel'); } catch (e) {}
}
function lineStarts(p, n) {
  var st = [0], prev = lineOf(p, 0);
  for (var i = 1; i <= n; i++) { var l = lineOf(p, i); if (l !== prev) { st.push(i); prev = l; } }
  return st;
}
try {
  h.MoveToField(field, true, true, false); var s0 = h.GetPos();
  h.MoveToField(field, true, false, false); var s1 = h.GetPos();
  for (var p = s0.para; p <= s1.para; p++) {
    h.SetPos(0, p, 99999); var n = h.GetPos().pos;
    if (n < 2) continue;
    var c = chars(p, n), skip = {};
    for (var guard = 0; guard < 40; guard++) {
      var st = lineStarts(p, n), bad = -1, li = -1;
      for (var j = 1; j < st.length; j++) {
        var b = st[j];
        if (!skip[b] && !isGap(c[b - 1]) && !isGap(c[b])) { bad = b; li = j; break; }
      }
      if (bad < 0) break;
      var ls = st[li - 1], ws = bad, we = bad;
      while (ws > ls && !isGap(c[ws - 1])) ws--;
      while (we < n && !isGap(c[we])) we++;
      var word = c.slice(ws, we).join(''), lineNo = lineOf(p, ls), done = false;
      for (var k = 1; k <= maxStep && !done; k++) {
        spacing(p, ls, we, -k);                                   // 줄이기: 줄 처음 ~ 낱말 끝
        if (lineOf(p, we - 1) === lineNo) { out.fixed.push([word, -k]); done = true; break; }
        spacing(p, ls, we, k);
        if (ws > ls) {                                            // 늘리기: 줄 처음 ~ 낱말 앞
          spacing(p, ls, ws, k);
          if (lineOf(p, ws) !== lineNo && lineOf(p, ws - 1) === lineNo) { out.fixed.push([word, k]); done = true; break; }
          spacing(p, ls, ws, -k);
        }
      }
      if (!done) { out.failed.push(word); skip[bad] = true; }
    }
  }
  try { h.MovePos(2); } catch (e) {}
} catch (e) { out.errs.push(String(e)); }
return JSON.stringify(out);
"""


def apply_fit_spacing(driver, log, field: str, quiet: bool = False) -> bool:
    """낱말 가운데서 끊긴 줄의 자간을 조절해 낱말이 한 줄에 들어가게 한다. 다 맞췄으면 True.
    quiet: 고칠 곳이 없으면 기록을 남기지 않는다(두 번째 검토)."""
    try:
        driver.set_script_timeout(120)
        res = json.loads(driver.execute_script(_JS_FIT_SPACING, field, FIT_MAX_PCT) or "{}")
    except Exception as ex:
        res = {"errs": [str(ex).splitlines()[0][:120]]}
    fixed, failed, errs = res.get("fixed", []), res.get("failed", []), res.get("errs", [])
    if errs:
        log(f"⚠️ 자간 맞춤을 하지 못했습니다 {errs}. 끊긴 줄을 골라 Alt+Shift+N(좁게)/W(넓게)로 맞춰 주세요.")
        return False
    if fixed:
        log(f"✅ 자간 맞춤 {len(fixed)}곳: " + ", ".join(f"'{w}' {p:+d}%" for w, p in fixed))
    elif not quiet:
        log("✅ 자간 맞춤: 낱말이 끊긴 줄이 없습니다")
    if failed:
        log(f"⚠️ 자간 ±{FIT_MAX_PCT}% 안에서 맞추지 못한 낱말: {', '.join(failed)} — 직접 확인해 주세요.")
    return not failed


_JS_FIELD_HAS = r"""
try { return String(window.HwpCtrl.GetFieldText(arguments[0]) || '').indexOf(arguments[1]) >= 0; }
catch (e) { return null; }
"""


def apply_tab_marks(driver, body_html: str, log, field: str) -> None:
    """붙임 줄의 탭 표식을 진짜 탭으로 바꾼다(1. 2. 3.이 같은 탭 위치에 온다).
    탭 글자로 바꿔 보고, 남아 있으면 한글의 탭 기호 ^t로, 그래도 남으면 빈칸으로 바꾼다."""
    import doc_template as dtpl
    mark = dtpl.TAB_MARK
    if mark not in body_html:
        return
    for repl in ("\t", "^t"):
        driver.execute_script(_JS_REPLACE_MARK, mark, repl)
        left = driver.execute_script(_JS_FIELD_HAS, field, mark)
        if left is False:
            log("✅ 붙임 탭 맞춤")
            return
        if left is None:          # 본문 글을 읽지 못해 확인할 수 없다 — 탭 글자로 바꾼 것으로 둔다
            log("✅ 붙임 탭 맞춤(확인 못 함 — 붙임 열을 한번 봐 주세요)")
            return
    driver.execute_script(_JS_REPLACE_MARK, mark, "    ")
    log("⚠️ 붙임 탭을 넣지 못해 빈칸으로 띄웠습니다. 2. 3. 앞에서 Tab을 눌러 맞춰 주세요.")


# ---------------- 3-1. 문단 여백(내어쓰기) ----------------
# 웹한글은 HTML의 margin-left·text-indent를 제대로 옮기지 못하므로(doc_template.PARA_MARK_RE 참고)
# 본문 문단 앞의 표식 【문단:왼쪽여백:내어쓰기】를 찾아 그 문단에 [문단 모양]을 주고, 표식은 모두 바꾸기로 지운다.
# 선택한 글자를 지우지 않으므로 찾기가 엇나가도 본문이 지워지지 않는다.

_JS_PARA_MARKS = r"""
var h = window.HwpCtrl, marks = arguments[0], out = {per: {}, errs: []};
function pos() { try { return JSON.stringify(h.GetSelectedPos ? h.GetSelectedPos() : h.GetPos()); } catch (e) { return ''; } }
for (var k = 0; k < marks.length; k++) {
  var mk = marks[k][0], left = marks[k][1], ind = marks[k][2], brk = marks[k][3] || 0, lsp = marks[k][4] || 0, n = 0, last = null;
  try {
    h.MovePos(2);                                   // 문서 처음부터 앞으로 찾는다
    for (var i = 0; i < 400; i++) {
      var f = h.CreateAction('RepeatFind'), fs = f.CreateSet(); f.GetDefault(fs);
      fs.SetItem('FindString', mk); fs.SetItem('IgnoreMessage', 1); fs.SetItem('Direction', 0);
      var r = f.Execute(fs);
      if (!r || String(r) === 'false' || String(r) === '0') break;
      var p = pos();
      if (p && p === last) break;                   // 더 찾지 못하고 같은 자리에 머문다
      last = p;
      // 찾은 글자가 정말 이 표식인지 확인한다. (찾기가 실패해도 참을 돌려주면 커서가 문서 첫 문단에 있어
      // 엉뚱한 문단에 문단 모양을 주었다 — '※' 내어쓰기가 '1.'에, '□' 들여쓰기가 '3.'에 들어간 사례)
      var sel = '';
      try { sel = String(h.GetTextFile('UNICODE', 'saveblock') || ''); } catch (e) { sel = ''; }
      if (sel.indexOf(mk) < 0) { out.errs.push(mk + ' 찾은 글자 다름'); break; }
      var a = h.CreateAction('ParagraphShape'), s = a.CreateSet(); a.GetDefault(s);
      s.SetItem('LeftMargin', left); s.SetItem('Indentation', ind);
      if (lsp > 0) { s.SetItem('LineSpacingType', 0); s.SetItem('LineSpacing', lsp); }   // 줄 간격 %(원본 공문 모양)
      s.SetItem('BreakNonLatinWord', brk);            // 줄 나눔 기준 한글 단위: 0 어절(위하/여 방지), 1 글자
      // 최소 공백: 다음 단어가 조금 넘치면 그 줄의 빈칸을 줄여 윗줄로 올린다(양쪽 정렬에서 빈칸이 벌어지지 않게).
      // 사용자가 줄을 드래그해 Shift+Alt+N으로 줄이던 일을 한글이 줄마다 알아서 한다.
      if (!brk) { try { s.SetItem('Condense', 75); } catch (e) {} }   // 75 = 한글 최대(빈칸을 1/4까지 줄여 다음 단어를 올림)
      a.Execute(s);
      // 표식을 바로 지운다 — 같은 표식을 다시 찾거나 다음 표식이 이 문단을 다시 건드리지 않게
      try { h.Run('Delete'); } catch (e) {}
      try { h.Run('Cancel'); } catch (e) {}
      n++;
    }
  } catch (e) { out.errs.push(mk + ' ' + e); }
  out.per[mk] = n;
}
return JSON.stringify(out);
"""


def apply_para_marks(driver, body_html: str, log) -> None:
    """본문의 문단 표식마다 [문단 모양](왼쪽 여백·내어쓰기)을 주고 표식을 지운다.
    문단 모양을 다 주지 못한 표식은 예전처럼 빈칸으로 바꿔 첫 줄 들여쓰기만이라도 살린다."""
    from collections import Counter
    import doc_template as dtpl
    counts = Counter(m.group(0) for m in dtpl.PARA_MARK_RE.finditer(body_html))
    if not counts:
        return
    # [문단 모양]의 여백 값은 1pt = 200 (표식은 1pt = 100이라 2배로 넘긴다)
    marks = [[mk, int(m.group(1)) * 2, int(m.group(2)) * 2, int(m.group(3) or 0), int(m.group(4) or 0)]
             for mk in counts for m in [dtpl.PARA_MARK_RE.fullmatch(mk)]]
    try:
        res = json.loads(driver.execute_script(_JS_PARA_MARKS, marks) or "{}")
    except Exception as ex:
        res = {"per": {}, "errs": [str(ex)]}
    per = res.get("per", {})
    short = 0
    for mk, left, _ind, _brk, _lsp in marks:
        ok = per.get(mk, 0) >= counts[mk] and not res.get("errs")
        # 빈칸 하나 = 반각(6.5pt). 1pt = 100 HWPUNIT
        fallback = "" if ok else " " * round(left / 650)
        short += 0 if ok else counts[mk]
        driver.execute_script(_JS_REPLACE_MARK, mk, fallback)
    if short:
        log(f"⚠️ 문단 {short}곳의 내어쓰기를 넣지 못해 빈칸으로 들여 썼습니다. {res.get('errs', '')}")
    else:
        log(f"✅ 문단 여백(내어쓰기) {sum(counts.values())}곳")


# ---------------- 3-2. 표 글자 모양 ----------------
# HTML로 넣은 표 칸은 '문단 끝' 글자 모양이 기본(함초롬바탕 10pt)이라, 칸 글자를 지우고 새로 적으면
# 함초롬바탕으로 바뀐다. 표 첫 칸의 표식 【표:번호:pt】를 찾아 커서를 그 칸에 두고, 표 전체 칸을
# 블록(F5 세 번)으로 잡아 [글자 모양] 굴림·크기를 준다. 표식은 끝에 모두 지운다.

_JS_TABLE_FONTS = r"""
var h = window.HwpCtrl, marks = arguments[0], face = arguments[1], out = {ok: 0, errs: []};
var FACES = ['Hangul', 'Latin', 'Hanja', 'Japanese', 'Other', 'Symbol', 'User'];
for (var k = 0; k < marks.length; k++) {
  var mk = marks[k][0], pt = marks[k][1];
  try {
    h.MovePos(2);
    var f = h.CreateAction('RepeatFind'), fs = f.CreateSet(); f.GetDefault(fs);
    fs.SetItem('FindString', mk); fs.SetItem('IgnoreMessage', 1); fs.SetItem('Direction', 0);
    var r = f.Execute(fs);
    if (!r || String(r) === 'false' || String(r) === '0') { out.errs.push(mk + ' 못 찾음'); continue; }
    h.Run('Cancel');                                  // 찾은 글자 선택만 풀고 커서는 첫 칸에 둔다
    h.Run('TableCellBlock'); h.Run('TableCellBlockExtend'); h.Run('TableCellBlockExtend');
    var a = h.CreateAction('CharShape'), s = a.CreateSet(); a.GetDefault(s);
    try { s.RemoveItem('TextColor'); } catch (e) {}  // 칸마다 글자 색(빨간 날짜)은 그대로 둔다
    var KEEP = ['Bold', 'Italic', 'UnderlineType', 'UnderlineShape', 'UnderlineColor'];
    for (var j = 0; j < KEEP.length; j++) { try { s.RemoveItem(KEEP[j]); } catch (e) {} }  // 굵게·밑줄도 칸마다 그대로
    for (var i = 0; i < FACES.length; i++) {
      s.SetItem('FaceName' + FACES[i], face); s.SetItem('FontType' + FACES[i], 1);
    }
    if (pt > 0) { s.SetItem('Height', pt * 100); } else { try { s.RemoveItem('Height'); } catch (e) {} }  // 0: 칸마다 정한 크기 그대로
    a.Execute(s);
    h.Run('Cancel');
    out.ok++;
  } catch (e) { out.errs.push(mk + ' ' + e); try { h.Run('Cancel'); } catch (e2) {} }
}
return JSON.stringify(out);
"""


def apply_table_fonts(driver, body_html: str, log) -> None:
    """표마다 모든 칸(문단 끝 포함)의 글자 모양을 굴림·표 글자 크기로 맞추고 표식을 지운다."""
    import doc_template as dtpl
    marks = [[m.group(0), int(m.group(2))] for m in dtpl.TABLE_MARK_RE.finditer(body_html)]
    if not marks:
        return
    try:
        res = json.loads(driver.execute_script(_JS_TABLE_FONTS, marks, dtpl.FONT_FAMILY) or "{}")
    except Exception as ex:
        res = {"ok": 0, "errs": [str(ex)]}
    for mk, _pt in marks:
        driver.execute_script(_JS_REPLACE_MARK, mk, "")
    if res.get("errs"):
        log(f"⚠️ 표 글자 모양을 일부 맞추지 못했습니다({res.get('ok', 0)}/{len(marks)}): {res['errs']}")
    else:
        log(f"✅ 표 글자 모양(굴림) {len(marks)}개")


# ---------------- 4. 문서링크 ----------------
# 본문의 표식 글자를 찾아 선택한 뒤 [문서링크]로 관련 문서를 추가하면 그 자리에 링크가 들어간다
# ("본문의 현재 선택된 위치에 관련근거 링크가 추가 됩니다"). 남은 표식은 지우고,
# 링크를 못 넣으면 표식을 원래 글자(fallback)로 바꾼다.

_JS_FIND_MARK = r"""
var h = window.HwpCtrl, mark = arguments[0];
try {
  h.MovePos(2);                                   // 문서 처음으로
  var act = h.CreateAction('RepeatFind'), set = act.CreateSet(); act.GetDefault(set);
  set.SetItem('FindString', mark); set.SetItem('IgnoreMessage', 1); set.SetItem('Direction', 0);
  var ok = String(act.Execute(set));
  return [ok, JSON.stringify(h.GetSelectedPos ? h.GetSelectedPos() : null)];
} catch (e) { return ['ERR ' + e, '']; }
"""

_JS_REPLACE_MARK = r"""
var h = window.HwpCtrl, mark = arguments[0], text = arguments[1];
try {
  var act = h.CreateAction('AllReplace'), set = act.CreateSet(); act.GetDefault(set);
  set.SetItem('FindString', mark); set.SetItem('ReplaceString', text);
  set.SetItem('IgnoreMessage', 1); set.SetItem('Direction', 2);
  return String(act.Execute(set));
} catch (e) { return 'ERR ' + e; }
"""

_JS_BODY_HAS = r"""
try { return String(window.HwpCtrl.GetFieldText('/pubdoc/body/content') || '').indexOf(arguments[0]) >= 0; }
catch (e) { return null; }
"""

# 제목 칸에 wants가 모두 있고 excludes가 없는 줄 중 prefers(정규식)가 가장 많이 맞는 줄. 같으면 위쪽(최신).
_JS_PICK_ROW = r"""
var wants = arguments[0], excludes = arguments[1], prefers = arguments[2], minScore = arguments[3];
var o = window.DocumentList;
if (!o) return [-2, ''];
var best = -1, bestScore = -1, bestTitle = '';
for (var i = 0; i < o.GetListCount(); i++) {
  for (var c = 0; c < 16; c++) {
    var t; try { t = String(o.GetItemText(i, c)); } catch (e) { break; }
    var ok = true, k;
    for (k = 0; k < wants.length && ok; k++) { if (t.indexOf(wants[k]) < 0) ok = false; }
    for (k = 0; k < excludes.length && ok; k++) { if (t.indexOf(excludes[k]) >= 0) ok = false; }
    if (!ok) continue;
    var score = 0;
    for (k = 0; k < prefers.length; k++) { if (new RegExp(prefers[k]).test(t)) score++; }
    if (score >= minScore && score > bestScore) { best = i; bestScore = score; bestTitle = t; }
    break;
  }
}
return [best, bestTitle];
"""


# 문서번호(등록번호)가 꼭 맞는 줄: 칸 글자가 번호와 같거나, 번호만 적었으면 '…-번호'로 끝나는 줄
_JS_PICK_NO = r"""
var no = arguments[0], o = window.DocumentList;
if (!o) return [-2, ''];
for (var i = 0; i < o.GetListCount(); i++) {
  var hit = false, title = '';
  for (var c = 0; c < 16; c++) {
    var t; try { t = String(o.GetItemText(i, c)).trim(); } catch (e) { break; }
    if (t === no || (no.indexOf('-') < 0 && t.slice(-(no.length + 1)) === '-' + no)) hit = true;
    if (t.length > title.length && t.indexOf('-') < 0 && !/^[0-9]+$/.test(t)) title = t;
  }
  if (hit) return [i, title];
}
return [-1, ''];
"""

# 생산연도 고르기: 지금 해에서 못 찾으면 지난해들에서도 찾는다
_JS_YEARS = r"""
var o = window.CreateYearCombo, r = [];
if (!o) return r;
for (var i = 0; i < o.GetItemCount(); i++) { try { r.push(String(o.GetItemText ? o.GetItemText(i) : o.GetID(i))); } catch (e) { r.push(''); } }
return r;
"""


def _search_rows(driver, link: DocLink, log) -> tuple[int, str]:
    """문서링크 창에서 link를 찾아 (줄 번호, 제목). 못 찾으면 (-1, '')."""
    # 홈넷 등록번호 검색은 번호(숫자)만 받는다('가나관리소-1234'로 찾으면 안 나옴) → 숫자로 찾고 전체 번호로 고른다
    key = re.sub(r"^.*-", "", link.doc_no) if link.doc_no else link.search

    def run_search():
        driver.execute_script("document.getElementById('searchType').value = arguments[1];"
                              "document.getElementById('editSearchCondition').value = arguments[0]; search(1, 1);",
                              key, "docnum" if link.doc_no else "title")
        time.sleep(2)                    # 검색 전 목록이 아니라 새 목록에서 고르도록
        idx, picked, end = -1, "", time.time() + 15
        while time.time() < end and idx < 0:
            time.sleep(0.6)
            msg = _accept_alert(driver)  # '검색 결과가 없습니다' 등
            if msg:
                log(f"  문서링크 메시지: {msg}")
            try:
                if link.doc_no:
                    r = driver.execute_script(_JS_PICK_NO, link.doc_no)
                else:
                    r = driver.execute_script(_JS_PICK_ROW, list(link.title_has), list(link.exclude),
                                              list(link.prefer), link.min_prefer)
            except Exception:            # 목록을 다시 그리는 중
                r = None
            idx, picked = (r[0], r[1]) if isinstance(r, list) and len(r) == 2 else (-1, "")
            if idx == -1 and link.doc_no and time.time() > end - 9:
                break                    # 목록은 떴는데 맞는 번호가 없다
        return idx, picked

    try:
        years = [str(y) for y in driver.execute_script(_JS_YEARS)]
    except Exception:
        years = []
    if link.doc_no and link.year:        # 연도를 적었으면(…-12(2025. 1. 2.)) 그 해 대장에서만 찾는다
        if link.year not in years:
            log(f"  {link.doc_no}: 문서링크 창에 {link.year}년 대장이 없습니다")
            return -1, ""
        driver.execute_script("CreateYearCombo.SetCurSel(arguments[0]);", years.index(link.year))
        return run_search()
    idx, picked = run_search()
    if idx >= 0 or not link.doc_no:
        return idx, picked
    for y in range(1, min(len(years), 4)):   # 문서번호는 지난해 문서일 수도 있다: 생산연도를 바꿔 가며 찾는다
        try:
            driver.execute_script("CreateYearCombo.SetCurSel(arguments[0]);", y)
        except Exception:
            break
        log(f"  {link.doc_no}: 올해 대장에 없어 {years[y]}년 대장에서 찾습니다")
        idx, picked = run_search()
        if idx >= 0:
            return idx, picked
    return -1, ""


def _hwp_mark_exists(driver, mark: str) -> bool | None:
    return driver.execute_script(_JS_BODY_HAS, mark)


def _unlock_secure(driver, password: str, back: str, log, tried: set) -> bool:
    """대장의 보안문서를 고르면 뜨는 '처리암호' 창(또는 화면의 암호 칸·암호 묻는 경고창)에
    홈넷 비밀번호를 넣어 연다. 한 문서에 한 번만 넣는다(틀리면 사람에게 맡긴다). 넣었으면 True."""
    if not password or "pw" in tried:
        return False
    import collector
    st = collector.unlock_pw_window(driver, password, log)      # 따로 뜬 '처리암호' 창
    try:
        driver.switch_to.window(back)
    except Exception:
        pass
    if st:
        tried.add("pw")
        return st == "unlocked"
    if collector.drain_alerts(driver, log, password) == "unlocked":   # 암호 묻는 경고창
        tried.add("pw")
        collector.unlock_field(driver, password, log)
        return True
    if collector.unlock_field(driver, password, log):                 # 화면 안 암호 칸
        tried.add("pw")
        return True
    return False


def insert_doc_link(driver, draft: str, link: DocLink, log, password: str = "") -> None:
    """본문 표식 자리에 [문서링크]로 관련 문서를 넣는다.
    보안문서면 password(홈넷 비밀번호)를 '처리암호' 창에 넣어 연다."""
    tried: set = set()
    from selenium.webdriver.common.action_chains import ActionChains
    from selenium.webdriver.common.by import By

    wanted = f"문서번호 {link.doc_no}" if link.doc_no else " + ".join(link.title_has)

    def restore(reason: str):
        driver.switch_to.window(draft)
        _enter_hwp_frame(driver)
        driver.execute_script(_JS_REPLACE_MARK, link.mark, link.fallback)
        driver.switch_to.default_content()
        raise DraftError(reason)

    driver.switch_to.window(draft)
    _enter_hwp_frame(driver)
    found, sel = driver.execute_script(_JS_FIND_MARK, link.mark)
    if found != "true":
        driver.switch_to.default_content()
        log(f"  (본문에 문서링크 자리가 없어 건너뜁니다: {found})")
        return
    driver.switch_to.default_content()

    before = set(driver.window_handles)
    _click(driver, "#nbutton_BtnRelateAttachLink-button")
    win, end = None, time.time() + 20
    while time.time() < end and not win:
        time.sleep(0.4)
        _accept_alert(driver)            # "본문의 현재 선택된 위치에 … 추가 됩니다"
        new = set(driver.window_handles) - before
        win = new.pop() if new else None
    if not win:
        restore("[문서링크] 창이 열리지 않았습니다.")
    driver.switch_to.window(win)
    _wait(driver, lambda d: d.execute_script(
        "return !!(window.DocumentList && document.getElementById('editSearchCondition') && window.search)"),
        20, "[문서링크] 창이 준비되지 않았습니다.")
    idx, picked = _search_rows(driver, link, log)
    if idx < 0:
        driver.close()
        restore(f"[문서링크]에서 '{wanted}' 문서를 찾지 못했습니다.")
    log(f"  문서링크 고른 문서: {picked}")

    rows = driver.find_elements(By.CSS_SELECTOR, "tbody.yui-dt-data tr")
    if idx < len(rows):   # 제목 칸을 실제로 눌러 줄을 선택한다
        cells = rows[idx].find_elements(By.CSS_SELECTOR, "td")
        target = next((c for c in cells if picked and picked.strip() in (c.text or "")),
                      next((c for c in cells if all(w in (c.text or "") for w in link.title_has)),
                           cells[0] if cells else rows[idx]))
        if link.doc_no:                  # 문서번호 칸을 누른다(제목이 같은 문서가 여럿이어도 정확히)
            target = next((c for c in cells if (c.text or "").strip() == link.doc_no
                           or (c.text or "").strip().endswith("-" + link.doc_no)), target)
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", target)
        ActionChains(driver).move_to_element(target).click(target).perform()
    else:
        driver.execute_script("DocumentList.SetSelectedIndex(arguments[0]); DocumentList_ItemClicked();", idx)
    # 줄을 누르면 문서 정보(AttachList)를 따로 불러온다 — 다 불러온 뒤 [추가]해야 들어간다.
    # 클릭이 안 먹으면 목록 함수로 다시 고르고, 정보가 끝내 비어 있어도 고른 줄이 맞으면 [추가]를 눌러 본다
    def selection(wait: float) -> tuple[bool, bool]:
        selected = loaded = False
        end = time.time() + wait
        while time.time() < end:
            if _unlock_secure(driver, password, win, log, tried):
                end = max(end, time.time() + 10)    # 비밀번호를 넣은 뒤 문서 정보를 충분히 기다린다
            msg = _accept_alert(driver)
            if msg:
                log(f"  문서링크 메시지: {msg}")
            try:
                selected, loaded = driver.execute_script(
                    "return [DocumentList.GetSelectedIndex() === arguments[0], AttachList.GetListCount() > 0];", idx)
            except Exception:
                pass
            if selected and loaded:
                break
            time.sleep(0.5)
        return selected, loaded

    selected, loaded = selection(8)
    if not loaded:
        driver.execute_script("DocumentList.SetSelectedIndex(arguments[0]); DocumentList_ItemClicked();", idx)
        selected, loaded = selection(10)
    if not selected:
        _save_probe(driver, "doclink_probe.html")
        driver.close()
        restore("[문서링크]에서 고른 문서를 선택하지 못했습니다.")
    if not loaded:
        log("  (고른 문서의 정보 목록이 비어 있지만 [추가]를 눌러 봅니다)")
    time.sleep(1)
    for attempt in range(2):             # [추가] 후 창이 닫혀야 본문에 들어간 것. 안 닫히면 한 번 더
        if win not in driver.window_handles:
            break
        driver.switch_to.window(win)
        _click(driver, "#nbutton_btnRelateOk-button")
        end = time.time() + (15 if attempt == 0 else 20)
        while time.time() < end and win in driver.window_handles:
            if _unlock_secure(driver, password, win, log, tried):
                end = max(end, time.time() + 10)
            msg = _accept_alert(driver)
            if msg:
                log(f"  문서링크 메시지: {msg}")
            time.sleep(0.4)
    if win in driver.window_handles:
        driver.switch_to.window(win)
        _save_probe(driver, "doclink_probe.html")
        driver.close()
        restore("[문서링크] 창이 닫히지 않았습니다(추가되지 않음).")

    # [추가] 후 창이 닫혔으면 선택해 둔 표식 자리에 링크가 들어간 것. 표식이 남아 있으면 지운다
    driver.switch_to.window(draft)
    _enter_hwp_frame(driver)
    time.sleep(1)
    if _hwp_mark_exists(driver, link.mark):
        driver.execute_script(_JS_REPLACE_MARK, link.mark, "")
    driver.switch_to.default_content()
    log(f"✅ 문서링크: {wanted}")


# ---------------- 전체 ----------------

LINK_MARK = "⟦문서링크⟧"


@dataclass
class DocLink:
    """본문의 표식(mark) 자리에 [문서링크]로 넣을 관련 문서."""
    search: str                 # 문서링크 창 문서제목 검색어(예: '34차')
    title_has: tuple            # 고를 문서 제목에 모두 들어 있어야 할 글자(예: ('입주자격심사 결과', '34차'))
    fallback: str               # 링크를 못 넣으면 표식 대신 넣을 글자(미리보기 글자)
    mark: str = LINK_MARK       # 본문 표식. 한 안에 링크가 여럿이면 서로 달라야 한다
    exclude: tuple = ()         # 제목에 이 글자가 있으면 고르지 않는다
    prefer: tuple = ()          # 제목에 맞을수록 먼저 고르는 정규식(예: 차수, 월)
    min_prefer: int = 0         # prefer 중 최소 몇 개가 맞아야 고르는지
    doc_no: str = ""            # 문서번호(등록번호, 예: '가나관리소-1234' 또는 '1234'). 있으면 번호로 찾는다
    year: str = ""              # 문서번호의 생산연도(예: '2025'). 비우면 올해부터 3년 전까지 찾는다


@dataclass
class DraftPart:
    """한 안(1안, 2안 …)에 넣을 내용."""
    info: DocInfo
    receiver: str               # '' 또는 '내부결재'면 수신자 없음
    body_html: str
    upload_path: str = ""       # 수신자 엑셀(수기입력 [업로드])
    doc_links: list = field(default_factory=list)   # 본문에 넣을 관련 문서 링크(본문의 각 표식 자리)
    external_receiver: bool = False   # 수신자를 외부유통문서 트리에서 찾아 넣는다
    fit_spacing: bool = False   # [올바른 문서 만들기]: 낱말이 끊긴 줄의 자간을 맞춘다
    attachments: list = field(default_factory=list)  # 이 안에 [첨부]로 올릴 파일 경로들


TAB_LI = "#tabHead li"


ATTACH_DLG = "nfileattachdlg"        # 툴바 [첨부]가 여는 '파일첨부' 창 주소


def _attach_count(driver) -> int:
    try:
        return int(driver.execute_script(
            "var e=document.getElementById('totalFileCount');return e?parseInt(e.innerText||'0',10)||0:-1;"))
    except Exception:
        return -1


def _select_attach_tab(driver, subcase: int, timeout: float = 15) -> bool:
    """'파일첨부' 창 위쪽의 안 탭(NFileAttachTab)에서 subcase(0=1안) 탭을 고른다. 고르지 않으면 1안에 붙는다."""
    js = ("var t=window.NFileAttachTab;if(!t||!(t.size>arguments[0]))return -1;"
          "t.changeEventTab(arguments[0],true,true);return t.getSelect();")
    end = time.time() + timeout
    while time.time() < end:
        try:
            if driver.execute_script(js, subcase) == subcase:
                return True
        except Exception:
            pass
        time.sleep(0.5)
    return False


def attach_files(driver, draft: str, paths: list[str], log, timeout: float = 90, subcase: int = 0) -> list[str]:
    """기안창 툴바 [첨부] → '파일첨부' 창 [첨부추가]로 파일을 올리고 [확인]으로 닫는다(사람이 하는 순서 그대로).
    [첨부추가]는 숨은 파일 칸 #attachFileObj를 누르므로 그 칸에 파일 경로를 넣는다.
    '총파일 개수'가 늘면 올라간 것으로 본다. 못 올린 파일 경로들을 돌려준다."""
    from selenium.webdriver.common.by import By
    driver.switch_to.window(draft)
    driver.switch_to.default_content()
    before = set(driver.window_handles)
    try:
        _click(driver, "#nbutton_BtnAttach-button")
        dlg = _switch_new_window(driver, before, title_part="파일첨부", url_part=ATTACH_DLG, timeout=20)
        _wait(driver, lambda d: d.find_elements(By.ID, "attachFileObj"), 20, "[첨부추가] 파일 칸을 찾지 못했습니다.")
        if subcase and not _select_attach_tab(driver, subcase):
            raise DraftError(f"파일첨부 창에서 {subcase + 1}안 탭을 고르지 못했습니다.")
        if subcase:
            log(f"  파일첨부: {subcase + 1}안 탭 선택")
    except Exception as ex:
        log(f"⚠️ [첨부] 창을 열지 못했습니다: {str(ex).splitlines()[0][:80]}")
        try:                       # 열린 채 남은 파일첨부 창은 닫는다(엉뚱한 안에 붙지 않게)
            for h in set(driver.window_handles) - before:
                driver.switch_to.window(h)
                driver.close()
        except Exception:
            pass
        driver.switch_to.window(draft)
        return list(paths)
    failed = []
    for path in paths:
        name = os.path.basename(path)
        try:
            driver.switch_to.window(dlg)
            n0 = _attach_count(driver)
            driver.find_element(By.ID, "attachFileObj").send_keys(os.path.abspath(path))
            end = time.time() + timeout
            while time.time() < end:
                msg = _accept_alert(driver)
                if msg:
                    log(f"  첨부 메시지: {msg}")
                if _attach_count(driver) > max(n0, 0):
                    log(f"✅ 첨부추가: {name}")
                    break
                time.sleep(0.5)
            else:
                raise DraftError("파일첨부 창의 '총파일 개수'가 늘지 않았습니다.")
        except Exception as ex:
            log(f"⚠️ 첨부 자동 올리기 실패({name}): {str(ex).splitlines()[0][:80]}")
            failed.append(path)
    # [확인]으로 창을 닫아 기안에 붙인다
    try:
        driver.switch_to.window(dlg)
        _click(driver, "#nbutton_BtnOK-button")
        end = time.time() + 20
        while time.time() < end and dlg in driver.window_handles:
            msg = _accept_alert(driver)
            if msg:
                log(f"  첨부 메시지: {msg}")
            time.sleep(0.4)
        if dlg in driver.window_handles:
            log("⚠️ 파일첨부 창이 닫히지 않았습니다. [확인]을 직접 눌러 주세요.")
    except Exception as ex:
        log(f"⚠️ 파일첨부 창 [확인] 실패: {str(ex).splitlines()[0][:80]}")
    driver.switch_to.window(draft)
    driver.switch_to.default_content()
    return failed


def add_subcase(driver, draft: str, log) -> int:
    """[안추가]로 새 안을 만든다. 새 안의 번호(1부터)를 돌려준다."""
    from selenium.webdriver.common.by import By
    driver.switch_to.window(draft)
    driver.switch_to.default_content()
    n0 = len(driver.find_elements(By.CSS_SELECTOR, TAB_LI))
    _click(driver, "#nbutton_BtnAddSubcase-button")
    end = time.time() + 30
    while time.time() < end:
        msg = _accept_alert(driver)
        if msg:
            log(f"  안추가 메시지: {msg}")
        try:
            driver.switch_to.window(draft)
            driver.switch_to.default_content()
            n = len(driver.find_elements(By.CSS_SELECTOR, TAB_LI))
        except Exception:
            n = n0
        if n > n0:
            log(f"✅ 안추가: {n}안")
            return n
        time.sleep(0.5)
    raise DraftError("[안추가]를 눌렀지만 새 안이 생기지 않았습니다.")


def create_draft(driver, info: DocInfo, receiver: str, body_html: str, log=print,
                 notify=None, upload_path: str = "") -> list[str]:
    """안이 하나인 표준기안문. create_drafts 참고."""
    return create_drafts(driver, [DraftPart(info, receiver, body_html, upload_path)], log, notify)


def create_drafts(driver, parts: list[DraftPart], log=print, notify=None, password: str = "") -> list[str]:
    """표준기안문에 안마다 제목·수신자·본문을 채운다. 2안부터는 [안추가]로 만든다. 상신은 하지 않는다.

    자동으로 못 한 부분은 사용자에게 맡기고(notify) 결재정보 [확인]을 기다린다.
    돌려주는 값은 사용자가 마저 할 일 목록. password: 문서링크로 보안문서를 열 때 넣을 홈넷 비밀번호.
    """
    todo: list[str] = []
    attached = False
    draft = open_form(driver, log)
    for i, part in enumerate(parts):
        name = f"{i + 1}안 " if len(parts) > 1 else ""
        if i:
            add_subcase(driver, draft, log)
        if len(parts) > 1:
            log(f"── {i + 1}안: {part.info.title}")
        docinfo = find_or_open_docinfo(driver, draft, log)
        _apply_docinfo(driver, docinfo, part, log, notify, subcase=i)
        time.sleep(2)   # 본문 문서가 서식에 반영될 시간
        if not insert_body(driver, draft, part.body_html, log, subcase=i, fit_spacing=part.fit_spacing):
            todo.append(f"{name}본문: [브라우저로 미리보기]의 본문(표 포함)을 복사해 붙여 넣기")
        else:
            from selenium.common.exceptions import WebDriverException
            for link in part.doc_links:
                try:
                    insert_doc_link(driver, draft, link, log, password)
                except (DraftError, WebDriverException) as ex:
                    if draft not in driver.window_handles:
                        raise DraftError("기안 창이 닫혔습니다. 홈넷 화면에서 이어서 작성해 주세요.") from None
                    msg = str(ex) if isinstance(ex, DraftError) else str(ex).splitlines()[0][:80]
                    log(f"⚠️ 문서링크 자동 추가 실패: {msg}")
                    driver.switch_to.window(draft)
                    how = (f"등록번호 '{link.doc_no}' 검색" if link.doc_no else
                           f"'{link.search}' 검색 → '{' + '.join(link.title_has)}'")
                    todo.append(f"{name}문서링크: 본문의 '{link.fallback}'을 선택하고 [문서링크]에서 "
                                f"{how} 문서 [추가]")
            if part.doc_links and draft in driver.window_handles:   # 링크 글자가 들어가 줄이 바뀌었으면 다시 맞춘다
                log("문서링크를 넣은 뒤 빈칸이 넓은 줄을 다시 맞춥니다…")
                import doc_template as _dt
                refit_body(driver, draft, log, subcase=i, sizes=_dt.table_font_sizes(part.body_html)
                           if _dt.is_hangul(part.body_html) else None)
        if part.attachments:      # 본문을 넣은 뒤, 이 안이 보이는 동안 오른쪽 '첨부파일'에 올린다
            left = attach_files(driver, draft, part.attachments, log, subcase=i)   # 그 안 탭에, '모든안에 적용?'은 [취소]
            attached = attached or len(left) < len(part.attachments)
            for p in left:
                todo.append(f"{name}첨부: [첨부]→[추가]로 '{os.path.basename(p)}' 올리기 (파일 위치: {os.path.dirname(p)})")
    todo.append("붙임 파일이 있으면 [첨부]로 올리기" if not attached else
                "첨부파일 목록에서 붙임 파일 이름·순서 확인")
    todo.append("내용을 확인한 뒤 [결재올림](상신)은 직접 누르기")
    return todo


def _apply_docinfo(driver, docinfo: str, part: DraftPart, log, notify, subcase: int = 0) -> None:
    """결재정보 창: 제목·공개여부 → 수신자 → 편철 → [확인]. 못 한 것은 사람에게 맡기고 기다린다."""
    info, receiver, upload_path = part.info, part.receiver, part.upload_path
    fill_docinfo(driver, docinfo, info, log, subcase)

    from selenium.common.exceptions import WebDriverException
    steps = []
    if upload_path or (receiver and receiver != "내부결재"):
        try:
            set_receiver(driver, docinfo, receiver, log, upload_path, subcase, part.external_receiver)
        except (DraftError, WebDriverException) as ex:   # 창이 닫힌 경우 등도 사람에게 맡긴다
            msg = str(ex) if isinstance(ex, DraftError) else f"{type(ex).__name__}: {str(ex).splitlines()[0][:80]}"
            log(f"⚠️ 수신자 자동 입력 실패: {msg}")
            if docinfo not in driver.window_handles:
                raise DraftError("결재정보 창이 닫혔습니다. 홈넷 화면에서 이어서 작성해 주세요.") from None
            _close_sancline(driver, docinfo)
            if part.external_receiver:
                steps.append(f"결재선 [설정] → 수신자 탭 → 외부유통문서 → {EXTERNAL_REGION} 펼치기 → '{external_target(receiver)}' 선택 → [추가>>]")
            else:
                steps.append(f"결재선 [설정] → 수신자 탭{f' → {subcase + 1}안' if subcase else ''} → 수기입력 → [업로드]: {upload_path}"
                             if upload_path else
                             f"결재선 [설정] → 수신자 탭 → 수기입력: {hand_receiver_text(receiver)}")
    if info.binder:
        try:
            set_binder(driver, docinfo, info.binder, log)
        except DraftError as ex:
            log(f"⚠️ 편철 자동 선택 실패: {ex}")
            steps.append(f"편철 [설정] → '{info.binder}' 선택")

    if steps or not submit_docinfo(driver, docinfo, log):
        if not steps:
            steps.append("결재정보 창의 안내 메시지 확인(필수 항목 등)")
        msg = ("브라우저의 결재정보 창에서 아래를 직접 한 뒤 [확인]을 눌러 주세요.\n\n"
               + "\n".join(f"• {s}" for s in steps)
               + "\n\n[확인]을 누르면 본문 넣기를 이어서 자동으로 합니다.")
        for s in steps:
            log(f"  ▶ {s}")
        if notify:
            notify(msg)
        wait_window_closed(driver, docinfo, 15 * 60, log)
        log("✅ 결재정보 확인됨")
