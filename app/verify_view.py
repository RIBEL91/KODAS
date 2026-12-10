"""바로가기 [자격검증 기록]: 주민등록 검증결과를 엑셀처럼 표로 보고 칸을 바로 고친다.
기록은 KODAS 안(사용자 폴더의 자격검증기록.json)에 따로 저장한다 — 관계철 엑셀과 연결하지 않는다.
처음 한 번만 바탕화면 관계철 엑셀이 있으면 그 내용을 가져와 시작한다(엑셀은 읽기만).

탭: 갱신계약 · 주택정기 · 명의변경 · 예비자정기
- 칸을 두 번 누르거나, 칸을 고르고 글자를 치거나 Enter·F2 → 그 자리에서 고치기
- 갱신계약·주택정기의 월(입주자격검색)은 목록에서 고른다(26-1월 …)
- Enter: 저장하고 아래 칸 / Tab: 저장하고 오른쪽 칸 / Esc: 취소 / Delete: 칸 비우기
- [행 추가]: 시트의 마지막 기록 아래에 새 줄
- 총계는 세대주+배우자+세대원으로 자동 계산(직접 고치지 않음)
- [행 삭제]: 고른 줄을 지운다
- 갱신완료가 계약완료 등(주택정기는 확정)이면 맨 위 묶음 안에 접혀 숨는다
"""
import datetime as dt
import os
import threading
import tkinter as tk
from tkinter import messagebox, ttk

import ui_kit
import verify_log as vl

F = ui_kit.FONT
WIDTHS = {"fixed": 76, "text": 100, "date": 104, "num": 58, "total": 58, "status": 130, "check": 74, "memo": 320}
LABEL = "입주자격검색"
PICK, WRITE = "▼", "✎"          # ▾ 눌러서 고르는 칸(월·상태·날짜) · ✎ 눌러서 글자 쓰는 칸


def cell_mode(f, months: bool) -> str:
    """칸 종류: 'pick'(목록·달력에서 고름) · 'write'(글자) · 'check'(눌러 체크) · 'auto'(자동) · 'memo'(아래 칸)."""
    if f.kind in ("total", "fixed"):
        return "auto"
    if f.kind == "check":
        return "check"
    if f.kind == "memo":
        return "memo"
    if f.kind in ("date", "status") or (f.key == LABEL):
        return "pick"
    return "write"


HEAD_MARK = {"pick": " ▼", "write": " ✎", "check": " ☑", "auto": "", "memo": " ✎"}
DONE = "done"           # 완료 묶음 줄의 iid
# 날짜 칸 달력(공문 작성 화면과 같은 모양)
CAL = dict(locale="ko_KR", firstweekday="sunday", showweeknumbers=False,
           background=ui_kit.PRIMARY, foreground="#ffffff", bordercolor=ui_kit.BORDER,
           headersbackground=ui_kit.PRIMARY_SOFT, headersforeground=ui_kit.PRIMARY_D,
           normalbackground="#ffffff", normalforeground=ui_kit.TEXT,
           weekendbackground="#ffffff", weekendforeground=ui_kit.DANGER,
           othermonthbackground="#f6f8fc", othermonthforeground=ui_kit.MUTED,
           othermonthwebackground="#f6f8fc", othermonthweforeground="#e9a8a8",
           selectbackground=ui_kit.PRIMARY, selectforeground="#ffffff")


class VerifyDialog(tk.Toplevel):
    def __init__(self, master, cfg: dict, k: float = 1.0, on_change=None):
        super().__init__(master)
        self.cfg, self.k = cfg, k
        self.on_change = on_change or (lambda: None)     # 저장할 때마다 부른다(홈 '이달의 업무'를 다시 그린다)
        self.want = None                 # 불러오기가 끝나면 보여 줄 칸(goto)
        self.title(f"자격검증 기록 ({vl.kind_of_cfg(cfg)}) — 주민등록 검증결과")
        self.geometry(f"{int(1240 * k)}x{int(720 * k)}")
        self.configure(background=ui_kit.PAGE)
        self.kind = vl.kind_of_cfg(cfg)  # 영구임대·국민임대(오른쪽 위에서 바꾼다, 처음 값은 환경 설정)
        self.views, self.sheets = vl.views(self.kind), vl.sheets(self.kind)
        self.rows: dict[str, list] = {s.key: [] for s in self.sheets}    # 탭별 기록(줄 차례)
        self.tabs: dict[str, dict] = {}                                   # 탭별 화면
        self.editor = None               # (view, rec, field, widget, 처음 글자)
        self.queue: list = []            # 저장할 것 [{"sheet": key, "rec": 기록, "status": 상태 바뀜}]
        self.busy = False
        self.loaded = False              # 처음 불러오기가 끝났는지(그 전엔 예시 줄을 보이지 않는다)

        top = ttk.Frame(self, padding=(14, 12, 14, 4))
        top.pack(fill="x")
        ttk.Label(top, text="자격검증 기록", font=(F, 15, "bold")).pack(side="left")
        # 오른쪽 위: 영구임대 / 국민임대(기록을 따로 둔다, 2026-12-08)
        kb = ttk.Frame(top)
        kb.pack(side="right", padx=(16, 0))
        self.kind_var = tk.StringVar(value=self.kind)
        ui_kit.segmented(kb, self.kind_var, vl.KINDS,
                         command=lambda: self._switch_kind(self.kind_var.get())).pack(side="left")
        ttk.Label(top, text="칸을 두 번 누르거나 골라서 바로 적으면 곧바로 저장됩니다",
                  foreground=ui_kit.SUB).pack(side="left", padx=12)
        self.xl_up = ttk.Button(top, text="⬆ 엑셀 올려 적용", command=self._import_xlsx)
        self.xl_up.pack(side="right")
        self.xl_down = ttk.Button(top, text="⬇ 양식 내려받기", command=self._export_xlsx)
        self.xl_down.pack(side="right", padx=(0, 6))
        self.add_btns = []               # 탭마다 [＋ 행 추가](튜토리얼이 가리킨다)
        # 소명안내를 체크하면 소명완료일 = 오늘 + 소명기간(일)
        ttk.Label(top, text="일", foreground=ui_kit.SUB).pack(side="right", padx=(2, 16))
        self.call_days = tk.StringVar(value=str(self._call_days()))
        sp = ttk.Spinbox(top, from_=1, to=90, width=4, textvariable=self.call_days, font=(F, 10),
                         command=self._keep_call_days)
        sp.pack(side="right")
        sp.bind("<FocusOut>", lambda _e: self._keep_call_days())
        sp.bind("<Return>", lambda _e: self._keep_call_days())
        ttk.Label(top, text="소명기간", foreground=ui_kit.SUB).pack(side="right", padx=(0, 4))

        style = ttk.Style(self)
        style.configure("Grid.Treeview", rowheight=int(26 * self.k), font=(F, 10))
        style.configure("Grid.Treeview.Heading", font=(F, 10, "bold"))
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=14, pady=(0, 6))
        for v in self.views:
            self._build_tab(v)
        self.nb.bind("<<NotebookTabChanged>>", lambda _e: self._close_editor(True))
        self.status = ttk.Label(self, foreground=ui_kit.SUB, padding=(14, 0, 14, 10))
        self.status.pack(fill="x")
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.after(50, self.reload)

    # ---------------- 화면 ----------------
    def _build_tab(self, v: vl.View):
        s = v.sheet
        tab = ttk.Frame(self.nb, padding=(8, 8))
        self.nb.add(tab, text=f"  {v.key}  ")
        bar = ttk.Frame(tab)
        bar.pack(fill="x", pady=(0, 6))
        add = ttk.Button(bar, text="＋ 행 추가", style="Accent.TButton", command=lambda v=v: self._add_row(v))
        add.pack(side="left")
        self.add_btns.append(add)
        if s.key == vl.RENEW.key:          # 갱신계약: 고른 달 밑에 추가세대(영구임대 두 줄, 국민임대 한 줄)
            ttk.Button(bar, text="＋ 추가세대 행 추가", command=lambda v=v: self._add_extra(v)).pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="행 삭제", command=lambda v=v: self._delete_row(v)).pack(side="left", padx=(6, 0))
        cell = ttk.Label(bar, foreground=ui_kit.PRIMARY_D, font=(F, 10, "bold"))
        cell.pack(side="left", padx=12)
        ttk.Label(bar, foreground=ui_kit.SUB,
                  text="▼ 칸: 눌러서 목록·달력에서 고르기  |  ✎ 칸: 눌러서 글자 쓰기  |  ☑ 칸: 눌러서 체크  |  "
                       "Enter 아래로 · Tab 오른쪽 · Esc 취소").pack(side="right")
        box = ttk.Frame(tab)
        box.pack(fill="both", expand=True)
        dfs = list(s.fields)
        cols = [f.key for f in dfs]
        tree = ttk.Treeview(box, columns=cols, show="headings", selectmode="browse", style="Grid.Treeview")
        for f in dfs:
            head = ("월" if v.months else "구분") if f.key == LABEL else f.key
            tree.heading(f.key, text=head.replace("(문서통보일)", "") + HEAD_MARK[cell_mode(f, v.months)])
            wide = f.key == LABEL and s.key == vl.RENEW.key      # 갱신계약: '26-12월 추가세대'가 들어가게
            tree.column(f.key, width=int((150 if wide else WIDTHS[f.kind]) * self.k), anchor="w" if f.kind == "memo" else "center",
                        stretch=f.kind == "memo")
        tree.tag_configure("even", background=ui_kit.HOVER_SOFT)     # 짝수 줄은 옅은 디자인 색(줄 구분, 사용자 2026-11-23)
        tree.tag_configure("saving", foreground="#b45309")
        tree.tag_configure("group", background="#e9edf5", foreground=ui_kit.SUB, font=(F, 10, "bold"))
        tree.tag_configure("doneRow", foreground="#7a8496", background="#f8f9fb")
        tree.tag_configure("doneEven", background="#eceff4")
        sb = ttk.Scrollbar(box, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=lambda *a, v=v: (sb.set(*a), self.after_idle(lambda: self._draw_merged(v))))
        tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        # 고른 줄의 자격검증 기록사항: 표 아래 넓은 칸에 적는다(다른 줄을 고르거나 칸을 벗어나면 저장)
        mf = ttk.LabelFrame(tab, text=f" {vl.MEMO} ", padding=(10, 6))
        mf.pack(fill="x", pady=(8, 0))
        mtop = ttk.Frame(mf)
        mtop.pack(fill="x")
        mlbl = ttk.Label(mtop, foreground=ui_kit.SUB, text="표에서 줄을 고르면 그 줄의 기록사항을 여기에 적습니다")
        mlbl.pack(side="left")
        ttk.Button(mtop, text="기록 저장", command=lambda v=v: self._memo_save(v)).pack(side="right")
        ttk.Label(mtop, foreground=ui_kit.MUTED, text="Ctrl+Enter 저장 · 다른 줄을 고르면 자동 저장").pack(
            side="right", padx=8)
        memo = tk.Text(mf, height=4, wrap="word", font=(F, 10), relief="solid", bd=1, state="disabled",
                       background=ui_kit.PAGE)
        memo.pack(fill="x", pady=(4, 0))
        memo.bind("<Control-Return>", lambda _e, v=v: (self._memo_save(v), "break")[1])
        memo.bind("<FocusOut>", lambda _e, v=v: self._memo_save(v))
        frame = [tk.Frame(tree, background=ui_kit.PRIMARY) for _ in range(4)]   # 고른 칸 네모 테두리
        self.tabs[v.key] = {"tree": tree, "cell": cell, "col": 0, "open": False, "cols": dfs,
                            "memo": memo, "memo_lbl": mlbl, "memo_rec": None, "frame": frame, "merged": []}
        tree.bind("<Motion>", lambda e, v=v: self._hover(v, e), add="+")
        tree.bind("<Configure>", lambda _e, v=v: self.after(1, lambda: self._draw_box(v)), add="+")
        tree.bind("<MouseWheel>", lambda _e, v=v: self.after(30, lambda: self._draw_box(v)), add="+")
        tree.bind("<Button-1>", lambda e, v=v: self._click(v, e))
        tree.bind("<Double-1>", lambda e, v=v: self._double(v, e))
        tree.bind("<Return>", lambda _e, v=v: self._edit(v))
        tree.bind("<F2>", lambda _e, v=v: self._edit(v))
        tree.bind("<Left>", lambda _e, v=v: self._move_col(v, -1))
        tree.bind("<Right>", lambda _e, v=v: self._move_col(v, 1))
        tree.bind("<Tab>", lambda _e, v=v: self._move_col(v, 1))
        tree.bind("<Delete>", lambda _e, v=v: self._clear_cell(v))
        tree.bind("<Key>", lambda e, v=v: self._type_start(v, e))
        tree.bind("<<TreeviewSelect>>", lambda _e, v=v: self._show_cell(v))
        tree.bind("<MouseWheel>", lambda _e: self._close_editor(True), add="+")

    def _call_days(self) -> int:
        try:
            n = int(str(self.cfg.get("call_days", vl.DEFAULT_CALL_DAYS)).strip())
        except (TypeError, ValueError):
            n = vl.DEFAULT_CALL_DAYS
        return n if 0 < n <= 365 else vl.DEFAULT_CALL_DAYS

    def _keep_call_days(self):
        """소명기간 칸 값을 설정에 둔다(창을 닫으면 저장)."""
        try:
            n = int(self.call_days.get().strip())
        except ValueError:
            n = 0
        if not 0 < n <= 365:
            self.call_days.set(str(self._call_days()))
            return
        self.cfg["call_days"] = n

    def _toggle_call(self, v: vl.View, rec: dict):
        """소명안내 체크 켜기·끄기. 켜면 소명완료일 = 오늘 + 소명기간, 끄면 둘 다 비운다."""
        self._keep_call_days()
        on = not str(rec.get(vl.CALL, "") or "").strip()
        vl.set_call(rec, on, days=self._call_days())
        self._save(v.sheet, rec)
        name = str(rec.get(LABEL, "")).replace(chr(10), " ")
        self._set_status(f"{name}: 소명안내 체크 → 소명완료일 {vl.show(rec[vl.CALL_DUE])} (오늘 + {self._call_days()}일)"
                         if on else f"{name}: 소명안내 체크를 풀고 소명완료일을 비웠습니다.")

    def _set_status(self, text: str, error: bool = False):
        self.status.config(text=text, foreground=ui_kit.DANGER if error else ui_kit.SUB)

    def _rec(self, s: vl.Sheet, row: int) -> dict | None:
        return next((r for r in self.rows[s.key] if r["_row"] == row), None)

    def _sel(self, v: vl.View) -> dict | None:
        """고른 줄의 기록(완료 묶음 줄을 골랐으면 None)."""
        sel = self.tabs[v.key]["tree"].selection()
        if not sel or sel[0] == DONE or not sel[0].isdigit():
            return None
        return self._rec(v.sheet, int(sel[0]))

    @staticmethod
    def _cell_text(rec: dict, f: vl.Field) -> str:
        if f.key in vl.SHARED and rec.get(vl.GRADE) in vl.GRADES:
            return ""                    # 영구임대 두 줄: 월·요청일은 두 줄 가운데에 따로 그린다(_draw_merged)
        text = vl.show(rec.get(f.key, "")).replace("\n", " ⏎ ")
        mode = cell_mode(f, True)
        if mode == "pick":               # 고르는 칸은 ▾ 표시(엑셀 드롭다운처럼)
            return f"{text}  {PICK}" if text else PICK
        if mode == "write" and not text:
            return WRITE                 # 빈 글자 칸은 ✎ 표시(여기에 쓸 수 있음)
        if mode == "check" and not text:
            return "☐"
        return text

    @staticmethod
    def _stripe(rec: dict, i: int) -> bool:
        """줄 색: 영구임대는 수급자 줄 흰색·비수급자 줄 옅은 색(달 구분은 굵은 가로줄, _draw_merged)."""
        if vl.GRADE in rec:
            return rec.get(vl.GRADE) == vl.GRADES[1]
        return i % 2 == 1

    def _partner(self, s: vl.Sheet, rec: dict) -> dict | None:
        """영구임대: 같은 달 짝 줄(수급자 ↔ 비수급자)."""
        if rec.get(vl.GRADE) not in vl.GRADES:
            return None
        rows = self.rows[s.key]
        i = rows.index(rec) if rec in rows else -1
        j = i + 1 if rec[vl.GRADE] == vl.GRADES[0] else i - 1
        if i < 0 or not 0 <= j < len(rows):
            return None
        p = rows[j]
        return p if str(p.get(LABEL, "")) == str(rec.get(LABEL, "")) and p.get(vl.GRADE) != rec[vl.GRADE] else None

    def _saving(self, rec: dict) -> bool:
        return any(q["rec"] is rec for q in self.queue)

    def _fill_tree(self, v: vl.View, keep: dict | None = None):
        """표를 다시 그린다. 갱신완료(계약완료 등) 줄은 맨 위 묶음 안에(처음엔 접힘)."""
        t = self.tabs[v.key]
        tree = t["tree"]
        tree.delete(*tree.get_children())
        rows = self.rows[v.sheet.key]
        if not rows and self.loaded:               # 기록이 없으면 [＋ 행 추가]를 누른 것처럼 빈 줄 하나(사용자 요청 2026-12-03)
            blank = self._blank_row(v)
            rows.append(blank)
            self.after_idle(lambda s=v.sheet, r=blank: self._save(s, r))    # 표를 다 그린 뒤 저장
            if vl.GRADE in blank:                  # 영구임대: 윗줄 수급자 · 밑줄 비수급자
                b2 = {**blank, vl.GRADE: vl.GRADES[1], "_row": blank["_row"] + 1}
                rows.append(b2)
                self.after_idle(lambda s=v.sheet, r=b2: self._save(s, r))
        done = [r for r in rows if vl.is_done(v.sheet, r)]
        rest = [r for r in rows if not vl.is_done(v.sheet, r)]
        if done:
            n = len(t["cols"])
            label = f"{'▼' if t['open'] else '▶'} {vl.status_key(v.sheet)} {len(done)}건"
            tree.insert("", "end", iid=DONE, open=t["open"], tags=("group",),
                        values=[label, "(누르면 " + ("접기" if t["open"] else "펼치기") + ")"] + [""] * (n - 2))
            for i, r in enumerate(done):
                tree.insert(DONE, "end", iid=str(r["_row"]), values=[self._cell_text(r, f) for f in t["cols"]],
                            tags=("doneRow",) + (("doneEven",) if self._stripe(r, i) else ()) + (("saving",) if self._saving(r) else ()))
        for i, r in enumerate(rest):
            tree.insert("", "end", iid=str(r["_row"]), values=[self._cell_text(r, f) for f in t["cols"]],
                        tags=(("even",) if self._stripe(r, i) else ()) + (("saving",) if self._saving(r) else ()))
        if keep is not None and tree.exists(str(keep["_row"])):
            iid = str(keep["_row"])
            if tree.parent(iid) == DONE and not t["open"]:
                iid = DONE
            tree.selection_set(iid)
            tree.focus(iid)
            tree.see(iid)
        else:
            kids = tree.get_children()
            if kids:
                tree.see(kids[-1])
        self.after_idle(lambda: self.winfo_exists() and self._draw_merged(v))

    def _refresh_rec(self, s: vl.Sheet, rec: dict):
        """그 기록의 줄만 다시 그린다(완료 묶음을 오가야 하면 표 전체를 다시 그린다)."""
        for v in self.views:
            if v.sheet is not s:
                continue
            tree, iid = self.tabs[v.key]["tree"], str(rec["_row"])
            in_done = tree.exists(iid) and tree.parent(iid) == DONE
            if not tree.exists(iid) or in_done != vl.is_done(s, rec):
                self._fill_tree(v, keep=rec)
                continue
            tags = [x for x in tree.item(iid, "tags") if x != "saving"] + (["saving"] if self._saving(rec) else [])
            tree.item(iid, values=[self._cell_text(rec, f) for f in self.tabs[v.key]["cols"]], tags=tags)

    def _toggle_done(self, v: vl.View):
        t = self.tabs[v.key]
        t["open"] = not t["open"]
        self._fill_tree(v)
        if t["tree"].exists(DONE):
            t["tree"].selection_set(DONE)
            t["tree"].see(DONE)

    # ---------------- 칸 고르기 ----------------
    def _click(self, v: vl.View, e):
        self._close_editor(True)
        tree, t = self.tabs[v.key]["tree"], self.tabs[v.key]
        if tree.identify_row(e.y) == DONE:          # 완료 묶음 줄: 눌러서 펼치기·접기
            self.after(1, lambda: self._toggle_done(v))
            return "break"
        col = tree.identify_column(e.x)
        before = (tuple(tree.selection()), t["col"])
        if col:
            t["col"] = max(0, int(col[1:]) - 1)
        row = tree.identify_row(e.y)
        f = t["cols"][t["col"]] if col else None
        if (f is not None and row and row != DONE and tree.identify_region(e.x, e.y) == "cell"
                and (cell_mode(f, v.months) == "pick"
                     or (cell_mode(f, v.months) == "write" and before == ((row,), t["col"])))):
            tree.selection_set(row)       # ▾ 칸은 한 번 눌러 목록·달력, ✎ 칸은 고른 칸을 한 번 더 누르면 쓰기
            tree.focus(row)
            self.after(1, lambda: (self._show_cell(v), self._edit(v)))
            return "break"
        if f is not None and f.kind == "check" and row and row != DONE and tree.identify_region(e.x, e.y) == "cell":
            rec = self._rec(v.sheet, int(row))
            if rec is not None:          # 소명안내 칸은 한 번 눌러 체크
                tree.selection_set(row)
                tree.focus(row)
                self.after(1, lambda: (self._toggle_call(v, rec), self._show_cell(v)))
                return "break"
        self.after(1, lambda: self._show_cell(v))

    def _double(self, v: vl.View, e):
        """두 번 누르기: 고치기. 소명안내 칸은 한 번 누를 때 이미 체크했으니 넘어간다."""
        tree = self.tabs[v.key]["tree"]
        col = tree.identify_column(e.x)
        if col and self.tabs[v.key]["cols"][max(0, int(col[1:]) - 1)].kind == "check":
            return "break"
        self._click(v, e)
        self._edit(v)
        return "break"

    def _memo_load(self, v: vl.View, rec: dict | None):
        """표 아래 기록사항 칸에 rec의 기록사항을 띄운다(앞에 띄운 줄에서 고친 것은 먼저 저장)."""
        t = self.tabs[v.key]
        if t["memo_rec"] is rec:
            return
        self._memo_save(v)
        memo = t["memo"]
        t["memo_rec"] = rec
        memo.config(state="normal")
        memo.delete("1.0", "end")
        if rec is None:
            memo.config(state="disabled", background=ui_kit.PAGE)
            t["memo_lbl"].config(text="표에서 줄을 고르면 그 줄의 기록사항을 여기에 적습니다")
            return
        memo.insert("1.0", vl.show(rec.get(vl.MEMO, "")))
        memo.config(background="#ffffff")
        name = str(rec.get(LABEL, "")).replace("\n", " ")
        t["memo_lbl"].config(text=name)

    def _memo_load_empty(self, v: vl.View):
        t = self.tabs[v.key]
        t["memo"].config(state="normal")
        t["memo"].delete("1.0", "end")
        t["memo"].config(state="disabled", background=ui_kit.PAGE)
        t["memo_lbl"].config(text="표에서 줄을 고르면 그 줄의 기록사항을 여기에 적습니다")

    def _memo_save(self, v: vl.View):
        t = self.tabs[v.key]
        rec = t["memo_rec"]
        if rec is None:
            return
        text = t["memo"].get("1.0", "end-1c").strip()
        if text != str(rec.get(vl.MEMO, "") or "").strip():
            rec[vl.MEMO] = text
            self._save(v.sheet, rec)

    def _show_cell(self, v: vl.View):
        t = self.tabs[v.key]
        rec = self._sel(v)
        self._memo_load(v, rec)
        if rec is None:
            t["cell"].config(text="")
            self._draw_box(v)
            return
        f = self._real(v)
        name = str(rec.get(LABEL, "")).replace("\n", " ")
        how = {"pick": "눌러서 고르기", "write": "글자를 치거나 한 번 더 누르면 쓰기", "check": "눌러서 체크",
               "auto": "자동 계산", "memo": "아래 칸에 쓰기"}[cell_mode(f, v.months)]
        t["cell"].config(text=f"▶ {name} · {f.key}  ({how})")
        self._draw_box(v)

    def _real(self, v: vl.View) -> vl.Field:
        t = self.tabs[v.key]
        return t["cols"][t["col"]]

    def _move_col(self, v: vl.View, d: int):
        t = self.tabs[v.key]
        t["col"] = (t["col"] + d) % len(t["cols"])
        self._show_cell(v)
        return "break"

    # ---------------- 칸 고치기 ----------------
    def _type_start(self, v: vl.View, e):
        """칸을 고른 채 글자를 치면 엑셀처럼 그 글자로 고치기 시작."""
        if e.char and e.char.isprintable() and not (e.state & 0x4):     # Ctrl 조합은 빼고
            self._edit(v, first=e.char)
            return "break"

    def _edit(self, v: vl.View, first: str | None = None):
        s, t = v.sheet, self.tabs[v.key]
        tree = t["tree"]
        sel = tree.selection()
        if sel and sel[0] == DONE:
            self._toggle_done(v)
            return "break"
        rec = self._sel(v)
        if rec is None:
            return "break"
        fd = t["cols"][t["col"]]
        f = self._real(v)
        if f.kind == "total":
            self._set_status("총계는 세대주+배우자+세대원으로 자동 계산됩니다.")
            return "break"
        if f.kind == "fixed":
            self._set_status("영구임대는 달마다 윗줄 수급자 · 밑줄 비수급자 두 줄입니다.")
            return "break"
        if f.key in vl.SHARED and rec.get(vl.GRADE) == vl.GRADES[1]:
            self._set_status(f"{'월' if f.key == LABEL else f.key}은 윗줄(수급자)에서 고치면 두 줄이 같이 바뀝니다.")
            return "break"
        if f.kind == "check":           # 소명안내: 누르면 체크 켜기·끄기(소명완료일 자동)
            if first is None or first == " ":
                self._toggle_call(v, rec)
            return "break"
        if f.kind == "memo":            # 기록사항은 표 아래 넓은 칸에 적는다
            self._memo_load(v, rec)
            memo = t["memo"]
            if first is not None:
                memo.insert("end", first)
            memo.focus_set()
            memo.mark_set("insert", "end-1c")
            return "break"
        if self.editor:                    # 이미 고치는 칸이 있으면 먼저 저장하고 닫는다(두 번 눌러 칸이 겹치지 않게)
            self._close_editor(True)
        iid = str(rec["_row"])
        tree.see(iid)
        tree.update_idletasks()
        box = tree.bbox(iid, fd.key)
        if not box:
            return "break"
        x, y, w, h = box
        shown = vl.show(rec.get(f.key, ""))
        month = f.key == LABEL and v.months
        if f.kind == "memo":
            ed = tk.Text(tree, wrap="word", font=(F, 10), relief="solid", bd=1, height=4)
            ed.insert("1.0", shown if first is None else first)
            ed.place(x=x, y=y, width=max(w, int(320 * self.k)), height=int(96 * self.k))
            ed.bind("<Return>", lambda _e: (self._commit(v, rec, f, ed, 1), "break")[1])
            ed.bind("<Shift-Return>", lambda _e: None)          # 줄바꿈은 Shift+Enter
            ed.mark_set("insert", "end-1c")
            start = shown
        else:
            start = shown.replace("\n", " / ")                  # 한 줄 칸: 줄바꿈은 ' / '로 보여 준다
            if month:          # 월은 목록에서 고른다
                ed = ttk.Combobox(tree, values=vl.month_choices(current=shown), font=(F, 10), state="readonly")
                ed.set(shown or vl.next_label(self.rows[s.key]))
                ed.bind("<<ComboboxSelected>>", lambda _e: self._commit(v, rec, f, ed, 0, move=False))
                self.after(30, lambda: (ed.winfo_exists() and ed.event_generate("<Down>")))   # 목록을 바로 펼친다
            elif f.kind == "date":       # 날짜는 달력에서 고른다(글씨 고정 — 타자로 움직이지 않게)
                ed = ui_kit.fixed_date_entry(tree, "y. m. d.", CAL, font=(F, 10))
                cur = rec.get(f.key)
                if isinstance(cur, vl.dt.date):
                    ed.set_date(cur)
                ed.delete(0, "end")
                ed.insert(0, start)
                ed.bind("<<DateEntrySelected>>", lambda _e: self._commit(v, rec, f, ed, 0, move=False))
                self.after(40, lambda: (ed.winfo_exists() and ed.drop_down()))   # 달력을 바로 연다
            elif f.kind == "status" or f.key == LABEL:
                ed = ttk.Combobox(tree, values=s.status_values if f.kind == "status" else (s.label_choices or vl.OTHER_NAMES),
                                  font=(F, 10))
                ed.insert(0, start if first is None else first)
                ed.bind("<<ComboboxSelected>>", lambda _e: self._commit(v, rec, f, ed, 0, move=False))
                if first is None:                                           # 목록을 바로 펼친다
                    self.after(30, lambda: (ed.winfo_exists() and ed.event_generate("<Down>")))
            else:
                ed = ttk.Entry(tree, font=(F, 10))
                ed.insert(0, start if first is None else first)
            narrow = f.kind == "num" or f.key == "차수"           # 숫자 칸은 칸 너비 그대로(옆 칸을 덮지 않게)
            ed.place(x=x, y=y, width=w if narrow else max(w, int(110 * self.k)), height=h)
            ed.bind("<Return>", lambda _e: (self._commit(v, rec, f, ed, 1), "break")[1])
            if not month and f.kind != "date":
                ed.icursor("end")
                if first is None:
                    ed.select_range(0, "end")
        ed.bind("<Tab>", lambda _e: (self._commit(v, rec, f, ed, 0, right=True), "break")[1])
        ed.bind("<Escape>", lambda _e: (self._close_editor(False), tree.focus_set(), "break")[2])
        ed.bind("<FocusOut>", lambda _e: self.after(10, lambda: self._focus_out(ed)))
        ed.focus_set()
        self.editor = (v, rec, f, ed, start)
        self._draw_box(v)                 # 고치는 동안은 테두리를 숨긴다
        return "break"

    def _draw_box(self, v: vl.View):
        """고른 칸에 네모 테두리를 그린다(어느 칸에 쓰는지 보이게)."""
        t = self.tabs.get(v.key)
        if not t:
            return
        tree, fr = t["tree"], t["frame"]
        rec = self._sel(v)
        box = None
        if rec is not None and not self.editor:
            try:
                box = tree.bbox(str(rec["_row"]), t["cols"][t["col"]].key)
            except tk.TclError:
                box = None
        if not box:
            for w in fr:
                w.place_forget()
            return
        x, y, w, h = box
        b = 2
        fr[0].place(x=x, y=y, width=w, height=b)
        fr[1].place(x=x, y=y + h - b, width=w, height=b)
        fr[2].place(x=x, y=y, width=b, height=h)
        fr[3].place(x=x + w - b, y=y, width=b, height=h)
        self._draw_merged(v)

    def _draw_merged(self, v: vl.View):
        """영구임대: 같은 달 두 줄(수급자·비수급자)의 월·요청일을 두 줄을 합친 칸 가운데에 그린다."""
        t = self.tabs.get(v.key)
        if not t or vl.GRADE not in [f.key for f in t["cols"]]:
            return
        tree = t["tree"]
        spans = []
        shown = [i for i in tree.get_children("")] + (list(tree.get_children(DONE)) if t["open"] else [])
        for iid in shown:
            if iid == DONE:
                continue
            rec = self._rec(v.sheet, int(iid))
            if rec is None or rec.get(vl.GRADE) not in vl.GRADES:
                continue
            mate = self._partner(v.sheet, rec)
            if rec[vl.GRADE] == vl.GRADES[1] and mate is not None and tree.exists(str(mate["_row"])) \
                    and tree.next(str(mate["_row"])) == iid:
                continue                   # 윗줄이 그린다
            ids = [iid] + ([str(mate["_row"])] if rec[vl.GRADE] == vl.GRADES[0] and mate is not None
                           and tree.exists(str(mate["_row"])) and tree.next(iid) == str(mate["_row"]) else [])
            spans.append((rec, ids))
        pool, n = t["merged"], 0
        for rec, ids in spans:
            for key in vl.SHARED:
                boxes = [b for b in (tree.bbox(i, key) for i in ids) if b]
                if not boxes:
                    continue
                x, y, w = boxes[0][0], boxes[0][1], boxes[0][2]
                h = boxes[-1][1] + boxes[-1][3] - y
                if n >= len(pool):
                    lb = tk.Label(tree, font=(F, 10), cursor="hand2", anchor="center")
                    pool.append(lb)
                lb = pool[n]
                n += 1
                f = next(f for f in t["cols"] if f.key == key)
                text = vl.show(rec.get(key, ""))
                bg = "#ffffff"
                if str(ids[0]) in tree.selection():
                    bg = "#dbe6fb"
                mode = cell_mode(f, True)
                shown = (f"{text}  {PICK}" if text else PICK) if mode == "pick" else (text or WRITE)
                lb.config(text=shown, bg=bg, fg=ui_kit.TEXT)
                lb.place(x=x + 1, y=y + 1, width=w - 2, height=h - 2)
                lb.bind("<Button-1>", lambda _e, r=rec, k=key: self._merged_click(v, r, k))
        for lb in pool[n:]:
            lb.place_forget()
        # 달 구분: 달(두 줄) 묶음마다 위·아래에 굵은 가로줄(바깥 테두리)
        lines, m = t.setdefault("mlines", []), 0
        width = tree.winfo_width()
        for rec, ids in spans:
            boxes = [b for b in (tree.bbox(i, "#1") for i in ids) if b]
            if not boxes:
                continue
            top, bot = boxes[0][1], boxes[-1][1] + boxes[-1][3]
            for y in (top - 1, bot - 1):
                if m >= len(lines):
                    lines.append(tk.Frame(tree, bg="#5b6474", height=2))
                lines[m].place(x=0, y=max(0, y), width=width, height=2)
                lines[m].lift()
                m += 1
        for ln in lines[m:]:
            ln.place_forget()
        for w in t["frame"]:
            w.lift()
        if self.editor:
            self.editor[3].lift()

    def _merged_click(self, v: vl.View, rec: dict, key: str):
        """합친 칸(월·요청일·차수)을 누르면 윗줄(수급자)의 그 칸을 고친다."""
        self._close_editor(True)
        t = self.tabs[v.key]
        iid = str(rec["_row"])
        t["col"] = [f.key for f in t["cols"]].index(key)
        t["tree"].selection_set(iid)
        t["tree"].focus(iid)
        self.after(1, lambda: (self._show_cell(v), self._edit(v)))

    def _hover(self, v: vl.View, e):
        """마우스 모양: 글자 칸은 I(글자 커서), 고르는·체크 칸은 손가락."""
        tree = self.tabs[v.key]["tree"]
        cur = ""
        row, col = tree.identify_row(e.y), tree.identify_column(e.x)
        if row and row != DONE and col and tree.identify_region(e.x, e.y) == "cell":
            mode = cell_mode(self.tabs[v.key]["cols"][max(0, int(col[1:]) - 1)], v.months)
            cur = {"write": "xterm", "memo": "xterm", "pick": "hand2", "check": "hand2"}.get(mode, "")
        if str(tree.cget("cursor")) != cur:
            tree.configure(cursor=cur)

    def _focus_out(self, ed):
        if self.editor and self.editor[3] is ed:
            try:
                focus = self.focus_get()
            except (KeyError, tk.TclError):      # 콤보 펼침 목록에 포커스가 있을 때
                return
            if focus is not None and str(focus).startswith(str(ed)):
                return
            self._close_editor(True)

    def _close_editor(self, commit: bool):
        if not self.editor:
            return
        v, rec, f, ed, _ = self.editor
        if commit:
            self._commit(v, rec, f, ed, 0, move=False)
        else:
            self.editor = None
            ed.destroy()
            self.after(1, lambda: self._draw_box(v))

    def _commit(self, v: vl.View, rec: dict, f: vl.Field, ed, down: int, right: bool = False, move: bool = True):
        if not self.editor or self.editor[3] is not ed:
            return
        start = self.editor[4]
        raw = (ed.get("1.0", "end-1c") if isinstance(ed, tk.Text) else ed.get()).strip()
        self.editor = None
        ed.destroy()
        self.after(50, lambda: self._draw_box(v))
        s = v.sheet
        tree, t = self.tabs[v.key]["tree"], self.tabs[v.key]
        if raw != start.strip():          # 바뀐 것만 저장
            if f.kind == "date":
                val = vl.parse_date(raw)
            elif f.kind == "num":
                val = vl.parse_num(raw)
            elif f.key == "차수" and raw.isdigit():
                val = int(raw)
            else:
                val = raw
            was_done = vl.is_done(s, rec)
            if f.key == LABEL and str(rec.get(LABEL, "")).endswith(vl.EXTRA) and isinstance(val, str) \
                    and val and not val.endswith(vl.EXTRA):
                val = vl.extra_label(val)          # 추가세대 줄은 달만 바뀐다
            if f.key in vl.SHARED:                 # 영구임대: 월·요청일·차수를 바꾸면 밑줄(비수급자)도 같이
                mate = self._partner(s, rec)
                if mate is not None:
                    mate[f.key] = val              # 고친 그 칸(월이면 월, 요청일이면 요청일)
                    self._save(s, mate)
            rec[f.key] = val
            if f.key in vl.COUNT_KEYS:
                rec["총계"] = vl.total_of(rec)
            if f.kind == "date" and isinstance(val, str) and val:
                self._set_status(f"⚠ '{val}'은 날짜로 읽지 못해 글자 그대로 넣습니다(예: 2026. 11. 18.).",
                                 error=True)
            self._save(s, rec, status=f.kind == "status")
            if vl.is_done(s, rec) and not was_done:
                self._set_status(f"'{str(rec.get(LABEL, '')).replace(chr(10), ' ')}' 줄은 {rec.get(f.key)}라 맨 위 "
                                 "묶음으로 숨겼습니다.")
        tree.focus_set()
        if not move:
            self._show_cell(v)
            return
        if right:
            t["col"] = (t["col"] + 1) % len(t["cols"])
        elif down:
            iid = str(rec["_row"])
            nxt = tree.next(iid) if tree.exists(iid) else ""
            if nxt:
                tree.selection_set(nxt)
                tree.focus(nxt)
                tree.see(nxt)
        self._show_cell(v)

    def _clear_cell(self, v: vl.View):
        """Delete: 고른 칸을 비운다(월·구분 칸은 비우지 않는다)."""
        t = self.tabs[v.key]
        rec = self._sel(v)
        f = self._real(v)
        if rec is None or f.kind in ("total", "fixed") or f.key == LABEL                 or (f.key in vl.SHARED and rec.get(vl.GRADE) == vl.GRADES[1]):
            return "break"
        if f.kind == "check" and rec.get(f.key, "") != "":
            self._toggle_call(v, rec)
            return "break"
        if rec.get(f.key, "") != "":
            rec[f.key] = ""
            if f.key in vl.COUNT_KEYS:
                rec["총계"] = vl.total_of(rec)
            self._save(v.sheet, rec, status=f.kind == "status")
        return "break"

    # ---------------- 행 추가 ----------------
    def _blank_row(self, v: vl.View) -> dict:
        """새 줄(아직 저장 안 함). 월 탭은 마지막 달 다음 달, 처음이면 이번 달(YY-M월)."""
        s = v.sheet
        rows = self.rows[s.key]
        rec = {f.key: "" for f in s.fields}
        if vl.GRADE in rec:
            rec[vl.GRADE] = vl.GRADES[0]
        if v.months:
            today = dt.date.today()
            rec[LABEL] = vl.next_label(rows) or f"{today.year % 100}-{today.month}월"
        else:
            rec[LABEL] = (s.label_choices or vl.OTHER_NAMES)[0] or ""
        rec["_row"] = max([r["_row"] for r in rows], default=0) + 1     # 마지막 기록 아래(저장 기록은 1번부터)
        return rec

    def _add_extra(self, v: vl.View):
        """[＋ 추가세대 행 추가]: 고른 달의 줄들 밑에 'YY-M월 추가세대' 줄(영구임대 두 줄, 국민임대 한 줄)."""
        self._close_editor(True)
        rec = self._sel(v)
        if rec is None:
            messagebox.showinfo("추가세대 행 추가", "추가세대를 넣을 달(예: 26-12월) 줄을 표에서 먼저 골라 주세요.", parent=self)
            return
        if self.busy or self.queue:
            self._set_status("저장이 끝난 뒤 다시 눌러 주세요.")
            return
        s = v.sheet
        base = vl.base_month(rec.get(LABEL, ""))
        label = vl.extra_label(base)
        rows = self.rows[s.key]
        i = rows.index(rec)                     # 고른 달 묶음(그 달·그 달 추가세대)이 끝나는 줄 밑에
        while i + 1 < len(rows) and vl.base_month(rows[i + 1].get(LABEL)) == base:
            i += 1
        after = rows[i]["_row"]
        new = []
        perm = vl.GRADE in [f.key for f in s.fields]
        for g in (vl.GRADES if perm else ("",)):
            r = {f.key: "" for f in s.fields}
            r[LABEL] = label
            if perm:
                r[vl.GRADE] = g
            new.append(r)
        row = vl.store_insert(s, new, after, kind=self.kind)
        self.rows[s.key] = vl.store_load(self.kind)[s.key]
        keep = self._rec(s, row)
        self._fill_tree(v, keep=keep)
        t = self.tabs[v.key]
        t["col"] = [f.key for f in t["cols"]].index("요청일")
        t["tree"].focus_set()
        self._show_cell(v)
        self._set_status(f"{label} 추가세대 줄을 넣었습니다.")
        self.on_change()

    def _add_row(self, v: vl.View):
        self._close_editor(True)
        s = v.sheet
        rows = self.rows[s.key]
        rec = self._blank_row(v)
        rows.append(rec)
        self._save(s, rec)
        if vl.GRADE in rec:                    # 영구임대: 같은 달 비수급자 줄도 바로 아래에
            rec2 = {**rec, vl.GRADE: vl.GRADES[1], "_row": rec["_row"] + 1}
            rows.append(rec2)
            self._save(s, rec2)
        self._fill_tree(v, keep=rec)
        t = self.tabs[v.key]
        t["col"] = 1 if v.months else 0        # 월은 미리 채웠으니 요청일부터
        t["tree"].focus_set()
        self._show_cell(v)
        self.after(30, lambda: self._edit(v))

    # ---------------- 저장(차례대로) ----------------
    def _save(self, s: vl.Sheet, rec: dict, status: bool = False):
        # 지금 저장 중인 줄을 또 고쳤으면 끝난 뒤 한 번 더 저장한다(저장 중인 값은 고치기 전 값)
        start = 1 if self.busy and self.queue else 0
        item = next((q for q in self.queue[start:] if q["rec"] is rec), None)
        if item:
            item["status"] = item["status"] or status
        else:
            self.queue.append({"sheet": s.key, "rec": rec, "status": status})
        self._refresh_rec(s, rec)
        self._pump()

    def _pump(self):
        if self.busy or not self.queue:
            return
        item = self.queue[0]
        s = next(x for x in self.sheets if x.key == item["sheet"])
        rec = item["rec"]
        values = {k: v for k, v in rec.items() if k != "_row"}
        name = str(values.get(LABEL, "")).replace("\n", " ")
        row = rec["_row"]
        self._set_status(f"저장하는 중… ({s.key} {name})")

        def done(w: vl.Written):
            if self.queue and self.queue[0] is item:
                self.queue.pop(0)
            if w.moved_to != w.moved_from:          # 끝난 줄을 위로 옮겼다 → 줄 번호를 맞춘다
                vl.remap_rows(self.rows[s.key], w.moved_from, w.moved_to)
                for v in self.views:
                    if v.sheet is s:
                        self._fill_tree(v, keep=rec)
            else:
                self._refresh_rec(s, rec)
            self.on_change()
            if self.queue:
                self._pump()
            else:
                self._set_status(f"✅ 저장했습니다 — {s.key} {name}")

        def fail():
            self.queue.clear()
            self.reload()

        kind = self.kind
        self._run(lambda: vl.store_write(s, values, row, status_changed=item["status"], kind=kind), done, fail)

    def _run(self, job, done, fail=None):
        """저장·읽기는 따로 돌리고(처음 엑셀 가져오기는 몇 초 걸린다), 끝나면 done(결과)."""
        self.busy = True
        box = {}

        def work():
            try:
                box["ok"] = job()
            except Exception as ex:      # ExcelError 등
                box["err"] = ex

        th = threading.Thread(target=work, daemon=True)
        th.start()

        def poll():
            if th.is_alive():
                self.after(120, poll)
                return
            self.busy = False
            if not self.winfo_exists():
                return
            if "err" in box:
                self._set_status(f"⚠ {box['err']}", error=True)
                messagebox.showwarning("자격검증 기록", str(box["err"]), parent=self)
                if fail:
                    fail()
            else:
                done(box["ok"])
        poll()

    # ---------------- 읽기 ----------------
    def reload(self):
        self._close_editor(True)
        if self.busy or self.queue:
            self._set_status("저장이 끝난 뒤 다시 읽어 주세요.")
            return
        first = not vl.store_exists()
        excel = vl.default_book() if first else ""
        self._set_status("처음이라 바탕화면 관계철 엑셀의 기록을 가져오는 중…(엑셀은 읽기만 합니다)"
                         if excel else "기록을 읽는 중…")

        kind = self.kind

        def job():
            n = vl.store_import_excel(excel, kind) if excel else None
            return vl.store_book(kind), n

        def done(res):
            book, n = res
            self.loaded = True
            for s in self.sheets:
                self.rows[s.key] = book.rows[s.key]
            for v in self.views:
                self.tabs[v.key]["memo_rec"] = None
                self._memo_load_empty(v)
                self._fill_tree(v)
            self._set_status(f"관계철 엑셀에서 기록 {n}줄을 가져왔습니다. 이제부터는 엑셀과 따로 저장됩니다."
                             if n is not None else "")
            if self.want:
                self.goto(self.want)

        def fail():
            for v in self.views:
                self._fill_tree(v)
        self._run(job, done, fail)

    def goto(self, want: dict):
        """홈 '이달의 업무'에서 눌렀을 때: 갱신계약 탭의 그 줄·그 칸을 골라 보여 준다."""
        if not self.loaded:
            self.want = want
            return
        if want.get("kind") and want["kind"] != self.kind:      # 다른 임대유형의 기록이면 그쪽으로 바꾼 뒤
            self.want = want
            self._switch_kind(want["kind"])
            return
        self.want = None
        self._close_editor(True)
        v = self.views[0]
        rec = next((r for r in self.rows[v.sheet.key]
                    if all(r.get(k) == want[k] for k in (LABEL, vl.ASKED))
                    and (not want.get(vl.GRADE) or r.get(vl.GRADE) == want[vl.GRADE])), None)
        t = self.tabs[v.key]
        self.nb.select(0)
        if rec is None or not t["tree"].exists(str(rec["_row"])):
            return
        t["col"] = [f.key for f in t["cols"]].index(want["col"])
        t["tree"].selection_set(str(rec["_row"]))
        t["tree"].focus(str(rec["_row"]))
        t["tree"].see(str(rec["_row"]))
        t["tree"].focus_set()
        self.after(30, lambda: self.winfo_exists() and self._show_cell(v))

    def _group(self, s: vl.Sheet, rec: dict) -> list[dict]:
        """영구임대: 같은 월 칸(합친 칸)으로 묶인 줄들(수급자·비수급자). 아니면 그 줄 하나."""
        rows = self.rows[s.key]
        if rec.get(vl.GRADE) not in vl.GRADES or rec not in rows:
            return [rec]
        i = j = rows.index(rec)
        lab = rows[i].get(LABEL)
        if rec[vl.GRADE] == vl.GRADES[1] and i > 0 and rows[i - 1].get(LABEL) == lab \
                and rows[i - 1].get(vl.GRADE) == vl.GRADES[0]:
            i -= 1
        if rows[i].get(vl.GRADE) == vl.GRADES[0] and j + 1 < len(rows) and rows[j + 1].get(LABEL) == lab \
                and rows[j + 1].get(vl.GRADE) == vl.GRADES[1] and j == i:
            j += 1
        return rows[i:j + 1]

    def _delete_row(self, v: vl.View, rec: dict | None = None, tries: int = 0):
        self._close_editor(True)
        rec = rec or self._sel(v)
        if rec is None:
            messagebox.showinfo("행 삭제", "지울 줄을 표에서 먼저 골라 주세요.", parent=self)
            return
        if self.busy or self.queue:            # 방금 고친 칸을 저장하는 중: 끝나면 저절로 이어서
            if tries < 50:
                self._set_status("저장이 끝나면 지웁니다…")
                self.after(200, lambda: self._delete_row(v, rec, tries + 1))
            return
        group = self._group(v.sheet, rec)
        name = str(group[0].get(LABEL, "")).replace("\n", " ") + (f" {len(group)}" if len(group) > 1 else "")
        if not messagebox.askyesno("행 삭제", f"'{name}' 줄을 지울까요?", parent=self):
            return
        self.tabs[v.key]["memo_rec"] = None
        vl.store_delete(v.sheet, [r["_row"] for r in group], kind=self.kind)
        self.rows[v.sheet.key] = vl.store_load(self.kind)[v.sheet.key]
        self._memo_load_empty(v)
        self._fill_tree(v)
        self._set_status(f"'{name}' 줄을 지웠습니다.")
        self.on_change()

    # ---------------- 엑셀로 받기 · 올려 적용 ----------------
    def _wait_saved(self, again, tries: int = 0) -> bool:
        """고치던 칸·메모를 먼저 저장한다. 저장 중이면 끝난 뒤 again()으로 저절로 이어서 한다.
        (예전엔 '저장이 끝난 뒤 다시 눌러 주세요'만 아래에 적고 끝나, 단추를 눌러도 아무 일이 없는 것처럼 보였다)"""
        self._close_editor(True)
        for v in self.views:
            self._memo_save(v)
        if self.busy or self.queue:
            if tries < 100:
                self._set_status("고친 칸을 저장하는 중… 끝나면 이어서 합니다")
                self.after(200, lambda: again(tries + 1))
            else:
                messagebox.showwarning("자격검증 기록", "저장이 끝나지 않아 멈췄습니다. 잠시 뒤 다시 눌러 주세요.", parent=self)
            return False
        return True

    def _export_xlsx(self):
        """[양식 내려받기]: 지금까지 적은 기록이 들어 있는 양식(사용자 요청 2026-12-10 — 처음엔 빈 양식이었다가
        '기존에 사용했던 기록도 같이'). 올려 적용은 시트를 통째로 바꾸므로 기록이 든 파일을 고쳐 올리는 게 맞다."""
        from tkinter import filedialog
        path = filedialog.asksaveasfilename(
            parent=self, title="자격검증 기록 양식 내려받기", defaultextension=".xlsx",
            initialdir=os.path.join(os.path.expanduser("~"), "Desktop"),
            initialfile=f"자격검증기록({self.kind})_{dt.date.today():%Y%m%d}.xlsx", filetypes=[("엑셀 파일", "*.xlsx")])
        if not path:
            return
        try:
            n = vl.store_export_xlsx(path, self.kind)
        except Exception as ex:
            messagebox.showerror("양식 내려받기", f"저장하지 못했습니다(파일이 열려 있으면 닫아 주세요).\n{ex}", parent=self)
            return
        self._set_status(f"✅ 기록 {n}줄이 든 양식을 받았습니다 — {path}")
        if messagebox.askyesno("양식 내려받기", f"지금까지의 기록 {n}줄이 들어 있는 양식을 저장했습니다.\n{path}\n\n"
                               "고치거나 아래에 새 줄을 적은 뒤 [⬆ 엑셀 올려 적용]으로 올리세요.\n"
                               "(올리면 파일 내용으로 바뀌니 기존 줄은 지우지 마세요)\n지금 열어 볼까요?", parent=self):
            os.startfile(path)

    def _import_xlsx(self, tries: int = 0, path: str = ""):
        if not path:
            from tkinter import filedialog
            path = filedialog.askopenfilename(
                parent=self, title="적용할 자격검증 기록 엑셀 고르기",
                initialdir=os.path.join(os.path.expanduser("~"), "Desktop"), filetypes=[("엑셀 파일", "*.xlsx")])
            if not path:
                return
        if not self._wait_saved(lambda n: self._import_xlsx(n, path), tries):
            return
        other = next((k for k in vl.KINDS if k != self.kind and k in os.path.basename(path)), "")
        if other and not messagebox.askyesno(
                "엑셀 올려 적용", f"고른 파일은 {other} 기록입니다(파일 이름: {os.path.basename(path)}).\n"
                                f"지금 화면은 {self.kind} 기록입니다. 그래도 {self.kind} 기록에 적용할까요?\n\n"
                                f"(아니요 → 오른쪽 위에서 {other}로 바꾼 뒤 다시 올려 주세요)", parent=self):
            return
        try:
            got = vl.read_xlsx(path, self.kind)
        except vl.ExcelError as ex:
            messagebox.showwarning("엑셀 올려 적용", str(ex), parent=self)
            return
        except Exception as ex:          # 예상 못 한 오류도 조용히 끝나지 않게 알린다
            messagebox.showwarning("엑셀 올려 적용", f"엑셀을 읽지 못했습니다.\n{type(ex).__name__}: {ex}\n\n"
                                   "엑셀에서 파일을 저장하고 닫은 뒤 다시 올려 주세요.", parent=self)
            return
        lines = "\n".join(f"· {k}: 지금 {len(self.rows[k])}줄 → {len(rows)}줄" for k, rows in got.items())
        if not messagebox.askyesno(
                "엑셀 올려 적용",
                f"올린 파일 내용으로 기록을 바꿉니다.\n\n{lines}\n\n"
                "파일에 없는 시트는 그대로 둡니다. 지금 기록은 백업 폴더에 남겨 둡니다.\n적용할까요?", parent=self):
            return
        self._set_status("엑셀 내용을 적용하는 중…")

        def done(counts):
            book = vl.store_book(self.kind)
            for s in self.sheets:
                self.rows[s.key] = book.rows[s.key]
            for v in self.views:
                self.tabs[v.key]["memo_rec"] = None
                self._memo_load_empty(v)
                self._fill_tree(v)
            self._set_status("✅ 엑셀 내용을 적용했습니다 — "
                             + " · ".join(f"{k} {n}줄" for k, n in counts.items()))
            self.on_change()
        kind = self.kind
        self._run(lambda: vl.store_import_xlsx(path, kind), done)

    def _switch_kind(self, kind: str):
        """오른쪽 위 [영구임대]·[국민임대]: 그 유형의 기록으로 표를 다시 만든다(갱신계약 칸이 다르다)."""
        if kind == self.kind or kind not in vl.KINDS:
            return
        self._close_editor(True)
        for v in self.views:
            self._memo_save(v)
        if self.busy or self.queue:
            self.kind_var.set(self.kind)
            self._set_status("저장이 끝난 뒤 다시 눌러 주세요.")
            return
        cur = self.nb.index("current") if self.nb.tabs() else 0
        self.kind = kind
        self.kind_var.set(kind)
        self.views, self.sheets = vl.views(kind), vl.sheets(kind)
        for tab in self.nb.tabs():
            self.nb.forget(tab)
        self.tabs, self.add_btns = {}, []
        self.rows = {s.key: [] for s in self.sheets}
        for v in self.views:
            self._build_tab(v)
        self.nb.select(min(cur, len(self.views) - 1))
        self.title(f"자격검증 기록 ({kind}) — 주민등록 검증결과")
        self.loaded = False
        self.reload()

    def _close(self):
        self._close_editor(True)
        for v in self.views:
            self._memo_save(v)
        if self.busy or self.queue:
            if not messagebox.askyesno("자격검증 기록", "아직 저장하는 중입니다. 그래도 닫을까요?", parent=self):
                return
        self.destroy()
