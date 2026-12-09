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

WINDOW_TITLE = "题库刷题工具"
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




def _hold() -> int:
    """没有窗口壳时，保持服务存活直到用户 Ctrl+C / 关控制台。"""
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        return 0



def _watch_window(title: str, grace: float = 20.0, gone_for: float = 6.0) -> None:
    """盯住窗口标题：出现过、又连续消失 gone_for 秒，就认为用户关掉了。"""
    import ctypes
    import time

    user32 = ctypes.windll.user32
    seen = False
    deadline = time.time() + grace
    missing_since = None

    while True:
        time.sleep(2.0)
        hwnd = user32.FindWindowW(None, title)
        if hwnd:
            seen = True
            missing_since = None
            continue
        if not seen:
            if time.time() > deadline:
                # 20 秒都没见过窗口（可能是标题不同/浏览器崩了），不再等
                print("没等到窗口，服务继续在后台运行：", title)
                _hold()
            continue
        if missing_since is None:
            missing_since = time.time()
        elif time.time() - missing_since >= gone_for:
            print("窗口已关闭，退出。")
            return


def _edge_window(url: str):
    """用 Edge --app 开窗口并盯住它；找不到 Edge / 起不来返回 None。"""
    import subprocess

    cands = [
        os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
                     "Microsoft", "Edge", "Application", "msedge.exe"),
        os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"),
                     "Microsoft", "Edge", "Application", "msedge.exe"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Edge",
                     "Application", "msedge.exe"),
    ]
    exe = next((c for c in cands if c and os.path.isfile(c)), None)
    if not exe:
        print("没找到 Edge，退回默认浏览器")
        return None

    # 不用 --user-data-dir：全新 Edge 配置会停在首启灰屏，用用户默认配置最稳
    w, h = _win_size()
    flags = 0
    for name in ("DETACHED_PROCESS", "CREATE_NEW_PROCESS_GROUP"):
        flags |= getattr(subprocess, name, 0)
    args = [
        f"--app={url}",
        f"--window-size={w},{h}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-features=Translate,MediaRouter",
    ]
    # 冻结程序里 CreateProcess 拉 Edge 常常秒退，改由 shell 转手（等价于在资源管理器里双击）
    quoted = " ".join(f'"{a}"' for a in args)
    cmdline = f'start "" "{exe}" {quoted}'
    try:
        subprocess.run(cmdline, shell=True, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
        print("Edge 已通过 shell 拉起，地址：", url)
    except Exception as e:
        print("Edge 启动失败：", e)
        return None

    user32 = ctypes.windll.user32
    for _ in range(24):  # 最多等 12 秒
        time.sleep(0.5)
        if user32.FindWindowW(None, WINDOW_TITLE):
            print("窗口已就绪")
            _watch_window(WINDOW_TITLE)
            return 0
    print("12 秒没等到窗口，改走默认浏览器")
    return None


def _win_size():
    """按屏幕工作区与缩放算窗口尺寸（逻辑像素）。"""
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
    return int(min(sw * 0.90, 1440)), int(min(sh * 0.92, 960))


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

    # 打包版只走 Edge --app：不依赖 pythonnet / WebView2 运行时，
    # 窗口没有地址栏和标签页，肉眼和独立程序一致。
    # （冻结环境里 import webview 会去加载 pythonnet，解析失败直接崩，必须绕开）
    frozen = bool(getattr(sys, "frozen", False))
    if frozen and os.environ.get("QUIZ_APP_WINDOW") == "1" and os.environ.get("QUIZ_FORCE_WEBVIEW") != "1":
        # 首页真的能返回 200 再开窗口，避免 Edge 抢在 uvicorn 之前加载出一片空白
        for _ in range(40):
            try:
                with urllib.request.urlopen(url, timeout=1.5) as r:
                    if r.status == 200:
                        break
            except Exception:
                pass
            time.sleep(0.25)
        time.sleep(0.6)
        ok = _edge_window(url)
        if ok is not None:
            return ok
        import webbrowser

        webbrowser.open(url)
        print("没找到 Edge，已用默认浏览器打开：", url)
        return _hold()

    if not frozen and os.environ.get("QUIZ_FORCE_EDGE") == "1":
        ok = _edge_window(url)
        if ok is not None:
            return ok

    if frozen and os.environ.get("QUIZ_APP_WINDOW") != "1":
        try:
            os.startfile(url)  # noqa: S606 - 交给系统默认浏览器
            print("已用默认浏览器打开：", url)
        except Exception as e:
            print("打开浏览器失败：", e, "请手动访问", url)
        return _hold()

    try:
        import webview
    except ImportError:
        import webbrowser

        webbrowser.open(url)
        print("没装 pywebview，已用浏览器打开：", url)
        print("要独立窗口： pip install pywebview")
        return _hold()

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
