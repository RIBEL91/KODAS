"""바로가기 [권리의무승계 서류 만들기]: 권리의무승계 양식(엑셀)의 시트를 엑셀과 똑같이 보여 주고 바로 고친다.

탭 = 엑셀 시트: 입력시트 · 승인원(상속) · 승인원(결혼,이혼) · 협의분할 · 협의분할(행불 등) · 확약서(공탁) · 형별현황
- 입력시트의 노란 칸에 넣으면(두 번 누르기·바로 치기) 다른 시트가 수식으로 채워진다.
- 다른 시트의 글도 고칠 수 있다(그 칸은 수식 대신 글자가 되고 왼쪽 위에 주황 표시 — 오른쪽 단추로 되돌리기).
- [동·호 → WISE에서 불러오기]: WISE 고객상담관리에서 계약자를 찾아 화면을 읽고 입력시트에 넣는다(wise_customer).
- [열린 엑셀에서 불러오기] · [미리보기] · [🖨 인쇄](엑셀이 그대로 인쇄) · [엑셀로 저장]
보이지 않는 엑셀이 작업 사본을 열어 두고 계산·인쇄한다(succession_book). 작업 사본은 창을 닫으면 지운다.
개인정보(이름·주민번호·연락처)는 KODAS에 저장하지 않는다. 관리소 주소·형별현황·저장 폴더·프린터만 기억한다.
"""
from __future__ import annotations

import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import succession as sc
import succession_book as sb
import ui_kit
from sheet_canvas import SheetCanvas

F = ui_kit.FONT
CFG_KEY = "권리의무승계"

# 입력시트 칸 → 종류
INPUT_KIND = {c: k for _key, _l, c, k in sc.SINGLE}
HEIR_KIND = {col: k for _key, _l, col, k in sc.HEIR_COLS}
INPUT_CELLS = {sb.parse_addr(a) for s, a in sc._input_cells() if s == sc.INPUT}
SHEET_INPUTS = {   # 다른 시트의 노란 칸(종류)
    sc.MISSING: {sb.parse_addr(c): "text" for c in sc.MISSING_CELLS},
    sc.DEPOSIT: {sb.parse_addr(c): k for _key, _l, c, k in sc.DEPOSIT_CELLS},
    sc.AREA: {(r, c): ("area" if c == 1 else "num") for r in range(sc.AREA_FIRST, sc.AREA_LAST + 1)
              for c in range(1, 5)},
}
TAB_NAMES = {sc.INPUT: "입력시트 ✏", sc.AREA: "형별현황"}


class SuccessionDialog(tk.Toplevel):
    def __init__(self, master, cfg: dict, k: float = 1.0, on_save=None, log=None):
        super().__init__(master)
        self.cfg, self.k = cfg, k
        self.on_save = on_save or (lambda: None)
        self.log = log or (lambda _m: None)
        self.title("권리의무승계 서류 만들기")
        self.geometry(f"{int(1320 * k)}x{int(900 * k)}")
        self.configure(background=ui_kit.PAGE)
        self.views: dict[str, SheetCanvas] = {}
        self.stale: set = set(sb.SHEETS)       # 값을 다시 읽어야 할 시트
        self.marked: dict[str, set] = {s: set() for s in sb.SHEETS}
        self.areas_list: list[str] = []
        self.jobs = 0
        self.closing = False

        top = ttk.Frame(self, padding=(14, 10, 14, 4))
        top.pack(fill="x")
        ttk.Label(top, text="권리의무승계 서류", font=(F, 15, "bold")).pack(side="left")
        ttk.Label(top, text="동", foreground=ui_kit.SUB).pack(side="left", padx=(18, 4))
        self.dong = tk.StringVar()
        ttk.Entry(top, textvariable=self.dong, width=6).pack(side="left")
        ttk.Label(top, text="호", foreground=ui_kit.SUB).pack(side="left", padx=(8, 4))
        self.ho = tk.StringVar()
        ho = ttk.Entry(top, textvariable=self.ho, width=7)
        ho.pack(side="left")
        ho.bind("<Return>", lambda _e: self._wise())
        self.wise_btn = ttk.Button(top, text="🔍 WISE에서 계약자 불러오기", style="Accent.TButton", command=self._wise)
        self.wise_btn.pack(side="left", padx=(8, 0))
        ttk.Button(top, text="양식 폴더", command=self._open_template_dir).pack(side="right")
        ttk.Button(top, text="⬇ 열린 엑셀에서 불러오기", command=self._import_open).pack(side="right", padx=(0, 6))
        ttk.Button(top, text="세대 칸 비우기", command=self._clear_house).pack(side="right", padx=(0, 6))

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=14, pady=(4, 4))
        self.tabs: list[str] = []
        for s in sb.SHEETS:
            fr = ttk.Frame(self.nb)
            self.nb.add(fr, text=f"  {TAB_NAMES.get(s, s)}  ")
            self.tabs.append(s)
            v = SheetCanvas(fr, k, editable=lambda r, c, s=s: self._editable(s, r, c),
                            kind=lambda r, c, s=s: self._kind(s, r, c),
                            choices=lambda r, c, s=s: self._choices(s, r, c),
                            on_commit=lambda r, c, val, s=s: self._commit(s, r, c, val),
                            on_menu=lambda r, c, x, y, s=s: self._menu(s, r, c, x, y))
            v.pack(fill="both", expand=True)
            ttk.Label(fr, text="양식을 여는 중…", foreground=ui_kit.SUB).place(relx=0.5, rely=0.3, anchor="center")
            self.views[s] = v
        self.nb.bind("<<NotebookTabChanged>>", lambda _e: self._show_current())

        bot = ttk.Frame(self, padding=(14, 2, 14, 10))
        bot.pack(fill="x")
        self.save_btn = ttk.Button(bot, text="💾 엑셀로 저장", style="Accent.TButton", command=self._save)
        self.save_btn.pack(side="right")
        ttk.Button(bot, text="🖨 이 시트 인쇄", command=self._print).pack(side="right", padx=(0, 6))
        ttk.Button(bot, text="미리보기", command=self._preview).pack(side="right", padx=(0, 6))
        ttk.Button(bot, text="＋", width=3, command=lambda: self._zoom(1.1)).pack(side="right", padx=(0, 12))
        ttk.Button(bot, text="－", width=3, command=lambda: self._zoom(1 / 1.1)).pack(side="right")
        self.fold = tk.BooleanVar(value=True)
        self.fold_chk = ttk.Checkbutton(bot, text="빈 상속인 칸 숨기기", variable=self.fold, command=self._fold)
        self.status = ttk.Label(bot, foreground=ui_kit.SUB)
        self.status.pack(side="left", fill="x", expand=True)
        self._set_status("🔒 이름·주민번호·연락처는 KODAS에 저장하지 않습니다 · 노란 칸을 두 번 누르거나 바로 입력")
        self.protocol("WM_DELETE_WINDOW", self._close)

        sb.cleanup_old()
        try:
            self.book = sb.Book(sc.template_path())
        except Exception as e:
            messagebox.showerror("권리의무승계", str(e), parent=self)
            self.destroy()
            return
        saved = self._saved()
        self._run(lambda: self.book.fill_data(dict(saved.get("단지") or {"관리소명": str(cfg.get("단지명", "") or "")}),
                                              saved.get("형별") or []),
                  lambda _r: (setattr(self.book, "dirty", False), self._show_current()), "양식을 여는 중…")

    # ---------------- 칸 규칙 ----------------
    def _editable(self, s, r, c) -> bool:
        if s == sc.INPUT:
            return (r, c) in INPUT_CELLS
        if s == sc.AREA:
            return (r, c) in SHEET_INPUTS[sc.AREA]
        return True                                # 서식 시트는 모든 칸을 고칠 수 있다

    def _kind(self, s, r, c) -> str:
        if s == sc.INPUT:
            a = f"{sb.col_letters(c)}{r}"
            if a in INPUT_KIND:
                return INPUT_KIND[a]
            if sc.HEIR_FIRST <= r <= sc.HEIR_LAST:
                return HEIR_KIND.get(sb.col_letters(c), "text")
            return "text"
        return SHEET_INPUTS.get(s, {}).get((r, c), "text")

    def _choices(self, s, r, c):
        if s != sc.INPUT:
            return None
        k = self._kind(s, r, c)
        if k == "reason":
            return list(sc.REASONS)
        if k == "area":
            return self.areas_list
        return None

    # ---------------- 작업 ----------------
    def _set_status(self, text: str, error: bool = False):
        if self.winfo_exists():
            self.status.config(text=text, foreground=ui_kit.DANGER if error else ui_kit.SUB)

    def _run(self, job, done=None, busy: str = "", fail=None):
        """job()을 다른 스레드에서(엑셀 일은 Book이 줄 세운다) → done(결과)를 화면 스레드에서."""
        self.jobs += 1
        if busy:
            self._set_status(busy)
            self.config(cursor="watch")
        box = {}

        def work():
            try:
                box["r"] = job()
            except Exception as e:
                box["e"] = e

        th = threading.Thread(target=work, daemon=True)
        th.start()

        def poll():
            if th.is_alive():
                self.after(80, poll)
                return
            self.jobs -= 1
            if not self.winfo_exists():
                return
            if self.jobs == 0:
                self.config(cursor="")
            if busy and self.status.cget("text") == busy:
                self._set_status("✓ 노란 칸을 두 번 누르거나 바로 입력 · 다른 시트 글도 고칠 수 있습니다(오른쪽 단추: 되돌리기)")
            if "e" in box:
                msg = str(box["e"])
                self._set_status("⚠️ " + msg.splitlines()[0], error=True)
                if fail:
                    fail(box["e"])
                else:
                    messagebox.showerror("권리의무승계", msg, parent=self)
                return
            if done:
                done(box.get("r"))
        self.after(80, poll)

    def _current(self) -> str:
        try:
            return self.tabs[self.nb.index(self.nb.select())]
        except (tk.TclError, ValueError):
            return sc.INPUT

    def _show_current(self, force: bool = False):
        s = self._current()
        v = self.views[s]
        if s in sb.FOLD_SHEETS:
            self.fold_chk.pack(side="right", padx=(0, 12))
        else:
            self.fold_chk.pack_forget()
        if s not in self.stale and not force and v.lay is not None:
            return
        self.stale.discard(s)
        need_layout = v.lay is None

        fold = self.fold.get()

        def job():
            lay = self.book.layout(s)
            if s in sb.FOLD_SHEETS:                # 상속인 수에 맞춰 빈 칸을 숨기거나 모두 보인다
                self.book.fold(s, fold)
            texts = self.book.texts(s)
            areas = None
            if s == sc.INPUT:
                vals = self.book.read_values([(sc.AREA, f"A{r}") for r in range(sc.AREA_FIRST, sc.AREA_LAST + 1)])
                areas = [sc._num_text(x) for x in vals.values() if x not in (None, "")]
            return lay, texts, areas

        def done(res):
            lay, (shown, raw, heights), areas = res
            if areas is not None:
                self.areas_list = areas
            for w in v.master.place_slaves():
                w.destroy()
            if need_layout:
                v.set_layout(lay)
                v.grid_on = s == sc.INPUT or s == sc.AREA
                if s == sc.INPUT and v.sel is None:
                    v.sel = (2, 4)
            v.marked = self.marked[s]
            v.set_texts(shown, raw, heights)
            if need_layout:
                v.cv.focus_set()
        self._run(job, done, "시트를 그리는 중…" if need_layout else "")

    def _refresh_after_change(self, s: str):
        self.stale = set(sb.SHEETS)
        self._show_current()

    def _commit(self, s, r, c, value):
        kind = self._kind(s, r, c)
        a = f"{sb.col_letters(c)}{r}"
        if kind == "date" and value.strip():
            try:
                sc.parse_date(value)
            except ValueError:
                messagebox.showwarning("날짜", f"날짜를 알아볼 수 없습니다: {value}\n예: 2026-06-29", parent=self)
                return
        if kind == "reason" and value.strip() and value.strip() not in sc.REASONS:
            messagebox.showwarning("승계사유", "사망·혼인·이혼 중에서 고르세요.", parent=self)
            return
        lay = self.views[s].lay
        if lay is not None and (r, c) in lay.formulas and not self._editable_input(s, r, c):
            self.marked[s].add((r, c))
        self._run(lambda: self.book.put(s, a, value, kind), lambda _r: self._refresh_after_change(s))
        self._set_status(f"{s} {a} 칸을 고쳤습니다.")

    def _editable_input(self, s, r, c) -> bool:
        return (s == sc.INPUT and (r, c) in INPUT_CELLS) or (r, c) in SHEET_INPUTS.get(s, {})

    def _menu(self, s, r, c, x, y):
        m = tk.Menu(self, tearoff=0)
        v = self.views[s]
        if self._editable(s, r, c):
            m.add_command(label="고치기", command=lambda: v.edit((r, c)))
            if v.kind(r, c) != "mark":
                m.add_command(label="칸 비우기", command=lambda: self._commit(s, r, c, ""))
        if (r, c) in self.marked[s]:
            m.add_command(label="원래 수식으로 되돌리기", command=lambda: self._restore(s, r, c))
        if self.marked[s]:
            m.add_command(label="이 시트 고친 칸 모두 되돌리기", command=lambda: self._restore_all(s))
        if m.index("end") is not None:
            m.tk_popup(x, y)

    def _restore(self, s, r, c):
        self.marked[s].discard((r, c))
        self._run(lambda: self.book.restore(s, r, c), lambda _r: self._refresh_after_change(s))

    def _restore_all(self, s):
        cells = list(self.marked[s])
        self.marked[s].clear()

        def job():
            for r, c in cells:
                self.book.restore(s, r, c)
        self._run(job, lambda _r: self._refresh_after_change(s))

    def _zoom(self, f: float):
        v = self.views[self._current()]
        v.set_zoom(v.zoom * f)

    def _fold(self):
        self.stale.update(sb.FOLD_SHEETS)
        self._show_current()

    # ---------------- 값 넣기 ----------------
    def _saved(self) -> dict:
        s = self.cfg.get(CFG_KEY)
        return s if isinstance(s, dict) else {}

    def _keep(self, **kw):
        s = dict(self._saved())
        s.update(kw)
        self.cfg[CFG_KEY] = s
        try:
            self.on_save()
        except Exception:
            pass

    def _unit_and_areas(self) -> tuple[dict, list]:
        cells = [(sc.INPUT, c) for _k, _l, c, _t in sc.UNIT]
        cells += [(sc.AREA, f"{col}{r}") for r in range(sc.AREA_FIRST, sc.AREA_LAST + 1)
                  for _k, _l, col in sc.AREA_COLS]
        vals = self.book.read_values(cells)
        unit = {k: sc._num_text(vals[(sc.INPUT, c)]) for k, _l, c, _t in sc.UNIT}
        areas = []
        for r in range(sc.AREA_FIRST, sc.AREA_LAST + 1):
            areas.append({k: sc._num_text(vals[(sc.AREA, f"{col}{r}")]) for k, _l, col in sc.AREA_COLS})
        while areas and not any(areas[-1].values()):
            areas.pop()
        return unit, areas

    def _import_open(self):
        def job():
            name, data, areas = sc.read_open()
            self.book.fill_data(data, areas)
            return name

        def done(name):
            for s in self.marked:
                self.marked[s].clear()
            self._refresh_after_change(sc.INPUT)
            self._set_status(f"'{name}'의 입력값을 불러왔습니다.")
        self._run(job, done, "엑셀에 열린 권리의무승계 양식을 읽는 중…",
                  fail=lambda e: messagebox.showwarning("불러오기", str(e), parent=self))

    def _clear_house(self):
        if not messagebox.askyesno("비우기", "세대·양도자·양수자·상속인·행불·공탁 칸을 모두 비울까요?\n"
                                           "(관리소 주소와 형별현황은 그대로 둡니다)", parent=self):
            return

        def job():
            unit, areas = self._unit_and_areas()
            self.book.fill_data(dict(unit), areas)
        self._run(job, lambda _r: self._refresh_after_change(sc.INPUT), "비우는 중…")

    def _wise(self):
        dong, ho = self.dong.get().strip(), self.ho.get().strip()
        if not (dong and ho):
            messagebox.showinfo("WISE", "동과 호를 넣어 주세요.", parent=self)
            return
        try:
            import wise_customer
        except ImportError:
            messagebox.showinfo("WISE", "WISE 불러오기는 준비 중입니다.", parent=self)
            return
        if not messagebox.askokcancel(
                "WISE에서 불러오기",
                f"WISE 고객상담관리에서 {dong}동 {ho}호 계약자를 찾아 화면을 읽습니다.\n\n"
                "· WISE가 켜져 있어야 합니다(창을 자동으로 앞으로 가져옵니다)\n"
                "· 읽는 동안 마우스·키보드를 만지지 마세요(Esc를 누르면 멈춥니다)\n"
                "· 조회만 하고 저장·수정 단추는 누르지 않습니다", parent=self):
            return
        self.wise_btn.state(["disabled"])

        def job():
            info = wise_customer.lookup(dong, ho, log=lambda m: self.after(0, self._set_status, m),
                                        complex_code=str(self.cfg.get("wise_complex", "") or ""))
            if info.get("단지코드"):
                self.cfg["wise_complex"] = info["단지코드"]     # 다음에 단지 칸이 비어 있어도 쓰게(개인정보 아님)
            data = wise_customer.to_input(info, dong, ho)
            put = self.book.call(lambda wb: wise_customer.write_input(wb, data))
            self.book.dirty = True
            return data, put

        def done(res):
            self.wise_btn.state(["!disabled"])
            data, put = res
            self._keep()                                 # 단지코드(wise_complex) 저장
            self.lift()
            self.focus_force()
            self.nb.select(0)
            self._refresh_after_change(sc.INPUT)
            labels = {k: l for k, l, _c, _t in sc.SINGLE}
            got = ", ".join(labels.get(k, k) for k in put)
            miss = [labels[k] for k in ("양도자", "양도자주민", "보증금", "최초계약일", "최종계약일", "형별")
                    if k not in put]
            note = f" · 못 읽은 칸: {', '.join(miss)}" if miss else ""
            if "형별" not in put and data.get("_계약면적"):
                note += f" (형별현황에 계약면적 {data['_계약면적']}이 없습니다)"
            self._set_status(f"✅ WISE {dong}동 {ho}호: {got}{note} — 양수자·승계사유 등은 직접 넣어 주세요.")

        def fail(e):
            self.wise_btn.state(["!disabled"])
            self.lift()
            messagebox.showwarning("WISE에서 불러오기", str(e), parent=self)
        self._run(job, done, "WISE 고객상담관리에서 계약자를 찾는 중… (마우스를 만지지 마세요)", fail=fail)

    # ---------------- 저장·인쇄 ----------------
    def _save(self, then=None):
        def job():
            vals = self.book.read_values([(sc.INPUT, "D6"), (sc.INPUT, "D7"), (sc.INPUT, "D22")])
            return {"동": sc._num_text(vals[(sc.INPUT, "D6")]), "호": sc._num_text(vals[(sc.INPUT, "D7")]),
                    "양수자": sc._num_text(vals[(sc.INPUT, "D22")])}

        def ask(names):
            s = self._saved()
            folder = s.get("폴더") or os.path.join(os.path.expanduser("~"), "Desktop")
            out = filedialog.asksaveasfilename(parent=self, title="권리의무승계 서류 저장", defaultextension=".xlsm",
                                               initialdir=folder if os.path.isdir(folder) else None,
                                               initialfile=sc.default_name(names),
                                               filetypes=[("엑셀 매크로 통합문서", "*.xlsm")])
            if not out:
                return
            out = os.path.normpath(out)
            self._keep(폴더=os.path.dirname(out))

            def saved(_r):
                self.log(f"📄 권리의무승계 서류를 저장했습니다: {out}")
                self._set_status(f"✅ 저장했습니다: {out}")
                if then:
                    then()
                elif messagebox.askyesno("저장", f"저장했습니다.\n{out}\n\n엑셀로 열어 볼까요?", parent=self):
                    os.startfile(out)
            fold = self.fold.get()
            self._run(lambda: (self._refold(fold), self.book.save_as(out)), saved, "저장하는 중…")
        self._run(job, ask)

    def _print(self):
        s = self._current()
        try:
            import win32print
            printers = [p[2] for p in win32print.EnumPrinters(6)]
            default = win32print.GetDefaultPrinter()
        except Exception:
            printers, default = [], ""
        dlg = tk.Toplevel(self)
        dlg.title("인쇄")
        dlg.transient(self)
        dlg.configure(background=ui_kit.PAGE)
        fr = ttk.Frame(dlg, padding=16)
        fr.pack(fill="both")
        ttk.Label(fr, text=f"'{s}' 시트를 인쇄합니다", font=(F, 11, "bold")).grid(row=0, column=0, columnspan=2,
                                                                          sticky="w", pady=(0, 10))
        ttk.Label(fr, text="프린터").grid(row=1, column=0, sticky="e", padx=(0, 8))
        pv = tk.StringVar(value=self._saved().get("프린터") if self._saved().get("프린터") in printers else default)
        ttk.Combobox(fr, textvariable=pv, values=printers, width=36, state="readonly").grid(row=1, column=1, sticky="w")
        ttk.Label(fr, text="매수").grid(row=2, column=0, sticky="e", padx=(0, 8), pady=8)
        nv = tk.StringVar(value="1")
        ttk.Spinbox(fr, from_=1, to=20, textvariable=nv, width=5).grid(row=2, column=1, sticky="w", pady=8)

        def go():
            printer = pv.get()
            try:
                n = max(1, int(nv.get()))
            except ValueError:
                n = 1
            dlg.destroy()
            self._keep(프린터=printer)
            fold = self.fold.get()

            def job():
                self._refold(fold)
                self.book.print_sheet(s, printer, n)
            self._run(job,
                      lambda _r: self._set_status(f"🖨 '{s}' 시트를 {printer}(으)로 {n}장 보냈습니다."),
                      "인쇄를 보내는 중…")
        b = ttk.Frame(fr)
        b.grid(row=3, column=0, columnspan=2, sticky="e", pady=(8, 0))
        ttk.Button(b, text="취소", command=dlg.destroy).pack(side="right")
        ttk.Button(b, text="인쇄", style="Accent.TButton", command=go).pack(side="right", padx=(0, 6))
        dlg.grab_set()

    def _refold(self, fold: bool):
        """인쇄·저장 전에 협의분할 시트의 빈 상속인 칸을 지금 값에 맞춰 숨긴다(작업 스레드에서)."""
        for fs in sb.FOLD_SHEETS:
            self.book.fold(fs, fold)

    def _preview(self):
        s = self._current()
        fold = self.fold.get()

        def job():
            import pymupdf
            self._refold(fold)
            pdf = self.book.pdf(s)
            pages = []
            try:
                with pymupdf.open(pdf) as doc:
                    for p in doc:
                        pix = p.get_pixmap(dpi=int(90 * self.k))
                        pages.append(pix.tobytes("png"))
            finally:
                try:
                    os.remove(pdf)
                except OSError:
                    pass
            return pages

        def done(pages):
            PreviewWindow(self, s, pages, self.k, on_print=self._print)
        self._run(job, done, "미리보기를 만드는 중…")

    def _open_template_dir(self):
        try:
            os.startfile(os.path.dirname(sc.template_path()))
        except (OSError, sc.SuccessionError) as e:
            messagebox.showerror("양식 폴더", str(e), parent=self)

    def _close(self):
        if self.closing:
            return
        if self.jobs:
            messagebox.showinfo("잠시만요", "작업 중입니다. 끝난 뒤 닫아 주세요.", parent=self)
            return
        book = getattr(self, "book", None)
        if book is not None and book.dirty:
            a = messagebox.askyesnocancel("닫기", "고친 내용을 엑셀로 저장할까요?\n"
                                                "(저장하지 않으면 입력한 내용은 사라집니다)", parent=self)
            if a is None:
                return
            if a:
                self._save(then=self._close_now)
                return
        self._close_now()

    def _close_now(self):
        self.closing = True
        book = getattr(self, "book", None)
        if book is not None:
            try:
                unit, areas = self._unit_and_areas()
                self._keep(단지=unit, 형별=areas)
            except Exception:
                pass
            threading.Thread(target=book.close, daemon=True).start()
        self.destroy()


class PreviewWindow(tk.Toplevel):
    """엑셀이 만든 인쇄 모양(PDF) 그대로 보기."""

    def __init__(self, master, sheet: str, pages: list, k: float, on_print=None):
        super().__init__(master)
        from PIL import Image, ImageTk
        import io
        self.title(f"미리보기 — {sheet}")
        self.geometry(f"{int(900 * k)}x{int(950 * k)}")
        bar = ttk.Frame(self, padding=8)
        bar.pack(fill="x")
        ttk.Label(bar, text=f"{sheet} · {len(pages)}쪽 (인쇄 모양 그대로)", font=(F, 11, "bold")).pack(side="left")
        if on_print:
            ttk.Button(bar, text="🖨 인쇄", style="Accent.TButton",
                       command=lambda: (self.destroy(), on_print())).pack(side="right")
        cv = tk.Canvas(self, background="#9aa0a6", highlightthickness=0)
        sbar = ttk.Scrollbar(self, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=sbar.set)
        sbar.pack(side="right", fill="y")
        cv.pack(fill="both", expand=True)
        self.imgs = []
        y = 16
        for data in pages:
            im = ImageTk.PhotoImage(Image.open(io.BytesIO(data)))
            self.imgs.append(im)
            cv.create_image(int(450 * k), y, image=im, anchor="n")
            y += im.height() + 16
        cv.configure(scrollregion=(0, 0, int(900 * k), y))
        cv.bind("<Configure>", lambda e: cv.coords("all") if False else None)
        self.bind("<MouseWheel>", lambda e: cv.yview_scroll(int(-e.delta / 120) * 3, "units"))
