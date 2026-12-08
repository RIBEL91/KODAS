"""엑셀 시트를 엑셀 화면처럼 그대로 그리는 캔버스(권리의무승계 서류 화면).

엑셀이 알려 준 열 너비·행 높이(포인트)와 파일의 병합·테두리·글꼴·채우기·맞춤으로 그린다.
- 칸을 누르면 고르고, 두 번 누르거나 F2·Enter·글자를 치면 그 자리에서 고친다(Enter 저장 후 다음 칸, Esc 취소).
- 고칠 수 있는 칸·종류·목록은 화면(succession_view)이 정한다.
- Ctrl+마우스 휠 또는 확대·축소 단추로 크기 조절. 파란 점선 = 인쇄 쪽 나눔.
"""
from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

from succession_book import CellStyle, Layout

PT = 96 / 72                    # 1포인트 = 1.333픽셀(100%)
GRID = "#e1e1e1"
SEL = "#217346"                 # 엑셀 고른 칸 초록
EDITABLE_TINT = "#2563eb"
_DEFAULT = CellStyle()
BORDER_W = {"thin": 1, "hair": 1, "dotted": 1, "dashed": 1, "dashDot": 1, "dashDotDot": 1,
            "medium": 2, "mediumDashed": 2, "mediumDashDot": 2, "mediumDashDotDot": 2, "slantDashDot": 2,
            "thick": 3, "double": 1}
BORDER_DASH = {"hair": (1, 1), "dotted": (1, 2), "dashed": (4, 2), "dashDot": (4, 2, 1, 2),
               "dashDotDot": (4, 2, 1, 2, 1, 2), "mediumDashed": (5, 2), "mediumDashDot": (5, 2, 1, 2),
               "mediumDashDotDot": (5, 2, 1, 2, 1, 2), "slantDashDot": (5, 2, 1, 2)}


class SheetCanvas(ttk.Frame):
    def __init__(self, master, k: float = 1.0, editable=None, kind=None, choices=None, on_commit=None,
                 on_menu=None, grid: bool = True):
        super().__init__(master)
        self.k = k
        self.zoom = 1.0
        self.grid_on = grid
        self.editable = editable or (lambda r, c: False)     # (r, c) → 고칠 수 있나
        self.kind = kind or (lambda r, c: "text")             # (r, c) → text/date/money/num/area/mark/reason
        self.choices = choices or (lambda r, c: None)         # (r, c) → 목록(콤보) 또는 None
        self.on_commit = on_commit or (lambda r, c, v: None)  # 고친 값 저장
        self.on_menu = on_menu                                # 오른쪽 단추 (r, c, x_root, y_root)
        self.lay: Layout | None = None
        self.shown: dict = {}
        self.raw: dict = {}
        self.marked: set = set()                              # 수식을 글자로 바꾼 칸(주황 삼각형)
        self.sel: tuple | None = None
        self.editor = None
        self._fonts: dict = {}
        self.cv = tk.Canvas(self, background="#ffffff", highlightthickness=0)
        ys = ttk.Scrollbar(self, orient="vertical", command=self.cv.yview)
        xs = ttk.Scrollbar(self, orient="horizontal", command=self.cv.xview)
        self.cv.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        self.cv.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self.cv.bind("<Button-1>", self._click)
        self.cv.bind("<Double-Button-1>", self._double)
        self.cv.bind("<Button-3>", self._right)
        self.cv.bind("<Key>", self._key)
        self.cv.bind("<Enter>", lambda _e: self._wheel(True))
        self.cv.bind("<Leave>", lambda _e: self._wheel(False))

    # ---------------- 자료 ----------------
    def set_layout(self, lay: Layout):
        self.lay = lay
        self.sel = None

    def set_texts(self, shown: dict, raw: dict, heights: list | None = None):
        self.shown, self.raw = shown, raw
        if heights and self.lay is not None and len(heights) == len(self.lay.row_h):
            self.lay.row_h = heights
        self.draw()

    def set_zoom(self, z: float):
        self.zoom = max(0.5, min(2.5, z))
        self.draw()

    # ---------------- 좌표 ----------------
    @property
    def z(self) -> float:
        return PT * self.k * self.zoom

    def _edges(self):
        lay = self.lay
        xs, x = [0.0], 0.0
        for w in lay.col_w:
            x += w * self.z
            xs.append(x)
        ys, y = [0.0], 0.0
        for h in lay.row_h:
            y += h * self.z
            ys.append(y)
        return xs, ys

    def _merge_of(self, r, c):
        for m in self.lay.merges:
            if m[0] <= r <= m[2] and m[1] <= c <= m[3]:
                return m
        return None

    def _rect(self, r, c):
        """칸(병합이면 병합 전체)의 화면 사각형."""
        r1, c1 = self.lay.area[0], self.lay.area[1]
        m = self._merge_of(r, c) or (r, c, r, c)
        return (self.xs[m[1] - c1], self.ys[m[0] - r1], self.xs[m[3] - c1 + 1], self.ys[m[2] - r1 + 1])

    def _cell_at(self, x, y):
        if self.lay is None:
            return None
        import bisect
        i = bisect.bisect_right(self.ys, y) - 1
        j = bisect.bisect_right(self.xs, x) - 1
        if i < 0 or j < 0 or i >= len(self.lay.row_h) or j >= len(self.lay.col_w):
            return None
        r, c = self.lay.area[0] + i, self.lay.area[1] + j
        m = self._merge_of(r, c)
        return (m[0], m[1]) if m else (r, c)

    def _font(self, st: CellStyle) -> tkfont.Font:
        px = max(6, round(st.size * self.z))
        key = (st.font, px, st.bold, st.italic, st.underline)
        f = self._fonts.get(key)
        if f is None:
            f = tkfont.Font(family=st.font, size=-px, weight="bold" if st.bold else "normal",
                            slant="italic" if st.italic else "roman", underline=st.underline)
            self._fonts[key] = f
        return f

    # ---------------- 그리기 ----------------
    def draw(self):
        cv = self.cv
        cv.delete("all")
        if self.lay is None:
            return
        keep = self.editor                      # 고치는 중이면 다시 그린 뒤 그 칸에 다시 띄운다
        lay = self.lay
        self.xs, self.ys = self._edges()
        r1, c1, r2, c2 = lay.area
        W, H = self.xs[-1], self.ys[-1]
        cv.configure(scrollregion=(-10, -10, W + 20, H + 20))
        covered = {}
        for m in lay.merges:
            for r in range(m[0], m[2] + 1):
                for c in range(m[1], m[3] + 1):
                    covered[(r, c)] = m
        # 칸 바탕(채우기)·눈금
        for r in range(r1, r2 + 1):
            if lay.row_h[r - r1] <= 0:
                continue
            for c in range(c1, c2 + 1):
                if lay.col_w[c - c1] <= 0:
                    continue
                m = covered.get((r, c))
                if m and (r, c) != (m[0], m[1]):
                    continue
                x0, y0, x1, y1 = self._rect(r, c)
                st = lay.styles.get((r, c), _DEFAULT)
                if st.fill:
                    cv.create_rectangle(x0, y0, x1, y1, fill=st.fill, outline="")
                elif self.grid_on:
                    cv.create_rectangle(x0, y0, x1, y1, fill="", outline=GRID)
        # 글자
        for (r, c), text in self.shown.items():
            if not (r1 <= r <= r2 and c1 <= c <= c2):
                continue
            m = covered.get((r, c))
            if m and (r, c) != (m[0], m[1]):
                continue
            if lay.row_h[r - r1] <= 0 or lay.col_w[c - c1] <= 0:
                continue
            self._text(r, c, text, covered)
        # 테두리
        for (r, c), st in lay.styles.items():
            if not st.borders or lay.row_h[r - r1] <= 0 or lay.col_w[c - c1] <= 0:
                continue
            x0, y0 = self.xs[c - c1], self.ys[r - r1]
            x1, y1 = self.xs[c - c1 + 1], self.ys[r - r1 + 1]
            m = covered.get((r, c))
            for side, (style, color) in st.borders.items():
                if m is not None:               # 병합 칸 안쪽 선은 엑셀처럼 그리지 않는다
                    if (side == "left" and c != m[1]) or (side == "right" and c != m[3]) \
                            or (side == "top" and r != m[0]) or (side == "bottom" and r != m[2]):
                        continue
                pts = {"left": (x0, y0, x0, y1), "right": (x1, y0, x1, y1),
                       "top": (x0, y0, x1, y0), "bottom": (x0, y1, x1, y1)}[side]
                w = BORDER_W.get(style, 1)
                kw = dict(fill=color, width=w)
                if style in BORDER_DASH:
                    kw["dash"] = BORDER_DASH[style]
                if style == "double":
                    dx, dy = (1.5, 0) if side in ("left", "right") else (0, 1.5)
                    cv.create_line(pts[0] - dx, pts[1] - dy, pts[2] - dx, pts[3] - dy, **kw)
                    cv.create_line(pts[0] + dx, pts[1] + dy, pts[2] + dx, pts[3] + dy, **kw)
                else:
                    cv.create_line(*pts, **kw)
        # 수식을 글자로 바꾼 칸 표시
        for (r, c) in self.marked:
            if r1 <= r <= r2 and c1 <= c <= c2:
                x0, y0, _x1, _y1 = self._rect(r, c)
                s = 6 * self.k
                cv.create_polygon(x0 + 1, y0 + 1, x0 + s, y0 + 1, x0 + 1, y0 + s, fill="#f59e0b", outline="")
        # 쪽 나눔
        for br in lay.breaks:
            if r1 < br <= r2:
                y = self.ys[br - r1]
                cv.create_line(0, y, W, y, fill="#3b82f6", dash=(6, 4), width=1)
        self._draw_sel()
        if keep is not None:
            r, c, w, _win, var, before = keep
            x0, y0, x1, y1 = self._rect(r, c)
            win = cv.create_window(x0, y0, window=w, anchor="nw", width=max(x1 - x0, 90 * self.k),
                                   height=max(y1 - y0, 22 * self.k))
            self.editor = (r, c, w, win, var, before)

    def _text(self, r, c, text, covered):
        lay = self.lay
        r1, c1 = lay.area[0], lay.area[1]
        st = lay.styles.get((r, c), _DEFAULT)
        raw = self.raw.get((r, c))
        x0, y0, x1, y1 = self._rect(r, c)
        f = self._font(st)
        h = st.h
        if h == "general":
            h = "right" if isinstance(raw, (int, float)) and not isinstance(raw, bool) else "left"
        h = {"centerContinuous": "center", "distributed": "center", "justify": "left", "fill": "left"}.get(h, h)
        v = st.v if st.v in ("top", "center", "bottom") else "center"
        pad = max(2.0, 2 * self.z)
        lpad = pad + st.indent * 9 * self.z
        merged = (r, c) in covered
        anchor = {"top": "n", "center": "", "bottom": "s"}[v] + {"left": "w", "center": "", "right": "e"}[h]
        anchor = anchor or "center"
        y = {"top": y0 + 1, "center": (y0 + y1) / 2, "bottom": y1 - 1}[v]
        if st.wrap or "\n" in text:
            width = max(4, x1 - x0 - lpad - pad) if st.wrap else 0
            x = {"left": x0 + lpad, "center": (x0 + x1) / 2, "right": x1 - pad}[h]
            self.cv.create_text(x, y, text=text, font=f, fill=st.color, anchor=anchor, width=width, justify=h)
            return
        tw = f.measure(text)
        if st.shrink and tw > x1 - x0 - 2 * pad and tw > 0:
            st2 = CellStyle(**{**st.__dict__, "size": st.size * (x1 - x0 - 2 * pad) / tw})
            f = self._font(st2)
            tw = f.measure(text)
        avail = x1 - x0 - lpad - pad
        if tw > avail and not merged:
            def empty(cc):
                return (r, cc) not in self.shown and (r, cc) not in covered and c1 <= cc <= lay.area[3]
            if h in ("left", "center"):
                cc = c + 1
                while tw > x1 - x0 - lpad - pad and empty(cc):
                    x1 = self.xs[cc - c1 + 1]
                    cc += 1
            if h in ("right", "center"):
                cc = c - 1
                while tw > x1 - x0 - lpad - pad and empty(cc):
                    x0 = self.xs[cc - c1]
                    cc -= 1
            avail = x1 - x0 - lpad - pad
        if tw > avail + 1:
            if isinstance(raw, (int, float)) and not isinstance(raw, bool):
                text = "#" * max(1, int(avail // max(1, f.measure("#"))))
            else:
                lo, hi = 0, len(text)
                while lo < hi:
                    mid = (lo + hi + 1) // 2
                    if f.measure(text[:mid]) <= avail + 1:
                        lo = mid
                    else:
                        hi = mid - 1
                text = text[:lo]
                if h == "center":
                    x0, x1 = self._rect(r, c)[0], self._rect(r, c)[2]
        x = {"left": x0 + lpad, "center": (x0 + x1) / 2, "right": x1 - pad}[h]
        self.cv.create_text(x, y, text=text, font=f, fill=st.color, anchor=anchor)

    def _draw_sel(self):
        self.cv.delete("sel")
        if not self.sel or self.lay is None:
            return
        x0, y0, x1, y1 = self._rect(*self.sel)
        self.cv.create_rectangle(x0, y0, x1, y1, outline=SEL, width=2, tags="sel")

    # ---------------- 마우스·자판 ----------------
    def _wheel(self, on: bool):
        if on:
            self.cv.bind_all("<MouseWheel>", self._on_wheel)
        else:
            self.cv.unbind_all("<MouseWheel>")

    def _on_wheel(self, e):
        if e.state & 0x4:                       # Ctrl → 확대·축소
            self.set_zoom(self.zoom * (1.1 if e.delta > 0 else 1 / 1.1))
        elif e.state & 0x1:                     # Shift → 가로
            self.cv.xview_scroll(int(-e.delta / 120) * 3, "units")
        else:
            self.cv.yview_scroll(int(-e.delta / 120) * 3, "units")

    def _xy(self, e):
        return self.cv.canvasx(e.x), self.cv.canvasy(e.y)

    def _click(self, e):
        self.cv.focus_set()
        cell = self._cell_at(*self._xy(e))
        if self.editor is not None:
            self._close_editor(True)
        if cell:
            self.sel = cell
            self._draw_sel()

    def _double(self, e):
        cell = self._cell_at(*self._xy(e))
        if cell:
            self.sel = cell
            self.edit(cell)

    def _right(self, e):
        cell = self._cell_at(*self._xy(e))
        if cell and self.on_menu:
            self.sel = cell
            self._draw_sel()
            self.on_menu(cell[0], cell[1], e.x_root, e.y_root)

    def _key(self, e):
        if self.editor is not None or not self.sel:
            return
        ks = e.keysym
        moves = {"Up": (-1, 0), "Down": (1, 0), "Left": (0, -1), "Right": (0, 1)}
        if ks in moves:
            self._move(*moves[ks])
            return "break"
        if ks in ("Return", "F2", "space"):
            self.edit(self.sel)
            return "break"
        if ks == "Tab":
            self.next_editable(1)
            return "break"
        if ks == "Delete" and self.editable(*self.sel) and self.kind(*self.sel) != "mark":
            self.on_commit(self.sel[0], self.sel[1], "")
            return "break"
        if e.char and e.char.isprintable() and not (e.state & 0x4):
            self.edit(self.sel, first=e.char)
            return "break"

    def _move(self, dr, dc):
        r, c = self.sel
        lay = self.lay
        m = self._merge_of(r, c) or (r, c, r, c)
        r = (m[2] + 1 if dr > 0 else m[0] - 1) if dr else r
        c = (m[3] + 1 if dc > 0 else m[1] - 1) if dc else c
        r1, c1, r2, c2 = lay.area
        while r1 <= r <= r2 and lay.row_h[r - r1] <= 0:
            r += dr or 1
        while c1 <= c <= c2 and lay.col_w[c - c1] <= 0:
            c += dc or 1
        if not (r1 <= r <= r2 and c1 <= c <= c2):
            return
        mm = self._merge_of(r, c)
        self.sel = (mm[0], mm[1]) if mm else (r, c)
        self._draw_sel()
        self._see(self.sel)

    def _see(self, cell):
        x0, y0, x1, y1 = self._rect(*cell)
        W, H = self.xs[-1] + 30, self.ys[-1] + 30
        vx0, vx1 = self.cv.xview()
        vy0, vy1 = self.cv.yview()
        if y0 < vy0 * H or y1 > vy1 * H:
            self.cv.yview_moveto(max(0, (y0 - 60) / H))
        if x0 < vx0 * W or x1 > vx1 * W:
            self.cv.xview_moveto(max(0, (x0 - 60) / W))

    def editable_cells(self) -> list:
        lay = self.lay
        out = []
        for r in range(lay.area[0], lay.area[2] + 1):
            if lay.row_h[r - lay.area[0]] <= 0:
                continue
            for c in range(lay.area[1], lay.area[3] + 1):
                m = self._merge_of(r, c)
                if m and (r, c) != (m[0], m[1]):
                    continue
                if lay.col_w[c - lay.area[1]] > 0 and self.editable(r, c):
                    out.append((r, c))
        return out

    def next_editable(self, step: int = 1):
        cells = self.editable_cells()
        if not cells:
            return
        if self.sel in cells:
            i = (cells.index(self.sel) + step) % len(cells)
        else:
            i = next((n for n, x in enumerate(cells) if x > (self.sel or (0, 0))), 0)
        self.sel = cells[i]
        self._draw_sel()
        self._see(self.sel)

    # ---------------- 고치기 ----------------
    def edit_value(self, r, c) -> str:
        """고치기 칸에 처음 보일 값."""
        import succession as sc
        kind = self.kind(r, c)
        raw = self.raw.get((r, c))
        if raw is None:
            return ""
        if kind == "date" and isinstance(raw, (int, float)):
            return sc.fmt_date(sc._from_serial(raw))
        if kind == "money":
            return sc.fmt_money(raw)
        if kind in ("num", "area") and isinstance(raw, float):
            return sc._num_text(raw)
        return self.shown.get((r, c), "")

    def edit(self, cell, first: str | None = None):
        r, c = cell
        if not self.editable(r, c):
            return
        kind = self.kind(r, c)
        if kind == "mark":                       # 미성년 ○: 눌러서 켜고 끄기
            import succession as sc
            self.on_commit(r, c, "" if self.shown.get((r, c)) else sc.MARK)
            return
        self._close_editor(True)
        x0, y0, x1, y1 = self._rect(r, c)
        st = self.lay.styles.get((r, c), _DEFAULT)
        var = tk.StringVar(value=first if first is not None else self.edit_value(r, c))
        opts = self.choices(r, c)
        f = self._font(st)
        if opts is not None:
            w = ttk.Combobox(self.cv, textvariable=var, values=opts, font=f)
        else:
            w = tk.Entry(self.cv, textvariable=var, font=f, relief="solid", bd=1,
                         highlightthickness=1, highlightcolor=SEL)
        win = self.cv.create_window(x0, y0, window=w, anchor="nw", width=max(x1 - x0, 90 * self.k),
                                    height=max(y1 - y0, 22 * self.k))
        self.editor = (r, c, w, win, var, self.edit_value(r, c))
        w.focus_set()
        if first is None:
            try:
                w.select_range(0, "end")
            except tk.TclError:
                pass
        else:
            w.icursor("end")
        w.bind("<Return>", lambda _e: self._finish(1))
        w.bind("<Tab>", lambda _e: self._finish(1))
        w.bind("<Shift-Tab>", lambda _e: self._finish(-1))
        w.bind("<Escape>", lambda _e: self._close_editor(False))
        if opts is not None:
            w.bind("<<ComboboxSelected>>", lambda _e: self._finish(1))
            w.after(50, lambda: w.event_generate("<Down>") if first is None and w.winfo_exists() else None)

    def _finish(self, step):
        self._close_editor(True)
        self.next_editable(step)
        self.cv.focus_set()
        return "break"

    def _close_editor(self, commit: bool):
        if self.editor is None:
            return
        r, c, w, win, var, before = self.editor
        self.editor = None
        value = var.get()
        try:
            self.cv.delete(win)
            w.destroy()
        except tk.TclError:
            pass
        if commit and value.strip() != (before or "").strip():
            self.on_commit(r, c, value)
