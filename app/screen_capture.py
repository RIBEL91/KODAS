"""화면 일부 캡처(캡처 도구처럼): 화면 전체를 찍어 어둡게 덮고, 마우스로 끈 네모만 PNG로 저장한다.
건의사항 [스캔하기](사용자 요청 2026-12-09). Esc·오른쪽 클릭이면 그만둔다."""
import ctypes
import datetime as dt
import os
import tkinter as tk


def _virtual_screen() -> tuple:
    u = ctypes.windll.user32
    return u.GetSystemMetrics(76), u.GetSystemMetrics(77), u.GetSystemMetrics(78), u.GetSystemMetrics(79)


def capture(root, folder: str, done, hide=()) -> None:
    """hide 창들을 잠깐 숨기고 화면을 찍은 뒤 영역을 고르게 한다. 끝나면 done(저장한 경로 또는 '')."""
    from PIL import Image, ImageEnhance, ImageGrab, ImageTk
    hidden = [w for w in hide if w is not None and w.winfo_exists() and w.state() != "withdrawn"]
    for w in hidden:
        w.withdraw()
    root.update()

    def restore():
        for w in hidden:
            try:
                w.deiconify()
                w.lift()
            except tk.TclError:
                pass

    def shoot():
        try:
            vx, vy, vw, vh = _virtual_screen()
            shot = ImageGrab.grab(all_screens=True)
        except Exception:
            restore()
            done("")
            return
        dim = ImageEnhance.Brightness(shot).enhance(0.55)
        top = tk.Toplevel(root)
        top.overrideredirect(True)
        top.attributes("-topmost", True)
        top.geometry(f"{vw}x{vh}{vx:+d}{vy:+d}")
        cv = tk.Canvas(top, width=vw, height=vh, highlightthickness=0, cursor="crosshair", bd=0)
        cv.pack(fill="both", expand=True)
        sx, sy = shot.width / max(1, vw), shot.height / max(1, vh)     # 화면 배율이 달라도 맞게
        bg = ImageTk.PhotoImage(dim.resize((vw, vh)) if (shot.width, shot.height) != (vw, vh) else dim)
        cv.create_image(0, 0, anchor="nw", image=bg)
        cv.create_text(vw // 2, 30, text="저장할 부분을 마우스로 끌어 고르세요  (그만두기: Esc)",
                       fill="white", font=("맑은 고딕", 14, "bold"))
        st = {"x": 0, "y": 0, "rect": None, "img": None, "piece": None}

        def press(e):
            st["x"], st["y"] = e.x, e.y

        def drag(e):
            x0, y0, x1, y1 = min(st["x"], e.x), min(st["y"], e.y), max(st["x"], e.x), max(st["y"], e.y)
            if st["piece"]:
                cv.delete(st["piece"])
            if x1 - x0 > 2 and y1 - y0 > 2:      # 고른 곳은 원래 밝기로
                crop = shot.crop((int(x0 * sx), int(y0 * sy), int(x1 * sx), int(y1 * sy))).resize((x1 - x0, y1 - y0))
                st["img"] = ImageTk.PhotoImage(crop)
                st["piece"] = cv.create_image(x0, y0, anchor="nw", image=st["img"])
            if st["rect"]:
                cv.delete(st["rect"])
            st["rect"] = cv.create_rectangle(x0, y0, x1, y1, outline="#ff3b30", width=2)

        def release(e):
            x0, y0, x1, y1 = min(st["x"], e.x), min(st["y"], e.y), max(st["x"], e.x), max(st["y"], e.y)
            finish((x0, y0, x1, y1) if x1 - x0 > 5 and y1 - y0 > 5 else None)

        def finish(box):
            top.destroy()
            restore()
            if not box:
                done("")
                return
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, f"화면캡처_{dt.datetime.now():%Y%m%d_%H%M%S}.png")
            shot.crop((int(box[0] * sx), int(box[1] * sy), int(box[2] * sx), int(box[3] * sy))).save(path)
            done(path)

        cv.bind("<ButtonPress-1>", press)
        cv.bind("<B1-Motion>", drag)
        cv.bind("<ButtonRelease-1>", release)
        top.bind("<Escape>", lambda _e: finish(None))
        cv.bind("<Button-3>", lambda _e: finish(None))
        top.bg = bg
        top.focus_force()
        top.grab_set()

    root.after(600, shoot)        # 숨긴 창이 화면에서 사라진(창 닫힘 효과가 끝난) 뒤 찍는다
