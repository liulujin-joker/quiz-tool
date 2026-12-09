"""桌面版入口：起本地服务 + 打开独立窗口（pywebview / WebView2）。

双击 启动刷题.lnk / start_desktop.bat 走的都是这里。
浏览器那条路（start.bat）仍然保留，出问题时可以退回。
"""
from __future__ import annotations

import ctypes
import os
import socket
import sys
import threading
import time
import urllib.request

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = getattr(sys, "_MEIPASS", BASE)
if BASE not in sys.path:
    sys.path.insert(0, BASE)

ICON = os.path.join(RES, "assets", "app.ico")
LOG = os.path.join(os.environ.get("QUIZ_BASE_DIR") or BASE, "data", "desktop.log")


def _use_log() -> None:
    """pythonw 没有控制台，把输出写进 data/desktop.log，出事能查。"""
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    try:
        f = open(LOG, "a", encoding="utf-8", buffering=1)
    except OSError:
        return
    sys.stdout = f
    sys.stderr = f
    print("\n==== 启动", time.strftime("%Y-%m-%d %H:%M:%S"), "====")


def _win_icon(title: str = "刷题", tries: int = 40) -> None:
    """把窗口/任务栏图标换成自己的 ico（pywebview 在 Windows 上不给设）。"""
    if not os.path.exists(ICON):
        return
    user32 = ctypes.windll.user32
    LR_LOADFROMFILE, IMAGE_ICON, WM_SETICON = 0x10, 1, 0x0080
    for _ in range(tries):
        hwnd = user32.FindWindowW(None, title)
        if hwnd:
            big = user32.LoadImageW(None, ICON, IMAGE_ICON, 32, 32, LR_LOADFROMFILE)
            small = user32.LoadImageW(None, ICON, IMAGE_ICON, 16, 16, LR_LOADFROMFILE)
            if small:
                user32.SendMessageW(hwnd, WM_SETICON, 0, small)
            if big:
                user32.SendMessageW(hwnd, WM_SETICON, 1, big)
            return
        time.sleep(0.25)


def _app_id() -> None:
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Joker.QuizTool.1")
    except Exception:
        pass


def _free_port(start: int = 8766) -> int:
    for p in range(start, start + 30):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", p))
                return p
            except OSError:
                continue
    return start


def _alive(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=0.8) as r:
            return r.status == 200
    except Exception:
        return False


def serve(port: int) -> None:
    import uvicorn

    from app.main import app

    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


def main() -> int:
    _use_log()
    _app_id()
    want = int(os.environ.get("QUIZ_PORT", "8766"))
    # 已经有服务在跑就直接用它，避免两个进程抢同一个 sqlite
    port = want if _alive(want) else _free_port(want)
    if not _alive(port):
        t = threading.Thread(target=serve, args=(port,), daemon=True)
        t.start()
        for _ in range(120):
            if _alive(port):
                break
            time.sleep(0.25)
        else:
            print("服务没起来，检查 Python 依赖（fastapi / uvicorn）")
            return 1

    url = f"http://127.0.0.1:{port}/"
    try:
        import webview
    except ImportError:
        import webbrowser

        webbrowser.open(url)
        print("没装 pywebview，已用浏览器打开：", url)
        print("要独立窗口： pip install pywebview")
        # 保持服务存活
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            return 0

    # 按屏幕工作区算尺寸，避免高 DPI 下窗口超出屏幕
    try:
        import ctypes
        u = ctypes.windll.user32
        scale = 1.0
        try:
            scale = ctypes.windll.shcore.GetScaleFactorForDevice(0) / 100.0
        except Exception:
            pass
        sw = u.GetSystemMetrics(0) / scale
        sh = u.GetSystemMetrics(1) / scale
    except Exception:
        sw, sh = 1280, 720
        scale = 1.0
    w = int(min(sw * 0.90, 1440))
    h = int(min(sh * 0.92, 960))
    window = webview.create_window(
        "刷题",
        url,
        width=w,
        height=h,
        x=int(max(0, (sw - w) // 2)),
        y=int(max(0, (sh - h) // 2 - 12)),
        min_size=(980, 640),
        background_color="#f5f6f8",
        text_select=True,
        confirm_close=False,
    )
    threading.Thread(target=_win_icon, daemon=True).start()

    def hard_exit():
        os._exit(0)

    try:
        window.events.closed += hard_exit
    except Exception:
        pass

    webview.start()
    return 0


if __name__ == "__main__":
    sys.exit(main())
