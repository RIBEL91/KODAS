"""처음 시작할 때·[사용 방법]에서 보여 주는 튜토리얼(기능마다 화면을 직접 열고, 설명할 자리를 차례로 강조).

KODAS 창(또는 자격검증 기록 같은 보조 창) 위에 어두운 반투명 창을 덮고, 설명하는 자리만 구멍(투명)을
뚫어 밝게 보여 준다. 옆에 설명 카드(기능 이름 · 단계 n/N · 이전 · 다음 · 건너뛰기)를 띄운다.
Esc = 닫기, ←/→·Enter = 이전/다음.

단계 = dict(part=기능 이름, title=제목, text=설명, box=자리 찾기 함수 → 화면 좌표 (x0, y0, x1, y1) 또는 None,
           go=이 단계를 보여 주기 전에 부를 함수(화면 열기 등), over=덮을 창을 돌려주는 함수(없으면 KODAS 창),
           legend=[(글자, 색)] 색 안내 줄)

설명하는 창을 맨 앞으로 올리고(열려 있던 다른 창은 잠깐 숨겼다가 끝나면 되돌린다) 나머지는 제목줄·메뉴까지
눌리지 않게 막는다 — [다음]·[이전]·[건너뛰기]만 눌린다(사용자 요청 2026-12-03). interact=True인 단계(단지기본정보
입력)만 강조한 자리에 적을 수 있다.

막아 둔 채 카드가 안 보이면 아무것도 눌리지 않아 멈춘 것처럼 된다(다른 PC에서 생김, 2026-12-04). 그래서
Esc는 창이 막혀 있어도 키보드를 직접 보고 알아채고, 카드가 안 보이거나 오류가 나면 스스로 닫아 막은 것을 푼다.
처음 시작할 때는 창을 막지 않는 단지기본정보 입력 세 단계만 보여 준다(gui._first_start).

다 보거나 건너뛰면 KODAS 데이터에 '튜토리얼.json'을 남겨 다음부터는 저절로 뜨지 않는다.
[도움말 → 튜토리얼 다시 보기]로 언제든 다시 볼 수 있다.
"""
from __future__ import annotations

import json
import os
import tkinter as tk

import paths
import ui_kit

F = ui_kit.FONT
HOLE = "#ff00fe"           # 투명으로 바꿀 색(구멍)
DONE_NAME = "튜토리얼.json"


def done_path() -> str:
    return os.path.join(paths.data_dir(), DONE_NAME)


def seen() -> bool:
    return os.path.exists(done_path())


def mark_seen() -> None:
    try:
        os.makedirs(paths.data_dir(), exist_ok=True)
        with open(done_path(), "w", encoding="utf-8") as f:
            json.dump({"seen": True}, f)
    except OSError:
        pass


def reveal(widget):
    """스크롤 캔버스 안에 든 위젯이면, 그 위젯이 보이도록 캔버스를 굴린다(단지기본정보처럼 긴 화면)."""
    try:
        w = widget
        while w is not None and w.master is not None:
            if isinstance(w.master, tk.Canvas):
                cv, inner = w.master, w
                cv.update_idletasks()
                total = max(1, inner.winfo_height())
                y = widget.winfo_rooty() - inner.winfo_rooty()
                top = cv.canvasy(0)
                if not (top <= y and y + widget.winfo_height() <= top + cv.winfo_height()):
                    cv.yview_moveto(max(0.0, (y - 12) / total))
                    cv.update_idletasks()
            w = w.master
    except (tk.TclError, AttributeError):
        pass


def widget_box(*widgets):
    """위젯들을 모두 감싸는 화면 좌표(보이는 것만). 하나도 안 보이면 None. 먼저 첫 위젯이 보이게 굴린다."""
    if widgets and widgets[0] is not None:
        reveal(widgets[0])
    boxes = []
    for w in widgets:
        try:
            if w is not None and w.winfo_exists() and w.winfo_ismapped() and w.winfo_viewable():
                x, y = w.winfo_rootx(), w.winfo_rooty()
                boxes.append((x, y, x + w.winfo_width(), y + w.winfo_height()))
        except tk.TclError:
            pass
    if not boxes:
        return None
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


def canvas_box(widget, key):
    """그림으로 그린 화면(홈·왼쪽 메뉴)의 rects[key] → 화면 좌표."""
    try:
        r = widget.rects.get(key)
        if not r or not widget.winfo_ismapped():
            return None
        x, y = widget.winfo_rootx(), widget.winfo_rooty()
        return x + r[0], y + r[1], x + r[2], y + r[3]
    except tk.TclError:
        return None


def _user32():
    import ctypes
    from ctypes import wintypes as wt
    u = ctypes.WinDLL("user32")             # 따로 연 것: 다른 모듈의 argtypes와 섞이지 않게
    u.GetForegroundWindow.restype = wt.HWND
    u.WindowFromPoint.argtypes, u.WindowFromPoint.restype = [wt.POINT], wt.HWND
    u.GetAncestor.argtypes, u.GetAncestor.restype = [wt.HWND, wt.UINT], wt.HWND
    u.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
    u.GetAsyncKeyState.argtypes, u.GetAsyncKeyState.restype = [ctypes.c_int], ctypes.c_short
    return u


def _is_ours(u, hwnd) -> bool:
    import ctypes
    from ctypes import wintypes as wt
    pid = wt.DWORD()
    u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value == os.getpid()


class quiet_boxes:
    """안내 창(messagebox)을 잠깐 띄우지 않는다: 화면을 여는 동안 뜨면 어두운 덮개 뒤에 숨어 [다음]이 멈춘다.
    묻는 창은 '취소'로 답한 것으로 본다."""

    def __enter__(self):
        from tkinter import messagebox
        self.mb, self.old = messagebox, messagebox._show
        messagebox._show = lambda *_a, **_k: "cancel"

    def __exit__(self, *_exc):
        self.mb._show = self.old


class Tutorial:
    PAD = 7
    GUARD = 60                # Esc·카드가 보이는지 살피는 간격(ms)
    LOST = 25                 # 카드가 이만큼(약 1.5초) 잇달아 안 보이면 닫는다
    WATCH = 350               # 강조한 자리가 움직였는지 보는 간격(ms)

    def __init__(self, root: tk.Tk, steps: list, on_close=None, finish=None):
        """finish=(글자, 함수): 마지막 단추를 이것으로 바꾼다(함수가 튜토리얼을 닫는다)."""
        self.finish = finish
        self.root, self.steps, self.on_close = root, steps, on_close
        self.i = 0
        self.alive = True
        self._job = None
        self._watch_job = None
        self._going = False                # 화면을 여는 중(그동안 또 누른 [다음]은 무시)
        self._box = None
        self._hidden: list = []            # 잠깐 숨긴 다른 창
        self._top = None                   # 맨 앞에 고정한 창(설명하는 창)
        self._off: list = []               # 눌리지 않게 막아 둔 창
        self.shade = tk.Toplevel(root)
        self.shade.withdraw()
        self.shade.overrideredirect(True)
        self.shade.configure(background="#0b1020")
        self.cv = tk.Canvas(self.shade, background="#0b1020", highlightthickness=0, cursor="arrow")
        self.cv.pack(fill="both", expand=True)
        try:
            self.shade.attributes("-alpha", 0.66)
            self.shade.attributes("-transparentcolor", HOLE)
            self.shade.attributes("-topmost", True)
        except tk.TclError:
            pass
        # 설명만 하는 단계: 강조한 구멍 위를 거의 투명한 창으로 덮어 눌러도 아무 일이 없게 한다
        # (중간에 다른 화면을 눌러 튜토리얼이 멈추던 문제). 단계에 interact=True면 덮지 않는다(단지기본정보 입력).
        self.block = tk.Toplevel(root)
        self.block.withdraw()
        self.block.overrideredirect(True)
        self.block.configure(background="#000001", cursor="arrow")
        try:
            self.block.attributes("-alpha", 0.01)
            self.block.attributes("-topmost", True)
        except tk.TclError:
            pass
        self.card = tk.Toplevel(root)
        self.card.withdraw()
        self.card.overrideredirect(True)
        self.card.configure(background=ui_kit.PRIMARY)
        try:
            self.card.attributes("-topmost", True)
        except tk.TclError:
            pass
        self._build_card()
        for w in (self.shade, self.card, self.block):
            w.bind("<Escape>", lambda _e: self.close())
            w.bind("<Right>", lambda _e: self.next())
            w.bind("<Return>", lambda _e: self.next())
            w.bind("<Left>", lambda _e: self.prev())
            w.bind("<MouseWheel>", lambda _e: "break")       # 뒤 화면이 굴러 강조한 자리가 어긋나지 않게
        for w in (self.shade, self.block):                   # 덮개를 누르면 설명하는 창을 다시 앞으로만
            w.bind("<Button-1>", lambda _e: self._place(focus=True))
        # 창을 옮기거나 크기를 바꾸면 따라간다. root에 묶은 <Configure>는 안쪽 위젯 것까지 오므로
        # 창 자신의 것만 본다(입력칸에 글자를 칠 때마다 카드가 포커스를 가져가 한 글자씩만 써지던 문제).
        root.bind("<Configure>", lambda e: self.alive and e.widget is self.root and self._later(), add="+")
        self._lost = 0
        self._esc_used = False             # 이번 Esc는 찾기 목록 등을 닫는 데 썼음(뗄 때까지 무시)
        self._had_pop = False
        try:
            self._u = _user32()
            self._u.GetAsyncKeyState(0x1B)     # 시작 전에 눌렀던 Esc는 버린다
        except (OSError, AttributeError):
            self._u = None
        self.root.after(250, self.show)
        self.root.after(self.GUARD, self._guard)

    # ---------------- 멈춤 막기 ----------------
    def _guard(self):
        """막아 둔 창은 키를 받지 못하므로 Esc를 직접 살피고, 카드가 사라졌으면 닫아서 막은 것을 푼다."""
        if not self.alive:
            return
        try:
            if self._esc_pressed():
                self.close()
                return
            self._lost = self._lost + 1 if self._card_lost() else 0
            if self._lost in (self.LOST // 3, self.LOST * 2 // 3):
                self._up(self.card, True)      # 먼저 다시 앞으로 올려 본다
            elif self._lost >= self.LOST:
                self.close()
                return
        except Exception:
            self.close()
            return
        self.root.after(self.GUARD, self._guard)

    def _esc_pressed(self) -> bool:
        if self._u is None:
            return False
        pop = any(w.overrideredirect() for w in self._tops())       # 단지 찾기 목록 등이 떠 있으면 그것만 닫는다
        had, self._had_pop = self._had_pop or pop, pop
        if not self._u.GetAsyncKeyState(0x1B) & 0x8001:
            self._esc_used = False
            return False
        self._esc_used = self._esc_used or had
        if self._esc_used:
            return False
        if _is_ours(self._u, self._u.GetForegroundWindow()):
            return True
        x, y = self.root.winfo_pointerxy()     # 막힌 창은 눌러도 앞 창이 되지 않는다 → 마우스가 KODAS 위면 받는다
        return self._at(x, y)[1]

    def _at(self, x: int, y: int) -> tuple:
        """화면 (x, y)에 보이는 창: (창 번호, KODAS 창인지)."""
        from ctypes import wintypes as wt
        h = self._u.WindowFromPoint(wt.POINT(int(x), int(y)))
        return (self._u.GetAncestor(h, 2), _is_ours(self._u, h)) if h else (0, False)

    def _card_lost(self) -> bool:
        """카드의 [다음]이 안 보이는지: 숨었거나, 화면 밖이거나, 다른 KODAS 창 뒤에 있음(다른 프로그램이 가린 것은 빼고)."""
        if self._going:
            return False
        b = self.next_btn
        if not b.winfo_viewable():
            return True
        if self._u is None:
            return False
        h, ours = self._at(b.winfo_rootx() + b.winfo_width() // 2, b.winfo_rooty() + b.winfo_height() // 2)
        if not self._off:                      # 입력하는 단계: 펼친 목록이 잠깐 가리는 것은 괜찮다
            return not h
        return not h or (ours and h != self._u.GetAncestor(b.winfo_id(), 2))

    # ---------------- 다른 창 막기 ----------------
    def _mine(self) -> tuple:
        return self.shade, self.block, self.card

    def _tops(self) -> list:
        """지금 떠 있는 KODAS의 다른 창들(튜토리얼 창은 빼고)."""
        out, todo = [], list(self.root.winfo_children())
        while todo:
            w = todo.pop()
            try:
                todo.extend(w.winfo_children())
                if isinstance(w, tk.Toplevel) and w not in self._mine() and w.winfo_ismapped():
                    out.append(w)
            except tk.TclError:
                pass
        return out

    def _front(self, win, interact: bool):
        """설명하는 창만 맨 앞에: 다른 보조 창은 숨기고, 남은 창은 눌리지 않게 막는다."""
        try:
            g = self.root.grab_current()       # 다른 창이 클릭을 잡고 있으면 [다음]이 안 눌린다
            if g is not None:
                g.grab_release()
        except (tk.TclError, KeyError):
            pass
        if self._top is not None and self._top is not win:
            for w in self._mine():             # 앞 단계 창이 닫히거나 숨을 때 함께 사라지지 않게 먼저 떼어 둔다
                w.transient("")
        for w in self._tops():
            if w is win:
                continue
            try:
                if not w.overrideredirect():   # 달력·찾기 목록 같은 작은 창은 되돌리지 않는다
                    self._hidden.append(w)
                w.withdraw()
            except tk.TclError:
                pass
        self._enable()
        if self._top is not win:
            self._untop()
        try:
            if win is not self.root:
                win.deiconify()
            win.attributes("-topmost", True)   # lift만으로는 KODAS 창이나 다른 프로그램 뒤에 남을 때가 있다(덮개는 이 위에)
            self._top = win
            win.lift()
            for w in self._mine():             # 덮개·카드는 이 창에 딸린 창으로: 창이 다시 앞으로 나와도 늘 그 위에 있다
                w.transient(win)
        except tk.TclError:
            pass
        for w in dict.fromkeys((self.root, win)):
            if interact and w is win:
                continue
            try:
                w.attributes("-disabled", True)
                self._off.append(w)
            except tk.TclError:
                pass

    def _untop(self):
        """맨 앞에 고정했던 창을 푼다."""
        try:
            if self._top is not None and self._top.winfo_exists():
                self._top.attributes("-topmost", False)
        except tk.TclError:
            pass
        self._top = None

    def _enable(self):
        for w in self._off:
            try:
                w.attributes("-disabled", False)
            except tk.TclError:
                pass
        self._off = []

    # ---------------- 카드 ----------------
    def _build_card(self):
        body = tk.Frame(self.card, background=ui_kit.CARD)
        body.pack(fill="both", expand=True, padx=2, pady=2)
        top = tk.Frame(body, background=ui_kit.CARD)
        top.pack(fill="x", padx=22, pady=(16, 0))
        self.part_lbl = tk.Label(top, background=ui_kit.PRIMARY, foreground="#ffffff", font=(F, 9, "bold"),
                                 padx=8, pady=1)
        self.part_lbl.pack(side="left")
        self.step_lbl = tk.Label(top, background=ui_kit.CARD, foreground=ui_kit.SUB, font=(F, 9), padx=8)
        self.step_lbl.pack(side="left")
        skip = tk.Label(top, text="건너뛰기 ✕", background=ui_kit.CARD, foreground=ui_kit.SUB, font=(F, 9),
                        cursor="hand2")
        skip.pack(side="right")
        skip.bind("<Button-1>", lambda _e: self.close())
        self.title_lbl = tk.Label(body, background=ui_kit.CARD, foreground=ui_kit.TEXT, font=(F, 14, "bold"),
                                  anchor="w", justify="left")
        self.title_lbl.pack(fill="x", padx=22, pady=(10, 4))
        self.text_lbl = tk.Label(body, background=ui_kit.CARD, foreground=ui_kit.SUB, font=(F, 10),
                                 anchor="w", justify="left", wraplength=340)
        self.text_lbl.pack(fill="x", padx=22)
        self.body = body
        self.legend = None                 # 색 안내 줄(단계마다 새로 만든다 — 빈 Frame은 줄어들지 않으므로)
        bottom = tk.Frame(body, background=ui_kit.CARD)
        self.bottom = bottom
        bottom.pack(fill="x", padx=22, pady=(14, 16))
        self.bar = tk.Canvas(bottom, width=110, height=6, background=ui_kit.CARD, highlightthickness=0)
        self.bar.pack(side="left")
        self.next_btn = self._button(bottom, "다음  ›", self.next, primary=True)
        self.next_btn.pack(side="right")
        self.prev_btn = self._button(bottom, "‹  이전", self.prev)
        self.prev_btn.pack(side="right", padx=(0, 8))

    def _button(self, parent, text, cmd, primary=False):
        bg, fg = (ui_kit.PRIMARY, "#ffffff") if primary else (ui_kit.HOVER_SOFT, ui_kit.TEXT)
        hover = ui_kit.PRIMARY_D if primary else ui_kit.PRIMARY_SOFT
        b = tk.Label(parent, text=text, background=bg, foreground=fg, font=(F, 10, "bold"), padx=16, pady=6,
                     cursor="hand2")
        b.bind("<Button-1>", lambda _e: cmd())
        b.bind("<Enter>", lambda _e: b.config(background=hover))
        b.bind("<Leave>", lambda _e: b.config(background=bg))
        return b

    # ---------------- 보여 주기 ----------------
    def _later(self):
        if self._job:
            self.root.after_cancel(self._job)
        self._job = self.root.after(150, self._place)

    def show(self):
        if not self.alive:
            return
        st = self.steps[self.i]
        self._stop_watch()
        self._going = True
        try:
            if st.get("go"):
                with quiet_boxes():
                    st["go"]()
        except Exception:
            pass
        finally:
            self._going = False
        if not self.alive:
            return
        parts = list(dict.fromkeys(s["part"] for s in self.steps))
        same = [s for s in self.steps if s["part"] == st["part"]]
        self.part_lbl.config(text=f"{parts.index(st['part']) + 1}. {st['part']}")
        self.step_lbl.config(text=f"{same.index(st) + 1} / {len(same)}")
        self.title_lbl.config(text=st["title"])
        self.text_lbl.config(text=st["text"])
        if self.legend is not None:
            self.legend.destroy()
            self.legend = None
        if st.get("legend"):
            self.legend = tk.Frame(self.body, background=ui_kit.CARD)
            self.legend.pack(fill="x", padx=22, before=self.bottom)
        for text, color in st.get("legend") or ():
            row = tk.Frame(self.legend, background=ui_kit.CARD)
            row.pack(fill="x", pady=(6, 0))
            tk.Label(row, text="●", background=ui_kit.CARD, foreground=color, font=(F, 11)).pack(side="left")
            tk.Label(row, text=text, background=ui_kit.CARD, foreground=color, font=(F, 10, "bold"),
                     padx=6).pack(side="left")
        last = self.i == len(self.steps) - 1
        self.prev_btn.config(foreground=ui_kit.TEXT if self.i else ui_kit.MUTED)
        self.next_btn.config(text=(self.finish[0] if self.finish else "시작하기  ✓") if last else "다음  ›")
        self.bar.delete("all")
        self.bar.create_rectangle(0, 0, 110, 6, fill=ui_kit.BORDER, outline="")
        self.bar.create_rectangle(0, 0, 110 * (self.i + 1) / len(self.steps), 6, fill=ui_kit.PRIMARY, outline="")
        self.root.update_idletasks()
        self.root.after(220, lambda: self._place(focus=True))   # 연 화면이 다 그려진 뒤 자리를 잰다

    def _place(self, focus: bool = False):
        """자리를 잡다 오류가 나면 창이 막힌 채 남지 않게 튜토리얼을 닫는다."""
        try:
            self._place_now(focus)
        except Exception:
            self.close()

    def _place_now(self, focus: bool = False):
        """focus: 단계를 바꿨을 때만 카드에 포커스(자리만 옮길 때 가져가면 입력칸에 글자를 못 친다)."""
        self._job = None
        if not self.alive:
            return
        st = self.steps[self.i]
        interact = bool(st.get("interact"))
        win = self.root
        try:
            if st.get("over"):
                win = st["over"]() or self.root
            if self.root.state() == "iconic":
                if not focus:
                    return
                self.root.deiconify()
            if focus:
                self._front(win, interact)
            win.update_idletasks()
            rx, ry = win.winfo_rootx(), win.winfo_rooty()
            rw, rh = win.winfo_width(), win.winfo_height()
            # 덮개: 제목줄·메뉴까지 덮고, 보조 창을 설명할 때는 뒤의 KODAS 창도 함께 덮는다
            areas = [(w.winfo_rootx(), w.winfo_y(), w.winfo_rootx() + w.winfo_width(),
                      w.winfo_rooty() + w.winfo_height()) for w in dict.fromkeys((self.root, win))]
        except tk.TclError:
            self.close()                       # 설명하던 창이 사라짐: 그냥 나가면 KODAS가 막힌 채 남는다
            return
        sx, sy = min(a[0] for a in areas), min(a[1] for a in areas)
        sw, sh = max(a[2] for a in areas) - sx, max(a[3] for a in areas) - sy
        try:
            box = st["box"]() if st.get("box") else None
        except Exception:
            box = None
        self._box = box
        self.shade.geometry(f"{sw}x{sh}+{sx}+{sy}")
        self.cv.delete("all")
        p = self.PAD
        if box:
            x0, y0, x1, y1 = box[0] - sx - p, box[1] - sy - p, box[2] - sx + p, box[3] - sy + p
            ui_kit.round_rect(self.cv, x0 - 4, y0 - 4, x1 + 4, y1 + 4, 16, fill="#ffb21f", outline="")
            ui_kit.round_rect(self.cv, x0, y0, x1, y1, 12, fill=HOLE, outline="")
        self._up(self.shade, focus)
        if box and not interact:
            bw, bh = int(box[2] - box[0] + 2 * p), int(box[3] - box[1] + 2 * p)
            self.block.geometry(f"{max(bw, 1)}x{max(bh, 1)}+{int(box[0] - p)}+{int(box[1] - p)}")
            self._up(self.block, focus)
        else:
            self.block.withdraw()
        # 카드: 구멍 오른쪽 → 왼쪽 → 아래 → 위. 덮은 곳 안에 들어오고, [다음]이 늘 보이게 화면 밖으로 나가지 않는다
        self.card.update_idletasks()
        cw, ch = max(390, self.card.winfo_reqwidth()), self.card.winfo_reqheight()
        gap = 20
        if box:
            bx0, by0, bx1, by1 = box[0] - p, box[1] - p, box[2] + p, box[3] + p
            if bx1 + gap + cw <= sx + sw - 10:
                x, y = bx1 + gap, by0
            elif bx0 - gap - cw >= sx + 10:
                x, y = bx0 - gap - cw, by0
            elif by1 + gap + ch <= sy + sh - 10:
                x, y = bx0, by1 + gap
            else:
                x, y = bx0, by0 - gap - ch
        else:
            x, y = rx + (rw - cw) // 2, ry + (rh - ch) // 2
        x = int(max(min(x, sx + sw - cw - 10), sx + 10))
        y = int(max(min(y, sy + sh - ch - 10), sy + 10))
        bottom = self.root.winfo_screenheight() - 50               # 작업 표시줄 위까지
        if sy < bottom and y + ch > bottom:
            y = max(0, bottom - ch)
        self.card.geometry(f"{cw}x{ch}+{x}+{y}")
        self._up(self.card, focus)
        if focus:
            self.card.focus_force()
        self._stop_watch()
        self._watch_job = self.root.after(self.WATCH, self._watch)

    @staticmethod
    def _up(w, force: bool):
        """처음 보이거나 단계를 바꿨을 때만 앞으로(자리만 옮길 때 올리면 입력칸의 찾기 목록을 가린다)."""
        if force or not w.winfo_ismapped():
            w.deiconify()
            w.lift()

    def _watch(self):
        """강조한 자리가 움직였으면(늦게 그려짐·굴림) 구멍을 따라 옮긴다."""
        self._watch_job = None
        if not self.alive:
            return
        st = self.steps[self.i]
        try:
            box = st["box"]() if st.get("box") else None
        except Exception:
            box = None
        if not st.get("interact"):             # 홈 검색칸 등이 뒤늦게 가져간 포커스를 되찾는다(Enter·→로 넘어가게)
            try:
                f = self.root.focus_get()
                if f is not None and f.winfo_toplevel() not in self._mine():
                    self.card.focus_force()
            except (tk.TclError, KeyError):
                pass
        if box != self._box:
            self._place()
        else:
            self._watch_job = self.root.after(self.WATCH, self._watch)

    def _stop_watch(self):
        if self._watch_job:
            self.root.after_cancel(self._watch_job)
            self._watch_job = None

    def next(self):
        if self._going or not self.alive:
            return
        if self.i >= len(self.steps) - 1:
            if self.finish:
                self.finish[1]()
            else:
                self.close()
            return
        self.i += 1
        self.show()

    def prev(self):
        if self.i > 0 and self.alive and not self._going:
            self.i -= 1
            self.show()

    def close(self):
        if not self.alive:
            return
        mark_seen()
        self._stop_watch()
        self._untop()
        self._enable()                     # 창을 없애기 전에 먼저 풀어야 KODAS가 다시 앞에 온다
        self.alive = False                 # (unbind는 다른 <Configure> 묶음까지 지우므로 쓰지 않는다)
        if self._job:
            self.root.after_cancel(self._job)
            self._job = None
        for w in (self.shade, self.card, self.block):
            try:
                w.destroy()
            except tk.TclError:
                pass
        if self.on_close:
            try:
                self.on_close()
            except Exception:
                pass
        for w in dict.fromkeys(self._hidden):          # 숨겼던 창을 되돌린다
            try:
                if w.winfo_exists():
                    w.deiconify()
            except tk.TclError:
                pass
        self._hidden = []
        try:
            self.root.focus_force()
        except tk.TclError:
            pass
