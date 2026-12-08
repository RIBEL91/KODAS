"""한글 5.0(.hwp) 파일의 본문 글자를 한글을 띄우지 않고 바꾼다(한글 COM 보안창이 뜨지 않게).

.hwp = OLE 복합 파일. BodyText/SectionN 스트림(압축)은 레코드(태그·수준·크기) 줄이다.
문단 = PARA_HEADER(66) 아래 PARA_TEXT(67, UTF-16 글자 + 컨트롤) · CHAR_SHAPE(68) · LINE_SEG(69) · RANGE_TAG(70).
글자를 바꾸면 길이가 달라지므로 문단 머리의 글자 수와 글자 모양·줄 정보의 위치를 같이 옮긴다.
OLE는 바꾼 스트림만 파일 끝에 새 섹터로 쓰고 디렉터리 항목(시작 섹터·크기)을 고친다.

texts(src)                 → 문단 글자 목록(컨트롤 자리는 \\0)
replace(src, out, edit)    → edit(문단 글자) 가 돌려준 [(시작, 끝, 새 글자)] 대로 바꿔 out 에 쓴다
"""
import shutil
import struct
import zlib

import olefile

PARA_HEADER, PARA_TEXT, CHAR_SHAPE, LINE_SEG, RANGE_TAG, CTRL_HEADER = 66, 67, 68, 69, 70, 71
WIDE = {1, 2, 3, 11, 12, 14, 15, 16, 17, 18, 21, 22, 23,     # 확장 컨트롤(8칸)
        4, 5, 6, 7, 8, 9, 19, 20}                             # 인라인 컨트롤(8칸, 9=탭)
FREE, END, FATSECT = 0xFFFFFFFF, 0xFFFFFFFE, 0xFFFFFFFD


# ---------------- 레코드 ----------------

def _records(data: bytes) -> list:
    out, i = [], 0
    while i + 4 <= len(data):
        h = struct.unpack_from("<I", data, i)[0]
        i += 4
        tag, level, size = h & 0x3FF, (h >> 10) & 0x3FF, h >> 20
        if size == 0xFFF:
            size = struct.unpack_from("<I", data, i)[0]
            i += 4
        out.append([tag, level, bytes(data[i:i + size])])
        i += size
    return out


def _pack(records: list) -> bytes:
    buf = bytearray()
    for tag, level, body in records:
        n = len(body)
        if n >= 0xFFF:
            buf += struct.pack("<II", tag | (level << 10) | (0xFFF << 20), n)
        else:
            buf += struct.pack("<I", tag | (level << 10) | (n << 20))
        buf += body
    return bytes(buf)


def _decode(body: bytes) -> str:
    """PARA_TEXT → 글자 칸과 길이가 같은 문자열(컨트롤 자리는 \\0)."""
    units = struct.unpack(f"<{len(body) // 2}H", body[:len(body) // 2 * 2])
    out, i = [], 0
    while i < len(units):
        c = units[i]
        if c in WIDE:
            out.append("\0" * 8)
            i += 8
        elif c < 32:
            out.append("\0")
            i += 1
        else:
            out.append(chr(c))
            i += 1
    return "".join(out)


def _paragraphs(records: list):
    """(문단 머리 번호, {태그: 레코드 번호}) — 문단 바로 아래 글자·모양·줄 레코드."""
    for h, (tag, level, _) in enumerate(records):
        if tag != PARA_HEADER:
            continue
        kids = {}
        for k in range(h + 1, len(records)):
            t, lv, _ = records[k]
            if lv <= level or (lv == level + 1 and t == CTRL_HEADER):
                break
            if lv == level + 1 and t in (PARA_TEXT, CHAR_SHAPE, LINE_SEG, RANGE_TAG) and t not in kids:
                kids[t] = k
        yield h, kids


def _move(pos: int, start: int, end: int, new_len: int) -> int:
    if pos <= start:
        return pos
    if pos >= end:
        return pos + new_len - (end - start)
    return start + min(pos - start, new_len)


def _apply(records: list, h: int, kids: dict, edits: list) -> None:
    ti = kids[PARA_TEXT]
    body = bytearray(records[ti][2])
    for start, end, new in sorted(edits, reverse=True):
        enc = new.encode("utf-16-le")
        body[start * 2:end * 2] = enc
        n = len(enc) // 2
        delta = n - (end - start)
        hb = bytearray(records[h][2])
        nch = struct.unpack_from("<I", hb, 0)[0]
        struct.pack_into("<I", hb, 0, (nch & 0x80000000) | ((nch & 0x7FFFFFFF) + delta))
        records[h][2] = bytes(hb)
        if CHAR_SHAPE in kids:                         # (위치, 모양 번호) 8바이트씩
            cs = bytearray(records[kids[CHAR_SHAPE]][2])
            for o in range(0, len(cs) - 7, 8):
                p = struct.unpack_from("<I", cs, o)[0]
                struct.pack_into("<I", cs, o, _move(p, start, end, n))
            records[kids[CHAR_SHAPE]][2] = bytes(cs)
        if LINE_SEG in kids:                           # 줄마다 36바이트, 첫 4바이트가 글자 위치
            ls = bytearray(records[kids[LINE_SEG]][2])
            for o in range(0, len(ls) - 35, 36):
                p = struct.unpack_from("<I", ls, o)[0]
                struct.pack_into("<I", ls, o, _move(p, start, end, n))
            records[kids[LINE_SEG]][2] = bytes(ls)
        if RANGE_TAG in kids:                          # (시작, 끝, 태그) 12바이트씩
            rt = bytearray(records[kids[RANGE_TAG]][2])
            for o in range(0, len(rt) - 11, 12):
                a, b = struct.unpack_from("<II", rt, o)
                struct.pack_into("<II", rt, o, _move(a, start, end, n), _move(b, start, end, n))
            records[kids[RANGE_TAG]][2] = bytes(rt)
    records[ti][2] = bytes(body)


# ---------------- OLE ----------------

def _compressed(ole) -> bool:
    return bool(struct.unpack_from("<I", ole.openstream("FileHeader").read(), 36)[0] & 1)


def _sections(ole) -> list:
    names = [e for e in ole.listdir() if len(e) == 2 and e[0] == "BodyText" and e[1].startswith("Section")]
    return sorted(names, key=lambda e: int(e[1][7:] or 0))


def _read_section(ole, name, compressed: bool) -> bytes:
    data = ole.openstream(name).read()
    return zlib.decompress(data, -15) if compressed else data


def _write_streams(src: str, out: str, streams: dict) -> None:
    """src 를 out 으로 복사하면서 streams({경로 튜플: 새 바이트}) 만 새 섹터에 쓴다."""
    with olefile.OleFileIO(src) as ole:
        sids = {name: ole._find(list(name)) for name in streams}
        cutoff = ole.minisectorcutoff
    data = bytearray(open(src, "rb").read())
    ss = 1 << struct.unpack_from("<H", data, 0x1E)[0]
    u32 = lambda off: struct.unpack_from("<I", data, off)[0]       # noqa: E731
    num_fat, first_dir, num_difat = u32(0x2C), u32(0x30), u32(0x48)
    if num_difat or num_fat > 109:
        raise ValueError("한글 파일이 너무 큽니다(FAT 확장 미지원).")
    difat = [u32(0x4C + 4 * i) for i in range(num_fat)]
    off = lambda sec: (sec + 1) * ss                                # noqa: E731
    per = ss // 4
    fat = []
    for s in difat:
        fat += struct.unpack_from(f"<{per}I", data, off(s))
    nsec = (len(data) - ss + ss - 1) // ss
    data += b"\0" * ((nsec + 1) * ss - len(data))

    def chain(start):
        out, s = [], start
        while s < len(fat) and s not in (END, FREE) and len(out) <= len(fat):
            out.append(s)
            s = fat[s]
        return out

    dir_secs = chain(first_dir)
    mini_secs = chain(u32(0x3C))           # 미니 FAT 섹터들

    def alloc():
        nonlocal nsec
        try:
            i = fat.index(FREE)
        except ValueError:
            i = len(fat)
            fat.extend([FREE] * per)       # 새 FAT 섹터를 새 범위의 첫 칸에 둔다
            fat[i] = FATSECT
            difat.append(i)
            if len(difat) > 109:
                raise ValueError("한글 파일이 너무 큽니다(FAT 확장 미지원).")
            while nsec <= i:
                data.extend(b"\0" * ss)
                nsec += 1
            i = fat.index(FREE)
        while nsec <= i:
            data.extend(b"\0" * ss)
            nsec += 1
        fat[i] = END
        return i

    for name, payload in streams.items():
        sid = sids[name]
        eo = off(dir_secs[sid * 128 // ss]) + sid * 128 % ss
        old_start, old_size = struct.unpack_from("<II", data, eo + 116)
        if len(payload) < cutoff:
            raise ValueError(f"{'/'.join(name)}: 작은 스트림은 바꿀 수 없습니다.")
        if old_size < cutoff:              # 작은 구역은 미니 스트림에 있었다: 그 자리를 놓아 주고 보통 섹터로 옮긴다
            s = old_start
            while s not in (END, FREE) and s // per < len(mini_secs):
                at = off(mini_secs[s // per]) + s % per * 4
                s = u32(at)
                struct.pack_into("<I", data, at, FREE)
        else:
            for s in chain(old_start):     # 옛 섹터는 비우고 놓아 준다
                data[off(s):off(s) + ss] = b"\0" * ss
                fat[s] = FREE
        secs = []
        for _ in range((len(payload) + ss - 1) // ss):
            secs.append(alloc())
        for k, s in enumerate(secs):
            fat[s] = secs[k + 1] if k + 1 < len(secs) else END
            piece = payload[k * ss:(k + 1) * ss]
            data[off(s):off(s) + ss] = piece + b"\0" * (ss - len(piece))
        struct.pack_into("<IQ", data, eo + 116, secs[0] if secs else END, len(payload))

    for k, s in enumerate(difat):          # FAT·DIFAT 다시 쓰기
        struct.pack_into(f"<{per}I", data, off(s), *fat[k * per:(k + 1) * per])
    struct.pack_into("<I", data, 0x2C, len(difat))
    for i in range(109):
        struct.pack_into("<I", data, 0x4C + 4 * i, difat[i] if i < len(difat) else FREE)
    tmp = out + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    with olefile.OleFileIO(tmp) as chk:    # 다시 읽혀야 내보낸다
        for name, payload in streams.items():
            if chk.openstream(list(name)).read() != payload:
                raise ValueError("한글 파일을 다시 쓰지 못했습니다(검증 실패).")
    shutil.move(tmp, out)


# ---------------- 바깥에서 쓰는 것 ----------------

def texts(src: str) -> list[str]:
    with olefile.OleFileIO(src) as ole:
        comp = _compressed(ole)
        out = []
        for name in _sections(ole):
            recs = _records(_read_section(ole, name, comp))
            for _, kids in _paragraphs(recs):
                if PARA_TEXT in kids:
                    out.append(_decode(recs[kids[PARA_TEXT]][2]))
    return out


def replace(src: str, out: str, edit) -> int:
    """문단마다 edit(글자) → [(시작, 끝, 새 글자)]. 바꾼 곳 수를 돌려준다(0이면 out 은 src 복사본)."""
    count, streams = 0, {}
    with olefile.OleFileIO(src) as ole:
        comp = _compressed(ole)
        for name in _sections(ole):
            recs = _records(_read_section(ole, name, comp))
            changed = False
            for h, kids in _paragraphs(recs):
                if PARA_TEXT not in kids:
                    continue
                text = _decode(recs[kids[PARA_TEXT]][2])
                edits = [e for e in (edit(text) or []) if text[e[0]:e[1]] != e[2]]
                for s, e, _ in edits:
                    if "\0" in text[s:e]:
                        raise ValueError("컨트롤이 든 글자는 바꿀 수 없습니다.")
                if edits:
                    _apply(recs, h, kids, edits)
                    count += len(edits)
                    changed = True
            if changed:
                raw = _pack(recs)
                if comp:      # 작은 스트림(4096바이트 미만, 미니 스트림)이 되지 않게 압축 정도를 낮춰 간다
                    plain = raw
                    for level in (9, 6, 3, 1, 0):
                        c = zlib.compressobj(level, zlib.DEFLATED, -15)
                        raw = c.compress(plain) + c.flush()
                        if len(raw) >= ole.minisectorcutoff:
                            break
                    if len(raw) < ole.minisectorcutoff:      # 빈 블록(deflate 저장 블록, 5바이트)을 앞에 채운다
                        raw = b"\0\0\0\xff\xff" * ((ole.minisectorcutoff - len(raw)) // 5 + 1) + raw
                streams[tuple(name)] = raw
    if streams:
        _write_streams(src, out, streams)
    else:
        shutil.copy2(src, out)
    return count
