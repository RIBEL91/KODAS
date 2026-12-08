"""품질평가 체크하기 창.

왼쪽 메뉴(WISE 메뉴처럼 접고 펴기):
  ⊙ 평가부문(A열, 점수)            ← 누르면 펼침/접기, 펼친 부문은 초록
    + 평가영역(B열, 점수)          ← 누르면 아래 번호 목록이 열림(−)
      ㄴ 1-1 평가지표(C열, 점수)    ← 누르면 오른쪽에 평가항목
  위 '메뉴 검색'에 번호·이름을 넣으면 맞는 것만 펼쳐 보여 준다.
오른쪽: 평가항목마다 배점·평가기준, H열 준비서류(공문 첨부 / ○○ 준비(별첨) / 안내),
  '평가 관련 공문' — 초안 평가 근거(I열, 대장관리에서 찾아 적은 공문)를 한 줄씩. 달마다 되풀이되는
  공문은 가장 최근 하나만. 맞는 KODAS 서식이 있으면 [공문 작성하기]. 그리고 넣은 공문.
- 창을 열 때 엑셀에 열려 있는 초안(평가표)이 있으면 그것을 연다.
- 관련 공문은 같은 일끼리 묶는다(홍보 + 결과 보고 등). 묶음·항목을 [완료] 체크하면 초록색.
- 관련 공문 줄의 [✏ 공문 작성하기]는 언제나 누를 수 있다. 그 공문이 아직 KODAS에 없으면 홈넷 대장에서
  문서번호로 열어 [PC저장] PDF로 받아 KODAS에 넣고(나의 공문 업로드와 같은 방법 + 나의 공문 목록에도),
  바로 공문 작성 화면을 연다. 받은 PDF는 넣은 뒤 바로 지운다(개인정보 원칙).
- 오른쪽 위 [📥 관련 공문 받아 KODAS에 넣기]: 지금 번호 / 전체의 없는 공문을 한꺼번에.
- 묶음마다 주기(월별·분기·반기·연간)와 나간 달을 기억해 두어, 나중에 일정표와 잇는다(qc.schedule_tasks).
- 오른쪽 위 [📎 공문 넣기]: 공문 파일을 고르고 '부문 1-1 ①' 같은 항목을 골라 넣는다(경로만 저장).
- [◀ 이전 번호] [다음 번호 ▶]로 1-1부터 차례로 넘긴다.
"""
import os
import re
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import datetime as dt

import paths
import quality_check as qc
import quality_eval as qe
import ui_kit

KIND_ICON = {"공문": "📎", "별첨": "📁", "안내": "ℹ"}
KIND_COLOR = {"공문": "#1a5fb4", "별첨": "#1c2433", "안내": "#8a6d00"}
CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮"

# 왼쪽 메뉴 색(WISE 메뉴 느낌)
M_BG = "#ffffff"
M_HEAD = "#dfe8f5"          # 부문 막대(접힘)
M_HEAD_LINE = "#9fb4d6"
M_OPEN = "#7cc142"          # 펼친 부문 막대(초록)
M_OPEN_LINE = "#5a9e25"
M_ROW_LINE = "#e3e8f0"
M_SUB_LINE = "#8cc63f"      # 열린 영역 아래 번호 상자 테두리
M_SEL = "#e9f5dc"           # 고른 번호
DONE_BG = "#e3f4e1"         # 완료(초록)
DONE_LINE = "#34a853"
DONE_FG = "#1e7b34"
CARD_BG = "#f8faff"


class QualityCheckDialog(tk.Toplevel):
    def __init__(self, master, cfg: dict, k: float, log, save_cfg=None, templates=None, write_doc=None,
                 homnet_run=None, make_template=None, get_templates=None, add_mydoc=None):
        super().__init__(master)
        self.add_mydoc = add_mydoc                    # (서식, 주기) → 나의 공문 목록에 넣기
        self.make_template = make_template            # PDF → 서식(나의 공문 업로드) → Template
        self.get_templates = get_templates            # 지금 KODAS 서식 목록(서식을 새로 만든 뒤 다시 읽기)
        self.homnet_run = homnet_run                  # job(driver, log)를 홈넷 로그인 뒤 작업 스레드에서
        self.path = ""
        self.busy = False
        self.cfg, self.k, self.log, self.save_cfg = cfg, k, log, save_cfg
        self.templates = list(templates or [])        # KODAS 공문 서식들
        self.write_doc = write_doc                    # 서식 → 공문 작성 화면 열기
        self.title("품질평가 체크하기")
        self.geometry(f"{int(1360 * k)}x{int(840 * k)}")
        self.minsize(int(1000 * k), int(600 * k))
        self.configure(background=ui_kit.PAGE)
        self.F = ui_kit.FONT
        bundled = os.path.join(paths.bundle_dir(), "assets", "품질평가")     # 기본 평가표·체크 기록
        self.store = qc.load_store(paths.data_dir(), bundled)
        self.parts: list = []
        self.flat: list = []
        self.sel = [None, None, None]          # 고른 부문·영역·지표
        self.open_parts: set = set()
        self.open_areas: set = set()
        self._build()
        path = qc.open_draft() or cfg.get("quality_check_xlsx") or cfg.get("quality_xlsx") or ""
        if not (path and os.path.isfile(path)):
            path = qc.default_sheet(paths.data_dir(), bundled)
        if path and os.path.isfile(path):
            self._open(path)
        else:
            self.after(200, self._pick_file)

    # ---------------- 틀 ----------------
    def _build(self):
        F, k = self.F, self.k
        top = tk.Frame(self, background=ui_kit.PAGE)
        top.pack(fill="x", padx=16, pady=(12, 6))
        tk.Label(top, text="품질평가 체크하기", font=(F, 15, "bold"), fg=ui_kit.TEXT,
                 background=ui_kit.PAGE).pack(side="left")
        tk.Label(top, text=" 테스트중 ", font=(F, 9, "bold"), fg="white", background="#f59e0b").pack(
            side="left", padx=8)
        ttk.Button(top, text="평가표 바꾸기…", command=self._pick_file).pack(side="right")
        ttk.Button(top, text="📎 공문 넣기", style="Accent.TButton", command=self._put_docs).pack(
            side="right", padx=(0, 8))
        self.fetch_btn = ttk.Button(top, text="📥 관련 공문 받아 KODAS에 넣기", command=self._fetch_missing)
        self.fetch_btn.pack(side="right", padx=(0, 8))
        self.file_lbl = tk.Label(top, text="", fg=ui_kit.SUB, background=ui_kit.PAGE, font=(F, 10))
        self.file_lbl.pack(side="right", padx=8)
        self.sum_lbl = tk.Label(self, text="", fg=ui_kit.SUB, background=ui_kit.PAGE, font=(F, 10), anchor="w")
        self.sum_lbl.pack(fill="x", padx=18)

        bot = tk.Frame(self, background=ui_kit.PAGE)
        bot.pack(side="bottom", fill="x", padx=16, pady=(4, 12))
        ttk.Button(bot, text="닫기", command=self.destroy).pack(side="right")
        self.next_btn = ttk.Button(bot, text="다음 번호 ▶", style="Accent.TButton", command=lambda: self._step(1))
        self.next_btn.pack(side="right", padx=6)
        self.prev_btn = ttk.Button(bot, text="◀ 이전 번호", command=lambda: self._step(-1))
        self.prev_btn.pack(side="right")
        tk.Label(bot, text="📎 공문이 필요한 서류   📁 서류 준비(별첨)   ℹ 안내", fg=ui_kit.SUB, background=ui_kit.PAGE,
                 font=(F, 10)).pack(side="left")

        body = tk.Frame(self, background=ui_kit.PAGE)
        body.pack(fill="both", expand=True, padx=16, pady=(6, 4))

        # ---- 왼쪽 메뉴 ----
        side = tk.Frame(body, background=M_BG, highlightthickness=1, highlightbackground=M_HEAD_LINE,
                        width=int(300 * k))
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        sh = tk.Frame(side, background="#eef2f8")
        sh.pack(fill="x")
        tk.Label(sh, text="메뉴 검색", font=(F, 10, "bold"), fg=ui_kit.TEXT, background="#eef2f8").pack(
            anchor="w", padx=8, pady=(6, 2))
        srow = tk.Frame(sh, background="#eef2f8")
        srow.pack(fill="x", padx=8, pady=(0, 8))
        self.q = tk.StringVar()
        ent = ttk.Entry(srow, textvariable=self.q)
        ent.pack(side="left", fill="x", expand=True)
        tk.Button(srow, text="🔍", relief="flat", background="#5b6b82", fg="white", activebackground="#465670",
                  command=self._draw_menu, cursor="hand2").pack(side="left", padx=(2, 0))
        ent.bind("<Return>", lambda _e: self._draw_menu())
        self.q.trace_add("write", lambda *_a: self.after_idle(self._draw_menu))
        mbox = tk.Frame(side, background=M_BG)
        mbox.pack(fill="both", expand=True)
        self.mcanvas = tk.Canvas(mbox, background=M_BG, highlightthickness=0)
        msb = ttk.Scrollbar(mbox, orient="vertical", command=self.mcanvas.yview)
        self.mcanvas.configure(yscrollcommand=msb.set)
        msb.pack(side="right", fill="y")
        self.mcanvas.pack(side="left", fill="both", expand=True)
        self.menu = tk.Frame(self.mcanvas, background=M_BG)
        self.mwin = self.mcanvas.create_window(0, 0, window=self.menu, anchor="nw")
        self.menu.bind("<Configure>", lambda _e: self.mcanvas.configure(scrollregion=self.mcanvas.bbox("all")))
        self.mcanvas.bind("<Configure>", lambda e: self.mcanvas.itemconfigure(self.mwin, width=e.width))

        # ---- 오른쪽: 평가항목 ----
        self.detail_box = tk.Frame(body, background=ui_kit.CARD, highlightthickness=1,
                                   highlightbackground=ui_kit.BORDER)
        self.detail_box.pack(side="left", fill="both", expand=True, padx=(8, 0))
        self.canvas = tk.Canvas(self.detail_box, background=ui_kit.CARD, highlightthickness=0)
        sb = ttk.Scrollbar(self.detail_box, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, background=ui_kit.CARD)
        self.win_id = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self.win_id, width=e.width))
        self.bind("<MouseWheel>", self._wheel, add="+")

    def _wheel(self, e):
        try:
            w = self.winfo_containing(e.x_root, e.y_root)
        except (tk.TclError, KeyError):
            return
        while w is not None:
            if w in (self.canvas, self.inner):
                self.canvas.yview_scroll(int(-e.delta / 120), "units")
                return
            if w in (self.mcanvas, self.menu):
                self.mcanvas.yview_scroll(int(-e.delta / 120), "units")
                return
            w = getattr(w, "master", None)

    # ---------------- 평가표 ----------------
    def _pick_file(self):
        cur = self.cfg.get("quality_check_xlsx") or self.cfg.get("quality_xlsx") or ""
        path = filedialog.askopenfilename(
            title="품질평가 평가표(항목별평가표) 엑셀 고르기", parent=self,
            initialdir=os.path.dirname(cur) or os.path.expanduser("~\\Desktop"),
            filetypes=[("엑셀", "*.xlsx *.xlsm"), ("모든 파일", "*.*")])
        if path:
            self._open(path)

    def _open(self, path: str):
        try:
            parts = qc.load_tree(path)
        except Exception as ex:
            messagebox.showerror("품질평가 체크하기", f"평가표를 읽지 못했습니다.\n{ex}", parent=self)
            return
        self.parts, self.flat = parts, qc.indicators(parts)
        self.cfg["quality_check_xlsx"] = path
        if self.save_cfg:
            try:
                self.save_cfg()
            except Exception:
                pass
        self.file_lbl.config(text=os.path.basename(path))
        self.path = path
        self.sel = [None, None, None]
        self.open_parts, self.open_areas = set(), set()
        self._draw_menu()
        self._welcome()
        self._summary()
        self.log(f"품질평가 체크하기: {path} — 평가항목 {sum(len(x[2].items) for x in self.flat)}개")

    def _summary(self):
        items = [it for _p, _a, ind in self.flat for it in ind.items]
        done = sum(1 for it in items if qc.files_of(self.store, qc.key(it)))
        docs = sum(len(qc.related_docs(it.basis)) for it in items)
        self.sum_lbl.config(text=f"평가항목 {len(items)}개 · 평가 관련 공문 {docs}건 · 공문을 넣은 항목 {done}개"
                                 " — 왼쪽 메뉴에서 부문 › 영역 › 번호를 누르세요.")

    def _welcome(self):
        F = self.F
        self._clear()
        tk.Label(self.inner, text="왼쪽 메뉴에서 평가부문을 눌러 펼치고,\n영역(+)을 눌러 번호(ㄴ)를 고르세요.",
                 font=(F, 13), fg=ui_kit.SUB, background=ui_kit.CARD, justify="left").pack(
            anchor="w", padx=24, pady=24)
        self._nav_state()

    def _clear(self):
        for w in self.inner.winfo_children():
            w.destroy()
        self.canvas.yview_moveto(0)

    # ---------------- 왼쪽 메뉴 ----------------
    @staticmethod
    def _plain(s: str) -> str:
        return (s or "").replace(" ", "")

    def _hit(self, ind) -> bool:
        q = self._plain(self.q.get())
        if not q:
            return True
        if re.fullmatch(r"\d+(-\d+)?", q):            # '1-3' · '2' 처럼 번호로 찾으면 번호만 맞춘다
            return ind.no == q or ind.no.startswith(q + "-")
        text = self._plain(ind.label + " " + " ".join(it.text for it in ind.items))
        return q in text

    def _files_n(self, ind) -> int:
        return sum(len(qc.files_of(self.store, qc.key(it))) for it in ind.items)

    def _draw_menu(self):
        F = self.F
        for w in self.menu.winfo_children():
            w.destroy()
        searching = bool(self.q.get().strip())
        any_hit = False
        for pi, p in enumerate(self.parts):
            hits = {id(ind) for a in p.areas for ind in a.indicators if self._hit(ind)}
            if searching and not hits:
                continue
            any_hit = True
            opened = searching or pi in self.open_parts
            chosen = self.sel[0] is p
            bg, line, fg = (M_OPEN, M_OPEN_LINE, "white") if (opened or chosen) else (M_HEAD, M_HEAD_LINE, ui_kit.TEXT)
            head = tk.Frame(self.menu, background=bg, highlightthickness=1, highlightbackground=line,
                            cursor="hand2")
            head.pack(fill="x", padx=4, pady=(4, 0))
            lab = tk.Label(head, text=("⊖ " if opened else "⊕ ") + p.label, font=(F, 11, "bold"), fg=fg,
                           background=bg, anchor="w")
            lab.pack(fill="x", padx=8, pady=5)
            for w in (head, lab):
                w.bind("<Button-1>", lambda _e, pi=pi: self._toggle_part(pi))
            if not opened:
                continue
            for ai, a in enumerate(p.areas):
                inds = [x for x in a.indicators if not searching or id(x) in hits]
                if not inds:
                    continue
                if not a.name:                      # 영역이 없는 부문: 번호를 바로
                    self._ind_box(p, a, inds)
                    continue
                key = (pi, ai)
                a_open = searching or key in self.open_areas
                row = tk.Frame(self.menu, background=M_BG, cursor="hand2")
                row.pack(fill="x", padx=4)
                lab = tk.Label(row, text=("− " if a_open else "+ ") + a.label, font=(F, 10, "bold"),
                               fg=ui_kit.TEXT, background=M_BG, anchor="w")
                lab.pack(fill="x", padx=8, pady=4)
                tk.Frame(self.menu, background=M_ROW_LINE, height=1).pack(fill="x", padx=4)
                for w in (row, lab):
                    w.bind("<Button-1>", lambda _e, key=key: self._toggle_area(key))
                if a_open:
                    self._ind_box(p, a, inds)
        if not any_hit:
            tk.Label(self.menu, text="찾는 번호·이름이 없습니다.", fg=ui_kit.SUB, background=M_BG,
                     font=(F, 10)).pack(anchor="w", padx=10, pady=10)

    def _ind_box(self, p, a, inds):
        """열린 영역 아래 초록 테두리 상자: ㄴ 1-1 지표 (점수)."""
        F = self.F
        box = tk.Frame(self.menu, background=M_BG, highlightthickness=1, highlightbackground=M_SUB_LINE)
        box.pack(fill="x", padx=(10, 6), pady=(2, 6))
        for ind in inds:
            on = self.sel[2] is ind
            fin = all(qc.item_done(self.store, it) for it in ind.items)
            bg = M_SEL if on else (DONE_BG if fin else M_BG)
            n = self._files_n(ind)
            r = tk.Frame(box, background=bg, cursor="hand2")
            r.pack(fill="x")
            lab = tk.Label(r, text=f"ㄴ {ind.label}" + (f"  📎{n}" if n else "") + ("  ✔" if fin else ""),
                           font=(F, 10, "bold" if on else "normal"), fg=DONE_FG if fin else ui_kit.TEXT,
                           background=bg, anchor="w", justify="left", wraplength=int(250 * self.k))
            lab.pack(fill="x", padx=(10, 6), pady=3)
            for w in (r, lab):
                w.bind("<Button-1>", lambda _e, p=p, a=a, ind=ind: self._select(p, a, ind))
                if not on:
                    w.bind("<Enter>", lambda _e, r=r, lab=lab: (r.config(background="#f2f7ec"),
                                                                 lab.config(background="#f2f7ec")))
                    w.bind("<Leave>", lambda _e, r=r, lab=lab, bg=bg: (r.config(background=bg),
                                                                        lab.config(background=bg)))

    def _toggle_part(self, pi: int):
        if pi in self.open_parts:
            self.open_parts.discard(pi)
        else:
            self.open_parts.add(pi)
        self._draw_menu()

    def _toggle_area(self, key):
        if key in self.open_areas:
            self.open_areas.discard(key)
        else:
            self.open_areas.add(key)
        self._draw_menu()

    def _select(self, p, a, ind):
        """번호를 고르면: 메뉴에서 그 부문·영역을 펼쳐 두고 오른쪽에 평가항목."""
        self.sel = [p, a, ind]
        pi = self.parts.index(p)
        self.open_parts.add(pi)
        self.open_areas.add((pi, p.areas.index(a)))
        self._draw_menu()
        self._show_items()

    def _step(self, d: int):
        if not self.flat:
            return
        cur = self.sel[2]
        idx = next((n for n, x in enumerate(self.flat) if x[2] is cur), -1)
        idx = 0 if idx < 0 else max(0, min(len(self.flat) - 1, idx + d))
        self._select(*self.flat[idx])

    def _nav_state(self):
        ind = self.sel[2]
        pos = next((n for n, x in enumerate(self.flat) if x[2] is ind), -1)
        self.prev_btn.state(["!disabled"] if pos > 0 else ["disabled"])
        self.next_btn.state(["!disabled"] if self.flat and pos < len(self.flat) - 1 else ["disabled"])

    # ---------------- 평가항목 ----------------
    def _show_items(self):
        F, k = self.F, self.k
        p, a, ind = self.sel
        self._clear()
        wrap = max(int(self.canvas.winfo_width()) - 60, int(560 * k))
        crumb = " › ".join(x for x in (p.label, a.label if a.name else "") if x)
        tk.Label(self.inner, text=crumb, font=(F, 10), fg=ui_kit.SUB, background=ui_kit.CARD, anchor="w").pack(
            fill="x", padx=16, pady=(12, 0))
        tk.Label(self.inner, text=ind.label, font=(F, 14, "bold"), fg=ui_kit.TEXT, background=ui_kit.CARD,
                 anchor="w").pack(fill="x", padx=16, pady=(2, 8))
        for n, it in enumerate(ind.items):
            self._item_card(it, n, wrap)
        self._nav_state()

    def _item_card(self, it, n: int, wrap: int):
        F = self.F
        k = qc.key(it)
        fin = qc.item_done(self.store, it)
        bg = DONE_BG if fin else CARD_BG
        card = tk.Frame(self.inner, background=bg, highlightthickness=2 if fin else 1,
                        highlightbackground=DONE_LINE if fin else ui_kit.BORDER)
        card.pack(fill="x", padx=16, pady=(0, 10))
        head = tk.Frame(card, background=bg)
        head.pack(fill="x", padx=12, pady=(10, 2))
        mark = CIRCLED[n] if n < len(CIRCLED) else f"{n + 1}."
        tk.Label(head, text=f"{mark} {it.text}", font=(F, 11, "bold"), fg=ui_kit.TEXT, background=bg,
                 anchor="w", justify="left", wraplength=wrap - 160).pack(side="left", fill="x", expand=True)
        var = tk.BooleanVar(value="*" in qc.done_of(self.store, k))
        tk.Checkbutton(head, text="이 항목 완료", variable=var, background=bg, activebackground=bg,
                       font=(F, 10, "bold"), fg=DONE_FG, selectcolor="white",
                       command=lambda k=k, var=var: self._mark(k, "*", var.get())).pack(side="right", padx=(10, 0))
        tk.Label(head, text=qc.score_text(it) + ("  ✔ 완료" if fin else ""), font=(F, 10, "bold"),
                 fg=DONE_FG if fin else ui_kit.PRIMARY, background=bg).pack(side="right")
        if it.criteria:
            tk.Label(card, text="[평가기준] " + it.criteria, font=(F, 10), fg=ui_kit.SUB, background=bg,
                     anchor="w", justify="left", wraplength=wrap).pack(fill="x", padx=12, pady=(2, 4))
        todo = qc.tasks(it.docs)
        if todo:
            tk.Label(card, text="준비할 것", font=(F, 10, "bold"), fg=ui_kit.TEXT, background=bg,
                     anchor="w").pack(fill="x", padx=12, pady=(4, 0))
            for t in todo:
                tk.Label(card, text=f"{KIND_ICON[t.kind]} {t.line}", font=(F, 10), fg=KIND_COLOR[t.kind],
                         background=bg, anchor="w", justify="left", wraplength=wrap - 20).pack(
                    fill="x", padx=(20, 12))
                for d in t.details:
                    tk.Label(card, text="    " + d, font=(F, 9), fg=ui_kit.SUB, background=bg, anchor="w",
                             justify="left", wraplength=wrap - 40).pack(fill="x", padx=(20, 12))
        self._related(card, it, wrap)
        files = qc.files_of(self.store, qc.key(it))
        att = tk.Frame(card, background=bg)
        att.pack(fill="x", padx=12, pady=(4, 10))
        tk.Label(att, text=f"넣은 공문 {len(files)}개" if files else "넣은 공문 없음 (오른쪽 위 [📎 공문 넣기])",
                 font=(F, 10, "bold") if files else (F, 9), fg="#1a7f37" if files else ui_kit.MUTED,
                 background=bg, anchor="w").pack(fill="x")
        for f in files:
            row = tk.Frame(att, background=bg)
            row.pack(fill="x", pady=(3, 0))
            ok = os.path.isfile(f)
            tk.Label(row, text=("📄 " if ok else "⚠ (파일 없음) ") + os.path.basename(f), font=(F, 10),
                     fg=ui_kit.TEXT if ok else "#b45309", background=bg, anchor="w").pack(side="left")
            ttk.Button(row, text="빼기", command=lambda it=it, f=f: self._detach(it, f)).pack(side="right")
            if ok:
                ttk.Button(row, text="열기", command=lambda f=f: os.startfile(f)).pack(side="right", padx=4)

    # ---------------- 평가 관련 공문(초안 평가 근거) — 묶음 ----------------
    def _related(self, card, it, wrap: int):
        F = self.F
        k = qc.key(it)
        docs = qc.related_docs(it.basis)
        bs = qc.bundles(docs)
        box = tk.Frame(card, background="#eef4ff", highlightthickness=1, highlightbackground="#cfdcf7")
        box.pack(fill="x", padx=12, pady=(8, 2))
        n_done = sum(qc.bundle_done(self.store, k, b) for b in bs)
        tk.Label(box, text=(f"평가 관련 공문 {len(docs)}건 · {len(bs)}묶음" + (f"  (완료 {n_done}/{len(bs)})" if bs else ""))
                 if docs else "평가 관련 공문", font=(F, 10, "bold"), fg=ui_kit.PRIMARY, background="#eef4ff",
                 anchor="w").pack(fill="x", padx=8, pady=(6, 2))
        if not docs:
            tk.Label(box, text="초안 평가 근거에 대장관리 공문이 없습니다.", font=(F, 9), fg=ui_kit.SUB,
                     background="#eef4ff", anchor="w").pack(fill="x", padx=10, pady=(0, 8))
            return
        for b in bs:
            on = qc.bundle_done(self.store, k, b)
            bbg, line = (DONE_BG, DONE_LINE) if on else ("#ffffff", "#d6e0f0")
            f = tk.Frame(box, background=bbg, highlightthickness=1, highlightbackground=line)
            f.pack(fill="x", padx=8, pady=3)
            top = tk.Frame(f, background=bbg)
            top.pack(fill="x", padx=6, pady=(4, 0))
            var = tk.BooleanVar(value=on)
            tk.Checkbutton(top, text="완료", variable=var, background=bbg, activebackground=bbg,
                           font=(F, 10, "bold"), fg=DONE_FG, selectcolor="white",
                           command=lambda b=b, var=var: self._mark(k, b.id, var.get())).pack(side="left")
            cyc = b.cycle + (f" {''.join(b.period)}" if b.period else "")
            tk.Label(top, text=f"[{cyc}]", font=(F, 9), fg=ui_kit.SUB, background=bbg).pack(side="left", padx=4)
            if len(b.docs) > 1:
                tk.Label(top, text=f"관련 공문 {len(b.docs)}건 한 묶음", font=(F, 9, "bold"), fg="#5a3fb0",
                         background=bbg).pack(side="left", padx=4)
            if b.cycle == "월별":
                self._month_row(f, k, b, bbg)
            for d in b.docs:
                row = tk.Frame(f, background=bbg)
                row.pack(fill="x", padx=(28, 6), pady=1)
                tk.Label(row, text=f"📄 {d.title}", font=(F, 10), fg=DONE_FG if on else ui_kit.TEXT, background=bbg,
                         anchor="w", justify="left", wraplength=int(wrap * 0.55)).pack(side="left")
                if d.more:
                    tk.Label(row, text=f"매달 반복 · 외 {d.more}건", font=(F, 9), fg="#8a6d00",
                             background="#fff4d6").pack(side="left", padx=6)
                t = qc.template_for(self.store, self.templates, k, d)
                ttk.Button(row, text="✏ 공문 작성하기", style="Accent.TButton",
                           command=lambda it=it, d=d: self._write_doc(it, d)).pack(side="right", padx=2)
                if t is not None:
                    tk.Label(row, text=f"KODAS: {t.label}", font=(F, 9), fg=ui_kit.SUB, background=bbg).pack(
                        side="right", padx=6)
                else:
                    tk.Label(row, text="KODAS에 없음 — 누르면 대장에서 받아 넣음", font=(F, 9), fg="#b45309",
                             background=bbg).pack(side="right", padx=6)
            tk.Frame(f, background=bbg, height=4).pack()
        tk.Frame(box, background="#eef4ff", height=4).pack()

    def _month_row(self, f, k: str, b, bbg: str):
        """매달 작성해야 하는 공문: 1~12월 칸. 작성한 달 초록 ✔, 지났는데 안 한 달 빨강, 아직 안 온 달 회색.
        처음은 대장에서 그 달에 공문이 나갔는지로 자동 체크, 누르면 바꾼다."""
        F = self.F
        checks = qc.month_checks(self.store, k, b)
        due = set(qc.due_months(b))
        row = tk.Frame(f, background=bbg)
        row.pack(fill="x", padx=(28, 6), pady=(2, 3))
        n_ok = sum(checks[m] for m in due)
        tk.Label(row, text=f"매달 작성 {n_ok}/{len(due)}", font=(F, 9, "bold"),
                 fg=DONE_FG if due and n_ok == len(due) else "#b42318", background=bbg).pack(side="left", padx=(0, 6))
        for m in range(1, 13):
            ok = checks[m]
            if ok:
                fg, bg, txt = "white", "#2e9e4f", f"✔{m}월"
            elif m in due:
                fg, bg, txt = "white", "#d14343", f"✗{m}월"
            else:
                fg, bg, txt = ui_kit.MUTED, "#eef1f5", f"{m}월"
            lab = tk.Label(row, text=txt, font=(F, 9, "bold"), fg=fg, background=bg, width=5, cursor="hand2",
                           padx=1, pady=1)
            lab.pack(side="left", padx=1)
            lab.bind("<Button-1>", lambda _e, m=m, ok=ok: self._set_month(k, b.id, m, not ok))

    def _set_month(self, k: str, bid: str, m: int, on: bool):
        qc.set_month(self.store, k, bid, m, on)
        self._save()

    def _mark(self, k: str, bid: str, on: bool):
        qc.set_done(self.store, k, bid, on)
        self._save()

    # ---------------- [✏ 공문 작성하기] / [📥 관련 공문 받아 KODAS에 넣기] ----------------
    def _write_doc(self, it, d):
        """공문 작성하기: KODAS에 있으면 바로 열고, 없으면 대장에서 받아 넣은 뒤 연다."""
        t = qc.template_for(self.store, self.templates, qc.key(it), d)
        if t is not None:
            if self.write_doc is not None:
                self.write_doc(t)
            return
        if not messagebox.askokcancel(
                "공문 작성하기", f"{d.title}\n\n이 공문은 아직 KODAS에 없습니다.\n"
                                "홈넷 대장에서 이 문서번호를 열어 [PC저장] PDF로 받아 KODAS에 넣고, "
                                "공문 작성 화면을 엽니다.\n(나의 공문 목록에도 넣습니다. 받은 PDF는 넣은 뒤 바로 지웁니다)",
                parent=self):
            return
        self._fetch_missing([(it, d)], open_after=True)

    def _fetch_missing(self, todo=None, open_after: bool = False):
        """KODAS에 없는 관련 공문을 대장에서 PC저장 PDF로 받아 KODAS에 넣는다. todo가 없으면 지금 번호만/전체."""
        title = "관련 공문 받아 KODAS에 넣기"
        if self.busy or not self.flat:
            return
        if self.homnet_run is None or self.make_template is None:
            messagebox.showinfo(title, "홈넷에 연결할 수 없는 화면입니다.", parent=self)
            return
        if todo is None:
            cur = self.sel[2]
            all_items = [it for _p, _a, ind in self.flat for it in ind.items]
            miss_all = qc.docs_without_template(self.store, self.templates, all_items)
            miss_cur = qc.docs_without_template(self.store, self.templates, cur.items) if cur is not None else []
            if not miss_all:
                messagebox.showinfo(title, "관련 공문이 모두 KODAS에 있습니다.", parent=self)
                return
            if miss_cur:
                ans = messagebox.askyesnocancel(
                    title, f"KODAS에 없는 관련 공문: 지금 번호({cur.no}) {len(miss_cur)}건 · 전체 {len(miss_all)}건\n\n"
                           "[예] 지금 번호만   [아니요] 전체   [취소] 그만\n\n"
                           "홈넷 대장에서 문서번호로 열어 [PC저장] PDF로 받아 KODAS에 넣습니다(나의 공문 목록에도).\n"
                           "받은 PDF는 넣은 뒤 바로 지웁니다.", parent=self)
                if ans is None:
                    return
                todo = miss_cur if ans else miss_all
            else:
                if not messagebox.askyesno(title, f"KODAS에 없는 관련 공문 {len(miss_all)}건을 홈넷 대장에서 받아 "
                                                  "KODAS에 넣을까요?\n(문서가 많으면 시간이 걸립니다)", parent=self):
                    return
                todo = miss_all
        year = qe.sheet_year(self.path) or dt.date.today().year
        pw = self.cfg.get("homnet_pw", "")
        office = self.cfg.get("단지명", "")
        from quality_view import _cache_dir
        cache = _cache_dir()
        self.busy = True
        self.fetch_btn.state(["disabled"])
        self.fetch_btn.config(text="📥 대장에서 받는 중…")

        def post(fn):
            try:
                self.after(0, fn)
            except (tk.TclError, RuntimeError):
                pass

        def job(driver, _log):
            return qc.fetch_for_templates(driver, todo, year, cache, pw, office, log=self.log)

        def ok(res):
            post(lambda: self._fetched(res, open_after))

        def err(ex):
            post(lambda: self._fetched({"error": str(ex)}))
        self.log(f"▶ 품질평가 체크하기: 관련 공문 {len(todo)}건을 대장에서 받아 KODAS에 넣습니다…")
        self.homnet_run(job, ok, err)

    def _fetched(self, res: dict, open_after: bool = False):
        import pii_guard
        title = "관련 공문 받아 KODAS에 넣기"
        self.busy = False
        try:
            self.fetch_btn.state(["!disabled"])
            self.fetch_btn.config(text="📥 관련 공문 받아 KODAS에 넣기")
        except tk.TclError:
            pass
        if res.get("error"):
            messagebox.showerror(title, f"대장에서 받지 못했습니다.\n{res['error']}", parent=self)
            return
        made, bad, by_pdf, first = [], list(res.get("failed", [])), {}, None
        items = {qc.key(it): it for _p, _a, ind in self.flat for it in ind.items}
        for k, no, dtitle, pdf in res.get("got", []):
            t = by_pdf.get(pdf)
            if pdf not in by_pdf:                   # 같은 공문이 여러 항목에 있으면 하나만 넣는다
                try:
                    t = self.make_template(pdf)
                except Exception as ex:
                    t = None
                    self.log(f"   ✗ KODAS에 넣지 못함: {dtitle} — {ex}")
                by_pdf[pdf] = t
                if t is not None and self.add_mydoc is not None:
                    try:
                        self.add_mydoc(t, qc.cycle_of(items.get(k), no))
                    except Exception as ex:
                        self.log(f"   (나의 공문 목록에 넣지 못함: {ex})")
            if t is None:
                bad.append(f"{no}({dtitle}) — PDF를 공문으로 읽지 못함")
                continue
            qc.set_tpl(self.store, k, no, t.file_name)
            first = first or t
            made.append(f"{no} {dtitle}")
        for pdf in by_pdf:                          # 받은 PDF는 넣은 뒤 바로 지운다
            pii_guard.remove(pdf)
        if self.get_templates is not None:
            self.templates = list(self.get_templates())
        self._save()
        self.log(f"✅ 대장 공문 {len(made)}건을 KODAS에 넣음" + (f" · 못 함 {len(bad)}건" if bad else ""))
        if open_after and first is not None and not bad and self.write_doc is not None:
            self.write_doc(first)                   # 한 건: 바로 공문 작성 화면으로
            return
        lines = [f"KODAS에 넣은 공문 {len(made)}건 — [✏ 공문 작성하기]로 바로 쓸 수 있습니다."]
        lines += ["  · " + x for x in made[:8]] + (["  …"] if len(made) > 8 else [])
        if res.get("not_found"):
            lines.append(f"\n대장에서 못 찾은 공문 {len(res['not_found'])}건: " + ", ".join(res["not_found"][:5]))
        if bad:
            lines.append(f"\n넣지 못한 공문 {len(bad)}건:")
            lines += ["  · " + x for x in bad[:6]]
        if made:
            lines.append("\n[나의 공문 작성] 목록과 [서식 고르기]의 '나의 공문 업로드' 묶음에도 들어 있습니다.\n"
                         "이름·동호수·연락처·날짜는 공문 쓸 때 넣는 칸이 되었습니다. 쓰기 전에 한 번 훑어봐 주세요.")
        (messagebox.showinfo if made else messagebox.showwarning)(title, "\n".join(lines), parent=self)

    # ---------------- [📎 공문 넣기] ----------------
    def _put_docs(self):
        """공문 파일을 고르고, 넣을 항목(부문 1-1 ① …)을 고른다."""
        if not self.flat:
            return
        items = [it for _p, _a, ind in self.flat for it in ind.items]
        F, k = self.F, self.k
        dlg = tk.Toplevel(self)
        dlg.title("공문 넣기")
        dlg.transient(self)
        dlg.configure(padx=18, pady=14)
        dlg.geometry(f"{int(720 * k)}x{int(560 * k)}")
        tk.Label(dlg, text="① 넣을 공문 파일", font=(F, 11, "bold"), anchor="w").pack(fill="x")
        frow = tk.Frame(dlg)
        frow.pack(fill="x", pady=(4, 10))
        chosen: list = []
        flbl = tk.Label(frow, text="아직 고르지 않았습니다", fg=ui_kit.MUTED, anchor="w", justify="left")

        def pick_files():
            fs = filedialog.askopenfilenames(title="넣을 공문 파일 고르기", parent=dlg,
                                             filetypes=[("공문·문서", "*.pdf *.hwp *.hwpx *.docx *.xlsx *.jpg *.png"),
                                                        ("모든 파일", "*.*")])
            if fs:
                chosen[:] = [os.path.abspath(f) for f in fs]
                flbl.config(text="\n".join(os.path.basename(f) for f in chosen[:6])
                            + (f"\n… 외 {len(chosen) - 6}개" if len(chosen) > 6 else ""), fg=ui_kit.TEXT)
        ttk.Button(frow, text="📂 파일 고르기…", command=pick_files).pack(side="left", anchor="n")
        flbl.pack(side="left", padx=10, fill="x")
        tk.Label(dlg, text="② 어느 평가항목에 넣을까요? (평가부문 · 번호 · 항목)", font=(F, 11, "bold"),
                 anchor="w").pack(fill="x")
        q = tk.StringVar()
        ent = ttk.Entry(dlg, textvariable=q)
        ent.pack(fill="x", pady=(4, 4))
        lb = tk.Listbox(dlg, font=(F, 10), activestyle="none", exportselection=False, height=14)
        lb.pack(fill="both", expand=True)
        shown: list = []

        def refresh(*_a):
            words = q.get().split()
            shown[:] = [it for it in items if all(w in qc.item_label(it) for w in words)]
            lb.delete(0, "end")
            for it in shown:
                n = len(qc.files_of(self.store, qc.key(it)))
                lb.insert("end", qc.item_label(it) + (f"   📎{n}" if n else ""))
        q.trace_add("write", refresh)
        refresh()
        cur = self.sel[2]
        if cur is not None and cur.items and cur.items[0] in shown:     # 보고 있던 번호를 먼저 골라 둔다
            i0 = shown.index(cur.items[0])
            lb.selection_set(i0)
            lb.see(i0)
        tk.Label(dlg, text="검색: '1-3' 또는 '안전관리 1-5'처럼 넣으면 좁혀집니다.", fg=ui_kit.SUB,
                 anchor="w").pack(fill="x", pady=(2, 0))

        def ok():
            sel = lb.curselection()
            if not chosen:
                messagebox.showwarning("공문 넣기", "넣을 공문 파일을 먼저 골라 주세요.", parent=dlg)
                return
            if not sel:
                messagebox.showwarning("공문 넣기", "넣을 평가항목을 골라 주세요.", parent=dlg)
                return
            it = shown[sel[0]]
            e = qc.entry(self.store, qc.key(it))
            for f in chosen:
                if f not in e["files"]:
                    e["files"].append(f)
            dlg.destroy()
            self._save()
            self._select(*next(x for x in self.flat if it in x[2].items))
            self.log(f"품질평가 체크하기: {qc.item_label(it)} ← 공문 {len(chosen)}개")
        bar = tk.Frame(dlg)
        bar.pack(fill="x", pady=(10, 0))
        ttk.Button(bar, text="닫기", command=dlg.destroy).pack(side="right")
        ttk.Button(bar, text="넣기", style="Accent.TButton", command=ok).pack(side="right", padx=6)
        lb.bind("<Double-Button-1>", lambda _e: ok())
        ent.focus_set()

    def _detach(self, it, f):
        e = qc.entry(self.store, qc.key(it))
        if f in e["files"]:
            e["files"].remove(f)
        self._save()

    def _save(self):
        try:
            qc.save_store(paths.data_dir(), self.store)
        except OSError as ex:
            messagebox.showerror("저장 실패", str(ex), parent=self)
        self._summary()
        self._draw_menu()
        if self.sel[2] is not None:
            self._show_items()
