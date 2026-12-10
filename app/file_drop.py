"""파일 끌어다 놓기(사용자 요청 2026-12-10, 홈넷 파일첨부 창의 '마우스로 끌어서 넣기'처럼).

KODAS 창(본 창·보조 창 모두)에 탐색기에서 파일을 끌어다 놓으면, 놓은 자리에서 가장 가까운
'…넣기 / …업로드 / 첨부…' 버튼을 찾아 누른 것처럼 처리한다. 그 버튼이 여는 파일 고르기 창
(filedialog.askopenfilename(s)) 대신 놓은 파일이 바로 들어간다 — 각 기능의 확인·처리 코드는 그대로 쓴다.
고르기 창의 파일 종류(filetypes)와 맞지 않으면 안내만 하고 넣지 않는다.

윈도 전용: 창(wrapper)에 DragAcceptFiles + SetWindowSubclass 로 WM_DROPFILES를 받는다.
"""
import ctypes
import fnmatch
import os
import sys
import tkinter as tk
from ctypes import wintypes
from tkinter import filedialog, messagebox, ttk

KEYWORDS = ("넣기", "업로드", "첨부")
WM_DROPFILES = 0x0233
_pending: list | None = None
_hooked: dict = {}           # hwnd → 콜백(가비지 수집 방지)
_installed = False

if sys.platform == "win32":
    LRESULT = ctypes.c_ssize_t
    SUBCLASSPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t,
                                      ctypes.c_size_t, ctypes.c_size_t)
    _shell = ctypes.windll.shell32
    _user = ctypes.windll.user32
    _comctl = ctypes.windll.comctl32
    _shell.DragQueryFileW.argtypes = (ctypes.c_void_p, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT)
    _shell.DragQueryFileW.restype = wintypes.UINT
    _shell.DragFinish.argtypes = (ctypes.c_void_p,)
    _shell.DragAcceptFiles.argtypes = (wintypes.HWND, wintypes.BOOL)
    _comctl.SetWindowSubclass.argtypes = (wintypes.HWND, SUBCLASSPROC, ctypes.c_size_t, ctypes.c_size_t)
    _comctl.DefSubclassProc.argtypes = (wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t)
    _comctl.DefSubclassProc.restype = LRESULT
    _user.ChangeWindowMessageFilterEx.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.DWORD, ctypes.c_void_p)


# ---------------- 파일 고르기 창 바꿔치기 ----------------
def _patterns(kw) -> list[str]:
    out = []
    for item in kw.get("filetypes") or ():
        pat = item[1] if isinstance(item, (tuple, list)) and len(item) > 1 else ""
        out += pat.split() if isinstance(pat, str) else list(pat)
    return out


def _fits(path: str, pats: list[str]) -> bool:
    if not pats or any(p in ("*", "*.*") for p in pats):
        return True
    name = os.path.basename(path).lower()
    return any(fnmatch.fnmatch(name, p.lower()) for p in pats)


def _take(kw, many: bool):
    global _pending
    files, _pending = _pending, None
    pats = _patterns(kw)
    good = [f for f in files if _fits(f, pats)]
    if not good:
        kinds = ", ".join(sorted({p.lstrip("*") for p in pats})) or "알맞은"
        messagebox.showwarning("파일 끌어다 놓기", f"여기에는 {kinds} 파일만 넣을 수 있습니다.\n"
                               f"놓은 파일: {os.path.basename(files[0])}", parent=kw.get("parent"))
        return () if many else ""
    return tuple(good) if many else good[0]


def _wrap(orig, many: bool):
    def ask(*a, **kw):
        if _pending:
            return _take(kw, many)
        return orig(*a, **kw)
    ask._kodas_drop = True
    return ask


def _patch_dialogs():
    for name, many in (("askopenfilename", False), ("askopenfilenames", True)):
        f = getattr(filedialog, name)
        if not getattr(f, "_kodas_drop", False):
            setattr(filedialog, name, _wrap(f, many))


# ---------------- 놓은 자리에서 버튼 찾기 ----------------
def _is_target(w) -> bool:
    if not isinstance(w, (tk.Button, ttk.Button)):
        return False
    try:
        text = str(w.cget("text"))
        return any(k in text for k in KEYWORDS) and str(w.cget("state")) != "disabled" and w.winfo_ismapped()
    except tk.TclError:
        return False


def find_button(w):
    """놓은 위젯에서 위로 올라가며, 그 단계의 자식 중 '넣기·업로드·첨부' 버튼(처음 것)을 찾는다."""
    while w is not None:
        if _is_target(w):
            return w
        for c in w.winfo_children():
            if _is_target(c):
                return c
            for g in c.winfo_children():          # 한 줄(bar) 안 버튼까지
                if _is_target(g):
                    return g
        if isinstance(w, (tk.Tk, tk.Toplevel)):
            return None
        w = w.master
    return None


def drop(widget, files: list[str]) -> bool:
    """files를 widget 자리에 놓은 것처럼 처리. 버튼을 찾으면 True."""
    global _pending
    btn = find_button(widget)
    if btn is None or not files:
        return False
    _pending = list(files)
    try:
        btn.invoke()
    finally:
        _pending = None
    return True


# ---------------- 윈도 끌어다 놓기 받기 ----------------
def _files(hdrop) -> list[str]:
    n = _shell.DragQueryFileW(hdrop, 0xFFFFFFFF, None, 0)
    out = []
    for i in range(n):
        size = _shell.DragQueryFileW(hdrop, i, None, 0) + 1
        buf = ctypes.create_unicode_buffer(size)
        _shell.DragQueryFileW(hdrop, i, buf, size)
        out.append(buf.value)
    return out


def _hook(top):
    try:
        hwnd = int(top.wm_frame(), 16)
    except (tk.TclError, ValueError):
        return
    old = _hooked.get(hwnd)
    if not hwnd or (old is not None and old[1] is top):
        return

    def proc(h, msg, wp, lp, _id, _data):
        # 여기서 Tk를 부르면 안 된다(Tcl 이벤트 고리 안이라 파이썬이 멈춤) → 대기열에 넣고 _poll이 꺼낸다
        if msg == WM_DROPFILES:
            files = _files(ctypes.c_void_p(wp))
            _shell.DragFinish(ctypes.c_void_p(wp))
            pt = wintypes.POINT()
            _user.GetCursorPos(ctypes.byref(pt))
            _queue.append((top, pt.x, pt.y, files))
            return 0
        return _comctl.DefSubclassProc(h, msg, wp, lp)
    cb = SUBCLASSPROC(proc)
    _hooked[hwnd] = (cb, top)
    _comctl.SetWindowSubclass(hwnd, cb, 0xD0D0, 0)
    for m in (WM_DROPFILES, 0x004A, 0x0049):        # 관리자 권한으로 켜져도 탐색기에서 놓을 수 있게
        _user.ChangeWindowMessageFilterEx(hwnd, m, 1, None)
    _shell.DragAcceptFiles(hwnd, True)


_queue: list = []


def _poll(root):
    while _queue:
        top, x, y, files = _queue.pop(0)
        try:
            if top.winfo_exists():
                _on_drop(top, x, y, files)
        except Exception as ex:
            print("파일 끌어다 놓기 처리 실패:", ex)
    root.after(150, lambda: _poll(root))


def _on_drop(top, x, y, files):
    w = top.winfo_containing(x, y) or top
    if not drop(w, files):
        messagebox.showinfo("파일 끌어다 놓기", "여기에는 파일을 넣을 곳이 없습니다.\n"
                            "'… 넣기' 버튼이 있는 줄에 놓아 주세요.", parent=top)


def install(root):
    """본 창과 이후 열리는 모든 보조 창에 끌어다 놓기를 켠다(한 번만)."""
    global _installed
    if _installed or sys.platform != "win32":
        return
    _installed = True
    _patch_dialogs()
    root.after_idle(lambda: _hook(root))
    root.after(150, lambda: _poll(root))
    root.bind_class("Toplevel", "<Map>", lambda e: e.widget.after_idle(lambda: _hook(e.widget))
                    if isinstance(e.widget, tk.Toplevel) else None, add="+")
