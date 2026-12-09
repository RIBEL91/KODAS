"""새 디자인 공통 부품: 색·글꼴, PIL로 그리는 둥근 카드·그림자·그라데이션·아이콘, 클릭 영역 캔버스.

화면 바탕(카드·그림자·그림)은 PIL로 한 장의 그림으로 그려 캔버스에 깔고,
글자는 캔버스 글자로 위에 올린다(글자가 또렷하게 보이도록).
"""
import csv
import glob
import os
import tkinter as tk
from tkinter import ttk
from functools import lru_cache

FONT = "맑은 고딕"

# ---------------- 색 ----------------
PAGE = "#f4f7fd"          # 화면 바탕(아주 옅은 파랑)
SIDEBAR = "#fafbff"
CARD = "#ffffff"
BORDER = "#e5eaf4"
LINE = "#e8ecf4"
PRIMARY = "#3d6df2"
PRIMARY_D = "#2b57d4"
PRIMARY_SOFT = "#dfe8fd"
HOVER_SOFT = "#eef2fc"
TEXT = "#1c2433"
SUB = "#687489"
MUTED = "#a3adbd"
DANGER = "#d14343"
HERO = ("#5c93fb", "#6a5df0")        # 큰 배너 그라데이션(파랑 → 보라)
TINTS = {                             # (옅은 바탕, 진한 색)
    "blue": ("#e7eefe", "#3d6df2"),
    "violet": ("#efeafe", "#7c5cf0"),
    "teal": ("#e0f5f1", "#139f8a"),
    "pink": ("#f5e8fd", "#a04ee8"),
    "amber": ("#fff2da", "#e89a00"),
    "green": ("#e3f5e8", "#1f9d55"),
    "red": ("#fde8e8", "#e04848"),
}

# ---------------- 디자인(환경 설정에서 고름) ----------------
# 프로그램이 시작할 때 저장된 디자인을 이 모듈의 색·글꼴에 입힌다(다른 화면은 여기 값을 가져다 쓴다).
# 바꾼 디자인은 다시 시작하면 적용된다.
DESIGNS = {
    # 기본 유리: 맑은 유리처럼 — 차가운 하늘빛 바탕, 반투명 흰 칸, 하늘·연보라 배너(2026-12-08)
    "기본 유리": dict(font="맑은 고딕", page="#edf3fb", sidebar="#f6f9fe", border="#d6e2f2", line="#e1e9f4",
                  primary="#3a7ff2", primary_d="#2560c8", soft="#e0ebfc", hover="#eef4fd",
                  text="#1b2433", sub="#64728a", hero=("#3e9fe6", "#6a6de4"),
                  tab="glass", glass=("#fbfdff", "#e6effb")),     # 왼쪽 메뉴 바탕도 위→아래 유리빛
    # 업무 하늘: WISE 느낌 — 짙은 로열 파랑 + 옅은 하늘 칸, 메뉴는 테두리 있는 하늘색 단추(2026-12-08)
    "업무 하늘": dict(font="돋움", page="#f3f7fc", sidebar="#e9f0f9", border="#9db6d8", line="#c3d4ea",
                  primary="#2c5bb1", primary_d="#1c3f88", soft="#d3e2f6", hover="#e5eefa",
                  text="#1a2538", sub="#566883", hero=("#4a7fd0", "#1f4594"),
                  tab="wise", tab_color=("#4f86d6", "#2353a6")),
    # 초록 숲: 흰 바탕 + 선명한 초록(포털 느낌, 2026-12-08)
    "초록 숲": dict(font="맑은 고딕", page="#f5f6f7", sidebar="#ffffff", border="#e2e5e8", line="#e9ebee",
                 primary="#03b452", primary_d="#028a3f", soft="#dcf6e7", hover="#effaf4",
                 text="#111111", sub="#6f7378", hero=("#03c75a", "#00a495"),
                 tab="bar"),                              # 고른 메뉴: 바탕 없이 굵은 글자 + 왼쪽 초록 막대
    # 따뜻한 주황: 가을(단풍·은행·갈색) 느낌(2026-12-08)
    "따뜻한 주황": dict(font="한컴 고딕", page="#faf4ec", sidebar="#fffaf3", border="#e9d8c4", line="#efe2d2",
                   primary="#c2561a", primary_d="#963f10", soft="#f6dfc8", hover="#fbeddf",
                   text="#3a2618", sub="#80664f", hero=("#e2a43a", "#a83d1c")),
    "차분한 회색": dict(font="굴림", page="#f2f3f5", sidebar="#fafafa", border="#dfe2e6", line="#e4e6e9",
                   primary="#4b5563", primary_d="#323a46", soft="#e1e4e8", hover="#eceef1",
                   text="#1f2328", sub="#6b7280", hero=("#6b7a8f", "#3a4352")),
}
DEFAULT_DESIGN = "기본 유리"   # 예전 이름 "기본 파랑"은 없는 이름 → 기본 유리로 켜짐
DESIGN_KEYS = ("font", "page", "sidebar", "border", "line", "primary", "primary_d", "soft", "hover",
               "text", "sub", "hero")      # 꼭 있어야 하는 색(tab·tab_color는 골라서)
PHOTO_DESIGN = "내 사진"          # 사진을 고르면 그 사진에서 색을 뽑고, 첫 화면 배너에 사진을 깐다
FONT_CHOICES = ("맑은 고딕", "나눔고딕", "한컴 고딕", "함초롬돋움", "한컴산뜻돋움", "굴림", "돋움", "바탕")
DESIGN = DEFAULT_DESIGN
HERO_PHOTO = ""                   # 배너에 깔 사진 파일(내 사진 디자인일 때만)
TAB = "soft"                      # 왼쪽 메뉴에서 고른 칸 모양: soft(옅은 바탕) · fill(진한 단추) · bar(왼쪽 막대) · wise(모든 칸이 테두리 단추) · glass(반투명 유리 칸)
GLASS = None                      # glass일 때 왼쪽 메뉴 바탕 그라데이션(위, 아래)
TAB_COLOR = None                  # fill일 때 색(한 색 또는 (위, 아래) 그라데이션), 없으면 PRIMARY


def _hsv_hex(h: float, s: float, v: float) -> str:
    import colorsys
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, max(0.0, min(1.0, s)), max(0.0, min(1.0, v)))
    return "#%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255))


def palette_from_photo(path: str) -> dict:
    """사진에서 대표 색을 뽑아 디자인 색 묶음(DESIGNS 한 칸과 같은 모양)을 만든다.

    사진을 작게 줄여 8색으로 묶고, 많이 쓰였으면서 선명한 색을 강조색으로 고른다.
    글자가 잘 읽히도록 밝기·채도는 알맞은 범위로 맞춘다. 흑백에 가까운 사진이면 회색 계열.
    """
    import colorsys
    from PIL import Image
    with Image.open(path) as im:
        small = im.convert("RGB").resize((96, 96))
    q = small.quantize(colors=8, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()[:24]
    counts = sorted(q.getcolors(), reverse=True)           # [(개수, 번호)]
    total = sum(c for c, _ in counts) or 1
    cands = []
    for cnt, idx in counts:
        r, g, b = pal[idx * 3: idx * 3 + 3]
        h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        cands.append((cnt / total, h, s, v))
    score = lambda c: c[0] ** 0.6 * (c[2] + 0.15)          # noqa: E731  많이 쓰이고 선명할수록
    vivid = [c for c in cands if c[2] > 0.22 and c[3] > 0.18]
    if vivid:
        main = max(vivid, key=score)
        others = [c for c in vivid if c is not main and abs(((c[1] - main[1]) + 0.5) % 1 - 0.5) > 0.04]
        second = max(others, key=score) if others else None
        h, s = main[1], max(0.55, min(0.85, main[2]))
        h2 = second[1] if second else h + 0.08
        s2 = max(0.40, min(0.85, second[2])) if second else s
        gray = False
    else:                                                  # 흑백·무채색 사진
        h, s, h2, s2, gray = 0.6, 0.12, 0.6, 0.15, True
    return dict(
        font="맑은 고딕",
        page=_hsv_hex(h, 0.02 if gray else 0.04, 0.975),
        sidebar=_hsv_hex(h, 0.02, 0.99),
        border=_hsv_hex(h, 0.05 if gray else 0.10, 0.91),
        line=_hsv_hex(h, 0.04 if gray else 0.08, 0.93),
        primary=_hsv_hex(h, s, 0.42 if gray else 0.62),
        primary_d=_hsv_hex(h, min(1, s + 0.05), 0.30 if gray else 0.48),
        soft=_hsv_hex(h, 0.15, 0.97),
        hover=_hsv_hex(h, 0.07, 0.98),
        text=_hsv_hex(h, 0.1 if gray else 0.25, 0.18),
        sub=_hsv_hex(h, 0.08 if gray else 0.15, 0.48),
        hero=(_hsv_hex(h, s * 0.9, 0.55 if gray else 0.80), _hsv_hex(h2, s2, 0.35 if gray else 0.62)),
    )


def apply_design(name: str = DEFAULT_DESIGN, font: str = "", colors: dict | None = None,
                 photo: str = "") -> None:
    """디자인(색 묶음)과 글씨체를 이 모듈의 값에 입힌다. font를 비우면 그 디자인의 글씨체.

    '내 사진' 디자인은 사진에서 뽑아 저장해 둔 colors와 배너에 깔 사진 파일 photo를 쓴다.
    """
    global DESIGN, FONT, PAGE, SIDEBAR, BORDER, LINE, PRIMARY, PRIMARY_D, PRIMARY_SOFT, HOVER_SOFT
    global TEXT, SUB, HERO, HERO_PHOTO, TAB, TAB_COLOR, GLASS
    HERO_PHOTO = ""
    d = None
    if name == PHOTO_DESIGN and isinstance(colors, dict) and all(k in colors for k in DESIGN_KEYS):
        d = colors
        HERO_PHOTO = photo if photo and os.path.isfile(photo) else ""
    if d is None:
        d = DESIGNS.get(name) or DESIGNS[DEFAULT_DESIGN]
        name = name if name in DESIGNS else DEFAULT_DESIGN
    DESIGN = name
    FONT = font or d["font"]
    PAGE, SIDEBAR, BORDER, LINE = d["page"], d["sidebar"], d["border"], d["line"]
    PRIMARY, PRIMARY_D, PRIMARY_SOFT, HOVER_SOFT = d["primary"], d["primary_d"], d["soft"], d["hover"]
    TEXT, SUB, HERO = d["text"], d["sub"], tuple(d["hero"])
    TAB, TAB_COLOR, GLASS = d.get("tab", "soft"), d.get("tab_color"), d.get("glass")
    TINTS["blue"] = (PRIMARY_SOFT, PRIMARY)      # 강조 아이콘도 디자인 색으로


@lru_cache(maxsize=2)
def _photo(path: str):
    """배너 사진을 한 번만 읽어 둔다(창 크기가 바뀔 때마다 다시 읽지 않게)."""
    try:
        from PIL import Image
        with Image.open(path) as im:
            im = im.convert("RGB")
            im.thumbnail((2400, 2400))
            return im
    except Exception:
        return None


def saved_design() -> dict:
    """설정 파일에 저장된 디자인 {'name': …, 'font': …}. 없으면 빈 dict."""
    try:
        import settings_store
        d = settings_store.load_raw().get("design") or {}
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


_saved = saved_design()
def _saved_photo() -> str:
    try:
        import paths
        return paths.data_file(_saved.get("photo", ""))
    except Exception:
        return _saved.get("photo", "")


apply_design(_saved.get("name", DEFAULT_DESIGN), _saved.get("font", ""), _saved.get("colors"), _saved_photo())

# ---------------- 아이콘(윈도 기본 글꼴 Segoe MDL2 Assets) ----------------
ICON = {
    "home": "\ue80f", "edit": "\ue70f", "layers": "\ue81e", "history": "\ue81c", "settings": "\ue713",
    "page": "\ue7c3", "key": "\ue8d7", "wrench": "\ue90f", "heart": "\ueb51", "calc": "\ue8ef",
    "building": "\ue731", "person": "\ue77b", "people": "\ue716", "help": "\ue897", "search": "\ue721",
    "add": "\ue710", "chevron": "\ue76c", "more": "\ue712", "star": "\ue735", "folder": "\uf12b",
    "report": "\ue9f9", "list": "\ue8bc", "info": "\ue946", "back": "\ue72b",
    "download": "\ue896", "upload": "\ue898", "mail": "\ue715",
}

FONT_DIR = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")


def fs(pt: float, k: float, least: float = 0) -> int:
    """배율 k에 맞춘 글자 크기(픽셀, 음수). 점으로 주면 윈도 배율이 한 번 더 곱해져 겹친다."""
    return -max(round(least * 96 / 72), round(pt * k * 96 / 72))


def rgb(c: str, a: int = 255) -> tuple:
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) + (a,)


def mix(c1: str, c2: str, t: float) -> str:
    a, b = rgb(c1), rgb(c2)
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(a[:3], b[:3]))


@lru_cache(maxsize=64)
def _font(name: str, size: int):
    from PIL import ImageFont
    try:
        return ImageFont.truetype(os.path.join(FONT_DIR, name), max(1, size))
    except OSError:
        return None


class Painter:
    """w×h 그림을 ss배 크기로 그린 뒤 줄여서(부드러운 가장자리) 돌려준다.
    그림자는 따로 흐리게 그려 모양 아래에 깐다."""

    def __init__(self, w: int, h: int, bg: str, ss: int = 2):
        from PIL import Image, ImageDraw
        self.Image = Image
        self.w, self.h, self.ss = max(1, int(w)), max(1, int(h)), ss
        self.bg = bg
        self.im = Image.new("RGBA", (self.w * ss, self.h * ss), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)
        self.sh_scale = 0.5                       # 그림자는 반 크기로 그려 흐린다(빠르게)
        self.sh = Image.new("RGBA", (max(1, int(self.w * self.sh_scale)), max(1, int(self.h * self.sh_scale))),
                            (0, 0, 0, 0))
        self.shd = ImageDraw.Draw(self.sh)

    def S(self, v: float) -> int:
        return round(v * self.ss)

    def _box(self, x0, y0, x1, y1):
        return [self.S(x0), self.S(y0), self.S(x1), self.S(y1)]

    # ---- 모양 ----
    def shadow(self, x0, y0, x1, y1, r, alpha=26, dy=6, color="#30509a"):
        s = self.sh_scale
        self.shd.rounded_rectangle([x0 * s, (y0 + dy) * s, x1 * s, (y1 + dy) * s], radius=r * s,
                                   fill=rgb(color, alpha))

    def card(self, x0, y0, x1, y1, r, fill=CARD, outline=BORDER, shadow=True):
        if shadow:
            self.shadow(x0 + 2, y0 + 2, x1 - 2, y1, r)
        self.rrect(x0, y0, x1, y1, r, fill, outline)

    def rrect(self, x0, y0, x1, y1, r, fill, outline=None, width=1, alpha=255):
        self.d.rounded_rectangle(self._box(x0, y0, x1, y1), radius=self.S(r), fill=rgb(fill, alpha),
                                 outline=rgb(outline) if outline else None,
                                 width=self.S(width) if outline else 0)

    def gradient_rrect(self, x0, y0, x1, y1, r, c1, c2, vertical: bool = False):
        """왼쪽 위 c1 → 오른쪽 아래 c2 대각선 그라데이션의 둥근 사각형(vertical=True면 위 → 아래)."""
        Image = self.Image
        from PIL import ImageChops
        bw, bh = max(1, self.S(x1 - x0)), max(1, self.S(y1 - y0))
        gy = Image.linear_gradient("L").resize((bw, bh))                 # 위 0 → 아래 255
        gx = Image.linear_gradient("L").rotate(90).resize((bw, bh))      # 반시계 90° → 왼 0 → 오른 255
        small = gy if vertical else ImageChops.add(gx, gy, scale=2.0)     # (가로 + 세로) / 2 = 대각선
        grad = Image.composite(Image.new("RGBA", (bw, bh), rgb(c2)), Image.new("RGBA", (bw, bh), rgb(c1)), small)
        mask = Image.new("L", (bw, bh), 0)
        from PIL import ImageDraw
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, bw - 1, bh - 1], radius=self.S(r), fill=255)
        self.im.paste(grad, (self.S(x0), self.S(y0)), mask)
        return mask

    def overlay_in(self, x0, y0, mask, draw_fn):
        """mask(둥근 배너 모양) 안쪽에만 보이게 장식을 그린다. draw_fn(ImageDraw, ss)."""
        from PIL import ImageDraw
        layer = self.Image.new("RGBA", mask.size, (0, 0, 0, 0))
        draw_fn(ImageDraw.Draw(layer), self.ss)
        clip = self.Image.new("RGBA", mask.size, (0, 0, 0, 0))
        clip.paste(layer, (0, 0), mask)
        self.im.alpha_composite(clip, (self.S(x0), self.S(y0)))

    def photo_in(self, x0, y0, mask, path, tint):
        """mask(둥근 배너) 안에 사진을 꽉 채워 깔고, 흰 글자가 읽히게 왼쪽을 tint 색으로 어둡게 덮는다."""
        from PIL import ImageOps
        src = _photo(path)
        if src is None:
            return False
        pic = ImageOps.fit(src, mask.size, method=self.Image.LANCZOS).convert("RGBA")
        bw, bh = mask.size
        fade = self.Image.linear_gradient("L").rotate(90).resize((bw, bh))      # 왼 0 → 오른 255
        fade = fade.point(lambda p: int(215 - p * 0.55))                          # 왼쪽 진하게, 오른쪽 옅게
        cover = self.Image.new("RGBA", (bw, bh), rgb(tint))
        cover.putalpha(fade)
        pic.alpha_composite(cover)
        self.im.paste(pic, (self.S(x0), self.S(y0)), mask)
        return True

    def circle(self, cx, cy, rad, fill, alpha=255):
        self.d.ellipse(self._box(cx - rad, cy - rad, cx + rad, cy + rad), fill=rgb(fill, alpha))

    def line(self, pts, fill, width=1, alpha=255):
        self.d.line([(self.S(x), self.S(y)) for x, y in pts], fill=rgb(fill, alpha), width=self.S(width),
                    joint="curve")

    def polygon(self, pts, fill, alpha=255):
        self.d.polygon([(self.S(x), self.S(y)) for x, y in pts], fill=rgb(fill, alpha))

    def sparkle(self, cx, cy, r, fill="#ffffff", alpha=255):
        """네 갈래 반짝이."""
        t = r * 0.22
        pts = [(cx, cy - r), (cx + t, cy - t), (cx + r, cy), (cx + t, cy + t),
               (cx, cy + r), (cx - t, cy + t), (cx - r, cy), (cx - t, cy - t)]
        self.polygon(pts, fill, alpha)

    def icon(self, name, cx, cy, size, color):
        f = _font("segmdl2.ttf", self.S(size))
        if f is None:
            return
        self.d.text((self.S(cx), self.S(cy)), ICON.get(name, name), font=f, fill=rgb(color), anchor="mm")

    def text(self, x, y, s, size, color, bold=False, anchor="la"):
        f = _font("malgunbd.ttf" if bold else "malgun.ttf", self.S(size))
        if f is not None:
            self.d.text((self.S(x), self.S(y)), s, font=f, fill=rgb(color), anchor=anchor)

    def emoji(self, ch, x, y, size, anchor="lm"):
        f = _font("seguiemj.ttf", self.S(size))
        if f is None:
            return
        try:
            self.d.text((self.S(x), self.S(y)), ch, font=f, embedded_color=True, anchor=anchor)
        except Exception:
            pass

    def tint_icon(self, name, cx, cy, rad, tint, square=False, size=None):
        """옅은 색 원(또는 둥근 네모) 위에 진한 색 아이콘."""
        soft, strong = TINTS[tint]
        if square:
            self.rrect(cx - rad, cy - rad, cx + rad, cy + rad, rad * 0.42, soft)
        else:
            self.circle(cx, cy, rad, soft)
        self.icon(name, cx, cy, size or rad * 0.95, strong)

    def paper(self, cx, cy, w, h, angle, title="공문"):
        """배너 오른쪽의 공문 종이 그림(살짝 기울임)."""
        from PIL import ImageDraw, ImageFilter
        S = self.S
        pw, ph = S(w), S(h)
        pad = S(24)
        sheet = self.Image.new("RGBA", (pw + pad * 2, ph + pad * 2), (0, 0, 0, 0))
        dd = ImageDraw.Draw(sheet)
        dd.rounded_rectangle([pad, pad, pad + pw, pad + ph], radius=S(10), fill=(255, 255, 255, 245))
        f = _font("malgunbd.ttf", S(h * 0.085))
        if f is not None:
            dd.text((pad + pw / 2, pad + ph * 0.15), title, font=f, fill=rgb("#5b6fae"), anchor="mm")
        for i, frac in enumerate((0.78, 0.62, 0.70, 0.5, 0.66, 0.42)):
            yy = pad + ph * (0.3 + i * 0.105)
            dd.rounded_rectangle([pad + pw * 0.14, yy, pad + pw * (0.14 + frac * 0.72), yy + S(h * 0.028)],
                                 radius=S(3), fill=rgb("#c9d6f7"))
        sheet = sheet.rotate(angle, resample=self.Image.BICUBIC, expand=True)
        sh = sheet.split()[3].point(lambda a: a * 0.35).filter(ImageFilter.GaussianBlur(S(9)))
        shadow = self.Image.new("RGBA", sheet.size, rgb("#2a3d9a", 0))
        shadow.putalpha(sh)
        x, y = S(cx) - sheet.width // 2, S(cy) - sheet.height // 2
        self.im.alpha_composite(shadow, (max(0, x + S(6)), max(0, y + S(10))))
        self.im.alpha_composite(sheet, (max(0, x), max(0, y)))

    def wave(self, x0, y1, x1, h, color, alpha=60):
        """통계 카드 오른쪽 아래의 작은 오름세 선과 옅은 면."""
        n = 7
        ys = (0.55, 0.75, 0.5, 0.62, 0.3, 0.42, 0.05)
        pts = [(x0 + (x1 - x0) * i / (n - 1), y1 - h * (1 - ys[i])) for i in range(n)]
        self.polygon(pts + [(x1, y1), (x0, y1)], color, alpha // 2)
        self.line(pts, color, 1.6, min(255, alpha * 3))

    # ---- 마무리 ----
    def finish(self):
        """바탕 + 흐린 그림자 + 모양을 합쳐 1배 크기 PhotoImage로."""
        from PIL import ImageFilter, ImageTk
        Image = self.Image
        base = Image.new("RGBA", self.im.size, rgb(self.bg))
        sh = self.sh.filter(ImageFilter.GaussianBlur(7)).resize(self.im.size, Image.BILINEAR)
        base.alpha_composite(sh)
        base.alpha_composite(self.im)
        out = base.resize((self.w, self.h), Image.LANCZOS)
        return ImageTk.PhotoImage(out)


class HitCanvas(tk.Canvas):
    """그림 위의 '누를 수 있는 영역'을 직접 관리하는 캔버스(그림 바탕 위에서는 빈 사각형이 클릭을 받지 않는다)."""

    def __init__(self, parent, **kw):
        super().__init__(parent, highlightthickness=0, bd=0, **kw)
        self._hits: list = []            # (x0, y0, x1, y1, 누를 때, 올렸을 때(bool))
        self._hover = None
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", lambda _e: self._set_hover(None))
        self.bind("<Button-1>", self._click)

    def clear_hits(self):
        self._set_hover(None)
        self._hits = []

    def add_hit(self, box, command, on_hover=None):
        self._hits.append((*box, command, on_hover))

    def _find(self, x, y):
        for h in reversed(self._hits):
            if h[0] <= x <= h[2] and h[1] <= y <= h[3]:
                return h
        return None

    def _set_hover(self, h):
        if h is self._hover:
            return
        if self._hover is not None and self._hover[5]:
            try:
                self._hover[5](False)
            except tk.TclError:
                pass
        self._hover = h
        if h is not None and h[5]:
            h[5](True)
        self.config(cursor="hand2" if h is not None else "")

    def _motion(self, e):
        self._set_hover(self._find(self.canvasx(e.x), self.canvasy(e.y)))

    def _click(self, e):
        h = self._find(self.canvasx(e.x), self.canvasy(e.y))
        if h is not None and h[4]:
            h[4]()


def keep_colors(widget, **opts):
    """sv_ttk 테마는 스타일이 바뀔 때마다(<<ThemeChanged>>) tk_setPalette로 tk 입력칸 색을 회색으로 되돌린다.
    그때마다 우리 색을 다시 입힌다."""
    widget.configure(**opts)

    def again(_e=None):
        try:
            widget.after_idle(lambda: widget.winfo_exists() and widget.configure(**opts))
        except tk.TclError:
            pass
    widget.bind("<<ThemeChanged>>", again, add="+")
    return widget


def segmented(parent, var: tk.StringVar, values, command=None, font_size: int = 10) -> tk.Frame:
    """[영구임대 | 국민임대]처럼 붙은 단추 중 하나를 고르는 칸. 고른 것은 진한 디자인 색 + 흰 글자."""
    box = tk.Frame(parent, bg=BORDER, padx=1, pady=1)
    labels = {}

    def paint(*_):
        for v, lb in labels.items():
            on = var.get() == v
            lb.config(bg=PRIMARY if on else "#ffffff", fg="#ffffff" if on else TEXT,
                      font=(FONT, font_size, "bold" if on else "normal"))

    def pick(v):
        if var.get() != v:
            var.set(v)
            if command:
                command()
        paint()
    for i, v in enumerate(values):
        lb = tk.Label(box, text=v, padx=14, pady=4, cursor="hand2")
        lb.pack(side="left", padx=(1 if i else 0, 0))
        lb.bind("<Button-1>", lambda _e, v=v: pick(v))
        labels[v] = lb
    var.trace_add("write", paint)
    paint()
    return box


def round_rect(cv: tk.Canvas, x0, y0, x1, y1, r, **kw):
    """캔버스 둥근 사각형(부드러운 다각형)."""
    r = max(0, min(r, (x1 - x0) / 2, (y1 - y0) / 2))
    pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1,
           x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
    return cv.create_polygon(pts, smooth=True, splinesteps=24, **kw)


def ellipsize(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: max(1, limit - 1)] + "…"


HISTORY_DAYS = 31        # 작성 이력은 최근 한 달치만 보여 준다(2026-11-20 요청). 파일은 지우지 않는다.


def read_history(logs_dir: str, days: int | None = HISTORY_DAYS) -> list[dict]:
    """logs\\작성이력_년월.csv에서 최근 days일 것을 최근 것부터(days=None이면 전부)."""
    import datetime as _dt
    since = (_dt.datetime.now() - _dt.timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S") if days else ""
    rows = []
    for path in glob.glob(os.path.join(logs_dir, "작성이력_*.csv")):
        try:
            with open(path, encoding="utf-8-sig", newline="") as f:
                rows += [r for r in csv.DictReader(f) if r.get("시각") and r["시각"] >= since]
        except (OSError, csv.Error, UnicodeDecodeError):
            continue
    rows.sort(key=lambda r: r.get("시각", ""), reverse=True)
    return rows


def is_done(row: dict) -> bool:
    return not (row.get("상태") or "").startswith("실패")


class FixedDateEntry(ttk.Combobox):
    """글씨가 움직이지 않는 날짜 칸(2026-11-20 요청). 직접 타자하지 않고 칸 어디든 누르면 달력이 열려 고른다.
    tkcalendar의 DateEntry는 칸 하나 만들 때마다 달력·말풍선·테마를 미리 만들어 0.5초쯤 걸리고 화면을 여러 번
    다시 그렸다(2안·3안 고를 때 깜빡임·버퍼링) → 칸은 가벼운 읽기 전용 콤보로 두고 달력은 처음 누를 때 만든다.
    DateEntry와 같이 get()·get_date()·set_date()·insert()·delete()·drop_down()·<<DateEntrySelected>>를 쓴다."""

    def __init__(self, master, date_pattern: str = "y. m. d.", cal: dict | None = None, **kw):
        cal = dict(cal or {})
        if "font" in kw:
            cal.setdefault("font", kw["font"])
        elif "font" in cal:
            kw["font"] = cal["font"]
        super().__init__(master, state="readonly", values=(), cursor="hand2", **kw)
        self._pattern = date_pattern
        self._cal_opts = cal
        self._top = self._calendar = None
        self.user_cleared = False          # 사용자가 [날짜 지우기]·Delete로 비웠는지(자동 채우기가 되살리지 않게)
        import datetime as _dt
        self._date = _dt.date.today()
        self._put(self._fmt(self._date))
        self.bind("<ButtonPress-1>", lambda _e: (self.drop_down(), "break")[1])
        for seq in ("<Down>", "<Alt-Down>", "<Return>", "<space>"):
            self.bind(seq, lambda _e: (self.drop_down(), "break")[1])
        for seq in ("<B1-Motion>", "<Double-Button-1>", "<Triple-Button-1>", "<MouseWheel>", "<Key>"):
            self.bind(seq, lambda _e: "break")
        for seq in ("<Delete>", "<BackSpace>"):      # 날짜 지우기(칸을 비운다)
            self.bind(seq, lambda _e: (self.clear(), "break")[1])

    # ---- 글자 ↔ 날짜 ----
    def _fmt(self, d) -> str:
        if self._pattern.startswith("yyyy"):
            return f"{d.year:04d}-{d.month:02d}-{d.day:02d}"
        return f"{d.year}. {d.month}. {d.day}."

    def _parse(self, text: str):
        import datetime as _dt
        import re as _re
        n = _re.findall(r"\d+", text or "")
        if len(n) < 3:
            return None
        y, m, d = (int(x) for x in n[:3])
        if y < 100:
            y += 2000
        try:
            return _dt.date(y, m, d)
        except ValueError:
            return None

    def _put(self, text: str) -> None:
        ttk.Combobox.configure(self, state="normal")
        ttk.Combobox.delete(self, 0, "end")
        ttk.Combobox.insert(self, 0, text)
        ttk.Combobox.configure(self, state="readonly")
        self.selection_clear()
        self.xview_moveto(0)              # 글씨는 늘 칸 왼쪽 처음 자리에

    # ---- DateEntry와 같은 쓰임 ----
    def get_date(self):
        """칸의 날짜. 지워서 비어 있으면 ValueError(부르는 쪽은 '날짜 없음'으로 다룬다)."""
        text = self.get().strip()
        if not text:
            raise ValueError("날짜를 지웠습니다")
        d = self._parse(text)
        if d is not None:
            self._date = d
        return self._date

    def clear(self) -> None:
        """날짜를 지운다(칸을 비우고 <<DateEntrySelected>>로 알린다)."""
        self._close()
        self.user_cleared = True
        if self.get():
            self._put("")
            self.event_generate("<<DateEntrySelected>>")

    def set_date(self, d) -> None:
        self._date = d
        self._put(self._fmt(d))

    def insert(self, index, string) -> None:
        cur = self.get()
        i = len(cur) if index == "end" else int(index)
        self._put(cur[:i] + str(string) + cur[i:])

    def delete(self, first, last=None) -> None:
        cur = self.get()
        a = len(cur) if first == "end" else int(first)
        b = a + 1 if last is None else (len(cur) if last == "end" else int(last))
        self._put(cur[:a] + cur[b:])

    def drop_down(self) -> None:
        if "disabled" in self.state():
            return
        if self._top is not None and self._top.winfo_ismapped():
            self._close()
            return
        if self._top is None:              # 달력은 처음 열 때 한 번만 만든다
            from tkcalendar import Calendar
            self._top = tk.Toplevel(self)
            self._top.withdraw()
            self._top.overrideredirect(True)
            self._calendar = Calendar(self._top, selectmode="day", **self._cal_opts)
            self._calendar.pack()
            self._calendar.bind("<<CalendarSelected>>", self._picked)
            bar = ttk.Frame(self._top)
            bar.pack(fill="x")
            ttk.Button(bar, text="날짜 지우기", command=self.clear).pack(side="left", padx=4, pady=4)
            ttk.Button(bar, text="닫기", command=self._close).pack(side="right", padx=4, pady=4)
            self._top.bind("<Escape>", lambda _e: self._close())
            self._top.bind("<ButtonPress-1>", self._outside, add="+")
        try:
            d = self.get_date()
        except ValueError:                 # 지운 칸: 마지막 날짜(처음엔 오늘)에서 연다
            d = self._date
        self._calendar.selection_set(d)
        self._top.geometry(f"+{self.winfo_rootx()}+{self.winfo_rooty() + self.winfo_height()}")
        self._top.attributes("-topmost", True)
        self._top.deiconify()
        self._top.lift()
        self._calendar.focus_set()
        try:
            self._top.grab_set()           # 바깥을 누르면 닫히게
        except tk.TclError:
            pass

    def _outside(self, e) -> None:
        t = self._top
        x, y = e.x_root, e.y_root
        if not (t.winfo_rootx() <= x < t.winfo_rootx() + t.winfo_width()
                and t.winfo_rooty() <= y < t.winfo_rooty() + t.winfo_height()):
            self._close()

    def _close(self) -> None:
        if self._top is not None and self._top.winfo_ismapped():
            try:
                self._top.grab_release()
            except tk.TclError:
                pass
            self._top.withdraw()
            try:
                self.focus_set()           # 닫으면 다시 날짜 칸으로(바로 Delete로 지울 수 있게)
            except tk.TclError:
                pass

    def _picked(self, _e=None) -> None:
        d = self._calendar.selection_get()
        self._close()
        if d is not None:
            self.user_cleared = False
            self.set_date(d)
            self.event_generate("<<DateEntrySelected>>")


_DATE_STYLED = False


def fixed_date_entry(parent, pattern: str, cal: dict, **kw):
    """글씨가 움직이지 않는 가벼운 날짜 칸(FixedDateEntry). 스타일은 처음 한 번만 정한다
    (스타일을 바꾸면 창 전체를 다시 그려 깜빡인다)."""
    global _DATE_STYLED
    if not _DATE_STYLED:
        ttk.Style().configure("Date.TCombobox")
        ttk.Style().map("Date.TCombobox", fieldbackground=[("readonly", "white")], foreground=[("readonly", TEXT)],
                        selectbackground=[("readonly", "white")], selectforeground=[("readonly", TEXT)])
        _DATE_STYLED = True
    return FixedDateEntry(parent, date_pattern=pattern, cal=cal, style="Date.TCombobox", **kw)


def open_path(p: str, parent=None) -> bool:
    """파일·폴더를 기본 프로그램으로 연다. os.startfile이 막히면 탐색기로 한 번 더 열고,
    그래도 안 되면 조용히 넘어가지 않고 이유를 알려 준다(버튼이 '안 눌리는' 것처럼 보이지 않게)."""
    import subprocess
    from tkinter import messagebox
    try:
        os.startfile(p)
        return True
    except OSError as e:
        first = e
    try:
        subprocess.Popen(["explorer.exe", os.path.normpath(p)])
        return True
    except OSError:
        pass
    messagebox.showerror("품질평가서 작성", f"열지 못했습니다.\n\n{p}\n\n{first}", parent=parent)
    return False


# ---- 한/영 실수 고치기: 한글 모드로 친 비밀번호를 친 자판(두벌식)의 영문으로 되돌린다 ----
_KEY = dict(zip("ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎㅏㅐㅑㅒㅓㅔㅕㅖㅗㅛㅜㅠㅡㅣ",
                ["r", "R", "s", "e", "E", "f", "a", "q", "Q", "t", "T", "d", "w", "W", "c", "z", "x", "v", "g",
                 "k", "o", "i", "O", "j", "p", "u", "P", "h", "y", "n", "b", "m", "l"]))
_KEY.update({"ㅘ": "hk", "ㅙ": "ho", "ㅚ": "hl", "ㅝ": "nj", "ㅞ": "np", "ㅟ": "nl", "ㅢ": "ml",
             "ㄳ": "rt", "ㄵ": "sw", "ㄶ": "sg", "ㄺ": "fr", "ㄻ": "fa", "ㄼ": "fq", "ㄽ": "ft",
             "ㄾ": "fx", "ㄿ": "fv", "ㅀ": "fg", "ㅄ": "qt"})
_CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
_JUNG = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
_JONG = ["", *"ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ"]


def ko2en(text: str) -> str:
    """'가1!' → 'rk1!': 한글 글자(완성형·낱자)를 두벌식 자판의 영문 키로 바꾼다. 나머지 글자는 그대로."""
    out = []
    for ch in text or "":
        code = ord(ch) - 0xAC00
        if 0 <= code < 11172:
            out.append(_KEY[_CHO[code // 588]] + _KEY[_JUNG[code % 588 // 28]]
                       + (_KEY[_JONG[code % 28]] if code % 28 else ""))
        else:
            out.append(_KEY.get(ch, ch))
    return "".join(out)


class PeekEntry(ttk.Entry):
    """비밀번호 칸: 평소에는 ●로 가리고, 글자를 칠 때 방금 친 한 글자만 잠깐 보여 준다(휴대폰처럼).
    get()·insert()·delete()는 실제 글자로 동작한다(화면 글자 수 = 실제 글자 수).
    한글 모드로 친 글자는 영문 키로 바꿔 넣는다(ko2en — 홈넷 비밀번호 한/영 실수, 2026-12-02)."""
    MASK = "●"
    PEEK_MS = 900
    PASS_KEYS = {"Left", "Right", "Home", "End", "Tab", "ISO_Left_Tab", "Return", "KP_Enter", "Escape",
                 "Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R", "Up", "Down"}

    def __init__(self, master=None, **kw):
        kw.pop("show", None)
        super().__init__(master, **kw)
        self._real = ""
        self._job = None
        self.bind("<KeyPress>", self._key)
        self.bind("<<Paste>>", lambda _e: self._paste())
        for seq in ("<<Cut>>", "<<Copy>>", "<<Clear>>"):          # 비밀번호는 복사·잘라내기 안 함
            self.bind(seq, lambda _e: "break")

    # ---- 실제 값 ----
    def get(self):
        return ko2en(self._real)

    def _idx(self, index):
        if index == "end":
            return len(self._real)
        if isinstance(index, int):
            return max(0, min(index, len(self._real)))
        return super().index(index)

    def insert(self, index, string):
        i = self._idx(index)
        string = ko2en(str(string))
        self._real = self._real[:i] + string + self._real[i:]
        self._render(cursor=i + len(string))

    def delete(self, first, last=None):
        a = self._idx(first)
        b = a + 1 if last is None else self._idx(last)
        self._real = self._real[:a] + self._real[b:]
        self._render(cursor=a)

    # ---- 화면 ----
    def _render(self, peek=None, cursor=None):
        if self._job:
            self.after_cancel(self._job)
            self._job = None
        text = self.MASK * len(self._real)
        if peek is not None and 0 <= peek < len(self._real):
            text = text[:peek] + self._real[peek] + text[peek + 1:]
            self._job = self.after(self.PEEK_MS, self._render)
        cur = super().index("insert") if cursor is None else cursor
        super().delete(0, "end")
        super().insert(0, text)
        super().icursor(min(cur, len(text)))

    def _sel(self):
        try:
            return super().index("sel.first"), super().index("sel.last")
        except tk.TclError:
            return None

    def _key(self, e):
        if e.keysym in self.PASS_KEYS:
            return None
        if e.state & 0x4:                                  # Ctrl: 붙여넣기만, 나머지(전체 선택 등)는 그대로
            if e.keysym.lower() == "v":
                return self._paste()
            if e.keysym.lower() in ("x", "c"):
                return "break"                             # 비밀번호는 복사·잘라내기 안 함
            return None
        sel = self._sel()
        i = super().index("insert")
        if e.keysym in ("BackSpace", "Delete"):
            if sel:
                self.delete(*sel)
            elif e.keysym == "BackSpace" and i > 0:
                self.delete(i - 1)
            elif e.keysym == "Delete" and i < len(self._real):
                self.delete(i)
                super().icursor(i)
            return "break"
        if e.char and e.char.isprintable():
            if sel:
                self._real = self._real[:sel[0]] + self._real[sel[1]:]
                i = sel[0]
            ch = ko2en(e.char)                             # 한글 모드면 친 자판의 영문으로
            self._real = self._real[:i] + ch + self._real[i:]
            self._render(peek=i + len(ch) - 1, cursor=i + len(ch))
            return "break"
        return None

    def _paste(self):
        try:
            s = self.clipboard_get()
        except tk.TclError:
            return "break"
        s = s.replace("\r", "").replace("\n", "")
        sel = self._sel()
        if sel:
            self.delete(*sel)
        self.insert(super().index("insert"), s)
        return "break"


class BusyWindow(tk.Toplevel):
    """공문 작성처럼 오래 걸리는 일 동안 KODAS 창 가운데 띄우는 '작업 중' 카드.
    set(글자)로 지금 하는 일을 바꾸고, close()로 닫는다. 화면 조작을 막지는 않는다(브라우저 안내 창 등)."""

    W, H = 420, 196

    def __init__(self, master, title: str = "공문 작성 중", sub: str = ""):
        super().__init__(master)
        self.withdraw()
        self.overrideredirect(True)
        self.transient(master)
        self.configure(background=BORDER)
        card = tk.Frame(self, background=CARD)
        card.pack(fill="both", expand=True, padx=1, pady=1)
        top = tk.Frame(card, background=CARD)
        top.pack(fill="x", padx=24, pady=(22, 6))
        self.spin = tk.Canvas(top, width=34, height=34, background=CARD, highlightthickness=0)
        self.spin.pack(side="left")
        self.spin.create_oval(4, 4, 30, 30, outline=PRIMARY_SOFT, width=4)
        self.arc = self.spin.create_arc(4, 4, 30, 30, start=90, extent=100, style="arc", outline=PRIMARY, width=4)
        box = tk.Frame(top, background=CARD)
        box.pack(side="left", padx=(14, 0))
        tk.Label(box, text=title + "…", background=CARD, foreground=TEXT, font=(FONT, 14, "bold")).pack(anchor="w")
        tk.Label(box, text=sub or "잠시만 기다려 주세요. 끝나면 이 창은 저절로 닫힙니다.", background=CARD,
                 foreground=SUB, font=(FONT, 9)).pack(anchor="w")
        bar = ttk.Progressbar(card, mode="indeterminate")
        bar.pack(fill="x", padx=24, pady=(10, 8))
        bar.start(12)
        self.msg = tk.Label(card, text="준비 중…", background=CARD, foreground=SUB, font=(FONT, 9),
                            anchor="w", justify="left", wraplength=self.W - 48)
        self.msg.pack(fill="x", padx=24)
        self.t0 = __import__("time").time()
        self.clock = tk.Label(card, text="", background=CARD, foreground=MUTED, font=(FONT, 8), anchor="e")
        self.clock.pack(fill="x", padx=24, pady=(4, 12))
        self._angle = 90
        self._job = None
        self.place_center()
        self.deiconify()
        self.lift()
        self._tick()

    def place_center(self):
        m = self.master
        m.update_idletasks()
        x = m.winfo_rootx() + max(0, (m.winfo_width() - self.W) // 2)
        y = m.winfo_rooty() + max(0, (m.winfo_height() - self.H) // 2)
        self.geometry(f"{self.W}x{self.H}+{x}+{y}")

    def _tick(self):
        try:
            self._angle = (self._angle - 12) % 360
            self.spin.itemconfigure(self.arc, start=self._angle)
            sec = int(__import__("time").time() - self.t0)
            self.clock.config(text=f"{sec // 60}분 {sec % 60:02d}초째" if sec >= 60 else f"{sec}초째")
            self._job = self.after(40, self._tick)
        except tk.TclError:
            pass

    def set(self, text: str):
        try:
            self.msg.config(text=ellipsize(str(text).strip(), 120))
        except tk.TclError:
            pass

    def close(self):
        if self._job:
            try:
                self.after_cancel(self._job)
            except tk.TclError:
                pass
        try:
            self.destroy()
        except tk.TclError:
            pass


class Suggest:
    """입력칸 아래에 뜨는 찾기 목록(사용자 요청 2026-12-02: 단지명을 고르거나 일부 글자로 찾기).

    find(text) → 항목 목록, show(item) → 목록에 보일 글자, on_pick(item) → 골랐을 때.
    글자를 치면 맞는 것만 보이고 ↓↑로 옮겨 Enter, 또는 마우스로 누른다. Esc·다른 곳 누르면 닫힌다.
    입력칸이 포커스를 계속 가지므로(목록 창은 포커스를 받지 않음) 한글 입력이 끊기지 않는다.
    """

    def __init__(self, entry, find, show, on_pick, rows: int = 10, width: int = 0):
        self.entry, self.find, self.show_text, self.on_pick = entry, find, show, on_pick
        self.rows, self.width = rows, width
        self.pop = self.lb = None
        self.items: list = []
        entry.bind("<KeyRelease>", self._key, add="+")
        entry.bind("<Down>", lambda _e: self._move(1), add="+")
        entry.bind("<Up>", lambda _e: self._move(-1), add="+")
        entry.bind("<Return>", self._enter, add="+")
        entry.bind("<Escape>", self._escape, add="+")
        entry.bind("<FocusOut>", lambda _e: entry.after(200, self._maybe_hide), add="+")
        entry.bind("<Destroy>", lambda _e: self.hide(), add="+")
        entry.bind("<MouseWheel>", lambda e: self._wheel(e) if self.is_open() else None, add="+")

    def _key(self, e):
        if e.keysym in ("Down", "Up", "Return", "Escape", "Tab", "Shift_L", "Shift_R", "Control_L",
                        "Control_R", "Alt_L", "Alt_R"):
            return
        self.open()

    def open(self, everything: bool = False):
        text = "" if everything else self.entry.get().strip()
        self.items = self.find(text)
        if not self.items:
            self.hide()
            return
        if self.pop is None or not self.pop.winfo_exists():
            top = self.entry.winfo_toplevel()
            self.pop = tk.Toplevel(top)
            self.pop.overrideredirect(True)
            self.pop.attributes("-topmost", True)
            fr = tk.Frame(self.pop, background=PRIMARY, padx=1, pady=1)
            fr.pack(fill="both", expand=True)
            self.lb = tk.Listbox(fr, activestyle="none", borderwidth=0, highlightthickness=0, takefocus=0,
                                 font=("맑은 고딕", 10), selectbackground=PRIMARY_SOFT, selectforeground=TEXT,
                                 background="white", foreground=TEXT, exportselection=False)
            sb = ttk.Scrollbar(fr, orient="vertical", command=self.lb.yview)
            self.lb.configure(yscrollcommand=sb.set)
            sb.pack(side="right", fill="y")
            self.lb.pack(side="left", fill="both", expand=True)
            for w in (self.pop, fr, self.lb, sb):        # 휠은 목록만 굴리고 뒤 화면으로 넘기지 않는다
                w.bind("<MouseWheel>", self._wheel)
            self.lb.bind("<ButtonRelease-1>", self._click)
            self.lb.bind("<Motion>", lambda e: (self.lb.selection_clear(0, "end"),
                                                self.lb.selection_set(self.lb.nearest(e.y))))
        self.lb.delete(0, "end")
        for it in self.items:
            self.lb.insert("end", " " + self.show_text(it))
        self.lb.configure(height=min(self.rows, len(self.items)))
        self.lb.selection_set(0)
        self.lb.see(0)
        x, y = self.entry.winfo_rootx(), self.entry.winfo_rooty() + self.entry.winfo_height()
        w = max(self.entry.winfo_width(), self.width)
        self.pop.update_idletasks()
        self.pop.geometry(f"{w}x{self.pop.winfo_reqheight()}+{x}+{y}")
        self.pop.lift()

    def _wheel(self, e):
        if self.lb is not None:
            self.lb.yview_scroll(-3 if e.delta > 0 else 3, "units")
        return "break"

    def is_open(self) -> bool:
        return self.pop is not None and self.pop.winfo_exists()

    def _escape(self, _e):
        """목록이 떠 있으면 목록만 닫는다(화면의 Esc까지 가지 않게)."""
        if self.is_open():
            self.hide()
            return "break"
        return None

    def hide(self):
        if self.is_open():
            self.pop.destroy()
        self.pop = self.lb = None

    def _maybe_hide(self):
        try:
            f = self.entry.focus_get()
        except (KeyError, tk.TclError):
            f = None
        if f is not self.entry:
            self.hide()

    def _move(self, step):
        if not self.is_open():
            self.open(everything=not self.entry.get().strip())
            return "break"
        cur = self.lb.curselection()
        i = max(0, min(len(self.items) - 1, (cur[0] if cur else -1) + step))
        self.lb.selection_clear(0, "end")
        self.lb.selection_set(i)
        self.lb.see(i)
        return "break"

    def _enter(self, _e):
        if not self.is_open():
            return None
        cur = self.lb.curselection()
        if cur:
            self._pick(cur[0])
        return "break"

    def _click(self, e):
        if self.lb is not None and self.items:
            self._pick(self.lb.nearest(e.y))

    def _pick(self, i):
        item = self.items[i]
        self.hide()
        self.entry.focus_set()
        self.on_pick(item)
