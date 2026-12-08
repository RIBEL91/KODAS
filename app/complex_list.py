"""지사 조직도 엑셀 → 단지 목록(단지명·관리소 전화·임대유형·세대수).

조직도의 단지 칸은 이렇게 생겼다(사용자 요청 2026-12-02, 광주전남지사 조직도 26.11.01.):
    광주아름마을1          ← 단지명
    6 (정) | 6 (현)        ← 정원·현원(숫자)
    062)962-6776           ← 관리소 전화
    fax.962-6226
    (국민) | 632           ← (유형) 세대수 — (영구)·(상가)처럼 여러 줄일 수 있음
직원 이름은 읽지 않는다(단지 정보만). 결과는 KODAS 데이터\단지목록.json에 두고,
없으면 함께 넣어 둔 assets\단지목록.json을 쓴다.
"""
import json
import os
import re

RE_PHONE = re.compile(r"^\s*(0\d{1,2})\s*[)\-]\s*(\d{3,4})\s*-\s*(\d{4})\s*$")
RE_LOCAL = re.compile(r"^\s*(\d{3,4})\s*-\s*(\d{4})\s*$")        # 지역번호 없는 번호(경기·제주 시트 등)
AREA = {"경기": "031", "강원": "033", "충북": "043", "충남": "041", "전북": "063", "제주": "064",
        "광주": "062", "전남": "061", "대구": "053", "경북": "054", "부산": "051", "경남": "055",
        "서울": "02", "인천": "032", "대전": "042", "울산": "052"}
RE_TYPE = re.compile(r"^\s*\(\s*([^()]+?)\s*\)\s*$")
# 조직도의 줄임말 → 기본정보 임대유형
TYPE_NAMES = {"영구": "영구임대", "국민": "국민임대", "행복": "행복주택", "공임": "공공임대", "공공": "공공임대",
              "매입": "매입임대", "전세": "전세임대", "장기": "장기전세", "공": "공공임대"}
NOT_HOMES = ("상가", "복지", "어린이집", "분양")
FILE = "단지목록.json"


def _num(v):
    if isinstance(v, bool) or v in (None, ""):
        return None
    try:
        f = float(str(v).replace(",", "").strip())
    except ValueError:
        return None
    return int(f) if f == int(f) else None


def area_code(region: str) -> str:
    for k, v in AREA.items():
        if region.startswith(k):
            return v
    return ""


def phone(v, area: str = "") -> str:
    """'062)962-6776' → '062-962-6776'. 지역번호가 없으면 area를 붙인다(area가 없으면 번호 아님)."""
    m = RE_PHONE.match(str(v or ""))
    if m:
        return "-".join(m.groups())
    m = RE_LOCAL.match(str(v or ""))
    return "-".join((area,) + m.groups()) if m and area else ""


def type_name(short: str) -> str:
    s = re.sub(r"\d+", "", short).strip()
    for k, v in TYPE_NAMES.items():
        if s.startswith(k):
            return v
    return s


def _cell(grid, r, c):
    if 0 <= r < len(grid) and 0 <= c < len(grid[r]):
        return grid[r][c]
    return None


def parse(grid, region: str = "") -> list[dict]:
    """grid: 시트 값(줄 목록). 돌려주는 값: [{단지명, 전화번호, 임대유형, 세대수, 유형별, 지사}]"""
    out = []
    area = area_code(region)
    for r, row in enumerate(grid):
        for c, v in enumerate(row):
            if not isinstance(v, str) or not v.strip() or RE_TYPE.match(v) or phone(v, area):
                continue
            if _num(_cell(grid, r + 1, c)) is None or not phone(_cell(grid, r + 2, c), area):
                continue
            name = re.sub(r"\s+", "", v)
            kinds = []
            for rr in range(r + 3, min(r + 12, len(grid))):
                t = _cell(grid, rr, c)
                m = RE_TYPE.match(str(t or ""))
                n = _num(_cell(grid, rr, c + 1))
                if m and n is not None and m.group(1) != "계":
                    kinds.append((m.group(1), n))
                elif t not in (None, "") and not str(t).lower().startswith(("fax", "(f")):
                    if rr > r + 3:
                        break
            homes = [(k, n) for k, n in kinds if not any(x in k for x in NOT_HOMES)]
            main = max(homes, key=lambda x: x[1])[0] if homes else ""
            out.append({"단지명": name, "전화번호": phone(_cell(grid, r + 2, c), area),
                        "임대유형": type_name(main) if main else "",
                        "세대수": sum(n for _k, n in homes) if homes else None,
                        "유형별": [f"{k} {n}" for k, n in kinds], "지사": region})
    return out


def parse_workbook_values(sheets) -> list[dict]:
    """sheets: [(시트 이름, grid)] → 모든 시트의 단지(같은 이름은 처음 것)."""
    seen, out = set(), []
    for name, grid in sheets:
        region = re.sub(r"\(.*?\)", "", name).strip()
        for d in parse(grid, region):
            if d["단지명"] not in seen:
                seen.add(d["단지명"])
                out.append(d)
    return out


HOME_REGION = "광주전남지사"      # 목록 맨 위에 둘 지사(사용자 요청 2026-12-02)


def search(items: list[dict], text: str, first: str = HOME_REGION) -> list[dict]:
    """글자가 들어간 단지(띄어쓰기 무시). first 지사 먼저, 그 안에서 앞에서 맞는 것 먼저."""
    q = re.sub(r"\s+", "", text or "")
    hit = [d for d in items if q in d["단지명"]] if q else list(items)
    return sorted(hit, key=lambda d: (d.get("지사") != first,
                                      not d["단지명"].startswith(q) if q else False,
                                      d["단지명"].find(q) if q else 0))


def load(data_dir: str, assets_dir: str) -> list[dict]:
    for folder in (data_dir, assets_dir):
        p = os.path.join(folder, FILE)
        try:
            with open(p, encoding="utf-8") as f:
                items = json.load(f).get("단지", [])
            if items:
                return items
        except (OSError, ValueError, AttributeError):
            continue
    return []


def save(items: list[dict], path: str, source: str = "") -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"출처": source, "단지": items}, f, ensure_ascii=False, indent=1)
