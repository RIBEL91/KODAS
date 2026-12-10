"""공문 작성기 — 서식을 고르고 이름·날짜만 넣으면 홈넷 표준기안문으로 작성한다.

① 계정·기본정보: VPN·홈넷 계정, 관리소 정보, 결재정보 기본값 (처음 한 번)
② 공문 작성: 서식 선택 → 받는 분 이름·날짜 입력 → [홈넷에 자동 작성]
상신(결재올림)은 사람이 직접 누른다.
"""
import csv
import copy
import datetime as dt
import os
import queue
import re
import sys
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, scrolledtext, simpledialog, ttk

import complex_info
import doc_template as dtpl
import explain_list
import explain_result
import renewal_done
import renewal_notice
import renewal_targets
import scan_lock
import scan_resident
import autostart
import pii_guard
import homnet
import homnet_draft
import paths
import proofread
import roster
import settings_store
import ui_kit

VERSION = "2.0.0"
FONT = (ui_kit.FONT, 10)
FONT_B = (ui_kit.FONT, 10, "bold")
# 수신자 엑셀 업로드 칸: 눈에 띄게 주황 테두리·연한 바탕
UPLOAD_BG, UPLOAD_LINE, UPLOAD_FG = "#fff4e0", "#f59e0b", "#b45309"
ACCENT = ui_kit.PRIMARY_D   # 새 디자인: 파랑 계열(진한 쪽)
# 달력(DateEntry) 색: 앱의 파랑 계열. 주말은 붉은 글씨, 다른 달 날짜는 옅게
CAL_STYLE = dict(
    locale="ko_KR", firstweekday="sunday", showweeknumbers=False, font=FONT,
    background=ui_kit.PRIMARY, foreground="#ffffff", bordercolor=ui_kit.BORDER,
    headersbackground=ui_kit.PRIMARY_SOFT, headersforeground=ui_kit.PRIMARY_D,
    normalbackground="#ffffff", normalforeground=ui_kit.TEXT,
    weekendbackground="#ffffff", weekendforeground=ui_kit.DANGER,
    othermonthbackground="#f6f8fc", othermonthforeground=ui_kit.MUTED,
    othermonthwebackground="#f6f8fc", othermonthweforeground="#e9a8a8",
    selectbackground=ui_kit.PRIMARY, selectforeground="#ffffff",
    disableddaybackground="#f6f8fc", disableddayforeground=ui_kit.MUTED,
)
ORANGE = ui_kit.PRIMARY     # 단추·제목 색(예전 이름 그대로)
BROWN, SUB = ui_kit.TEXT, ui_kit.SUB   # 본문 글자, 설명 글자
LINE = ui_kit.LINE          # 옅은 구분선
SELECT_BG = ui_kit.PRIMARY_SOFT       # 목록에서 고른 줄
LINK_KEYS = ("문서링크", "심사결과링크", "소명안내링크", "명의변경심사링크")   # 자동 작성 때 홈넷 [문서링크]로 채우는 칸
TEXT_OPTS = dict(bg="white", relief="flat", borderwidth=0, highlightthickness=1,
                 highlightbackground="#e0e0e0", highlightcolor=ACCENT, padx=6, pady=4)
INFO_FIELDS = [("단지명", "단지명", "▾ 단지 목록에서 고르기 · 이름 일부를 치면 찾아 줍니다"),
               ("담당자", "담당자 이름", "예: 홍길동"),
               ("전화번호", "담당자 전화번호", "예: 031-000-0000"),
               ("임대유형", "공급유형", "16·24번 계약특수조건과 {단지:공급유형}에 씁니다")]   # 저장 키는 예전 그대로
RENT_TYPES = dtpl.RENT_TYPES


def recolor_sv_ttk(root: tk.Tk, sv_dir: str, color: str) -> None:
    """sv_ttk 밝은 테마의 파란 강조(단추·체크칸·입력칸 밑줄) 그림을 디자인 색으로 바꿔 다시 입힌다.
    sv_ttk는 그림 한 장(spritesheet)을 잘라 쓰므로, 파란 점만 색상을 돌려 새 그림에서 다시 자른다."""
    import colorsys
    from PIL import Image
    sheet = Image.open(os.path.join(sv_dir, "theme", "spritesheet_light.png")).convert("RGBA")
    th, ts, tv = colorsys.rgb_to_hsv(*(int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)))
    px = sheet.load()
    for y in range(sheet.height):
        for x in range(sheet.width):
            r, g, b, a = px[x, y]
            if not a:
                continue
            h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
            if s > 0.25 and 0.52 < h < 0.70:            # 파란 강조색(#005fb8 둘레)
                nr, ng, nb = colorsys.hsv_to_rgb(th, min(1, s * ts), min(1, v * tv / 0.72))
                px[x, y] = (round(nr * 255), round(ng * 255), round(nb * 255), a)
    path = os.path.join(paths.user_dir(), "theme_sprites.png")
    sheet.save(path)
    root.tk.call("image", "create", "photo", "kodas_sheet", "-file", path)
    info = root.tk.splitlist(root.tk.eval("set ::spriteinfo"))
    imgs = dict(zip(*[iter(root.tk.splitlist(root.tk.eval("array get ttk::theme::sv_light::I")))] * 2))
    for i in range(0, len(info), 5):
        name, x, y, w, h = info[i], *map(int, info[i + 1:i + 5])
        if name in imgs:
            root.tk.call(imgs[name], "copy", "kodas_sheet", "-from", x, y, x + w, y + h)


def apply_theme(root: tk.Tk) -> ttk.Style:
    """윈도11 느낌의 Sun Valley 밝은 테마. 없으면 기본 테마로 그냥 진행."""
    try:
        import sv_ttk
        sv_ttk.set_theme("light", root)
        from tkinter import font as tkfont
        for name in tkfont.names(root):
            if name.startswith(("SunValley", "Tk")):
                tkfont.nametofont(name, root).configure(family=ui_kit.FONT)
        if ui_kit.DESIGN != ui_kit.DEFAULT_DESIGN:
            recolor_sv_ttk(root, os.path.dirname(sv_ttk.__file__), ui_kit.PRIMARY)
    except Exception:
        pass
    style = ttk.Style(root)
    bg = style.lookup("TFrame", "background") or "#fafafa"
    root.configure(bg=bg)
    root.option_add("*Toplevel.background", bg)
    return style


DEADLINE_WORKDAYS = 10     # 기한 날짜 칸의 처음 값: 오늘부터 근무일(토·일·공휴일 빼고) 10일 뒤


def default_date(label: str, today: dt.date) -> dt.date:
    import kr_holidays
    return kr_holidays.add_workdays(today, DEADLINE_WORKDAYS) if "기한" in label else today


def saved_month(months, file_name: str) -> dt.date | None:
    """서식별로 저장해 둔 달('YYYY-MM')을 그 달 1일로. 없거나 깨졌으면 None."""
    try:
        year, month = months[file_name].split("-")
        return dt.date(int(year), int(month), 1)
    except (KeyError, TypeError, AttributeError, ValueError):
        return None


def last_quarter(today: dt.date) -> tuple[int, int]:
    """지난 분기 (연도, 분기). 분기 보고는 분기가 끝난 뒤에 쓰므로 처음 고를 값으로 쓴다(1월이면 지난해 4분기)."""
    q = (today.month - 1) // 3
    return (today.year, q) if q else (today.year - 1, 4)


def month_end(d: dt.date) -> dt.date:
    nxt = (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    return nxt - dt.timedelta(days=1)


def auto_date_rule(label: str, fields: dict):
    """입력칸 없이 자동으로 정하는 날짜면 계산 함수(dates, today) → date, 아니면 None.
    - 만료일·계약체결기한: 같은 공문에 갱신월이 있으면 그 달의 말일
    - 대상세대 갱신월: 같은 공문에 검색월이 있으면 그 13개월 전 달(입주자 정기검색)
    - 재임대월: 같은 공문에 갱신월이 있으면 그 2개월 전 달(임대조건 신고: 재임대 9월·갱신 11월)
    - 안내문시행일: 작성일(오늘)"""
    if label in ("만료일", "계약체결기한") and "갱신월" in fields:
        return lambda dates, today: month_end(dates["갱신월"]) if dates.get("갱신월") else None
    if label == "명도기한" and "갱신월" in fields:      # 해지 통보: 자진 명도기한 = 계약만료일(갱신월 말일)
        return lambda dates, today: month_end(dates["갱신월"]) if dates.get("갱신월") else None
    if label == "재임대월" and "갱신월" in fields:
        return lambda dates, today: months_before(dates["갱신월"], 2) if dates.get("갱신월") else None
    # 갱신계약 체결절차 표(영구임대 사전서류 안내 2안): 대상자 확정 = 갱신월 3개월 전, 체결안내 = 2개월 전
    for name, n in (("대상자확정월", 3), ("체결안내월", 2)):
        if label == name and "갱신월" in fields:
            return lambda dates, today, n=n: months_before(dates["갱신월"], n) if dates.get("갱신월") else None
    if label == "대상세대 갱신월" and "검색월" in fields:
        return lambda dates, today: months_before(dates["검색월"], 13) if dates.get("검색월") else None
    if label == "안내문시행일":
        return lambda dates, today: today
    # 보증금 인상분 분할 납부: 2회차 = 계약 만료월 6개월 뒤 달 말일, 3회차 = 1년 뒤 달 말일
    for name, n in (("2회차납부일", 6), ("3회차납부일", 12)):
        if label == name and "계약 만료월" in fields:
            return lambda dates, today, n=n: (month_end(months_before(dates["계약 만료월"], -n))
                                              if dates.get("계약 만료월") else None)
    return None


KEY_DATES = ("갱신월", "제출기한")      # 꼭 넣어야 하는 날짜(빨간 *)
RECORD_FIELDS = ("차수", "자격검색요청일", "조사완료일", "명의변경신청일",
                 "수급자 조사완료일", "비수급자 조사완료일")       # 영구임대는 조사완료일이 둘   # 자격검증 기록에서 채우는 입력칸
RECORD_COUNTS = ("총계", "세대주", "배우자", "세대원")        # {기록:…}으로 넣는 요청건수
ROUND_DATES = ("검색결과통보일",)
OTHER_SHEET = "명의변경"                   # 자격검증 기록 탭(권리의무승계 서식의 차수·요청일)
ROUND_SHEETS = (OTHER_SHEET, "예비자정기")   # 달이 아니라 차수(또는 이름·최근 줄)로 찾는 탭
AUTO_DATE_NOTES = {"안내문시행일": "작성일", "대상세대 갱신월": "검색월 13개월 전",
                   "재임대월": "갱신월 2개월 전", "2회차납부일": "계약 만료월 6개월 뒤 말일",
                   "3회차납부일": "계약 만료월 1년 뒤 말일",
                   "대상자확정월": "갱신월 3개월 전", "체결안내월": "갱신월 2개월 전",
                   "명도기한": "계약만료일(갱신월 말일)"}   # 나머지는 갱신월 말일
DATE_MONTH_AUTO = ("대상세대 갱신월", "재임대월", "대상자확정월", "체결안내월")     # 달만 보이는 자동 날짜


def saved_geometry(geo: str, sw: int, sh: int) -> str:
    """지난번 창 크기·위치('가로x세로+x+y'). 지금 화면 안에 들어오지 않으면 ''(기본 크기로)."""
    m = re.fullmatch(r"(\d+)x(\d+)\+(-?\d+)\+(-?\d+)", geo or "")
    if not m:
        return ""
    w, h, x, y = map(int, m.groups())
    if w < 400 or h < 300 or w > sw or h > sh or x < -20 or y < -20 or x + w > sw + 20 or y + h > sh + 20:
        return ""
    return geo


def months_before(d: dt.date, n: int) -> dt.date:
    """n개월 전 달의 1일."""
    k = d.year * 12 + d.month - 1 - n
    return dt.date(k // 12, k % 12 + 1, 1)


def is_month_field(label: str, style: str) -> bool:
    """'갱신월'처럼 달만 고르는 칸(형식 월·월만·년월), 관리업무 서식의 달 형식('26년 11월 등)."""
    return (label.endswith("월") and style in ("월", "월만", "년월")) or style in dtpl.MONTH_STYLES


def date_entry(parent, width: int, pattern: str):
    """글씨가 움직이지 않는 날짜 칸(ui_kit.fixed_date_entry): 칸을 누르면 달력에서 고른다."""
    return ui_kit.fixed_date_entry(parent, pattern, CAL_STYLE, width=width)


class MonthEntry(ttk.Frame):
    """연·월만 고르는 칸. get_date()는 그 달 1일."""

    def __init__(self, parent, command=None):
        super().__init__(parent)
        today = dt.date.today()
        self.year = tk.StringVar(value=str(today.year))
        self.month = tk.StringVar(value=str(today.month))
        ys = ttk.Spinbox(self, from_=today.year - 5, to=today.year + 5, width=6,
                         textvariable=self.year, command=command, state="readonly")
        ys.pack(side="left")
        ttk.Label(self, text="년").pack(side="left", padx=(2, 6))
        ms = ttk.Combobox(self, values=[str(m) for m in range(1, 13)], width=4,
                          textvariable=self.month, state="readonly")
        ms.pack(side="left")
        ttk.Label(self, text="월").pack(side="left", padx=2)
        if command:
            ms.bind("<<ComboboxSelected>>", lambda _e: command())

    def get_date(self) -> dt.date:
        return dt.date(int(self.year.get()), int(self.month.get()), 1)

    def set_date(self, d: dt.date) -> None:
        self.year.set(str(d.year))
        self.month.set(str(d.month))


class ChoiceBox(ttk.Frame):
    """{선택:형별=36|46|51} 칸: 체크칸을 늘어놓고 고른 것을 '36, 51'처럼 돌려준다(입력칸처럼 get()을 쓴다)."""

    def __init__(self, parent, options: list[str], suffix: str = "", command=None, single: bool = False, on_setup=None):
        super().__init__(parent)
        self.vars = []
        self.single = single        # 하나만 고르는 칸(예: 분기)
        self.command = command
        self.suffix, self.on_setup = suffix, on_setup      # on_setup: 고를 것이 없을 때 [평형 설정하기]
        self.set_options(options)

    def set_options(self, options: list[str]) -> None:
        """고를 것을 바꾼다(단지기본정보의 평형을 저장했을 때). 그대로 남은 것의 체크는 지킨다."""
        picked = self.get()
        for w in self.winfo_children():
            w.destroy()
        self.vars = []
        if not options:
            ttk.Label(self, text="고를 것이 없습니다 — [단지기본정보]에 평형을 적으면 여기에 나옵니다",
                      foreground="#b45309").pack(side="left")
            if self.on_setup:
                ttk.Button(self, text="평형 설정하기", command=self.on_setup).pack(side="left", padx=8)
        for opt in options:
            v = tk.BooleanVar(value=opt in picked.split(dtpl.CHOICE_SEP))
            ttk.Checkbutton(self, text=dtpl.choice_label(opt, self.suffix), variable=v,
                            command=lambda v=v: self._picked(v)).pack(side="left", padx=(0, 10))
            self.vars.append((opt, v))

    def _picked(self, var) -> None:
        if self.single and var.get():
            for _o, v in self.vars:
                if v is not var:
                    v.set(False)
        if self.command:
            self.command()

    def get(self) -> str:
        return dtpl.CHOICE_SEP.join(o for o, v in self.vars if v.get())

    def set(self, value: str) -> None:
        picked = {x.strip() for x in str(value or "").split(",")}
        for o, v in self.vars:
            v.set(o in picked)


MAX_COLLECT = 5000      # 대장 문서 받기: 한 번에 살펴볼 최대 문서 수


class CollectDialog(tk.Toplevel):
    """대장 문서 받기 설정: 검색어 · 개수 · 받을 것(서식·PDF·첨부) · 꼭 가릴 이름·동호수·연락처."""

    AREAS = ("자동(편철)", "임대", "시설", "주거복지", "주택관리")
    THIS_YEAR = "올해"

    @classmethod
    def parse_year(cls, text: str) -> int | None:
        """'2025년' → 2025, '올해' → None(홈넷 기본 = 올해, 미리 열어 둔 문서 창도 그대로 쓴다)."""
        m = re.fullmatch(r"\s*(\d{4})\s*년?\s*", text or "")
        return int(m.group(1)) if m else None

    def __init__(self, master, area: str = "자동(편철)"):
        super().__init__(master)
        self.title("홈넷 대장 문서 받기")
        self.resizable(False, False)
        self.transient(master)
        self.result = None
        f = ttk.Frame(self, padding=14)
        f.pack(fill="both", expand=True)
        ttk.Label(f, justify="left", text=(
            "홈넷 전자결재 → 대장관리 → 기록물등록대장의 문서를 자동으로 열어 [다음]으로 넘기며 받습니다.\n"
            "본문 없이 편철·등록구분만 보이는 '조회' 화면은 건너뛰고, 보안(암호) 문서는 홈넷 비밀번호로 열어 봅니다.\n"
            "대장 문서 창을 미리 열어 두었다면 그 문서부터 받습니다.")).grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(f, text="제목 검색어(선택)").grid(row=1, column=0, sticky="e", padx=6, pady=(10, 3))
        self.keyword = ttk.Entry(f, width=34)
        self.keyword.grid(row=1, column=1, sticky="w", pady=(10, 3))
        ttk.Label(f, text="살펴볼 문서 수").grid(row=2, column=0, sticky="e", padx=6, pady=3)
        cf = ttk.Frame(f)
        cf.grid(row=2, column=1, sticky="w")
        self.count = ttk.Spinbox(cf, from_=1, to=MAX_COLLECT, width=8)
        self.count.set("30")
        self.count.pack(side="left")
        ttk.Label(cf, text="연도").pack(side="left", padx=(16, 6))
        this_year = dt.date.today().year
        self.year = ttk.Combobox(cf, width=10, state="readonly",
                                 values=[self.THIS_YEAR] + [f"{y}년" for y in range(this_year - 1, 2005, -1)])
        self.year.set(self.THIS_YEAR)
        self.year.pack(side="left")
        ttk.Label(cf, text="(그 해 기록물등록대장에서 받습니다)", foreground="#777").pack(side="left", padx=6)
        ttk.Label(f, text="편철(선택)").grid(row=3, column=0, sticky="e", padx=6, pady=3)
        bf = ttk.Frame(f)
        bf.grid(row=3, column=1, sticky="w")
        self.binders = ttk.Entry(bf, width=34)
        self.binders.pack(side="left")
        ttk.Label(bf, text="예: 교육훈련, 시설관리  (비우면 모든 편철)", foreground="#777").pack(side="left", padx=6)
        self.dedupe = tk.BooleanVar(value=True)
        ttk.Checkbutton(f, text="비슷한 제목은 하나만 (예: '…급여 지급(2025.12월분)'·'(11월분)'처럼 날짜·월만 다른 문서)",
                        variable=self.dedupe).grid(row=9, column=0, columnspan=2, sticky="w", pady=(6, 0))
        self.internal = tk.BooleanVar(value=False)
        ttk.Checkbutton(f, text="내부결재 문서만 (켜면 수신자가 있는 문서·접수 문서도 건너뜀)",
                        variable=self.internal).grid(row=4, column=0, columnspan=2, sticky="w", pady=3)

        what = ttk.LabelFrame(f, text="받을 것", padding=(10, 4))
        what.grid(row=5, column=0, columnspan=2, sticky="we", pady=(8, 4))
        self.pdf = tk.BooleanVar(value=True)
        ttk.Checkbutton(what, text="문서를 PDF 파일로 받기 — 이름·동호수·연락처는 000으로 가림",
                        variable=self.pdf).grid(row=0, column=0, columnspan=3, sticky="w", pady=2)
        self.attach = tk.BooleanVar(value=True)
        ttk.Checkbutton(what, text="첨부파일도 받기 — PDF 첨부도 이름·동호수·연락처를 000으로 가림",
                        variable=self.attach).grid(row=1, column=0, columnspan=3, sticky="w", pady=2)
        self.register = tk.BooleanVar(value=True)
        ttk.Checkbutton(what, text="서식으로 넣기 — 이름·동호수·연락처는 공문 쓸 때 넣는 칸이 됨",
                        variable=self.register).grid(row=2, column=0, sticky="w", pady=2)
        ttk.Label(what, text="분야").grid(row=2, column=1, sticky="e", padx=(10, 4))
        self.area = ttk.Combobox(what, values=self.AREAS, width=9, state="readonly")
        self.area.configure(width=11)
        self.area.set("자동(편철)")      # 기본: 문서마다 편철로 분야를 정하고 편철 묶음에 넣는다
        self.area.grid(row=2, column=2, sticky="w")
        ttk.Label(what, foreground="#777", text=(
            "자동(편철): 문서정보의 편철(예: 교육훈련관계철)로 분야를 정해 '편철 · 교육훈련관계철' 묶음에 넣고,\n"
            "받은 폴더에 편철별 폴더·편철별_목록.csv를 만듭니다.")).grid(row=3, column=0, columnspan=3, sticky="w")

        hide = ttk.LabelFrame(f, text="꼭 가릴 글자 (선택 — 자동으로 못 찾는 것, 쉼표로 여러 개)", padding=(10, 4))
        hide.grid(row=6, column=0, columnspan=2, sticky="we", pady=4)
        self.hide = {}
        for i, (key, hint) in enumerate((("이름", "예: 홍길동, 김영희"), ("동호수", "예: 105동 814호"),
                                         ("연락처", "예: 010-1234-5678"))):
            ttk.Label(hide, text=key).grid(row=i, column=0, sticky="e", padx=(0, 6), pady=2)
            e = ttk.Entry(hide, width=30)
            e.grid(row=i, column=1, sticky="w", pady=2)
            ttk.Label(hide, text=hint, foreground="#777").grid(row=i, column=2, sticky="w", padx=6)
            self.hide[key] = e
        ttk.Label(f, foreground="#777", justify="left", text=(
            "관리소 대표번호(기본정보의 전화번호)는 가리지 않습니다. 스캔(그림)만 있는 PDF는 글자를 찾을 수 없어\n"
            "가리지 못하니 완료 창의 목록을 보고 직접 확인해 주세요.")).grid(row=7, column=0, columnspan=2, sticky="w")
        b = ttk.Frame(f)
        b.grid(row=10, column=0, columnspan=2, sticky="e", pady=(10, 0))
        ttk.Button(b, text="취소", command=self.destroy).pack(side="right")
        ttk.Button(b, text="받기 시작", style="Accent.TButton", command=self._ok).pack(side="right", padx=6)
        ttk.Button(b, text="📚 고른 연도 전체 받기", command=self._ok_all).pack(side="right", padx=6)
        self.keyword.focus_set()
        self.bind("<Return>", lambda _e: self._ok())
        self.bind("<Escape>", lambda _e: self.destroy())
        self.grab_set()

    @staticmethod
    def split_words(text: str) -> list:
        """'홍길동, 김영희 / 105동 814호' → ['홍길동', '김영희', '105동 814호']"""
        return [w.strip() for w in re.split(r"[,，/;\n]+", text or "") if w.strip()]

    def _ok_all(self):
        """고른 연도(올해면 올해) 대장의 문서를 처음부터 끝까지(최대 MAX_COLLECT개) 받는다."""
        year = self.parse_year(self.year.get()) or dt.date.today().year
        if not messagebox.askyesno(
                "연도 전체 받기",
                f"{year}년 기록물등록대장의 문서를 처음부터 끝까지 모두 받습니다(최대 {MAX_COLLECT:,}개).\n\n"
                "문서 하나에 5초쯤 걸려 1,000개면 1시간 30분쯤 걸립니다.\n"
                "도중에 [■ 그만 받기]를 누르면 그때까지 받은 문서만 정리합니다.\n\n"
                "제목 검색어·편철·체크한 조건은 그대로 적용됩니다. 시작할까요?", parent=self):
            return
        self._ok(count=MAX_COLLECT, year=year)

    def _ok(self, count: int | None = None, year: int | None = None):
        try:
            n = count or max(1, min(MAX_COLLECT, int(self.count.get())))
        except ValueError:
            messagebox.showwarning("문서 수", "살펴볼 문서 수를 숫자로 넣어 주세요.", parent=self)
            return
        if not (self.pdf.get() or self.attach.get() or self.register.get()):
            messagebox.showwarning("받을 것", "PDF·첨부파일·서식 중 하나는 골라 주세요.", parent=self)
            return
        extra = [w for e in self.hide.values() for w in self.split_words(e.get())]
        self.result = {"keyword": self.keyword.get().strip(), "count": n, "area": self.area.get(),
                       "only_internal": self.internal.get(), "register": self.register.get(),
                       "pdf": self.pdf.get(), "attachments": self.attach.get(), "extra": extra,
                       "binders": self.split_words(self.binders.get()),
                       "year": year or self.parse_year(self.year.get()), "dedupe": self.dedupe.get()}
        self.destroy()


def attach_fix(ex) -> str:
    """붙임 엑셀(암호 사본)을 못 만든 까닭을 쉬운 말로."""
    s = f"{type(ex).__name__} {ex}"
    if "Invalid class string" in s or "-2147221005" in s or "클래스 문자열" in s:
        return "이 PC에 마이크로소프트 엑셀이 없거나 등록되지 않아 암호 파일을 만들 수 없습니다(한셀만 있는 PC 등)."
    if "찾지 못했습니다" in s or "FileNotFound" in s or "No such file" in s:
        return "갱신대상 엑셀을 찾지 못했습니다(엑셀을 닫았거나 파일을 옮겼습니다). 다시 넣어 주세요."
    if "Permission" in s or "-2147352567" in s or "being used" in s:
        return "엑셀 파일이 다른 곳에서 열려 있거나 잠겨 있어 저장하지 못했습니다. 엑셀의 '편집 사용'을 누르거나 창을 닫고 다시 넣어 주세요."
    return f"{type(ex).__name__}: {ex}"


def draft_fix(ex) -> str:
    """공문 작성 실패 → 해결 방법 안내."""
    s = str(ex)
    rules = (
        (("아이디와 패스워드", "비밀번호가 맞지", "아이디와 비밀번호를 입력"),
         "홈넷 아이디·비밀번호를 확인해 주세요. [단지기본정보]에서 다시 넣고 [저장]합니다(한/영 키 확인)."),
        (("VPN", "사내망"), "사내망(VPN)에 연결한 뒤 다시 [홈넷에 자동 작성]을 눌러 주세요."),
        (("구성 요소",), "KODAS 파일이 손상되었습니다. 최신 KODAS.exe를 다시 받아 실행해 주세요."),
        (("브라우저를 열지", "chrome", "Chrome", "session not created", "DevToolsActivePort"),
         "크롬 브라우저를 열지 못했습니다. 크롬을 최신으로 업데이트하고, 열린 크롬 창을 모두 닫은 뒤 다시 해 주세요."),
        (("기안 창이 닫혔", "no such window", "target window already closed", "invalid session id"),
         "작성 중에 홈넷 기안 창(브라우저)이 닫혔습니다. 브라우저를 닫지 말고 다시 작성해 주세요."),
        (("시간 초과", "대기 시간", "Timeout", "timeout"),
         "홈넷 화면이 늦게 떠서 기다리다 멈췄습니다. 홈넷이 잘 열리는지 확인한 뒤 다시 해 주세요."),
        (("찾지 못했습니다",), "홈넷 화면 모양이 바뀌었거나 다른 창이 가리고 있습니다. 홈넷 창의 팝업을 닫고 다시 해 주세요."),
    )
    for keys, fix in rules:
        if any(k in s for k in keys):
            return fix
    return ("다시 한 번 해 보시고, 같은 오류가 나면 [브라우저로 미리보기]에서 본문을 복사해 직접 붙여 넣어 주세요.\n"
            "이 창의 내용을 담당자에게 알려 주시면 원인을 고칠 수 있습니다.")


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        try:                                            # 파일 끌어다 놓기 → 가까운 '…넣기' 버튼 (2026-12-10)
            import file_drop
            file_drop.install(root)
        except Exception as ex:
            print("파일 끌어다 놓기를 켜지 못함:", ex)
        self.q: queue.Queue = queue.Queue()
        self.busy = False
        self.driver = None
        self.cfg = settings_store.load()
        import verify_log as _vl
        _vl.KIND = _vl.kind_of_cfg(self.cfg)           # 자격검증 기록의 기본 임대유형(환경 설정)
        dtpl.set_complex(complex_info.resolve(self.cfg.get("complex_info", {})))   # 서식의 {단지:…} 칸
        self.templates: list[dtpl.Template] = []
        self.current: dtpl.Template | None = None
        self.date_widgets: dict[str, object] = {}
        self.edit_mode = False
        self.roster_path = self.cfg.get("roster_path", "")
        self.upload_path = ""      # 홈넷 수신자 [업로드]에 올릴 엑셀 (저장하지 않음 — 잘못 보내지 않도록)
        self.upload_count: int | None = None   # 그 엑셀의 수신자 수 → 서식의 {세대수}
        self.first_docs: dict[str, dtpl.Template] = {}   # 서식\1안 폴더의 내부결재 서식 (이름 → 서식)
        self.with_first: dict[str, bool] = {}            # 서식별 '1안 함께 작성' 선택 (이번 실행 동안)
        self.option_docs: dict[str, dtpl.Template] = {}  # 서식\선택안 폴더 (이름 → 서식)
        self.option_pick: dict[str, list] = {}           # 서식별로 체크한 선택안 (이번 실행 동안)
        self.option_uploads: dict[str, str] = {}         # 선택안별 수신자 엑셀 (저장하지 않음)
        self.option_counts: dict[str, int | None] = {}
        self.explain_src = ""                             # 마지막으로 나눈 소명대상 엑셀 (저장하지 않음)
        self.explain_people: list | None = None           # 그 엑셀의 세대들 (내부결재 표 세대수)
        self.explain_fill: dict[str, tuple] = {}          # 안내문 → (세대들, 단지약칭) — 메모리에만 둔다
        self.renewal_src = ""                             # 마지막으로 읽은 갱신계약 완료처리 엑셀 (저장하지 않음)
        self.renewal_attach = ""                          # 갱신대상 엑셀로 만든 암호 붙임 파일(임시 폴더, 올린 뒤 지움)
        self.result_counts: dict | None = None            # 소명결과 엑셀에서 센 수(14번 공문 표, 저장 안 함)
        self.result_hs: list | None = None                # 소명결과 엑셀의 세대들(메모리만, 동호·금액 — 이름 없음)
        self.result_src = ""                              # 소명결과 원본 엑셀(고른 세대가 바뀌면 붙임을 다시 만든다)
        self.result_dirty = False                         # 부적격자 선택이 바뀌어 붙임 비고를 다시 써야 함
        self.evict_names: list[str] = []                  # 세대마다 만든 해지·자진명도 안내문(선택안 사본) 이름
        self.inherit_names: list[str] = []                # 소명결과 [상속주택 처분유예 안내]로 만든 안(동호마다)
        self.inherit_open = ""                            # 동호수 칸을 연 단추: '상속' · '부적격' · ''(닫힘)
        self.option_vars: dict[str, tk.BooleanVar] = {}
        self.none_checked: dict[str, bool] = {}          # 서식별 '없음표시'(예: 소명대상 없음) 체크 (이번 실행 동안)
        self.area = "임대"                              # 시작 화면에서 고른 분야
        self.screen: str | None = None                  # 지금 보이는 화면(home·picker·write·complex·settings·history)
        self.back_stack: list[str] = []                 # 지나온 화면 → [뒤로가기]는 직전 화면으로
        self.going_back = False

        root.title(f"KODAS — 공문 자동작성 시스템 v{VERSION}")
        try:
            root.iconbitmap(default=os.path.join(paths.bundle_dir(), "assets", "app.ico"))
        except tk.TclError:
            pass
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        self.k = k = max(1.0, root.winfo_fpixels("1i") / 96)
        # 창 모드: 화면을 꽉 채우지 않고 화면의 80% 안쪽 크기로 가운데에 띄운다(크기 조절·최대화 가능)
        w, h = min(int(1400 * k), int(sw * 0.85)), min(int(860 * k), int(sh * 0.85))   # 왼쪽 메뉴만큼 넓게
        root.minsize(min(int(1080 * k), w), min(int(620 * k), h))
        root.geometry(saved_geometry(self.cfg.get("window", ""), sw, sh)
                      or f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 3)}")
        root.state("normal")
        root.bind("<F11>", lambda _e: self._toggle_maximize())
        style = apply_theme(root)
        for name in ("TLabel", "TButton", "TRadiobutton", "TCheckbutton", "TEntry", "TCombobox"):
            style.configure(name, font=FONT)
        root.option_add("*TEntry.font", FONT)
        root.option_add("*TCombobox.font", FONT)
        style.configure("TLabelframe.Label", font=FONT_B, foreground=BROWN)
        style.configure("TNotebook.Tab", font=FONT_B, padding=(16, 6))
        # 탭 머리는 감춘다: 기본정보 화면 → 공문 작성 화면만 보이고, 계정·결재정보는 [파일] 메뉴에서 연다
        style.layout("Plain.TNotebook.Tab", [])
        style.configure("Treeview", font=FONT, rowheight=int(26 * k), foreground=BROWN)
        style.map("Treeview", background=[("selected", SELECT_BG)], foreground=[("selected", BROWN)])
        style.configure("Accent.TButton", font=FONT_B, padding=(14, 6))
        style.configure("Big.Accent.TButton", font=(ui_kit.FONT, 11, "bold"), padding=(18, 8))
        style.configure("Warn.TLabel", foreground="#b45309")

        self.first_start = False        # 처음 켜서 단지기본정보를 아직 저장하지 않음
        self._build_menu()
        # 새 디자인: 왼쪽 메뉴 + 오른쪽 본문(처음 화면·서식 고르기·기본정보·작성 이력은 본문을 덮는다)
        import landing
        self.sidebar = landing.Sidebar(root, {"home": self._go_home, "write": self._show_write,
                                              "picker": self._show_picker, "history": self._show_history,
                                              "complex": self._show_complex, "settings": self._show_settings,
                                              "mydocs": self._show_mydocs, "quality": self._quality_menu_locked},
                                       self.k, VERSION, profile=self._profile, on_profile=self._show_complex)
        self.sidebar.pack(side="left", fill="y")
        self.main = tk.Frame(root, bg=style.lookup("TFrame", "background") or "#fafafa")
        self.main.pack(side="left", fill="both", expand=True)
        self._build_header()
        self._build_log()
        style.configure("Plain.TNotebook", borderwidth=0)
        self.nb = ttk.Notebook(self.main, style="Plain.TNotebook")
        self.nb.pack(fill="both", expand=True, padx=12, pady=(10, 4))
        self._build_tab_account()
        self._build_tab_write()
        self._build_tab_design()        # 환경 설정: 디자인(색·글씨체) 고르기
        root.protocol("WM_DELETE_WINDOW", self._on_close)
        root.after(100, self._drain)
        self.scan_watcher = None
        self._start_scan_lock()                 # 스캔파일 관리(상주 모드)가 설치돼 있으면 켜 둔다
        root.after(1000, self._check_scan_flag)  # 아이콘 [설정 열기] → 스캔파일 관리하기 창
        try:                                    # 개인정보 원칙: 지난번에 남은 명단·진단 파일을 지운다
            for p in pii_guard.purge(paths.data_dir()):
                self._log_file(f"개인정보 정리: {p}")
        except Exception:
            pass
        self._load_templates()
        # 처음 쓰는 사람은 계정·기본정보부터, 이미 입력했으면 바로 공문 작성으로
        if self.cfg.get("담당자") and self.cfg.get("단지명"):
            self.nb.select(1)
        # 시작 화면(대시보드)을 맨 위에 덮는다
        logo = os.path.join(paths.bundle_dir(), "assets", "logo.png")
        shortcuts = (("서식 폴더 열기", "folder", "amber", lambda: os.startfile(paths.template_dir())),
                     ("나의 공문 업로드", "upload", "green", self._import_pdf),
                     ("사용 방법", "help", "violet", self._show_help),
                     ("유용한 기능", "more", "teal", self._extras_menu),
                     ("임대 담당자 업무기록", "list", "pink", self._work_records))
        self.landing = landing.Landing(self.main, self._enter_area, logo, VERSION, self._area_counts(),
                                       on_pick=self._pick_from_home,
                                       items=lambda: list(enumerate(self.templates)),
                                       on_new=self._show_picker, shortcuts=shortcuts,
                                       history=self._history_rows, on_history=self._show_history,
                                       user=lambda: self._profile()[2],
                                       on_more=lambda q: self._show_picker(query=q),
                                       todo=self._month_due, on_todo=self._open_due,
                                       on_todo_all=lambda: self._show_mydocs(tab=0),
                                       on_todo_hide=self._hide_due,
                                       on_check=self._quality_check,
                                       on_suggest=self._suggest)
        # 새 공문 작성(서식 고르기) 화면: 분야 탭 + 모든 분야에서 비슷한 공문 찾기
        self.picker = landing.Picker(self.main, self._pick_template, self._go_home, logo,
                                     all_items=lambda: list(enumerate(self.templates)), on_area=self._set_area)
        self.info_screen = landing.InfoScreen(self.main, self._info_done, self._show_picker, logo)   # 기본정보 화면
        self.history_screen = landing.HistoryScreen(self.main, self._go_home,
                                                    lambda: os.startfile(paths.sub_dir("logs")))
        self._go_home()
        import tutorial
        if not tutorial.seen():                 # 처음 켠 사람: 단지기본정보를 넣고 [저장]하면 홈으로(사용자 요청 2026-12-04)
            if self.cfg.get("담당자") and self.cfg.get("단지명"):
                tutorial.mark_seen()            # 이미 넣은 사람(예전 자료를 가져온 경우)
            else:
                self._first_start()
        if getattr(sys, "frozen", False):     # 한 달마다 내 데이터 자동 백업(KODAS 데이터 밖 'KODAS 자동백업')
            root.after(8000, self._auto_backup)

    def _set_rent_kind(self):
        """[환경 설정 → 임대유형]: 바로 저장하고 자격검증 기록·공문 작성에 적용한다."""
        import verify_log as vl
        kind = self.rent_kind_var.get()
        self.cfg["rent_kind"] = kind
        vl.KIND = kind
        self.verify_cache = None
        self._save_settings()
        win = getattr(self, "_verify_win", None)
        if win is not None and win.winfo_exists():
            win._switch_kind(kind)
        self.log(f"✅ 임대유형을 {kind}(으)로 정했습니다 — 자격검증 기록·갱신계약 공문에 적용됩니다.")

    def _toggle_autostart(self):
        """[환경 설정 → 컴퓨터를 켜면 KODAS 자동으로 켜기] 체크를 바꾸면 바로 시작프로그램 바로가기를 만들거나 지운다."""
        on = self.autostart_var.get()
        try:
            autostart.set_enabled(on)
        except Exception as e:
            self.autostart_var.set(autostart.enabled())
            messagebox.showerror("자동 켜기", f"바꾸지 못했습니다.\n{e}", parent=self.root)
            return
        self.log("✅ 컴퓨터를 켜면 KODAS가 자동으로 켜집니다." if on else "⏹ 컴퓨터를 켜도 KODAS가 자동으로 켜지지 않습니다.")

    def _open_auto_backup(self):
        """[환경 설정 → 자동 백업 폴더 열기]"""
        import data_backup
        try:
            os.startfile(data_backup.auto_dir())
        except OSError as e:
            messagebox.showerror("자동 백업", str(e), parent=self.root)

    def _auto_backup(self):
        """마지막 자동 백업이 한 달 지났으면 뒤에서 내 데이터를 zip으로 남긴다(초기화돼도 남는 자리)."""
        import data_backup

        def work():
            try:
                made = data_backup.auto_backup()
            except Exception as e:
                self.log(f"⚠️ 자동 백업을 하지 못했습니다: {e}")
                return
            if made:
                self.log(f"💾 한 달 자동 백업을 저장했습니다: {made}")
        threading.Thread(target=work, daemon=True).start()

    # ================= 처음 시작 =================
    def _first_start(self):
        """처음 켰을 때: 단지기본정보 화면을 열고 그 입력만 튜토리얼로 안내한다(계정 → 단지 → 저장).
        [저장] → 홈 + 사용 방법 안내 한 번으로 끝. 건너뛰기·Esc = 저장하지 않고 홈으로.
        세 단계 모두 입력하는 단계라 KODAS 창을 막지 않는다(다른 PC에서 막힌 채 멈추던 일이 없게)."""
        self.first_start = True
        self._show_complex()
        self.root.after(600, lambda: self.first_start and self.screen == "complex" and self._complex_title())
        self.root.after(1200, lambda: self.first_start and self._tutorial(welcome=True))

    def _first_saved(self):
        import tutorial
        self.first_start = False
        tutorial.mark_seen()
        if getattr(self, "tutorial_on", None):
            self.tutorial_on.close()           # 닫으면서 홈으로 간다
        else:
            self._go_home()
        self.root.update_idletasks()
        messagebox.showinfo("KODAS", "저장했습니다.\n\n추가 기능 설명이 필요하시면 [사용 방법]을 확인하시기 바랍니다.",
                            parent=self.root)

    # ================= 튜토리얼 =================
    TUTORIAL_PARTS = (     # [사용 방법] 기능별 튜토리얼 카드: (기능 = 튜토리얼 part, 카드 설명)
        ("단지기본정보 작성", "홈넷 계정·관리소·단지 정보\n처음 한 번 넣기"),
        ("이달의 업무", "기한 빠른 순 할 일,\n남은 날짜별 글자 색"),
        ("나의 공문 작성", "내 업무 공문 넣기·달 바꾸기,\n체크·바로 작성"),
        ("임대 담당자 업무기록", "탭별 기록표·행 추가,\n양식 내려받기·엑셀 올려 적용"),
        ("공문 작성", "서식 고르기 → 빈칸 넣기\n→ 홈넷에 자동 작성"),
        ("새 공문 작성하기", "예) 갱신계약 사전서류 제출 안내\n엑셀·한글 넣기 → 자동 작성"),
        ("품질평가서 작성", "① 초안 → ② 폴더링\n→ ③ 한글파일 (테스트중)"),
    )

    # 튜토리얼에서 뺀 기능(나의 공문·업무 일정표, 사용자 요청 2026-12-02 / 새 공문 작성하기 카드, 2026-12-10)
    TUTORIAL_HIDDEN = {"나의 공문 작성", "새 공문 작성하기"}

    def _tutorial(self, part: str = "", welcome: bool = False):
        """튜토리얼: 기능마다 화면을 직접 열고 설명할 자리를 차례로 강조한다.
        welcome이면(처음 시작) 단지기본정보 입력 세 단계만. part가 없으면 단지기본정보 작성 → 이달의 업무 → 나의 공문 작성 →
        임대 담당자 업무기록 → 공문 작성 차례로 모두. part가 있으면([사용 방법]에서 고른 기능) 그 기능만."""
        import tutorial
        from tutorial import canvas_box, widget_box
        if getattr(self, "tutorial_on", None):
            return
        state = {"verify": False}            # 튜토리얼이 자격검증 기록 창을 열었는지(나갈 때 닫는다)

        def board():
            self._show_mydocs(tab=0)
            return self.mydocs_boards[0]

        def go_home():
            close_verify()
            self._go_home()       # 다른 화면(단지기본정보 등)이 덮고 있어도 처음 화면은 'mapped'라 늘 돌아간다

        def go_mydocs():
            close_verify()
            board()

        def go_verify():
            win = getattr(self, "_verify_win", None)
            if win is None or not win.winfo_exists():
                self._verify_log()
                state["verify"] = True
            else:
                win.deiconify()
                win.lift()

        def close_verify():
            win = getattr(self, "_verify_win", None)
            if state["verify"] and win is not None and win.winfo_exists():
                win._close()
            state["verify"] = False

        def verify_win():
            win = getattr(self, "_verify_win", None)
            return win if win is not None and win.winfo_exists() else None

        def vbox(*names):
            def box():
                win = verify_win()
                if not win:
                    return None
                ws = []
                for n in names:
                    w = getattr(win, n, None)
                    ws.extend(w[:1] if isinstance(w, list) else [w])
                return widget_box(*ws)
            return box

        def first(attr, fallback="holder"):
            def box():
                b = self.mydocs_boards[0]
                items = getattr(b, attr, None)
                if isinstance(items, list):
                    return widget_box(items[0]) if items else widget_box(getattr(b, fallback))
                return widget_box(items) if items is not None else widget_box(getattr(b, fallback))
            return box

        def go_write():
            close_verify()
            if self.current is not None:
                self._show_write()
                return
            i = next((n for n, t in enumerate(self.templates) if t.area == self.area), 0 if self.templates else None)
            if i is not None:
                self._pick_template(i)

        A, B, C, D, E, N, Q = (p for p, _sub in self.TUTORIAL_PARTS)

        def go_renew():            # [새 공문 작성하기] 예시: 갱신계약 사전서류 제출 안내(영구임대) 서식을 연다
            close_verify()
            i = next((n for n, t in enumerate(self.templates) if "사전서류 제출 안내(영구임대)" in t.label), None)
            if i is None:
                go_write()
                return
            if self.current is self.templates[i]:
                self._show_write()
                return
            self._set_area(self.templates[i].area)
            self._pick_template(i)

        def go_picker():
            close_verify()
            i = next((n for n, t in enumerate(self.templates) if "사전서류 제출 안내(영구임대)" in t.label), None)
            if i is not None:
                self._set_area(self.templates[i].area)
            self._show_picker()

        # ---- 품질평가 튜토리얼: 메뉴·창을 튜토리얼이 직접 열고(tut_made 표시) 끝나면 닫는다 ----
        qs = {"menu": None}

        def q_menu_win():
            d = qs["menu"]
            return d if d is not None and d.winfo_exists() else None

        def q_win():
            w = getattr(self, "_quality_win", None)
            return w if w is not None and w.winfo_exists() and getattr(w, "tut_made", False) else None

        def q_close_win():
            w = q_win()
            if w is not None:
                w.destroy()

        def q_close_menu():
            d = q_menu_win()
            if d is not None:
                d.destroy()
            qs["menu"] = None

        def q_close():
            q_close_menu()
            q_close_win()

        def q_home():
            q_close()
            if not self.landing.winfo_ismapped():
                self._go_home()

        def q_menu():
            q_close_win()
            if q_menu_win() is None:
                qs["menu"] = self._quality_menu(modal=False)

        def q_open(kind):
            q_close_menu()
            w = q_win()
            if w is not None and getattr(w, "tut_kind", "") == kind:
                w.lift()
                return
            q_close_win()
            import quality_view
            import report_view
            if kind == "eval":
                w = quality_view.QualityDialog(self.root, self.cfg, self.k, self.log, homnet_run=self._quality_homnet,
                                               on_report=lambda p: None, tour=True)
            else:
                w = report_view.ReportDialog(self.root, self.cfg, self.k, self.log, homnet_run=self._quality_homnet,
                                             mode="folder" if kind == "folder" else "report",
                                             on_next=(lambda p: None) if kind == "folder" else None)
            w.tut_made, w.tut_kind = True, kind
            self._quality_win = w
            w.update_idletasks()
        steps = [
            dict(part=A, title="[환경 설정] → 단지기본정보",
                 text="왼쪽 [환경 설정]에서 [단지기본정보 열기]를 누르면 단지기본정보 입력 화면이 열립니다.\n"
                      "(왼쪽 아래 관리소 카드를 눌러도 열립니다) [다음]을 누르면 열어 드립니다.",
                 go=go_home, box=lambda: canvas_box(self.sidebar, "settings")),
            dict(part=A, interact=True, title="홈넷 계정",
                 text="담당자 이름과 홈넷 아이디(사번)·비밀번호를 넣습니다.\n공문을 홈넷에 자동으로 올릴 때 이 계정으로 로그인합니다.",
                 go=self._show_complex, box=lambda: widget_box(self.tut_acc)),
            dict(part=A, interact=True, title="우리 관리소·단지",
                 text="단지명·전화번호·공급유형 등을 처음 한 번만 넣으면\n모든 공문의 빈칸에 자동으로 들어갑니다.",
                 box=lambda: widget_box(self.tut_info)),
            dict(part=A, interact=True, title="[저장]",
                 text="다 넣었으면 [저장]을 눌러 주세요. 저장해야 공문에 반영됩니다.",
                 box=lambda: widget_box(self.tut_save)),

            dict(part=B, title="① [➕ 업무 추가]",
                 text="[나의 공문 작성]에서 [➕ 업무 추가]로 할 일을 넣습니다.\n구분: 일반(한 번) · 매월 · 분기별 · 정해진 달",
                 go=go_mydocs, box=first("task_btn", "add_btn")),
            dict(part=B, title="② [📅 기한] 넣기",
                 text="줄 오른쪽 [📅 기한]을 눌러 언제까지인지 넣습니다.\n"
                      "· 일반 업무: 날짜 (예: 12-5)\n· 매월·분기별·정해진 달: 그 달 며칠까지 (예: 15, 말일)",
                 go=go_mydocs, box=first("due_links")),
            dict(part=B, title="이달의 업무",
                 text="기한을 넣은 일이 홈 화면 오른쪽에 기한 빠른 순으로 나옵니다.\n"
                      "남은 날짜에 따라 글자 색이 바뀌고, 체크해 끝낸 일은 사라집니다. 누르면 바로 작성 화면으로 갑니다.\n"
                      "예비입주자 관리의 계약 체결기한(계약일이 빈 세대)과 입주기한(계약일부터 한 달)도 함께 나옵니다.\n"
                      "자격검증 기록의 갱신계약은 범정부 송신(요청일부터 7일)과 조사완료일 확인(송신부터 40일)이 나옵니다.\n"
                      "✕를 누르면 홈에서만 숨기고, 아래 [모두 보기]에서 다시 볼 수 있습니다.",
                 go=go_home, box=lambda: canvas_box(self.landing, "todo"),
                 legend=[("기한 7일 전부터  —  노랑", "#c99700"), ("기한 3일 전부터  —  주황", "#ee7a00"),
                         ("기한이 지나면  —  빨강 (n일 지남)", "#d93025")]),

            dict(part=C, title="왼쪽 메뉴 [나의 공문 작성]",
                 text="내 업무 공문과 할 일을 한 목록(나의 공문·업무 일정표)에서 관리합니다.",
                 go=go_mydocs, box=lambda: canvas_box(self.sidebar, "mydocs")),
            dict(part=C, title="[➕ 공문 넣기]",
                 text="등록된 서식 중 내 업무 공문을 골라 넣습니다(여러 개 가능).\n"
                      "넣을 때 매월·분기별·정해진 달 중 언제 쓰는 공문인지 고릅니다.",
                 go=go_mydocs, box=first("add_btn")),
            dict(part=C, title="달 바꾸기",
                 text="◀ ▶로 보는 달을 바꿉니다. 매월 공문은 달마다 따로 체크되고,\n"
                      "이름 속 {월} 글자도 그 달에 맞게 바뀝니다. [끝낸 공문·업무 숨기기]로 남은 것만 볼 수 있습니다.",
                 go=go_mydocs, box=first("nav")),
            dict(part=C, title="다 쓴 공문 체크",
                 text="다 쓴 공문은 체크합니다. 실수로 누르지 않게 '완료하실 건가요?'를 한 번 묻습니다.\n"
                      "줄에 마우스를 올리면 ✏ 이름 바꾸기 · ▲▼ 순서 바꾸기 · ✕ 지우기",
                 go=go_mydocs, box=first("checks")),
            dict(part=C, title="[✎ 작성]",
                 text="공문 줄의 [✎ 작성]을 누르면 그 공문 작성 화면으로 바로 갑니다.",
                 go=go_mydocs, box=first("open_links")),

            dict(part=D, title="바로가기 [임대 담당자 업무기록]",
                 text="누르면 [자격검증 기록]과 [예비입주자 관리] 중에서 고릅니다.\n"
                      "자격검증 기록은 주민등록 검증결과(갱신계약·주택정기·명의변경)를, "
                      "예비입주자 관리는 해약 세대의 예비자 안내·계약·입주를 적습니다.",
                 go=go_home, box=lambda: canvas_box(self.landing, "sc:임대 담당자 업무기록")),
            dict(part=D, title="탭별 기록표",
                 text="위 탭에서 갱신계약·주택정기·명의변경 등을 고르고 표에 적습니다.\n"
                      "칸을 두 번 누르거나 바로 글자를 치면 고치고, Enter·Tab으로 옮기면 곧바로 저장됩니다.",
                 go=go_verify, over=verify_win, box=vbox("nb")),
            dict(part=D, title="[＋ 행 추가]",
                 text="새 차수·새 달은 [＋ 행 추가]로 줄을 늘립니다.\n"
                      "기록한 차수·요청일·건수는 갱신계약·주택소유 정기검색 공문을 쓸 때 자동으로 들어갑니다.",
                 go=go_verify, over=verify_win, box=vbox("add_btns")),
            dict(part=D, title="양식 내려받기 · 올려 적용",
                 text="[⬇ 양식 내려받기]로 지금까지의 기록이 든 엑셀을 받아 고치거나 새 줄을 적은 뒤 [⬆ 엑셀 올려 적용]으로 넣습니다.\n"
                      "(시트 이름·칸 제목은 바꾸지 마세요)",
                 go=go_verify, over=verify_win, box=vbox("xl_down", "xl_up")),

            dict(part=E, title="[새 공문 작성하기]",
                 text="홈 화면에서 [새 공문 작성하기]를 누릅니다. (위 검색칸에 '갱신'처럼 바로 찾아도 됩니다)",
                 go=go_home, box=lambda: canvas_box(self.landing, "new")),
            dict(part=E, title="서식 고르기",
                 text="분야(임대·시설·주거복지·주택관리)를 고르고 쓸 서식을 누릅니다.",
                 go=lambda: (close_verify(), self._show_picker()), box=lambda: widget_box(self.picker)),
            dict(part=E, title="1. 이름·날짜 넣기",
                 text="빈칸(이름·동호수·날짜 등)만 넣습니다.\n단지기본정보 값과 자격검증 기록 값은 자동으로 들어가 있습니다.",
                 go=go_write, box=lambda: widget_box(self.tut_inputs)),
            dict(part=E, title="2. 확인하기",
                 text="제목·수신자·본문이 바로 만들어집니다.\n고칠 곳은 [✏ 본문 직접 고치기]로 고칩니다.",
                 go=go_write, box=lambda: widget_box(self.preview_box)),
            dict(part=E, title="[홈넷에 자동 작성 ▶]",
                 text="누르면 홈넷 표준기안문이 자동으로 작성됩니다(작업 중 창이 뜹니다).\n"
                      "결재올림(상신)은 하지 않으니 브라우저에서 확인한 뒤 직접 올려 주세요. 이제 시작해 볼까요?",
                 go=go_write, box=lambda: widget_box(self.auto_btn)),

            # ---- 새 공문 작성하기: 갱신계약 사전서류 제출 안내(영구임대)를 예로 (사용자 요청 2026-12-10) ----
            dict(part=N, title="1. [새 공문 작성하기]",
                 text="홈 화면 파란 배너의 [새 공문 작성하기]를 누릅니다.",
                 go=go_home, box=lambda: canvas_box(self.landing, "new")),
            dict(part=N, title="2. 서식 고르기",
                 text="임대 분야에서 [갱신계약 사전서류 제출 안내(영구임대)]를 누릅니다.\n"
                      "(국민임대 단지는 (국민임대) 서식을 고릅니다. 위 검색칸에 '사전서류'라고 쳐도 찾습니다)",
                 go=go_picker, box=lambda: widget_box(self.picker)),
            dict(part=N, title="3. 갱신대상 엑셀 넣기",
                 text="WISE [갱신대상생성]에서 받은 엑셀을 [📎 갱신대상 엑셀 넣기]로 넣습니다(엑셀에 열어 두기만 해도 됩니다).\n"
                      "→ 세대마다 '단지 동 호 입주자 귀하'로 수신자가 들어가고,\n"
                      "   갱신월(갱신 후 임대시작일의 전달)이 자동으로 맞춰지며,\n"
                      "   원본 엑셀은 열기 암호를 건 붙임 파일로 만들어 1안(내부결재)에 붙입니다.",
                 go=go_renew, box=lambda: widget_box(getattr(self, "tut_renew_bar", None))),
            dict(part=N, title="4. 붙임 한글파일 넣기",
                 text="[한글파일 넣기]로 우리 단지에서 쓰던 '영구임대 갱신계약 사전 서류제출 안내문' 한글파일(.hwp·.hwpx)을\n"
                      "처음 한 번만 넣습니다. 다음부터는 넣지 않아도 됩니다.\n"
                      "→ 작성할 때마다 신청기간·제출기한·안내문 시행일·갱신월·절차표의 날짜만 이번 공문에 맞게 바꿔\n"
                      "   1안에는 '붙임1 …', 안내문(2안)에는 '붙임 …' 이름으로 붙입니다.",
                 go=go_renew, box=lambda: widget_box(getattr(self, "tut_hwp_bar", None))),
            dict(part=N, title="5. 결과 확인",
                 text="안내문시행일·제출기한·만료일 등 남은 날짜를 넣으면 아래에 결과가 바로 만들어집니다.\n"
                      "· 1안: 갱신계약 사전서류 제출 안내(내부결재) — 붙임: 날짜 바뀐 한글 안내문 + 암호 건 갱신대상 엑셀\n"
                      "· 2안: 세대별 안내문 — 수신자: 동·호 입주자 귀하, 붙임: 날짜 바뀐 한글 안내문",
                 go=go_renew, box=lambda: widget_box(self.preview_box)),
            dict(part=N, title="6. [홈넷에 자동 작성 ▶]",
                 text="누르면 홈넷 표준기안문에 1안·2안 공문을 자동으로 작성해 줍니다.",
                 go=go_renew, box=lambda: widget_box(self.auto_btn)),

            # ---- 품질평가서 작성: 메뉴 → ① 초안 → ② 폴더링 → ③ 한글파일 창을 차례로 직접 열어 짚는다 ----
            dict(part=Q, title="왼쪽 메뉴 [품질평가서 작성]",
                 text="품질평가 보고서를 세 단계로 만듭니다. 여기를 누르면 시작합니다.\n"
                      "(아직 테스트 중인 기능이라 결과물은 꼭 한 번 검토해 주세요)",
                 go=q_home, box=lambda: canvas_box(self.sidebar, "quality")),
            dict(part=Q, title="세 단계 고르기",
                 text="① 초안 작성 → ② 폴더링 → ③ 한글파일 작성 순서로 진행합니다.\n"
                      "각 창의 [다음 →] 버튼으로 다음 단계 창이 바로 열리고, 같은 초안이 이어서 들어갑니다.\n"
                      "중간에 껐다가도 여기서 원하는 단계부터 다시 시작할 수 있습니다.",
                 go=q_menu, over=q_menu_win, box=lambda: widget_box(q_menu_win().tut_cards)),

            dict(part=Q, title="① 초안 — 작년도 초안 넣기",
                 text="[파일 넣기…]로 작년에 제출한 평가표 엑셀(평가 근거가 적혀 있는 것)을 넣습니다.\n"
                      "KODAS가 작년 근거에 적힌 문서 이름을 보고, 올해 같은 종류의 문서를 찾는 기준으로 씁니다.\n"
                      "[열기]는 엑셀로 열어 보기, [삭제]는 칸에서만 빼기(파일은 그대로)입니다.",
                 go=lambda: q_open("eval"), over=q_win, box=lambda: widget_box(q_win().tut_prev)),
            dict(part=Q, title="① 초안 — 최근 5개년도 작성분 (선택)",
                 text="예전 몇 해 동안 손으로 적어 둔 평가표가 있으면 최대 5개까지 더 넣습니다.\n"
                      "그 문서들에 적힌 근거도 함께 찾아 줘서 빠지는 문서가 줄어듭니다. 없으면 비워 두세요.",
                 go=lambda: q_open("eval"), over=q_win, box=lambda: widget_box(q_win().tut_extra)),
            dict(part=Q, title="① 초안 — 올해 평가표 넣기",
                 text="근거를 적어 넣을 올해 평가표 엑셀을 넣습니다. 빈 양식이어도 됩니다.\n"
                      "넣으면 왼쪽 목록에 평가항목이 모두 나옵니다. 저장할 때 원본은 자동으로 백업됩니다.",
                 go=lambda: q_open("eval"), over=q_win, box=lambda: widget_box(q_win().tut_cur)),
            dict(part=Q, title="① 초안 — [대장관리 참고해 초안 작성]",
                 text="대장 연도(보통 올해)를 고르고 누르면, 홈넷 기록물등록대장에서 작년 근거와\n"
                      "같은 종류의 올해 문서를 찾아 평가 근거 칸에 적습니다. (홈넷 로그인 필요)\n"
                      "처음엔 대장 전체를 읽느라 몇 분 걸리고, 다음부터는 새로 등록된 문서만 더 읽습니다.\n"
                      "오래 걸리면 [멈추기]로 멈출 수 있습니다.",
                 go=lambda: q_open("eval"), over=q_win, box=lambda: widget_box(q_win().tut_go)),
            dict(part=Q, title="① 초안 — 항목 목록 보기",
                 text="번호·평가항목·배점·점수·증빙 수·평가 근거가 한 줄씩 나옵니다.\n"
                      "줄을 누르면 오른쪽 위에 그 항목 이름과 점검자 의견이 나옵니다.\n"
                      "근거가 길면 Shift+마우스 휠로 오른쪽까지 봅니다. 줄 색의 뜻은 아래와 같습니다.",
                 go=lambda: q_open("eval"), over=q_win, box=lambda: widget_box(q_win().tut_list),
                 legend=[("노란 바탕  —  초안 작성으로 근거를 채운 항목", "#c99700"),
                         ("옅은 빨강 바탕  —  작년엔 있던 문서가 올해 없는 항목", "#e57373"),
                         ("빨간 글씨  —  증빙 파일이 없는 항목", "#c0392b"),
                         ("파란 글씨  —  [점수 자동 매기기]로 넣은 점수", "#1d4ed8")]),
            dict(part=Q, title="① 초안 — 보기 줄",
                 text="[보기]: 부문별로 골라 봅니다.  [내 항목 고르기…]: 내가 맡은 항목만 골라 두고 봅니다.\n"
                      "[점수 자동 매기기]: 근거가 다 있는 항목은 만점, 모자라면 깎은 점수를 파란 글씨로 넣습니다.\n"
                      "'증빙 없는 항목만'·'점수 안 넣은 항목만'을 켜면 아직 손볼 항목만 남습니다.\n"
                      "오른쪽 끝 숫자는 지금까지 넣은 점수 합계입니다.",
                 go=lambda: q_open("eval"), over=q_win, box=lambda: widget_box(q_win().tut_bar)),
            dict(part=Q, title="① 초안 — 저장하고 다음으로",
                 text="[평가표에 저장]: 올해 평가표 엑셀에 점수·근거를 넣습니다.\n"
                      "[완성본 엑셀로 저장…]: 제출용 사본을 '품질평가 작성' 폴더에 따로 만듭니다.\n"
                      "[다음: 폴더링 →]: 이 창을 닫고 같은 초안으로 ② 폴더링 창을 엽니다.",
                 go=lambda: q_open("eval"), over=q_win, box=lambda: widget_box(q_win().tut_bot)),

            dict(part=Q, title="② 폴더링 — 기본 정보",
                 text="초안(① 에서 저장한 평가표)은 자동으로 들어옵니다. 다른 파일이면 [넣기…]로 바꿉니다.\n"
                      "첨부파일 비밀번호 1~3: 잠긴 PDF·엑셀·한글 첨부를 열 때 차례로 넣어 봅니다(이 PC에만 암호화 저장).\n"
                      "WISE 단지코드(예: C00060): 해약처리현황 같은 WISE 화면을 캡처해 넣을 때 씁니다.",
                 go=lambda: q_open("folder"), over=q_win, box=lambda: widget_box(q_win().tut_info)),
            dict(part=Q, title="② 폴더링 — 권·번호 고르고 [폴더링 만들기]",
                 text="만들 권(1~4권)을 체크하고 번호를 고른 뒤 [폴더링 만들기]를 누르면\n"
                      "평가 근거에 적힌 문서를 홈넷 대장에서 받아 '품질평가 작성\\폴더링\\번호\\항목' 폴더에 그림으로 넣습니다.\n"
                      "이름·동호수·연락처는 000으로 가리고, 못 받은 파일은 이유를 폴더에 적어 둡니다.\n"
                      "한 번호씩 만들고 [폴더링 열기]로 검토한 뒤 다음 번호로 넘어가세요.",
                 go=lambda: q_open("folder"), over=q_win, box=lambda: widget_box(q_win().tut_vols)),
            dict(part=Q, title="② 폴더링 — 진행 상황과 다음",
                 text="받는 동안 아래 칸에 진행 상황이 나오고, [멈추기]로 멈출 수 있습니다.\n"
                      "다시 [폴더링 만들기]를 누르면 남은 것만 이어서 받습니다.\n"
                      "다 됐으면 [다음: 한글파일 작성 →]으로 ③ 단계 창을 엽니다.",
                 go=lambda: q_open("folder"), over=q_win, box=lambda: widget_box(q_win().tut_bot)),

            dict(part=Q, title="③ 한글파일 — 기본 정보",
                 text="평가년도, 센터(단지) 이름, 관리소장 성명을 확인합니다.\n"
                      "센터 이름은 표지의 '○○ 주거행복지원센터'에, 소장 성명은 서약서에 들어갑니다.",
                 go=lambda: q_open("report"), over=q_win, box=lambda: widget_box(q_win().tut_info)),
            dict(part=Q, title="③ 한글파일 — 작성할 권",
                 text="만들 권을 체크합니다. 권마다 항목 수·점수 수·증빙 파일 수가 옆에 나옵니다.\n"
                      "[폴더링 열기]로 사진이 될 파일을 미리 볼 수 있고, 폴더를 고쳤으면 [새로 보기]를 누릅니다.",
                 go=lambda: q_open("report"), over=q_win, box=lambda: widget_box(q_win().tut_vols)),
            dict(part=Q, title="③ 한글파일 — 내가 만든 폴더링 적용하기",
                 text="② 대신 직접 폴더링해 둔 폴더가 있으면 [📂 내가 만든 폴더링 적용하기…]로 고릅니다.\n"
                      "폴더 이름이 번호(1-1, 4권 1-1 …)로 시작하면 그 번호, 그 안의 '1. …' '2. …' 폴더가 항목입니다.\n"
                      "예) 4권 임대운영 \\ 1-1 \\ 1. 임대차계약 \\ (파일들)\n"
                      "못 찾은 항목은 아래 칸에 알려 주고, [해제]를 누르면 KODAS 폴더링으로 돌아갑니다.",
                 go=lambda: q_open("report"), over=q_win, box=lambda: widget_box(q_win().tut_mine)),
            dict(part=Q, title="③ 한글파일 — [한글파일 작성]",
                 text="누르면 한글이 뒤에서 1~4권 양식을 열어 점수와 증빙 사진을 넣습니다(권마다 1~3분).\n"
                      "보고서는 초안 옆 '품질평가 작성' 폴더에 저장되고, 다 되면 열어 볼지 묻습니다.\n"
                      "단지개요(위치·면적·준공일 등)는 양식 예시 그대로라 한글에서 직접 고쳐 주세요.",
                 go=lambda: q_open("report"), over=q_win, box=lambda: widget_box(q_win().tut_bot)),
        ]
        if part == Q:                              # 사용자가 열어 둔 품질평가 창(작업 중일 수 있음)은 건드리지 않는다
            win = getattr(self, "_quality_win", None)
            if win is not None and win.winfo_exists() and not getattr(win, "tut_made", False):
                messagebox.showinfo("사용 방법", "열려 있는 품질평가서 작성 창을 저장하고 닫은 뒤 다시 눌러 주세요.\n"
                                    "(튜토리얼이 그 창들을 직접 열어 보여 드립니다)", parent=self.root)
                return
        steps = [s for s in steps if s["part"] not in self.TUTORIAL_HIDDEN
                 and not s.get("go") is go_mydocs]   # 나의 공문·업무 일정표 화면(업무 추가·기한) 단계도 뺀다
        if welcome:                                # 처음 시작: 입력하는 단계만, 마지막 단추가 [저장]
            steps = [s for s in steps if s["part"] == A and s.get("interact")]
            steps[-1]["text"] = "다 넣었으면 [저장]을 눌러 주세요.\n저장하면 홈 화면으로 갑니다."
        elif part:                                 # [사용 방법]에서 고른 기능만
            steps = [s for s in steps if s["part"] == part]
        else:                                      # [처음부터 전체 보기]는 다섯 기능(품질평가는 테스트 중이라 뺀다)
            steps = [s for s in steps if s["part"] != Q]
        if not steps:
            return

        def closed():
            close_verify()
            q_close()
            self.tutorial_on = None
            self.first_start = False
            self._go_home()
        self.tutorial_on = tutorial.Tutorial(self.root, steps, on_close=closed,
                                             finish=("저장  ✓", self._save_account) if welcome else None)

    # ================= 시작 화면 · 분야 =================
    def _area_counts(self) -> dict:
        counts: dict[str, int] = {}
        for t in self.templates:
            counts[t.area] = counts.get(t.area, 0) + 1
        return counts

    def _month_due(self) -> list:
        """홈 [이달의 업무]: 나의 공문·업무 일정표(와 내가 만든 일정표)에서 기한을 넣은 이달 일 +
        예비입주자 관리의 계약 체결기한·입주기한(사용자 요청 2026-12-03) +
        자격검증 기록의 범정부 송신·조사완료일 확인(2026-12-04). 기한 빠른 순."""
        import todo_hidden
        import verify_log
        import waitlist
        import work_schedule
        out = []
        for get in (work_schedule.month_due, lambda: waitlist.month_due(waitlist.load()),
                    lambda: verify_log.month_due_all()):
            try:
                out += get()
            except Exception as ex:          # 한쪽 파일이 깨졌어도 다른 쪽은 보여 준다
                self.log(f"⚠️ 이달의 업무를 읽지 못했습니다 — {type(ex).__name__}")
        return todo_hidden.mark(sorted(out, key=lambda x: x["date"]))

    def _hide_due(self, item, on: bool):
        """이달의 업무 카드의 ✕(숨기기)와 [모두 보기]의 '다시 보이기'. 일정표·예비입주자 기록은 그대로 둔다."""
        import todo_hidden
        try:
            todo_hidden.set_hidden(item, on)
        except OSError as ex:
            messagebox.showerror("이달의 업무", f"저장하지 못했습니다.\n{ex}", parent=self.root)
            return
        self.log(f"이달의 업무: 한 건을 {'홈에서 숨겼습니다(모두 보기에서 볼 수 있습니다)' if on else '다시 보이게 했습니다'}")
        self._home_changed()

    def _home_changed(self):
        """예비입주자 표를 고치면 홈 '이달의 업무'를 잠깐 뒤 한 번만 다시 그린다."""
        if getattr(self, "_home_job", None):
            self.root.after_cancel(self._home_job)

        def run():
            self._home_job = None
            self.landing.refresh()
        self._home_job = self.root.after(400, run)

    def _open_due(self, item):
        """이달의 업무를 누르면: 공문이면 그 서식 작성 화면, 업무면 일정표."""
        if item.get("rec") is not None:            # 예비입주자 관리: 그 세대의 계약일·입주일 칸으로
            self._waitlist()
            win = getattr(self, "_wait_win", None)
            if win is not None and win.winfo_exists():
                win.after(80, lambda: win.winfo_exists() and win.goto(item["rec"], item["col"]))
            return
        if item.get("verify"):                     # 자격검증 기록: 갱신계약 탭의 그 줄·그 칸으로
            self._verify_log()
            self._verify_win.goto(item["verify"])
            return
        if item["task"].get("tpl") and item["board"] == "나의 공문·업무 일정표":
            self._mydocs_open(item["task"])
        else:
            self._show_mydocs(tab=0)

    OVERLAYS = ("landing", "picker", "info_screen", "history_screen", "mydocs_screen")

    def _hide_overlays(self, keep=None):
        for n in self.OVERLAYS:
            w = getattr(self, n, None)
            if w is not None and w is not keep:
                w.place_forget()

    def _cover(self, w):
        """본문(self.main)을 화면 w로 덮는다."""
        self._hide_overlays(keep=w)
        w.place(x=0, y=0, relwidth=1, relheight=1)
        tk.Misc.lift(w)      # Canvas.lift는 그림 요소용이라 창 자체를 올린다

    def _profile(self) -> tuple:
        """(관리소, 단지명, 담당자) — 왼쪽 메뉴 아래 카드와 인사말에 쓴다."""
        v = self._info_values() if hasattr(self, "info_entries") else {}
        return (v.get("관리소", "") or self.cfg.get("관리소", ""), v.get("단지명", "") or self.cfg.get("단지명", ""),
                v.get("담당자", "") or self.cfg.get("담당자", ""))

    def _history_rows(self) -> list:
        return ui_kit.read_history(paths.sub_dir("logs"))

    def _nav(self, key: str):
        """화면을 key로 바꿨다고 알린다: 왼쪽 메뉴 표시, 그리고 [뒤로가기]용으로 직전 화면을 기억한다."""
        prev = self.screen
        if prev and prev != key and not self.going_back:
            self.back_stack.append(prev)
            del self.back_stack[:-30]
        self.screen = key
        if getattr(self, "sidebar", None) is not None:
            self.sidebar.set_active(key)
        if key == "write":
            self._set_write_title()

    def _set_write_title(self):
        """공문 작성 화면 맨 위 제목: 고른 서식 이름(예: 14. 갱신계약 입주자격심사 소명결과)."""
        self.header_title.config(text=self._label(self.current) if self.current is not None
                                 else f"공문 작성  ·  {self.area}")

    def _label(self, t) -> str:
        """서식 고르기 화면과 같은 번호를 붙인 이름(예: 02. 갱신계약 사전서류 제출 안내(국민임대))."""
        import landing
        try:
            i = self.templates.index(t)
        except ValueError:
            return t.label
        nos = landing.display_numbers([(n, x) for n, x in enumerate(self.templates) if x.area == t.area])
        return landing.numbered_label(nos.get(i), t)

    def _go_home(self):
        if self.edit_mode:
            self._toggle_edit()
        self.landing.set_counts(self._area_counts())
        self._cover(self.landing)
        self._nav("home")
        self.landing.focus_search()     # 처음 화면에서 바로 공문을 찾을 수 있게

    def _overlay_shown(self) -> bool:
        """처음 화면·서식 고르기·기본정보·작성 이력 화면이 공문 작성 화면을 덮고 있는지."""
        return any(w is not None and w.winfo_ismapped()
                   for w in (getattr(self, n, None) for n in self.OVERLAYS))

    def _show_write(self):
        """왼쪽 메뉴 [공문 작성]: 고른 서식이 있으면 작성 화면으로, 없으면 서식 고르기로."""
        if self.current is None:
            self._show_picker()
            return
        self._hide_overlays()
        self.nb.select(1)
        self._nav("write")
        self._refresh()

    def _show_history(self):
        self._cover(self.history_screen)
        self.history_screen.show(self._history_rows())
        self._nav("history")

    def _show_picker(self, query: str = ""):
        """새 공문 작성(서식 고르기) 화면을 덮는다: 분야 탭 + 지금 분야의 서식, query가 있으면 비슷한 공문."""
        if self.edit_mode:
            self._toggle_edit()
        items = [(i, t) for i, t in enumerate(self.templates) if t.area == self.area]
        cur = self.templates.index(self.current) if self.current in self.templates else None
        self.landing.query.set("")
        self._cover(self.picker)
        self._nav("picker")
        self.picker.show(self.area, items, cur, query=query)
        self.picker.search_entry.focus_set()
        if query:
            self.picker.search_entry.icursor("end")

    def _pick_template(self, i: int):
        """서식 고르기 화면에서 고른 서식을 열고 ② 공문 작성 화면으로 간다.
        기본정보 화면은 필수 칸(단지명·담당자)이 비어 있을 때(처음 쓸 때)만 거친다.
        이미 넣었으면 바로 작성 화면으로 — 고칠 때는 [파일] → 단지기본정보."""
        import landing
        self._hide_overlays()
        self._nav("write")
        self.search.set("")
        iid = str(i)
        if self.tree.exists(iid):
            self.tree.selection_set(iid)
            self.tree.see(iid)
        info = {**self._info_values(), "homnet_id": self.homnet_id.get().strip(), "homnet_pw": self.homnet_pw.get()}
        if all(str(info.get(k, "") or "").strip() for k in landing.InfoScreen.REQUIRED):
            self.nb.select(1)
            self._refresh()
            return
        self._cover(self.info_screen)
        self.info_screen.show(self.templates[i].label if 0 <= i < len(self.templates) else "", info)

    def _open_write(self):
        self.info_screen.place_forget()
        self.nb.select(1)
        self._nav("write")
        self._refresh()

    def _info_done(self, values: dict):
        """기본정보 화면의 [시작하기]: ① 탭 입력칸에 옮기고 저장한 뒤 공문 작성 화면으로."""
        for key, e in list(self.info_entries.items()) + [("homnet_id", self.homnet_id), ("homnet_pw", self.homnet_pw)]:
            if isinstance(e, ttk.Combobox):     # 임대유형
                e.set(values.get(key, ""))
                continue
            e.delete(0, "end")
            e.insert(0, values.get(key, ""))
        self._save_settings()
        if not self.remember.get():
            self.log("⚠️ '계정 기억하기'가 꺼져 있어 홈넷 계정은 저장하지 않았습니다(다음 실행 때 다시 묻습니다).")
        self._open_write()

    def _pick_from_home(self, i: int):
        """처음 화면 검색 결과에서 고른 서식: 그 분야로 옮겨 바로 연다(분야·서식 고르기 화면을 건너뜀)."""
        if not 0 <= i < len(self.templates):
            return
        self.landing.query.set("")
        self.landing.place_forget()
        self._set_area(self.templates[i].area)
        self._pick_template(i)

    def _enter_area(self, area: str):
        n = self._area_counts().get(area, 0)
        if not n:
            messagebox.showinfo(area, f"'{area}' 서식은 아직 없습니다.\n\n"
                                      f"서식 txt 머리말에 '분야: {area}'를 적어 서식 폴더에 넣으면 "
                                      "여기에 나타납니다.", parent=self.root)
            return
        self._set_area(area)
        self._show_picker()

    def _set_area(self, area: str):
        self.area = area
        self.header_title.config(text=f"공문 작성  ·  {area}")
        self._fill_tree()
        if self.current is None or self.current.area != area:
            pick = next((i for i, t in enumerate(self.templates) if t.area == area), None)
            if pick is not None and self.tree.exists(str(pick)):
                self.tree.selection_set(str(pick))
                self.tree.see(str(pick))
        self.tree.yview_moveto(0)
        if self.tree.selection():
            self.tree.see(self.tree.selection()[0])

    # ================= 공통 =================
    def _build_menu(self):
        bar = tk.Menu(self.root)
        f = tk.Menu(bar, tearoff=0)
        f.add_command(label="처음 화면으로", command=lambda: self._go_home())
        f.add_command(label="창 최대화 / 원래 크기 (F11)", command=self._toggle_maximize)
        f.add_command(label="단지기본정보 (관리소·평형·업체·계정·결재정보)", command=self._show_complex)
        f.add_separator()
        f.add_command(label="서식 폴더 열기", command=lambda: os.startfile(paths.template_dir()))
        f.add_command(label="서식 다시 읽기", command=self._load_templates)
        f.add_command(label="나의 공문 업로드 (PDF → 서식)…", command=self._import_pdf)
        f.add_command(label="홈넷 대장 문서 받기 (PDF·첨부·서식)…", command=self._collect_docs)
        f.add_command(label="받은 대장 문서 폴더 열기", command=lambda: os.startfile(paths.sub_dir("수집")))
        f.add_command(label="품질평가서 작성…", command=self._quality_menu_locked)
        f.add_command(label="자격검증 기록…", command=self._verify_log)
        f.add_command(label="예비입주자 관리…", command=self._waitlist)
        f.add_command(label="임대업무 일정표…", command=self._schedule)
        f.add_separator()
        f.add_command(label="데이터 가져오기 (저장한 zip → 이 KODAS)…", command=self._import_data)
        f.add_command(label="데이터 저장하기 (설정·서식·기록 → zip)…", command=self._export_data)
        f.add_separator()
        f.add_command(label="작업 기록 폴더 열기", command=lambda: os.startfile(paths.sub_dir("logs")))
        f.add_command(label="저장된 계정 지우기 (담당자가 바뀔 때)", command=self._clear_accounts)
        bar.add_cascade(label="파일", menu=f)
        hlp = tk.Menu(bar, tearoff=0)
        hlp.add_command(label="사용 방법", command=self._show_help)
        hlp.add_command(label="서식 만드는 법", command=self._show_template_help)
        hlp.add_separator()
        hlp.add_command(label="튜토리얼 다시 보기", command=self._tutorial)
        bar.add_cascade(label="도움말", menu=hlp)
        self.root.config(menu=bar)

    def _build_header(self):
        """본문 위 머리: 화면 제목(굵게)과 설명, 오른쪽에 글자 단추."""
        bg = self.main.cget("bg")
        head = tk.Frame(self.main, bg=bg)
        head.pack(fill="x", padx=(16, 8), pady=(12, 0))
        right = tk.Frame(head, bg=bg)
        right.pack(side="right", padx=16)
        for text, cmd in (("←  뒤로가기", self._go_back), ("☰  서식 고르기", self._show_picker),
                          ("⌂  처음 화면", self._go_home), ("ⓘ  도움말", self._show_page_help)):
            self._text_button(right, text, cmd, bg=bg).pack(side="left", padx=(12, 0))
        mid = tk.Frame(head, bg=bg)
        mid.pack(side="left", padx=6, pady=6)
        self.header_title = tk.Label(mid, text="공문 작성", font=(ui_kit.FONT, 16, "bold"), bg=bg, fg=BROWN)
        self.header_title.pack(anchor="w")

    @staticmethod
    def _text_button(parent, text, command, bg="white"):
        """링크처럼 생긴 글자 단추(마우스를 올리면 파랑)."""
        b = tk.Label(parent, text=text, font=FONT, bg=bg, fg=BROWN, cursor="hand2", padx=4, pady=4)
        b.bind("<Button-1>", lambda _e: command())
        b.bind("<Enter>", lambda _e: b.config(fg=ACCENT))
        b.bind("<Leave>", lambda _e: b.config(fg=BROWN))
        return b

    @staticmethod
    def _orange_button(parent, text, command, big=False):
        """기본정보 화면의 [시작하기]와 같은 파란 단추(예전 이름 그대로)."""
        b = tk.Label(parent, text=text, bg=ORANGE, fg="white", cursor="hand2",
                     font=(ui_kit.FONT, 11 if big else 10, "bold"), padx=24 if big else 16, pady=9 if big else 5)
        b.bind("<Button-1>", lambda _e: command())
        b.bind("<Enter>", lambda _e: b.config(bg=ACCENT))
        b.bind("<Leave>", lambda _e: b.config(bg=ORANGE))
        return b

    def _complex_title(self):
        self.header_title.config(text="처음 시작  ·  단지기본정보를 넣고 [저장]을 눌러 주세요" if self.first_start
                                 else "환경 설정  ·  단지기본정보")

    def _show_complex(self):
        """단지기본정보(감춰 둔 ① 탭: 관리소·단지·평형·업체·계정·결재정보). [뒤로가기]로 돌아온다."""
        self._hide_overlays()
        self.nb.select(0)
        self._complex_title()
        self._nav("complex")
        if getattr(self, "sidebar", None) is not None:      # 단지기본정보는 환경 설정 안의 기능(2026-12-02)
            self.sidebar.set_active("settings")

    def _show_settings(self):
        """환경 설정: 공문작성기 디자인(색 묶음 5가지 · 글씨체)을 고른다."""
        self._hide_overlays()
        self.nb.select(2)
        self.header_title.config(text="환경 설정")
        self._nav("settings")

    def _go_back(self):
        """한 단계 뒤로: 직전에 열려 있던 화면(처음 화면·서식 고르기·공문 작성·단지기본정보 등)으로 간다.
        지나온 화면이 없으면 예전처럼 단지기본정보·환경 설정 → 공문 작성, 공문 작성 → 서식 고르기."""
        screens = {"home": self._go_home, "picker": self._show_picker, "write": self._show_write,
                   "complex": self._show_complex, "settings": self._show_settings, "history": self._show_history,
                   "mydocs": self._show_mydocs}
        while self.back_stack:
            key = self.back_stack.pop()
            if key == self.screen or key not in screens or (key == "write" and self.current is None):
                continue
            self.going_back = True
            try:
                screens[key]()
            finally:
                self.going_back = False
            return
        if self.nb.index("current") in (0, 2):
            if self.current is None:
                self._go_home()
                return
            self.nb.select(1)
            self._nav("write")
        else:
            self._show_picker()

    def _build_log(self):
        f = ttk.LabelFrame(self.main, text="진행 상황")
        f.pack(side="bottom", fill="x", padx=12, pady=(0, 12))
        self.log_box = scrolledtext.ScrolledText(f, height=5, wrap="word", font=(ui_kit.FONT, 9),
                                                 state="disabled", **TEXT_OPTS)
        self.log_box.pack(fill="both", expand=True, padx=4, pady=4)
        self.progress = ttk.Progressbar(f, mode="indeterminate")

    def log(self, msg: str):
        """어느 스레드에서든 호출 가능. 문제 진단을 위해 파일에도 남긴다."""
        self.q.put(("log", msg))
        self._log_file(msg)

    @staticmethod
    def _log_file(msg: str):
        try:
            path = os.path.join(paths.sub_dir("logs"), f"app_{dt.date.today():%Y%m%d}.log")
            with open(path, "a", encoding="utf-8") as f:
                f.write(f"[{dt.datetime.now():%H:%M:%S}] {pii_guard.mask(msg)}\n")   # 이름·연락처 등은 가려 적는다
        except OSError:
            pass

    def _drain(self):
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "log":
                    self.log_box.config(state="normal")
                    self.log_box.insert("end", f"[{dt.datetime.now():%H:%M:%S}] {payload}\n")
                    self.log_box.see("end")
                    self.log_box.config(state="disabled")
                    if getattr(self, "busy_win", None):
                        self.busy_win.set(payload)
                elif kind == "call":
                    payload()
        except queue.Empty:
            pass
        self.root.after(100, self._drain)

    def run_bg(self, work, on_ok=None, on_err=None, busy: str | None = None):
        """work()를 작업 스레드에서 실행하고 결과를 메인 스레드 콜백으로 넘긴다.
        busy를 주면 그 제목으로 '작업 중' 창을 띄우고 진행 글자를 보여 준다(끝나면 닫힘)."""
        if self.busy:
            messagebox.showinfo("진행 중", "다른 작업이 진행 중입니다. 잠시 기다려 주세요.")
            return
        self.busy = True
        self.root.config(cursor="watch")
        self.progress.pack(fill="x", padx=4, pady=(0, 4), before=self.log_box)
        self.progress.start(15)
        self.busy_win = ui_kit.BusyWindow(self.root, busy) if busy else None

        def runner():
            try:
                result = work()
            except Exception as ex:
                import traceback
                self.log(f"❌ {str(ex) or type(ex).__name__}")
                self._log_file(traceback.format_exc())
                self.q.put(("call", lambda ex=ex: self._done(on_err, ex)))
            else:
                self.q.put(("call", lambda r=result: self._done(on_ok, r)))

        threading.Thread(target=runner, daemon=True).start()

    def _done(self, cb, value):
        if getattr(self, "busy_win", None):
            self.busy_win.close()
            self.busy_win = None
        self.busy = False
        self.root.config(cursor="")
        self.progress.stop()
        self.progress.pack_forget()
        if cb:
            cb(value)

    def _row(self, parent, r, label, default="", secret=False, width=34, hint=""):
        ttk.Label(parent, text=label).grid(row=r, column=0, sticky="e", padx=8, pady=3)
        e = ui_kit.PeekEntry(parent, width=width) if secret else ttk.Entry(parent, width=width)
        e.grid(row=r, column=1, sticky="w", padx=4, pady=3)
        if default:
            e.insert(0, default)
        if hint:
            ttk.Label(parent, text=hint, foreground="#777").grid(row=r, column=2, sticky="w", padx=4)
        return e

    # ================= ① 단지기본정보 (예전 '환경 설정' + '단지기본정보' 창을 합친 화면) =================
    # 관리소명·단지명·단지약칭은 '단지명' 한 칸으로, 임대유형·공급유형은 '공급유형' 한 칸으로 받는다.
    # 단지 항목 중 화면에 따로 두지 않고 위 칸에서 만들어 넣는 것들:
    COMPLEX_SHARED = ("관리소명", "단지명", "단지약칭", "공급유형", "주거행복지원센터")

    def _scroll_area(self, parent):
        """세로로 긴 화면을 위한 스크롤 영역. 안쪽 Frame을 돌려준다."""
        bg = ttk.Style().lookup("TFrame", "background") or "#fafafa"
        cv = tk.Canvas(parent, highlightthickness=0, borderwidth=0, bg=bg)
        sb = ttk.Scrollbar(parent, orient="vertical", command=cv.yview)
        inner = ttk.Frame(cv)
        win = cv.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda _e: cv.configure(scrollregion=cv.bbox("all")))
        cv.bind("<Configure>", lambda e: cv.itemconfigure(win, width=e.width))
        cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        cv.pack(side="left", fill="both", expand=True)

        def wheel(e):
            if cv.yview() == (0.0, 1.0):          # 다 보이면 굴리지 않는다
                return
            cv.yview_scroll(int(-e.delta / 120) or (-1 if e.delta > 0 else 1), "units")

        def leave(_e):
            # 안쪽 칸(단추·그림 등) 위로 옮겨 갈 때도 Leave가 오므로, 마우스가 정말 영역 밖일 때만 푼다
            x, y = cv.winfo_pointerxy()
            if not (cv.winfo_rootx() <= x < cv.winfo_rootx() + cv.winfo_width()
                    and cv.winfo_rooty() <= y < cv.winfo_rooty() + cv.winfo_height()):
                cv.unbind_all("<MouseWheel>")
        cv.bind("<Enter>", lambda _e: cv.bind_all("<MouseWheel>", wheel))
        cv.bind("<Leave>", leave)
        return inner

    def _build_tab_account(self):
        tab = ttk.Frame(self.nb)
        self.nb.add(tab, text="  ① 단지기본정보  ")
        c = self.cfg
        cx_saved = c.get("complex_info", {}) or {}
        cx = {**complex_info.defaults(), **cx_saved}

        nav = ttk.Frame(tab)
        nav.pack(side="bottom", fill="x", padx=10, pady=8)
        self.tut_save = self._orange_button(nav, "저장", self._save_account)     # tut_*: 튜토리얼이 가리킨다
        self.tut_save.pack(side="right")
        ttk.Button(nav, text="단지 항목 모두 비우기", command=self._reset_complex).pack(side="right", padx=8)
        ttk.Label(nav, foreground="#555", text="여기 값은 모든 공문의 빈칸({관리소}·{단지:관리소명} 등)에 "
                                               "자동으로 들어갑니다.").pack(side="left")
        ttk.Separator(tab).pack(side="bottom", fill="x")
        body = self._scroll_area(tab)

        info = ttk.LabelFrame(body, text="우리 관리소·단지 (처음 한 번만 입력 — 공문의 빈칸에 자동으로 들어갑니다)")
        info.pack(fill="x", padx=10, pady=4)
        self.tut_info = info
        self.info_entries = {}
        r = 0
        for key, label, hint in INFO_FIELDS:
            if key == "담당자":       # 담당자 이름은 계정 칸 맨 위(사번 위)에 둔다(사용자 요청 2026-12-03)
                continue
            if key == "임대유형":     # 공급유형(고르는 칸) — 계약특수조건과 {단지:공급유형}에 같이 쓴다
                ttk.Label(info, text=label).grid(row=r, column=0, sticky="e", padx=8, pady=3)
                cb = ttk.Combobox(info, values=RENT_TYPES, state="readonly", width=10)
                old = dtpl.normalize_rent_type(c.get(key)) or dtpl.normalize_rent_type(cx_saved.get("공급유형"))
                cb.set(old if old in RENT_TYPES else "")
                cb.grid(row=r, column=1, sticky="w", padx=4)
                ttk.Label(info, text=hint, foreground="#777").grid(row=r, column=2, sticky="w")
                cb.bind("<<ComboboxSelected>>", lambda _e: self._refresh())
                self.info_entries[key] = cb
                r += 1
                continue
            default = c.get(key, "") or (cx_saved.get("단지명", "") if key == "단지명" else "")
            self.info_entries[key] = self._row(info, r, label, default, hint=hint)
            self.info_entries[key].bind("<KeyRelease>", lambda _e: self._refresh())
            r += 1
            if key == "단지명":      # 단지명에서 자동으로 만든 관리소명·약칭을 바로 보여 준다
                self._complex_suggest(info, r - 1)
                self.derived_label = ttk.Label(info, foreground=ACCENT)
                self.derived_label.grid(row=r, column=1, columnspan=2, sticky="w", padx=4, pady=(0, 4))
                self.info_entries[key].bind("<KeyRelease>", lambda _e: self._show_derived(), add="+")
                r += 1
        self._show_derived()
        self.complex_entries: dict[str, ttk.Entry] = {}
        for key, label, _, hint in complex_info.BASIC:
            if key in self.COMPLEX_SHARED:
                continue
            self.complex_entries[key] = self._row(info, r, label, cx.get(key, ""), hint=hint)
            r += 1

        fold = ttk.Frame(body)                       # 단지 정보 아래(평형·결재정보·계좌·업체)는 접어 둔다
        fold.pack(fill="x", padx=10, pady=(6, 4))
        more = ttk.Frame(body)
        head = ttk.Label(fold, cursor="hand2", foreground=ACCENT, font=FONT_B)
        head.pack(side="left")

        def toggle(_e=None, show=None):
            show = not more.winfo_ismapped() if show is None else show
            if show:
                more.pack(fill="x", padx=10, after=fold)
            else:
                more.pack_forget()
            head.config(text=("▼ " if show else "▶ ") + "평형·세대수 · 결재정보 기본값 · 계좌·업체 "
                             + ("(눌러서 접기)" if show else "(눌러서 펼쳐 입력하기)"))
        head.bind("<Button-1>", toggle)
        toggle(show=False)
        self._fold_more = toggle
        types = ttk.LabelFrame(more, text="평형(전용면적 ㎡)과 세대수")
        types.pack(fill="x", pady=4)
        auto = ttk.Frame(types)        # 평형·세대수 옆: WISE 임대조건관리 엑셀로 채우기
        auto.grid(row=0, column=9, rowspan=3, sticky="nw", padx=(16, 8), pady=3)
        self._orange_button(auto, "면적 자동으로 작성하기", self._open_onetouch).pack(anchor="w")
        ttk.Label(auto, foreground="#777", justify="left",
                  text="WISE 임대조건관리 엑셀을\n넣으면 평형(전용면적)·\n세대수를 채웁니다").pack(anchor="w", pady=(4, 0))
        self.type_add_btn = ttk.Button(auto, text="➕ 평형 추가", command=self._add_type)
        self.type_add_btn.pack(anchor="w", pady=(8, 0))
        self.types_box, self.types_auto, self.type_n = types, auto, 0
        for i in range(1, complex_info.type_count(cx) + 1):
            self._add_type_row(cx.get(f"평형{i}", ""), cx.get(f"평형{i}세대수", ""))

        accf = ttk.LabelFrame(more, text="계좌·업체")
        accf.pack(fill="x", pady=4)
        for i, (key, label, _, hint) in enumerate(complex_info.ACCOUNT):
            self.complex_entries[key] = self._row(accf, i, label, cx.get(key, ""), hint=hint)


        acc = ttk.LabelFrame(body, text="계정 (홈넷 로그인에 씁니다)")
        acc.pack(fill="x", padx=10, pady=(8, 4), before=info)     # 계정 바로 아래 단지 정보
        self.tut_acc = acc
        _k, _label, _hint = next(f for f in INFO_FIELDS if f[0] == "담당자")
        self.info_entries["담당자"] = self._row(acc, 0, _label, c.get("담당자", ""), hint=_hint)
        self.info_entries["담당자"].bind("<KeyRelease>", lambda _e: self._refresh())
        self.homnet_id = self._row(acc, 1, "홈넷 아이디(사번)", c.get("homnet_id", ""))
        self.homnet_pw = self._row(acc, 2, "홈넷 비밀번호", c.get("homnet_pw", ""), secret=True)  # 칠 때 한 글자씩 보임
        # VPN 계정 칸은 두지 않는다: VPN(사내망)·홈넷에 먼저 접속·로그인한 뒤 작성한다(값은 늘 빈칸)
        self.vpn_id, self.vpn_pw = ttk.Entry(acc), ttk.Entry(acc)
        ttk.Label(acc, foreground="#c62828", font=FONT_B, justify="left",
                  text="※ 홈넷에 먼저 로그인한 뒤 공문을 작성해 주세요. (사무실 밖에서는 VPN 접속 → 홈넷 로그인)"
                  ).grid(row=3, column=0, columnspan=3, sticky="w", padx=8, pady=(4, 2))
        self.remember = tk.BooleanVar(value=bool(c.get("remember", True)))
        ttk.Checkbutton(acc, text="이 PC에 계정 기억하기 (암호화 저장)",
                        variable=self.remember).grid(row=5, column=1, sticky="w", padx=4, pady=3)
        st = ttk.Frame(acc)
        st.grid(row=6, column=1, columnspan=2, sticky="w", padx=4, pady=(2, 6))
        self.net_status = tk.StringVar(value="● 사내망 연결: 확인 전")
        self.net_label = ttk.Label(st, textvariable=self.net_status, font=FONT_B, foreground="#888")
        self.net_label.pack(side="left")
        ttk.Button(st, text="연결 상태 확인", command=self._check_tunnel).pack(side="left", padx=10)

        doc = ttk.LabelFrame(more, text="결재정보 기본값")
        doc.pack(fill="x", pady=4, before=accf)
        ttk.Label(doc, text="공개여부").grid(row=0, column=0, sticky="e", padx=8, pady=3)
        self.public_type = ttk.Combobox(doc, values=homnet_draft.PUBLIC_TYPES, state="readonly", width=10)
        self.public_type.set(c.get("public_type", "비공개"))
        self.public_type.grid(row=0, column=1, sticky="w", padx=4)
        ttk.Label(doc, text="비공개 호").grid(row=0, column=2, sticky="e", padx=8)
        self.closed = ttk.Entry(doc, width=8)
        self.closed.insert(0, c.get("closed_grades", "6"))
        self.closed.grid(row=0, column=3, sticky="w", padx=4)
        ttk.Label(doc, text="예: 6  (여러 개는 6,5)", foreground="#777").grid(row=0, column=4, sticky="w")
        ttk.Label(doc, text="열람등급").grid(row=1, column=0, sticky="e", padx=8, pady=3)
        self.security = ttk.Combobox(doc, values=list(homnet_draft.SECURITY_GRADES), state="readonly", width=28)
        self.security.set(c.get("security", "1등급[결재선+문서담당자열람]"))
        self.security.grid(row=1, column=1, columnspan=3, sticky="w", padx=4)
        ttk.Label(doc, text="편철(기록물철명)").grid(row=2, column=0, sticky="e", padx=8, pady=3)
        self.binder = ttk.Entry(doc, width=34)
        self.binder.insert(0, c.get("binder", ""))
        self.binder.grid(row=2, column=1, columnspan=3, sticky="w", padx=4)
        ttk.Label(doc, text="비우면 홈넷 기본값 그대로", foreground="#777").grid(row=2, column=4, sticky="w")

    def _add_type_row(self, area: str = "", units: str = "") -> bool:
        """평형 칸 하나(평형N ㎡ · 세대)를 뒤에 붙인다. 한 줄에 3개씩."""
        if self.type_n >= complex_info.TYPE_LIMIT:
            return False
        self.type_n += 1
        i = self.type_n
        rr, cc = (i - 1) // 3, ((i - 1) % 3) * 3
        ttk.Label(self.types_box, text=f"평형{i}").grid(row=rr, column=cc, padx=(8, 2), pady=3)
        box = ttk.Frame(self.types_box)
        box.grid(row=rr, column=cc + 1, padx=2, pady=3)
        for key, unit, val in ((f"평형{i}", "㎡", area), (f"평형{i}세대수", "세대", units)):
            e = ttk.Entry(box, width=8)
            e.insert(0, val or "")
            e.pack(side="left")
            ttk.Label(box, text=unit, foreground="#999").pack(side="left", padx=(1, 6))
            self.complex_entries[key] = e
        self.types_auto.grid_configure(rowspan=max(3, rr + 1))
        if self.type_n >= complex_info.TYPE_LIMIT:
            self.type_add_btn.state(["disabled"])
        return True

    def _add_type(self):
        """[➕ 평형 추가]: 빈 평형 칸을 하나 늘리고 그 칸에 커서를 둔다(값을 넣고 저장하면 남는다)."""
        if not self._add_type_row():
            messagebox.showinfo("평형 추가", f"평형은 {complex_info.TYPE_LIMIT}개까지 넣을 수 있습니다.", parent=self.root)
            return
        self.complex_entries[f"평형{self.type_n}"].focus_set()

    def _open_onetouch(self):
        import onetouch_view
        onetouch_view.open_dialog(self)

    # ---- 단지명: 지사 조직도의 단지 목록에서 고르기(사용자 요청 2026-12-02) ----
    def _complex_items(self) -> list:
        import complex_list
        if getattr(self, "_complex_cache", None) is None:
            self._complex_cache = complex_list.load(paths.data_dir(), os.path.join(paths.bundle_dir(), "assets"))
        return self._complex_cache

    def _complex_suggest(self, info, r):
        """단지명 칸: 글자를 치면 맞는 단지 목록, 고르면 전화번호·임대유형·총세대수를 채운다."""
        import complex_list
        e = self.info_entries["단지명"]
        if not self._complex_items():
            return

        def show(d):
            bits = [d.get("임대유형", ""), f"{d['세대수']}세대" if d.get("세대수") else "", d.get("전화번호", "")]
            return f"{d['단지명']}    {' · '.join(b for b in bits if b)}    ({d.get('지사', '')})"
        self._cx_suggest = ui_kit.Suggest(e, lambda t: complex_list.search(self._complex_items(), t), show,
                                          self._pick_complex, rows=12, width=520)
        for w in info.grid_slaves(row=r, column=2):      # 설명 글자를 '목록 열기' 단추로
            w.configure(foreground=ACCENT, cursor="hand2")
            w.bind("<Button-1>", lambda _e: (e.focus_set(), self._cx_suggest.open(everything=True)))
        e.bind("<Button-1>", lambda _e: e.after(10, lambda: (not e.get().strip())
                                               and self._cx_suggest.open(everything=True)), add="+")

    def _pick_complex(self, d: dict):
        def put(w, v):
            w.delete(0, "end")
            w.insert(0, v)
        put(self.info_entries["단지명"], d["단지명"])
        done = []
        if d.get("전화번호"):
            put(self.info_entries["전화번호"], d["전화번호"])
            done.append(f"전화 {d['전화번호']}")
        rt = d.get("임대유형", "")
        if rt in RENT_TYPES:
            self.info_entries["임대유형"].set(rt)
            done.append(rt)
        if d.get("세대수") and "총세대수" in self.complex_entries:
            put(self.complex_entries["총세대수"], str(d["세대수"]))
            done.append(f"{d['세대수']}세대")
        self._show_derived()
        self._refresh()
        if done:
            self.derived_label.config(text=self.derived_label.cget("text") +
                                      f"\n✓ 조직도에서 채움: {' · '.join(done)} (다르면 고쳐 쓰세요)")
        self.log(f"단지 목록에서 고름: {d['단지명']} — {' · '.join(done) or '채울 값 없음'}")

    def _show_derived(self):
        name = self.info_entries["단지명"].get().strip()
        self.derived_label.config(
            text=f"→ 관리소명: {complex_info.office_name(name)}   ·   단지 약칭: {complex_info.short_name(name)}"
                 f"\n→ 주거행복지원센터: {complex_info.center_name(name)}"
            if name else "→ 관리소명·단지 약칭·주거행복지원센터는 단지명으로 자동으로 만듭니다")

    def _complex_values(self) -> dict:
        """화면의 단지 항목 + 단지명·공급유형에서 만든 값 → settings.json의 complex_info."""
        out = {k: e.get().strip() for k, e in self.complex_entries.items()}
        info = self._info_values()
        name = info.get("단지명", "")
        out["단지명"] = name
        out["관리소명"] = complex_info.office_name(name)
        out["단지약칭"] = complex_info.short_name(name)
        out["주거행복지원센터"] = complex_info.center_name(name)
        out["공급유형"] = info.get("임대유형", "") or (self.cfg.get("complex_info") or {}).get("공급유형", "")
        return out

    def _reset_complex(self):
        if not messagebox.askyesno("단지 항목 비우기", "단지 항목(평형·세대수·계좌·업체 등)을 모두 비울까요?\n"
                                                 "관리소명·단지명·담당자·계정은 그대로 둡니다.\n"
                                                 "(비운 뒤 [저장]을 눌러야 반영됩니다)", parent=self.root):
            return
        d = complex_info.defaults()
        for k, e in self.complex_entries.items():
            e.delete(0, "end")
            e.insert(0, d.get(k, ""))

    def _apply_types(self):
        """단지기본정보의 평형이 바뀌었으면 지금 열어 둔 공문의 형별 체크칸도 바로 바꾼다."""
        for label, e in (getattr(self, "text_widgets", None) or {}).items():
            if not isinstance(e, ChoiceBox) or not e.winfo_exists():
                continue
            new = next((o[label] for o in (d.input_options() for d in e.docs) if label in o), [])
            if new != [o for o, _v in e.vars]:
                e.set_options(new)

    def _save_account(self):
        """[저장]: 저장만 하고 화면은 그대로 둔다(처음 시작할 때만 홈으로 간다)."""
        if not self._save_settings():
            messagebox.showerror("저장", "저장하지 못했습니다. 아래 진행 상황의 글을 확인해 주세요.",
                                 parent=getattr(getattr(self, "tutorial_on", None), "card", None) or self.root)
            return
        self.log("✅ 단지기본정보를 저장했습니다. 모든 서식에 자동으로 들어갑니다.")
        self._refresh()
        win = getattr(self, "_wait_win", None)
        if getattr(self, "_types_for_wait", False) and win is not None and win.winfo_exists() and win._types():
            self._types_for_wait = False          # 예비입주자 관리에서 평형을 넣으러 왔으면 표로 돌아간다
            win.types_saved()
        if self.first_start:
            self._first_saved()

    def _check_tunnel(self):
        import session

        def ok(res):
            alive, reason = res
            if alive:
                self.net_status.set("● 사내망 연결됨")
                self.net_label.config(foreground="#1a7f37")
            else:
                self.net_status.set(f"● 사내망 미연결 ({reason}) — VPN에 접속하고 홈넷에 로그인한 뒤 작성해 주세요")
                self.net_label.config(foreground="#c62828")
        self.run_bg(session.tunnel_alive, ok)

    def _info_values(self) -> dict:
        v = {k: e.get().strip() for k, e in self.info_entries.items()}
        v["관리소"] = complex_info.office_name(v.get("단지명", ""))     # {관리소}: 단지명으로 만든다
        return v

    def _save_settings(self) -> bool:
        if getattr(self, "complex_entries", None):
            self.cfg["complex_info"] = self._complex_values()
            dtpl.set_complex(complex_info.resolve(self.cfg["complex_info"]))
            self._apply_types()
        values = {"vpn_id": self.vpn_id.get(), "vpn_pw": self.vpn_pw.get(),
                  "homnet_id": self.homnet_id.get(), "homnet_pw": self.homnet_pw.get(),
                  "public_type": self.public_type.get(), "closed_grades": self.closed.get().strip(),
                  "security": self.security.get(), "binder": self.binder.get().strip(),
                  "last_template": self.current.file_name if self.current else "",
                  "roster_path": self.roster_path,
                  "complex_info": self.cfg.get("complex_info", {}),
                  "window": self.cfg.get("window", ""),
                  "renewal_months": self.cfg.get("renewal_months", {}),
                  "design": self.cfg.get("design", {}),
                  "quality_xlsx": self.cfg.get("quality_xlsx", ""),
                  "quality_prev_xlsx": self.cfg.get("quality_prev_xlsx", ""),
                  "quality_ledger_year": self.cfg.get("quality_ledger_year"),
                  "quality_my_items": self.cfg.get("quality_my_items", {}),
                  "quality_custom_folder": self.cfg.get("quality_custom_folder", ""),   # 내가 만든 폴더링
                  "quality_check_xlsx": self.cfg.get("quality_check_xlsx", ""),         # 품질평가 체크하기 평가표
                  "file_pws": self.cfg.get("file_pws", []),              # 품질평가 폴더링: 첨부 비밀번호(암호화)
                  "quality_chief": self.cfg.get("quality_chief", ""),    # 품질평가 한글파일: 소장명
                  "wise_complex": self.cfg.get("wise_complex", ""),      # 품질평가 WISE 캡처: 단지코드
                  "wise_basic_complexes": self.cfg.get("wise_basic_complexes"),
                  "quality_app_imported": self.cfg.get("quality_app_imported", False),   # 품질평가서 작성기 설정 가져옴
                  "call_days": self.cfg.get("call_days", 10),             # 자격검증 기록: 소명기간(일)
                  "rent_kind": self.cfg.get("rent_kind", ""),            # 환경 설정 임대유형(영구임대·국민임대)
                  "scan_lock": self.cfg.get("scan_lock", {}),            # 스캔파일 관리(폴더·암호는 암호화)
                  "scan_resident_moved": self.cfg.get("scan_resident_moved", False),   # 상주 모드로 한 번 옮김
                  "권리의무승계": self.cfg.get("권리의무승계", {}),          # 관리소 주소·형별현황·저장 폴더(개인정보 없음)
                  "wise_region": self.cfg.get("wise_region", ""),        # 원터치 자동작성의 WISE 지역본부   # 담당자별 [내 항목 고르기]
                  "quality_extra_xlsx_list": self.cfg.get("quality_extra_xlsx_list")
                  or ([self.cfg["quality_extra_xlsx"]] if self.cfg.get("quality_extra_xlsx") else []),   # 근거 보태기(최대 5개)
                  **self._info_values()}
        ok = True
        try:
            settings_store.save(values, self.remember.get())
        except Exception as ex:
            ok = False
            self.log(f"⚠️ 설정 저장 실패: {ex}")
        if getattr(self, "sidebar", None) is not None:
            self.sidebar.refresh()
        return ok

    # ================= ② 공문 작성 =================
    def _build_tab_write(self):
        tab = ttk.Frame(self.nb)
        self.nb.add(tab, text="  ② 공문 작성  ")

        bottom = ttk.Frame(tab)
        bottom.pack(side="bottom", fill="x", padx=10, pady=8)
        self.auto_btn = self._orange_button(bottom, "홈넷에 자동 작성  ▶", self._create_draft, big=True)
        self.auto_btn.pack(side="right")
        ttk.Button(bottom, text="브라우저로 미리보기", command=self._open_preview).pack(side="right", padx=8)
        ttk.Separator(tab).pack(side="bottom", fill="x")

        pane = ttk.PanedWindow(tab, orient="horizontal")
        pane.pack(fill="both", expand=True, padx=6, pady=6)

        # 서식 목록: 화면에는 띄우지 않는다(서식은 왼쪽 메뉴 [서식 고르기]에서 고른다). 고른 서식 표시용으로만 둔다
        left = ttk.Frame(tab)
        sf = ttk.Frame(left)
        sf.pack(fill="x", padx=6, pady=(6, 2))
        ttk.Label(sf, text="🔍").pack(side="left")
        self.search = tk.StringVar()
        self.search.trace_add("write", lambda *_: self._fill_tree())
        ttk.Entry(sf, textvariable=self.search).pack(side="left", fill="x", expand=True, padx=4)
        tf = ttk.Frame(left)
        tf.pack(fill="both", expand=True, padx=6, pady=6)
        self.tree = ttk.Treeview(tf, show="tree", selectmode="browse")
        self.tree.column("#0", width=int(380 * self.k))   # 서식 이름이 잘리지 않을 만큼
        ysb = ttk.Scrollbar(tf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=ysb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        ysb.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        # 오른쪽: 입력 + 미리보기
        right = ttk.Frame(pane)
        pane.add(right, weight=5)
        # 입력칸이 길어져도(2안·3안 …) 아래 '2. 확인하기'가 밀려나지 않게, 높이를 제한하고 스크롤한다
        box = ttk.LabelFrame(right, text="1. 이름·날짜 넣기")
        box.pack(fill="x", padx=4, pady=(0, 6))
        self.tut_inputs = box
        bg = ttk.Style(self.root).lookup("TFrame", "background") or "#fafafa"
        self.inputs_canvas = cv = tk.Canvas(box, highlightthickness=0, bd=0, bg=bg, height=10)
        sb = ttk.Scrollbar(box, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        cv.pack(side="left", fill="x", expand=True)
        self.inputs_sb = sb
        self.inputs = ttk.Frame(cv)
        # 이름표·입력칸이 좌우로 움직이지 않게(2026-11-20 요청): 여러 열에 걸친 긴 안내 줄(자동: …, 자격검증 기록 …)의
        # 글자 길이가 바뀌면 남는 폭이 이름표 열(0열)에 나눠 들어가 칸 전체가 밀렸다 → 남는 폭은 입력칸 열(1열)이 받고,
        # 이름표 열은 폭을 고정한다
        self.inputs.grid_anchor("nw")
        self.inputs.columnconfigure(0, minsize=int(150 * self.k))
        self.inputs.columnconfigure(1, weight=1)
        win = cv.create_window(0, 0, window=self.inputs, anchor="nw")

        def fit(_e=None):
            need = self.inputs.winfo_reqheight()
            # 본문을 펼쳐 고칠 때는 입력칸을 줄이고, 평소에는 입력칸을 넓게 쓴다
            limit = max(int(180 * self.k), int(right.winfo_height() * (0.55 if self.edit_mode else 0.8)))
            cv.configure(height=min(need, limit), scrollregion=(0, 0, 0, need))
            cv.itemconfigure(win, width=cv.winfo_width())
            if need > limit:
                sb.pack(side="right", fill="y")
            else:
                sb.pack_forget()
                cv.yview_moveto(0)
        self._fit_inputs = fit
        self.inputs.bind("<Configure>", fit)
        cv.bind("<Configure>", lambda _e: cv.itemconfigure(win, width=cv.winfo_width()))
        right.bind("<Configure>", fit, add="+")

        def wheel(e):
            if sb.winfo_ismapped():
                cv.yview_scroll(int(-e.delta / 120), "units")
        cv.bind("<Enter>", lambda _e: cv.bind_all("<MouseWheel>", wheel))
        cv.bind("<Leave>", lambda _e: cv.unbind_all("<MouseWheel>"))

        pv = ttk.LabelFrame(right, text="2. 확인하기")
        pv.pack(fill="x", padx=4)
        self.preview_box = pv
        top = ttk.Frame(pv)
        top.pack(fill="x", padx=6, pady=(6, 2))
        self.title_var = tk.StringVar()
        self.recv_var = tk.StringVar()
        ttk.Label(top, text="제목:", font=FONT_B).grid(row=0, column=0, sticky="nw")
        ttk.Label(top, textvariable=self.title_var, wraplength=int(620 * self.k)).grid(
            row=0, column=1, sticky="w", padx=4)
        ttk.Label(top, text="수신자:", font=FONT_B).grid(row=1, column=0, sticky="nw")
        ttk.Label(top, textvariable=self.recv_var).grid(row=1, column=1, sticky="w", padx=4)
        bar = ttk.Frame(pv)
        bar.pack(fill="x", padx=6, pady=2)
        self.mode_btn = ttk.Button(bar, text="✏ 본문 직접 고치기", command=self._toggle_edit)
        self.mode_btn.pack(side="left")
        self.proof_on = False         # [올바른 문서 만들기]를 누른 뒤에는 넣은 값까지 규칙대로 맞춰 고친다
        self.proof_btn = ttk.Button(bar, text="✔ 올바른 문서 만들기", command=self._proofread)
        self.proof_btn.pack(side="left", padx=(6, 0))
        self.save_btn = ttk.Button(bar, text="고친 내용을 서식에 저장", command=self._save_template)
        self.mode_hint = ttk.Label(bar, foreground="#555", text="")
        self.mode_hint.pack(side="left", padx=8)
        # 한글파일 원본 본문(서식/한글본문)을 쓰는 공문은 KODAS에서 본문을 고쳐도 홈넷에 반영되지 않으므로 버튼을 숨긴다
        self.hangul_hint = ttk.Label(bar, foreground="#555",
                                     text="📄 한글 원본 서식 — 문구는 홈넷 기안 창에서 직접 고치세요")
        # 본문은 [✏ 본문 직접 고치기]를 눌렀을 때만 펼친다
        self.preview = scrolledtext.ScrolledText(pv, wrap="word", font=(ui_kit.FONT, 10), **TEXT_OPTS)
        self.preview.tag_configure("blank", foreground="#c62828", background="#fde8e8")
        self.preview.tag_configure("field", foreground=ACCENT, font=(ui_kit.FONT, 10, "bold"))
        self.preview.tag_configure("table", background="#f1f5fb", foreground="#333")
        self.preview.tag_raise("blank")
        self.warn_var = tk.StringVar()
        self.warn_label = ttk.Label(pv, textvariable=self.warn_var, style="Warn.TLabel",
                                    wraplength=int(700 * self.k), justify="left")
        self.warn_label.pack(fill="x", padx=6, pady=(0, 6))

    def _load_templates(self):
        folder = paths.template_dir()
        self.templates, errors = dtpl.load_all(folder)
        got_dir = os.path.join(folder, dtpl.COLLECTED_DIR)    # 홈넷 대장에서 모아 만든 서식도 목록에 넣는다
        got, got_errors = dtpl.load_all(got_dir) if os.path.isdir(got_dir) else ([], [])
        self.templates += got
        errors += got_errors
        first_dir = os.path.join(folder, dtpl.FIRST_DIR)
        firsts, first_errors = dtpl.load_all(first_dir) if os.path.isdir(first_dir) else ([], [])
        self.first_docs = {x.file_name: x for x in firsts}
        opt_dir = os.path.join(folder, dtpl.OPTION_DIR)
        opts, opt_errors = dtpl.load_all(opt_dir) if os.path.isdir(opt_dir) else ([], [])
        self.option_docs = {x.file_name: x for x in opts}
        # 선택안 이름이 목록의 서식이면(예: 18_갱신계약 체결 촉구안내) 그 서식의 사본을 선택안으로 쓴다.
        # 사본이라 목록에서 그 서식을 따로 고를 때는 선택안으로 취급되지 않는다.
        by_name = {x.file_name: x for x in self.templates}
        for t in self.templates:
            for n in t.options:
                if n not in self.option_docs and n in by_name:
                    self.option_docs[n] = copy.copy(by_name[n])
        for e in errors + first_errors + opt_errors:
            self.log(f"⚠️ 서식을 읽지 못했습니다 — {e}")
        self.log(f"서식 {len(self.templates)}개를 불러왔습니다. ({folder})")
        self._fill_tree()
        last = self.cfg.get("last_template", "")
        mine = [t for t in self.templates if t.area == self.area]
        pick = next((t for t in mine if t.file_name == last), None)
        if pick is None and mine:
            pick = mine[0]
        if pick:
            iid = self.templates.index(pick)
            if self.tree.exists(str(iid)):
                self.tree.selection_set(str(iid))
                self.tree.yview_moveto(0)       # 묶음 제목이 보이도록 맨 위부터
                self.tree.see(str(iid))
        if getattr(self, "landing", None) is not None:
            self.landing.set_counts(self._area_counts())

    def _fill_tree(self):
        q = self.search.get().strip()
        self.tree.delete(*self.tree.get_children())
        # 매월 작성 / 수시 작성 → 구분 폴더 → 서식
        sections = {c: self.tree.insert("", "end", text=label, open=True)
                    for c, label in (("매월", "📅 매월 작성하는 공문"), ("매주", "🗓 매주 작성하는 공문"),
                                     ("수시", "🗂 기타 공문"))}
        groups: dict[tuple[str, str], str] = {}
        for i, t in enumerate(self.templates):
            if t.area != self.area:
                continue
            if q and q not in t.label and q not in t.group and q not in t.title:
                continue
            key = (t.cycle, t.bundle or t.group)     # 묶음(갱신계약·예비입주자 …)이 있으면 묶음으로
            if key not in groups:
                groups[key] = self.tree.insert(sections[t.cycle], "end", text=f"📁 {key[1]}", open=True)
            self.tree.insert(groups[key], "end", iid=str(i), text=self._label(t))
        for sec in sections.values():           # 비어 있는 묶음은 감춘다(검색 결과 등)
            if not self.tree.get_children(sec):
                self.tree.delete(sec)

    def _on_select(self, _=None):
        sel = self.tree.selection()
        if not sel or not sel[0].isdigit():
            return
        t = self.templates[int(sel[0])]
        if t is self.current:
            return
        if self.edit_mode:
            self._toggle_edit()
        self.current = t
        self.proof_on = False
        if self.renewal_attach:            # 다른 서식으로 옮기면 붙임 파일(개인정보 임시 파일)은 뺀다
            pii_guard.remove(self.renewal_attach)
            self.renewal_attach = ""
        self.result_counts = None
        self.extra_receivers = []           # 수신자 2, 3 …은 서식을 옮기면 비운다(저장하지 않음)
        self.result_hs, self.result_dirty = None, False
        self._clear_evict_docs()              # 소명결과 해지 안내문(세대마다)은 그 엑셀과 함께 뺀다
        self._clear_inherit_docs()
        self._set_write_title()
        self._build_inputs()
        self._refresh()

    # ---------- 1안(내부결재) + 2안 ----------
    def _first_doc(self, t: dtpl.Template) -> dtpl.Template | None:
        """서식 머리말 '1안: …'이 가리키는 내부결재 서식(서식\\1안 폴더)."""
        return self.first_docs.get(t.first.strip()) if t.first.strip() else None

    def _docs(self) -> list[dtpl.Template]:
        """이번에 작성할 안 목록.
        - '1안:'이 있으면 [1안 내부결재, 고른 서식]
        - '선택안:'이 있으면 [고른 서식(1안), 체크한 선택안들(2안, 3안 …)]"""
        t = self.current
        first = self._first_doc(t) if self.with_first.get(t.file_name, True) else None
        return ([first] if first is not None else []) + [t] + self._picked_options(t)

    # ---------- 선택안(2안·3안 …) ----------
    def _picked_options(self, t: dtpl.Template) -> list[dtpl.Template]:
        if self._none(t) or t.options_hidden:   # 소명대상 없음·선택안 가림이면 안내문(선택안)을 쓰지 않는다
            return []
        if explain_result.is_result_attach(t.attach_excel):   # 소명결과: 세대마다 만든 해지 안내문
            return [self.option_docs[n] for n in getattr(self, "evict_names", []) + self.inherit_names
                    if n in self.option_docs]
        names = self.option_pick.get(t.file_name)
        if names is None:                       # 처음에는 첫 번째 선택안만 체크(단추로 붙이는 서식은 안 붙임)
            names = [] if t.option_button else t.options[:1]
        return [self.option_docs[n] for n in t.options if n in names and n in self.option_docs]

    def _none(self, t: dtpl.Template) -> bool:
        return bool(t.none_label) and self.none_checked.get(t.file_name, False)

    def _on_none_toggle(self):
        t = self.current
        self.none_checked[t.file_name] = self.none_var.get()
        self._build_inputs(keep=True)
        self._refresh()

    def _on_option_toggle(self):
        t = self.current
        self.option_pick[t.file_name] = [n for n, v in self.option_vars.items() if v.get()]
        self._build_inputs(keep=True)
        self._refresh()

    def _upload_for(self, d: dtpl.Template) -> str:
        """그 안의 수신자 엑셀. 선택안은 안마다 따로, 나머지는 공통 하나."""
        if d.external_receiver:     # 다른 서식에서 고른 엑셀이 이 서식에 쓰이면 안 된다
            return ""
        if d.file_name in self.option_docs and d is self.option_docs[d.file_name]:
            return self.option_uploads.get(d.file_name, "")
        return self.upload_path

    def _build_option_button(self, parent, row: int, t: dtpl.Template) -> int:
        """'선택안버튼:' 서식: 완료처리 엑셀을 올리면 세대수를 넣고, 미갱신 세대가 있으면 선택안(2안)을 붙인다."""
        if explain_result.is_result_attach(t.attach_excel):
            return self._build_evict_option(parent, row, t)
        self._help("[📎 갱신계약 완료처리 엑셀]: WISE 갱신계약완료처리 엑셀(열려 있으면 그 화면 값)을 읽어 "
                   "표의 자동·서면·갱신완료 세대수를 넣고, 갱신완료 세대를 뺀 나머지(미갱신) 세대를 "
                   f"2안 {t.option_button} 수신자로 넣습니다(미갱신 세대가 있을 때만 2안을 붙입니다).")
        picked = [d.file_name for d in self._picked_options(t)]
        bar = tk.Frame(parent, background=UPLOAD_BG, highlightthickness=2, highlightbackground=UPLOAD_LINE,
                       padx=8, pady=6)
        bar.grid(row=row, column=0, columnspan=6, sticky="we", padx=8, pady=(6, 4))
        ttk.Button(bar, text="📎 갱신계약 완료처리 엑셀", style="Accent.TButton",
                   command=self._pick_renewal_done).pack(side="left")
        if self.renewal_src:
            tk.Label(bar, text=f"✅ {os.path.basename(self.renewal_src)}", foreground="#1a7f37",
                     background=UPLOAD_BG, font=FONT_B).pack(side="left", padx=6)
        tk.Label(bar, text="WISE 갱신완료처리에서 엑셀파일 다운받아 넣으세요\n"
                           "(갱신완료세대를 제외한 나머지는 미갱신으로 촉구 안내문 만들어드립니다.)",
                 foreground=UPLOAD_FG, background=UPLOAD_BG, font=FONT_B, justify="left").pack(
            side="left", padx=(10, 0))
        row += 1
        for name in picked:
            doc = self.option_docs[name]
            box = ttk.Frame(parent)
            box.grid(row=row, column=0, columnspan=6, sticky="w", padx=12, pady=(3, 0))
            ttk.Label(box, text=f"{picked.index(name) + 2}안", width=4, foreground=ACCENT,
                      font=FONT_B).pack(side="left")
            ttk.Label(box, text=doc.label.split(". ", 1)[-1], font=FONT_B).pack(side="left")
            row += 1
            sub = tk.Frame(parent, background=UPLOAD_BG, highlightthickness=2, highlightbackground=UPLOAD_LINE,
                           padx=8, pady=4)
            sub.grid(row=row, column=0, columnspan=6, sticky="w", padx=(60, 8), pady=(0, 6))
            tk.Label(sub, text="📎 수신자 엑셀", font=FONT_B, foreground=UPLOAD_FG,
                     background=UPLOAD_BG).pack(side="left")
            ttk.Button(sub, text="📎 고르기", style="Accent.TButton",
                       command=lambda n=name: self._pick_option_upload(n)).pack(side="left", padx=6)
            path = self.option_uploads.get(name, "")
            if path:
                n = self.option_counts.get(name)
                tk.Label(sub, text=f"✅ {os.path.basename(path)}" + (f" ({n}세대)" if n is not None else ""),
                         foreground="#1a7f37", background=UPLOAD_BG, font=FONT_B).pack(side="left")
            else:
                tk.Label(sub, text="⚠ 완료처리 엑셀을 올리거나 수신자 엑셀을 골라 주세요", foreground="#b45309",
                         background=UPLOAD_BG, font=FONT_B).pack(side="left")
            row += 1
        return row

    def _build_evict_option(self, parent, row: int, t: dtpl.Template) -> int:
        """14번 소명결과: 퇴거대상 세대마다 해지·자진명도 안내문 한 장씩(2안, 3안 …), 수신자는 그 세대 하나."""
        self._help("해지·자진명도 안내: 소명결과 엑셀의 주택소유 Y · 소득 150% 초과 · 총자산 초과 · 자동차 초과 세대마다 "
                   "안내문을 한 장씩 만들고 그 세대('동 호 입주자 귀하')만 수신자로 넣습니다. 없으면 1안만 작성합니다.")
        picked = self._picked_options(t)
        if not any(d.file_name in self.evict_names for d in picked):
            msg = ("퇴거대상 세대가 없어 1안만 작성합니다" if self.result_counts is not None
                   else "소명결과 엑셀을 넣으면 퇴거대상 세대마다 해지·자진명도 안내문(2안부터)을 붙입니다")
            ttk.Label(parent, text="해지 안내 없음 — " + msg, foreground=UPLOAD_FG, font=FONT_B).grid(
                row=row, column=0, columnspan=6, sticky="w", padx=12, pady=(3, 4))
            row += 1
        for i, doc in enumerate(picked):
            box = ttk.Frame(parent)
            box.grid(row=row, column=0, columnspan=6, sticky="w", padx=12, pady=(2, 2))
            ttk.Label(box, text=f"{i + 2}안", width=4, foreground=ACCENT, font=FONT_B).pack(side="left")
            ttk.Label(box, text=doc.title, font=FONT_B).pack(side="left")
            ttk.Label(box, text=f"  ✅ {getattr(doc, 'evict_unit', '')} 입주자", foreground="#1a7f37",
                      font=FONT_B).pack(side="left")
            if doc.file_name in self.inherit_names:
                due = doc.extra_values.get(dtpl.RECORD_PREFIX + "처분기한", "")
                if due:
                    ttk.Label(box, text=f"  · 제출기한 {due}", foreground=ui_kit.SUB, font=FONT).pack(side="left")
                ttk.Button(box, text="✕ 빼기", command=lambda n=doc.file_name: self._drop_inherit(n)).pack(
                    side="left", padx=(8, 0))
            row += 1
        return row

    INHERIT_DOC = "11_"
    UNFIT_DOCS = (("주택소유", "8_"), ("소득·총자산", "9_"), ("자동차", "10_"))    # 부적격 사유 → 해지 안내 선택안

    def _build_manual_adds(self, f, r: int) -> int:
        """소명결과(차수 밑): [상속주택 처분유예 안내] · [부적격자 계약만료 통보] — 누르면 옆에 동호수, 넣으면 그 세대 안 하나."""
        # 상속주택 처분유예 안내
        bar = ttk.Frame(f)
        bar.grid(row=r, column=0, columnspan=6, sticky="w", padx=(60, 8), pady=(2, 2))
        ttk.Button(bar, text="＋ 상속주택 처분유예 안내", style="Accent.TButton", width=24,
                   command=lambda: self._open_manual("상속")).pack(side="left")
        if self.inherit_open == "상속":
            ttk.Label(bar, text="  동호수", font=FONT_B).pack(side="left")
            var = tk.StringVar()
            ent = ttk.Entry(bar, textvariable=var, width=14, font=FONT)
            ent.pack(side="left", padx=(6, 4))
            ent.bind("<Return>", lambda _e: self._add_inherit(var.get()))
            ttk.Button(bar, text="넣기", command=lambda: self._add_inherit(var.get())).pack(side="left")
            ttk.Label(bar, text="  예: 303동 1106호 · 제출기한은 오늘부터 3개월", foreground=SUB, font=FONT).pack(side="left")
            ent.after(50, ent.focus_set)
        r += 1
        # 부적격자 계약만료 통보: 소명결과 엑셀의 부적격 세대(유주택 빼고)를 고른다 → 고른 세대 퇴거안내, 나머지 유예
        bar = ttk.Frame(f)
        bar.grid(row=r, column=0, columnspan=6, sticky="w", padx=(60, 8), pady=(2, 2))
        ttk.Button(bar, text="＋ 부적격자 계약만료 통보", style="Accent.TButton", width=24,
                   command=lambda: self._open_manual("부적격")).pack(side="left")
        hs = self.result_hs
        if hs is None:
            ttk.Label(bar, text="  붙임 엑셀(소명결과)을 넣으면 부적격 세대가 여기에 나옵니다", foreground=SUB,
                      font=FONT).pack(side="left")
        else:
            unfit = explain_result.unfit_list(hs)
            houses = sum(h.house_own for h in hs)
            ttk.Label(bar, text=f"  부적격 {len(unfit)}세대 · 고른 세대 = 2회차 초과 퇴거안내, 나머지 = 최초1회 퇴거유예"
                                + (f" · 유주택 {houses}세대는 언제나 퇴거안내" if houses else ""),
                      foreground=SUB, font=FONT).pack(side="left")
            if self.inherit_open == "부적격":
                for h in unfit:
                    r += 1
                    v = tk.BooleanVar(value=h.evict)
                    ttk.Checkbutton(f, variable=v, text=f"{h.dong}동 {h.ho}호 · " + ", ".join(h.evict_reasons),
                                    command=lambda h=h, v=v: self._pick_unfit(h, v.get())).grid(
                        row=r, column=0, columnspan=6, sticky="w", padx=(90, 8))
                if not unfit:
                    r += 1
                    ttk.Label(f, text="고를 부적격 세대가 없습니다(유주택 빼고).", foreground=SUB, font=FONT).grid(
                        row=r, column=0, columnspan=6, sticky="w", padx=(90, 8))
        r += 1
        return r

    def _pick_unfit(self, h, on: bool):
        """부적격 세대를 고르거나 뺌 → 퇴거안내(해지 안내문 안)·공문 표 퇴거/유예·붙임 비고가 바뀐다."""
        h.evict = on
        self.result_counts = explain_result.counts(self.result_hs)
        self.result_dirty = True
        self.log(f"  · {h.dong}동 {h.ho}호: " + ("퇴거안내(2회차 초과)" if on else "최초1회 퇴거유예"))
        self._set_evict_option(self.current, self.result_hs)      # 안을 다시 만들고 화면도 다시 그린다
        self._refresh()

    def _result_attach_ready(self) -> bool:
        """고른 부적격 세대가 바뀌었으면 붙임 엑셀 비고를 다시 쓴다(퇴거안내/퇴거유예)."""
        if not (self.result_dirty and self.result_hs is not None and self.result_src):
            return True
        evict = {explain_result.key(h) for h in self.result_hs if h.evict}
        try:
            self.log("붙임 엑셀 비고를 고른 세대에 맞게 다시 씁니다…")
            new, c, hs = explain_result.make(self.result_src, pii_guard.temp_dir(),
                                             self.current.attach_excel, evict=evict)
        except Exception as ex:
            messagebox.showerror("붙임 엑셀", f"붙임 엑셀 비고를 다시 쓰지 못했습니다.\n\n이유: {attach_fix(ex)}",
                                 parent=self.root)
            return False
        if new != self.renewal_attach:
            pii_guard.remove(self.renewal_attach)
        self.renewal_attach, self.result_dirty = new, False
        self._show_renewal_attach()
        return True

    def _open_manual(self, kind: str):
        self.inherit_open = "" if self.inherit_open == kind else kind
        self._build_inputs(keep=True)

    @staticmethod
    def _add_months(d: dt.date, n: int) -> dt.date:
        y, m = divmod(d.month - 1 + n, 12)
        y, m = d.year + y, m + 1
        last = (dt.date(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1)).day
        return dt.date(y, m, min(d.day, last))

    def _add_inherit(self, text: str, kind: str = "상속", why: str = ""):
        """동호수 세대에 안내문 한 장(선택안 사본, 수신자 = 그 세대).
        상속: 상속주택 처분유예기간 소명 안내(제출기한 = 작성일 + 3개월). 부적격: 사유별 계약해지·자진명도 안내."""
        title = "상속주택 처분유예 안내" if kind == "상속" else "부적격자 계약만료 통보"
        m = re.search(r"(\d+)\D+(\d+)", text or "")
        if not m:
            messagebox.showinfo(title, "동호수를 적어 주세요. (예: 303동 1106호 또는 303-1106)", parent=self.root)
            return
        dong, ho = m.group(1), m.group(2)
        head = self.INHERIT_DOC if kind == "상속" else dict(self.UNFIT_DOCS).get(why, "8_")
        base = next((d for n, d in self.option_docs.items() if n.startswith(head) and " (" not in n
                     and d is not None and not n[len(head):len(head) + 1].isdigit()), None)
        if base is None:
            messagebox.showerror(title, f"선택안 폴더에 '{head}…' 서식이 없습니다.", parent=self.root)
            return
        unit = f"{dong}동 {ho}호"
        prefix = self._complex_values().get("단지명", "") or self._complex_values().get("단지약칭", "")   # 수신자: 광주양림2 203동 201호 입주자 귀하
        who = [explain_list.Household(no="1", name="입주자", dong=dong, ho=ho)]
        pii_guard.check_upload([p.receiver(prefix) for p in who])
        doc = copy.copy(base)
        doc.path = os.path.join(os.path.dirname(base.path), f"{base.file_name} ({dong}-{ho}).txt")
        name = doc.file_name
        if name in self.inherit_names:
            self.log(f"  · {unit} {title}는 이미 넣었습니다")
            return
        doc.evict_unit = unit
        if kind == "상속":
            due = self._add_months(dt.date.today(), 3)
            doc.extra_values = {dtpl.RECORD_PREFIX + "처분기한": dtpl.fmt_date(due, "일요일")}
            note = f"제출기한 {dtpl.fmt_date(due, '일요일')}"
        else:
            doc.extra_values = {}
            note = f"사유 {why}"
        self.option_docs[name] = doc
        self.explain_fill[name] = (who, prefix)
        self.option_uploads[name] = self._explain_file(name)
        self.option_counts[name] = 1
        self.inherit_names.append(name)
        self.inherit_open = ""
        self.log(f"  · {title}: {unit} 입주자, {note}")
        self._build_inputs(keep=True)
        self._refresh()

    def _drop_inherit(self, name: str):
        self._drop_explain_file(name)
        for d in (self.option_uploads, self.option_counts, self.option_docs):
            d.pop(name, None)
        if name in self.inherit_names:
            self.inherit_names.remove(name)
        self._build_inputs(keep=True)
        self._refresh()

    def _clear_inherit_docs(self):
        for n in list(self.inherit_names):
            self._drop_explain_file(n)
            for d in (self.option_uploads, self.option_counts, self.option_docs):
                d.pop(n, None)
        self.inherit_names = []
        self.inherit_open = ""

    EVICT_KIND_DOC = {"주택": "8_", "소득총자산": "9_", "자동차": "10_"}

    def _clear_evict_docs(self):
        """소명결과 해지 안내문(세대마다 만든 안)과 그 수신자 임시 파일을 뺀다."""
        for n in getattr(self, "evict_names", []):
            self._drop_explain_file(n)
            self.option_uploads.pop(n, None)
            self.option_counts.pop(n, None)
            self.option_docs.pop(n, None)
        self.evict_names = []

    def _set_evict_option(self, t: dtpl.Template, hs: list) -> str:
        """퇴거대상 세대마다 해지 안내문 한 장(선택안 사본, 수신자 = 그 세대). 돌려주는 값: 안내 글."""
        self._clear_evict_docs()
        prefix = self._complex_values().get("단지명", "") or self._complex_values().get("단지약칭", "")
        targets = explain_result.evict_targets(hs)
        made = []
        for h in targets:
            base_name = next((n for n in t.options if n.startswith(self.EVICT_KIND_DOC[h.evict_kind])), "")
            base = self.option_docs.get(base_name)
            if base is None:
                continue
            who = [explain_list.Household(no=h.no, name="입주자", dong=h.dong, ho=h.ho)]
            pii_guard.check_upload([p.receiver(prefix) for p in who])   # 주민번호·전화번호가 섞이면 멈춘다
            doc = copy.copy(base)
            unit = f"{h.dong}동 {h.ho}호"
            doc.path = os.path.join(os.path.dirname(base.path), f"{base.file_name} ({h.dong}-{h.ho}).txt")
            doc.evict_unit = unit
            doc.extra_values = {dtpl.RECORD_PREFIX + "초과내용": h.over_text()}
            name = doc.file_name
            self.option_docs[name] = doc
            self.explain_fill[name] = (who, prefix)        # 명단은 메모리에만, 파일은 올리기 직전에 임시로
            self.option_uploads[name] = self._explain_file(name)
            self.option_counts[name] = 1
            self.evict_names.append(name)
            made.append(f"{unit}: {base.title}")
        self._build_inputs(keep=True)
        if not made:
            return "\n\n퇴거대상 세대가 없어 1안만 작성합니다."
        self.log(f"  · 해지·자진명도 안내 {len(made)}장(세대마다 한 장): " + " / ".join(made))
        return (f"\n\n퇴거대상 {len(made)}세대 — 세대마다 해지·자진명도 안내문을 한 장씩(2안부터) 붙였습니다.\n"
                + "\n".join(f"  {i + 2}안 {m}" for i, m in enumerate(made)))

    def _pick_renewal_done(self):
        """갱신계약 완료처리 엑셀 → 표 세대수(자동·서면·갱신완료) + 미갱신(갱신완료 외) 세대를 2안 수신자로."""
        t = self.current
        path = ""
        opened = [p for p in explain_list.open_workbooks() if renewal_done.is_renewal_done(p)]
        if opened and messagebox.askyesno(
                "갱신계약 완료처리 엑셀", f"지금 엑셀에 열려 있는\n  {os.path.basename(opened[0])}\n"
                "을(를) 쓸까요? (저장하지 않은 값까지 그대로 읽습니다)\n\n[아니요]를 누르면 파일을 직접 고릅니다.",
                parent=self.root):
            path = opened[0]
        if not path:
            path = filedialog.askopenfilename(
                title="갱신계약 완료처리 엑셀 고르기", parent=self.root,
                initialdir=os.path.dirname(self.renewal_src or self.upload_path) or os.path.expanduser("~\\Desktop"),
                filetypes=[("엑셀", "*.xlsx *.xlsm *.xls *.csv"), ("모든 파일", "*.*")])
        if not path:
            return
        try:
            rows, live = renewal_done.load(path)
        except Exception as ex:
            messagebox.showerror("갱신계약 완료처리 엑셀", f"엑셀을 읽지 못했습니다.\n{ex}", parent=self.root)
            return
        who = renewal_done.pending(rows)
        prefix = self._complex_values().get("단지약칭", "")
        try:                                    # 개인정보 원칙: 올릴 명단에 주민번호·전화번호가 있으면 멈춘다
            pii_guard.check_upload([p.receiver(prefix) for p in who])
        except pii_guard.PrivacyStop as ex:
            messagebox.showerror("개인정보 보호 — 작업 중지", str(ex), parent=self.root)
            return
        name = next((n for n in t.options if n in self.option_docs), "")
        if name:
            self._drop_explain_file(name)
            if who:
                self.explain_fill[name] = (who, prefix)    # 명단은 메모리에만, 파일은 올리기 직전에 임시로
                self.option_uploads[name] = self._explain_file(name)
                self.option_counts[name] = len(who)
                self.option_pick[t.file_name] = [name]
            else:
                self.option_uploads.pop(name, None)
                self.option_counts.pop(name, None)
                self.option_pick[t.file_name] = []
        self.renewal_src = path
        cnt = renewal_done.counts(rows)
        self._build_inputs(keep=True)
        for label, v in cnt.items():                 # 표 입력칸: 자동 · 서면 · 갱신완료
            e = getattr(self, "text_widgets", {}).get(label)
            if e is not None:
                e.delete(0, "end")
                e.insert(0, v)
        self._refresh()
        units = ", ".join(f"{h.dong}-{h.ho}" for h in who) or "없음"
        msg = (f"전체 {len(rows)}세대 — 자동 {cnt['자동']} · 서면 {cnt['서면']} · 갱신완료 {cnt['갱신완료']}\n"
               f"미갱신(갱신완료 외) {len(who)}세대: {units}")
        self.log(f"갱신계약 완료처리 엑셀{'(열린 엑셀 화면 값)' if live else ''}: {path}")
        self.log("  · " + msg.replace("\n", " / "))
        messagebox.showinfo("갱신계약 완료처리 엑셀", msg + ("\n\n미갱신 세대를 2안 촉구 안내문 수신자로 넣었습니다."
                                                       if who else "\n\n미갱신 세대가 없어 2안은 붙이지 않았습니다."),
                            parent=self.root)

    def _build_option_rows(self, parent, row: int, t: dtpl.Template) -> int:
        """체크박스(2안·3안 …)와 안마다 수신자 엑셀 고르기."""
        if t.option_button:
            return self._build_option_button(parent, row, t)
        self._help("함께 작성할 소명 안내문: 체크한 순서대로 2안, 3안 …이 되고, "
                   "안마다 [📎 고르기]로 고른 엑셀 명단이 그 안의 수신자가 됩니다.\n"
                   "[📎 소명대상 엑셀 올리기]: 홈넷 소명대상 엑셀(주택·소득·총자산·자동차 '소명대상' 칸이 1인 세대)을 "
                   "한 번 올리면 주택소유 안내문·소득·자산 안내문에 수신자를 나눠 넣습니다. "
                   "주택과 소득·자산을 함께 초과한 세대는 두 안내문에 1건씩 들어갑니다.")
        if any(explain_list.kind_of(n) for n in t.options):
            # 색 넣은 줄: 소명대상 엑셀 하나로 안내문마다 수신자를 나눠 넣는다(어디서 받는지 설명 함께)
            bar = tk.Frame(parent, background=UPLOAD_BG, highlightthickness=2, highlightbackground=UPLOAD_LINE,
                           padx=8, pady=6)
            bar.grid(row=row, column=0, columnspan=6, sticky="we", padx=8, pady=(6, 4))
            ttk.Button(bar, text="📎 소명대상 엑셀 올리기", style="Accent.TButton",
                       command=self._pick_explain_list).pack(side="left")
            if self.explain_src:
                tk.Label(bar, text=f"✅ {os.path.basename(self.explain_src)}", foreground="#1a7f37",
                         background=UPLOAD_BG, font=FONT_B).pack(side="left", padx=6)
            tk.Label(bar, text="WISE 자격검색소명관리 > 소명접수 > 엑셀받아서 첨부\n"
                               + ("(소명대상 세대수를 표에 넣습니다)" if t.options_hidden else "(안내문별 수신자 자동)"),
                     foreground=UPLOAD_FG, background=UPLOAD_BG, font=FONT_B, justify="left").pack(
                side="left", padx=(10, 0))
            row += 1
        if t.options_hidden:      # 함께 작성할 소명 안내문은 가려 둔다(서식 머리말 '선택안가림: 예')
            return row
        head = ttk.Frame(parent)
        head.grid(row=row, column=0, columnspan=6, sticky="we", padx=8, pady=(6, 2))
        ttk.Label(head, text="함께 작성할 소명 안내문", font=FONT_B).pack(side="left")
        row += 1
        picked = [d.file_name for d in self._picked_options(t)]
        none = self._none(t)
        self.option_vars = {}
        for i, name in enumerate(t.options):
            doc = self.option_docs.get(name)
            v = tk.BooleanVar(value=name in picked)
            self.option_vars[name] = v
            # 첫 줄: 안 번호 + 체크박스(안내문 이름)
            box = ttk.Frame(parent)
            box.grid(row=row, column=0, columnspan=6, sticky="w", padx=12, pady=(3, 0))
            no = f"{picked.index(name) + 2}안" if name in picked else "　　"
            ttk.Label(box, text=no, width=4, foreground=ACCENT, font=FONT_B).pack(side="left")
            cb = ttk.Checkbutton(box, variable=v, command=self._on_option_toggle,
                                 text=doc.label.split(". ", 1)[-1] if doc else f"(서식 없음: {name})")
            cb.pack(side="left")
            if doc is None or none:
                cb.state(["disabled"])
            row += 1
            if name not in picked:
                continue
            # 둘째 줄: 이 안의 수신자 엑셀 (줄을 나눠 창이 좁아도 버튼이 잘리지 않게)
            sub = tk.Frame(parent, background=UPLOAD_BG, highlightthickness=2, highlightbackground=UPLOAD_LINE,
                           padx=8, pady=4)
            sub.grid(row=row, column=0, columnspan=6, sticky="w", padx=(60, 8), pady=(0, 6))
            tk.Label(sub, text="📎 수신자 엑셀", font=FONT_B, foreground=UPLOAD_FG,
                     background=UPLOAD_BG).pack(side="left")
            ttk.Button(sub, text="📎 고르기", style="Accent.TButton",
                       command=lambda n=name: self._pick_option_upload(n)).pack(side="left", padx=6)
            path = self.option_uploads.get(name, "")
            if path:
                n = self.option_counts.get(name)
                tk.Label(sub, text=f"✅ {os.path.basename(path)}" + (f" ({n}세대)" if n is not None else ""),
                         foreground="#1a7f37", background=UPLOAD_BG, font=FONT_B).pack(side="left")
                ttk.Button(sub, text="빼기", command=lambda n=name: self._set_option_upload(n, "")).pack(
                    side="left", padx=4)
            else:
                tk.Label(sub, text="⚠ 아직 안 골랐습니다", foreground="#b45309", background=UPLOAD_BG,
                         font=FONT_B).pack(side="left")
            row += 1
        return row

    def _pick_explain_list(self):
        """소명대상 엑셀(주택·소득·총자산·자동차 '소명대상' 칸) → 안내문마다 수신자 엑셀을 만들어 넣는다.
        엑셀에 열려 있는 소명대상 파일이 있으면 그것(저장 안 한 값까지)을 먼저 권한다."""
        t = self.current
        if self._none(t):
            messagebox.showinfo("소명대상 없음", "'소명대상 없음'을 풀어야 소명 안내문을 함께 작성합니다.",
                                parent=self.root)
            return
        path = ""
        opened = [p for p in explain_list.open_workbooks() if explain_list.is_explain_list(p)]
        if opened and messagebox.askyesno(
                "소명대상 엑셀", f"지금 엑셀에 열려 있는\n  {os.path.basename(opened[0])}\n"
                "을(를) 쓸까요? (저장하지 않은 값까지 그대로 읽습니다)\n\n[아니요]를 누르면 파일을 직접 고릅니다.",
                parent=self.root):
            path = opened[0]
        if not path:
            path = filedialog.askopenfilename(
                title="소명대상 엑셀 고르기 (주택·소득·총자산·자동차 소명대상 칸)", parent=self.root,
                initialdir=os.path.dirname(self.explain_src or self.upload_path) or os.path.expanduser("~\\Desktop"),
                filetypes=[("엑셀", "*.xlsx *.xlsm *.xls *.csv"), ("모든 파일", "*.*")])
        if not path:
            return
        try:
            people, live = explain_list.load(path)
        except Exception as ex:
            messagebox.showerror("소명대상 엑셀", f"엑셀을 읽지 못했습니다.\n{ex}", parent=self.root)
            return
        if t.options_hidden:     # 안내문은 가려 두었으므로 표 세대수만 넣는다(수신자 파일은 만들지 않음)
            self.explain_src, self.explain_people = path, people
            house = sum("주택" in p.flags for p in people)
            money = sum(bool(p.flags & set(explain_list.MONEY)) for p in people)
            self.log(f"소명대상 엑셀{'(열린 엑셀 화면 값)' if live else ''}: {path} — {len(people)}세대 "
                     f"(주택 {house}, 소득·자산 {money})")
            self._build_inputs(keep=True)
            self._refresh()
            messagebox.showinfo("소명대상 엑셀", f"소명대상 세대수를 표에 넣었습니다.\n\n주택소유 {house}세대 · "
                                             f"소득·자산 {money}세대", parent=self.root)
            return
        plan = explain_list.assign(t.options, [d.file_name for d in self._picked_options(t)],
                                   set(self.option_docs), people)
        prefix = self._complex_values().get("단지약칭", "")
        try:                                    # 개인정보 원칙: 올릴 명단에 주민번호·전화번호가 있으면 멈춘다
            pii_guard.check_upload([p.receiver(prefix) for p in people])
        except pii_guard.PrivacyStop as ex:
            messagebox.showerror("개인정보 보호 — 작업 중지", str(ex), parent=self.root)
            return
        lines = []
        for name, who in plan["fill"].items():
            self._drop_explain_file(name)
            if not who:
                self.option_uploads.pop(name, None)
                self.option_counts.pop(name, None)
                continue
            self.explain_fill[name] = (who, prefix)       # 명단은 메모리에만, 파일은 올리기 직전에 임시로
            self.option_uploads[name] = self._explain_file(name)
            self.option_counts[name] = len(who)
            lines.append(f"{name.split('_', 1)[-1]}: {len(who)}세대 ({explain_list.nums(who)})")
        self.option_pick[t.file_name] = plan["pick"]
        self.explain_src = path
        self.explain_people = people                 # 내부결재 표의 소명대상·소명제외 세대수
        none =[p for p in people if not p.flags]
        self.log(f"소명대상 엑셀{'(열린 엑셀 화면 값)' if live else ''}: {path} — {len(people)}세대")
        for s in lines:
            self.log("  · " + s)
        if none:
            self.log(f"  · 소명대상 칸이 모두 0인 세대: {explain_list.nums(none)} (넣지 않음)")
        self._build_inputs(keep=True)
        self._refresh()
        messagebox.showinfo("소명대상 엑셀", "안내문마다 수신자를 넣었습니다.\n\n" + "\n".join(lines)
                            + ("\n\n주택과 소득·자산을 함께 초과한 세대는 두 안내문에 1건씩 들어갑니다." if lines
                               else "소명대상(1)인 세대가 없습니다."), parent=self.root)

    def _explain_file(self, name: str) -> str:
        """그 안내문의 수신자 엑셀을 임시 폴더에 (다시) 만든다. 홈넷에 올린 뒤 바로 지운다."""
        who, prefix = self.explain_fill[name]
        safe = re.sub(r'[\\/:*?"<>|]', "_", name)
        return explain_list.write_upload(who, os.path.join(pii_guard.temp_dir(), f"{safe}.xlsx"), prefix)

    def _drop_explain_file(self, name: str):
        if name in self.explain_fill:
            pii_guard.remove(self.option_uploads.get(name, ""))
            self.explain_fill.pop(name, None)

    def _explain_files_ready(self):
        """올리기 직전: 지워진 소명 수신자 엑셀을 메모리의 명단으로 다시 만든다."""
        for name in self.explain_fill:
            if not os.path.isfile(self.option_uploads.get(name, "")):
                self.option_uploads[name] = self._explain_file(name)

    def _explain_files_done(self):
        """홈넷에 올린 뒤(성공·실패 모두): 임시 수신자 엑셀을 바로 지운다."""
        for name in self.explain_fill:
            pii_guard.remove(self.option_uploads.get(name, ""))

    def _pick_option_upload(self, name: str):
        path = filedialog.askopenfilename(
            title="이 안의 수신자 엑셀 고르기", parent=self.root,
            initialdir=os.path.dirname(self.option_uploads.get(name) or self.upload_path or self.roster_path)
            or os.path.expanduser("~\\Desktop"),
            filetypes=[("엑셀", "*.xlsx *.xls *.csv"), ("모든 파일", "*.*")])
        if path:
            self._set_option_upload(name, path)

    def _set_option_upload(self, name: str, path: str):
        self._drop_explain_file(name)
        if path:
            try:                                  # 개인정보 원칙: 주민번호·전화번호가 섞인 명단은 받지 않는다
                pii_guard.check_upload(roster.upload_names(path))
            except pii_guard.PrivacyStop as ex:
                messagebox.showerror("개인정보 보호 — 작업 중지", str(ex), parent=self.root)
                return
            except Exception:
                pass
            self.option_uploads[name] = path
            try:
                self.option_counts[name] = roster.count_upload(path)
            except Exception as ex:
                self.option_counts[name] = None
                self.log(f"⚠️ 수신자 엑셀의 인원을 세지 못했습니다 — {ex}")
            self.log(f"수신자 엑셀({name}): {path}")
        else:
            self.option_uploads.pop(name, None)
            self.option_counts.pop(name, None)
        self._build_inputs(keep=True)
        self._refresh()

    def _on_first_toggle(self):
        self.with_first[self.current.file_name] = self.first_var.get()
        self._build_inputs(keep=True)
        self._refresh()

    def _build_inputs(self, keep: bool = False):
        old_values, old_dates = self._values() if keep else ({}, {})
        for w in self.inputs.winfo_children():
            w.destroy()
        t = self.current
        f = self.inputs
        r = 0
        self.name_entry = self.addr_entry = None
        self.auto_label = None
        self.required = []      # (이름표, 입력칸) — 꼭 넣어야 하는 칸. 비어 있으면 이름표가 빨갛다
        self.help_lines = []    # 화면에 쓰지 않고 [ⓘ 도움말]에 모아 보여 줄 설명
        self._help("빨간 * 표시 칸은 꼭 넣어야 합니다.")

        # 맨 위 따로 한 줄: 소명대상 없음 — 체크하면 안내문(선택안)을 모두 빼고 1안 제목 끝에 표시한다
        if t.none_label:
            none = self._none(t)
            bar = tk.Frame(f, bg=SELECT_BG if none else "#fbf6f2", highlightthickness=1,
                           highlightbackground=ORANGE if none else LINE)
            bar.grid(row=r, column=0, columnspan=6, sticky="we", padx=8, pady=(6, 6))
            self.none_var = tk.BooleanVar(value=none)
            tk.Checkbutton(bar, variable=self.none_var, command=self._on_none_toggle, text=t.none_label,
                           bg=bar["bg"], activebackground=bar["bg"], fg=BROWN, selectcolor="white",
                           font=FONT_B, bd=0, highlightthickness=0, cursor="hand2").pack(side="left", padx=10, pady=6)
            self._help(f"[{t.none_label}]: 이번 달 소명할 세대가 없으면 체크하세요. "
                       f"안내문 없이 1안만 작성하고, 1안 제목 끝에 '{t.none_label}'을 붙입니다.")
            r += 1

        if t.receiver_convert == "갱신대상생성":     # 맨 위: WISE 갱신대상 엑셀 → 수신자·갱신월
            r = self._build_renewal_target_row(f, r)
        elif t.attach_excel:                         # 맨 위: 엑셀 → 암호 건 붙임 파일(1안 첨부)
            r = self._build_attach_excel_row(f, r, t.attach_excel)
        if t.attach_hwp:                             # 날짜를 채운 한글 안내문도 첨부파일로
            r = self._build_attach_hwp_row(f, r, renewal_notice.file_name(t.attach_hwp))

        # '1안:'이 있는 서식은 내부결재 1안 + 이 서식 2안으로 한 번에 작성한다. 예: 갱신계약 안내
        first = self._first_doc(t)
        if t.first.strip():
            self.first_var = tk.BooleanVar(value=self.with_first.get(t.file_name, True) and first is not None)
            cb = ttk.Checkbutton(f, variable=self.first_var, command=self._on_first_toggle,
                                 text=f"1안 내부결재 함께 작성 — {t.first if first else '(1안 서식 없음: ' + t.first + ')'}")
            cb.grid(row=r, column=0, columnspan=5, sticky="w", padx=8, pady=4)
            if first is None:
                cb.state(["disabled"])
            r += 1

        if t.memo:
            self._help(f"📝 {t.memo}")

        if t.options:      # 2안·3안 …으로 붙일 선택안 고르기
            r = self._build_option_rows(f, r, t)

        docs = self._docs()
        uses = lambda key: any(d.uses(key) for d in docs)   # noqa: E731
        sender = next((d for d in docs if not d.internal), t)
        # 받는 분에게 보내는 안이 모두 수신자 엑셀로 가면 이름·동호 칸은 필요 없다(엑셀의 수신자에게 간다)
        person = lambda d: d.uses("이름") or d.uses("주소")   # noqa: E731
        to_people = [d for d in docs if not d.internal and person(d)]
        by_excel = (bool(to_people) and all(self._upload_for(d) for d in to_people)
                    and not any(d.internal and person(d) for d in docs))
        if by_excel and (uses("이름") or uses("주소")):
            ttk.Label(f, text="📎 수신자 엑셀로 보내므로 받는 분 이름·동호는 넣지 않습니다",
                      foreground="#1a7f37").grid(row=r, column=0, columnspan=6, sticky="w", padx=8, pady=4)
            r += 1
        self.name_row = None
        if uses("이름") and not by_excel:
            self.name_row = r
            label = sender.name_hint or ("받는 분 이름" if not sender.internal else "이름")
            if sender.multi_receiver:
                label = "수신자 1"
            lb = ttk.Label(f, text="* " + label, font=FONT_B)
            lb.grid(row=r, column=0, sticky="e", padx=8, pady=4)
            side = ttk.Frame(f)
            side.grid(row=r, column=1, columnspan=5, sticky="w", padx=4)
            self.name_entry = ttk.Entry(side, width=30)
            self.required.append((lb, self.name_entry))
            self.name_entry.pack(side="left")
            self.name_entry.insert(0, old_values.get("이름", ""))
            self.name_entry.bind("<KeyRelease>", lambda _e: self._refresh())
            if sender.multi_receiver:
                self._build_extra_receivers(side)
                lb.grid_configure(sticky="ne", pady=(8, 4))
            if not self._overlay_shown():     # 처음 화면 검색칸 등에서 커서를 빼앗지 않게
                self.name_entry.focus_set()
            if "상속인" in sender.receiver:
                self._help(f"{label}: 여러 명이면 쉼표로 나눠 적습니다 (예: 홍길동, 김철수).")
            if sender.external_receiver:
                self._help(f"{label}: 자동 작성 때 홈넷 수신자 탭의 외부유통문서에서 전남광주통합특별시를 펼쳐 "
                           "그 아래 이 기관을 추가합니다. 예) 전남광주통합특별시남구 또는 남구")
            r += 1
        if uses("주소") and not by_excel and not sender.multi_receiver:   # 11번 촉구안내는 동·호 칸 대신 수신자 행추가
            r = self._build_addr_row(f, r, old_values)

        today = dt.date.today()
        self.date_widgets = {}
        fields: list[tuple[str, str]] = []      # 1안·2안의 날짜 칸. 같은 이름은 한 번만
        for d in docs:
            fields += [fs for fs in d.date_fields() if fs[0] not in dict(fields)]
        # 자동으로 정하는 날짜는 입력칸을 만들지 않는다(만료일=갱신월 말일, 안내문시행일=작성일)
        self.auto_dates = [lb for lb, _ in fields if auto_date_rule(lb, dict(fields))]
        # 차수가 있는 서식의 결과 통보일은 차수로 홈넷에서 찾아 채운다(입력칸 없음)
        has_round = any("차수" in d.input_fields() for d in docs)
        self.found_labels = [lb for lb, _ in fields if lb in ROUND_DATES and has_round]
        if not keep:
            self.found = ("", {})
        fields = [fs for fs in fields if fs[0] not in self.auto_dates + self.found_labels]
        for i, (label, style) in enumerate(fields):     # 날짜 칸도 한 줄에 하나씩(이름 칸 아래 같은 열)
            rr, cc = r + i, 0
            if label in KEY_DATES:
                ttk.Label(f, text="* " + label, font=FONT_B, foreground="#c62828").grid(
                    row=rr, column=cc, sticky="e", padx=8, pady=4)
            else:
                ttk.Label(f, text=label).grid(row=rr, column=cc, sticky="e", padx=8, pady=4)
            if is_month_field(label, style):
                de = MonthEntry(f, command=self._refresh)
            else:
                de = date_entry(f, 14, "yyyy-mm-dd")
                de.bind("<<DateEntrySelected>>", lambda _e: self._refresh())
            last = saved_month(self.cfg.get("renewal_months"), t.file_name) if label == "갱신월" else None
            de.set_date(old_dates.get(label) or last or default_date(label, today))
            de.grid(row=rr, column=cc + 1, sticky="w", padx=4)
            if "기한" in label:
                self._help(f"{label}: 작성일부터 토·일·공휴일을 빼고 근무일 10일 뒤 날짜가 미리 들어갑니다. 칸을 누르면 달력에서 바꿀 수 있습니다.")
            self.date_widgets[label] = de
        r += len(fields)
        # {입력:항목} 수기 입력 칸(두 칸씩 한 줄)
        self.text_widgets = {}
        inputs = list(dict.fromkeys(x for d in docs for x in d.input_fields()))
        kinds = {k: v for d in reversed(docs) for k, v in d.input_kinds().items()}
        defaults = {k: v for d in reversed(docs) for k, v in d.input_defaults().items()}
        uses_link = "차수" in inputs and any(d.uses(k) for d in docs for k in LINK_KEYS)
        self.uses_review = any(d.uses("심사결과링크") for d in docs)    # 소명결과: 차수로 입주자격심사 결과도 찾는다
        if uses_link and any(d.uses("명의변경심사링크") for d in docs):
            tip = ("차수를 넣으면 자동 작성 때 [문서링크]에서 '입주자격심사 결과(명의변경, N차)' 문서를 찾아 "
                   "관련 문서번호 자리에 넣습니다")
        elif uses_link and "자격검색요청일" not in inputs:
            tip = ("차수를 넣으면 자동 작성 때 [문서링크]에서 같은 차수의 '입주자격심사 결과'와 "
                   "같은 차수·월의 '소명 안내' 문서를 찾아 관련 문서번호 자리에 넣습니다")
        elif any(x.endswith("일") for x in inputs):
            tip = ("차수를 넣으면 자동 작성 때 [문서링크]로 그 차수의 '주택소유 전산검색 결과 통보'를 넣고, "
                   "자격검색요청일도 그 문서에서 찾아 채웁니다. 날짜 칸은 누르면 달력이 열립니다"
                   if uses_link else "날짜 칸은 누르면 달력이 열립니다. 달력에서 날짜를 고르세요")
        else:
            tip = ""
        if tip:
            self._help(tip)
        # 수기 입력 칸은 한 줄에 하나씩(이름 칸 아래 같은 열) — 버튼·안내가 옆 칸을 밀지 않게
        options = {k: v for d in reversed(docs) for k, v in d.input_options().items()}
        recv_inputs = {m.group(1).strip() for d in docs for m in dtpl.INPUT_RE.finditer(d.receiver)}
        for label in inputs:
            lb = ttk.Label(f, text="* " + label, font=FONT_B)
            lb.grid(row=r, column=0, sticky="e", padx=8, pady=4)
            box = ttk.Frame(f)
            box.grid(row=r, column=1, columnspan=5, sticky="w", padx=4)
            if kinds.get(label) == "선택":     # 체크해서 고르는 칸(예: 형별 36·46·51형)
                quarter = label == "분기"
                e = ChoiceBox(box, options.get(label, []),
                              "형" if label == "형별" else "분기" if quarter else "",
                              command=self._refresh, single=quarter, on_setup=self._open_types)
                e.docs = docs
                e.set(old_values.get("입력:" + label, "") or (str(last_quarter(today)[1]) if quarter else ""))
                e.pack(side="left")
                self.required.append((lb, e))
                self.text_widgets[label] = e
                self._help("분기: 하나를 고릅니다(처음엔 지난 분기). 자동 작성 때 기록물등록대장에서 그 분기의 "
                           "'중복입주 검색결과 통보'를 찾아 관련 문서 자리에 [문서링크]로 넣습니다."
                           if quarter and any(d.uses("중복입주링크") for d in docs) else
                           f"{label}: 해당하는 것을 모두 체크합니다. 제목과 표에 고른 것이 들어갑니다.")
                r += 1
                continue
            is_date = label.endswith("일") and kinds.get(label) not in ("금액", "숫자")
            if is_date:     # 날짜 칸: 누르면 달력. '2026. 10. 8.' 꼴로 들어간다(글씨 고정, 타자 안 함)
                e = date_entry(box, 16, "y. m. d.")
                e.bind("<<DateEntrySelected>>", lambda _e: self._refresh())
                e.delete(0, "end")
            else:
                e = ttk.Entry(box, width=40 if label in recv_inputs else 18)
            if label in recv_inputs and defaults.get(label):     # 수신자 칸: 비우면 처음 값이 들어가므로 꼭 넣을 칸이 아니다
                lb.config(text=label, font=FONT)
                self._help(f"{label}: 비워 두면 '{defaults[label]}'(으)로 들어갑니다.")
            else:
                self.required.append((lb, e))
            e.insert(0, old_values.get("입력:" + label, defaults.get(label, ""))
                     or (dtpl.fmt_date(today, "일") if is_date else "")
                     or (str(last_quarter(today)[0]) if label == "연도" and "분기" in inputs else ""))
            e.pack(side="left")
            e.bind("<KeyRelease>", lambda _e: self._refresh())
            self.text_widgets[label] = e
            if label == "차수" and ("자격검색요청일" in inputs or "검색결과통보일" in self.date_widgets
                                  or self.found_labels):
                # 차수를 넣으면 기록물등록대장에서 결과 통보 문서를 찾아 요청일·통보일을 채운다
                self._help("차수: 숫자만 적고 Enter (예: 34) — 그 차수 공문을 홈넷에서 찾아 "
                           "관련 문서 링크와 날짜를 자동으로 넣습니다.")
                e.bind("<Return>", lambda _e: self._lookup_round())    # 칸을 벗어나는 것만으로는 찾지 않는다
            elif label == "차수":
                self._help("차수: 숫자만 적어 주세요 (예: 34).")
            elif kinds.get(label) == "금액":
                self._help(f"{label}: 숫자만 적습니다 (예: 113560 → 금113,560원(금일십일만…)).")
            elif kinds.get(label) == "숫자":
                self._help(f"{label}: 숫자만 적습니다.")
            if is_date:
                self._help(f"{label}: 칸을 누르면 달력이 열립니다. 달력에서 날짜를 고르세요.")
            r += 1
        self._move_front(f, [x for d in docs for x in d.front if x in self.text_widgets],
                         next((d.name_after for d in docs if d.name_after), ""))
        if explain_result.is_result_attach(t.attach_excel) and not self._none(t):   # 소명결과: 차수 밑에 안 추가 단추
            r = self._build_manual_adds(f, r)
        if self.auto_dates or self.found_labels:
            self.auto_label = ttk.Label(f, foreground="#1a5fb4")
            self.auto_label.grid(row=r, column=0, columnspan=6, sticky="w", padx=8, pady=(0, 4))
            r += 1
        # 자격검증 기록: 갱신월·검색월로 그 달 줄을 찾아 차수·요청일·조사완료일·요청건수를 채운다
        self.record_sheet = self._record_sheet(docs)
        self.record_label = None
        if not keep:
            self.record_auto = {}
        if self.record_sheet is not None:
            self.record_label = ttk.Label(f, foreground="#1a7f37", wraplength=int(760 * self.k), justify="left")
            self.record_label.grid(row=r, column=0, columnspan=6, sticky="w", padx=8, pady=(0, 4))
            r += 1
            self.record_initial = {lb: self._record_widget_value(lb) for lb in RECORD_FIELDS}
            self._load_verify_book()
        # 선택안이 있으면 안마다 위에서 고르고, 외부유통문서에서 찾는 서식은 엑셀을 쓰지 않는다
        if (not sender.internal and not t.options and not sender.external_receiver
                and t.receiver_convert != "갱신대상생성"):     # 갱신대상 서식은 맨 위 줄에서 넣는다
            r = self._build_upload_row(f, r)
        if not uses("이름") and not uses("주소") and not fields and not inputs and not t.internal:
            ttk.Label(f, text="이 서식은 넣을 이름·날짜가 없습니다. 아래 본문을 확인하고 필요하면 직접 고쳐 주세요.",
                      foreground="#555").grid(row=0, column=0, padx=8, pady=8)

    def _build_extra_receivers(self, side):
        """'수신자행추가' 서식: 수신자 1 칸 옆 [＋ 행추가] → 수신자 2, 3 … 칸(한 사람에 한 칸)."""
        side.pack_propagate(True)
        first = side.winfo_children()[0]
        first.pack_forget()
        top = ttk.Frame(side)
        top.pack(anchor="w")
        first.pack(in_=top, side="left")
        first.lift(top)
        values = list(getattr(self, "extra_receivers", []))
        self.extra_entries = []

        def add(text=""):
            row = ttk.Frame(side)
            row.pack(anchor="w", pady=(4, 0))
            ttk.Label(row, text=f"수신자 {len(self.extra_entries) + 2}", font=FONT_B).pack(side="left", padx=(0, 6))
            e = ttk.Entry(row, width=30)
            e.pack(side="left")
            e.insert(0, text)
            e.bind("<KeyRelease>", lambda _e: self._save_extra())
            ttk.Button(row, text="빼기", command=lambda: drop(row, e)).pack(side="left", padx=4)
            self.extra_entries.append(e)
            return e

        def drop(row, e):
            self.extra_entries.remove(e)
            row.destroy()
            for i, x in enumerate(self.extra_entries):       # 남은 칸 번호를 다시 매긴다
                x.master.winfo_children()[0].config(text=f"수신자 {i + 2}")
            self._save_extra()

        def plus():
            add().focus_set()
            self._save_extra()

        ttk.Button(top, text="＋ 행추가", command=plus).pack(side="left", padx=6)
        for v in values:
            add(v)
        self._help("수신자 1: 받는 분(예: 101동 101호 홍길동). [＋ 행추가]로 수신자 2, 3 …을 더 넣으면 "
                   "홈넷 수신자 수기입력에 한 분씩 모두 넣습니다.")

    def _save_extra(self):
        self.extra_receivers = [e.get().strip() for e in getattr(self, "extra_entries", [])]
        self._refresh()

    def _extra_names(self, t) -> list:
        if not getattr(t, "multi_receiver", False):
            return []
        return [x for x in getattr(self, "extra_receivers", []) if x]

    def _build_addr_row(self, f, r: int, old_values: dict) -> int:
        ttk.Label(f, text="동·호 (주소)").grid(row=r, column=0, sticky="e", padx=8, pady=4)
        self.addr_entry = ttk.Entry(f, width=30)
        self.addr_entry.grid(row=r, column=1, sticky="w", padx=4)
        self.addr_entry.insert(0, old_values.get("주소", ""))
        self.addr_entry.bind("<KeyRelease>", lambda _e: self._refresh())
        self._help("동·호 (주소): 예) 101동 1001호. 비워도 됩니다.")
        return r + 1

    @staticmethod
    def _move_row(f, src: int, dst: int):
        """f의 src 줄을 dst 자리로 옮기고 사이 줄은 한 칸씩 민다."""
        if src == dst:
            return
        for w in f.grid_slaves():
            wr = int(w.grid_info()["row"])
            if wr == src:
                w.grid_configure(row=dst)
            elif dst <= wr < src:
                w.grid_configure(row=wr + 1)
            elif src < wr <= dst:
                w.grid_configure(row=wr - 1)

    @staticmethod
    def _label_row(f, label: str) -> int:
        """칸 이름표(앞의 '* ' 빼고)가 label인 줄 번호. 없으면 -1."""
        for w in f.grid_slaves(column=0):
            try:
                text = str(w.cget("text"))
            except tk.TclError:
                continue
            if text.lstrip("* ").strip() == label:
                return int(w.grid_info()["row"])
        return -1

    def _move_front(self, f, labels, name_after: str = ""):
        """머리말 '앞칸:'의 입력칸 줄을 받는 분 이름 칸 자리(사람 칸 맨 위)로 올리고,
        '이름칸뒤:'가 있으면 받는 분 이름 줄을 그 칸 바로 아래로 내린다. 처음 커서는 맨 위 칸."""
        top = self.name_row
        if top is None:
            return
        name_box = self.name_entry.master if self.name_entry is not None else None
        for label in reversed(labels):
            box = self.text_widgets[label].master
            row = int(box.grid_info().get("row", -1))
            if row > top:
                self._move_row(f, row, top)
        if name_after and name_box is not None:
            src, ref = int(name_box.grid_info()["row"]), self._label_row(f, name_after)
            if ref >= 0:
                self._move_row(f, src, ref if ref > src else ref + 1)
        # Tab 순서를 화면 줄 순서로(쌓임 순서 = Tab 순서)
        boxes = sorted((w for w in f.grid_slaves() if int(w.grid_info()["column"]) >= 1),
                       key=lambda w: int(w.grid_info()["row"]))
        for w in boxes:
            w.lift()
        if labels and not self._overlay_shown():
            self.text_widgets[labels[0]].focus_set()

    # ---------- 자격검증 기록 → 공문 ----------
    def _record_sheet(self, docs):
        """이 공문이 쓸 자격검증 기록 탭: 갱신월이 있으면 갱신, 검색월이 있으면 주택정기,
        권리의무승계(명의변경 신청일이 있는 서식)면 명의변경 탭의 줄.
        차수를 넣는 서식이거나 {기록:…} 칸이 있는 서식만."""
        import verify_log as vl
        if not any("차수" in d.input_fields() or dtpl.RECORD_PREFIX in d._all_text() for d in docs):
            return None
        labels = {lb for d in docs for lb, _ in d.date_fields()}
        # 영구임대·국민임대: 서식 이름에 있으면 그것, 없으면 환경 설정의 임대유형
        self.record_kind = next((k for d in docs for k in (vl.kind_of_title(d.file_name), vl.kind_of_title(d.title)) if k),
                                "") or vl.kind_of_cfg(self.cfg)
        # 영구임대 '갱신 추가' 공문은 그 달의 추가세대 줄을 쓴다
        self.record_extra = any(vl.EXTRA in d.file_name for d in docs)
        if "갱신월" in labels:
            return vl.sheets(self.record_kind)[0]
        if "검색월" in labels:
            return vl.REGULAR
        if "명의변경신청일" in labels or any("권리의무승계" in d.title or "명의변경" in d.title for d in docs):
            return vl.NAME_CHANGE
        if any("예비자" in d.title for d in docs):
            return vl.PRELIM
        return None

    def _load_verify_book(self, force: bool = False):
        """자격검증 기록(KODAS 안에 따로 저장한 것)을 읽어 둔다. 기록이 아직 없으면 처음 한 번만
        바탕화면 관계철 엑셀에서 가져온다(몇 초 걸리므로 따로). 다 읽으면 화면을 다시 채운다."""
        import verify_log as vl
        kind = getattr(self, "record_kind", "") or vl.KIND
        if getattr(self, "verify_loading", False) or (getattr(self, "verify_cache", None) is not None and not force
                                                      and getattr(self, "verify_cache_kind", "") == kind):
            return
        excel = "" if vl.store_exists() else vl.default_book()
        self.verify_loading = True
        box = {}

        def work():
            try:
                if excel:
                    vl.store_import_excel(excel, kind)
                box["book"] = vl.store_book(kind)
            except Exception as ex:
                box["err"] = ex
        th = threading.Thread(target=work, daemon=True)
        th.start()

        def poll():
            if th.is_alive():
                self.root.after(150, poll)
                return
            self.verify_loading = False
            self.verify_cache = box.get("book") or False
            self.verify_cache_kind = kind
            if kind != (getattr(self, "record_kind", "") or vl.KIND):     # 읽는 동안 다른 유형 서식을 골랐다
                self._load_verify_book(force=True)
                return
            if "err" in box:
                self.log(f"⚠️ 자격검증 기록을 읽지 못했습니다: {box['err']}")
            self._refresh()
        poll()

    def _record_month(self, dates: dict):
        sheet = getattr(self, "record_sheet", None)
        if sheet is None:
            return None, None
        if sheet.key in ROUND_SHEETS:                # 명의변경·예비자정기 줄은 달이 아니라 차수·이름으로 찾는다
            return sheet, sheet.key
        return sheet, dates.get("검색월" if sheet.key == "주택정기" else "갱신월")

    def _record_name(self, month) -> str:
        if month in ROUND_SHEETS:
            return month
        return f"{month.year % 100:02d}-{month.month}월"

    def _name_change_record(self, book, key: str = OTHER_SHEET) -> dict | None:
        """명의변경(또는 예비자정기) 탭의 줄: 차수를 직접 적었으면 그 차수 줄, 아니면 입주자격검색 칸에
        받는 분 이름이 들어 있는 줄, 없으면 요청일이 가장 늦은 줄."""
        rows = [r for r in book.rows.get(key, [])
                if key != OTHER_SHEET or str(r.get("입주자격검색", "")).strip().startswith("명의변경")]
        if not rows:
            return None
        n = self._round()
        if n and n != getattr(self, "record_auto", {}).get("차수"):     # 기록에서 넣은 값이 아니라 직접 적은 차수
            hit = [r for r in rows if re.sub(r"\D", "", str(r.get("차수") or "")) == n]
            if hit:
                return hit[-1]
        name = self.name_entry.get().strip() if getattr(self, "name_entry", None) is not None else ""
        if name:
            hit = [r for r in rows if name in str(r.get("입주자격검색", ""))]
            if hit:
                return hit[-1]
        return max(rows, key=lambda r: (r["요청일"] if isinstance(r.get("요청일"), dt.date) else dt.date.min,
                                        r.get("_row", 0)))

    def _verify_record(self, dates: dict) -> dict | None:
        """그 달(갱신월·검색월)의 자격검증 기록 줄. 같은 달 줄이 여럿이면 요청건수(총계)가 가장 큰 줄.
        권리의무승계 서식은 명의변경 줄(_name_change_record)."""
        import verify_log as vl
        sheet, month = self._record_month(dates)
        book = getattr(self, "verify_cache", None)
        if sheet is None or not month or not book:
            return None
        if month in ROUND_SHEETS:
            return self._name_change_record(book, month)
        label = f"{month.year % 100:02d}-{month.month}월"
        cands = [r for r in book.rows.get(sheet.key, []) if str(r.get("입주자격검색", "")).strip() == label]
        if getattr(self, "record_extra", False):   # 영구임대 '갱신 추가' 공문: 'YY-M월 추가세대' 줄
            cands = self._extra_rows(book, sheet, label)
        if not cands:
            return None
        return max(cands, key=lambda r: r["총계"] if isinstance(r.get("총계"), (int, float)) else -1)

    def _grade_rec(self, dates: dict, grade: str) -> dict | None:
        """영구임대 갱신계약: 그 달의 수급자(또는 비수급자) 줄."""
        import verify_log as vl
        sheet, month = self._record_month(dates)
        book = getattr(self, "verify_cache", None)
        if sheet is None or not book or not isinstance(month, dt.date):
            return None
        label = f"{month.year % 100:02d}-{month.month}월"
        rows = self._extra_rows(book, sheet, label) if getattr(self, "record_extra", False) else [
            r for r in book.rows.get(sheet.key, []) if str(r.get("입주자격검색", "")).strip() == label]
        hit = [r for r in rows if r.get(vl.GRADE) == grade]
        return hit[-1] if hit else None

    def _extra_rows(self, book, sheet, label: str) -> list:
        """그 달 추가세대 줄들. 추가세대가 여러 번이면 적은 차수가 같은 묶음."""
        import verify_log as vl
        rows = [r for r in book.rows.get(sheet.key, []) if str(r.get("입주자격검색", "")).strip() == vl.extra_label(label)]
        n = self._round()
        if n and n != getattr(self, "record_auto", {}).get("차수"):
            hit = [r for r in rows if re.sub(r"\D", "", str(r.get("차수") or "")) == n]
            if hit:
                i = rows.index(hit[0])
                rows = rows[i:i + 2]
        return rows

    def _grade_survey(self, dates: dict, grade: str):
        r = self._grade_rec(dates, grade)
        return r["조사완료일"] if r and isinstance(r.get("조사완료일"), dt.date) else None

    def _perm_values(self, values: dict, dates: dict) -> None:
        """영구임대 입주자격심사 결과 표: {기록:수급_총계} · {기록:일반_세대주} · {기록:일반_소명_소득} …
        수급 묶음(주택·분양권·행복e음)은 소명대상 0, 일반 묶음(주택·분양권·소득·총자산·자동차)은 소명대상 엑셀의 수."""
        P = dtpl.RECORD_PREFIX
        for grade, pre in (("수급자", "수급_"), ("비수급자", "일반_")):      # 추가세대 공문은 추가세대 두 줄
            r = self._grade_rec(dates, grade)
            if r is None:
                continue
            for k in RECORD_COUNTS:
                if r.get(k) not in ("", None):
                    values[P + pre + k] = str(r[k])
        def num(k):
            try:
                return int(float(str(values.get(P + k, "")).replace(",", "")))
            except ValueError:
                return None
        a = num("수급_세대주")
        if a is not None:
            values[P + "수급_제외_주택"] = str(a)
        people = self.explain_people if self.explain_people is not None and not (
            self.current is not None and self._none(self.current)) else []
        a = num("일반_세대주")
        for g in explain_list.GROUPS:
            c = sum(g in p.flags for p in people)
            values[P + "일반_소명_" + g] = str(c)
            if a is not None:
                values[P + "일반_제외_" + g] = str(max(a - c, 0))

    def _record_widget_value(self, label: str):
        if label in getattr(self, "text_widgets", {}):
            try:
                return self.text_widgets[label].get().strip()
            except tk.TclError:
                return ""
        de = getattr(self, "date_widgets", {}).get(label)
        if de is not None:
            try:
                return de.get_date()
            except Exception:
                return None
        return None

    def _apply_record(self):
        """자격검증 기록 그 달 줄의 차수·요청일·조사완료일을 입력칸에 넣는다.
        직접 고친 칸은 건드리지 않는다(처음 값이거나 전에 기록으로 넣은 값일 때만 바꾼다)."""
        lbl = getattr(self, "record_label", None)
        if lbl is None:
            return
        try:
            if not lbl.winfo_exists():
                return
        except tk.TclError:
            return
        dates = {}
        for k, de in self.date_widgets.items():
            try:
                dates[k] = de.get_date()
            except Exception:
                pass
        sheet, month = self._record_month(dates)
        book = getattr(self, "verify_cache", None)
        if book is None:
            lbl.config(text="📒 자격검증 기록을 읽는 중…", foreground="#777")
            return
        if book is False:
            lbl.config(text="📒 자격검증 기록을 읽지 못했습니다 — 바로가기 [임대 담당자 업무기록 → 자격검증 기록]을 확인해 주세요",
                       foreground="#777")
            return
        if not month:
            return
        name = self._record_name(month)
        rec = self._verify_record(dates)
        if rec is None:
            lbl.config(text=f"📒 자격검증 기록({getattr(self, 'record_kind', '')} {sheet.key})에 {name} 줄이 없습니다 — 차수·날짜·요청건수는 직접 넣어 주세요",
                       foreground="#b45309")
            return
        want = {"차수": re.sub(r"\D", "", str(rec.get("차수") or "")),
                "자격검색요청일": rec.get("요청일"),
                "조사완료일": rec.get("조사완료일") or rec.get("조사완료일(문서통보일)"),
                "명의변경신청일": rec.get("명의변경 신청일"),
                "수급자 조사완료일": self._grade_survey(dates, "수급자"),       # 영구임대: 그 달 수급자 줄
                "비수급자 조사완료일": self._grade_survey(dates, "비수급자")}   # · 비수급자 줄의 조사완료일
        auto, init = self.record_auto, getattr(self, "record_initial", {})
        for label, val in want.items():
            if val in ("", None):
                continue
            w = self.text_widgets.get(label) or self.date_widgets.get(label)
            if getattr(w, "user_cleared", False):      # 사용자가 직접 지운 날짜는 다시 채우지 않는다
                continue
            if label in self.text_widgets:
                e = self.text_widgets[label]
                text = dtpl.fmt_date(val, "일") if isinstance(val, dt.date) else str(val)
                cur = e.get().strip()
                if cur in ("", init.get(label), auto.get(label)):
                    if cur != text:
                        e.delete(0, "end")
                        e.insert(0, text)
                    auto[label] = text
            elif label in self.date_widgets and isinstance(val, dt.date):
                de = self.date_widgets[label]
                try:
                    cur = de.get_date()
                except Exception:
                    cur = None
                if cur in (None, init.get(label), auto.get(label)):
                    if cur != val:
                        de.set_date(val)
                    auto[label] = val
        parts = [str(rec["차수"]) if rec.get("차수") not in ("", None) else ""]
        if isinstance(rec.get("요청일"), dt.date):
            parts.append(f"요청일 {dtpl.fmt_date(rec['요청일'], '일')}")
        if isinstance(want["조사완료일"], dt.date):
            parts.append(f"조사완료일 {dtpl.fmt_date(want['조사완료일'], '일')}")
        for sk in ("수급자 조사완료일", "비수급자 조사완료일"):
            if isinstance(want[sk], dt.date):
                parts.append(f"{sk} {dtpl.fmt_date(want[sk], '일')}")
        if rec.get("총계") not in ("", None):
            parts.append(f"요청 {rec['총계']}건(세대주 {rec.get('세대주', 0)} · 배우자 {rec.get('배우자', 0)} · "
                         f"세대원 {rec.get('세대원', 0)})")
        if month in ROUND_SHEETS:
            name = str(rec.get("입주자격검색", "")).replace(chr(10), " ")
        lbl.config(text=f"📒 자격검증 기록({getattr(self, 'record_kind', '')} {sheet.key}) {name}: " + " · ".join(p for p in parts if p)
                   + "  → 공문에 넣었습니다(직접 고친 칸은 그대로)", foreground="#1a7f37")

    def _round(self) -> str:
        e = self.text_widgets.get("차수") if hasattr(self, "text_widgets") else None
        n = e.get().strip().rstrip("차").strip() if e is not None else ""
        return n if n.isdigit() else ""

    def _text_input(self, label: str) -> str:
        e = getattr(self, "text_widgets", {}).get(label)
        try:
            return e.get().strip() if e is not None else ""
        except tk.TclError:
            return ""

    def _link_specs(self, dates: dict) -> dict:
        """서식의 링크 칸 → [문서링크]로 넣을 관련 문서(DocLink).
        fallback(미리보기 글자) 자리에 자동 작성 때 홈넷 [문서링크]로 그 문서가 들어간다."""
        import ledger
        DocLink = homnet_draft.DocLink
        specs = {}
        # 중복입주: 고른 분기의 'LH 임대주택 중복입주 검색결과 통보'(기록물등록대장)
        q = self._text_input("분기").split(",")[0].strip()
        if q.isdigit():
            year = self._text_input("연도").rstrip("년").strip()
            specs["중복입주링크"] = DocLink(
                "중복입주", ("중복입주", f"{q}분기"),
                f"[문서링크: {year + '년 ' if year else ''}{q}분기 중복입주 검색결과 통보]",
                exclude=("결과 보고", "결과보고"),
                prefer=((rf"{year}\s*년",) if year.isdigit() else ()) + ("통보",))
        n = self._round()
        if not n:
            return specs
        round_re = rf"(^|[^0-9]){n}\s*차"
        specs |= {
            "문서링크": DocLink(f"{n}차", (f"{ledger.NOTICE_TITLE}({n}차",), f"[문서링크: {n}차 결과 통보]"),
            "심사결과링크": DocLink(f"{n}차", ("입주자격심사 결과",), f"[문서링크: {n}차 입주자격심사 결과]",
                                prefer=(round_re,), min_prefer=1),
            # 권리의무승계 완료: '입주자격심사 결과(명의변경, N차)'
            "명의변경심사링크": DocLink(f"{n}차", ("입주자격심사 결과", "명의변경"),
                                    f"[문서링크: 입주자격심사 결과(명의변경, {n}차)]",
                                    prefer=(round_re,), min_prefer=1),
        }
        # 소명 안내문은 제목 형식이 여러 가지라 '소명'으로 찾고 같은 차수·같은 월이 맞는 문서를 고른다
        month = dates.get("갱신월")
        prefer = (round_re,) + ((rf"(^|[^0-9]){month.month}\s*월",) if month else ())
        label = f"{n}차" + (f"·{month.month}월" if month else "")
        specs["소명안내링크"] = DocLink("소명", ("소명",), f"[문서링크: {label} 소명 안내]",
                                    exclude=("소명 결과", "소명결과"), prefer=prefer, min_prefer=1)
        return specs

    def _doc_links(self, d: dtpl.Template, dates: dict) -> list:
        """서식 본문에 있는 링크 칸마다 [문서링크]로 넣을 관련 문서 정보(본문 순서)."""
        import dataclasses
        specs = {k: v for k, v in self._link_specs(dates).items() if d.uses(k)}
        order = sorted(specs, key=lambda k: d.body.find("{" + k + "}"))
        links = [specs[k] for k in order]
        return [dataclasses.replace(x, mark=homnet_draft.LINK_MARK.replace("⟧", f"{i}⟧"))
                for i, x in enumerate(links, 1)]

    # ---------- 차수 → 기록물등록대장 조회 ----------
    def _month_from_excel(self, review) -> bool:
        """소명결과 엑셀로 갱신월을 정했으면(갱신계약시작일 하루 전 달) 차수로 찾은 문서의 갱신월로 덮지 않는다."""
        m = getattr(self, "result_month", None)
        if m is None or self.result_hs is None:
            return False
        if review.renewal_month != m:
            self.log(f"  {review.title} — {review.doc_number}: 갱신월은 소명결과 엑셀 값 {m:%Y-%m} 그대로 둡니다")
        return True

    def _lookup_round(self, then=None):
        """'주택소유 전산검색 결과 통보(N차 …)'를 기록물등록대장에서 찾아 통보일·요청일을 채운다."""
        box = self.text_widgets.get("차수")
        raw = box.get().strip().rstrip("차").strip() if box else ""
        if not raw.isdigit():
            messagebox.showwarning("차수", "차수를 숫자로 넣어 주세요. 예: 34")
            return
        hid, hpw = self.homnet_id.get().strip(), self.homnet_pw.get()
        if not (hid and hpw):
            messagebox.showwarning("계정 필요", "단지기본정보에서 홈넷 아이디와 비밀번호를 넣어 주세요.")
            self._show_complex()
            return
        vpn_id, vpn_pw = self.vpn_id.get().strip(), self.vpn_pw.get()
        uses_review = getattr(self, "uses_review", False)

        def work():
            import ledger
            import session
            session.ensure_tunnel(self.log, vpn_id, vpn_pw)
            if not homnet.driver_alive(self.driver):
                self.driver = None
                self.driver = session.open_homnet(hid, hpw, self.log)
            review = None
            if uses_review:
                try:
                    review = ledger.find_review(self.driver, int(raw), self.log)
                except ledger.LedgerError as ex:
                    self.log(f"⚠️ {ex}")
            try:
                notice = ledger.find_notice(self.driver, int(raw), self.log)
            except ledger.LedgerError as ex:
                if not then:          # 차수 칸 Enter: 못 찾았다고 알린다
                    raise
                # [자동 작성]에서 왔으면 못 찾아도 멈추지 않고 서식함 → 표준기안문 작성으로 넘어간다
                self.log(f"⚠️ {ex} 날짜는 자격검증 기록 값으로 두고 표준기안문 작성을 이어 갑니다.")
                notice = None
            return notice, review

        def ok(result):
            n, review = result
            if n is None:
                self.found = (raw, {})
                if review and "갱신월" in self.date_widgets and not self._month_from_excel(review):
                    self.date_widgets["갱신월"].set_date(review.renewal_month)
                self._refresh()
                if then:
                    then()
                return
            if review and "갱신월" in self.date_widgets and not self._month_from_excel(review):
                self.date_widgets["갱신월"].set_date(review.renewal_month)
                self.log(f"  {review.title} — {review.doc_number}, 갱신월 {review.renewal_month:%Y-%m}")
            elif uses_review:
                messagebox.showwarning("입주자격심사 결과", f"{raw}차 입주자격심사 결과 문서를 찾지 못했습니다. 갱신월을 직접 확인해 주세요.")
            fill = {}
            if n.request_date:
                fill["자격검색요청일"] = n.request_date
            if n.enforce_date:
                fill["검색결과통보일"] = n.enforce_date     # 결과 통보 시행일
            self.log(f"  {n.title} — {n.doc_number}({dtpl.fmt_date(n.enforce_date, '일')})")
            # 입력칸 없이 찾아 넣는 날짜(결과 통보일): 어느 차수로 찾았는지와 함께 둔다
            self.found = (raw, {lb: v for lb, v in fill.items() if lb in self.found_labels})
            for label, value in fill.items():
                e = self.text_widgets.get(label)
                if label in self.found_labels:
                    pass
                elif e is not None:
                    e.delete(0, "end")
                    e.insert(0, dtpl.fmt_date(value, "일"))
                elif label in self.date_widgets:
                    self.date_widgets[label].set_date(value)
                else:
                    continue
                self.log(f"  {label}: {dtpl.fmt_date(value, '일')}")
            self._refresh()
            if then:      # [자동 작성]에서 왔으면 찾은 날짜로 이어서 작성한다
                then()

        def err(ex):
            messagebox.showerror("찾지 못함", f"{ex}\n\n차수를 확인하고 Enter로 다시 찾거나, "
                                            "날짜를 [✏ 본문 직접 고치기]에서 직접 넣어 주세요.")

        self.run_bg(work, ok, err, busy="홈넷에서 날짜 찾는 중")

    # ---------- 홈넷 수신자 업로드 엑셀 ----------
    def _build_upload_row(self, parent, row: int):
        """여러 명에게 보낼 때: 홈넷 수기입력 [업로드]에 올릴 엑셀을 고른다."""
        self._help("수신자 엑셀 업로드: 여러 명에게 보낼 때 홈넷 [샘플 다운로드] 양식으로 작성한 엑셀을 고릅니다. "
                   "자동 작성 때 홈넷 수기입력 [업로드]로 올립니다.")
        ttk.Label(parent, text="📎 수신자 엑셀 업로드", font=FONT_B, foreground=UPLOAD_FG).grid(
            row=row, column=0, sticky="e", padx=8, pady=4)
        box = tk.Frame(parent, background=UPLOAD_BG, highlightthickness=2, highlightbackground=UPLOAD_LINE,
                       padx=8, pady=5)
        box.grid(row=row, column=1, columnspan=5, sticky="w", padx=4, pady=3)
        ttk.Button(box, text="📎 업로드할 엑셀 고르기", style="Accent.TButton", command=self._pick_upload).pack(
            side="left")
        self.upload_label = tk.Label(box, background=UPLOAD_BG, font=FONT_B)
        self.upload_label.pack(side="left", padx=8)
        self.upload_clear = ttk.Button(box, text="빼기", command=lambda: self._change_upload(""))
        self._set_upload(self.upload_path, refresh=False)
        hint = getattr(self.current, "upload_hint", "") if self.current is not None else ""
        if hint:                   # 서식 머리말 '수신자엑셀안내' — 단추 옆에 무엇을 넣는지 적는다
            tk.Label(box, text=hint, background=UPLOAD_BG, foreground=UPLOAD_FG, font=FONT_B).pack(
                side="left", padx=(4, 8), before=self.upload_label)
        return row + 1

    def _build_renewal_target_row(self, parent, row: int) -> int:
        """'수신자변환: 갱신대상생성' 서식: 맨 위 한 줄 — WISE 갱신대상 엑셀을 넣으면
        '단지 동 호 입주자 귀하' 수신자 엑셀과 갱신월(갱신 후 임대시작일의 전달)을 넣는다."""
        self._help("[📎 갱신대상 엑셀 넣기]: WISE 갱신대상생성에서 받은 엑셀(열려 있으면 저장하지 않은 그 화면)을 읽어 "
                   "동·호마다 '광주양림2 201동 205호 입주자 귀하'처럼 계약자 이름 대신 '입주자'로 수신자를 넣고, "
                   "'갱신계약 후 임대조건'의 임대시작일에서 한 달 뺀 달(예: 2027-07-01 → 2027년 6월)을 갱신월에 넣습니다.")
        bar = tk.Frame(parent, background=UPLOAD_BG, highlightthickness=2, highlightbackground=UPLOAD_LINE,
                       padx=8, pady=6)
        bar.grid(row=row, column=0, columnspan=6, sticky="we", padx=8, pady=(6, 4))
        self.tut_renew_bar = bar           # [사용 방법 → 새 공문 작성하기]가 짚는다
        top = tk.Frame(bar, background=UPLOAD_BG)
        top.pack(fill="x")
        ttk.Button(top, text="📎 갱신대상 엑셀 넣기", style="Accent.TButton",
                   command=self._pick_renewal_targets).pack(side="left")
        tk.Label(top, text="갱신대상생성에서 엑셀파일을 받아 첨부하세요\n"
                           "(동·호는 그대로, 계약자 성명은 '입주자'로 넣고 갱신월도 자동으로 맞춥니다)",
                 foreground=UPLOAD_FG, background=UPLOAD_BG, font=FONT_B, justify="left").pack(
            side="left", padx=(10, 0))
        status = tk.Frame(bar, background=UPLOAD_BG)
        status.pack(fill="x", pady=(4, 0))
        self.upload_label = tk.Label(status, background=UPLOAD_BG, font=FONT_B)
        self.upload_label.pack(side="left")
        def clear():               # 수신자와 함께 붙임 파일도 뺀다(임시 파일은 지운다)
            pii_guard.remove(self.renewal_attach)
            self.renewal_attach = ""
            self._change_upload("")
        self.upload_clear = ttk.Button(status, text="빼기", command=clear)
        self._set_upload(self.upload_path, refresh=False)
        if not self.upload_path:
            self.upload_label.config(text="아직 넣지 않았습니다", foreground="#b45309")
        self.renewal_attach_label = tk.Label(status, background=UPLOAD_BG, foreground="#1a7f37", font=FONT_B)
        self.renewal_attach_label.pack(side="left", padx=(12, 0))
        self._show_renewal_attach()
        return row + 1

    def _pick_renewal_targets(self):
        """WISE 갱신대상 엑셀 → 수신자 업로드 엑셀('단지 동 호 입주자 귀하')을 임시 폴더에 만들어 넣는다."""
        people, src, rows = None, "", None
        diag = []
        try:
            opened = renewal_targets.open_target_lists(diag)
            if not opened:
                self.log("열린 갱신대상 엑셀 없음 — " + (", ".join(diag) or "엑셀 창 없음"))
        except Exception as ex:
            opened = []
            self.log(f"열린 엑셀을 읽지 못했습니다 — {type(ex).__name__} {ex}")
        if opened and messagebox.askyesno(
                "갱신대상 엑셀", f"지금 엑셀에 열려 있는 갱신대상 엑셀\n  {os.path.basename(opened[0][0])}\n"
                "을(를) 쓸까요? (저장하지 않은 화면 값을 그대로 읽습니다)\n\n[아니요]를 누르면 파일을 직접 고릅니다.",
                parent=self.root):
            src, rows = opened[0]
            try:
                people = renewal_targets.parse(rows)
            except ValueError as ex:
                messagebox.showerror("갱신대상 엑셀", str(ex), parent=self.root)
                return
        if people is None:
            path = filedialog.askopenfilename(
                title="WISE 갱신대상생성 엑셀 고르기", parent=self.root,
                initialdir=os.path.dirname(self.upload_path or self.roster_path) or os.path.expanduser("~\\Desktop"),
                filetypes=[("엑셀", "*.xlsx *.xlsm *.xls *.csv"), ("모든 파일", "*.*")])
            if not path:
                return
            try:
                rows = renewal_targets.load_rows(path)
                people = renewal_targets.parse(rows)
            except Exception as ex:
                messagebox.showerror("갱신대상 엑셀", f"엑셀을 읽지 못했습니다.\n{ex}", parent=self.root)
                return
            src = path
        prefix = self._complex_values().get("단지약칭", "")
        out = renewal_targets.write_upload(people, pii_guard.temp_dir(), prefix)
        self._change_upload(out)
        month = renewal_targets.renewal_month(rows)      # 갱신 후 임대시작일의 전달 = 갱신월
        month_txt = ""
        if month and "갱신월" in self.date_widgets:
            try:
                self.date_widgets["갱신월"].set_date(month)
                month_txt = f"\n갱신월: {month.year}년 {month.month}월 (갱신 후 임대시작일의 전달)"
                self._refresh()
            except Exception as ex:
                self.log(f"⚠️ 갱신월을 넣지 못했습니다 — {ex}")
        self.log(f"갱신대상 엑셀: {src} — {len(people)}세대를 '동 호 입주자 귀하'로 수신자 엑셀에 넣었습니다."
                 + month_txt.replace("\n", " "))
        # 공문 1안에 붙일 파일: 원본 엑셀을 열기 암호를 건 사본으로(엑셀이 열려 있는 지금 만든다)
        pii_guard.remove(self.renewal_attach)
        self.renewal_attach = ""
        attach_txt = ""
        try:
            self.renewal_attach = renewal_targets.make_attachment(src, month, pii_guard.temp_dir())
            self.renewal_attach_error = ""
            attach_txt = (f"\n붙임 파일: {os.path.basename(self.renewal_attach)}"
                          f"\n(열기 암호 {renewal_targets.ATTACH_PASSWORD}, 홈넷 작성 때 1안 첨부파일로 올립니다)")
            self.log("붙임 파일을 만들었습니다: " + os.path.basename(self.renewal_attach))
        except Exception as ex:
            self.log(f"⚠️ 붙임 엑셀(암호)을 만들지 못했습니다 — {type(ex).__name__} {ex}")
            self.renewal_attach_error = attach_fix(ex)
            attach_txt = f"\n⚠ 붙임 엑셀(암호)을 만들지 못했습니다. 첨부는 직접 해 주세요.\n  이유: {self.renewal_attach_error}"
        self._show_renewal_attach()
        messagebox.showinfo("갱신대상 엑셀", f"{len(people)}세대를 수신자로 넣었습니다.{month_txt}{attach_txt}\n\n"
                                          f"예) {people[0].receiver(prefix)}", parent=self.root)

    def _build_attach_hwp_row(self, parent, row: int, name: str) -> int:
        """'붙임한글: 이름' 서식: 한 줄 — 홈넷 작성 때 날짜를 채운 한글 안내문('이름.hwp')을 첨부파일로 올린다."""
        self._help(f"붙임 한글: [한글파일 넣기]로 우리 단지에서 쓰는 '{name}' 한글 파일(.hwp·.hwpx)을 한 번 넣어 두면 "
                   "저장해 두었다가, 홈넷에 작성할 때마다 이번 갱신월·안내문시행일·제출기한으로 날짜만 바꿔 "
                   "1안과 안내문(2안)의 첨부파일로 올립니다. [열기]로 넣어 둔 파일을 한글에서 고칠 수 있습니다"
                   "(신청기간·제출기한·갱신월·절차표의 날짜는 단지마다 쓰는 모양 그대로 두면 "
                   "KODAS가 찾아서 바꿉니다).")
        bar = tk.Frame(parent, background=UPLOAD_BG, highlightthickness=2, highlightbackground=UPLOAD_LINE,
                       padx=8, pady=5)
        bar.grid(row=row, column=0, columnspan=6, sticky="we", padx=8, pady=(2, 4))
        self.tut_hwp_bar = bar             # [사용 방법 → 새 공문 작성하기]가 짚는다
        tk.Label(bar, text=f"📎 붙임 한글: {name}", background=UPLOAD_BG, foreground="#1a7f37",
                 font=FONT_B).pack(side="left")
        state = tk.Label(bar, background=UPLOAD_BG, font=FONT_B)
        state.pack(side="left", padx=(10, 0))

        def show():
            if renewal_notice.has_template(name):
                state.config(text="✅ 우리 단지 파일 저장됨 (날짜만 자동으로 바꿔 첨부)", foreground="#1a7f37")
            else:
                state.config(text="아직 넣지 않았습니다 — 우리 단지 한글파일(.hwp·.hwpx)을 넣어 주세요", foreground="#b45309")

        def put():
            path = filedialog.askopenfilename(
                title=f"'{name}'으로 쓸 우리 단지 한글파일 고르기", parent=self.root,
                initialdir=os.path.expanduser("~\\Desktop"),
                filetypes=[("한글 문서", "*.hwp *.hwpx"), ("모든 파일", "*.*")])
            if not path:
                return
            if renewal_notice.has_template(name) and not messagebox.askyesno(
                    "붙임 한글", "이미 넣어 둔 파일이 있습니다. 새 파일로 바꿀까요?", parent=self.root):
                return
            if path.lower().endswith(".hwpx"):     # 한글로 .hwp로 바꿔 넣는다(처음 한 번)
                messagebox.showinfo("붙임 한글", ".hwpx 파일이라 한글 프로그램으로 .hwp로 바꿔 넣습니다(10초쯤).\n"
                                    "한글에서 '접근 허용' 창이 뜨면 [모두 허용]을 눌러 주세요.", parent=self.root)
                self.root.config(cursor="watch")
                self.root.update()
            try:
                saved = renewal_notice.install(path, name)
            except Exception as ex:
                messagebox.showerror("붙임 한글", f"한글 파일을 넣지 못했습니다.\n{ex}", parent=self.root)
                return
            finally:
                self.root.config(cursor="")
            self.log(f"붙임 한글: {os.path.basename(path)} → {saved} 에 저장했습니다(다음부터 날짜만 바꿔 첨부).")
            show()
            try:                       # 넣자마자 날짜를 찾는지 알려 준다(못 찾으면 작성할 때까지 몰랐다, 2026-12-10)
                found, warn = renewal_notice.check(name)
                got = renewal_notice.summary(found)
            except Exception as ex:
                found, warn, got = {}, f"파일 안의 글자를 읽지 못했습니다({ex}).", ""
            if warn:
                messagebox.showwarning("붙임 한글", f"저장했습니다: {os.path.basename(path)}\n\n{warn}\n\n"
                                       "[열기]로 파일의 날짜 부분을 확인해 주세요.", parent=self.root)
            else:
                messagebox.showinfo("붙임 한글", f"저장했습니다.\n{os.path.basename(path)}\n\n"
                                              f"바꿀 날짜를 찾았습니다: {got}\n"
                                              "앞으로 이 공문을 작성할 때마다 날짜만 바꿔 첨부파일로 올립니다.",
                                    parent=self.root)

        def edit():
            path = renewal_notice.template_path(name)
            if not os.path.isfile(path):
                messagebox.showinfo("붙임 한글", "아직 넣은 파일이 없습니다. [한글파일 넣기]를 먼저 눌러 주세요.",
                                    parent=self.root)
                return
            try:
                os.startfile(path)
                self.log(f"붙임 한글 파일을 엽니다: {path} — 고친 뒤 저장하면 다음 작성부터 반영됩니다.")
            except OSError as ex:
                messagebox.showerror("붙임 한글", str(ex), parent=self.root)
        ttk.Button(bar, text="열기", command=edit).pack(side="right")
        ttk.Button(bar, text="한글파일 넣기", style="Accent.TButton", command=put).pack(side="right", padx=(0, 6))
        show()
        return row + 1

    def _build_attach_excel_row(self, parent, row: int, name: str) -> int:
        """'붙임엑셀: 이름' 서식: 맨 위 한 줄 — 엑셀을 넣으면 열기 암호를 건 사본('이름.xlsx')을 만들어
        홈넷 작성 때 1안 첨부파일로 올린다(올린 뒤 임시 파일은 지운다)."""
        pw = renewal_targets.ATTACH_PASSWORD
        self._help(f"[📎 붙임 엑셀 넣기]: 엑셀 파일(엑셀에 열려 있으면 그 화면)을 열기 암호 {pw}를 건 사본 "
                   f"'{name}.xlsx'로 만들어, 홈넷에 작성할 때 첨부파일로 올립니다.")
        bar = tk.Frame(parent, background=UPLOAD_BG, highlightthickness=2, highlightbackground=UPLOAD_LINE,
                       padx=8, pady=6)
        bar.grid(row=row, column=0, columnspan=6, sticky="we", padx=8, pady=(6, 4))
        top = tk.Frame(bar, background=UPLOAD_BG)
        top.pack(fill="x")
        ttk.Button(top, text="📎 붙임 엑셀 넣기", style="Accent.TButton",
                   command=lambda: self._pick_attach_excel(name)).pack(side="left")
        hint = getattr(self.current, "attach_hint", "") if self.current is not None else ""
        tk.Label(top, text=(f"{hint}\n" if hint else "엑셀파일을 넣으면 ")
                 + f"비밀번호 {pw}를 걸어 '{name}' 파일로 첨부파일에 올립니다",
                 foreground=UPLOAD_FG, background=UPLOAD_BG, font=FONT_B, justify="left").pack(
            side="left", padx=(10, 0))
        status = tk.Frame(bar, background=UPLOAD_BG)
        status.pack(fill="x", pady=(4, 0))
        self.renewal_attach_label = tk.Label(status, background=UPLOAD_BG, foreground="#1a7f37", font=FONT_B)
        self.renewal_attach_label.pack(side="left")
        def clear():
            pii_guard.remove(self.renewal_attach)
            self.renewal_attach = ""
            if self.result_counts is not None:
                self.result_counts = None
                self.result_hs, self.result_dirty = None, False
                self._clear_evict_docs()            # 세대마다 만든 해지 안내문도 뺀다
                self._build_inputs(keep=True)
                self._refresh()
            self._show_renewal_attach()
        ttk.Button(status, text="빼기", command=clear).pack(side="left", padx=(12, 0))
        self._show_renewal_attach()
        return row + 1

    def _pick_attach_excel(self, name: str):
        """엑셀(열려 있으면 그 통합문서, 아니면 파일 고르기) → 열기 암호 건 '이름.xlsx' 붙임 파일."""
        src = ""
        try:
            books = []
            for app in renewal_targets._excel_apps():
                try:
                    books += [wb.FullName or wb.Name for wb in app.Workbooks]
                except Exception:
                    continue
        except Exception:
            books = []
        if books and messagebox.askyesno(
                "붙임 엑셀", f"지금 엑셀에 열려 있는\n  {os.path.basename(books[0])}\n"
                "을(를) 붙임으로 쓸까요?\n\n[아니요]를 누르면 파일을 직접 고릅니다.", parent=self.root):
            src = books[0]
        if not src:
            src = filedialog.askopenfilename(
                title="붙임으로 올릴 엑셀 고르기", parent=self.root,
                initialdir=os.path.expanduser("~\\Downloads"),
                filetypes=[("엑셀", "*.xlsx *.xlsm *.xls"), ("모든 파일", "*.*")])
            if not src:
                return
        pii_guard.remove(self.renewal_attach)
        self.renewal_attach = ""
        result_txt = ""
        self.result_counts = None
        try:
            if explain_result.is_result_attach(name):   # 소명결과: 비고(초과 여부)를 적고 수를 세어 공문 표에 넣는다
                self.renewal_attach, self.result_counts, hs = explain_result.make(src, pii_guard.temp_dir(), name)
                self.result_hs, self.result_src, self.result_dirty = hs, src, False
                self.inherit_open = "부적격" if explain_result.unfit_list(hs) else self.inherit_open
                result_txt = ("\n\n비고 칸에 초과 여부를 적었고, 공문 표에 수를 넣었습니다.\n"
                              + explain_result.summary(self.result_counts)
                              + self._set_evict_option(self.current, hs))    # 퇴거대상 → 2안 해지 통보 수신자
                # 갱신월: 갱신계약시작일 하루 전(계약만료일)의 달 — 예: 시작 2027-02-01 → 만료 1월 31일 → 1월 갱신
                end, month = explain_result.expiry_and_month(hs)
                self.result_month = month
                if month and "갱신월" in self.date_widgets:
                    self.date_widgets["갱신월"].set_date(month)
                    result_txt += f"\n\n갱신월: {month.year}년 {month.month}월 (계약만료일 {dtpl.fmt_date(end, '일')})"
                    self.log(f"  · 갱신월 {month:%Y-%m} — 갱신계약시작일 하루 전 계약만료일 {end:%Y-%m-%d}")
                self._refresh()
            else:
                self.renewal_attach = renewal_targets.make_attachment(src, None, pii_guard.temp_dir(), name=name)
            self.renewal_attach_error = ""
        except Exception as ex:
            self.log(f"⚠️ 붙임 엑셀(암호)을 만들지 못했습니다 — {type(ex).__name__} {ex}")
            self.renewal_attach_error = attach_fix(ex)
            messagebox.showerror("붙임 엑셀", f"붙임 엑셀(암호)을 만들지 못했습니다.\n\n이유: {self.renewal_attach_error}",
                                 parent=self.root)
            self._show_renewal_attach()
            return
        self.log(f"붙임 파일을 만들었습니다: {os.path.basename(self.renewal_attach)} (원본 {os.path.basename(src)})")
        self._show_renewal_attach()
        rec_txt = self._regular_counts(src)          # 주택정기: 세대주·배우자·세대원 수 → 자격검증 기록
        messagebox.showinfo("붙임 엑셀", f"붙임 파일: {os.path.basename(self.renewal_attach)}\n"
                                       f"(열기 암호 {renewal_targets.ATTACH_PASSWORD}, 홈넷 작성 때 첨부파일로 올립니다)"
                                       + result_txt + rec_txt, parent=self.root)

    def _regular_counts(self, src: str) -> str:
        """WISE 자격검색 요청관리(주택소유정기) 엑셀의 관계 칸으로 세대주·배우자·세대원을 세어
        나의 자격검증 기록(주택정기 탭, 검색월 줄)에 넣는다(사용자 요청 2026-12-02). 돌려주는 값: 안내 글."""
        import verify_log as vl
        sheet, month = self._record_month(self._values()[1])
        if sheet is None or sheet.key != vl.REGULAR.key:
            return ""
        try:
            c = renewal_targets.household_counts(renewal_targets.workbook_rows(src))
        except Exception as ex:
            self.log(f"⚠️ 세대주·배우자·세대원을 세지 못했습니다 — {type(ex).__name__} {ex}")
            return "\n\n⚠ 세대주·배우자·세대원 수를 세지 못해 자격검증 기록에 넣지 않았습니다."
        if not c:
            return "\n\n⚠ 이 엑셀에서 '관계' 칸을 찾지 못해 자격검증 기록에 넣지 않았습니다.\n" \
                   "(WISE 자격검색 요청관리 > 주택소유정기 > 엑셀다운 파일인지 확인해 주세요)"
        if not month:
            return "\n\n⚠ 검색월을 먼저 넣어 주세요(자격검증 기록의 어느 달 줄에 넣을지 정합니다)."
        label = self._record_name(month)
        new = {k: c[k] for k in vl.COUNT_KEYS}
        try:
            data = vl.store_load()
            rec = next((r for r in reversed(data[vl.REGULAR.key])
                        if str(r.get("입주자격검색", "")).strip() == label), None)
            if rec is not None:
                old = {k: rec.get(k) for k in vl.COUNT_KEYS}
                if any(v not in ("", None) for v in old.values()) and old != new and not messagebox.askyesno(
                        "자격검증 기록", f"자격검증 기록 주택정기 {label} 줄에 이미 적힌 수가 있습니다.\n"
                        f"  지금: 세대주 {old['세대주']} · 배우자 {old['배우자']} · 세대원 {old['세대원']}\n"
                        f"  엑셀: 세대주 {new['세대주']} · 배우자 {new['배우자']} · 세대원 {new['세대원']}\n\n"
                        "엑셀 수로 바꿀까요?", parent=self.root):
                    return "\n\n자격검증 기록은 그대로 두었습니다."
                values = dict(rec)
            else:
                values = {"입주자격검색": label, vl.status_key(vl.REGULAR): vl.REGULAR.status_default}
            values.update(new)
            if c.get("요청일") and not values.get("요청일"):
                values["요청일"] = c["요청일"]
            vl.store_write(vl.REGULAR, values, rec["_row"] if rec is not None else 0)
        except Exception as ex:
            self.log(f"⚠️ 자격검증 기록에 넣지 못했습니다 — {type(ex).__name__} {ex}")
            return f"\n\n⚠ 자격검증 기록에 넣지 못했습니다: {ex}"
        total = sum(new.values())
        self.log(f"자격검증 기록(주택정기 {label}): 세대주 {new['세대주']} · 배우자 {new['배우자']} · "
                 f"세대원 {new['세대원']} (총 {total})")
        self._load_verify_book(force=True)            # 공문의 검색대상자 인원 등에 바로 반영
        win = getattr(self, "_verify_win", None)
        if win is not None and win.winfo_exists():
            try:
                win.reload()
            except Exception:
                pass
        return (f"\n\n자격검증 기록(주택정기 {label})에 넣었습니다.\n"
                f"  세대주 {new['세대주']} · 배우자 {new['배우자']} · 세대원 {new['세대원']} (총 {total}명)")

    def _show_renewal_attach(self):
        """맨 위 갱신대상 줄의 상태 글자 옆에 붙임 파일 이름을 보여 준다."""
        label = getattr(self, "renewal_attach_label", None)
        if label is not None and label.winfo_exists():
            ok = bool(self.renewal_attach) and os.path.isfile(self.renewal_attach)
            label.config(text=f"📎 붙임: {os.path.basename(self.renewal_attach)}" if ok else "")

    def _pick_upload(self):
        # WISE 자격자 확정처리 엑셀이 열려 있으면 그것으로 수신자·갱신월을 넣는다(갱신계약 체결안내 등)
        try:
            opened = renewal_targets.open_target_lists(check=renewal_targets.is_qualified_list)
        except Exception as ex:
            opened = []
            self.log(f"열린 엑셀을 읽지 못했습니다 — {type(ex).__name__} {ex}")
        if opened and messagebox.askyesno(
                "자격자 확정처리 엑셀", f"지금 엑셀에 열려 있는 자격자 확정처리 엑셀\n  {os.path.basename(opened[0][0])}\n"
                "을(를) 수신자로 쓸까요? (저장하지 않은 화면 값을 그대로 읽습니다)\n\n[아니요]를 누르면 파일을 직접 고릅니다.",
                parent=self.root):
            self._use_qualified(*opened[0])
            return
        path = filedialog.askopenfilename(
            title="홈넷 수신자 업로드용 엑셀 고르기", parent=self.root,
            initialdir=os.path.dirname(self.upload_path or self.roster_path) or os.path.expanduser("~\\Desktop"),
            filetypes=[("엑셀", "*.xlsx *.xls *.csv"), ("모든 파일", "*.*")])
        if not path:
            return
        try:
            rows = renewal_targets.load_rows(path)
        except Exception:
            rows = None
        if rows and renewal_targets.is_qualified_list(rows):
            self._use_qualified(path, rows)
            return
        self._change_upload(path)
        self.log(f"수신자 업로드 엑셀: {path}")

    def _use_qualified(self, src: str, rows: list):
        """WISE 자격자 확정처리 엑셀 → '단지 동 호 계약자 귀하' 수신자 엑셀(동·호·이름만, 임시 폴더)
        + 갱신월(BS '갱신계약 후 임대조건' 임대시작의 전달)."""
        try:
            people = renewal_targets.parse(rows, with_name=True)
        except ValueError as ex:
            messagebox.showerror("자격자 확정처리 엑셀", str(ex), parent=self.root)
            return
        prefix = self._complex_values().get("단지약칭", "")
        out = explain_list.write_upload(people, os.path.join(pii_guard.temp_dir(), "자격자확정_수신자.xlsx"), prefix)
        self._change_upload(out)
        month = renewal_targets.renewal_month(rows)
        month_txt = ""
        if month and "갱신월" in self.date_widgets:
            try:
                self.date_widgets["갱신월"].set_date(month)
                month_txt = f"\n갱신월: {month.year}년 {month.month}월 (갱신 후 임대시작일의 전달)"
                self._refresh()
            except Exception as ex:
                self.log(f"⚠️ 갱신월을 넣지 못했습니다 — {ex}")
        self.log(f"자격자 확정처리 엑셀: {src} — {len(people)}세대를 수신자 엑셀에 넣었습니다." + month_txt.replace("\n", " "))
        messagebox.showinfo("자격자 확정처리 엑셀", f"{len(people)}세대를 수신자로 넣었습니다.{month_txt}\n\n"
                                               f"예) {people[0].receiver(prefix)}", parent=self.root)

    def _change_upload(self, path: str):
        """수신자 엑셀을 고르거나 뺀다. 받는 분 이름·동호 칸이 보일지 달라지므로 입력칸을 다시 그린다."""
        self._set_upload(path, refresh=False)
        self._build_inputs(keep=True)
        self._refresh()

    def _set_upload(self, path: str, refresh: bool = True):
        if path != self.upload_path or (path and self.upload_count is None):
            self.upload_count = None
            if path:
                try:                              # 개인정보 원칙: 주민번호·전화번호가 섞인 명단은 받지 않는다
                    pii_guard.check_upload(roster.upload_names(path))
                except pii_guard.PrivacyStop as ex:
                    messagebox.showerror("개인정보 보호 — 작업 중지", str(ex), parent=self.root)
                    path = ""
                except Exception:
                    pass
            if path:
                try:
                    self.upload_count = roster.count_upload(path)
                except Exception as ex:
                    self.log(f"⚠️ 수신자 엑셀의 인원을 세지 못했습니다 — {ex}")
        self.upload_path = path
        label = getattr(self, "upload_label", None)
        if label is None or not label.winfo_exists():     # 이 서식엔 공통 업로드 줄이 없다(선택안 서식 등)
            if refresh:
                self._refresh()
            return
        if path:
            n = f" ({self.upload_count}세대)" if self.upload_count is not None else ""
            self.upload_label.config(text=f"✅ {os.path.basename(path)}{n}",
                                     foreground="#1a7f37")
            self.upload_clear.pack(side="left")
        else:
            hinted = bool(getattr(self.current, "upload_hint", "")) if self.current is not None else False
            self.upload_label.config(text="" if hinted else "여러 명에게 보낼 때 여기서 엑셀을 고르세요",
                                     foreground=UPLOAD_FG)   # 서식 안내 글이 있으면 기본 글은 뺀다
            self.upload_clear.pack_forget()
        if refresh:
            self._refresh()

    def _values(self) -> tuple[dict, dict]:
        values = self._info_values()
        if self.name_entry is not None:
            values["이름"] = self.name_entry.get().strip()
        if self.addr_entry is not None:
            values["주소"] = self.addr_entry.get().strip()
        if self.upload_path and self.upload_count is not None:
            values["세대수"] = str(self.upload_count)
        for label, e in getattr(self, "text_widgets", {}).items():
            values["입력:" + label] = e.get().strip()
        dates = {}
        for label, de in self.date_widgets.items():
            try:
                dates[label] = de.get_date()
            except Exception:
                pass
        for label in getattr(self, "auto_dates", []):
            v = auto_date_rule(label, dates)(dates, dt.date.today())
            if v:
                dates[label] = v
        # 차수로 찾아 둔 결과 통보일: 지금 차수와 같을 때만 쓴다
        found_round, found = getattr(self, "found", ("", {}))
        if found_round and found_round == self._round():
            dates.update({k: v for k, v in found.items() if k in getattr(self, "found_labels", [])})
        rec = self._verify_record(dates)
        if rec:
            for k in RECORD_COUNTS:
                if rec.get(k) not in ("", None):
                    values[dtpl.RECORD_PREFIX + k] = str(rec[k])
            if rec.get("차수") not in ("", None):
                values[dtpl.RECORD_PREFIX + "차수"] = re.sub(r"\D", "", str(rec["차수"]))
        # 영구임대(08): 표가 수급 · 일반(비수급) 두 묶음 — 자격검증 기록의 두 줄에서 요청건수를 넣는다
        self._perm_values(values, dates)
        # 소명대상 엑셀: 구분별 소명대상 세대수(ⓒ, 소명요청 세대수·건수)와 소명제외(ⓑ = 자격검색 세대수ⓐ − ⓒ)
        if self.explain_people is not None and not (self.current is not None and self._none(self.current)):
            total = values.get(dtpl.RECORD_PREFIX + "세대주")
            for k, v in explain_list.table_counts(self.explain_people, total).items():
                values[dtpl.RECORD_PREFIX + k] = v
        # 소명결과 엑셀(붙임 자격검색 소명 결과): 14번 공문 표의 소명요청·결과 건수
        if self.result_counts:
            for k, v in self.result_counts.items():
                values[dtpl.RECORD_PREFIX + k] = str(v)
            if not values.get(dtpl.RECORD_PREFIX + "총계"):
                values[dtpl.RECORD_PREFIX + "총계"] = str(self.result_counts.get("소명총계", ""))

        for key, link in self._link_specs(dates).items():
            values[key] = link.fallback
        return values, dates

    def _doc_values(self, t: dtpl.Template) -> tuple[dict, dict]:
        """그 안을 채울 값과 날짜."""
        values, dates = self._values()
        values.update(getattr(t, "extra_values", {}))  # 세대마다 만든 안(해지 안내문)의 그 세대 값
        return dtpl.masked_values(t, values), dates    # 머리말 '가림:' 칸은 이름 가운데를 가린다

    def _body_html(self, d: dtpl.Template, body: str, links: list) -> str:
        """홈넷에 넣을 본문. 한글파일 본문(서식 폴더의 한글본문)이 있으면 그것을 그대로 채워 쓴다(줄·표·글자 모양 원본 그대로)."""
        src = d.hangul_html
        if src:
            try:
                with open(src, encoding="utf-8") as f:
                    raw = f.read()
                values, dates = self._doc_values(d)
                html = dtpl.fill_hangul(raw, values, dates, d.extras)
                for link in links:      # 관련 문서번호 자리는 홈넷 [문서링크]로 넣는다
                    html = dtpl.hangul_replace(html, link.fallback, link.mark)
                return html
            except OSError as ex:
                self.log(f"⚠️ 한글 본문을 읽지 못해 서식 글로 넣습니다: {ex}")
        for link in links:
            body = body.replace(link.fallback, link.mark, 1)
        return dtpl.to_html(body, hwp=True, emph=not d.internal)

    def _filled(self, doc: dtpl.Template | None = None) -> tuple[str, str, str]:
        """(제목, 수신자, 본문 텍스트). doc을 주지 않으면 1안(고른 서식)."""
        t = doc or self.current
        values, dates = self._doc_values(t)
        title = dtpl.fill(t.title, values, dates, t.extras)
        if t is self.current and self._none(t):
            title = dtpl.add_title_note(title, t.none_label)
        if t.internal:
            receiver = dtpl.INTERNAL
        elif self._upload_for(t):
            receiver = f"엑셀 업로드({os.path.basename(self._upload_for(t))})"
        elif self.option_docs.get(t.file_name) is t:      # 선택안은 그 안의 엑셀 명단이 수신자
            receiver = "⚠ 이 안의 수신자 엑셀을 골라 주세요"
        else:
            receiver = dtpl.fill_receiver(t.receiver, values)
            extra = self._extra_names(t)        # 수신자 2, 3 …: 홈넷에서 ';'로 나눠 한 분씩 넣는다
            if extra:
                receiver = "; ".join([receiver] + [dtpl.fill_receiver(t.receiver, {**values, "이름": n, "주소": ""})
                                                   for n in extra])
        body = dtpl.fill(t.body, values, dates, t.extras)
        if getattr(self, "proof_on", False):     # [올바른 문서 만들기]: 넣은 날짜·금액 등도 규칙대로
            title, body = proofread.fix_title(title)[0], proofread.fix(body)[0]
        return title, receiver, body

    def _proofread(self):
        """[올바른 문서 만들기]: 공문서 작성 규칙(날짜·시간·금액 표기, 항목 기호, 붙임, 끝 표시, 행정용어)에
        맞지 않는 곳을 찾아 고친다. 서식 본문도 고치고, 이후 넣는 값도 자동으로 맞춘다."""
        if self.current is None:
            return
        if self.edit_mode:                   # 본문을 직접 고치는 중이면 그 글을 고친다
            text = self.preview.get("1.0", "end").rstrip("\n")
            new, changes = proofread.fix(text)
            if changes:
                self.preview.delete("1.0", "end")
                self.preview.insert("1.0", new)
                self._tag_fields()
        else:
            changes = []
            for t, _r, b in self._all_filled():      # 지금 보이는 글(값을 넣은 본문) 기준으로 알려 준다
                changes += proofread.fix_title(t)[1] + proofread.fix(b)[1]
            touched = False
            for d in self._docs():                    # 서식 본문도 고쳐 둔다([고친 내용을 서식에 저장]으로 남길 수 있게)
                nb, c1 = proofread.fix(d.body)
                nt, c2 = proofread.fix_title(d.title)
                if c1 or c2:
                    d.body, d.title, touched = nb, nt, True
            self.proof_on = True
            self._refresh()
            if touched:
                self.save_btn.pack(side="left", padx=6, after=self.proof_btn)
        if changes:
            self.log(f"✔ 올바른 문서 만들기: {len(changes)}곳을 고쳤습니다.")
            self.mode_hint.config(text=f"✔ 공문서 규칙대로 {len(changes)}곳을 고쳤습니다.")
            messagebox.showinfo("올바른 문서 만들기", f"틀린 곳 {len(changes)}곳을 고쳤습니다.\n\n"
                                + proofread.summary(changes)
                                + ("" if self.edit_mode else
                                   "\n\n이 문서는 이제 이름·날짜를 바꿔 넣어도 같은 규칙으로 맞춰 줍니다.\n"
                                   "홈넷에 작성할 때 낱말이 줄 끝에서 끊기면 자간을 조절해 한 줄에 맞춥니다.\n"
                                   "다음에도 이대로 쓰려면 [고친 내용을 서식에 저장]을 누르세요."))
        else:
            self.mode_hint.config(text="✔ 공문서 규칙에 맞습니다.")
            messagebox.showinfo("올바른 문서 만들기", "✅ 고칠 곳이 없습니다. 공문서 작성 규칙에 맞습니다.\n\n"
                                "(날짜·시간·금액 표기, 항목 기호 순서, 붙임, '끝.' 표시, 행정용어를 살폈습니다)\n\n"
                                "홈넷에 작성할 때 낱말이 줄 끝에서 끊기면 자간을 조절해 한 줄에 맞춥니다.")

    def _tag_fields(self):
        """본문 직접 고치기 화면에서 {이름}·{날짜:…} 빈칸을 파란색으로."""
        start = "1.0"
        while True:
            pos = self.preview.search(r"\{[^{}]+\}", start, stopindex="end", regexp=True,
                                      count=(cnt := tk.IntVar()))
            if not pos:
                break
            end = f"{pos}+{cnt.get()}c"
            self.preview.tag_add("field", pos, end)
            start = end

    def _all_filled(self) -> list[tuple[str, str, str]]:
        """작성할 안마다 (제목, 수신자, 본문)."""
        return [self._filled(d) for d in self._docs()]

    def _mark_required(self):
        """꼭 넣어야 하는 칸: 비어 있으면 이름표를 빨갛게, 채우면 원래 색으로."""
        for lb, e in getattr(self, "required", []):
            if not lb.winfo_exists():
                continue
            lb.config(foreground="#c62828" if not e.get().strip() else BROWN)

    def _refresh(self):
        if self.current is None:
            return
        self._sync_edit_btn()
        self._apply_record()
        self._mark_required()
        if self.edit_mode:
            return
        filled = self._all_filled()
        title, receiver, body = filled[0]
        if getattr(self, "auto_label", None) is not None:
            _, dates = self._values()
            n = self._round()
            parts = [f"{lb} {dtpl.fmt_date(dates[lb], '년월' if lb in DATE_MONTH_AUTO else '일')}"
                     f" ({AUTO_DATE_NOTES.get(lb, '갱신월 말일')})"
                     for lb in self.auto_dates if lb in dates]
            parts += [f"{lb} {dtpl.fmt_date(dates[lb], '일')} ({n}차 결과 통보 문서 날짜)" if lb in dates
                      else f"{lb}: 차수를 넣고 Enter를 누르면 홈넷에서 찾아 넣습니다"
                      for lb in self.found_labels]
            self.auto_label.config(text="자동: " + ",  ".join(parts))
        more = len(filled) - 1
        self.title_var.set(title + (f"   (+ {'2안' if more == 1 else f'2안～{more + 1}안'})" if more else ""))
        self.recv_var.set(receiver)
        self.preview.config(state="normal")
        self.preview.delete("1.0", "end")
        shown = dtpl.to_preview_text(body)
        for no, (t2, r2, b2) in enumerate(filled[1:], 2):
            shown += (f"\n\n━━━━━━━━━━ {no}안 ━━━━━━━━━━\n제목: {t2}\n수신자: {r2}\n\n"
                      + dtpl.to_preview_text(b2))
        self.preview.insert("1.0", shown)
        for i, line in enumerate(shown.split("\n"), 1):   # 표 줄은 옅은 바탕으로 구분
            if line.startswith("    ▏"):
                self.preview.tag_add("table", f"{i}.0", f"{i}.end")
        everything = "\n".join("\n".join(x) for x in filled)
        self._highlight(dtpl.leftovers(everything))
        self.preview.config(state="disabled")
        left = dtpl.leftovers(everything)
        self.warn_var.set(("⚠ 아직 채우지 않은 칸이 있습니다(빨간 표시): " + ", ".join(left[:8])
                           + (" …" if len(left) > 8 else "")
                           + "\n   필요하면 [✏ 본문 직접 고치기]로 고치거나, 홈넷에서 작성 후 고쳐 주세요.")
                          if left else "✅ 빈칸이 모두 채워졌습니다.")
        self.mode_hint.config(text="")

    def _highlight(self, words: list[str]):
        for w in words:
            start = "1.0"
            while True:
                pos = self.preview.search(w, start, stopindex="end")
                if not pos:
                    break
                end = f"{pos}+{len(w)}c"
                self.preview.tag_add("blank", pos, end)
                start = end

    def _sync_edit_btn(self):
        """한글 원본 서식이면 [본문 직접 고치기]를 숨기고 안내를 보인다."""
        hangul = self.current is not None and bool(self.current.hangul_html)
        if hangul and not self.edit_mode:
            self.mode_btn.pack_forget()
            if not self.hangul_hint.winfo_ismapped():
                self.hangul_hint.pack(side="left", padx=(0, 8), before=self.proof_btn)
        else:
            self.hangul_hint.pack_forget()
            if not self.mode_btn.winfo_ismapped():
                self.mode_btn.pack(side="left", before=self.proof_btn)

    def _toggle_edit(self):
        if self.current is None:
            return
        t = self.current
        if not self.edit_mode and t.hangul_html:     # 한글 원본 서식은 홈넷에서 고친다
            return
        if not self.edit_mode:
            self.edit_mode = True
            # 본문을 펼친다(평소에는 접어 두고 제목·수신자·빈칸 안내만 보인다)
            self.preview_box.pack_configure(fill="both", expand=True)
            self.preview.pack(fill="both", expand=True, padx=6, pady=4, before=self.warn_label)
            self._fit_inputs()
            self.preview.config(state="normal")
            self.preview.delete("1.0", "end")
            self.preview.insert("1.0", t.body)
            start = "1.0"
            while True:     # {이름}·{날짜:…} 빈칸은 파란색으로 보여 준다
                pos = self.preview.search(r"\{[^{}]+\}", start, stopindex="end", regexp=True,
                                          count=(cnt := tk.IntVar()))
                if not pos:
                    break
                end = f"{pos}+{cnt.get()}c"
                self.preview.tag_add("field", pos, end)
                start = end
            self.mode_btn.config(text="✔ 고치기 끝 (본문 닫기)")
            self.save_btn.pack(side="left", padx=6, after=self.mode_btn)
            self.mode_hint.config(text="")
        else:
            t.body = self.preview.get("1.0", "end").rstrip("\n")
            self.edit_mode = False
            self.mode_btn.config(text="✏ 본문 직접 고치기")
            self.save_btn.pack_forget()
            self.preview.pack_forget()
            self.preview_box.pack_configure(fill="x", expand=False)
            self._fit_inputs()
            self._refresh()
            self.mode_hint.config(text="")

    def _save_template(self):
        t = self.current
        if t is None:
            return
        if self.edit_mode:
            t.body = self.preview.get("1.0", "end").rstrip("\n")
        if not messagebox.askyesno("서식 저장", f"「{t.label}」 서식 파일을 고친 내용으로 바꿉니다.\n"
                                              "다음부터 이 내용으로 시작합니다. 저장할까요?"):
            return
        try:
            dtpl.save(t)
        except OSError as ex:
            messagebox.showerror("저장 실패", str(ex))
            return
        self.log(f"✅ 서식 저장: {t.path}")

    def _current_body(self) -> str:
        if self.edit_mode:
            self._toggle_edit()
        return self._filled()[2]

    def _open_preview(self):
        if self.current is None:
            return
        self._current_body()
        for i, (title, receiver, body) in enumerate(self._all_filled()):
            path = os.path.join(paths.sub_dir("output"), "미리보기.html" if i == 0 else f"미리보기_{i + 1}안.html")
            with open(path, "w", encoding="utf-8") as f:
                f.write(dtpl.preview_html(title, receiver,
                                           dtpl.to_html(body, emph=receiver != dtpl.INTERNAL)))
            webbrowser.open("file:///" + path.replace("\\", "/"))

    def _doc_info(self, title: str) -> homnet_draft.DocInfo:
        try:
            grades = sorted({int(x) for x in self.closed.get().replace(" ", "").split(",") if x})
        except ValueError:
            raise ValueError("단지기본정보의 '비공개 호'는 숫자로 적어 주세요. 예: 6") from None
        if any(g < 1 or g > 8 for g in grades):
            raise ValueError("비공개 호는 1~8 사이 숫자입니다.")
        if self.public_type.get() == "비공개" and not grades:
            raise ValueError("비공개로 할 때는 비공개 호를 적어 주세요. 예: 6")
        return homnet_draft.DocInfo(
            title=title, public_type=self.public_type.get(), closed_grades=grades,
            security=homnet_draft.SECURITY_GRADES.get(self.security.get(), "1"),
            binder=self.binder.get().strip())

    def _create_draft(self):
        if self.current is None:
            messagebox.showinfo("서식 선택", "[서식 고르기]에서 서식을 먼저 골라 주세요.")
            return
        self._current_body()
        if not self._result_attach_ready():
            return
        docs = self._docs()
        filled = self._all_filled()
        self._explain_files_ready()           # 메모리의 소명 명단 → 임시 엑셀(올린 뒤 바로 지움)
        # 수신자는 내부결재가 아닌 안에만, 안마다 그 안의 엑셀로 넣는다
        uploads = ["" if d.internal else self._upload_for(d) for d in docs]
        no_excel = [f"{i}안" for i, (d, u) in enumerate(zip(docs, uploads), 1)
                    if not d.internal and not u and self.option_docs.get(d.file_name) is d]
        if no_excel:   # 선택안(소명 안내문)은 그 안의 엑셀 명단이 수신자다
            messagebox.showwarning("수신자 엑셀", f"{', '.join(no_excel)}의 수신자 엑셀을 골라 주세요.\n"
                                                "(안마다 [📎 고르기]로 그 안에 보낼 명단 엑셀을 고릅니다)")
            return
        missing = [u for u in uploads if u and not os.path.isfile(u)]
        if missing:
            messagebox.showwarning("엑셀 없음", "수신자 업로드 엑셀을 찾을 수 없습니다.\n" + "\n".join(missing))
            return
        needs_name = (any(not d.internal and d.uses("이름") and not u for d, u in zip(docs, uploads))
                      or all(d.internal for d in docs))
        if (needs_name and self.name_entry is not None
                and not self.name_entry.get().strip()):
            messagebox.showwarning("이름 필요", "받는 분 이름을 넣어 주세요.")
            self.name_entry.focus_set()
            return
        hid, hpw = self.homnet_id.get().strip(), self.homnet_pw.get()
        if not (hid and hpw):
            messagebox.showwarning("계정 필요", "단지기본정보에서 홈넷 아이디와 비밀번호를 넣어 주세요.")
            self._show_complex()
            return
        # 차수로 찾는 결과 통보일을 아직 못 찾았으면 먼저 찾는다
        if self.found_labels and self.found[0] != self._round():
            if not self._round():
                messagebox.showwarning("차수 필요", "차수를 숫자로 넣어 주세요. 예: 34")
                self.text_widgets["차수"].focus_set()
                return
            self.log(f"{self._round()}차 날짜를 홈넷에서 찾은 뒤 이어서 작성합니다...")
            self._lookup_round(then=self._create_draft)
            return
        try:
            parts = []
            dates = self._values()[1]
            for d, (t, r, b), up in zip(docs, filled, uploads):
                links = self._doc_links(d, dates)
                parts.append(homnet_draft.DraftPart(self._doc_info(t), r, self._body_html(d, b, links), up,
                                                    doc_links=links, external_receiver=d.external_receiver,
                                                    fit_spacing=getattr(self, "proof_on", False)))
            attach = ""
            if ((self.current.receiver_convert == "갱신대상생성" or self.current.attach_excel) and self.renewal_attach
                    and os.path.isfile(self.renewal_attach) and parts):
                attach = self.renewal_attach
                parts[0].attachments = [attach]      # 1안(내부결재)의 첨부파일로
            hwps = []
            hname = renewal_notice.file_name(self.current.attach_hwp)
            if hname and parts and not renewal_notice.has_template(hname):
                if not messagebox.askyesno(
                        "붙임 한글", f"'{hname}' 한글 파일을 아직 넣지 않았습니다.\n"
                        "(위 📎 붙임 한글 줄의 [한글파일 넣기]로 우리 단지 파일을 한 번 넣어 두면 다음부터 날짜만 바꿔 붙입니다)\n\n"
                        "이번에는 붙임 한글 없이 작성할까요?", parent=self.root):
                    return
                hname = ""
            if hname and parts:    # 날짜를 채운 단지 한글 파일: 1안('붙임1 …', 엑셀보다 앞)과 안내문 안('붙임 …')에
                try:
                    hwp, changed = renewal_notice.make(dates, pii_guard.temp_dir(), name=hname)
                except (OSError, KeyError, ValueError) as ex:
                    raise ValueError(f"붙임 한글 안내문을 만들지 못했습니다.\n{ex}") from ex
                warn = renewal_notice.warning(changed)
                if warn and not messagebox.askyesno(
                        "붙임 한글", warn + "\n\n이대로 붙이고 계속할까요?\n"
                        "([아니요]: 작성을 멈춥니다 — 붙임 한글 줄의 [열기]로 고칠 수 있습니다)", parent=self.root):
                    pii_guard.remove(hwp)
                    return
                hwps.append(hwp)
                for i, (d, p) in enumerate(zip(docs, parts)):
                    if i == 0:
                        p.attachments = [hwp] + list(p.attachments)
                    elif not d.internal:
                        if len(hwps) < 2:
                            hwps.append(renewal_notice.copy_for_notice(hwp, hname))
                        p.attachments = list(p.attachments) + [hwps[1]]
                self.log("붙임 한글을 만들었습니다: " + ", ".join(os.path.basename(h) for h in hwps)
                         + f" (날짜 바꿈: {renewal_notice.summary(changed)})")
        except ValueError as ex:
            messagebox.showwarning("확인", str(ex))
            return
        left = dtpl.leftovers("\n".join("\n".join(x) for x in filled))
        many = len(filled) > 1
        msg = "홈넷 표준기안문을 아래 내용으로 작성합니다.\n\n" + "".join(
            (f"[{i}안] " if many else "") + f"제목: {t}\n" + ("      " if many else "") + f"수신자: {r}\n\n"
            for i, (t, r, _) in enumerate(filled, 1))
        all_attach = list(dict.fromkeys(a for p in parts for a in p.attachments))
        if all_attach:
            msg += "첨부파일: " + ", ".join(os.path.basename(a) for a in all_attach) + "\n\n"
        title, receiver = filled[0][0], " / ".join(r for _, r, _ in filled)
        if left:
            msg += f"⚠ 아직 채우지 않은 칸이 있습니다: {', '.join(left[:6])}\n  (작성 후 홈넷에서 고쳐도 됩니다)\n\n"
        if (self.current.receiver_convert == "갱신대상생성" or self.current.attach_excel) and not attach:
            why = getattr(self, "renewal_attach_error", "") or "엑셀을 넣지 않았거나, 넣은 뒤 다른 서식으로 옮겨 빠졌습니다."
            msg += f"⚠ 붙임 엑셀(암호) 파일이 없어 첨부하지 않습니다.\n  이유: {why}\n  (맨 위 줄에서 엑셀을 다시 넣으면 첨부됩니다)\n\n"
        msg += "결재올림(상신)은 하지 않습니다. 계속할까요?"
        if not messagebox.askyesno("홈넷에 작성", msg):
            return
        self._save_settings()
        vpn_id, vpn_pw = self.vpn_id.get().strip(), self.vpn_pw.get()

        warns: list[str] = []          # 작성 중 '⚠️/❌' 기록 = 자동으로 못 한 일의 이유(끝나면 창으로 보여 준다)

        def wlog(m):
            if str(m).lstrip().startswith(("⚠", "❌")):
                warns.append(str(m).strip().lstrip("⚠️❌ ").strip())
            self.log(m)

        def work():
            import session
            session.ensure_tunnel(wlog, vpn_id, vpn_pw)
            if not homnet.driver_alive(self.driver):
                self.driver = None
                self.driver = session.open_homnet(hid, hpw, wlog)

            def notify(m):
                self.q.put(("call", lambda: self._busy_info("직접 해 주실 일", m)))
            return homnet_draft.create_drafts(self.driver, parts, log=wlog, notify=notify,
                                              password=hpw)

        values_now = self._values()[0]
        file_name = self.current.file_name
        renewal = dates.get("갱신월") if "갱신월" in self.date_widgets else None

        def ok(todo):
            self._explain_files_done()
            if hwps and not any("첨부:" in s for s in todo):
                for h in hwps:
                    pii_guard.remove(h)
            if attach and not any("첨부:" in s for s in todo):     # 올렸으면 개인정보 파일을 바로 지운다
                pii_guard.remove(attach)
                if self.renewal_attach == attach:
                    self.renewal_attach = ""
            self._write_history(title, receiver, "작성완료(상신 전)")
            self._remember_renewal(file_name, renewal)
            self._carry_over(docs, values_now)
            steps = "\n".join(f"{i}. {s}" for i, s in enumerate(todo, 1))
            self.log("✅ 표준기안문 작성을 마쳤습니다. 브라우저에서 확인하세요.")
            if warns:                  # 첨부·본문 등 자동으로 못 한 일이 있으면 그 이유를 따로 알린다
                why = "\n".join(f"• {w}" for w in dict.fromkeys(warns))
                messagebox.showwarning("자동으로 못 한 일이 있습니다",
                                       f"공문은 작성했지만 아래 일은 자동으로 하지 못했습니다.\n\n[이유]\n{why}\n\n"
                                       f"[브라우저에서 마저 할 일]\n{steps}")
            else:
                messagebox.showinfo("작성 완료", f"브라우저에서 다음을 마저 해 주세요.\n\n{steps}")

        def err(ex):
            self._explain_files_done()
            self._write_history(title, receiver, f"실패: {ex}")
            done = "\n".join(f"• {w}" for w in dict.fromkeys(warns))
            messagebox.showerror("작성 실패", f"공문 작성을 마치지 못했습니다.\n\n[이유]\n{ex}\n\n"
                                             f"[해결 방법]\n{draft_fix(ex)}"
                                             + (f"\n\n[작성 중 남은 기록]\n{done}" if done else "")
                                             + f"\n\n(자세한 기록: KODAS 데이터\\logs\\app_{dt.date.today():%Y%m%d}.log)")

        self.run_bg(work, ok, err, busy="공문 작성 중")

    def _busy_info(self, title, msg):
        """작업 중 창이 안내 창을 가리지 않게 잠깐 숨겼다가 다시 띄운다."""
        bw = getattr(self, "busy_win", None)
        if bw:
            bw.withdraw()
        messagebox.showinfo(title, msg, parent=self.root)
        if bw and getattr(self, "busy_win", None) is bw:
            bw.deiconify()
            bw.lift()

    def _remember_renewal(self, file_name: str, month: dt.date | None) -> None:
        """작성을 마친 공문의 갱신월을 서식별로 저장한다. 다음에 그 서식을 열면 이 달이 들어간다."""
        if month is None:
            return
        self.cfg.setdefault("renewal_months", {})[file_name] = f"{month:%Y-%m}"
        self._save_settings()

    def _carry_over(self, docs: list, values: dict) -> list[str]:
        """서식 머리말 '이월: 받을칸 <- 줄칸'대로 이번 값을 다음 작성 때 처음 값으로 서식에 저장한다.
        (예: 이번 달 누적액 → 다음 달 '전월누적'). 바뀐 칸을 돌려준다."""
        done = []
        for t in docs:
            if not t.carry:
                continue
            calc = dtpl.computed(t, values)
            disk = dtpl.load(t.path)          # 직접 고친(저장 안 한) 본문은 서식에 넣지 않는다
            mine = []
            for dst, src in t.carry:
                v = calc.get(src) or values.get("입력:" + src, "")
                if not v or "오류" in v:
                    continue
                num = dtpl.fmt_number(dtpl.to_number(v)).replace(",", "")
                if dtpl.set_default(disk, dst, num):
                    mine.append(f"{dst}={dtpl.fmt_number(dtpl.to_number(num))}")
            if mine:
                dtpl.save(disk)
                t.title, t.body, t.extras = disk.title, disk.body, disk.extras
                done += mine
        if done:
            self.log("📌 다음 작성 때 쓸 값을 서식에 저장했습니다: " + ", ".join(done))
            if self.current in docs:
                self._build_inputs()
                self._refresh()
        return done

    def _write_history(self, title, receiver, status):
        path = os.path.join(paths.sub_dir("logs"), f"작성이력_{dt.date.today():%Y%m}.csv")
        new = not os.path.exists(path)
        try:
            with open(path, "a", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f)
                if new:
                    w.writerow(["시각", "서식", "제목", "수신자", "상태"])
                w.writerow([f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}",                # 개인정보는 가려 적는다
                            self.current.label if self.current else "", pii_guard.mask(title),
                            pii_guard.mask(receiver), pii_guard.mask(status)])
        except OSError as ex:
            self.log(f"⚠️ 작성 이력 저장 실패: {ex}")

    # ================= 대장 문서 모으기 =================
    def _quality_menu_locked(self):
        """왼쪽 [품질평가서 작성]·파일 메뉴: 품질평가 체크하기처럼 관리자 로그인 뒤에 연다(2026-12-02).
        (튜토리얼은 설명만 하므로 _quality_menu를 바로 부른다)"""
        self._admin_login("품질평가서 작성", self._quality_menu)

    def _quality_menu(self, modal: bool = True):
        """[품질평가서 작성]: ① 초안 작성 / ② 폴더링 / ③ 한글파일 작성 중 고른다
        (2026-11-26: 따로 만든 '품질평가서 작성기'의 기능을 KODAS로 합침 — 같은 창·같은 순서).
        modal=False: 튜토리얼이 열 때(튜토리얼 버튼을 누를 수 있게)."""
        return self._choice_menu("품질평가서 작성", (
            ("① 초안 작성", "평가표 점수·근거 입력,\n대장 참고 초안", self._quality_eval),
            ("② 폴더링", "번호별 증빙을 대장에서 받아\n항목 폴더에 그림으로", self._quality_folder),
            ("③ 한글파일 작성", "1~4권 보고서에\n점수·증빙 사진 넣기", self._quality_report)),
            arrows=True, badge="테스트중", modal=modal)

    def _extras_menu(self):
        """바로가기 [유용한 기능]: 스캔파일 관리하기.
        (권리의무승계 서류 만들기는 2026-12-02 사용자 요청으로 뺌 — 나중에 길잡이 엑셀로 다시 만들 예정, _succession 코드는 남겨 둠)"""
        return self._choice_menu("유용한 기능", (
            ("스캔파일 관리하기", "자동으로 PDF 비밀번호 걸기,\n자동으로 스캔 이미지 용량 줄이기", self._lock_dialog),
            ("신청서 작성", "WISE 수정계약서 PDF로\n보증금 감액·증액 반환 신청서 작성", self._application_dialog)))

    # ================= 유용한 기능: 신청서 작성 (사용자 요청 2026-12-10) =================
    def _application_sidebar(self, win, kind, menu):
        """WISE 왼쪽 메뉴처럼: ⊙ 큰 분류(눌러 접기·펴기) → 초록 '− 묶음' → 테두리 상자 안 'ㄴ 신청서'."""
        HEAD_BG, HEAD_FG, LINE = "#e3e9f1", "#22344a", "#9fb0c4"
        GREEN, BOX_LINE, PICK_BG = "#2e7d1f", "#7ab55c", "#dbeafe"
        side = tk.Frame(win, bg="#f4f6f9", width=230, padx=6, pady=8)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        items = {}

        def mark(*_):
            for f, lab in items.items():
                on = f == kind.get()
                lab.config(bg=PICK_BG if on else "white", fg="#1d4ed8" if on else "#222",
                           font=FONT_B if on else FONT)
        for title, groups in menu:
            head = tk.Frame(side, bg=HEAD_BG, highlightthickness=1, highlightbackground=LINE, cursor="hand2")
            head.pack(fill="x", pady=(0, 4))
            icon = tk.Label(head, text="▼", bg=HEAD_BG, fg="#5b6b80", font=FONT)
            icon.pack(side="left", padx=(8, 4), pady=5)
            tk.Label(head, text=title, bg=HEAD_BG, fg=HEAD_FG, font=FONT_B).pack(side="left", pady=5)
            inner = tk.Frame(side, bg="#f4f6f9")
            inner.pack(fill="x", pady=(0, 6))
            for gname, forms in groups:
                tk.Label(inner, text="− " + gname, bg="#f4f6f9", fg=GREEN, font=FONT_B).pack(anchor="w", padx=4, pady=(2, 3))
                box = tk.Frame(inner, bg="white", highlightthickness=1, highlightbackground=BOX_LINE, padx=4, pady=4)
                box.pack(fill="x", padx=(2, 0))
                for f, short in forms:
                    lab = tk.Label(box, text="ㄴ " + short, bg="white", anchor="w", cursor="hand2", padx=4, pady=6)
                    lab.pack(fill="x")
                    lab.bind("<Button-1>", lambda _e, f=f: kind.set(f))
                    items[f] = lab

            def toggle(_e=None, inner=inner, icon=icon, head=head):
                if inner.winfo_ismapped():
                    inner.pack_forget(); icon.config(text="▶")
                else:
                    inner.pack(fill="x", pady=(0, 6), after=head); icon.config(text="▼")
            for w in (head, *head.winfo_children()):
                w.bind("<Button-1>", toggle)
        kind.trace_add("write", mark)
        mark()

    def _show_picture(self, parent, path, title: str):
        """그림 크게 보기(화면 안에 맞춤). path는 파일 경로 또는 메모리의 PIL 그림."""
        from PIL import Image, ImageTk
        top = tk.Toplevel(parent)
        top.title(title)
        top.transient(parent)
        if isinstance(path, str):
            with Image.open(path) as im:
                im = im.convert("RGB")
        else:
            im = path.copy()
        im.thumbnail((top.winfo_screenwidth() - 80, top.winfo_screenheight() - 140))
        top.img = ImageTk.PhotoImage(im)
        tk.Label(top, image=top.img).pack()
        ttk.Button(top, text="닫기", command=top.destroy).pack(pady=6)
        top.bind("<Escape>", lambda _e: top.destroy())

    def _application_dialog(self):
        """WISE 임대차 수정계약서 PDF → 표준서식 신청서 3가지 중 하나를 채워 한글 파일로 만들고 인쇄한다.
        고객 정보는 저장하지 않는다(만든 파일은 윈도 임시 폴더)."""
        import application_form as af
        win = getattr(self, "_app_win", None)
        if win is not None and win.winfo_exists():
            win.deiconify(); win.lift(); win.focus_force()
            return
        win = tk.Toplevel(self.root)
        self._app_win = win
        win.title("신청서 작성")
        win.transient(self.root)
        kind = tk.StringVar(value=af.REDUCE)
        self._application_sidebar(win, kind, af.MENU)
        body = ttk.Frame(win, padding=14)
        body.pack(side="left", fill="both", expand=True)
        ttk.Label(body, textvariable=kind, font=FONT_B).pack(anchor="w")
        PDF_HELP = ("WISE에서 출력한 임대차 수정계약서 PDF를 넣으면 내용을 읽어 신청서를 채웁니다. "
                    "칸은 고칠 수 있고, [한글파일로 열기]를 누르면 한글에서 열립니다(인쇄는 한글에서).")
        CAP_HELP = ("WISE ① 고객상담관리 ② 전환보증금계산기 화면을 [캡처하기]로 직접 캡처하면 글자를 읽어 칸을 채웁니다. "
                    "아래 예시처럼 빨간 네모 부분이 보이게 캡처하세요. 고객상담관리는 계약이력을 맨 밑까지 내려서, "
                    "계산기는 [납부]·[환불] 탭을 고르고 금액을 넣은 뒤 캡처합니다.")
        help_lbl = ttk.Label(body, text=PDF_HELP, foreground="#555", wraplength=680)
        help_lbl.pack(anchor="w", pady=(2, 8))
        # PDF 끌어다 놓는 네모칸(사용자 요청 2026-12-10: 보이게). 칸 안 '넣기' 버튼을 file_drop이 찾아 누른다
        top = tk.Frame(body, bg="#eef5ff", highlightthickness=2, highlightbackground="#4a8fe0",
                       highlightcolor="#4a8fe0", cursor="hand2", padx=16, pady=14)
        top.pack(fill="x")
        src = tk.StringVar(value="아직 넣지 않았습니다")
        zone_lbl = tk.Label(top, text="📄  수정계약서 PDF를 이 네모칸 안에 끌어다 놓으세요",
                            bg="#eef5ff", fg="#1d4f91", font=FONT_B, cursor="hand2")
        zone_lbl.pack(anchor="center")
        zone_sub = tk.Label(top, text="또는 아래 단추를 눌러 고르기", bg="#eef5ff", fg="#666", cursor="hand2")
        zone_sub.pack(anchor="center", pady=(2, 6))
        ttk.Button(top, text="📎 수정계약서 PDF 넣기", style="Accent.TButton",
                   command=lambda: pick()).pack(anchor="center")
        tk.Label(top, textvariable=src, bg="#eef5ff", fg="#1a7f37", font=FONT_B).pack(anchor="center", pady=(6, 0))
        for w_ in (top, zone_lbl, zone_sub):            # 칸을 눌러도 고르기 창
            w_.bind("<Button-1>", lambda _e: pick())
        caps = ttk.Frame(body)                  # 수정가계약서: 캡처 2장(사용자 요청 2026-12-10, PDF 대신)
        cap_ui = {}
        for i, (key, title) in enumerate(af.CAPTURES):
            box = ttk.Frame(caps, padding=(0, 0, 18, 0))
            box.grid(row=0, column=i, sticky="nw")
            ttk.Label(box, text=f"{i + 1}. {title}", font=FONT_B).pack(anchor="w")
            pic = tk.Label(box, cursor="hand2", bd=1, relief="solid")
            pic.pack(anchor="w", pady=4)
            note = ttk.Label(box, text="예시 — 개인정보는 가렸습니다 (누르면 크게)", foreground="#777")
            note.pack(anchor="w")
            row = ttk.Frame(box)
            row.pack(anchor="w", pady=(4, 0))
            ttk.Button(row, text=f"📷 {title} 캡처하기", style="Accent.TButton",
                       command=lambda k=key: capture(k)).pack(side="left")
            cap_ui[key] = {"pic": pic, "note": note, "image": None, "lines": None, "img": None}
        kind.trace_add("write", lambda *_: fill())
        warn = ttk.Label(body, foreground="#b45309", wraplength=680, justify="left")
        warn.pack(anchor="w")
        btns = ttk.Frame(body)                  # 아래 단추는 늘 보이게 먼저 아래에 붙이고, 칸 영역은 스크롤(2026-12-10)
        btns.pack(side="bottom", fill="x", pady=(6, 0))
        # 채운 칸은 접어 두고 [▶ 채운 내용 보기·고치기]를 누르면 펼친다(사용자 요청 2026-12-10)
        fold = ttk.Button(body, command=lambda: toggle())
        holder = ttk.Frame(body)
        holder.pack(fill="both", expand=True, pady=(6, 0))
        bg = ttk.Style().lookup("TFrame", "background") or "#fafafa"
        canvas = tk.Canvas(holder, highlightthickness=0, borderwidth=0, bg=bg)
        vsb = ttk.Scrollbar(holder, orient="vertical", command=canvas.yview)
        hsb = ttk.Scrollbar(holder, orient="horizontal", command=canvas.xview)
        canvas.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        vsb.pack(side="right", fill="y")
        hsb.pack(side="bottom", fill="x")
        canvas.pack(side="left", fill="both", expand=True)
        grid = ttk.Frame(canvas)
        canvas.create_window((0, 0), window=grid, anchor="nw")
        grid.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))

        def wheel(e):
            if canvas.yview() != (0.0, 1.0):
                canvas.yview_scroll(int(-e.delta / 120) or (-1 if e.delta > 0 else 1), "units")
        win.bind("<MouseWheel>", wheel)         # 보조 창의 모든 칸에서 휠이 먹는다(bindtags에 창이 있음)
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        win.geometry(f"{min(1000, sw - 60)}x{min(520, sh - 120)}")
        win.minsize(560, 360)
        state = {"c": None, "vars": {}, "open": False}
        cv = self._complex_values()

        def show_fields(on: bool):
            state["open"] = on
            n = len(state["vars"])
            fold.config(text=f"▼ 채운 내용 접기 ({n}칸)" if on else
                        f"▶ 채운 내용 보기·고치기 ({n}칸) — 고칠 것이 없으면 바로 [한글파일로 열기]")
            if on:
                holder.pack(fill="both", expand=True, pady=(6, 0), after=fold)
                fit()
            else:
                holder.pack_forget()

        def toggle():
            show_fields(not state["open"])

        def fit():
            canvas.yview_moveto(0); canvas.xview_moveto(0)
            win.update_idletasks()                      # 칸이 많으면 화면 안에서 창을 키우고, 넘치면 스크롤
            need_w = grid.winfo_reqwidth() + 230 + 60
            need_h = grid.winfo_reqheight() + holder.winfo_rooty() - win.winfo_rooty() + btns.winfo_reqheight() + 40
            w = max(win.winfo_width(), min(need_w, sw - 60))
            h = max(win.winfo_height(), min(need_h, sh - 120))
            if (w, h) != (win.winfo_width(), win.winfo_height()):
                win.geometry(f"{w}x{h}")

        def thumb(key, path, example: bool):
            from PIL import Image, ImageTk
            ui = cap_ui[key]
            try:
                if isinstance(path, str):
                    with Image.open(path) as im:
                        im = im.convert("RGB")
                else:                                   # 캡처는 파일을 지우고 메모리 그림만 둔다
                    im = path.copy()
                im.thumbnail((360, 210))
                ui["img"] = ImageTk.PhotoImage(im)
            except OSError:
                return
            ui["pic"].config(image=ui["img"])
            ui["pic"].bind("<Button-1>", lambda _e, p=path, t=af.CAPTURES[[k for k, _ in af.CAPTURES].index(key)][1]:
                           self._show_picture(win, p, t))
            ui["note"].config(text="예시 — 개인정보는 가렸습니다 (누르면 크게)" if example else
                              "✅ 캡처함 (누르면 크게)",
                              foreground="#777" if example else "#1a7f37")

        def captured():
            return {k: ui["lines"] for k, ui in cap_ui.items() if ui["lines"]}

        def mode(draft: bool):
            help_lbl.config(text=CAP_HELP if draft else PDF_HELP)
            (top.pack_forget if draft else lambda: top.pack(fill="x", before=warn))()
            (caps.pack_forget if not draft else lambda: caps.pack(fill="x", before=warn))()
            if draft:
                win.update_idletasks()
                need = body.winfo_reqheight() + 30
                if win.winfo_height() < need:
                    win.geometry(f"{win.winfo_width()}x{min(need, sh - 120)}")

        def fill():
            for w in grid.winfo_children():
                w.destroy()
            state["vars"] = {}
            form = kind.get()
            draft = form == af.DRAFT
            mode(draft)
            c = state["c"]
            if draft:
                got = captured()
                if not got:
                    fold.pack_forget()
                    warn.config(text="")
                    ttk.Label(grid, text="화면을 먼저 캡처해 주세요.", foreground="#777").grid(row=0, column=0, sticky="w")
                    return
                ui = cap_ui["계산기"]
                vals, notes = af.draft_from_captures(got.get("상담"), got.get("계산기"),
                                                     complex_name=cv.get("단지명", ""),
                                                     refund=bool(ui["lines"]) and af.calc_is_refund(ui["image"], ui["lines"]))
                if not got.get("상담") or not got.get("계산기"):
                    notes.insert(0, "캡처 두 장 중 하나만 했습니다. 나머지도 캡처하면 칸이 더 채워집니다.")
                warn.config(text="\n".join("⚠ " + p for p in notes))
            elif c is None:
                fold.pack_forget()
                warn.config(text="")
                ttk.Label(grid, text="수정계약서 PDF를 먼저 넣어 주세요.", foreground="#777").grid(row=0, column=0, sticky="w")
                return
            else:
                vals = af.values(c, form, cv.get("단지명", ""), cv.get("관리소명", ""))
                warn.config(text="\n".join("⚠ " + p for p in af.problems(c, form)))
            items = af.fields(form)
            ncol = 3 if len(items) > 20 else 2
            per = -(-len(items) // ncol)
            for i, (key, label) in enumerate(items):
                r, col = i % per, (i // per) * 2
                ttk.Label(grid, text=label).grid(row=r, column=col, sticky="e", padx=(8, 4), pady=1)
                var = tk.StringVar(value=vals.get(key, ""))
                wide = key in ("계약기간", "주소표시", "임차인주소")
                ttk.Entry(grid, textvariable=var, width=34 if wide else (16 if ncol == 3 else 22)).grid(
                    row=r, column=col + 1, sticky="w", pady=1)
                state["vars"][key] = var
            if draft:                                   # 칸을 고치면 계·증감 후 월임대료를 바로 다시 계산
                def recalc(*_):
                    got = af.draft_recalc({k: v.get() for k, v in state["vars"].items()})
                    for k, val in got.items():
                        if k in state["vars"] and state["vars"][k].get() != val:
                            state["vars"][k].set(val)
                for p in ("당초", "변경"):
                    for k in ("기본", "증액", "감액", "기본월", "증감"):
                        state["vars"][f"{p}_{k}"].trace_add("write", recalc)
            if not fold.winfo_manager():
                if holder.winfo_manager():
                    fold.pack(anchor="w", pady=(8, 0), before=holder)
                else:
                    fold.pack(anchor="w", pady=(8, 0))
            show_fields(state["open"])

        def pick():
            path = filedialog.askopenfilename(parent=win, title="WISE 임대차 수정계약서 PDF 고르기",
                                              initialdir=os.path.join(os.path.expanduser("~"), "Desktop"),
                                              filetypes=[("PDF", "*.pdf")])
            if not path:
                return
            try:
                c = af.read_contract(path)
            except af.ContractError as ex:
                messagebox.showwarning("신청서 작성", str(ex), parent=win)
                return
            except Exception as ex:
                messagebox.showerror("신청서 작성", f"수정계약서를 읽지 못했습니다.\n{type(ex).__name__}: {ex}", parent=win)
                return
            state["c"] = c
            state["open"] = False                       # 새로 작성하면 채운 칸은 접어 둔다
            src.set(f"{os.path.basename(path)} — {c.dong}동 {c.ho}호 {c.name} (표 {len(c.rows)}줄)")
            # 사용자가 고른 신청서를 그대로 둔다(2026-12-10: 감액을 골랐는데 증액으로 바뀜). 안 맞아 보이면 ⚠로만 알림
            fill()

        def capture(key):
            import screen_capture
            title = dict(af.CAPTURES)[key]

            def got(path):
                if not path:
                    return
                from PIL import Image
                # 캡처 파일은 읽자마자 지우고 그림은 메모리에만(사용자 요청 2026-12-10: 한 번 쓰면 저장하지 말 것)
                try:
                    with Image.open(path) as im:
                        image = im.convert("RGB")
                except OSError:
                    pii_guard.remove(path)
                    return
                thumb(key, image, example=False)
                cap_ui[key]["note"].config(text="글자를 읽는 중…", foreground="#b45309")
                win.config(cursor="watch")
                win.update()
                try:
                    cap_ui[key]["lines"] = af.read_capture(image)
                    cap_ui[key]["image"] = image
                except Exception as ex:
                    messagebox.showerror("신청서 작성", f"{title} 캡처의 글자를 읽지 못했습니다.\n{ex}", parent=win)
                    return
                finally:
                    pii_guard.remove(path)
                    win.config(cursor="")
                thumb(key, image, example=False)
                state["open"] = False                   # 새로 작성하면 채운 칸은 접어 둔다
                fill()
            screen_capture.capture(self.root, os.path.join(pii_guard.temp_dir(), "신청서캡처"), got,
                                   hide=(win, self.root))

        def make():
            form = kind.get()
            if form == af.DRAFT and not captured():
                messagebox.showwarning("신청서 작성", "고객상담관리·전환보증금계산기 화면을 먼저 캡처해 주세요.", parent=win)
                return
            if form != af.DRAFT and state["c"] is None:
                messagebox.showwarning("신청서 작성", "수정계약서 PDF를 먼저 넣어 주세요.", parent=win)
                return
            vals = {k: v.get() for k, v in state["vars"].items()}
            try:
                path = af.make(form, vals, os.path.join(pii_guard.temp_dir(), "신청서"))
            except Exception as ex:
                messagebox.showerror("신청서 작성", f"신청서를 만들지 못했습니다.\n{ex}", parent=win)
                return
            self.log(pii_guard.mask(f"신청서를 만들었습니다: {os.path.basename(path)}"))
            made.append(path)
            os.startfile(path)

        made = []

        def close():                                    # 만든 한글 파일도 창을 닫으면 지움(한글에서 열려 있으면 KODAS 끌 때)
            for p in made:
                pii_guard.remove(p)
            for ui in cap_ui.values():
                ui["image"] = ui["lines"] = None
            state["c"] = None
            win.destroy()
        win.protocol("WM_DELETE_WINDOW", close)

        for key, title in af.CAPTURES:                  # 캡처 전에는 예시(개인정보 가림)를 보여 준다
            thumb(key, os.path.join(paths.bundle_dir(), "assets", "신청서", f"예시_{title}.png"), example=True)
        fill()
        ttk.Button(btns, text="📄 한글파일로 열기", style="Accent.TButton", command=make).pack(side="right")
        ttk.Button(btns, text="닫기", command=close).pack(side="left")

    QUALITY_APP_KEYS = ("quality_xlsx", "quality_prev_xlsx", "quality_ledger_year", "quality_extra_xlsx_list",
                        "quality_my_items", "file_pws", "quality_chief", "wise_complex", "wise_basic_complexes")

    def _import_quality_app(self):
        """처음 한 번: 따로 쓰던 품질평가서 작성기(%APPDATA%\\품질평가서작성)의 품질평가 설정
        (평가표 경로·첨부 비밀번호·소장명·WISE 단지코드 등)과 대장 목록 캐시를 KODAS로 가져온다.
        홈넷 계정·단지 정보는 KODAS 것을 그대로 쓴다. 원본은 지우지 않는다."""
        if self.cfg.get("quality_app_imported"):
            return
        if paths.was_reset():                  # 데이터 초기화 뒤에는 예전 앱 기록을 다시 끌어오지 않는다
            self.cfg["quality_app_imported"] = True
            return
        self.cfg["quality_app_imported"] = True
        src = os.path.join(os.getenv("APPDATA") or os.path.expanduser("~"), "품질평가서작성")
        if not os.path.isdir(src):
            return
        n = 0
        try:
            import json
            with open(os.path.join(src, "settings.json"), encoding="utf-8") as f:
                old = json.load(f)
            for k in self.QUALITY_APP_KEYS:
                if old.get(k) not in (None, "", [], {}):
                    self.cfg[k] = old[k]
                    n += 1
        except (OSError, ValueError):
            pass
        import shutil
        for sub in ("품질평가_대장", "품질평가_백업"):            # 대장 목록 캐시(수신자 포함 새 형식)·평가표 백업
            s, d = os.path.join(src, sub), os.path.join(paths.user_dir(), sub)
            if not os.path.isdir(s):
                continue
            os.makedirs(d, exist_ok=True)
            for name in os.listdir(s):
                a, b = os.path.join(s, name), os.path.join(d, name)
                try:
                    if os.path.isfile(a) and (not os.path.exists(b) or os.path.getmtime(a) > os.path.getmtime(b)):
                        shutil.copy2(a, b)
                except OSError:
                    pass
        self._save_settings()
        self.log(f"📥 품질평가서 작성기의 설정 {n}개와 대장 목록을 KODAS로 가져왔습니다.")

    def _quality_window(self, make):
        """품질평가 창은 한 번에 하나만(초안·폴더링·한글파일). 열려 있으면 그 창을 앞으로."""
        win = getattr(self, "_quality_win", None)
        if win is not None and win.winfo_exists():
            win.deiconify()
            win.lift()
            win.focus_force()
            return
        self._quality_win = win = make()
        win.bind("<Destroy>", lambda e: self._save_settings() if e.widget is win else None)

    def _quality_eval(self):
        """① 초안 작성: 평가표 엑셀 점수·근거 입력(대장 참고 초안). [다음]으로 폴더링 창을 연다."""
        import quality_view
        self._quality_window(lambda: quality_view.QualityDialog(
            self.root, self.cfg, self.k, self.log, homnet_run=self._quality_homnet,
            on_report=lambda p: self.root.after(10, lambda: self._quality_folder(p))))

    def _quality_folder(self, path: str = ""):
        """② 폴더링: 번호별 증빙을 대장에서 받아 항목 폴더에 그림으로. [다음]으로 한글파일 작성 창을 연다."""
        import report_view
        self._quality_window(lambda: report_view.ReportDialog(
            self.root, self.cfg, self.k, self.log, homnet_run=self._quality_homnet, path=path, mode="folder",
            on_next=lambda p: self.root.after(10, lambda: self._quality_report(p))))

    def _quality_report(self, path: str = ""):
        """③ 한글파일 작성: 1~4권 양식에 점수·점검결과·폴더링 사진을 넣은 보고서."""
        import report_view
        self._quality_window(lambda: report_view.ReportDialog(
            self.root, self.cfg, self.k, self.log, homnet_run=self._quality_homnet, path=path))

    def _schedule(self):
        """[임대업무 일정표]: 나의 공문 작성 화면의 '나의 공문·업무 일정표' 탭을 연다(같은 목록을 두 곳에서 고치지 않게)."""
        self._show_mydocs(tab=0)

    ADMIN_PW_SHA256 = "71317b8d10ebdc84abb38f9426269b71e441c145a8e710a9deb9f9da302fc867"   # 관리자 비밀번호(해시)

    def _open_quality_check(self):
        """품질평가 체크하기 창(관리자 로그인 뒤). 이미 열려 있으면 앞으로."""
        import quality_check_view
        w = getattr(self, "_qcheck_win", None)
        if w is not None and w.winfo_exists():
            w.deiconify()
            w.lift()
            return
        self._qcheck_win = quality_check_view.QualityCheckDialog(
            self.root, self.cfg, self.k, self.log, save_cfg=self._save_settings,
            templates=self.templates, write_doc=self._write_from_check, homnet_run=self._quality_homnet,
            make_template=self._template_from_pdf, get_templates=lambda: self.templates,
            add_mydoc=self._add_mydoc_from_check)

    def _add_mydoc_from_check(self, t, cycle: str = "연간"):
        """품질평가 체크하기에서 대장 공문으로 넣은 서식을 [나의 공문 작성] 목록에도 넣는다(이미 있으면 그대로).
        주기: 월별 → 매월, 분기 → 분기별, 그 밖 → 일반."""
        import work_schedule as ws
        path = ws.merged_path()
        tasks = ws.load(path, ws.merged_defaults)
        key = self._tpl_key(t)
        if any(x.get("tpl") == key for x in tasks):
            return
        task = ws.new_task(t.label, {"월별": "매월", "분기": "분기별"}.get(cycle, "일반"))
        task["tpl"] = key
        tasks.append(task)
        ws.save(tasks, path)
        boards = getattr(self, "mydocs_boards", None)     # 열려 있는 나의 공문 목록은 파일을 다시 읽는다
        if boards:
            try:
                boards[0].reload()
            except Exception:
                pass

    def _template_from_pdf(self, pdf: str):
        """품질평가 체크하기: 대장에서 받은 공문 PDF를 [나의 공문 업로드]처럼 서식으로 만들고 그 서식을 돌려준다."""
        import pdf_import
        dtpl.KNOWN_INFO = self._info_values()     # 관리소·단지명·담당자·전화번호 글자는 {…} 칸으로
        dest = os.path.join(paths.template_dir(), dtpl.COLLECTED_DIR)
        made, _failed = pdf_import.import_pdfs([pdf], dest, self.log)
        if not made:
            return None
        self._load_templates()
        want = os.path.normcase(os.path.abspath(made[0]))
        return next((t for t in self.templates if os.path.normcase(os.path.abspath(t.path)) == want), None)

    def _write_from_check(self, t):
        """품질평가 체크하기 [공문 작성하기]: 그 서식으로 공문 작성 화면을 연다(체크 창은 뒤로)."""
        idx = next((i for i, x in enumerate(self.templates) if x.file_name == t.file_name), None)
        if idx is None:
            messagebox.showwarning("공문 작성하기", f"서식을 찾지 못했습니다: {t.label}", parent=self.root)
            return
        self._set_area(self.templates[idx].area)
        self._pick_template(idx)
        w = getattr(self, "_qcheck_win", None)
        if w is not None and w.winfo_exists():
            w.lower()
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def _quality_check(self):
        """홈 [품질평가 체크하기]: 아직 테스트 중 — '준비 중' 안내와 관리자 로그인 창.
        관리자 비밀번호가 맞으면 이번 실행 동안 self.quality_admin = True (체크 기능은 만드는 중)."""
        self._admin_login("품질평가 체크하기", self._open_quality_check)

    def _admin_login(self, title: str, then):
        """관리자 로그인 창. 비밀번호가 맞으면 이번 실행 동안 self.quality_admin = True 로 두고 then()을 부른다
        (한 번 로그인하면 품질평가 체크하기·품질평가서 작성 모두 다시 묻지 않는다)."""
        import hashlib
        if getattr(self, "quality_admin", False):
            then()
            return
        dlg = tk.Toplevel(self.root)
        dlg.title(title)
        dlg.transient(self.root)
        dlg.resizable(False, False)
        dlg.configure(padx=26, pady=20)
        F = ui_kit.FONT
        tk.Label(dlg, text=title, font=(F, 14, "bold"), fg=ui_kit.TEXT).pack(anchor="w")
        tk.Label(dlg, text="아직은 준비 중입니다.", font=(F, 11), fg="#666").pack(anchor="w", pady=(4, 14))
        box = ttk.LabelFrame(dlg, text=" 🔒 관리자 로그인 ", padding=(14, 10))
        box.pack(fill="x")
        tk.Label(box, text="테스트 중인 기능은 관리자만 들어갈 수 있습니다.", fg="#666").grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 8))
        ttk.Label(box, text="비밀번호").grid(row=1, column=0, sticky="w")
        pw = ttk.Entry(box, width=20, show="●")
        pw.grid(row=1, column=1, padx=8)
        msg = tk.Label(box, text="", fg="#d93025")
        msg.grid(row=2, column=0, columnspan=3, sticky="w", pady=(6, 0))

        def login(_e=None):
            if hashlib.sha256(pw.get().encode("utf-8")).hexdigest() != self.ADMIN_PW_SHA256:
                msg.config(text="비밀번호가 맞지 않습니다.")
                pw.delete(0, "end")
                pw.focus_set()
                return
            self.quality_admin = True
            dlg.destroy()
            self.log(f"🔓 관리자로 로그인했습니다 ({title} · 테스트 중).")
            then()
        ttk.Button(box, text="로그인", style="Accent.TButton", command=login).grid(row=1, column=2)
        pw.bind("<Return>", login)
        ttk.Button(dlg, text="닫기", command=dlg.destroy).pack(anchor="e", pady=(14, 0))
        dlg.bind("<Escape>", lambda _e: dlg.destroy())
        dlg.update_idletasks()
        x = self.root.winfo_rootx() + max(0, (self.root.winfo_width() - dlg.winfo_reqwidth()) // 2)
        y = self.root.winfo_rooty() + max(0, (self.root.winfo_height() - dlg.winfo_reqheight()) // 3)
        dlg.geometry(f"+{x}+{y}")
        dlg.grab_set()
        pw.focus_set()

    def _choice_menu(self, title: str, cards, arrows: bool = False, badge: str = "", cols: int = 0,
                     subtitle: str = "", buttons=(), modal: bool = True):
        """둥근 카드 몇 개 중 하나를 고르는 작은 창. cards = ((제목, 설명, 할 일 또는 None=준비 중), …).
        arrows=True면 카드 사이에 순서 화살표(→), badge가 있으면 제목 옆에 둥근 표시(예: 테스트중).
        cols>0이면 한 줄에 cols개씩 줄을 바꾼다. buttons = ((글자, 할 일), …): 아래 [닫기] 옆 버튼."""
        import tkinter.font as tkfont
        dlg = tk.Toplevel(self.root)
        dlg.title(title)
        dlg.transient(self.root)
        dlg.resizable(False, False)
        dlg.configure(padx=26, pady=20)
        bg = dlg.cget("bg")
        k = self.k
        F = ui_kit.FONT

        head = tk.Frame(dlg, bg=bg)
        head.pack(anchor="w")
        tk.Label(head, text=title, font=(F, 14, "bold"), bg=bg, fg=ui_kit.TEXT).pack(side="left")
        if badge:                                          # 제목 옆 둥근 표시
            bf = tkfont.Font(family=F, size=9, weight="bold")
            bw, bh = int(bf.measure(badge) + 22 * k), int(22 * k)
            P = ui_kit.Painter(bw, bh, bg)
            P.rrect(0, 0, bw, bh, bh / 2, ui_kit.TINTS["amber"][0], outline="#f3c56b")
            cv = tk.Canvas(head, width=bw, height=bh, bg=bg, highlightthickness=0)
            cv.pack(side="left", padx=(10, 0), pady=(3, 0))
            img = P.finish()
            cv.create_image(0, 0, anchor="nw", image=img)
            cv.create_text(bw / 2, bh / 2, text=badge, font=bf, fill=ui_kit.TINTS["amber"][1])
            cv.img = img
        tk.Label(dlg, text=subtitle or ("무엇을 할지 골라 주세요." + ("  (왼쪽부터 순서대로 진행합니다)" if arrows else "")),
                 fg="#666", bg=bg).pack(anchor="w", pady=(2, 14))
        grid_f = tk.Frame(dlg, bg=bg)
        grid_f.pack()
        row = None

        # 카드 크기: 가장 긴 글자에 맞춰 모두 같게
        f_t = tkfont.Font(family=F, size=13, weight="bold")
        f_s = tkfont.Font(family=F, size=9)
        pad, gap = 20 * k, 6 * k
        tw = max(max(f_t.measure(t), *(f_s.measure(x) for x in s.split("\n"))) for t, s, _c in cards)
        lines = max(len(s.split("\n")) for _t, s, _c in cards)
        cw = int(tw + pad * 2)
        ch = int(pad * 2 + f_t.metrics("linespace") + gap + f_s.metrics("linespace") * lines)
        m = int(14 * k)                                    # 그림자가 번질 여백(사방) — 좁으면 그림자가 네모나게 잘린다
        R = 16 * k

        def face(color):
            P = ui_kit.Painter(cw + m * 2, ch + m * 2, bg)
            P.shadow(m + 6 * k, m + 6 * k, m + cw - 6 * k, m + ch, R, alpha=30, dy=4, color=color)
            P.rrect(m, m, m + cw, m + ch, R, color)
            return P.finish()

        def arrow():
            aw, ah = int(30 * k), ch + m * 2
            P = ui_kit.Painter(aw, ah, bg)
            cy, c = m + ch / 2, ui_kit.mix(ORANGE, bg, 0.35)
            P.line([(6 * k, cy), (aw - 12 * k, cy)], c, max(2, round(3 * k)))
            P.polygon([(aw - 16 * k, cy - 8 * k), (aw - 4 * k, cy), (aw - 16 * k, cy + 8 * k)], c)
            cv = tk.Canvas(row, width=aw, height=ah, bg=bg, highlightthickness=0)
            cv.pack(side="left")
            img = P.finish()
            cv.create_image(0, 0, anchor="nw", image=img)
            cv.img = img

        def card(c_title, c_sub, cmd):
            enabled = cmd is not None
            base = ORANGE if enabled else "#c9c9c9"
            imgs = (face(base), face(ACCENT) if enabled else None)
            cv = tk.Canvas(row, width=cw + m * 2, height=ch + m * 2, bg=bg, highlightthickness=0,
                           cursor="hand2" if enabled else "")
            cv.pack(side="left")
            pic = cv.create_image(0, 0, anchor="nw", image=imgs[0])
            cv.create_text(m + pad, m + pad, anchor="nw", text=c_title, font=f_t, fill="white")
            cv.create_text(m + pad, m + pad + f_t.metrics("linespace") + gap, anchor="nw", text=c_sub, font=f_s,
                           fill="white", justify="left")
            cv.imgs = imgs
            if not enabled:
                return

            def go(_e=None):
                dlg.destroy()
                cmd()
            cv.bind("<Button-1>", go)
            cv.bind("<Enter>", lambda _e: cv.itemconfigure(pic, image=imgs[1]))
            cv.bind("<Leave>", lambda _e: cv.itemconfigure(pic, image=imgs[0]))

        for n, (c_title, c_sub, c_cmd) in enumerate(cards):
            if row is None or (cols and n % cols == 0):
                row = tk.Frame(grid_f, bg=bg)
                row.pack(anchor="w")
            elif arrows:
                arrow()
            card(c_title, c_sub, c_cmd)
        bot = tk.Frame(dlg, bg=bg)
        bot.pack(fill="x", pady=(16, 0))
        ttk.Button(bot, text="닫기", command=dlg.destroy).pack(side="right")
        for b_text, b_cmd in reversed(buttons):
            ttk.Button(bot, text=b_text, command=lambda c=b_cmd: (dlg.destroy(), c())).pack(side="right", padx=(0, 6))
        dlg.update_idletasks()
        x = self.root.winfo_rootx() + max(0, (self.root.winfo_width() - dlg.winfo_reqwidth()) // 2)
        y = self.root.winfo_rooty() + max(0, (self.root.winfo_height() - dlg.winfo_reqheight()) // 3)
        dlg.geometry(f"+{x}+{y}")
        dlg.tut_cards = grid_f                     # 튜토리얼이 강조할 카드 줄
        if modal:
            dlg.grab_set()
        return dlg

    def _work_records(self):
        """바로가기 [임대 담당자 업무기록]: 자격검증 기록 / 예비입주자 관리 중 고른다(사용자 요청 2026-12-03)."""
        return self._choice_menu("임대 담당자 업무기록", (
            ("자격검증 기록", "갱신계약·주택정기·명의변경\n검증결과 적기", self._verify_log),
            ("예비입주자 관리", "해약 세대 예비자 안내부터\n계약·입주까지 적기", self._waitlist)))

    def _open_types(self):
        """환경 설정 › 단지기본정보의 평형 칸(접힌 곳을 펼치고 평형1에 커서)."""
        self._show_complex()
        self._fold_more(show=True)
        self.root.deiconify()
        self.root.lift()
        self.root.update_idletasks()
        cv = self.types_box.master.master.master            # 평형 묶음 → 접는 곳 → 안쪽 틀 → 스크롤 영역
        y = self.types_box.winfo_rooty() - self.types_box.master.master.winfo_rooty()
        cv.yview_moveto(max(0, y - 40) / max(1, self.types_box.master.master.winfo_height()))
        self.root.focus_force()
        self.complex_entries["평형1"].focus_set()

    def _open_types_wait(self):
        """예비입주자 관리에서 평형을 넣으러 갈 때: 저장하면 표로 돌아간다."""
        self._types_for_wait = True
        self._open_types()

    def _waitlist(self):
        """예비입주자 관리 창. 이미 열려 있으면 앞으로."""
        import waitlist_view
        win = getattr(self, "_wait_win", None)
        if win is not None and win.winfo_exists():
            win.deiconify()
            win.lift()
            win.focus_force()
            return
        before = set(self.root.winfo_children())
        try:
            self._wait_win = waitlist_view.WaitlistDialog(self.root, self.cfg, self.k, on_types=self._open_types_wait,
                                                         on_change=self._home_changed)
        except (OSError, ValueError) as ex:          # 저장 파일을 읽지 못하면 덮어쓰지 않게 열지 않는다
            for w in set(self.root.winfo_children()) - before:
                w.destroy()
            messagebox.showerror("예비입주자 관리", "저장해 둔 예비입주자 기록을 읽지 못했습니다(파일은 그대로 두었습니다).\n"
                                                f"KODAS 데이터 폴더의 예비입주자.json\n\n{ex}", parent=self.root)

    def _verify_log(self):
        """바로가기 [자격검증 기록]: 주민등록 검증결과(갱신·주택정기·명의변경) 기록(KODAS 안에 따로 저장)."""
        import verify_view
        win = getattr(self, "_verify_win", None)
        if win is not None and win.winfo_exists():
            win.deiconify()
            win.lift()
            win.focus_force()
            return
        self._verify_win = verify_view.VerifyDialog(self.root, self.cfg, self.k, on_change=self._home_changed)

        def closed(e):
            if e.widget is self._verify_win:
                self._save_settings()
                self.verify_cache = None        # 고친 기록을 공문 작성에 다시 읽어 쓴다
                if getattr(self, "record_label", None) is not None:
                    self._load_verify_book()
        self._verify_win.bind("<Destroy>", closed)

    def _succession(self):
        """바로가기 [권리의무승계 서류 만들기]: 입력칸 → 권리의무승계 양식(엑셀) 입력시트 → 새 엑셀 파일.
        이름·주민번호·연락처는 저장하지 않는다(개인정보 원칙). 관리소 주소·형별현황만 설정에 남긴다."""
        import succession_view
        win = getattr(self, "_succession_win", None)
        if win is not None and win.winfo_exists():
            win.deiconify()
            win.lift()
            win.focus_force()
            return
        self._succession_win = succession_view.SuccessionDialog(self.root, self.cfg, self.k,
                                                                on_save=self._save_settings, log=self.log)

    # ================= 건의사항 제출(홈넷 사내메일, 사용자 요청 2026-12-09) =================
    def _suggest(self):
        """홈 [건의사항 제출]: 내용을 적으면 KODAS 담당자 모두(homnet_mail.SUGGEST_TO)에게 홈넷 사내메일로 보낸다.
        분야 고르기·받는 사람 이름은 화면에 두지 않는다(사용자 요청 2026-12-10)."""
        import homnet_mail
        win = getattr(self, "_suggest_win", None)
        if win is not None and win.winfo_exists():
            win.deiconify(); win.lift(); win.focus_force()
            return
        win = tk.Toplevel(self.root)
        self._suggest_win = win
        win.title("건의사항 제출")
        win.transient(self.root)
        win.resizable(True, True)
        body = ttk.Frame(win, padding=16)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="KODAS 건의사항", font=FONT_B).pack(anchor="w")
        ttk.Label(body, text="내용을 적어 [보내기]를 누르면 KODAS 담당자에게 홈넷 사내메일로 보냅니다.",
                  foreground="#555").pack(anchor="w", pady=(2, 10))
        trow = ttk.Frame(body)
        trow.pack(fill="x", pady=(0, 6))
        ttk.Label(trow, text="제목", font=FONT_B).pack(side="left", padx=(0, 10))
        title_e = ttk.Entry(trow)
        title_e.pack(side="left", fill="x", expand=True)
        ttk.Label(body, text="내용", font=FONT_B).pack(anchor="w")
        text = tk.Text(body, width=70, height=12, wrap="word", font=FONT, relief="solid", bd=1)
        text.pack(fill="both", expand=True, pady=(2, 8))
        files: list = []                       # 스캔 첨부(사진·PDF 등) — 메일 첨부파일로 올린다
        arow = ttk.Frame(body)
        arow.pack(fill="x", pady=(0, 10))
        flist = ttk.Frame(arow)

        def show_files():
            for w in flist.winfo_children():
                w.destroy()
            for f in files:
                r = ttk.Frame(flist)
                r.pack(anchor="w")
                ttk.Label(r, text=f"📄 {os.path.basename(f)} ({os.path.getsize(f) / 1_000_000:.1f}MB)").pack(side="left")
                ttk.Button(r, text="빼기", command=lambda x=f: (files.remove(x), show_files())).pack(side="left", padx=4)

        def add_files():
            got = filedialog.askopenfilenames(parent=win, title="첨부할 스캔 파일 고르기 (여러 개 가능)",
                                              initialdir=os.path.join(os.path.expanduser("~"), "Desktop"),
                                              filetypes=[("스캔·사진·PDF", "*.pdf *.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff"),
                                                         ("모든 파일", "*.*")])
            for f in got:
                if f not in files and os.path.getsize(f) > 0:
                    files.append(f)
            if sum(os.path.getsize(f) for f in files) > 30_000_000:
                messagebox.showwarning("첨부파일", "첨부파일은 모두 합쳐 30MB까지 보낼 수 있습니다.\n"
                                       "큰 파일을 빼거나 [유용한 기능 → 스캔파일 관리]에서 용량을 줄여 주세요.", parent=win)
            show_files()

        def scan():               # 캡처 도구처럼: 화면에서 필요한 부분을 끌어 골라 PNG로 저장해 붙인다
            import pii_guard
            import screen_capture

            def got(path):
                if path:
                    files.append(path)
                    show_files()
            screen_capture.capture(self.root, os.path.join(pii_guard.temp_dir(), "건의사항캡처"), got,
                                   hide=(win,))     # KODAS 본 창은 그대로(KODAS 화면을 찍어 보낼 수 있게)

        brow = ttk.Frame(arow)
        brow.pack(anchor="w")
        ttk.Button(brow, text="✂ 스캔하기", style="Accent.TButton", command=scan).pack(side="left")
        ttk.Button(brow, text="📎 파일 고르기", command=add_files).pack(side="left", padx=6)
        ttk.Label(brow, text="스캔: 화면에서 필요한 부분을 마우스로 끌어 고르면 사진으로 붙습니다 (그만두기 Esc)",
                  foreground="#777").pack(side="left", padx=4)
        flist.pack(anchor="w", pady=(4, 0))
        btns = ttk.Frame(body)
        btns.pack(fill="x")
        status = ttk.Label(btns, foreground="#555")
        status.pack(side="left")

        def send():
            msg = text.get("1.0", "end").strip()
            if not msg:
                messagebox.showwarning("건의사항 제출", "건의 내용을 적어 주세요.", parent=win)
                text.focus_set()
                return
            head = title_e.get().strip() or msg.splitlines()[0][:30]
            title = f"[KODAS 건의사항] {head}"
            who = " · ".join(x for x in (self.cfg.get("단지명", ""), self.cfg.get("담당자", "")) if x)
            mail = f"{msg}\n\n-----\n보낸 곳: {who or '-'}\nKODAS {VERSION}"
            if sum(os.path.getsize(f) for f in files) > 30_000_000:
                messagebox.showwarning("건의사항 제출", "첨부파일이 30MB를 넘습니다. 몇 개 빼 주세요.", parent=win)
                return
            att = f"\n첨부: {len(files)}개" if files else ""
            if not messagebox.askyesno("건의사항 제출", f"KODAS 담당자에게 홈넷 사내메일로 보낼까요?\n\n제목: {title}{att}",
                                       parent=win):
                return
            send_btn.state(["disabled"])
            status.config(text="홈넷 사내메일로 보내는 중…")

            def ok(_r):
                if win.winfo_exists():
                    win.destroy()
                messagebox.showinfo("건의사항 제출", "건의사항을 보냈습니다. 감사합니다!")

            def err(ex):
                if win.winfo_exists():
                    send_btn.state(["!disabled"])
                    status.config(text="")
                messagebox.showerror("건의사항 제출", f"보내지 못했습니다.\n{ex}", parent=win if win.winfo_exists() else None)

            def job(drv, log):           # 담당자마다 한 통씩(받는 사람 한 명 넣기는 확인된 방식이라 그대로 쓴다)
                for name, uid in homnet_mail.SUGGEST_TO:
                    homnet_mail.send_mail(drv, name, uid, title, mail, log, attachments=list(files))
            self._quality_homnet(job, ok, err)

        send_btn = ttk.Button(btns, text="보내기", style="Accent.TButton", command=send)
        send_btn.pack(side="right")
        ttk.Button(btns, text="닫기", command=win.destroy).pack(side="right", padx=6)
        title_e.focus_set()

    def _quality_homnet(self, job, on_ok, on_err):
        """품질평가 초안: 홈넷에 로그인(필요하면 VPN 먼저)한 뒤 job(driver, log)를 작업 스레드에서 돌린다."""
        hid, hpw = self.homnet_id.get().strip(), self.homnet_pw.get()
        if not (hid and hpw):
            messagebox.showwarning("계정 필요", "단지기본정보에서 홈넷 아이디와 비밀번호를 넣어 주세요.")
            on_err(RuntimeError("홈넷 계정이 없습니다."))
            return
        if self.busy:
            on_err(RuntimeError("다른 작업이 진행 중입니다. 끝난 뒤 다시 눌러 주세요."))
            return
        vpn_id, vpn_pw = self.vpn_id.get().strip(), self.vpn_pw.get()

        def work():
            import session
            session.ensure_tunnel(self.log, vpn_id, vpn_pw)
            if not homnet.driver_alive(self.driver):
                self.driver = None
                self.driver = session.open_homnet(hid, hpw, self.log)
            return job(self.driver, self.log)

        self.run_bg(work, on_ok, on_err)

    # ================= 나의 공문 업로드 (PDF → 서식) =================
    def _import_pdf(self):
        """[나의 공문 업로드]: 고른 공문 PDF를 서식으로 만들어 서식 목록에 넣는다(서식 폴더 '수집한 서식')."""
        if not messagebox.askokcancel("나의 공문 업로드",
                                      "홈넷에서 내가 자주 쓰는 공문이 있다면 PDF 파일로 저장하여 업로드해 주세요.\n\n"
                                      "업로드한 공문은 KODAS 서식이 되어\n"
                                      "· [새 공문 작성하기] → '기타 공문'의 '나의 업로드 공문'에서 보고 작성하고\n"
                                      "· [나의 공문 작성] → [➕ 공문 넣기]로 내 공문 목록에 넣어 관리할 수 있습니다.\n\n"
                                      "[확인]을 누르면 PDF 파일을 고르는 창이 열립니다(여러 개 가능).",
                                      parent=self.root):
            return
        files = filedialog.askopenfilenames(parent=self.root, title="업로드할 공문 PDF 고르기 (여러 개 가능)",
                                            filetypes=[("PDF", "*.pdf")])
        if not files:
            return
        import pdf_import
        info = self._info_values()
        dtpl.KNOWN_INFO = info                    # 관리소·단지명·담당자·전화번호 글자는 {…} 칸으로 바꾼다
        dest = os.path.join(paths.template_dir(), dtpl.COLLECTED_DIR)
        self.log(f"▶ PDF {len(files)}개를 서식으로 만듭니다…")
        self.root.config(cursor="watch")
        self.root.update_idletasks()
        try:
            made, failed = pdf_import.import_pdfs(list(files), dest, self.log)
        finally:
            self.root.config(cursor="")
        lines = [f"서식 {len(made)}개를 만들었습니다." if made else "서식을 만들지 못했습니다."]
        if made:
            self._load_templates()
            done = {os.path.normcase(os.path.abspath(p)) for p in made}
            mine = [t for t in self.templates if os.path.normcase(os.path.abspath(t.path)) in done]
            for t in mine:
                lines.append(f"  · [{t.area}] {t.label}")
            lines.append(f"\n서식 고르기 오른쪽 '기타 공문'의 '{pdf_import.BUNDLE}' 묶음에 들어 있습니다.\n"
                         "이름·동호수·연락처·날짜는 공문 쓸 때 넣는 칸이 되었습니다. "
                         "남은 개인정보가 없는지 쓰기 전에 한 번 훑어봐 주세요.\n"
                         "[나의 공문 작성] → [공문 넣기]로 내 공문 목록에도 넣을 수 있습니다.")
        if failed:
            lines.append("\n넣지 못한 PDF:")
            lines += [f"  · {n}: {why}" for n, why in failed]
        self.log(f"✅ PDF로 서식 {len(made)}개 추가" + (f" · 못 넣음 {len(failed)}개" if failed else ""))
        (messagebox.showinfo if made else messagebox.showwarning)("나의 공문 업로드", "\n".join(lines),
                                                                 parent=self.root)
        if made:
            areas = [t.area for t in mine]
            if areas:
                self._set_area(max(set(areas), key=areas.count))
            self.picker.opened |= {pdf_import.BUNDLE}
            self._show_picker()

    # ================= 나의 공문 작성 =================
    def _tpl_key(self, t) -> str:
        """서식을 가리키는 키: 서식 폴더 기준 상대 경로(파일을 옮기지 않으면 그대로)."""
        try:
            return os.path.relpath(t.path, paths.template_dir()).replace("\\", "/")
        except ValueError:
            return t.path

    def _show_mydocs(self, tab: int | None = None):
        """왼쪽 메뉴 [나의 공문 작성]: 첫 탭 '나의 공문·업무 일정표' — 내 업무 공문(✎ 작성으로 바로 쓰기)과
        임대업무 할 일을 한 목록에서 달마다 체크한다(나의공문일정.json). 그 뒤 탭은 내가 만든 일정표."""
        if self.edit_mode:
            self._toggle_edit()
        if getattr(self, "mydocs_screen", None) is None:
            import schedule_view
            import work_schedule
            screen = tk.Frame(self.main, bg=ui_kit.PAGE)
            bar = ttk.Frame(screen, padding=(8, 8, 8, 0))
            bar.pack(fill="x")
            ttk.Button(bar, text="✕ 일정표 지우기", command=self._mydocs_del_board).pack(side="right")
            ttk.Button(bar, text="✎ 이름 바꾸기", command=self._mydocs_rename_board).pack(side="right", padx=6)
            ttk.Button(bar, text="➕ 일정표 추가", style="Accent.TButton",
                       command=self._mydocs_add_board).pack(side="right")
            ttk.Label(bar, text="내가 만든 일정표는 이름을 바꾸거나 지울 수 있습니다(나의 공문·업무 일정표는 그대로).",
                      foreground=ui_kit.SUB).pack(side="left")
            nb = ttk.Notebook(screen)
            nb.pack(fill="both", expand=True, padx=8, pady=(4, 0))
            docs = schedule_view.ScheduleBoard(
                nb, self.k, title="나의 공문·업무 일정표", path=work_schedule.merged_path(),
                defaults=work_schedule.merged_defaults, word="공문·업무", add_text="➕ 공문 넣기",
                on_add=self._mydocs_add, on_open=self._mydocs_open, task_button=True,
                intro="등록된 서식 중 내 업무 공문은 [➕ 공문 넣기], 그 밖의 할 일은 [➕ 업무 추가]로 한 목록에 넣고"
                      "(일반·매월·분기별·정해진 달) 달마다 체크합니다. 공문 줄의 [✎ 작성]을 누르면 그 공문 작성 화면으로 바로 갑니다.")
            nb.add(docs, text="  나의 공문·업무 일정표  ")
            self.mydocs_boards = [docs]
            self.mydocs_nb = nb
            self.my_boards = work_schedule.load_boards()         # 내가 만든 일정표 탭들(나의일정표목록.json)
            for entry in self.my_boards:
                self._mydocs_board_tab(entry)
            nb.bind("<<NotebookTabChanged>>", lambda _e: self.mydocs_boards[nb.index("current")].reload())
            self.mydocs_screen = screen
        if tab is not None:
            self.mydocs_nb.select(tab)
        self._cover(self.mydocs_screen)
        self._nav("mydocs")

    MYDOCS_FIXED = 1      # 나의 공문 작성 탭 중 고정 탭 수(나의 공문·업무 일정표) — 그 뒤는 내가 만든 일정표

    def _mydocs_board_tab(self, entry, select=False):
        import schedule_view
        import work_schedule
        board = schedule_view.ScheduleBoard(
            self.mydocs_nb, self.k, title=entry["name"], path=work_schedule.board_file(entry), defaults=list,
            intro="나만의 할 일을 [➕ 업무 추가]로 일반·매월·분기별·정해진 달로 넣고 달마다 체크합니다.")
        self.mydocs_nb.add(board, text=f"  {entry['name']}  ")
        self.mydocs_boards.append(board)
        if select:
            self.mydocs_nb.select(board)

    def _mydocs_save_boards(self) -> bool:
        import work_schedule
        try:
            work_schedule.save_boards(self.my_boards)
            return True
        except OSError as e:
            messagebox.showerror("일정표", f"일정표 목록을 저장하지 못했습니다.\n{e}", parent=self.root)
            return False

    def _mydocs_ask_name(self, title, initial=""):
        name = simpledialog.askstring(title, "일정표 이름", initialvalue=initial, parent=self.root)
        name = (name or "").strip()
        if not name:
            return None
        taken = {"나의 공문", "임대업무 일정표", "나의 공문·업무 일정표"} | {b["name"] for b in self.my_boards if b["name"] != initial}
        if name in taken:
            messagebox.showinfo(title, f"'{name}' 이름의 일정표가 이미 있습니다.", parent=self.root)
            return None
        return name

    def _mydocs_add_board(self):
        import work_schedule
        name = self._mydocs_ask_name("일정표 추가")
        if not name:
            return
        entry = work_schedule.new_board(name, self.my_boards)
        self.my_boards.append(entry)
        if self._mydocs_save_boards():
            self._mydocs_board_tab(entry, select=True)
        else:
            self.my_boards.remove(entry)

    def _mydocs_current_mine(self, title):
        i = self.mydocs_nb.index("current") - self.MYDOCS_FIXED
        if i < 0:
            messagebox.showinfo(title, "내가 만든 일정표 탭을 먼저 골라 주세요.\n"
                                "(나의 공문·업무 일정표 탭은 바꾸거나 지울 수 없습니다)", parent=self.root)
            return None
        return i

    def _mydocs_rename_board(self):
        i = self._mydocs_current_mine("이름 바꾸기")
        if i is None:
            return
        entry = self.my_boards[i]
        name = self._mydocs_ask_name("이름 바꾸기", entry["name"])
        if not name or name == entry["name"]:
            return
        old = entry["name"]
        entry["name"] = name
        if not self._mydocs_save_boards():
            entry["name"] = old
            return
        board = self.mydocs_boards[i + self.MYDOCS_FIXED]
        self.mydocs_nb.tab(board, text=f"  {name}  ")
        board.title_text = name
        for w in board.winfo_children():                     # 일정표 위 제목 글자도 바꾼다
            for c in w.winfo_children():
                if isinstance(c, ttk.Label) and c.cget("text") == old:
                    c.config(text=name)

    def _mydocs_del_board(self):
        import work_schedule
        i = self._mydocs_current_mine("일정표 지우기")
        if i is None:
            return
        entry = self.my_boards[i]
        if not messagebox.askyesno("일정표 지우기", f"'{entry['name']}' 일정표와 그 안의 할 일·체크를 모두 지울까요?\n"
                                   "(되돌릴 수 없습니다)", icon="warning", parent=self.root):
            return
        self.my_boards.pop(i)
        if not self._mydocs_save_boards():
            self.my_boards.insert(i, entry)
            return
        board = self.mydocs_boards.pop(i + self.MYDOCS_FIXED)
        self.mydocs_nb.forget(board)
        board.destroy()
        try:
            os.remove(work_schedule.board_file(entry))
        except OSError:
            pass

    def _mydocs_add(self, board):
        import schedule_view
        import work_schedule
        items = [(self._tpl_key(t), t.area, t.bundle, t.label) for t in self.templates]
        have = {x.get("tpl") for x in board.tasks}
        dlg = schedule_view.TemplatePickDialog(self.root, items, have, self.k)
        self.root.wait_window(dlg)
        if not dlg.result:
            return []
        out = []
        for key, name in dlg.result:
            task = work_schedule.new_task(name, dlg.kind, dlg.months)
            task["tpl"] = key
            out.append(task)
        return out

    def _mydocs_open(self, task):
        key = task.get("tpl", "")
        i = next((n for n, t in enumerate(self.templates) if self._tpl_key(t) == key), None)
        if i is None:                                  # 서식 파일 이름이 바뀌었으면 이름으로 찾는다
            title = task.get("title", "")
            i = next((n for n, t in enumerate(self.templates) if t.label == title), None)
        if i is None:
            messagebox.showwarning("나의 공문 작성", "이 공문의 서식을 찾지 못했습니다(지웠거나 이름이 바뀜).\n"
                                   "✕로 지우고 [공문 넣기]로 다시 넣어 주세요.", parent=self.root)
            return
        t = self.templates[i]
        if t.area != self.area:
            self._set_area(t.area)
        self._pick_template(i)

    def _collect_docs(self):
        """기록물등록대장 문서를 [다음]으로 넘기며 '수집' 폴더에 받는다.
        고른 것에 따라 PDF(000으로 가림)·첨부파일(PDF는 000으로 가림)·서식('수집한 서식')을 만든다."""
        hid, hpw = self.homnet_id.get().strip(), self.homnet_pw.get()
        if not (hid and hpw):
            messagebox.showwarning("계정 필요", "단지기본정보에서 홈넷 아이디와 비밀번호를 넣어 주세요.")
            self._show_complex()
            return
        import collector
        prev_dir, prev = collector.unfinished(paths.sub_dir("수집"))
        resume = False
        if prev_dir and prev.get("settings"):
            c = prev.get("counts") or {}
            ans = messagebox.askyesnocancel("이어 받기", (
                "지난번 대장 문서 받기가 끝까지 가지 못하고 멈췄습니다.\n\n"
                f"  받은 폴더: {os.path.basename(prev_dir)}\n"
                f"  {prev.get('done', 0)}/{prev.get('count', 0)}개째까지 봄 · 문서 {c.get('saved', 0)}개 저장\n"
                f"  마지막으로 본 문서: {prev.get('title') or '-'}\n\n"
                "[예] 멈춘 곳 다음 문서부터 이어 받기(같은 폴더·같은 설정)\n"
                "[아니요] 처음부터 새로 받기\n"
                "[취소] 그만두기"))
            if ans is None:
                return
            if ans:
                resume, opt = True, prev["settings"]
            else:
                collector.mark_finished(prev_dir)
        if not resume:
            dlg = CollectDialog(self.root)
            self.root.wait_window(dlg)
            opt = dlg.result
            if not opt:
                return
        vpn_id, vpn_pw = self.vpn_id.get().strip(), self.vpn_pw.get()
        dest = os.path.join(paths.template_dir(), dtpl.COLLECTED_DIR)
        info = self._info_values()
        dtpl.KNOWN_INFO = info                     # 관리소·단지명·담당자·전화번호 글자는 {…} 칸으로 바꾼다
        keep_phones = [info.get("전화번호", "")]   # 관리소 대표번호는 PDF에서 가리지 않는다
        stop = threading.Event()
        box = self._collect_progress(stop)

        def log(m):
            self.log(m)
            self.q.put(("call", lambda m=m: box["show"](m)))

        def work():
            import collector
            import session
            session.ensure_tunnel(self.log, vpn_id, vpn_pw)
            if not homnet.driver_alive(self.driver):
                self.driver = None
                self.driver = session.open_homnet(hid, hpw, self.log)
            out = prev_dir if resume else os.path.join(paths.sub_dir("수집"),
                                                       dt.datetime.now().strftime("%Y%m%d_%H%M%S"))
            if stop.is_set():
                raise RuntimeError("시작하기 전에 중단했습니다.")
            res = collector.collect(self.driver, out, opt["count"], log,
                                    only_internal=opt["only_internal"], password=hpw,
                                    keyword=opt["keyword"], auto_open=True, pdf=opt["pdf"],
                                    attachments=opt["attachments"], extra=opt["extra"], keep_phones=keep_phones,
                                    stop=stop, resume=resume, settings=opt, binders=opt.get("binders", ()), year=opt.get("year"),
                                    dedupe=opt.get("dedupe", True))
            res["made"] = []
            if opt["register"] and res["names"]:
                st = collector.load_progress(out)               # 이어 받기: 앞서 서식으로 넣은 문서는 빼고
                done = set(st.get("registered") or [])
                todo = [x for x in res["names"] if x not in done]
                try:
                    res["made"] = collector.import_to_templates(out, todo, dest, log, opt["area"])
                finally:
                    st["registered"] = sorted(done | set(todo))
                    collector.save_progress(out, st)
            return res

        def ok(res):
            box["close"]()
            made = res.get("made") or []
            att = res.get("attach") or {}
            self.log(f"✅ 대장 문서 {res['saved']}개 받음 · PDF {res.get('pdfs', 0)}개 · 첨부 {att.get('files', 0)}개"
                     f" · 서식 {len(made)}개 ({res['dir']})")
            if made:
                self._load_templates()
                done = {os.path.normcase(os.path.abspath(p)) for p in made}
                mine = [t for t in self.templates if os.path.normcase(os.path.abspath(t.path)) in done]
                areas = [t.area for t in mine]
                self._set_area(max(set(areas), key=areas.count) if areas else opt["area"])
                self.picker.opened |= {"수집한 서식", "수집한 서식(수신자 있음)"} | {t.bundle for t in mine}
                self._show_picker()
            head = []
            if res.get("error"):
                head.append(f"⚠ 받는 중 오류가 나서 멈췄습니다: {res['error']}\n"
                            "   그때까지 받은 문서는 저장했습니다.")
            if res.get("error") or res.get("stopped"):
                head.append(f"   {res.get('done', 0)}/{res.get('count', 0)}개째까지 봤습니다. "
                            "다시 [대장 문서 받기]를 누르면 멈춘 곳 다음부터 이어 받습니다.\n")
            if res.get("resumed"):
                head.append("⏩ 지난번 멈춘 곳부터 이어 받았습니다(아래 수는 앞서 받은 것까지 합친 수).")
            lines = head + [("⏹ 중간에 그만 받았습니다. " if res.get("stopped") else "") + f"{res['saved']}개 문서를 받았습니다.",
                     f"  - 보안 문서를 비밀번호로 연 것: {res.get('unlocked', 0)}개",
                     f"  - 받지 않음: '조회' 화면 {res.get('views', 0)}개, 열지 못한 보안 문서 {res.get('encrypted', 0)}개"
                     + (f", 내부결재 아님 {res['skipped']}개" if res.get("skipped") else "")]
            if opt["pdf"]:
                lines.append(f"  - PDF {res.get('pdfs', 0)}개 (PDF 폴더 · 이름·동호수·연락처는 000)")
            if opt["attachments"]:
                lines.append(f"  - 첨부파일 {att.get('files', 0)}개 (첨부 폴더 · PDF {att.get('pdf', 0)}개에서 "
                             f"{att.get('masked', 0)}곳을 000으로 가림)")
                if att.get("scanned"):
                    lines.append("  ⚠ 스캔(그림)이라 가리지 못한 PDF: " + ", ".join(att["scanned"][:5])
                                 + (" …" if len(att["scanned"]) > 5 else ""))
                if att.get("locked"):
                    lines.append("  ⚠ 암호가 걸려 가리지 못한 PDF(그대로 둠): " + ", ".join(att["locked"][:5])
                                 + (" …" if len(att["locked"]) > 5 else ""))
                if att.get("other"):
                    lines.append("  ⚠ PDF가 아니라 가리지 않은 파일(한글·엑셀 등): " + ", ".join(att["other"][:5])
                                 + (" …" if len(att["other"]) > 5 else ""))
            if res.get("off_binder"):
                lines.append(f"  - 고른 편철이 아니라 건너뜀: {res['off_binder']}개")
            if res.get("similar"):
                lines.append(f"  - 비슷한 제목(날짜·월만 다름)이라 건너뜀: {res['similar']}개")
            if res.get("unlocked"):
                lines.append(f"  - 보안 문서 {res['unlocked']}개는 비밀번호로 열고 인적사항을 OOO으로 바꿔 저장")
            if res.get("by_binder"):
                lines.append("  - 편철별: " + ", ".join(f"{b} {len(v)}건" for b, v in sorted(res["by_binder"].items()))
                             + "\n    (받은 폴더의 '편철별' 폴더 · 편철별_목록.csv)")
            if made:
                where = (f"[{opt['area']}] 분야" if opt["area"] in CollectDialog.AREAS[1:]
                         else "편철에 맞는 분야(임대·시설·주거복지·주택관리)")
                lines.append(f"\n서식 {len(made)}개를 {where}의 '기타 공문 → 편철 · (편철 이름)' 묶음에 넣었습니다.\n"
                             "이름·동호수·연락처는 공문 쓸 때 넣는 칸이 되었고, 그 밖의 사람 이름은 000으로 바꿨습니다.\n"
                             "문장 속 개인정보가 남아 있을 수 있으니 쓰기 전에 한 번 훑어봐 주세요.")
            lines.append(f"\n받은 폴더: {res['dir']}")
            if messagebox.askyesno("받기 완료" if not (res.get("error") or res.get("stopped")) else "받기 멈춤",
                                   "\n".join(lines) + "\n\n받은 폴더를 열까요?"):
                os.startfile(res["dir"])

        def err(ex):
            box["close"]()
            messagebox.showerror("받기 실패", f"{ex}\n\n받다가 멈췄다면 받은 문서는 저장되어 있습니다. "
                                 "다시 [대장 문서 받기]를 누르면 멈춘 곳부터 이어 받을지 묻습니다.")

        if self.busy:
            box["close"]()
        self.run_bg(work, ok, err)

    def _collect_progress(self, stop: threading.Event) -> dict:
        """대장 문서 받는 동안 띄우는 작은 창: 지금 하는 일과 [■ 그만 받기] 단추.
        누르면 지금 문서까지만 받고 멈춘 뒤, 받은 문서는 PDF·서식으로 정리한다."""
        win = tk.Toplevel(self.root)
        win.title("대장 문서 받는 중")
        win.resizable(False, False)
        win.attributes("-topmost", True)
        f = ttk.Frame(win, padding=14)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text="홈넷 대장 문서를 받고 있습니다…", font=FONT_B).pack(anchor="w")
        now = tk.StringVar(value="홈넷에 로그인하는 중")
        ttk.Label(f, textvariable=now, width=64, foreground="#555").pack(anchor="w", pady=(6, 10))
        bar = ttk.Progressbar(f, mode="indeterminate", length=420)
        bar.pack(fill="x")
        bar.start(15)

        def halt():
            if stop.is_set():
                return
            stop.set()
            btn.config(state="disabled", text="멈추는 중… (지금 문서까지 받고 정리합니다)")
            self.log("⏹ [그만 받기]를 눌렀습니다. 지금 문서까지 받고 멈춥니다.")

        btn = ttk.Button(f, text="■ 그만 받기", command=halt)
        btn.pack(anchor="e", pady=(10, 0))
        win.protocol("WM_DELETE_WINDOW", halt)

        def show(m: str):
            if win.winfo_exists():
                now.set(m.strip()[:70])

        def close():
            if win.winfo_exists():
                bar.stop()
                win.destroy()
        return {"show": show, "close": close, "win": win, "halt": halt}

    # ================= 기타 =================
    def _clear_accounts(self):
        if not messagebox.askyesno("계정 지우기", "저장된 VPN·홈넷 계정을 지울까요?\n(관리소 정보는 남습니다)"):
            return
        settings_store.clear()
        for e in (self.vpn_id, self.vpn_pw, self.homnet_id, self.homnet_pw):
            e.delete(0, "end")
        self.remember.set(False)
        self.log("저장된 계정을 지웠습니다.")

    # 바로가기 [사용 방법] · 메뉴 [도움말 → 사용 방법]: 기능별 자세한 사용법(사용 설명서는 기능 소개만 하고 여기로 안내한다)
    HELP_SECTIONS = (
        ("처음 한 번 — 단지기본정보", (
            "왼쪽 [환경 설정] → [단지기본정보 열기], 또는 왼쪽 아래 관리소 카드를 누릅니다. 여기 넣은 값은 모든 공문의 빈칸에 자동으로 들어갑니다.",
            "[단지명]만 넣으면 관리소명·약칭은 자동으로 만들어집니다(예: 광주우산3 → 광주우산3관리소, 우산3).",
            "담당자 이름·전화번호, 공급유형, 동 범위, 평형·세대수, 계좌·업체를 넣습니다. 평형이 더 있으면 [➕ 평형 추가]로 칸을 늘립니다.",
            "마우스 휠로 내려 홈넷 아이디(사번)·비밀번호를 넣습니다. 다 넣었으면 [저장]. 공문은 홈넷에 먼저 로그인한 뒤(사무실 밖은 VPN 접속 후) 작성합니다.",
            "화면 색·글씨체는 왼쪽 메뉴 [환경 설정]에서 고르고 [저장하고 다시 시작]을 누릅니다('내 사진'도 고를 수 있습니다).")),
        ("공문 쓸 때마다", (
            "① 처음 화면의 분야 카드나 [새 공문 작성하기], 또는 왼쪽 메뉴 [서식 고르기]에서 서식을 고릅니다. "
            "검색칸에 낱말(예: 승강기, 관리비)만 적어도 모든 분야에서 찾아 줍니다.",
            "② 받는 분 이름과 날짜를 넣습니다. 빨간 * 칸은 꼭 넣습니다. 날짜 칸을 누르면 달력이 열립니다.",
            "③ 여러 명에게 보낼 때는 주황 상자의 [📎 업로드할 엑셀 고르기]로 수신자 엑셀을 고릅니다.",
            "④ 확인하기에서 제목·수신자를 봅니다. [✏ 본문 직접 고치기]로 본문을 고치고, [✔ 올바른 문서 만들기]를 누르면 "
            "날짜·금액 표기, 항목 번호, '끝.' 표시, 행정용어를 공문서 규칙대로 고쳐 줍니다.",
            "⑤ [홈넷에 자동 작성]을 누르면 브라우저가 열려 표준기안문에 제목·수신자·본문을 넣습니다. "
            "붙임 파일을 넣고 [결재올림]은 직접 누릅니다.",
            "제출기한·계약기간처럼 꼭 지켜야 하는 날짜는 본문에 빨간 글씨로 들어갑니다(내부결재는 검은 글씨).",
            "공문마다 넣는 법은 공문 작성 화면 오른쪽 위 [ⓘ 도움말]에 있습니다.")),
        ("새 공문 작성하기 — 예) 갱신계약 사전서류 제출 안내(영구임대)", (
            "① 홈 화면의 [새 공문 작성하기]를 누르고, 임대 분야에서 [갱신계약 사전서류 제출 안내(영구임대)]를 누릅니다.",
            "② [📎 갱신대상 엑셀 넣기]로 WISE [갱신대상생성]에서 받은 엑셀을 넣습니다. 세대마다 '단지 동 호 입주자 귀하'로 "
            "수신자가 들어가고, 갱신월이 자동으로 맞춰지며, 원본 엑셀은 열기 암호를 건 붙임 파일로 1안에 붙습니다.",
            "③ [한글파일 넣기]로 우리 단지에서 쓰던 영구임대 갱신계약 사전 서류제출 안내문 한글파일(.hwp·.hwpx)을 처음 한 번만 넣습니다. "
            "작성할 때마다 신청기간·제출기한·안내문 시행일·갱신월·절차표 날짜만 이번 공문에 맞게 바꿔 붙입니다.",
            "④ 결과: 1안 내부결재(붙임: 날짜 바뀐 한글 안내문 + 암호 건 갱신대상 엑셀)와 2안 세대별 안내문"
            "(수신자: 동·호 입주자 귀하, 붙임: 날짜 바뀐 한글 안내문)이 만들어집니다.",
            "⑤ [홈넷에 자동 작성 ▶]을 누르면 공문을 자동으로 작성해 줍니다.")),
        ("나의 공문 작성 (왼쪽 메뉴 ★)", (
            "[➕ 공문 넣기]로 내 업무 공문만 골라 구분(일반·매월·분기별·정해진 달)을 정해 넣습니다. 업로드한 PDF 공문은 맨 위에 있습니다.",
            "◀ ▶ 와 [이번 달]로 달을 바꾸며 그 달에 쓴 공문을 체크합니다. '끝낸 공문 숨기기'를 켜면 체크한 공문은 숨습니다.",
            "[✎ 작성]을 누르면 그 공문 작성 화면으로 바로 갑니다. ✕는 목록에서만 뺍니다(서식은 그대로).",
            "[➕ 일정표 추가]로 나만의 일정표 탭을 여러 개 만들 수 있습니다(처음엔 '나의 공문·업무 일정표' 하나만). "
            "임대업무 일정표와 같은 방식으로 할 일을 넣고 체크하며, [✎ 이름 바꾸기]·[✕ 일정표 지우기]로 고칩니다.")),
        ("나의 공문 업로드 (PDF → 서식)", (
            "바로가기 [나의 공문 업로드](또는 파일 메뉴)를 누르고 공문 PDF를 고릅니다(여러 개 가능).",
            "서식이 만들어져 서식 고르기 오른쪽 '기타 공문'의 '나의 업로드 공문' 묶음에 들어갑니다. "
            "이름·동호수·연락처·날짜는 공문 쓸 때 넣는 칸이 됩니다.",
            "남은 개인정보가 없는지 처음 쓰기 전에 한 번 훑어보세요.")),
        ("임대 담당자 업무기록", (
            "바로가기 [임대 담당자 업무기록]을 누르고 [자격검증 기록]과 [예비입주자 관리] 중에서 고릅니다.",
            "자격검증 기록: 갱신계약·주택정기·명의변경 주민등록 검증결과를 표로 적습니다. 칸을 두 번 누르거나 바로 글자를 치면 고치고, "
            "Enter·Tab으로 저장하며 옮겨 갑니다. [＋ 행 추가]·[행 삭제]로 줄을 늘리고 지웁니다.",
            "[⬇ 양식 내려받기]로 지금까지의 기록이 든 엑셀을 받아 고치거나 새 줄을 적고, [⬆ 엑셀 올려 적용]으로 넣습니다(시트 이름·칸 제목은 바꾸지 마세요).",
            "갱신계약은 요청일부터 7일 안에 범정부 송신을 적지 않았거나, 송신한 뒤 조사완료일이 비어 있으면(송신 40일 뒤가 예상일) 홈 [이달의 업무]에 나옵니다. 날짜를 적으면 사라집니다.",
            "기록한 차수·요청일·요청건수는 갱신계약·주택소유 정기검색 공문을 쓸 때 자동으로 들어갑니다.",
            "예비입주자 관리: 해약·명도한 세대에 예비자를 안내하고 계약·입주까지 적는 표입니다. 칸을 누르면 바로 적고 저장됩니다. "
            "계약 안내일을 넣으면 체결기한(14일 뒤), 계약일을 넣으면 입주일(한 달 뒤)이 채워집니다(고칠 수 있음).",
            "날짜는 달력에서 고르거나 숫자만 칩니다(124·1204 → 올해 12월 4일, 1월 24일은 0124). "
            "노란 칸은 다음에 할 일, 빨간 줄은 공사·보류입니다. 담당자 확인에서 '입주완료'를 고르거나 [완료로 보내기]를 누르면 숨기고, 지연(보수공사·잔금)을 고르면 이유가 홈 [이달의 업무]에 나옵니다. "
            "계약일을 안 적은 세대의 체결기한과, 계약한 세대의 입주기한(입주일, 비었으면 계약일부터 한 달)은 홈 [이달의 업무]에 나옵니다. "
            "쓰던 엑셀은 [⬆ 엑셀 가져오기]로 넣습니다. 이름은 화면에 다 보이고, 파일에는 이 PC에서만 풀리는 암호로 저장합니다.",
            "할 일 체크(임대업무 일정표)는 왼쪽 메뉴 [나의 공문 작성]의 '나의 공문·업무 일정표'에서 합니다.")),
        ("품질평가서 작성", (
            "왼쪽 메뉴 [품질평가서 작성]을 누르고 ① 초안 작성 → ② 폴더링 → ③ 한글파일 작성 차례로 진행합니다(테스트 중).",
            "③ 한글파일 작성에서 직접 폴더링해 둔 폴더가 있으면 [📂 내가 만든 폴더링 적용하기…]로 골라 그 사진을 넣습니다.",
            "[작년도 초안]에 작년 평가표, [품질평가 초안 작성]에 올해 평가표(빈 양식도 됨)를 [파일 넣기…]로 넣습니다.",
            "대장 연도를 고르고 [대장관리 참고해 초안 작성]을 누르면 작년 근거와 같은 종류의 올해 문서를 홈넷 대장에서 찾아 "
            "평가 근거에 적습니다. 처음에는 몇 분 걸리고, 다음부터는 새로 등록된 문서만 더 읽습니다.",
            "점수를 넣고 [평가표에 저장]을 누릅니다. [완성본 엑셀로 저장…]과 [증빙 폴더 만들기]는 초안 옆 '품질평가 작성' 폴더에 만듭니다.")),
        ("대장 문서 받기 (파일 메뉴)", (
            "[파일 → 홈넷 대장 문서 받기]를 누르면 기록물등록대장의 문서를 PDF로 받습니다. "
            "이름·동호수·연락처는 000으로 가리고, 서식으로 넣으면 공문 쓸 때 넣는 칸이 됩니다.",
            "받는 동안 뜨는 작은 창의 [■ 그만 받기]를 누르면 지금 문서까지만 받고 멈춥니다.")),
        ("기록 폴더와 다른 PC로 옮기기", (
            "설정·서식·작성 이력·일정표·나의 공문은 KODAS.exe 옆 'KODAS 데이터' 폴더에 저장됩니다.",
            "PC를 바꿀 때는 KODAS 폴더를 통째로 가져가면 그대로 씁니다. 홈넷 계정만 새 PC에서 다시 넣습니다.",
            "담당자가 바뀌면 [파일 → 저장된 계정 지우기]를 누릅니다.")),
    )

    def _show_help(self):
        """[사용 방법]: 기능 카드 중 하나를 누르면 그 기능의 튜토리얼(화면을 직접 열고 강조)을 보여 준다.
        아래 버튼: [처음부터 전체 보기](모든 기능 튜토리얼) · [글로 된 사용 방법](예전 스크롤 창)."""
        if getattr(self, "tutorial_on", None):
            return
        cards = [(f"{n}. {p}", sub, lambda p=p: self.root.after(50, lambda: self._tutorial(p)))
                 for n, (p, sub) in enumerate([x for x in self.TUTORIAL_PARTS
                                               if x[0] not in self.TUTORIAL_HIDDEN], 1)]
        self._choice_menu("사용 방법", cards, cols=3,
                          subtitle="궁금한 기능을 누르면 그 화면을 직접 열어 차례로 짚어 드립니다.",
                          buttons=(("▶ 처음부터 전체 보기", lambda: self.root.after(50, self._tutorial)),
                                   ("📄 글로 된 사용 방법", self._show_help_text)))

    def _show_help_text(self):
        """[글로 된 사용 방법]: 기능별 사용법을 스크롤 창으로 보여 준다(공문별 [ⓘ 도움말] 창과 같은 모양)."""
        old = getattr(self, "usage_win", None)
        if old is not None and old.winfo_exists():
            old.deiconify()
            old.lift()
            return
        win = self.usage_win = tk.Toplevel(self.root)
        win.title("사용 방법")
        win.transient(self.root)
        win.configure(bg="white")
        tk.Label(win, text="ⓘ  KODAS 사용 방법", font=(ui_kit.FONT, 12, "bold"), bg="white", fg=BROWN,
                 anchor="w").pack(fill="x", padx=18, pady=(14, 6))
        ttk.Button(win, text="닫기", command=win.destroy).pack(side="bottom", pady=(4, 12))
        box = tk.Frame(win, bg="white")
        box.pack(fill="both", expand=True, padx=14)
        txt = tk.Text(box, wrap="word", font=FONT, bg="white", relief="flat", bd=0,
                      width=74, height=30, padx=4, spacing1=3, spacing3=3)
        sb = ttk.Scrollbar(box, orient="vertical", command=txt.yview)
        txt.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        txt.pack(side="left", fill="both", expand=True)
        txt.tag_configure("h", font=FONT_B, foreground=ACCENT, spacing1=12)
        txt.tag_configure("li", lmargin1=8, lmargin2=22)
        txt.tag_configure("warn", foreground="#c0392b", spacing1=12)
        for head, lines in self.HELP_SECTIONS:
            txt.insert("end", head + "\n", "h")
            for line in lines:
                bullet = "" if line[:1] in "①②③④⑤" else "•  "
                txt.insert("end", bullet + line + "\n", "li")
        txt.insert("end", "※ 브라우저 창은 작성이 끝날 때까지 닫지 마세요.\n", "warn")
        txt.config(state="disabled")
        win.bind("<Escape>", lambda _e: win.destroy())
        txt.bind("<MouseWheel>", lambda e: (txt.yview_scroll(-1 if e.delta > 0 else 1, "units"), "break")[1])
        win.update_idletasks()
        x = self.root.winfo_rootx() + max(0, (self.root.winfo_width() - win.winfo_width()) // 2)
        win.geometry(f"+{x}+{self.root.winfo_rooty() + 40}")
        win.focus_set()

    def _help(self, text: str) -> None:
        if text not in self.help_lines:
            self.help_lines.append(text)

    def _show_page_help(self):
        """머리 [ⓘ 도움말]: 공문 작성 화면이면 이 공문의 설명을 한 번에, 아니면 사용 방법."""
        t = self.current
        if self._overlay_shown() or t is None:
            self._show_help()
            return
        old = getattr(self, "help_win", None)
        if old is not None and old.winfo_exists():
            old.destroy()
        win = self.help_win = tk.Toplevel(self.root)
        win.title("도움말")
        win.transient(self.root)
        win.configure(bg="white")
        tk.Label(win, text=f"ⓘ  {t.label}", font=(ui_kit.FONT, 12, "bold"), bg="white", fg=BROWN,
                 anchor="w", justify="left", wraplength=int(560 * self.k)).pack(fill="x", padx=18, pady=(14, 6))
        txt = tk.Text(win, wrap="word", font=FONT, bg="white", relief="flat", bd=0,
                      width=70, height=1, padx=4, spacing1=3, spacing3=3)
        txt.pack(fill="both", expand=True, padx=14)
        txt.tag_configure("h", font=FONT_B, foreground=ACCENT, spacing1=10)
        txt.tag_configure("li", lmargin1=8, lmargin2=22)
        txt.insert("end", "이 공문 넣는 법\n", "h")
        for line in self.help_lines:
            txt.insert("end", "•  " + line + "\n", "li")
        txt.insert("end", "확인하고 작성하기\n", "h")
        for line in ("[✏ 본문 직접 고치기]를 누르면 본문이 열립니다. 파란 글씨 { } 는 위에 넣은 이름·날짜로 "
                     "바뀌는 자리이고, 표는 | 로 칸을 나눕니다.",
                     "고친 내용은 이번 작성에만 쓰입니다. 계속 쓰려면 [고친 내용을 서식에 저장]을 누릅니다.",
                     "[홈넷에 자동 작성]은 표준기안문에 제목·수신자·본문을 넣고 멈춥니다. "
                     "[결재올림]은 확인 후 직접 눌러 주세요.",
                     "브라우저 창은 작성이 끝날 때까지 닫지 마세요."):
            txt.insert("end", "•  " + line + "\n", "li")
        txt.update_idletasks()
        rows = txt.count("1.0", "end", "displaylines")
        rows = rows[0] if isinstance(rows, tuple) else (rows or 20)
        txt.config(height=min(28, rows + 1), state="disabled")
        ttk.Button(win, text="닫기", command=win.destroy).pack(pady=(4, 12))
        win.bind("<Escape>", lambda _e: win.destroy())
        win.update_idletasks()
        x = self.root.winfo_rootx() + self.root.winfo_width() - win.winfo_width() - 40
        win.geometry(f"+{max(0, x)}+{self.root.winfo_rooty() + 60}")
        win.focus_set()

    def _show_template_help(self):
        messagebox.showinfo("서식 만드는 법", (
            "서식은 [파일 → 서식 폴더 열기]의 txt 파일입니다. 메모장으로 고치거나 복사해 새로 만들 수 있습니다.\n\n"
            "맨 위 머리말\n"
            "  제목: 공문 제목\n  수신자: {주소} {이름} 귀하   (내부결재면 '내부결재')\n"
            "  구분: 목록에서 묶을 이름\n  ---   ← 이 줄 아래가 본문\n\n"
            "빈칸\n"
            "  {이름} {주소} — 공문마다 입력\n"
            "  {단지명} {담당자} {전화번호} {관리소} — 기본정보에서 자동\n"
            "  {날짜:제출기한} → 2026년 11월 6일(금)\n"
            "  {날짜:만료일|일} → 2026년 11월 6일   |월 → 2026년 11월   |점 → 2026.11.06.\n"
            "  {입력:차수} — 직접 적는 칸   {숫자:수량=10} — 숫자(처음 값 10)   {금액:청구액} — 금○원(금…원)\n"
            "  {계산:금액=수량*단가} — 다른 칸으로 계산   {단지:관리소명} — 단지기본정보의 값\n"
            "  {선택:항목=가|나|다} — 체크해서 고르는 칸(여러 개 → '가, 다')   "
            "표 줄의 {선택값:형별} — 고른 것마다 그 줄을 하나씩   "
            "{선택:형별=단지:형} — 단지기본정보 평형을 형으로 묶어 고르기(36.67 → 36)   "
            "{선택:형별=단지:평형|형} — 단지기본정보 평형에서 고르기(|형 51 · |면적 51.93 · |형별 51형(전용면적 51.93㎡))\n"
            "  머리말 '분야: 시설' → 시작 화면 분야,  '주기: 매월'·'주기: 매주' → 매월·매주 작성 묶음\n\n"
            "표\n"
            "  | 구분 | 내용 |   ← 첫 줄은 머리글\n"
            "  칸 안 줄바꿈 <br>, 위 칸과 합치기 ^, 왼쪽 칸과 합치기 <"))

    def _toggle_maximize(self):
        self.root.state("normal" if self.root.state() == "zoomed" else "zoomed")

    # ================= 환경 설정: 디자인 =================
    FONT_DEFAULT = "디자인 기본 글씨체"
    SAMPLE = "가나다라 공문 자동작성 2026. 11. 16."

    def _build_tab_design(self):
        """디자인 5가지 + 내 사진 디자인과 글씨체를 고르는 화면. 저장하면 다시 시작해 적용한다."""
        from tkinter import font as tkfont
        outer = ttk.Frame(self.nb)
        self.nb.add(outer, text="  환경 설정  ")
        tab = ttk.Frame(self._scroll_area(outer), padding=(18, 12))   # 노트북처럼 화면이 작으면 마우스 휠로 내려 본다
        tab.pack(fill="both", expand=True)
        saved = self.cfg.get("design") or {}
        self.design_name = tk.StringVar(value=ui_kit.DESIGN)
        have = set(tkfont.families(self.root))
        fonts = [f for f in ui_kit.FONT_CHOICES if f in have] or ["맑은 고딕"]
        self.design_font = tk.StringVar(value=saved.get("font") if saved.get("font") in fonts else self.FONT_DEFAULT)
        # 내 사진 디자인: 고른 사진 파일과 거기서 뽑은 색 (저장한 적 있으면 그대로 보여 준다)
        photo = paths.data_file(saved.get("photo", "")) if saved.get("name") == ui_kit.PHOTO_DESIGN else ""
        self.photo_path = photo if photo and os.path.isfile(photo) else ""
        self.photo_colors = saved.get("colors") if self.photo_path else None
        self.photo_new = False
        self._photo_thumb = None

        # 단지기본정보(계정·단지·평형·결재정보·계좌·업체): 환경 설정에서 연다(사용자 요청 2026-12-02)
        ttk.Label(tab, text="단지기본정보", font=(ui_kit.FONT, 13, "bold")).pack(anchor="w")
        ttk.Label(tab, foreground=SUB, text="홈넷 계정 · 관리소·단지명 · 평형·세대수 · 결재정보 기본값 · 계좌·업체를 넣습니다. "
                                             "여기 값은 모든 공문의 빈칸에 자동으로 들어갑니다.").pack(anchor="w", pady=(2, 8))
        ttk.Button(tab, text="단지기본정보 열기", style="Accent.TButton",
                   command=self._show_complex).pack(anchor="w")
        ttk.Separator(tab).pack(fill="x", pady=(14, 10))
        # 내 데이터: 설정·서식·기록을 파일 하나로 저장하고, 다른 PC·새 KODAS에서 가져와 그대로 쓴다
        ttk.Label(tab, text="내 데이터", font=(ui_kit.FONT, 13, "bold")).pack(anchor="w")
        ttk.Label(tab, foreground=SUB, text="[데이터 가져오기]: 저장해 둔 파일을 고르면 그 설정 그대로 KODAS가 다시 켜집니다"
                                             "(지금 데이터는 먼저 백업). 다른 PC에서는 홈넷 비밀번호만 다시 넣어 주세요.\n"
                                             "[데이터 저장하기]: 단지기본정보·환경 설정·서식(고친 서식 포함)·자격검증 기록·"
                                             "나의공문·업무일정·품질평가 대장을 zip 파일 하나로 저장합니다.\n"
                                             "[데이터 초기화]: 단지기본정보를 포함한 모든 데이터를 지우고 처음 상태로 다시 시작합니다(먼저 저장해 두세요).\n"
                                             "자동 백업: 한 달마다 KODAS.exe 옆 'KODAS 자동백업' 폴더에 저장합니다(초기화해도 남음, 최근 12개). "
                                             "되살릴 때는 [데이터 가져오기]에서 그 파일을 고르세요."
                  ).pack(anchor="w", pady=(2, 8))
        b2 = ttk.Frame(tab)
        b2.pack(anchor="w")
        ttk.Button(b2, text="데이터 가져오기", style="Accent.TButton", command=self._import_data).pack(side="left")
        ttk.Button(b2, text="데이터 저장하기", style="Accent.TButton", command=self._export_data).pack(side="left", padx=8)
        ttk.Style(self.root).configure("Danger.TButton", foreground="#c62828")
        ttk.Button(b2, text="데이터 초기화", style="Danger.TButton", command=self._reset_data).pack(side="left", padx=(16, 0))
        ttk.Button(b2, text="자동 백업 폴더 열기", command=self._open_auto_backup).pack(side="left", padx=(16, 0))
        ttk.Separator(tab).pack(fill="x", pady=(14, 10))
        # 임대유형: 자격검증 기록·갱신계약 공문의 기본(사용자 요청 2026-12-08)
        import verify_log as vl
        ttk.Label(tab, text="임대유형", font=(ui_kit.FONT, 13, "bold")).pack(anchor="w")
        ttk.Label(tab, foreground=SUB, text="고른 유형으로 자격검증 기록이 열리고, 유형 표시가 없는 공문도 그 유형의 기록을 씁니다. "
                                             "(영구임대는 갱신계약 조사완료일이 수급자·비수급자 둘)").pack(anchor="w", pady=(2, 4))
        self.rent_kind_var = tk.StringVar(value=vl.kind_of_cfg(self.cfg))
        rk = ttk.Frame(tab)
        rk.pack(anchor="w")
        ui_kit.segmented(rk, self.rent_kind_var, vl.KINDS, command=self._set_rent_kind, font_size=11).pack(side="left")
        ttk.Separator(tab).pack(fill="x", pady=(14, 10))
        # 컴퓨터 켤 때 KODAS 자동 켜기(시작프로그램 바로가기, 사용자 요청 2026-12-08)
        ttk.Label(tab, text="자동 켜기", font=(ui_kit.FONT, 13, "bold")).pack(anchor="w")
        self.autostart_var = tk.BooleanVar(value=autostart.enabled())
        ttk.Checkbutton(tab, text="컴퓨터를 켜면 KODAS 자동으로 켜기", variable=self.autostart_var,
                        command=self._toggle_autostart).pack(anchor="w", pady=(4, 0))
        ttk.Separator(tab).pack(fill="x", pady=(14, 10))
        ttk.Label(tab, text="디자인", font=(ui_kit.FONT, 13, "bold")).pack(anchor="w")
        ttk.Label(tab, foreground=SUB, text="마음에 드는 디자인을 누르고 [저장하고 다시 시작]을 누르면 "
                                             "프로그램이 다시 켜지면서 바뀝니다. 작성 중인 내용은 저장해 두세요.\n"
                                             "'내 사진'을 누르면 사진을 골라, 사진의 색으로 화면을 꾸미고 "
                                             "첫 화면 배너에 사진을 깝니다.").pack(anchor="w", pady=(2, 10))
        grid = ttk.Frame(tab)
        grid.pack(anchor="w")
        self.design_cards = {}
        for i, name in enumerate(list(ui_kit.DESIGNS) + [ui_kit.PHOTO_DESIGN]):
            card = tk.Canvas(grid, width=int(230 * self.k), height=int(150 * self.k), highlightthickness=0,
                             bg=ttk.Style().lookup("TFrame", "background") or "#fafafa", cursor="hand2")
            card.grid(row=i // 3, column=i % 3, padx=(0, 14), pady=(0, 14))
            card.bind("<Button-1>", lambda _e, n=name: self._pick_design(n))
            self.design_cards[name] = card
        ff = ttk.Frame(tab)
        ff.pack(anchor="w", pady=(4, 0))
        ttk.Label(ff, text="글씨체", font=FONT_B).pack(side="left")
        cb = ttk.Combobox(ff, state="readonly", width=20, textvariable=self.design_font,
                          values=[self.FONT_DEFAULT] + fonts)
        cb.pack(side="left", padx=8)
        cb.bind("<<ComboboxSelected>>", lambda _e: self._draw_design_cards())
        self.photo_btn = ttk.Button(ff, text="사진 바꾸기", command=self._choose_photo)
        self.design_sample = tk.Label(tab, text=self.SAMPLE, anchor="w", bg="white", fg=BROWN, padx=12, pady=8)
        self.design_sample.pack(anchor="w", fill="x", pady=(10, 0))
        b = ttk.Frame(tab)
        b.pack(anchor="w", pady=(14, 0))
        ttk.Button(b, text="저장하고 다시 시작", style="Accent.TButton", command=self._save_design).pack(side="left")
        ttk.Button(b, text="처음 디자인으로", command=lambda: (self.design_font.set(self.FONT_DEFAULT),
                                                          self._pick_design(ui_kit.DEFAULT_DESIGN))
                   ).pack(side="left", padx=8)
        self._draw_design_cards()

    def _design_data(self, name: str) -> dict:
        """디자인 이름의 색 묶음. 내 사진은 사진에서 뽑은 색(사진이 없으면 기본 색)."""
        if name == ui_kit.PHOTO_DESIGN:
            return self.photo_colors or ui_kit.DESIGNS[ui_kit.DEFAULT_DESIGN]
        return ui_kit.DESIGNS[name]

    def _design_font(self, name: str) -> str:
        f = self.design_font.get()
        return self._design_data(name)["font"] if f == self.FONT_DEFAULT else f

    def _pick_design(self, name: str):
        if name == ui_kit.PHOTO_DESIGN and not self.photo_path:
            self._choose_photo()
            return
        self.design_name.set(name)
        self._draw_design_cards()

    def _choose_photo(self) -> bool:
        """사진 파일을 골라 색을 뽑는다. 고르면 True."""
        path = filedialog.askopenfilename(
            parent=self.root, title="디자인에 쓸 사진 고르기",
            filetypes=[("사진", "*.jpg *.jpeg *.png *.bmp *.gif *.webp"), ("모든 파일", "*.*")])
        if not path:
            return False
        try:
            colors = ui_kit.palette_from_photo(path)
        except Exception as e:
            messagebox.showerror("사진 고르기", f"사진을 읽지 못했습니다.\n{e}", parent=self.root)
            return False
        self.photo_path, self.photo_colors, self.photo_new = path, colors, True
        self.design_name.set(ui_kit.PHOTO_DESIGN)
        self._draw_design_cards()
        return True

    def _photo_preview(self, w: int, h: int):
        """미리보기 카드의 배너 자리에 넣을 작은 사진(첫 화면 배너처럼 왼쪽을 어둡게 덮는다)."""
        try:
            from PIL import Image, ImageOps, ImageTk
            src = ui_kit._photo(self.photo_path)
            pic = ImageOps.fit(src, (w, h), method=Image.LANCZOS).convert("RGBA")
            fade = Image.linear_gradient("L").rotate(90).resize((w, h)).point(lambda p: int(215 - p * 0.55))
            cover = Image.new("RGBA", (w, h), ui_kit.rgb(self.photo_colors["hero"][1]))
            cover.putalpha(fade)
            pic.alpha_composite(cover)
            return ImageTk.PhotoImage(pic, master=self.root)
        except Exception:
            return None

    def _draw_design_cards(self):
        """디자인마다 작은 미리보기: 바탕·왼쪽 메뉴·배너·단추·글자."""
        k = self.k
        for name, cv in self.design_cards.items():
            d = self._design_data(name)
            picked = name == self.design_name.get()
            font = self._design_font(name)
            cv.delete("all")
            W, H = int(cv["width"]), int(cv["height"])
            is_photo = name == ui_kit.PHOTO_DESIGN
            if is_photo and not self.photo_path:       # 아직 사진을 안 고름: 사진 고르기 칸
                cv.create_rectangle(3, 3, W - 3, H - 3, fill="#ffffff", outline="#9fb0cc", dash=(5, 3))
                cv.create_text(W / 2, H / 2 - 18 * k, text="", fill=ui_kit.PRIMARY, font=("Segoe MDL2 Assets", 18))
                cv.create_text(W / 2, H / 2 + 12 * k, text="내 사진으로 꾸미기", fill=ui_kit.TEXT,
                               font=(ui_kit.FONT, 11, "bold"))
                cv.create_text(W / 2, H / 2 + 32 * k, text="눌러서 사진 고르기", fill=SUB, font=(ui_kit.FONT, 8))
                continue
            ui_kit.round_rect(cv, 2, 2, W - 2, H - 2, 12 * k, fill=d["page"],
                       outline=d["primary"] if picked else d["border"], width=3 if picked else 1)
            cv.create_rectangle(10 * k, 10 * k, 52 * k, H - 38 * k, fill=d["sidebar"], outline=d["border"])
            tab, tc = d.get("tab", "soft"), d.get("tab_color") or d["primary"]
            for j in range(3):                     # 왼쪽 메뉴: 첫 줄은 고른 칸 모양(디자인마다)
                y = 22 * k + j * 18 * k
                if tab == "wise":
                    cv.create_rectangle(14 * k, y - 3 * k, 48 * k, y + 11 * k, outline=d["border"],
                                        fill=tc[1] if j == 0 else d["soft"])
                    cv.create_rectangle(20 * k, y + 2 * k, 42 * k, y + 6 * k, outline="",
                                        fill="#ffffff" if j == 0 else d["primary_d"])
                elif j == 0 and tab == "glass":
                    ui_kit.round_rect(cv, 14 * k, y - 3 * k, 48 * k, y + 11 * k, 5 * k, fill="#ffffff",
                                      outline=d["border"])
                    cv.create_rectangle(20 * k, y + 2 * k, 42 * k, y + 6 * k, outline="", fill=d["primary"])
                elif j == 0 and tab == "fill":
                    cv.create_rectangle(14 * k, y - 3 * k, 48 * k, y + 11 * k, outline="",
                                        fill=tc[1] if isinstance(tc, (tuple, list)) else tc)
                    cv.create_rectangle(20 * k, y + 2 * k, 42 * k, y + 6 * k, outline="", fill="#ffffff")
                elif j == 0 and tab == "bar":
                    cv.create_rectangle(13 * k, y - 2 * k, 15 * k, y + 10 * k, outline="", fill=d["primary"])
                    cv.create_rectangle(19 * k, y, 46 * k, y + 8 * k, outline="", fill=d["text"])
                else:
                    cv.create_rectangle(16 * k, y, 46 * k, y + 8 * k, outline="",
                                        fill=d["soft"] if j == 0 else d["line"])
            h0, h1 = d["hero"]
            thumb = self._photo_preview(int(W - 70 * k), int(36 * k)) if is_photo else None
            if thumb:
                self._photo_thumb = thumb              # 붙잡아 두지 않으면 그림이 사라진다
                cv.create_image(60 * k, 10 * k, anchor="nw", image=thumb)
            else:
                cv.create_rectangle(60 * k, 10 * k, (60 + 80) * k, 46 * k, fill=h0, outline="")
                cv.create_rectangle((60 + 80) * k, 10 * k, W - 10 * k, 46 * k, fill=h1, outline="")
            cv.create_text(68 * k, 28 * k, anchor="w", text="공문 작성", fill="#ffffff",
                           font=(font, 10, "bold"))
            cv.create_rectangle(60 * k, 54 * k, W - 10 * k, H - 38 * k, fill="#ffffff", outline=d["border"])
            cv.create_text(68 * k, 66 * k, anchor="w", text="가나다 공문", fill=d["text"], font=(font, 9))
            cv.create_text(68 * k, 82 * k, anchor="w", text="설명 글자", fill=d["sub"], font=(font, 8))
            ui_kit.round_rect(cv, W - 64 * k, 72 * k, W - 16 * k, 94 * k, 8 * k, fill=d["primary"], outline="")
            cv.create_text(W - 40 * k, 83 * k, text="확인", fill="#ffffff", font=(font, 8, "bold"))
            cv.create_text(14 * k, H - 19 * k, anchor="w", text=("✔ " if picked else "") + name,
                           fill=d["primary_d"] if picked else d["text"], font=(font, 11, "bold"))
            cv.create_text(W - 12 * k, H - 19 * k, anchor="e", text=font, fill=d["sub"], font=(font, 8))
        n = self.design_name.get()
        self.design_sample.config(text=f"{self.SAMPLE}   ·   {n} / {self._design_font(n)}",
                                  font=(self._design_font(n), 12), fg=self._design_data(n)["text"])
        if self.photo_path and not self.photo_btn.winfo_ismapped():   # 사진을 고른 뒤에는 바꾸기 단추
            self.photo_btn.pack(side="left", padx=(16, 0))

    def _keep_photo(self) -> str:
        """고른 사진을 설정 폴더에 줄여 복사해 둔다(원본을 옮기거나 지워도 디자인이 유지되게)."""
        from PIL import Image
        dst = os.path.join(paths.user_dir(), "design_photo.jpg")
        with Image.open(self.photo_path) as im:
            im = im.convert("RGB")
            im.thumbnail((2400, 2400))
            im.save(dst, "JPEG", quality=90)
        return dst

    def _export_data(self):
        import data_backup
        self._save_settings()                  # 지금 화면의 설정까지 담는다
        dst = filedialog.asksaveasfilename(
            parent=self.root, title="데이터 저장하기", defaultextension=".zip",
            initialdir=os.path.join(os.path.expanduser("~"), "Desktop"), initialfile=data_backup.default_name(),
            filetypes=[("zip 파일", "*.zip")])
        if not dst:
            return
        try:
            n = data_backup.export_zip(dst)
        except Exception as e:
            messagebox.showerror("데이터 저장하기", f"저장하지 못했습니다.\n{e}", parent=self.root)
            return
        self.log(f"💾 내 데이터를 저장했습니다: {dst} (파일 {n}개)")
        messagebox.showinfo("데이터 저장하기", f"파일 {n}개를 저장했습니다.\n{dst}\n\n"
                            "다른 PC나 새 KODAS의 [환경 설정 → 데이터 가져오기]에서 이 파일을 고르면 됩니다.",
                            parent=self.root)

    def _import_data(self):
        import data_backup
        src = filedialog.askopenfilename(parent=self.root, title="데이터 가져오기 — 저장한 zip 고르기",
                                         initialdir=os.path.join(os.path.expanduser("~"), "Desktop"),
                                         filetypes=[("zip 파일", "*.zip"), ("모든 파일", "*.*")])
        if not src:
            return
        try:
            info = data_backup.check_zip(src)
        except data_backup.DataError as e:
            messagebox.showerror("데이터 가져오기", str(e), parent=self.root)
            return
        made = str(info.get("made", "")).replace("T", " ")
        if not messagebox.askyesno("데이터 가져오기",
                                   f"{os.path.basename(src)}\n(저장한 때 {made or '알 수 없음'}, 파일 {len(info['names'])}개)\n\n"
                                   "지금 KODAS의 설정·서식·기록을 이 파일 내용으로 바꾸고 다시 시작할까요?\n"
                                   "지금 데이터는 '백업' 폴더에 먼저 남겨 둡니다.\n작성 중인 공문은 저장되지 않습니다.",
                                   parent=self.root):
            return
        try:
            n, backup = data_backup.import_zip(src)
        except Exception as e:
            messagebox.showerror("데이터 가져오기", f"가져오지 못했습니다.\n{e}", parent=self.root)
            return
        messagebox.showinfo("데이터 가져오기", f"파일 {n}개를 가져왔습니다. KODAS를 다시 시작합니다.\n"
                            f"(이전 데이터 백업: {backup})", parent=self.root)
        self.root.destroy()                    # 설정을 다시 저장하지 않고 닫는다(등록한 설정을 덮지 않게)
        self._relaunch()

    def _reset_data(self):
        """[환경 설정 → 데이터 초기화]: 안내 → 홈넷 비밀번호 확인 → KODAS 데이터를 모두 지우고 처음 상태로 다시 시작.
        단지기본정보·환경 설정·계정·서식(고친 서식)·자격검증 기록·나의공문·업무일정·품질평가 대장·백업까지 지운다."""
        import data_backup
        title = "데이터 초기화"
        if not getattr(sys, "frozen", False):
            messagebox.showinfo(title, "소스로 실행할 때는 데이터 초기화를 하지 않습니다(exe에서만).", parent=self.root)
            return
        if not messagebox.askokcancel(
                title,
                "초기화하기 전에 지금 데이터를 KODAS.exe 옆 'KODAS 자동백업' 폴더에 zip으로 자동 백업합니다.\n"
                "(되살리기: 환경 설정 → 데이터 가져오기에서 그 zip 고르기)\n\n"
                "초기화하면 아래 내용이 모두 지워지고, KODAS가 처음 설치한 상태로 다시 시작합니다.\n"
                "  · 단지기본정보(관리소·단지·평형·계좌·업체·결재정보)와 홈넷 계정\n"
                "  · 환경 설정(디자인)·고친 서식·나의 업로드 공문\n"
                "  · 자격검증 기록·나의 공문·업무 일정표·품질평가 대장·작성 이력·백업\n\n"
                "[확인]을 누르면 홈넷 비밀번호를 확인합니다.",
                icon="warning", parent=self.root):
            return
        saved = self.homnet_pw.get()
        if saved:
            pw = simpledialog.askstring(title, "본인 확인을 위해 홈넷 비밀번호를 넣어 주세요.", show="●",
                                        parent=self.root)
            if pw is None:
                return
            if pw != saved:
                messagebox.showerror(title, "홈넷 비밀번호가 맞지 않습니다. 초기화하지 않았습니다.", parent=self.root)
                return
        elif not messagebox.askyesno(title, "저장된 홈넷 비밀번호가 없어 비밀번호 확인을 할 수 없습니다.\n"
                                            "그래도 모든 데이터를 지우고 초기화할까요?", icon="warning",
                                     parent=self.root):
            return
        if not messagebox.askyesno(title, "마지막 확인입니다.\nKODAS의 모든 데이터를 지우고 처음 상태로 다시 시작할까요?",
                                   icon="warning", default="no", parent=self.root):
            return
        try:                                   # 지우기 전에 자동 백업(초기화해도 남는 'KODAS 자동백업' 폴더)
            backup = data_backup.reset_backup()
            self.log(f"데이터 초기화 전 자동 백업: {backup}")
        except Exception as ex:
            if not messagebox.askyesno(title, f"자동 백업을 만들지 못했습니다:\n{ex}\n\n백업 없이 초기화할까요?",
                                       icon="warning", default="no", parent=self.root):
                return
        folder = paths.user_dir()
        try:                                   # 열린 홈넷 브라우저가 기록 폴더 파일을 잡고 있으면 먼저 닫는다
            if self.driver is not None:
                self.driver.quit()
        except Exception:
            pass
        self.driver = None
        self.root.destroy()                    # 설정을 저장하지 않고 닫는다(보조 창이 닫히며 저장해도 아래에서 지운다)
        left = data_backup.wipe(folder)
        if left:                               # 잠깐 잡혀 있던 파일은 한 번 더
            import time
            time.sleep(1.5)
            left = data_backup.wipe(folder)
        if left:
            try:
                import tkinter.messagebox as mb
                r = tk.Tk()
                r.withdraw()
                mb.showwarning(title, "일부 파일을 지우지 못했습니다(다른 프로그램이 쓰는 중):\n" + "\n".join(left[:10]),
                               parent=r)
                r.destroy()
            except Exception:
                pass
        self._relaunch()

    def _relaunch(self):
        """KODAS를 새로 켠다(창은 먼저 닫아 둔다)."""
        import subprocess
        if getattr(sys, "frozen", False):
            env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
            for k in ("_MEIPASS2", "_PYI_APPLICATION_HOME_DIR", "_PYI_ARCHIVE_FILE", "_PYI_PARENT_PROCESS_LEVEL",
                      "_PYI_SPLASH_IPC"):
                env.pop(k, None)
            subprocess.Popen([sys.executable, "--restart"], cwd=paths.program_dir(), env=env)
        else:
            subprocess.Popen([sys.executable, os.path.abspath(__file__), "--restart"], cwd=paths.program_dir())

    def _save_design(self):
        name, f = self.design_name.get(), self.design_font.get()
        design = {"name": name, "font": "" if f == self.FONT_DEFAULT else f}
        same = design == {"name": ui_kit.DESIGN, "font": (self.cfg.get("design") or {}).get("font", "")}
        if same and not (name == ui_kit.PHOTO_DESIGN and self.photo_new):
            messagebox.showinfo("환경 설정", "지금 쓰는 디자인과 같습니다.", parent=self.root)
            return
        if not messagebox.askyesno("디자인 바꾸기", f"'{name}' 디자인({self._design_font(name)})으로 바꾸고\n"
                                   "프로그램을 다시 시작할까요?", parent=self.root):
            return
        if name == ui_kit.PHOTO_DESIGN:
            try:
                photo = self._keep_photo() if self.photo_new else self.photo_path
            except Exception as e:
                messagebox.showerror("디자인 바꾸기", f"사진을 저장하지 못했습니다.\n{e}", parent=self.root)
                return
            design.update(photo=photo, colors=self.photo_colors)
        self.cfg["design"] = design
        self._on_close()                       # 설정을 저장하고 창을 닫는다(디자인도 함께 저장)
        try:
            settings_store.set_value("design", design)
        except Exception:
            pass
        # 새 exe는 자기 임시 폴더(_MEI)를 따로 풀어야 한다(_relaunch가 물려받은 환경을 지운다)
        self._relaunch()

    # ================= 유용한 기능: 스캔파일 관리하기 (PDF 암호 · 이미지 용량 줄이기) =================
    SCAN_PW_DEFAULT = "981101"
    SCAN_TITLE = "스캔파일 관리하기"

    def _scan_lock_cfg(self) -> tuple[dict, str]:
        """(설정, 풀어 낸 암호). 암호는 PC별 키로 암호화해 둔다(다른 PC에선 다시 입력)."""
        sc = dict(self.cfg.get("scan_lock") or {})
        pw = ""
        if sc.get("pw"):
            try:
                from app_config import decrypt
                pw = decrypt(sc["pw"])
            except Exception:
                pw = ""
        return sc, pw

    @staticmethod
    def _scan_active(sc: dict, pw: str) -> bool:
        """폴더 지켜보기가 할 일이 있는지(PDF 암호 또는 이미지 줄이기)."""
        return bool(sc.get("folder")) and ((sc.get("on") and pw) or (sc.get("shrink_on") and App._cfg_shrink_kb(sc))
                                           or scan_resident.cfg_pdf_kb(sc))

    def _start_scan_lock(self):
        """스캔 폴더 지켜보기는 상주 모드(KODAS.exe --scan, 오른쪽 아래 아이콘)가 한다.
        설치돼 있는데 꺼져 있으면 켠다. 설정을 바꾸면 상주 모드가 설정 파일을 다시 읽는다."""
        self.scan_watcher = None
        try:
            sc, pw = self._scan_lock_cfg()
            if not self.cfg.get("scan_resident_moved"):      # 예전(KODAS 안에서 지켜보던) 설정이 켜져 있으면 한 번 옮긴다
                self.cfg["scan_resident_moved"] = True
                settings_store.set_value("scan_resident_moved", True)
                if self._scan_active(sc, pw) and not scan_resident.installed():
                    scan_resident.install()
                    self.log("스캔파일 관리를 상주 모드로 옮겼습니다(오른쪽 아래 아이콘, PC 켤 때 자동 실행).")
                    return
            if scan_resident.installed():
                scan_resident.start()
        except Exception as ex:
            self.log(f"⚠️ 스캔파일 관리를 켜지 못했습니다 — {type(ex).__name__} {ex}")

    def _check_scan_flag(self):
        """아이콘 [설정 열기]를 누르면 표시 파일이 생긴다 → 스캔파일 관리하기 창을 연다."""
        flag = os.path.join(paths.data_dir(), scan_resident.OPEN_FLAG)
        if os.path.isfile(flag):
            try:
                os.remove(flag)
            except OSError:
                pass
            self.root.deiconify()
            self.root.lift()
            self._lock_dialog()
        self.root.after(1000, self._check_scan_flag)

    def _scan_win(self):
        win = getattr(self, "_lock_win", None)
        return win if win is not None and win.winfo_exists() else self.root

    def _lock_dialog(self):
        """유용한 기능 [스캔파일 관리하기]: 스캔 폴더 자동 처리 설정."""
        win = getattr(self, "_lock_win", None)
        if win is not None and win.winfo_exists():
            win.deiconify()
            win.lift()
            return
        new_install = False
        if not scan_resident.installed():            # 처음 누르면 바로 설치(PC 켤 때 자동 실행 + 지금 켜기)
            try:
                scan_resident.install()
                new_install = True
                self.log("스캔파일 관리를 설치했습니다(PC를 켤 때마다 자동 실행, 오른쪽 아래 아이콘).")
            except Exception as ex:
                messagebox.showerror(self.SCAN_TITLE, f"설치하지 못했습니다.\n{ex}", parent=self.root)
                return
        win = self._lock_win = tk.Toplevel(self.root)
        win.title(self.SCAN_TITLE)
        if new_install:
            win.after(600, lambda: messagebox.showinfo(
                self.SCAN_TITLE, "스캔파일 관리를 설치했습니다.\n\n"
                                 "이제 PC를 켤 때마다 자동으로 실행되고, KODAS를 닫아도 계속 동작합니다.\n"
                                 "화면 오른쪽 아래 아이콘을 오른쪽 클릭하면 설정 열기·기록 보기·제거·종료 메뉴가 있습니다.\n\n"
                                 "스캔 폴더·비밀번호·최대 용량을 확인하고 [저장하고 적용]을 눌러 주세요.", parent=win))
        win.transient(self.root)
        win.resizable(False, False)
        win.configure(background=ui_kit.PAGE)
        f = ttk.Frame(win, padding=(20, 16))
        f.pack(fill="both", expand=True)
        self._build_scan_lock_settings(f)
        win.update_idletasks()
        x = self.root.winfo_rootx() + max(0, (self.root.winfo_width() - win.winfo_reqwidth()) // 2)
        win.geometry(f"+{x}+{self.root.winfo_rooty() + 60}")

    @staticmethod
    def _cfg_shrink_kb(sc: dict) -> int:
        """설정의 최대 용량(KB). 예전 설정(MB)도 KB로 바꿔 읽는다."""
        try:
            if sc.get("shrink_kb"):
                return max(0, int(float(sc["shrink_kb"])))
            if sc.get("shrink_mb"):
                return max(0, int(float(sc["shrink_mb"]) * 1024))
        except (TypeError, ValueError):
            pass
        return 0

    def _shrink_kb(self) -> int:
        try:
            v = int(float(self.scan_shrink_kb.get().strip().replace(",", "")))
        except ValueError:
            return 0
        return v if v > 0 else 0

    def _build_scan_lock_settings(self, tab):
        sc, pw = self._scan_lock_cfg()
        ttk.Label(tab, text="스캔 폴더 자동 처리", font=(ui_kit.FONT, 13, "bold")).pack(anchor="w")
        ttk.Label(tab, foreground=SUB, text="스캔 폴더에 새로 들어온 파일을 자동으로 처리해 같은 이름으로 저장합니다(원본을 바꿈).\n"
                                             "· PDF: 최대 용량보다 크면 먼저 용량을 줄이고, 열기 비밀번호를 겁니다(이미 암호가 걸린 PDF는 그대로).\n"
                                             "· 이미지(JPG·PNG·TIFF·BMP): 최대 용량보다 크면 화질·크기를 낮춰 그 용량 이하로 줄입니다.\n"
                                             "PC를 켜면 자동으로 실행돼(오른쪽 아래 아이콘) KODAS를 닫아도 지켜보고, 꺼져 있을 때 스캔한 파일은 다음에 처리합니다. "
                                             "기능을 켜기 전부터 있던 파일은 건드리지 않습니다."
                  ).pack(anchor="w", pady=(2, 8))
        self.scan_on = tk.BooleanVar(value=bool(sc.get("on")))
        self.scan_folder = tk.StringVar(value=sc.get("folder", ""))
        self.scan_pw = tk.StringVar(value=pw or ("" if sc else self.SCAN_PW_DEFAULT))
        self.scan_shrink_on = tk.BooleanVar(value=bool(sc.get("shrink_on")))
        self.scan_shrink_kb = tk.StringVar(value=str(self._cfg_shrink_kb(sc) or 1000))
        self.scan_pdf_on = tk.BooleanVar(value=bool(sc.get("pdf_shrink_on")))
        self.scan_pdf_kb = tk.StringVar(value=str(sc.get("pdf_shrink_kb") or 1000))
        g = ttk.Frame(tab)
        g.pack(anchor="w")
        ttk.Label(g, text="스캔 폴더", font=FONT_B).grid(row=0, column=0, sticky="e", padx=(0, 8), pady=3)
        ttk.Entry(g, textvariable=self.scan_folder, width=52).grid(row=0, column=1, columnspan=2, sticky="w", pady=3)

        def pick():
            d = filedialog.askdirectory(title="스캔 파일이 저장되는 폴더 고르기", parent=self._scan_win(),
                                        initialdir=self.scan_folder.get() or os.path.expanduser("~"))
            if d:
                self.scan_folder.set(os.path.normpath(d))
        ttk.Button(g, text="폴더 고르기", command=pick).grid(row=0, column=3, sticky="w", padx=8)
        ttk.Checkbutton(g, text="PDF에 자동으로 비밀번호 걸기", variable=self.scan_on).grid(
            row=1, column=0, columnspan=4, sticky="w", pady=(8, 2))
        ttk.Label(g, text="비밀번호", font=FONT_B).grid(row=2, column=0, sticky="e", padx=(0, 8), pady=3)
        pw_entry = ttk.Entry(g, textvariable=self.scan_pw, width=24, show="●")
        pw_entry.grid(row=2, column=1, sticky="w", pady=3)
        show = tk.BooleanVar(value=False)
        ttk.Checkbutton(g, text="비밀번호 보기", variable=show,
                        command=lambda: pw_entry.config(show="" if show.get() else "●")).grid(
            row=2, column=2, sticky="w", padx=8)
        ttk.Checkbutton(g, text="스캔 PDF 용량 자동으로 줄이기", variable=self.scan_pdf_on).grid(
            row=3, column=0, columnspan=4, sticky="w", pady=(8, 2))
        ttk.Label(g, text="최대 용량", font=FONT_B).grid(row=4, column=0, sticky="e", padx=(0, 8), pady=3)
        pz = ttk.Frame(g)
        pz.grid(row=4, column=1, columnspan=3, sticky="w", pady=3)
        ttk.Spinbox(pz, textvariable=self.scan_pdf_kb, from_=100, to=50000, increment=100, width=8).pack(side="left")
        ttk.Label(pz, text="KB   (이보다 큰 PDF는 쪽 이미지의 화질·해상도를 낮춰 줄입니다. 글자를 읽을 수 있는 만큼만)",
                  foreground=SUB).pack(side="left", padx=6)
        ttk.Checkbutton(g, text="스캔 이미지(JPG·PNG·TIFF·BMP) 용량 자동으로 줄이기", variable=self.scan_shrink_on).grid(
            row=5, column=0, columnspan=4, sticky="w", pady=(8, 2))
        ttk.Label(g, text="최대 용량", font=FONT_B).grid(row=6, column=0, sticky="e", padx=(0, 8), pady=3)
        sz = ttk.Frame(g)
        sz.grid(row=6, column=1, columnspan=3, sticky="w", pady=3)
        ttk.Spinbox(sz, textvariable=self.scan_shrink_kb, from_=50, to=50000, increment=100, width=8).pack(side="left")
        ttk.Label(sz, text="KB   (이보다 큰 이미지를 이 용량 이하로 줄입니다. 예: 500, 1000 — 1000KB ≈ 1MB)", foreground=SUB).pack(
            side="left", padx=6)
        b = ttk.Frame(tab)
        b.pack(anchor="w", pady=(10, 0))
        ttk.Button(b, text="저장하고 적용", style="Accent.TButton", command=self._save_scan_lock).pack(side="left")
        self.scan_state = ttk.Label(b, foreground=SUB)
        self.scan_state.pack(side="left", padx=10)
        ttk.Button(b, text="제거", command=self._uninstall_scan).pack(side="left", padx=(20, 0))
        self._show_scan_state()
        tab.after(3000, self._show_scan_state)       # 막 켠 상주 모드가 뜨는 데 몇 초 걸린다

    def _uninstall_scan(self):
        win = self._scan_win()
        if not messagebox.askyesno(self.SCAN_TITLE, "스캔파일 관리를 제거할까요?\n"
                                                    "(PC를 켤 때 자동으로 실행되지 않고, 오른쪽 아래 아이콘도 꺼집니다.\n"
                                                    " 설정과 처리한 파일은 그대로 — 다시 누르면 다시 설치됩니다)", parent=win):
            return
        scan_resident.uninstall()
        self.log("스캔파일 관리를 제거했습니다.")
        if win is not self.root:
            win.destroy()

    def _show_scan_state(self):
        lab = getattr(self, "scan_state", None)
        if lab is None or not lab.winfo_exists():
            return
        sc, pw = self._scan_lock_cfg()
        if scan_resident.running() and self._scan_active(sc, pw):
            what = [w for w, on in (("PDF 암호", sc.get("on")),
                                    (f"PDF {scan_resident.cfg_pdf_kb(sc):,}KB 이하", scan_resident.cfg_pdf_kb(sc)),
                                    (f"이미지 {self._cfg_shrink_kb(sc):,}KB 이하", sc.get("shrink_on"))) if on]
            lab.config(text=f"● 설치됨 · 지켜보는 중({', '.join(what)})", foreground="#1a7f37")
        elif scan_resident.running():
            lab.config(text="● 설치됨 · 켤 항목을 고르고 저장해 주세요", foreground="#b45309")
        else:
            lab.config(text="꺼짐", foreground=SUB)

    def _save_scan_lock(self):
        from app_config import encrypt
        win = self._scan_win()
        on, folder, pw = self.scan_on.get(), self.scan_folder.get().strip(), self.scan_pw.get().strip()
        shrink_on, kb = self.scan_shrink_on.get(), self._shrink_kb()
        pdf_on = self.scan_pdf_on.get()
        try:
            pdf_kb = max(0, int(float(self.scan_pdf_kb.get().strip().replace(",", ""))))
        except ValueError:
            pdf_kb = 0
        if pdf_on and not pdf_kb:
            messagebox.showwarning(self.SCAN_TITLE, "PDF 최대 용량(KB)을 숫자로 넣어 주세요. 예: 1000", parent=win)
            return
        if (on or shrink_on or pdf_on) and not (folder and os.path.isdir(folder)):
            messagebox.showwarning(self.SCAN_TITLE, "있는 스캔 폴더를 골라 주세요.", parent=win)
            return
        if on and not pw:
            messagebox.showwarning(self.SCAN_TITLE, "비밀번호를 넣어 주세요.", parent=win)
            return
        if shrink_on and not kb:
            messagebox.showwarning(self.SCAN_TITLE, "최대 용량(KB)을 숫자로 넣어 주세요. 예: 500 또는 1000", parent=win)
            return
        old, old_pw = self._scan_lock_cfg()
        new = {"on": on, "folder": folder, "pw": encrypt(pw) if pw else "", "shrink_on": shrink_on,
               "shrink_kb": kb or self._cfg_shrink_kb(old) or 1000, "since": old.get("since", 0),
               "pdf_shrink_on": pdf_on, "pdf_shrink_kb": pdf_kb or old.get("pdf_shrink_kb") or 1000}
        if self._scan_active(new, pw) and (not self._scan_active(old, old_pw)
                                           or os.path.normcase(old.get("folder", "")) != os.path.normcase(folder)
                                           or (on and not old.get("on")) or (shrink_on and not old.get("shrink_on"))
                                           or (pdf_on and not old.get("pdf_shrink_on"))):
            new["since"] = time.time()        # 새로 켠 것은 지금부터 들어오는 파일만(예전 파일은 그대로)
        self.cfg["scan_lock"] = new
        try:
            settings_store.set_value("scan_lock", new)
        except Exception as ex:
            self.log(f"⚠️ 설정 저장 실패: {ex}")
        self._start_scan_lock()
        self._show_scan_state()
        self._scan_win().after(3000, self._show_scan_state)
        if self._scan_active(new, pw):
            what = [w for w, o in (("PDF에 비밀번호", on), (f"{pdf_kb:,}KB보다 큰 PDF는 용량 줄이기", pdf_on),
                                   (f"{kb:,}KB보다 큰 이미지는 용량 줄이기", shrink_on)) if o]
            messagebox.showinfo(self.SCAN_TITLE, f"이제부터 '{folder}'에 들어오는 파일:\n· " + "\n· ".join(what), parent=win)
        else:
            self.log("스캔파일 관리(자동 처리)를 껐습니다.")
            messagebox.showinfo(self.SCAN_TITLE, "스캔 폴더 자동 처리를 껐습니다.", parent=win)

    def _on_close(self):
        if self.root.state() == "normal":       # 다음에 같은 크기·위치의 창으로 연다
            self.cfg["window"] = self.root.geometry()
        self._save_settings()
        if getattr(self, "scan_watcher", None):
            self.scan_watcher.stop()
        pii_guard.purge()                      # 홈넷에 올리려고 잠깐 만든 명단 등(윈도 임시 폴더)
        self.root.destroy()


def selftest() -> int:
    """서식 전체를 채워 HTML로 만들어 본다(브라우저·사내망 없이 점검)."""
    folder = paths.template_dir()
    items, errors = dtpl.load_all(folder)
    out = paths.sub_dir("output", "selftest")
    today = dt.date.today()
    dtpl.set_complex(complex_info.resolve(settings_store.load().get("complex_info", {})))
    values = {"이름": "홍길동", "주소": "101동 1001호", "관리소": "가나관리소",
              "단지명": "가나1단지", "담당자": "김담당", "전화번호": "031-000-0000"}
    for t in items:
        dates = {k: default_date(k, today) for k, _ in t.date_fields()}
        v = dtpl.masked_values(t, values)
        title = dtpl.fill(t.title, v, dates, t.extras)
        receiver = dtpl.INTERNAL if t.internal else dtpl.fill_receiver(t.receiver, v)
        body = dtpl.fill(t.body, v, dates, t.extras)
        with open(os.path.join(out, t.file_name + ".html"), "w", encoding="utf-8") as f:
            f.write(dtpl.preview_html(title, receiver, dtpl.to_html(body, emph=not t.internal)))
    lines = [f"서식 {len(items)}개 변환, 오류 {len(errors)}개 → {out}"] + [f"  {e}" for e in errors]
    ok = not errors
    # 브라우저 자동화 점검: 홈넷 로그인 화면이 열리는지(로그인은 하지 않음)
    try:
        import session
        alive, reason = session.tunnel_alive()
        lines.append(f"사내망 연결: {'됨' if alive else '안 됨 ' + reason}")
        d = homnet.build_driver(headless=True, detach=False)
        try:
            from selenium.webdriver.common.by import By
            from selenium.webdriver.support import expected_conditions as EC
            from selenium.webdriver.support.ui import WebDriverWait
            d.set_page_load_timeout(20)
            d.get(homnet.LOGIN_URL)
            WebDriverWait(d, 15).until(EC.presence_of_element_located((By.XPATH, homnet.XPATH_ID_INPUT)))
            lines.append(f"브라우저({homnet.browser_name()}) 홈넷 로그인 화면: 정상")
        finally:
            d.quit()
    except Exception as ex:
        ok = False
        lines.append(f"브라우저 점검 실패: {type(ex).__name__} {str(ex).splitlines()[0] if str(ex) else ''}")
    report = "\n".join(lines)
    with open(os.path.join(paths.sub_dir("logs"), "selftest.txt"), "w", encoding="utf-8") as f:
        f.write(report + "\n")
    try:
        print(report)
    except Exception:      # 창 모드 exe는 콘솔이 없다
        pass
    return 0 if ok else 1


def main():
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    if "--scan" in sys.argv:                 # 스캔파일 관리 상주 모드(오른쪽 아래 아이콘만, 본 창 없음)
        try:
            import pyi_splash
            pyi_splash.close()
        except Exception:
            pass
        scan_resident.run()
        return
    import single_instance               # KODAS는 하나만: 이미 열려 있으면 그 창을 앞으로 올리고 끝낸다
    if not single_instance.acquire(wait=15 if "--restart" in sys.argv else 0):
        single_instance.show_existing()
        try:
            import pyi_splash            # exe 시작 화면이 떠 있으면 닫는다
            pyi_splash.close()
        except Exception:
            pass
        sys.exit(0)
    try:   # 고해상도 화면에서 글자가 흐리지 않게
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    root = tk.Tk()
    App(root)
    root.after(200, lambda: bring_to_front(root))
    root.mainloop()


def bring_to_front(root: tk.Tk) -> None:
    """시작 화면을 닫고 창을 맨 앞으로 띄운다.

    exe는 풀리는 데 몇 초 걸려, 그사이 다른 창을 누르면 KODAS 창이 뒤에 숨어
    '안 열리는' 것처럼 보였다. 잠깐 맨 위로 올렸다가 내려 앞에 보이게 한다.
    """
    try:
        import pyi_splash          # exe 시작 화면(build.py --splash). 소스 실행에는 없다.
        pyi_splash.close()
    except Exception:
        pass
    try:
        if root.state() == "iconic":
            root.deiconify()
        root.lift()
        root.attributes("-topmost", True)
        root.focus_force()
        root.after(400, lambda: root.attributes("-topmost", False))
    except tk.TclError:
        pass


if __name__ == "__main__":
    main()
