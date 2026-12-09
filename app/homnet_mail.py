"""홈넷 사내메일 보내기(건의사항 제출, 사용자 요청 2026-12-09).

홈넷 → 사내메일(전자우편) → [편지쓰기] 창(gw.kohom.or.kr/nanum/cflow/mail/mail_write.jsp)에서
받는사람(ReceiverLabel)에 이름을 넣고 홈넷 자동완성(SelectAutoReceiverBySend)으로 사람을 정한다.
동명이인·겸직이면 목록(ReceiverList)이 뜨므로 사번(Uxxxxxxx)이 같은 줄을 누른다.
제목(TitleInput)·본문(CKEditor)을 넣고 [보내기](DoSend) → '보내시겠습니까?' 확인.
"""
import html
import time

MAIL_URL = "https://homnet.kohom.or.kr/linkage/direct/gwLinkageGwMenus.jstl?target=mail_recv"

# 건의사항 받는 분: 분야 → (이름, 홈넷 사번). 사번은 동명이인·겸직 목록에서 고를 때 쓴다.
SUGGEST_TO = {
    "임대": ("오영철", "U0044937"),
    "시설": ("김경훈", "U0048538"),
    "주거복지": ("이동욱", "U0045544"),
    "주택관리": ("최문원", "U0044274"),
    "기타": ("오영철", "U0044937"),
}


class MailError(Exception):
    pass


def _accept_alerts(driver, wait: float = 0.0) -> list:
    msgs, end = [], time.time() + wait
    while True:
        try:
            a = driver.switch_to.alert
            msgs.append(a.text)
            a.accept()
            continue
        except Exception:
            pass
        if time.time() >= end:
            return msgs
        time.sleep(0.3)


def _open_write(driver, log) -> str:
    from selenium.webdriver.common.by import By
    home = driver.current_window_handle
    driver.get(MAIL_URL)
    end = time.time() + 30
    while time.time() < end:
        try:
            driver.switch_to.default_content()
            driver.switch_to.frame("linkageIframe")
            btn = driver.find_elements(By.XPATH, "//*[normalize-space(text())='편지쓰기']")
            if btn:
                break
        except Exception:
            pass
        time.sleep(1)
    else:
        raise MailError("사내메일 화면이 열리지 않았습니다.")
    before = set(driver.window_handles)
    driver.execute_script("arguments[0].click();", btn[0])
    end = time.time() + 20
    while time.time() < end:
        new = set(driver.window_handles) - before
        if new:
            win = new.pop()
            driver.switch_to.window(win)
            break
        time.sleep(0.5)
    else:
        raise MailError("[편지쓰기] 창이 열리지 않았습니다.")
    end = time.time() + 30
    while time.time() < end:
        try:
            if driver.execute_script("return window.g_LoadCompleted === true && !!document.getElementById('TitleInput')"
                                     " && !!(window.CKEDITOR && Object.keys(CKEDITOR.instances).length);"):
                log("  편지쓰기 창 열림")
                return home
        except Exception:
            pass
        time.sleep(0.5)
    raise MailError("[편지쓰기] 창이 준비되지 않았습니다.")


def _set_receiver(driver, name: str, uid: str, log) -> None:
    driver.execute_script("var e=document.getElementById('ReceiverLabel'); e.value=arguments[0];"
                          "SelectAutoReceiverBySend(e);", name)
    end = time.time() + 15
    while time.time() < end:
        _accept_alerts(driver)
        st = driver.execute_script("""
            var l=document.getElementById('ReceiverList'); var shown=l && l.style.display=='block';
            var rows=[]; if (shown) l.querySelectorAll('div[id^=searchUserList_]').forEach(function(d){ rows.push([d.id, d.innerText]); });
            return {shown: shown, rows: rows, label: document.getElementById('ReceiverLabel').value,
                    picked: !!(window.jsonRecv && jsonRecv[arguments[0]])};""", name)
        if st["picked"] and not st["shown"]:
            log(f"  받는사람: {name}")
            return
        if st["shown"] and st["rows"]:
            row = next((r for r in st["rows"] if f"({uid})" in r[1]), None)
            if row is None:
                raise MailError(f"받는사람 '{name}'({uid})을 홈넷 목록에서 찾지 못했습니다: "
                                + " / ".join(r[1] for r in st["rows"]))
            driver.execute_script("var d=document.getElementById(arguments[0]);"
                                  "['mouseover','mousedown','mouseup','click'].forEach(function(t){"
                                  "d.dispatchEvent(new MouseEvent(t,{bubbles:true}));});", row[0])
            time.sleep(1)
            continue
        time.sleep(0.5)
    raise MailError(f"받는사람 '{name}'을(를) 정하지 못했습니다.")


def _attach(driver, win: str, paths: list, log) -> None:
    """편지쓰기 [첨부] → '파일첨부' 창의 숨은 파일 칸(#attachFile)에 경로를 넣고 [확인]."""
    import os
    from selenium.webdriver.common.by import By
    before = set(driver.window_handles)
    driver.execute_script("setTimeout(function(){ SelectAttach(); }, 10);")
    end = time.time() + 20
    dlg = None
    while time.time() < end and dlg is None:
        new = set(driver.window_handles) - before
        dlg = new.pop() if new else None
        time.sleep(0.5)
    if dlg is None:
        raise MailError("[첨부] 창이 열리지 않았습니다.")
    driver.switch_to.window(dlg)
    end = time.time() + 20
    while time.time() < end and not driver.find_elements(By.ID, "attachFile"):
        time.sleep(0.5)
    for path in paths:
        name = os.path.basename(path)
        driver.find_element(By.ID, "attachFile").send_keys(os.path.abspath(path))
        end = time.time() + 90
        while time.time() < end:
            for m in _accept_alerts(driver):
                log(f"  첨부 메시지: {m}")
            if name in (driver.execute_script("return document.body.innerText") or ""):
                log(f"  첨부: {name}")
                break
            time.sleep(0.5)
        else:
            raise MailError(f"첨부파일 '{name}'을(를) 올리지 못했습니다.")
    # 목록에 이름이 보인 뒤에도 서버로 올라가는 데 시간이 걸린다(바로 [확인]하면 메일에 안 붙었다)
    mb = sum(os.path.getsize(p) for p in paths) / 1_000_000
    time.sleep(3 + min(30, mb * 2))
    driver.execute_script("document.getElementById('nbutton_BtnOK-button').click();")
    end = time.time() + 20
    while time.time() < end and dlg in driver.window_handles:
        _accept_alerts(driver)
        time.sleep(0.4)
    driver.switch_to.window(win)
    end, label = time.time() + 10, ""
    while time.time() < end:
        label = driver.execute_script("return document.getElementById('AttachLabel').value") or ""
        if all(os.path.basename(p) in label for p in paths):
            break
        time.sleep(0.5)
    missing = [os.path.basename(p) for p in paths if os.path.basename(p) not in label]
    if missing:
        raise MailError("첨부파일이 메일에 붙지 않았습니다: " + ", ".join(missing))


def send_mail(driver, name: str, uid: str, title: str, body: str, log=print, attachments=()) -> None:
    """홈넷 사내메일 한 통을 보낸다. body는 글(줄바꿈 그대로), attachments는 첨부할 파일 경로들."""
    home = _open_write(driver, log)
    win = driver.current_window_handle
    try:
        _set_receiver(driver, name, uid, log)
        if attachments:
            _attach(driver, win, list(attachments), log)
        content = "<p>" + "<br>".join(html.escape(x) for x in body.splitlines()) + "</p>"
        driver.execute_script("document.getElementById('TitleInput').value = arguments[0];"
                              "var k = Object.keys(CKEDITOR.instances)[0]; CKEDITOR.instances[k].setData(arguments[1]);",
                              title, content)
        time.sleep(1)
        driver.execute_script("setTimeout(function(){ DoSend(); }, 10);")
        end = time.time() + 40
        said = []
        while time.time() < end:
            said += _accept_alerts(driver)        # '보내시겠습니까?' 확인 · 보냄 알림
            if win not in driver.window_handles:
                break
            try:
                driver.switch_to.window(win)
                if driver.execute_script("return window.g_bMailSended === true;"):
                    break
            except Exception:
                break
            time.sleep(0.5)
        else:
            raise MailError("메일 보내기가 끝나지 않았습니다" + (f" ({' / '.join(said)})" if said else "") + ".")
        log(f"✅ 사내메일 보냄: {name} — {title}")
    finally:
        try:
            _accept_alerts(driver, 1)
            if win in driver.window_handles:
                driver.switch_to.window(win)
                driver.close()
        except Exception:
            pass
        try:
            driver.switch_to.window(home)
        except Exception:
            pass
