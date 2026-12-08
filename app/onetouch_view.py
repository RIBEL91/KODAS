"""단지기본정보 [면적 자동으로 작성하기] 창(평형·세대수 칸 옆 단추).

① WISE 공급 > 임대조건관리에서 내려받은 엑셀 넣기(열려 있으면 그 화면, 아니면 파일 고르기)
   → 지금 적용 중인 임대조건의 평형(전용면적)·세대수를 단지기본정보에 채운다(rent_excel).
② 채운 내용 보여 주기
(2026-12-02: 직접 작성하는 항목 단계는 빼고 바로 엑셀 넣기 — 사용자 요청)
(2026-12-02: WISE 화면을 읽던 방식 대신 엑셀을 넣는 방식으로 바꿈 — 사용자 요청)
"""
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import complex_info
import rent_excel
import ui_kit

FONT = (ui_kit.FONT, 10)
FONT_B = (ui_kit.FONT, 10, "bold")
TITLE = (ui_kit.FONT, 14, "bold")


class OneTouchDialog(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.title("면적 자동으로 작성하기")
        self.transient(app.root)
        self.resizable(False, False)
        self.configure(padx=22, pady=18)
        self.body = ttk.Frame(self)
        self.body.pack(fill="both", expand=True)
        self.saved = {"단지명": app.info_entries["단지명"].get().strip()}   # 엑셀 단지와 맞는지 볼 때 쓴다
        self._page2()
        self.update_idletasks()
        x = app.root.winfo_rootx() + max(0, (app.root.winfo_width() - self.winfo_reqwidth()) // 2)
        y = app.root.winfo_rooty() + 60
        self.geometry(f"+{x}+{y}")
        self.grab_set()

    def _clear(self):
        for w in self.body.winfo_children():
            w.destroy()

    def _head(self, step, title, sub):
        ttk.Label(self.body, text=f"{step}  {title}", font=TITLE).pack(anchor="w")
        ttk.Label(self.body, text=sub, foreground="#666", wraplength=560, justify="left").pack(anchor="w",
                                                                                            pady=(2, 12))

    def _buttons(self, *specs):
        bar = ttk.Frame(self.body)
        bar.pack(fill="x", pady=(16, 0))
        for text, cmd, primary in reversed(specs):
            if primary:
                self.app._orange_button(bar, text, cmd).pack(side="right", padx=(8, 0))
            else:
                ttk.Button(bar, text=text, command=cmd).pack(side="right", padx=(8, 0))
        return bar

    # ---------------- ① 임대조건 엑셀 넣기 ----------------
    def _page2(self, error: str = ""):
        self._clear()
        self._head("①", "WISE 임대조건관리 엑셀을 넣어 주세요",
                   "WISE에서 임대조건 엑셀을 내려받아 넣으면 평형(전용면적)과 세대수를 단지기본정보에 채웁니다.")
        box = ttk.Frame(self.body)
        box.pack(fill="x")
        steps = ("엑셀 받는 곳",
                 "   WISE 건설임대 > 공급 > 공급임대조건 산정 > 임대조건관리(건설)",
                 f"   단지({self.saved['단지명'] or '우리 단지'}) 고르기 → [검색] → 임대조건 표의 [엑셀] 내려받기",
                 "",
                 "• 엑셀에 열어 두었으면 그 화면을 바로 읽고, 아니면 받은 파일을 고릅니다.",
                 "• 임대시작일이 여러 개면 지금 적용 중인(오늘 이전 가장 늦은) 임대조건을 씁니다.",
                 "• 평형 칸에는 전용면적(㎡)을 넣습니다. 예: 59.76")
        for t in steps:
            ttk.Label(box, text=t, font=FONT_B if t.startswith("   ") or t == "엑셀 받는 곳" else FONT).pack(anchor="w")
        self.msg = ttk.Label(self.body, foreground="#c62828", wraplength=560, justify="left", text=error)
        self.msg.pack(anchor="w", pady=(10, 0))
        self._buttons(("취소", self.destroy, False), ("📎 엑셀 넣기", self._pick, True))

    def _pick(self):
        rows, src = None, ""
        try:
            opened = rent_excel.open_workbooks()
        except Exception:
            opened = []
        if opened and messagebox.askyesno(
                "면적 자동으로 작성하기", f"지금 엑셀에 열려 있는 임대조건 엑셀\n  {os.path.basename(opened[0][0])}\n"
                "을(를) 쓸까요?\n\n[아니요]를 누르면 파일을 직접 고릅니다.", parent=self):
            src, rows = opened[0]
        if rows is None:
            path = filedialog.askopenfilename(
                title="WISE 임대조건관리 엑셀 고르기", parent=self,
                initialdir=os.path.join(os.path.expanduser("~"), "Downloads"),
                filetypes=[("엑셀", "*.xlsx *.xls *.xlsm"), ("모든 파일", "*.*")])
            if not path:
                return
            try:
                rows = rent_excel.load_rows(path)
            except Exception as ex:
                self.msg.config(text=f"⚠ 엑셀을 읽지 못했습니다: {ex}")
                return
            src = path
        try:
            res = rent_excel.parse(rows)
        except ValueError as ex:
            self.msg.config(text=f"⚠ {ex}")
            return
        name = self.saved["단지명"]
        file_name = res.complex_name.split("(")[0].strip()
        if file_name and name and file_name.replace(" ", "") not in name.replace(" ", "") \
                and name.replace(" ", "") not in file_name.replace(" ", ""):
            if not messagebox.askyesno("면적 자동으로 작성하기",
                                       f"엑셀의 단지는 '{res.complex_name}'인데 단지명은 '{name}'입니다.\n그래도 채울까요?",
                                       parent=self):
                return
        self.app.log(f"면적 자동 작성: {os.path.basename(src)} 읽음")
        self._fill(res)
        self._page3(res)

    # ---------------- 채우기 ----------------
    def _fill(self, res):
        a = self.app
        types = res.types[:complex_info.TYPE_LIMIT]
        while a.type_n < len(types) and a._add_type_row():     # 평형이 많으면 칸을 늘린다
            pass
        for i in range(1, a.type_n + 1):
            area, units = (types[i - 1][0], str(types[i - 1][1])) if i <= len(types) else ("", "")   # 전용면적
            for key, val in ((f"평형{i}", area), (f"평형{i}세대수", units)):
                e = a.complex_entries[key]
                e.delete(0, "end")
                e.insert(0, val)
        a._save_settings()
        a._refresh()
        a.log(f"✅ 면적 자동 작성: 평형 {len(types)}개, 총 {sum(t[1] for t in types):,}세대를 채우고 저장했습니다.")

    # ---------------- ② 결과 ----------------
    def _page3(self, res):
        self._clear()
        self._head("②", "면적을 채웠습니다",
                   f"임대조건(임대시작일 {res.start or '-'} 기준)의 평형(전용면적)·세대수를 단지기본정보에 채우고 "
                   "저장했습니다. 화면에서 한 번 확인해 주세요.")
        top = ttk.Frame(self.body)
        top.pack(fill="x")
        for label, val in (("단지", res.complex_name or "-"), ("임대조건유형", res.rent_type or "-")):
            r = ttk.Frame(top)
            r.pack(anchor="w")
            ttk.Label(r, text=f"{label}", width=12, foreground="#666").pack(side="left")
            ttk.Label(r, text=val, font=FONT_B).pack(side="left")
        tv = ttk.Treeview(self.body, columns=("no", "area", "units"), show="headings",
                          height=min(max(len(res.types), 1), 8))
        for c, t, w in (("no", "", 70), ("area", "평형(전용면적 ㎡)", 150), ("units", "세대수", 100)):
            tv.heading(c, text=t)
            tv.column(c, width=w, anchor="e" if c != "no" else "center")
        for i, (area, units, *_) in enumerate(res.types, 1):
            tv.insert("", "end", values=(f"평형{i}" if i <= complex_info.TYPE_LIMIT else "넘침", area, units))
        tv.pack(anchor="w", pady=(10, 4))
        total = sum(t[1] for t in res.types)
        ttk.Label(self.body, text=f"합계 {total:,}세대 (총세대수 칸이 비어 있으면 이 합계가 들어갑니다)",
                  foreground="#555").pack(anchor="w")
        if len(res.types) > complex_info.TYPE_LIMIT:
            ttk.Label(self.body, foreground="#c62828",
                      text=f"⚠ 평형이 {len(res.types)}개라 앞의 {complex_info.TYPE_LIMIT}개만 칸에 넣었습니다.").pack(
                anchor="w", pady=(4, 0))
        self._buttons(("닫기", self.destroy, True))


def open_dialog(app):
    if not getattr(app, "complex_entries", None):
        messagebox.showinfo("면적 자동으로 작성하기", "단지기본정보 화면을 먼저 열어 주세요.", parent=app.root)
        return
    OneTouchDialog(app)
