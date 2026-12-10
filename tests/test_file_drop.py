"""파일 끌어다 놓기: 놓은 자리 → 가까운 '…넣기' 버튼, 고르기 창 대신 놓은 파일, 파일 종류 확인."""
import os
import sys
import tkinter as tk
from tkinter import filedialog, ttk

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import file_drop  # noqa: E402


@pytest.fixture
def root():
    try:
        r = tk.Tk()
    except tk.TclError:
        pytest.skip("화면 없음")
    r.geometry("+0+0")            # 버튼이 화면에 보여야(ismapped) 고른다
    yield r
    r.destroy()


def test_drop_goes_to_nearest_button(root, monkeypatch):
    monkeypatch.setattr(file_drop, "messagebox", type("M", (), {"showwarning": staticmethod(lambda *a, **k: None)}))
    file_drop._patch_dialogs()
    got = []
    row = ttk.Frame(root)
    row.pack()
    ttk.Button(row, text="📎 붙임 엑셀 넣기",
               command=lambda: got.append(filedialog.askopenfilename(filetypes=[("엑셀", "*.xlsx *.xls")]))).pack()
    lab = ttk.Label(row, text="상태")
    lab.pack()
    root.update()
    assert file_drop.drop(lab, [r"C:\a\명단.XLSX"]) is True
    assert got == [r"C:\a\명단.XLSX"]
    file_drop.drop(lab, [r"C:\a\사진.jpg"])          # 종류가 다르면 넣지 않는다
    assert got[-1] == ""
    assert file_drop._pending is None


def test_no_button(root):
    f = ttk.Frame(root)
    f.pack()
    root.update()
    assert file_drop.drop(f, [r"C:\a\b.pdf"]) is False
