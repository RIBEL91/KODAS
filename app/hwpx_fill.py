"""한글(HWPX) 양식의 {칸}을 바꿔 새 한글 파일로 저장한다 — 한글 프로그램 없이(붙임 한글 파일 만들기).

HWPX는 zip 안의 XML(Contents/section*.xml 등)이다. 글자 '{이름}'을 찾아 값으로 바꾸고 다시 묶는다.
한글을 띄우지 않으므로 보안 확인 창이 뜨지 않고, 작업 스레드에서도 빠르게 만든다.
양식을 한글에서 고칠 때 {칸} 글자는 지우지 말고 그대로 두면 다음 달에도 채워진다.
"""
import os
import safe_io
import re
import zipfile
from xml.sax.saxutils import escape

KEY_RE = re.compile(r"\{([^{}<>\r\n]{1,20})\}")


def fill(src: str, out: str, values: dict) -> list[str]:
    """src 양식의 {이름}을 values로 바꿔 out으로 저장한다. 돌려주는 값: 채우지 못하고 남은 칸 이름들."""
    if not os.path.isfile(src):
        raise FileNotFoundError(f"한글 양식이 없습니다: {src}")
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    tmp = out + ".tmp"
    left: set[str] = set()
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(tmp, "w") as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename.startswith("Contents/") and item.filename.endswith(".xml"):
                text = data.decode("utf-8")
                for key, val in values.items():
                    text = text.replace("{" + key + "}", escape(str(val)))
                left.update(m.group(1) for m in KEY_RE.finditer(text))     # 글자 모양이 갈려 못 바꾼 칸 등
                data = text.encode("utf-8")
            # mimetype은 압축하지 않고 맨 앞에 둔다(HWPX/ODF 규칙) — 원래 압축 방식을 그대로 쓴다
            zout.writestr(item, data, compress_type=item.compress_type)
    safe_io.replace(tmp, out)
    return sorted(left)


def keys(src: str) -> list[str]:
    """양식에 들어 있는 {칸} 이름들(점검용)."""
    found: set[str] = set()
    with zipfile.ZipFile(src) as z:
        for n in z.namelist():
            if n.startswith("Contents/") and n.endswith(".xml"):
                found.update(m.group(1) for m in KEY_RE.finditer(z.read(n).decode("utf-8")))
    return sorted(found)
