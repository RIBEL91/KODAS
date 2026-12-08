"""비밀번호 한/영 실수: 한글 모드로 친 글자를 두벌식 영문 키로 되돌린다."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

from ui_kit import ko2en  # noqa: E402


def test_syllables():
    assert ko2en("가") == "rk"
    assert ko2en("한글") == "gksrmf"
    assert ko2en("뷁") == "qnpfr"          # ㅂ ㅞ ㄺ
    assert ko2en("ㅃ") == "Q" and ko2en("ㅒ") == "O"


def test_mixed_keeps_others():
    assert ko2en("ab12!@") == "ab12!@"
    assert ko2en("123ㅁ가!") == "123ark!"
    assert ko2en("") == ""
