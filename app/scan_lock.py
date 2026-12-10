"""스캔파일 관리: 스캔 PDF 자동 암호 + 스캔 이미지(JPG·PNG·TIFF·BMP) 용량 줄이기.

고른 스캔 폴더를 몇 초마다 살펴
- 새로 들어온 PDF에 열기 암호를 걸어 같은 이름으로 바꿔 저장한다(이미 암호가 걸린 PDF는 건드리지 않는다).
- 새로 들어온 PDF가 정한 용량보다 크면 쪽 안의 스캔 이미지를 다시 압축(JPEG 화질·해상도 낮춤)해 줄인다
  (암호를 거는 것보다 먼저. 이미 암호가 걸린 PDF는 열 수 없어 그대로).
- 새로 들어온 이미지가 정한 용량보다 크면 같은 형식·같은 이름으로 줄여 저장한다
  (JPG는 화질을 낮추고, 그래도 크면 가로세로를 줄인다. TIFF는 JPEG 압축·흑백은 G4 압축, PNG·BMP는 크기를 줄인다).
- 바로 아래 파일만(하위 폴더는 보지 않는다).
- 기능을 켠 시각(since) 뒤에 생기거나 바뀐 파일만 — 예전부터 있던 파일은 그대로 둔다.
  프로그램이 꺼져 있는 동안 스캔한 파일도 다음에 켜면 처리한다.
- 스캐너가 아직 쓰는 중인 파일은 크기·수정 시각이 두 번 연속 같을 때까지 기다린다.
- 원본은 처리한 파일로 바꿔치기한다.
"""
import os
import safe_io
import re
import threading

POLL_SEC = 3.0
IMAGE_EXT = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp")
MIN_SIDE = 600          # 이보다 작게는 줄이지 않는다(글자를 못 읽게 됨)


def is_encrypted(path: str) -> bool:
    import fitz
    with fitz.open(path) as doc:
        return bool(doc.needs_pass or doc.is_encrypted)


def _replace(tmp: str, path: str) -> None:
    try:
        safe_io.replace(tmp, path)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def lock_pdf(path: str, password: str) -> bool:
    """PDF에 열기 암호(AES-256)를 걸어 같은 이름으로 바꿔 저장한다. 이미 암호가 있으면 False."""
    import fitz
    doc = fitz.open(path)
    try:
        if doc.needs_pass or doc.is_encrypted:
            return False
        tmp = path + ".kodas_tmp"
        doc.save(tmp, encryption=fitz.PDF_ENCRYPT_AES_256, user_pw=password, owner_pw=password,
                 garbage=1, deflate=True)
    finally:
        doc.close()
    _replace(tmp, path)
    return True


# PDF 줄이기 단계: (이미지 긴 변 최대 픽셀, JPEG 화질). 정한 용량 이하가 되는 첫 단계에서 멈춘다.
# 스캐너마다 쪽 크기(pt)를 제멋대로 적어(1픽셀=1pt 등) 'dpi'로는 못 잰다 → 픽셀로 정한다.
# A4 긴 변 900픽셀 ≈ 77dpi — 큰 글자를 읽을 수 있는 가장 작은 크기.
PDF_STEPS = ((2400, 75), (2000, 70), (1754, 65), (1600, 55), (1400, 50), (1250, 45),
             (1100, 40), (1000, 35), (1000, 28), (900, 28), (900, 22))
PDF_MIN_SAVE = 0.95       # 이보다 덜 줄면(5% 미만) 원본 그대로


def _xobject_dict(doc, page_xref: int):
    """(객체 번호, 키 경로 앞부분) — 쪽의 /Resources/XObject 사전이 있는 곳(간접 객체면 따라간다)."""
    holder, path = page_xref, "Resources/"
    kind, val = doc.xref_get_key(page_xref, "Resources")
    if kind == "xref":
        holder, path = int(val.split()[0]), ""
    elif kind != "dict":
        return None, ""
    kind, val = doc.xref_get_key(holder, path + "XObject")
    if kind == "xref":
        return int(val.split()[0]), ""
    return (holder, path + "XObject/") if kind == "dict" else (None, "")


def _drop_unused_images(doc) -> None:
    """쪽 자원에 걸려 있지만 그려지지 않는 이미지(예전 버그로 남은 사본)를 쪽에서 뗀다."""
    for pg in doc:
        try:
            # 쪽 내용에서 실제로 그리는 이름('/Im1 Do')
            drawn = {m.decode("latin-1") for m in re.findall(rb"/([^\s/\[\]<>()]+)\s+Do", pg.read_contents())}
            if not drawn:
                continue
            for im in pg.get_images(full=True):
                name, referencer = im[7], im[9]
                if referencer == 0 and name not in drawn:
                    holder, path = _xobject_dict(doc, pg.xref)
                    if holder:
                        doc.xref_set_key(holder, f"{path}{name}", "null")
        except Exception:
            continue


def _pdf_images(doc) -> list[int]:
    """다시 압축할 이미지 xref(흑백 1비트·투명 마스크는 빼고, 중복 없이)."""
    out = []
    for pg in doc:
        for im in pg.get_images(full=True):
            xref, smask, bpc = im[0], im[1], im[4]
            if xref not in out and not smask and bpc != 1:
                out.append(xref)
    return out


def _recompress(doc, xref: int, long_side: int, quality: int, cache: dict) -> None:
    import io
    import pymupdf
    from PIL import Image
    if xref not in cache:
        pix = pymupdf.Pixmap(doc, xref)
        if pix.alpha:
            pix = pymupdf.Pixmap(pix, 0)
        if pix.colorspace and pix.colorspace.n not in (1, 3):      # CMYK 등 → RGB
            pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
        mode = "L" if pix.n == 1 else "RGB"
        cache[xref] = Image.frombytes(mode, (pix.width, pix.height), pix.samples)
    im = cache[xref]
    k = long_side / max(im.size)
    if k < 1:
        im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=quality, optimize=True)
    # 같은 이미지 객체의 내용만 바꾼다. (page.replace_image는 새 이미지를 쪽에 하나 더 넣어
    # 옛 이미지와 함께 남아 파일이 두 배 가까이 커졌다 — 100KB 설정에 241KB 사례)
    for key in ("DecodeParms", "Decode", "SMask", "Mask", "ImageMask", "Intent"):
        if doc.xref_get_key(xref, key)[0] != "null":
            doc.xref_set_key(xref, key, "null")
    doc.update_stream(xref, buf.getvalue(), compress=False)
    doc.xref_set_key(xref, "Filter", "/DCTDecode")
    doc.xref_set_key(xref, "Width", str(im.width))
    doc.xref_set_key(xref, "Height", str(im.height))
    doc.xref_set_key(xref, "BitsPerComponent", "8")
    doc.xref_set_key(xref, "ColorSpace", "/DeviceGray" if im.mode == "L" else "/DeviceRGB")


def shrink_pdf(path: str, max_bytes: int, password: str = ""):
    """PDF가 max_bytes보다 크면 쪽 안의 이미지를 다시 압축해 같은 이름으로 저장한다.
    password가 있으면 같은 저장에서 암호도 건다 — 암호를 건 뒤의 크기로 max_bytes를 맞춘다.
    돌려주는 값: (원래 크기, 새 크기) — 줄이지 않았으면(작거나·암호·더 안 줄면) None."""
    import pymupdf
    old = os.path.getsize(path)
    if max_bytes <= 0 or old <= max_bytes:
        return None
    with pymupdf.open(path) as doc:
        if doc.needs_pass or doc.is_encrypted or not _pdf_images(doc):
            return None
        _drop_unused_images(doc)
        base = doc.tobytes(garbage=3)          # 쓰지 않는 사본을 뺀 바탕(단계마다 여기서 시작)
    kw = {"garbage": 3, "deflate": True}
    if password:
        kw.update(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=password, owner_pw=password)
    best, cache = None, {}
    for long_side, q in PDF_STEPS:
        with pymupdf.open("pdf", base) as doc:
            for xref in _pdf_images(doc):
                _recompress(doc, xref, long_side, q, cache)
            data = doc.tobytes(**kw)
        if best is None or len(data) < len(best):
            best = data
        if len(data) <= max_bytes:
            break
    if best is None or len(best) >= old * PDF_MIN_SAVE:
        return None
    tmp = path + ".kodas_tmp"
    with open(tmp, "wb") as f:
        f.write(best)
    _replace(tmp, path)
    return old, len(best)


def _encode(frames, ext: str, quality: int, info: dict) -> bytes:
    """frames(같은 크기의 쪽들)를 ext 형식으로 메모리에 저장한 바이트."""
    import io
    buf = io.BytesIO()
    first, rest = frames[0], frames[1:]
    kw = {}
    if info.get("dpi"):
        kw["dpi"] = info["dpi"]
    if ext in (".jpg", ".jpeg"):
        if info.get("exif"):
            kw["exif"] = info["exif"]
        first.save(buf, "JPEG", quality=quality, optimize=True, **kw)
    elif ext in (".tif", ".tiff"):
        comp = "group4" if first.mode == "1" else "jpeg"
        if comp == "jpeg":
            kw["quality"] = quality
        first.save(buf, "TIFF", compression=comp, save_all=bool(rest), append_images=rest, **kw)
    elif ext == ".png":
        first.save(buf, "PNG", optimize=True, **kw)
    else:
        first.save(buf, "BMP", **kw)
    return buf.getvalue()


def shrink_image(path: str, max_bytes: int):
    """이미지가 max_bytes보다 크면 같은 형식·같은 이름으로 줄여 저장한다.
    돌려주는 값: (원래 크기, 새 크기) — 줄이지 않았으면 None."""
    from PIL import Image, ImageSequence
    old = os.path.getsize(path)
    if max_bytes <= 0 or old <= max_bytes:
        return None
    ext = os.path.splitext(path)[1].lower()
    with Image.open(path) as im:
        info = {"dpi": im.info.get("dpi"), "exif": im.info.get("exif")}
        frames = []
        for fr in ImageSequence.Iterator(im):
            fr = fr.copy()
            if ext in (".jpg", ".jpeg", ".tif", ".tiff") and fr.mode not in ("RGB", "L", "1"):
                fr = fr.convert("RGB")
            if ext in (".tif", ".tiff") and fr.mode == "1" and len(frames) and frames[0].mode != "1":
                fr = fr.convert("L")
            frames.append(fr)
            if ext not in (".tif", ".tiff"):
                break
    lossy = ext in (".jpg", ".jpeg") or (ext in (".tif", ".tiff") and frames[0].mode != "1")
    dpi0 = info.get("dpi")
    best = None
    scale = 1.0
    while True:
        if scale < 1.0:                       # 가로세로를 줄이면 dpi도 같이 줄여 인쇄 크기는 그대로
            cur = [f.resize((max(1, round(f.width * scale)), max(1, round(f.height * scale))),
                            Image.LANCZOS if f.mode != "1" else Image.NEAREST) for f in frames]
            info["dpi"] = tuple(max(1, round(float(d) * scale)) for d in dpi0) if dpi0 else None
        else:
            cur = frames
        for q in ((85, 75, 65, 55) if lossy and scale == 1.0 else (70,) if lossy else (0,)):
            data = _encode(cur, ext, q, info)
            if best is None or len(data) < len(best):
                best = data
            if len(data) <= max_bytes:
                break
        if len(best) <= max_bytes or min(cur[0].size) <= MIN_SIDE:
            break
        scale *= 0.8
    if best is None or len(best) >= old:
        return None
    tmp = path + ".kodas_tmp"
    with open(tmp, "wb") as f:
        f.write(best)
    _replace(tmp, path)
    return old, len(best)


class ScanWatcher:
    """스캔 폴더 지켜보기(작업 스레드 하나). start()/stop()으로 켜고 끈다.
    password가 있으면 PDF에 암호, shrink_bytes > 0이면 그보다 큰 이미지를 줄인다."""

    def __init__(self, folder: str, password: str, since: float, log=None, shrink_bytes: int = 0,
                 pdf_bytes: int = 0):
        self.folder, self.password, self.since = folder, password, float(since or 0)
        self.shrink_bytes = int(shrink_bytes or 0)
        self.pdf_bytes = int(pdf_bytes or 0)       # > 0이면 그보다 큰 PDF를 줄인다
        self.log = log or (lambda _m: None)
        self._stop = threading.Event()
        self._seen: dict[str, tuple] = {}     # 경로 → (크기, 수정 시각) 지난번 본 값
        self._done: dict[str, tuple] = {}     # 경로 → 끝낸 때의 (크기, 수정 시각)
        self._thread = None

    def start(self):
        self._thread = threading.Thread(target=self._run, name="scan_lock", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()

    def _run(self):
        what = []
        if self.password:
            what.append("PDF 암호")
        if self.pdf_bytes:
            what.append(f"PDF {self.pdf_bytes // 1024:,}KB 넘으면 줄이기")
        if self.shrink_bytes:
            what.append(f"이미지 {self.shrink_bytes // 1024:,}KB 넘으면 줄이기")
        self.log(f"스캔파일 관리 켬({', '.join(what)}): {self.folder}")
        while not self._stop.is_set():
            try:
                self.scan_once()
            except Exception as ex:
                self.log(f"⚠️ 스캔 폴더를 살피지 못했습니다 — {type(ex).__name__} {ex}")
            self._stop.wait(POLL_SEC)

    def _wants(self, name: str) -> bool:
        n = name.lower()
        return ((bool(self.password) or bool(self.pdf_bytes)) and n.endswith(".pdf")) or (bool(self.shrink_bytes) and n.endswith(IMAGE_EXT))

    def scan_once(self) -> list[str]:
        """한 번 살핀다. 이번에 처리(암호·줄이기)한 파일 경로 목록(중복 없이)."""
        handled = []
        if not os.path.isdir(self.folder):
            return handled
        for e in os.scandir(self.folder):
            if self._stop.is_set():
                break
            if not e.is_file() or not self._wants(e.name):
                continue
            try:
                st = e.stat()
            except OSError:
                continue
            sig = (st.st_size, st.st_mtime)
            if st.st_mtime < self.since or self._done.get(e.path) == sig:
                continue
            if self._seen.get(e.path) != sig or st.st_size == 0:   # 아직 쓰는 중일 수 있다 — 다음 번에
                self._seen[e.path] = sig
                continue
            try:
                if e.name.lower().endswith(".pdf"):
                    r = shrink_pdf(e.path, self.pdf_bytes, self.password) if self.pdf_bytes else None
                    if r:
                        handled.append(e.path)
                        self.log(f"🗜 스캔 PDF 용량을 줄였습니다{'(암호 포함)' if self.password else ''}: {e.name} "
                                 f"({r[0] // 1024:,}KB → {r[1] // 1024:,}KB)"
                                 + ("" if r[1] <= self.pdf_bytes else
                                    f" — 글자를 읽을 수 있는 만큼만 줄여 {self.pdf_bytes // 1024:,}KB보다 큽니다"))
                    if self.password and lock_pdf(e.path, self.password):
                        handled.append(e.path)
                        self.log(f"🔒 스캔 PDF에 암호를 걸었습니다: {e.name}")
                else:
                    r = shrink_image(e.path, self.shrink_bytes)
                    if r:
                        handled.append(e.path)
                        self.log(f"🗜 스캔 이미지 용량을 줄였습니다: {e.name} "
                                 f"({r[0] // 1024:,}KB → {r[1] // 1024:,}KB)")
                st2 = os.stat(e.path)
                self._done[e.path] = (st2.st_size, st2.st_mtime)
            except PermissionError:
                continue                                  # 스캐너·뷰어가 잡고 있음 — 다음 번에 다시
            except Exception as ex:
                self._done[e.path] = sig                  # 깨진 파일 등 — 파일이 바뀌기 전엔 다시 안 함
                self.log(f"⚠️ 스캔파일을 처리하지 못했습니다: {e.name} — {type(ex).__name__} {ex}")
            self._seen.pop(e.path, None)
        return list(dict.fromkeys(handled))
