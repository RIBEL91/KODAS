"""예비입주자 관리 창 — 관계철 엑셀 '해약 및 계약안내'처럼 생긴 표(사용자 요청 2026-12-03).

- 칸을 누르면 바로 적는다: 글자 칸은 입력칸, 날짜 칸은 달력(숫자를 치면 입력칸: 124 → 12월 4일), 평형은 목록.
- 노란 칸 = 다음에 할 일(명도일·예비자 전화안내일·계약 안내일·계약일·입주일), 빨간 글자 = 체결기한 지남, 빨간 줄 = 공사·보류.
- 고칠 때마다 바로 저장한다. 이름은 화면에는 다 보이고 파일에는 암호로 저장한다(waitlist.seal).
"""
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import ui_kit
import verify_log as vl
import waitlist as wl
from verify_view import CAL

F = ui_kit.FONT
ALL = "전체 평형"
HEAD_BG, YELLOW, RED_BG, GRID = "#4472c4", "#ffe699", "#ff5a5a", "#c9d1e0"


def show(v) -> str:
    return v.isoformat() if wl.is_date(v) else str(v or "")


class WaitlistDialog(tk.Toplevel):
    def __init__(self, master, cfg: dict, k: float = 1.0, on_types=None, on_change=None):
        super().__init__(master)
        self.cfg, self.k = cfg, k
        self.on_types = on_types          # 환경 설정 › 단지기본정보의 평형 칸을 여는 함수
        self.on_change = on_change        # 저장할 때마다 부른다(홈 '이달의 업무'를 다시 그린다)
        self.types_asked = False          # '평형 설정을 할까요?'에서 취소했으면 이 창에서는 다시 묻지 않는다
        self.title("예비입주자 관리")
        w = min(int(1540 * k), self.winfo_screenwidth() - 40)
        h = min(int(720 * k), self.winfo_screenheight() - 100)
        self.geometry(f"{w}x{h}")
        self.configure(background=ui_kit.PAGE)
        self.rows = wl.load()             # 파일이 깨졌으면 여기서 멈춘다(덮어쓰지 않게) — 부르는 쪽이 알린다
        self.view: list[dict] = []        # 지금 보이는 줄
        self.sel: tuple | None = None     # (줄 기록, 칸 번호)
        self.editor = None                # (줄 기록, 칸 번호, 입력칸, 처음 글자)
        self.rh, self.hh = int(27 * k), int(44 * k)
        self.xs = [0]
        self._build()
        if not self.rows:                 # 처음엔 한 줄을 넣어 둔다
            kinds = self._types()
            self.rows.append(wl.new_row(kinds[0] if kinds else ""))
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.after(30, self.draw)

    # ---------------- 화면 ----------------
    def _build(self):
        top = ttk.Frame(self, padding=(14, 12, 14, 2))
        top.pack(fill="x")
        ttk.Label(top, text="예비입주자 관리", font=(F, 15, "bold")).pack(side="left")
        self.sum_lbl = ttk.Label(top, foreground=ui_kit.PRIMARY_D, font=(F, 10, "bold"))
        self.sum_lbl.pack(side="left", padx=14)
        ttk.Button(top, text="⬆ 엑셀 가져오기", command=self._import).pack(side="right")
        ttk.Button(top, text="⬇ 엑셀로 받기", command=self._export).pack(side="right", padx=(0, 6))

        bar = ttk.Frame(self, padding=(14, 6, 14, 6))
        bar.pack(fill="x")
        ttk.Button(bar, text="＋ 행 추가", style="Accent.TButton", command=self._add).pack(side="left")
        ttk.Button(bar, text="행 삭제", command=self._delete).pack(side="left", padx=(6, 0))
        self.red_btn = ttk.Button(bar, text="빨간 줄(공사·보류)", command=lambda: self._flag(wl.RED))
        self.red_btn.pack(side="left", padx=(16, 0))
        self.done_btn = ttk.Button(bar, text="완료로 보내기", command=lambda: self._flag(wl.DONE))
        self.done_btn.pack(side="left", padx=(6, 0))
        self.show_done = tk.BooleanVar(value=False)
        self.done_chk = ttk.Checkbutton(bar, text="완료 보기", variable=self.show_done, command=self._refilter)
        self.done_chk.pack(side="left", padx=(16, 0))
        self.kind = tk.StringVar(value=ALL)
        self.kind_cb = ttk.Combobox(bar, textvariable=self.kind, state="readonly", width=10)
        self.kind_cb.pack(side="left", padx=(10, 0))
        self.kind_cb.bind("<<ComboboxSelected>>", lambda _e: self._refilter())
        ttk.Label(bar, foreground=ui_kit.SUB,
                  text="칸을 누르면 바로 적습니다 · 노란 칸 = 다음 할 일 · 날짜는 숫자만(124 → 12월 4일) · Tab 오른쪽 · Enter 아래 · Delete 지우기"
                  ).pack(side="right")

        self.status = ttk.Label(self, foreground=ui_kit.SUB, padding=(14, 2, 14, 10),
                                text="이름은 이 PC에서만 보이도록 암호로 저장합니다(다른 PC에서는 홍ㅇ동). 현관 비밀번호·전화번호는 적지 마세요.")
        self.status.pack(side="bottom", fill="x")
        box = tk.Frame(self, background=GRID, padx=1, pady=1)
        box.pack(fill="both", expand=True, padx=14)
        self.head = tk.Canvas(box, height=self.hh, background=HEAD_BG, highlightthickness=0)
        self.cv = tk.Canvas(box, background="white", highlightthickness=0, takefocus=1)
        ys = ttk.Scrollbar(box, orient="vertical", command=self._yview)
        xs = ttk.Scrollbar(box, orient="horizontal", command=self._xview)
        self.cv.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        box.grid_rowconfigure(1, weight=1)
        box.grid_columnconfigure(0, weight=1)
        self.head.grid(row=0, column=0, sticky="ew")
        self.cv.grid(row=1, column=0, sticky="nsew")
        ys.grid(row=0, column=1, rowspan=2, sticky="ns")
        xs.grid(row=2, column=0, sticky="ew")

        self.cv.bind("<Configure>", lambda _e: self.draw())
        self.cv.bind("<Button-1>", self._click)
        self.cv.bind("<Motion>", self._hover)
        self.cv.bind("<MouseWheel>", lambda e: (self._yview("scroll", -2 if e.delta > 0 else 2, "units"), "break")[1])
        self.cv.bind("<Shift-MouseWheel>",
                     lambda e: (self._xview("scroll", -2 if e.delta > 0 else 2, "units"), "break")[1])
        for key, dx, dy in (("<Left>", -1, 0), ("<Right>", 1, 0), ("<Up>", 0, -1), ("<Down>", 0, 1)):
            self.cv.bind(key, lambda _e, dx=dx, dy=dy: self._move(dx, dy))
        self.cv.bind("<Tab>", lambda _e: self._move(1, 0, edit=True))
        self.cv.bind("<Shift-Tab>", lambda _e: self._move(-1, 0))
        for key in ("<Return>", "<F2>", "<space>"):
            self.cv.bind(key, lambda _e: self._edit())
        self.cv.bind("<Delete>", lambda _e: self._clear())
        self.cv.bind("<Key>", self._type)

    def _yview(self, *a):
        self._close_editor(True)
        self.cv.yview(*a)

    def _xview(self, *a):
        self._close_editor(True)
        self.cv.xview(*a)
        self.head.xview_moveto(self.cv.xview()[0])

    def _types(self) -> list[str]:
        return wl.type_choices(self.cfg.get("complex_info"))

    def _refilter(self):
        self._close_editor(True)
        self.sel = None
        self.cv.yview_moveto(0)
        self.draw()

    def draw(self):
        """표를 다시 그린다(제목은 따로 두어 세로로 굴려도 그대로 보인다)."""
        k, cv, head = self.k, self.cv, self.head
        self.view = [r for r in self.rows if (self.show_done.get() or not wl.is_done(r))
                     and self.kind.get() in (ALL, str(r.get("평형") or ""))]
        if self.sel and not any(r is self.sel[0] for r in self.view):
            self.sel = None
        xs = [0]
        for c in wl.COLS:
            xs.append(xs[-1] + int(c.width * k))
        xs[-1] = max(xs[-1], cv.winfo_width())          # 비고가 남는 자리를 채운다
        self.xs = xs
        total, n = xs[-1], len(self.view)
        cv.delete("all")
        head.delete("all")
        for i, c in enumerate(wl.COLS):
            head.create_text((xs[i] + xs[i + 1]) / 2, self.hh / 2, text=c.head or c.key, fill="white",
                             font=(F, 10, "bold"), justify="center")
            head.create_line(xs[i + 1], 0, xs[i + 1], self.hh, fill="#7f9fd8")
        kinds = sorted({str(r.get("평형") or "") for r in self.rows} - {""}, key=wl.type_key)
        tint = {t: ("#dfe8fd", "#fdf0d5", "#dff3e6", "#efe6fb", "#fde4e4")[i % 5] for i, t in enumerate(kinds)}
        for r, rec in enumerate(self.view):
            y, done = r * self.rh, wl.is_done(rec)
            hot, late = wl.hot_cells(rec), wl.overdue(rec)
            if rec.get(wl.RED):
                cv.create_rectangle(0, y, total, y + self.rh, fill=RED_BG, width=0)
            elif done:
                cv.create_rectangle(0, y, total, y + self.rh, fill="#f1f3f7", width=0)
            for i, c in enumerate(wl.COLS):
                x0, x1 = xs[i], xs[i + 1]
                if i == 0 and not rec.get(wl.RED):
                    cv.create_rectangle(x0, y, x1, y + self.rh, width=0, fill=tint.get(str(rec.get("평형")), "white"))
                if c.key in hot:
                    cv.create_rectangle(x0, y, x1, y + self.rh, fill=YELLOW, width=0)
                text = show(rec.get(c.key))
                if not text:
                    continue
                slow = c.key == wl.CHECK and not done            # 입주가 늦어지는 이유
                color = "white" if rec.get(wl.RED) else ui_kit.MUTED if done else \
                    ui_kit.DANGER if late and c.key == "계약 체결기한" else "#c25e00" if slow else ui_kit.TEXT
                bold = i == 0 or rec.get(wl.RED) or slow or (late and c.key == "계약 체결기한")
                cv.create_text((x0 + x1) / 2, y + self.rh / 2, text=self._fit(text, x1 - x0 - 8), fill=color,
                               font=(F, 10, "bold") if bold else (F, 10))
            cv.create_line(0, y + self.rh, total, y + self.rh, fill=GRID)
        for x in xs[1:]:
            cv.create_line(x, 0, x, n * self.rh, fill=GRID)
        sx = xs[wl.SPLIT]
        cv.create_line(sx, 0, sx, n * self.rh, fill="#111111", width=max(2, int(3 * k)))
        head.create_line(sx, 0, sx, self.hh, fill="#111111", width=max(2, int(3 * k)))
        if not n:
            cv.create_text(20, 24, anchor="w", fill=ui_kit.SUB, font=(F, 10),
                           text="보여 줄 줄이 없습니다 — [＋ 행 추가]를 누르거나 위 '완료 보기'·평형을 바꿔 보세요.")
        cv.configure(scrollregion=(0, 0, total, max(n * self.rh + 4, cv.winfo_height())), yscrollincrement=self.rh)
        head.configure(scrollregion=(0, 0, total, self.hh))
        head.xview_moveto(cv.xview()[0])
        self._box()
        cnt = wl.counts(self.rows)
        self.sum_lbl.config(text=" · ".join(f"{a} {b}" for a, b in cnt.items() if a != "완료" and (b or a == "진행")))
        self.done_chk.config(text=f"완료 보기 ({cnt['완료']})")
        self.kind_cb.config(values=[ALL] + kinds)

    def _fit(self, text: str, width: int) -> str:
        from tkinter import font as tkfont
        if not hasattr(self, "_font"):
            self._font = tkfont.Font(self, (F, 10))
        text = text.replace("\n", " ")
        if self._font.measure(text) <= width:
            return text
        while text and self._font.measure(text + "…") > width:
            text = text[:-1]
        return text + "…"

    def _box(self):
        """고른 칸의 네모 테두리와 줄 단추 글자."""
        self.cv.delete("box")
        rec = self.sel[0] if self.sel else None
        self.red_btn.config(text="빨간 줄 풀기" if rec and rec.get(wl.RED) else "빨간 줄(공사·보류)")
        self.done_btn.config(text="완료 풀기" if rec and wl.is_done(rec) else "완료로 보내기")
        if rec is not None:
            x, y, w, h = self._cell(*self.sel)
            self.cv.create_rectangle(x + 1, y + 1, x + w - 1, y + h - 1, outline=ui_kit.PRIMARY, width=2, tags="box")

    def _index(self, rec) -> int:
        return next(i for i, r in enumerate(self.view) if r is rec)

    def _cell(self, rec, c: int) -> tuple:
        return self.xs[c], self._index(rec) * self.rh, self.xs[c + 1] - self.xs[c], self.rh

    def _see(self):
        """고른 칸이 보이게 굴린다."""
        x, y, w, h = self._cell(*self.sel)
        cv = self.cv
        x0, y0, vw, vh = cv.canvasx(0), cv.canvasy(0), cv.winfo_width(), cv.winfo_height()
        if y < y0 or y + h > y0 + vh:
            cv.yview_moveto(max(0, y if y < y0 else y + h - vh + self.rh) / max(1, len(self.view) * self.rh + 4))
        if x < x0 or x + w > x0 + vw:
            cv.xview_moveto(max(0, x if x < x0 else x + w - vw) / self.xs[-1])
            self.head.xview_moveto(cv.xview()[0])

    # ---------------- 고르기 ----------------
    def _at(self, e):
        x, y = self.cv.canvasx(e.x), self.cv.canvasy(e.y)
        r = int(y // self.rh)
        c = next((i for i in range(len(wl.COLS)) if self.xs[i] <= x < self.xs[i + 1]), None)
        return (self.view[r], c) if c is not None and 0 <= r < len(self.view) else None

    def _hover(self, e):
        hit = self._at(e)
        self.cv.config(cursor="" if not hit else "xterm" if wl.COLS[hit[1]].kind == "text" else "hand2")

    def _click(self, e):
        hit = self._at(e)
        self._close_editor(True)
        if hit is None or not any(r is hit[0] for r in self.view):
            self.cv.focus_set()
            return "break"
        self.sel = hit
        self._box()
        self._edit()
        return "break"

    def _move(self, dx: int, dy: int, edit: bool = False):
        if not self.view:
            return "break"
        if not self.sel:
            self.sel = (self.view[0], 0)
        else:
            rec, c = self.sel
            r, c = self._index(rec) + dy, c + dx
            if c >= len(wl.COLS):
                r, c = r + 1, 0
            elif c < 0:
                r, c = r - 1, len(wl.COLS) - 1
            if not 0 <= r < len(self.view):
                return "break"
            self.sel = (self.view[r], c)
        self._see()
        self._box()
        self.cv.focus_set()
        if edit and wl.COLS[self.sel[1]].kind == "text":     # 글자 칸은 바로 입력칸을 연다(한글이 끊기지 않게)
            self._edit()
        return "break"

    # ---------------- 칸 고치기 ----------------
    def _type(self, e):
        if e.char and e.char.isprintable() and not e.state & 0x4:
            self._edit(first=e.char)
            return "break"

    def _edit(self, first: str | None = None):
        self._close_editor(True)               # 열린 칸이 있으면 먼저 저장한다
        if not self.sel:
            return "break"
        self._see()
        rec, c = self.sel
        col = wl.COLS[c]
        if col.kind == "type" and first is None and self._ask_types():
            return "break"
        x, y, w, h = self._cell(rec, c)
        start = show(rec.get(col.key))
        if col.kind == "date" and first is None:
            ed = ui_kit.fixed_date_entry(self.cv, "y-mm-dd", CAL, font=(F, 10))
            if wl.is_date(rec.get(col.key)):
                ed.set_date(rec[col.key])
            ed.delete(0, "end")
            ed.insert(0, start)
            ed.bind("<<DateEntrySelected>>", lambda _e: self._commit(ed))
            ed.bind("<Key>", self._date_key)           # 달력이 열려 있어도 숫자를 치면 바로 적는다
            self.after(40, lambda: ed.winfo_exists() and (ed.drop_down(), ed._top.bind("<Key>", self._date_key)))
        elif col.kind == "check":                  # 담당자 확인: 목록에서만 고른다(맨 아래 빈칸 = 지우기)
            ed = ttk.Combobox(self.cv, values=[*wl.CHECKS, ""], state="readonly", font=(F, 10))
            ed.set(start)
            ed.bind("<<ComboboxSelected>>", lambda _e: self._commit(ed))
            self.after(30, lambda: ed.winfo_exists() and ed.event_generate("<Down>"))
        elif col.kind == "type":
            ed = ttk.Combobox(self.cv, values=self._types(), font=(F, 10))
            ed.insert(0, start if first is None else first)
            ed.bind("<<ComboboxSelected>>", lambda _e: self._commit(ed))
            if first is None and self._types():
                self.after(30, lambda: ed.winfo_exists() and ed.event_generate("<Down>"))
        else:
            ed = ttk.Entry(self.cv, font=(F, 10))
            ed.insert(0, start if first is None else first)
            if first is None:
                ed.select_range(0, "end")
            ed.icursor("end")
        ed.place(x=x - self.cv.canvasx(0), y=y - self.cv.canvasy(0),
                 width=max(w, int((112 if col.kind == "date" else 60) * self.k)), height=h + 1)
        ed.bind("<Return>", lambda _e: self._commit(ed, 0, 1))
        ed.bind("<Tab>", lambda _e: self._commit(ed, 1, 0))
        ed.bind("<Escape>", lambda _e: (self._close_editor(False), "break")[1])
        ed.bind("<FocusOut>", lambda _e: self.after(10, lambda: self._focus_out(ed)))
        self.editor = (rec, c, ed, start)
        ed.focus_set()
        return "break"

    def _date_key(self, e):
        """날짜 칸에서 숫자를 치면 달력을 닫고 그 숫자부터 적는 입력칸으로 바꾼다."""
        if e.char and e.char in "0123456789":
            self._edit(first=e.char)
            if self.editor:
                self.editor[2].focus_force()           # 달력 창에 있던 포커스를 가져온다
        return "break"

    def _ask_types(self) -> bool:
        """고를 평형이 없으면(처음 쓰는 사람) 평형 설정을 할지 묻고, [확인]이면 단지기본정보로 간다."""
        if self._types() or self.types_asked or self.on_types is None:
            return False
        if messagebox.askokcancel("평형 설정", "고를 평형이 아직 없습니다.\n평형 설정을 할까요?\n\n"
                                  "[확인]을 누르면 환경 설정 › 단지기본정보의 평형 칸으로 갑니다.\n"
                                  "평형을 적고 [저장]하면 이 표에서 골라 쓸 수 있습니다.", parent=self):
            self.on_types()
            return True
        self.types_asked = True
        self.status.config(text="평형은 칸에 직접 적어도 됩니다(예: 36형).", foreground=ui_kit.SUB)
        return False

    def goto(self, rec: dict, key: str):
        """홈 '이달의 업무'에서 눌렀을 때: 그 세대 줄의 key 칸을 골라 보여 준다."""
        self._close_editor(True)
        same = ("동", "호", "이름", "계약 안내일", "해약일")
        hit = next((r for r in self.rows if all((r.get(k) or "") == (rec.get(k) or "") for k in same)), None)
        if hit is None:
            return
        self.kind.set(ALL)
        self.draw()
        if any(r is hit for r in self.view):
            self.sel = (hit, wl.KEYS.index(key))
            self._see()
            self._box()
            self.cv.focus_set()

    def types_saved(self):
        """단지기본정보에서 평형을 저장한 뒤: 이 창을 다시 앞으로 부른다."""
        self.types_asked = False
        self.deiconify()
        self.lift()
        self.cv.focus_set()
        self.status.config(text=f"✅ 평형을 적용했습니다: {', '.join(self._types())} — 평형 칸을 눌러 고르세요.",
                           foreground=ui_kit.SUB)

    def _focus_out(self, ed):
        if not self.editor or self.editor[2] is not ed:
            return
        try:
            focus = self.focus_get()
        except (KeyError, tk.TclError):            # 콤보 펼침 목록에 포커스가 있을 때
            return
        if focus is None or str(focus).startswith(str(ed)):
            return
        self._commit(ed, focus=False)

    def _close_editor(self, commit: bool):
        if self.editor:
            ed = self.editor[2]
            if commit:
                self._commit(ed, focus=False)
            else:
                self.editor = None
                ed.destroy()
                self.cv.focus_set()

    def _commit(self, ed, dx: int = 0, dy: int = 0, focus: bool = True):
        if not self.editor or self.editor[2] is not ed:
            return "break"
        rec, c, _ed, start = self.editor
        raw = ed.get().strip()
        self.editor = None
        ed.destroy()
        if raw != start:
            self._put(rec, c, raw)
        if focus:
            self.cv.focus_set()
            if dx or dy:
                if self.sel:
                    self._move(dx, dy, edit=bool(dx))
        return "break"

    def _put(self, rec: dict, c: int, raw: str):
        col = wl.COLS[c]
        if col.key == "비고" and wl.has_door_code(raw) and messagebox.askyesno(
                "현관 비밀번호", "비고에 현관 비밀번호가 들어 있습니다.\n파일에 남지 않게 비밀번호를 빼고 저장할까요?",
                parent=self):
            raw = wl.drop_door_code(raw)
        val = wl.quick_date(raw) if col.kind == "date" else wl.type_name(raw) if col.key == "평형" else raw
        auto = wl.set_value(rec, col.key, val)
        if col.key == "평형":
            wl.arrange(self.rows)
            if self.kind.get() not in (ALL, val):
                self.kind.set(ALL)
        note = f" · {', '.join(f'{k} {show(rec[k])}' for k in auto)} 자동으로 채움" if auto else ""
        if col.kind == "date" and isinstance(val, str) and val:
            note = f" · ⚠ '{val}'은 날짜로 읽지 못해 글자 그대로 넣었습니다(예: 1204 또는 2026-12-04)"
        elif col.key == wl.CHECK and val == wl.MOVED:
            note = " · 입주완료라 완료로 옮겼습니다('완료 보기'에서 볼 수 있습니다)"
        self._saved(note)

    def _saved(self, note: str = ""):
        try:
            wl.save(self.rows)
            self.status.config(text="✅ 저장했습니다" + note, foreground=ui_kit.SUB)
            if self.on_change:
                self.on_change()
        except OSError as ex:
            self.status.config(text=f"⚠ 저장하지 못했습니다: {ex}", foreground=ui_kit.DANGER)
        self.draw()

    def _clear(self):
        if self.sel and self.sel[0].get(wl.COLS[self.sel[1]].key):
            self.sel[0][wl.COLS[self.sel[1]].key] = ""
            self._saved()
        return "break"

    # ---------------- 줄 ----------------
    def _add(self):
        """고른 줄 바로 아래(같은 평형)에, 고른 줄이 없으면 맨 아래에 빈 줄을 넣는다."""
        self._close_editor(True)
        kinds = self._types()
        cur = self.sel[0] if self.sel else None
        kind = str(cur.get("평형") or "") if cur else (self.kind.get() if self.kind.get() != ALL else
                                                     kinds[-1] if kinds else "")
        rec = wl.new_row(kind)
        at = next((i for i, r in enumerate(self.rows) if r is cur), len(self.rows) - 1) + 1
        self.rows.insert(at, rec)
        wl.arrange(self.rows)
        self._saved(" · 새 줄을 넣었습니다")
        self.sel = (rec, 0 if not kind else 2)
        self._see()
        self._box()
        self._edit()

    def _need_row(self, what: str):
        self._close_editor(True)
        if not self.sel:
            messagebox.showinfo(what, "표에서 줄을 먼저 눌러 주세요.", parent=self)
            return None
        return self.sel[0]

    def _delete(self):
        rec = self._need_row("행 삭제")
        if rec is None:
            return
        name = " ".join(x for x in (show(rec.get("평형")), f"{rec['동']}동" if rec.get("동") else "",
                                    f"{rec['호']}호" if rec.get("호") else "", show(rec.get("이름"))) if x)
        if wl.is_blank(rec) or messagebox.askyesno("행 삭제", f"'{name}' 줄을 지울까요?", parent=self):
            self.rows[:] = [r for r in self.rows if r is not rec]
            self.sel = None
            self._saved(" · 줄을 지웠습니다")

    def _flag(self, key: str):
        rec = self._need_row("줄 표시")
        if rec is None:
            return
        if key == wl.DONE and wl.is_done(rec):       # 완료 풀기: '입주완료'로 끝난 줄이면 그것도 지운다
            rec[key] = False
            if rec.get(wl.CHECK) == wl.MOVED:
                rec[wl.CHECK] = ""
        else:
            rec[key] = not rec.get(key)
        self._saved((" · 완료로 옮겼습니다('완료 보기'에서 볼 수 있습니다)" if rec[key] else " · 완료를 풀었습니다")
                    if key == wl.DONE else "")

    # ---------------- 엑셀 ----------------
    def _export(self):
        self._close_editor(True)
        import datetime as dt
        path = filedialog.asksaveasfilename(parent=self, title="엑셀로 받기", defaultextension=".xlsx",
                                            initialfile=f"예비입주자 관리_{dt.date.today():%Y%m%d}.xlsx",
                                            initialdir=os.path.expanduser("~\\Desktop"), filetypes=[("엑셀", "*.xlsx")])
        if not path:
            return
        try:
            n = wl.write_xlsx(self.rows, path)
        except OSError as ex:
            messagebox.showerror("엑셀로 받기", f"저장하지 못했습니다(파일이 열려 있으면 닫아 주세요).\n{ex}", parent=self)
            return
        self.status.config(text=f"✅ 엑셀로 받았습니다 — {n}줄 ({os.path.basename(path)})", foreground=ui_kit.SUB)
        ui_kit.open_path(path, self)

    def _import(self):
        self._close_editor(True)
        path = filedialog.askopenfilename(parent=self, title="예비입주자 엑셀 고르기(해약 및 계약안내 시트)",
                                          initialdir=os.path.expanduser("~\\Desktop"),
                                          filetypes=[("엑셀", "*.xlsx *.xlsm")])
        if not path:
            return
        try:
            rows, doors = wl.read_xlsx(path)
        except Exception as ex:
            messagebox.showerror("엑셀 가져오기", f"엑셀을 읽지 못했습니다.\n{ex}", parent=self)
            return
        if not rows:
            messagebox.showinfo("엑셀 가져오기", "가져올 줄이 없습니다.", parent=self)
            return
        trial = [dict(r) for r in self.rows]
        n = wl.fill_names(trial, rows)
        if n:                      # 예전에 가려서 저장한 이름: 표는 그대로 두고 이름만 채울 수 있다
            ans = messagebox.askyesnocancel(
                "엑셀 가져오기", f"표에 가려진 이름 {n}건을 이 엑셀에서 찾았습니다.\n\n"
                "[예] 표는 그대로 두고 이름만 채웁니다.\n[아니오] 표 전체를 엑셀 내용으로 바꿉니다(한 번 더 묻습니다).", parent=self)
            if ans is None:
                return
            if ans:
                wl.fill_names(self.rows, rows)
                self._saved(f" · 이름 {n}건을 채웠습니다")
                return
        done = sum(wl.is_done(r) for r in rows)
        have = sum(not wl.is_blank(r) for r in self.rows)
        msg = (f"{len(rows)}줄을 찾았습니다(진행 {len(rows) - done} · 완료 {done}).\n\n"
               "· 엑셀에서 숨긴 줄과 전입(담당자 확인 입주완료)을 적은 줄은 완료로 넣습니다.\n· 이름은 이 PC에서만 보이도록 암호로 저장합니다.\n"
               + (f"· 비고의 현관 비밀번호 {doors}건은 빼고 넣습니다.\n" if doors else "")
               + (f"\n지금 표의 {have}줄은 이 엑셀 내용으로 바뀝니다(먼저 백업).\n" if have else "") + "\n가져올까요?")
        if not messagebox.askyesno("엑셀 가져오기", msg, parent=self):
            return
        try:
            wl.backup()
        except OSError as ex:
            messagebox.showerror("엑셀 가져오기", f"지금 표를 백업하지 못해 멈췄습니다.\n{ex}", parent=self)
            return
        self.rows[:] = rows
        self.sel = None
        self.kind.set(ALL)
        self._saved(f" · 엑셀에서 {len(rows)}줄을 가져왔습니다")

    def _close(self):
        self._close_editor(True)
        self.destroy()
