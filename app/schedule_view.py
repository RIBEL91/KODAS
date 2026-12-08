"""체크 목록 일정판(ScheduleBoard)과 [임대업무 일정표] 창.

- 위쪽 ◀ ▶로 보는 달을 바꾼다. 매월 항목은 그 달 체크, 분기별·정해진 달 항목은 그 해 체크를 보여 준다.
- 이름의 {월+3} 같은 달 글자는 보는 달에 따라 바뀐다(11월에 '소명안내(2월)' → 12월엔 '(3월)').
- 묶음: 이번 달(일반·매월) / 분기별 / 정해진 달.
- 줄 오른쪽 ▲▼로, 또는 줄 왼쪽 ⠿를 마우스로 끌어 놓아 순번(같은 묶음 안 차례)을 바꾸고, ✕로 지운다.
  줄의 ✏ 이름(마우스를 올리면 보임)으로 이름을 고친다.
- 체크·추가·삭제·순번은 곧바로 저장된다(work_schedule).
- ScheduleBoard는 [임대업무 일정표](창)와 [나의 공문 작성](본문 화면) 둘 다 쓴다.
  나의 공문은 줄마다 서식('tpl')이 있어 [✎ 작성]으로 그 서식을 바로 연다.
"""
from __future__ import annotations

import datetime as dt
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

import ui_kit
import work_schedule as ws

F = ui_kit.FONT
TITLE = "임대업무 일정표"
UPLOAD_BUNDLE = "PDF로 넣은 서식"      # pdf_import.BUNDLE (나의 공문 업로드로 만든 서식)
UPLOAD_LABEL = "PDF 업로드"


class ScheduleBoard(tk.Frame):
    """체크 목록 일정판.

    path: 저장 파일(None이면 임대업무 일정표 파일). defaults: 파일이 없을 때 처음 목록.
    word: '업무'·'공문' 같은 낱말(묶음 제목·안내에 쓴다).
    on_add(board) → 넣을 항목 목록(없으면 기본 [업무 추가] 창). on_open(task): [✎ 작성]을 누르면 부른다.
    task_button: on_add가 있어도 [➕ 업무 추가] 버튼을 따로 둔다.
    """

    def __init__(self, master, k: float = 1.0, title: str = TITLE, path: str | None = None, defaults=None,
                 word: str = "업무", add_text: str = "➕ 업무 추가", on_add=None, on_open=None, intro: str = "",
                 task_button: bool = False):
        super().__init__(master, background=ui_kit.PAGE)
        self.k, self.title_text, self.path, self.word = k, title, path, word
        self.on_add, self.on_open = on_add, on_open
        self.sections = ((f"이번 달 {word}", ("일반", "매월")), (f"분기별 {word}", ("분기별",)),
                         (f"정해진 달 {word}", ("정해진 달",)))
        today = dt.date.today()
        self.year, self.month = today.year, today.month
        self._defaults = defaults
        self.tasks = ws.load(path, defaults)
        self.hide_done = tk.BooleanVar(value=False)

        top = ttk.Frame(self, padding=(16, 12, 16, 4))
        top.pack(fill="x")
        ttk.Label(top, text=title, font=(F, 15, "bold")).pack(side="left")
        self.add_btn = ttk.Button(top, text=add_text, style="Accent.TButton", command=self._add)
        self.add_btn.pack(side="right")
        self.task_btn = None
        if task_button and on_add:          # 공문 넣기 옆에 직접 쓰는 [업무 추가]도 둔다(나의 공문·업무 일정 한 목록)
            self.task_btn = ttk.Button(top, text="➕ 업무 추가", command=self._add_task)
            self.task_btn.pack(side="right", padx=(0, 6))
        if intro:
            ttk.Label(self, text=intro, foreground=ui_kit.SUB, padding=(16, 0, 16, 4),
                      wraplength=int(900 * k), justify="left").pack(fill="x")

        nav = ttk.Frame(self, padding=(16, 2, 16, 6))
        nav.pack(fill="x")
        self.nav = nav                      # 튜토리얼이 가리키는 자리: add_btn·task_btn·nav·holder·due_links·open_links
        ttk.Button(nav, text="◀", width=3, command=lambda: self._move(-1)).pack(side="left")
        self.month_lbl = ttk.Label(nav, font=(F, 12, "bold"), width=12, anchor="center")
        self.month_lbl.pack(side="left", padx=6)
        ttk.Button(nav, text="▶", width=3, command=lambda: self._move(1)).pack(side="left")
        ttk.Button(nav, text="이번 달", command=self._this_month).pack(side="left", padx=8)
        ttk.Checkbutton(nav, text=f"끝낸 {word} 숨기기", variable=self.hide_done, command=self._draw).pack(side="left")
        self.sum_lbl = ttk.Label(nav, foreground=ui_kit.SUB)
        self.sum_lbl.pack(side="right")

        tips = "체크 = 완료  ·  줄에 마우스를 올리면 ⠿ 옮기기 · ✏ 이름 바꾸기 · 📅 기한 · ✕ 지우기"
        if on_open:
            tips = "✎ 작성 = 그 공문 쓰기  ·  " + tips
        ttk.Label(self, text=tips, foreground=ui_kit.SUB, padding=(16, 0, 16, 6), wraplength=int(900 * k),
                  justify="left").pack(fill="x")

        holder = ttk.Frame(self, padding=(16, 0, 4, 12))
        holder.pack(fill="both", expand=True)
        self.holder = holder
        self.due_links, self.open_links, self.checks = [], [], []
        self.cv = tk.Canvas(holder, highlightthickness=0, background=ui_kit.CARD)
        sb = ttk.Scrollbar(holder, orient="vertical", command=self.cv.yview)
        self.cv.configure(yscrollcommand=sb.set)
        self.cv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.body = tk.Frame(self.cv, background=ui_kit.CARD)
        self.win = self.cv.create_window(0, 0, anchor="nw", window=self.body)
        self.body.bind("<Configure>", lambda _e: self.cv.configure(scrollregion=self.cv.bbox("all")))
        self.cv.bind("<Configure>", lambda e: self.cv.itemconfigure(self.win, width=e.width))
        # 휠: 목록 위에 마우스가 있을 때만 이 목록을 굴린다(본문 화면으로 쓸 때 다른 화면 휠과 겹치지 않게)
        self.cv.bind("<Enter>", lambda _e: self.cv.bind_all("<MouseWheel>", self._wheel))
        self.cv.bind("<Leave>", lambda _e: self.cv.unbind_all("<MouseWheel>"))
        self._draw()

    def _wheel(self, e):
        try:
            self.cv.yview_scroll(-1 if e.delta > 0 else 1, "units")
        except tk.TclError:
            pass

    def reload(self):
        """저장 파일을 다시 읽어 그린다(다른 화면에서 고쳤을 수 있을 때)."""
        self.tasks = ws.load(self.path, self._defaults)
        self._draw()

    # ---------------- 보기 ----------------
    def _move(self, step: int):
        self.year, self.month = ws.shift(self.year, self.month, step)
        self._draw()

    def _this_month(self):
        today = dt.date.today()
        self.year, self.month = today.year, today.month
        self._draw()

    def _shown(self, t) -> bool:
        if t["kind"] == "정해진 달" and not t.get("months"):
            return True
        if not self.hide_done.get():
            return True
        key = ws.current_slot(t, self.year, self.month)
        if key is None:                      # 정해진 달 항목인데 이번 달이 아님 → 숨김 보기에서는 뺀다
            return False
        return not ws.is_done(t, key)

    def _draw(self):
        self.month_lbl.config(text=f"{self.year}년 {self.month}월")
        for w in self.body.winfo_children():
            w.destroy()
        self.due_links, self.open_links, self.checks = [], [], []
        self.row_widgets = []          # (업무, 묶음 kinds, 줄 Frame) — 끌어 옮기기에 쓴다
        todo = done = 0
        for t in self.tasks:
            key = ws.current_slot(t, self.year, self.month)
            if key is not None:
                if ws.is_done(t, key):
                    done += 1
                else:
                    todo += 1
        self.sum_lbl.config(text=f"이번 달 할 일 {todo} · 끝냄 {done}")
        for n, (name, kinds) in enumerate(self.sections):
            items = [t for t in self.tasks if t["kind"] in kinds]
            hb = ui_kit.CARD
            head = tk.Frame(self.body, background=hb)
            head.pack(fill="x", padx=4, pady=(16 if n else 6, 0))
            tk.Label(head, text=name, background=hb, foreground=ui_kit.TEXT,
                     font=(F, 12, "bold"), padx=4, pady=2).pack(side="left")
            sub = (f"{self.month}월" if n == 0 else
                   f"{self.year}년 · 지금 {(self.month - 1) // 3 + 1}분기" if n == 1 else f"{self.year}년")
            tk.Label(head, text=sub, background=hb, foreground=ui_kit.SUB, font=(F, 10)).pack(side="left", padx=4)
            left = sum(1 for t in items if (k := ws.current_slot(t, self.year, self.month)) is not None
                       and not ws.is_done(t, k))
            tk.Label(head, text=f"남은 {left} / {len(items)}", background=hb, foreground=ui_kit.MUTED,
                     font=(F, 9)).pack(side="right", padx=6)
            tk.Frame(self.body, background=ui_kit.PRIMARY, height=2).pack(fill="x", padx=4, pady=(2, 4))
            shown = [t for t in items if self._shown(t)]
            if not shown:
                tk.Label(self.body, text=f"({self.word} 없음)" if not items else "(모두 끝냈습니다)",
                         background=ui_kit.CARD, foreground=ui_kit.MUTED, font=(F, 10), padx=12,
                         pady=4).pack(anchor="w")
            for t in shown:
                self._row(t, items.index(t) + 1, kinds)
        self.cv.yview_moveto(0)

    def _link(self, parent, text, cmd, bg, fg=None, hover=None, font=None):
        fg = fg or ui_kit.MUTED
        b = tk.Label(parent, text=text, background=bg, foreground=fg, font=font or (F, 9), cursor="hand2", padx=3)
        b.pack(side="right")
        b.bind("<Button-1>", lambda _e: cmd())
        b.bind("<Enter>", lambda _e: b.config(foreground=hover or ui_kit.PRIMARY))
        b.bind("<Leave>", lambda _e: b.config(foreground=fg))
        return b

    def _hover_row(self, row, extra, hidden):
        """마우스를 올린 줄만 옅게 칠하고 숨긴 아이콘(⠿·기한·▲▼·✕)을 보인다 — 평소엔 깔끔하게."""
        bg, hl = ui_kit.CARD, ui_kit.HOVER_SOFT
        parts = [row] + list(extra)

        def paint(on):
            c = hl if on else bg
            for w in parts:
                for x in [w] + list(w.winfo_children()):
                    if getattr(x, "_keep_bg", False):
                        continue
                    try:
                        x.config(background=c)
                        if isinstance(x, tk.Checkbutton):
                            x.config(activebackground=c)
                    except tk.TclError:
                        pass
            for x in hidden:
                try:
                    x.config(foreground=x._show_fg if on else c)
                except tk.TclError:
                    pass

        def leave(_e):
            px, py = row.winfo_pointerxy()
            for w in parts:
                if w.winfo_rootx() <= px < w.winfo_rootx() + w.winfo_width() and \
                        w.winfo_rooty() <= py < w.winfo_rooty() + w.winfo_height():
                    return
            paint(False)
        for w in parts:
            for x in [w] + list(w.winfo_children()):
                x.bind("<Enter>", lambda _e: paint(True), add="+")
                x.bind("<Leave>", leave, add="+")
        paint(False)

    def _row(self, t, no: int = 0, kinds=()):
        bg = ui_kit.CARD
        row = tk.Frame(self.body, background=bg)
        row.pack(fill="x", padx=4, pady=0, ipady=3)
        slots = ws.slots(t, self.year, self.month)
        cur = ws.current_slot(t, self.year, self.month)
        hidden = []                                       # 마우스를 올렸을 때만 보이는 것
        x = self._link(row, "✕", lambda: self._delete(t), bg, hover=ui_kit.DANGER, font=(F, 10))
        hidden.append(x)
        for sym, step in (("▼", 1), ("▲", -1)):             # 순번 바꾸기(같은 묶음 안에서 한 칸씩)
            hidden.append(self._link(row, sym, lambda s=step: self._move_task(t, s, kinds), bg))
        due = self._link(row, "📅 기한", lambda: self._set_due(t), bg)
        hidden.append(due)
        hidden.append(self._link(row, "✏ 이름", lambda: self._rename(t), bg))   # 업무 이름 바꾸기
        self.due_links.append(due)
        if self.on_open and t.get("tpl"):              # 작성은 늘 보이는 작은 단추
            b = tk.Label(row, text="✎ 작성", background=ui_kit.PRIMARY_SOFT, foreground=ui_kit.PRIMARY_D,
                         font=(F, 9, "bold"), padx=8, pady=1, cursor="hand2")
            b._keep_bg = True
            b.pack(side="right", padx=(6, 4))
            b.bind("<Button-1>", lambda _e: self.on_open(t))
            b.bind("<Enter>", lambda _e: b.config(background=ui_kit.PRIMARY, foreground="#ffffff"))
            b.bind("<Leave>", lambda _e: b.config(background=ui_kit.PRIMARY_SOFT, foreground=ui_kit.PRIMARY_D))
            self.open_links.append(b)
        for w in hidden:
            w._show_fg = ui_kit.MUTED
        if t.get("due") is not None:                 # 기한: 7일 안 노랑 · 3일 안 주황 · 지나면 빨강(끝냈으면 회색)
            d = ws.due_date(t, self.year, self.month)
            done_now = cur is not None and ws.is_done(t, cur)
            lv = None if done_now else ws.urgency(d)
            color = ui_kit.MUTED if done_now else ws.DUE_COLORS.get(lv, ui_kit.SUB)
            text = ws.due_label(t) + (" · 지남" if lv == ws.DUE_OVER else "")
            tk.Label(row, text=text, background=bg, foreground=color,
                     font=(F, 10, "bold") if lv else (F, 10), padx=6).pack(side="right")
        grip = tk.Label(row, text="⠿", background=bg, foreground=ui_kit.MUTED, font=(F, 12), cursor="fleur",
                        padx=2)                      # 끌어서 순번 옮기기(마우스를 올린 줄에만 보임)
        grip.pack(side="left")
        grip.bind("<ButtonPress-1>", lambda e: self._drag_start(t, kinds, e))
        grip.bind("<B1-Motion>", self._drag_move)
        grip.bind("<ButtonRelease-1>", self._drag_end)
        grip._show_fg = ui_kit.SUB
        hidden.append(grip)
        self.row_widgets.append((t, kinds, row))
        if no:
            tk.Label(row, text=f"{no}.", background=bg, foreground=ui_kit.SUB, font=(F, 10), width=3,
                     anchor="e").pack(side="left")
        if t["kind"] in ("일반", "매월"):
            key = slots[0][0]
            var = tk.BooleanVar(value=ws.is_done(t, key))
            text = ws.render(t["title"], self.year, self.month) + ("  · 한 번" if t["kind"] == "일반" else "")
            cb = tk.Checkbutton(row, text=text, variable=var, background=bg, activebackground=bg, anchor="w",
                                font=(F, 11, "overstrike") if var.get() else (F, 11),
                                foreground=ui_kit.MUTED if var.get() else ui_kit.TEXT,
                                command=lambda: self._toggle(t, key, var.get(), var))
            cb.pack(side="left", fill="x", expand=True, anchor="w")
            self.checks.append(cb)
            self._hover_row(row, (), hidden)
            tk.Frame(self.body, background=ui_kit.BORDER, height=1).pack(fill="x", padx=12)
            return
        lbl = tk.Label(row, text=ws.render(t["title"], self.year, self.month), background=bg,
                       foreground=ui_kit.TEXT, font=(F, 11, "bold"), anchor="w", padx=6)
        lbl.pack(fill="x", anchor="w")
        lbl.bind("<Double-Button-1>", lambda _e: self._rename(t))
        boxes = tk.Frame(self.body, background=bg)
        boxes.pack(fill="x", padx=(28, 4), pady=(0, 4))
        if not slots:
            tk.Label(boxes, text="(달을 고르지 않았습니다 — 지우고 다시 넣어 주세요)", background=bg,
                     foreground=ui_kit.MUTED, font=(F, 9)).pack(side="left")
        for key, label in slots:
            var = tk.BooleanVar(value=ws.is_done(t, key))
            now = key == cur
            cb = tk.Checkbutton(boxes, text=label, variable=var, background=bg, activebackground=bg,
                                font=(F, 10, "bold") if now else (F, 10),
                                foreground=ui_kit.PRIMARY if now else ui_kit.TEXT,
                                command=lambda k=key, v=var: self._toggle(t, k, v.get(), v))
            cb.pack(side="left", padx=(0, 8))
        self._hover_row(row, (boxes,), hidden)
        tk.Frame(self.body, background=ui_kit.BORDER, height=1).pack(fill="x", padx=12)

    # ---------------- 고치기 ----------------
    def _save(self):
        try:
            ws.save(self.tasks, self.path)
        except OSError as e:
            messagebox.showerror(self.title_text, f"저장하지 못했습니다.\n{e}", parent=self)

    def _toggle(self, t, key, on, var=None):
        if on and not messagebox.askyesno(
                "완료", f"'{ws.render(t['title'], self.year, self.month)}'\n\n완료하실 건가요?", parent=self):
            if var is not None:                      # 실수로 누른 것 → 체크를 되돌린다
                var.set(False)
            return
        ws.set_done(t, key, on)
        self._save()
        self.after_idle(self._redraw_keep)

    def _redraw_keep(self):
        y = self.cv.yview()[0]
        self._draw()
        self.update_idletasks()
        self.cv.yview_moveto(y)

    def _move_task(self, t, step, kinds):
        if ws.move(self.tasks, t, step, kinds):
            self._save()
            self._redraw_keep()

    # ---------------- 마우스로 끌어 순번 옮기기 ----------------
    def _drag_rows(self, kinds):
        return [(t, fr) for t, k, fr in getattr(self, "row_widgets", []) if k == kinds and fr.winfo_exists()]

    def _drag_start(self, t, kinds, _e):
        line = tk.Frame(self.body, background=ui_kit.PRIMARY, height=3)
        self._drag = {"t": t, "kinds": kinds, "pos": None, "line": line}
        for tt, fr in self._drag_rows(kinds):
            if tt is t:
                fr.config(background=ui_kit.PRIMARY_SOFT)
                for w in fr.winfo_children():
                    try:
                        w.config(background=ui_kit.PRIMARY_SOFT)
                    except tk.TclError:
                        pass

    def _drag_move(self, e):
        d = getattr(self, "_drag", None)
        if not d:
            return
        rows = self._drag_rows(d["kinds"])
        if not rows:
            return
        top, bottom = self.cv.winfo_rooty(), self.cv.winfo_rooty() + self.cv.winfo_height()
        if e.y_root < top + 24:                  # 위·아래 끝에 가면 저절로 굴린다
            self.cv.yview_scroll(-1, "units")
        elif e.y_root > bottom - 24:
            self.cv.yview_scroll(1, "units")
        pos = sum(1 for _t, fr in rows if fr.winfo_rooty() + fr.winfo_height() / 2 < e.y_root)
        d["pos"] = pos
        fr = rows[pos][1] if pos < len(rows) else rows[-1][1]
        y = fr.winfo_y() - 2 if pos < len(rows) else fr.winfo_y() + fr.winfo_height()
        d["line"].place(in_=self.body, x=0, y=max(0, y), relwidth=1)
        d["line"].lift()

    def _drag_end(self, _e):
        d = getattr(self, "_drag", None)
        self._drag = None
        if not d:
            return
        d["line"].destroy()
        rows = self._drag_rows(d["kinds"])
        order = [t for t, _fr in rows]
        if d["pos"] is None or d["t"] not in order:
            self._redraw_keep()
            return
        old = order.index(d["t"])
        new = d["pos"] - (1 if d["pos"] > old else 0)
        if new == old:
            self._redraw_keep()
            return
        order.insert(new, order.pop(old))
        slots = [i for i, t in enumerate(self.tasks) if any(t is x for x in order)]   # 보이는 줄들의 자리만 바꾼다
        for i, t in zip(slots, order):
            self.tasks[i] = t
        self._save()
        self._redraw_keep()

    def _delete(self, t):
        if not messagebox.askyesno(self.title_text,
                                   f"'{ws.render(t['title'], self.year, self.month)}'을(를) 목록에서 지울까요?",
                                   parent=self):
            return
        self.tasks = [x for x in self.tasks if x is not t]
        self._save()
        self._redraw_keep()

    def _set_due(self, t):
        if t["kind"] == "일반":
            ask = "언제까지 해야 하나요?\n예: 2026-12-05 또는 12-5   (비우면 기한 없음)"
            now = t.get("due") or ""
        else:
            ask = f"{t['kind']} 업무 — 그 달 며칠까지 해야 하나요?\n예: 15   ·   말일   (비우면 기한 없음)"
            now = "" if t.get("due") is None else ("말일" if t["due"] == 0 else str(t["due"]))
        while True:
            text = simpledialog.askstring("기한 넣기", ask, initialvalue=now, parent=self)
            if text is None:
                return
            try:
                due = ws.parse_due(text, t["kind"])
                break
            except ValueError as e:
                messagebox.showinfo("기한 넣기", str(e), parent=self)
                now = text
        if due is None:
            t.pop("due", None)
        else:
            t["due"] = due
        self._save()
        self._redraw_keep()

    def _rename(self, t):
        name = simpledialog.askstring(self.title_text, "새 업무 이름을 넣어 주세요.\n\n(" +
                                      ws.TOKEN_HELP.replace(", {년", ",\n{년") + ")",
                                      initialvalue=t["title"], parent=self)
        if name and name.strip():
            t["title"] = name.strip()
            self._save()
            self._redraw_keep()

    def add_tasks(self, new: list):
        if not new:
            return
        self.tasks.extend(new)
        self._save()
        self._draw()
        self.update_idletasks()
        self.cv.yview_moveto(0 if all(t["kind"] in ("일반", "매월") for t in new) else 1.0)

    def _add(self):
        if self.on_add:
            self.add_tasks(self.on_add(self) or [])
            return
        self._add_task()

    def _add_task(self):
        dlg = AddTaskDialog(self, self.k)
        self.wait_window(dlg)
        if dlg.result:
            self.add_tasks([dlg.result])


class ScheduleDialog(tk.Toplevel):
    """임대업무 일정표 창(지금은 [나의 공문 작성] 탭을 쓴다)."""

    def __init__(self, master, k: float = 1.0):
        super().__init__(master)
        self.title(TITLE)
        self.geometry(f"{int(720 * k)}x{int(760 * k)}")
        self.configure(background=ui_kit.PAGE)
        self.board = ScheduleBoard(self, k)
        self.board.pack(fill="both", expand=True)


class KindPicker(ttk.Frame):
    """구분(일반·매월·분기별·정해진 달) + 정해진 달이면 달 고르기."""

    HINTS = {"일반": "한 번", "매월": "달마다", "분기별": "1~4분기", "정해진 달": "고른 달마다"}

    def __init__(self, master, kind: str = "매월"):
        super().__init__(master)
        self.kind = tk.StringVar(value=kind)
        kinds = ttk.Frame(self)
        kinds.pack(anchor="w")
        for kd in ws.KINDS:
            ttk.Radiobutton(kinds, text=f"{kd} ({self.HINTS[kd]})", value=kd, variable=self.kind,
                            command=self._changed).pack(side="left", padx=(0, 10))
        self.months_box = ttk.Frame(self)
        self.month_vars = {}
        for m in range(1, 13):
            v = tk.BooleanVar(value=False)
            self.month_vars[m] = v
            ttk.Checkbutton(self.months_box, text=f"{m}월", variable=v).grid(row=(m - 1) // 6, column=(m - 1) % 6,
                                                                           sticky="w", padx=(0, 8))

    def _changed(self):
        if self.kind.get() == "정해진 달":
            self.months_box.pack(anchor="w", pady=(6, 0))
        else:
            self.months_box.pack_forget()

    def months(self) -> list[int]:
        return [m for m, v in self.month_vars.items() if v.get()]

    def check(self, parent) -> bool:
        if self.kind.get() == "정해진 달" and not self.months():
            messagebox.showinfo("구분", "할 달을 하나 이상 골라 주세요.", parent=parent)
            return False
        return True


def _center(win, master):
    win.update_idletasks()
    x = master.winfo_rootx() + max(0, (master.winfo_width() - win.winfo_reqwidth()) // 2)
    y = master.winfo_rooty() + max(0, (master.winfo_height() - win.winfo_reqheight()) // 3)
    win.geometry(f"+{x}+{y}")


class AddTaskDialog(tk.Toplevel):
    """새 업무: 이름 + 구분(일반·매월·분기별·정해진 달) + 정해진 달이면 달 고르기."""

    def __init__(self, master, k: float = 1.0):
        super().__init__(master)
        self.result = None
        self.title("업무 추가")
        self.transient(master.winfo_toplevel())
        self.resizable(False, False)
        self.configure(padx=20, pady=16)
        ttk.Label(self, text="업무 이름").grid(row=0, column=0, sticky="w", pady=4)
        self.name = ttk.Entry(self, width=40)
        self.name.grid(row=0, column=1, sticky="w", pady=4)
        ttk.Label(self, text="구분").grid(row=1, column=0, sticky="nw", pady=4)
        self.kp = KindPicker(self)
        self.kp.grid(row=1, column=1, sticky="w", pady=4)
        ttk.Label(self, text=ws.TOKEN_HELP.replace(", {년", ",\n{년"), foreground=ui_kit.SUB,
                  justify="left").grid(row=2, column=0, columnspan=2, sticky="w", pady=(10, 0))
        btns = ttk.Frame(self)
        btns.grid(row=3, column=0, columnspan=2, sticky="e", pady=(14, 0))
        ttk.Button(btns, text="추가", style="Accent.TButton", command=self._ok).pack(side="left", padx=6)
        ttk.Button(btns, text="취소", command=self.destroy).pack(side="left")
        self.bind("<Return>", lambda _e: self._ok())
        self.bind("<Escape>", lambda _e: self.destroy())
        _center(self, master)
        self.name.focus_set()
        self.grab_set()

    def _ok(self):
        name = self.name.get().strip()
        if not name:
            messagebox.showinfo("업무 추가", "업무 이름을 넣어 주세요.", parent=self)
            return
        if not self.kp.check(self):
            return
        self.result = ws.new_task(name, self.kp.kind.get(), self.kp.months())
        self.destroy()


class TemplatePickDialog(tk.Toplevel):
    """[나의 공문 작성 → 공문 넣기]: 등록된 서식 중 내 업무 공문을 골라(여러 개) 구분과 함께 넣는다.

    items: [(서식 키, 분야, 묶음, 이름)]. have: 이미 넣은 서식 키(목록에 '넣음'으로 보인다).
    result: [(서식 키, 이름)], kind, months.
    """

    def __init__(self, master, items: list, have: set, k: float = 1.0):
        super().__init__(master)
        # 업로드한 PDF로 만든 서식(묶음 'PDF로 넣은 서식')을 맨 위에
        items = sorted(items, key=lambda x: x[2] != UPLOAD_BUNDLE)
        self.items, self.have, self.result = items, have, None
        self.kind, self.months = "매월", []
        self.title("나의 공문에 넣기")
        self.transient(master.winfo_toplevel())
        self.geometry(f"{int(760 * k)}x{int(620 * k)}")
        self.configure(padx=16, pady=12)
        ttk.Label(self, text="내 업무 공문 고르기", font=(F, 13, "bold")).pack(anchor="w")
        ttk.Label(self, text="여러 개를 고를 수 있습니다(Ctrl·Shift + 누르기). 📄 = 업로드한 PDF 공문(맨 위). "
                             "이미 넣은 공문은 '넣음'으로 보입니다.",
                  foreground=ui_kit.SUB).pack(anchor="w", pady=(2, 8))
        bar = ttk.Frame(self)
        bar.pack(fill="x")
        ttk.Label(bar, text="찾기").pack(side="left")
        self.q = tk.StringVar()
        ent = ttk.Entry(bar, textvariable=self.q, width=30)
        ent.pack(side="left", padx=6)
        self.q.trace_add("write", lambda *_: self._fill())
        self.area = tk.StringVar(value="전체")
        areas = ["전체"] + ([UPLOAD_LABEL] if any(b == UPLOAD_BUNDLE for _, _, b, _ in items) else [])             + list(dict.fromkeys(a for _, a, _, _ in items))
        cb = ttk.Combobox(bar, state="readonly", values=areas, textvariable=self.area, width=12)
        cb.pack(side="left", padx=6)
        cb.bind("<<ComboboxSelected>>", lambda _e: self._fill())
        box = ttk.Frame(self)
        box.pack(fill="both", expand=True, pady=8)
        self.tv = ttk.Treeview(box, columns=("area", "bundle", "name", "have"), show="headings",
                               selectmode="extended")
        for c, t, w in (("area", "분야", 80), ("bundle", "묶음", 170), ("name", "공문", 380), ("have", "", 50)):
            self.tv.heading(c, text=t)
            self.tv.column(c, width=int(w * k), anchor="center" if c in ("area", "have") else "w",
                           stretch=c == "name")
        sb = ttk.Scrollbar(box, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        self.tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tv.bind("<Double-Button-1>", lambda _e: self._ok())
        row = ttk.Frame(self)
        row.pack(fill="x")
        ttk.Label(row, text="구분").pack(side="left", anchor="n", padx=(0, 8))
        self.kp = KindPicker(row, "매월")
        self.kp.pack(side="left")
        btns = ttk.Frame(self)
        btns.pack(fill="x", pady=(10, 0))
        ttk.Button(btns, text="취소", command=self.destroy).pack(side="right")
        ttk.Button(btns, text="고른 공문 넣기", style="Accent.TButton", command=self._ok).pack(side="right", padx=6)
        self.bind("<Escape>", lambda _e: self.destroy())
        self._fill()
        _center(self, master)
        ent.focus_set()
        self.grab_set()

    def _fill(self):
        q = self.q.get().strip().replace(" ", "")
        area = self.area.get()
        self.tv.delete(*self.tv.get_children())
        for n, (key, a, bundle, name) in enumerate(self.items):
            if area == UPLOAD_LABEL:
                if bundle != UPLOAD_BUNDLE:
                    continue
            elif area != "전체" and a != area:
                continue
            if q and q not in (name + bundle).replace(" ", ""):
                continue
            shown = ("📄 " + name) if bundle == UPLOAD_BUNDLE else name
            self.tv.insert("", "end", iid=str(n), values=(a, bundle, shown, "넣음" if key in self.have else ""))

    def _ok(self):
        sel = [self.items[int(i)] for i in self.tv.selection()]
        if not sel:
            messagebox.showinfo("나의 공문", "넣을 공문을 골라 주세요.", parent=self)
            return
        if not self.kp.check(self):
            return
        self.result = [(key, name) for key, _a, _b, name in sel]
        self.kind, self.months = self.kp.kind.get(), self.kp.months()
        self.destroy()
