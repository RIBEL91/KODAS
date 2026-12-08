"""작성 실패·붙임 실패 이유를 쉬운 말로 알려 준다."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import gui  # noqa: E402


def test_draft_fix():
    assert "비밀번호" in gui.draft_fix(Exception("홈넷 로그인 실패: 아이디와 패스워드가 맞지않습니다."))
    assert "VPN" in gui.draft_fix(Exception("사내망(VPN)에 연결되어 있지 않습니다."))
    assert "닫혔" in gui.draft_fix(Exception("기안 창이 닫혔습니다."))
    assert "담당자" in gui.draft_fix(Exception("알 수 없는 오류"))


def test_attach_fix():
    assert "엑셀이 없" in gui.attach_fix(Exception("(-2147221005, 'Invalid class string', None, None)"))
    assert gui.attach_fix(ValueError("이상")).startswith("ValueError")
