"""编程题运行器：本机真实执行用户写的代码（Python / JavaScript）。

很小但够用：
- 每次运行一个临时目录，跑完清掉；
- 超时（默认 5 秒）直接杀进程；
- stdout/stderr 截断到 64KB，避免死循环刷屏炸内存；
- 测试用例比对：逐行去尾部空白 + 忽略末尾空行。
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Optional

DEFAULT_TIMEOUT = 5.0
MAX_OUTPUT = 64 * 1024

LANGS = [
    {"id": "python", "label": "Python 3"},
    {"id": "javascript", "label": "JavaScript (Node.js)"},
]


class RunnerError(RuntimeError):
    pass


def _norm_lang(lang: str) -> str:
    s = (lang or "python").strip().lower()
    if s in ("py", "python", "python3", "python 3"):
        return "python"
    if s in ("js", "node", "javascript", "nodejs", "node.js"):
        return "javascript"
    raise RunnerError(f"暂不支持这门语言：{lang}（目前支持 Python / JavaScript）")


def _python_exe() -> str:
    exe = sys.executable or ""
    base = os.path.basename(exe).lower()
    if base.startswith("python") and os.path.exists(exe):
        return exe
    for name in ("python", "python3", "py"):
        p = shutil.which(name)
        if p:
            return p
    # Windows 上常见的几个位置兜底
    for cand in (r"C:\Program Files\Python310\python.exe", r"C:\Program Files\Python3\python.exe"):
        if os.path.exists(cand):
            return cand
    raise RunnerError("本机找不到 Python 解释器，装一个或者把它加进 PATH")


def _node_exe() -> str:
    for name in ("node", "node.exe"):
        p = shutil.which(name)
        if p:
            return p
    if os.path.exists(r"D:\apps\node.exe"):
        return r"D:\apps\node.exe"
    raise RunnerError("本机找不到 Node.js，装一个或者把它加进 PATH")


def _child_env() -> dict:
    env = {
        "PATH": os.environ.get("PATH", ""),
        "SYSTEMROOT": os.environ.get("SYSTEMROOT", r"C:\Windows"),
        "TEMP": os.environ.get("TEMP", tempfile.gettempdir()),
        "TMP": os.environ.get("TMP", tempfile.gettempdir()),
        "PYTHONIOENCODING": "utf-8",
        "PYTHONUTF8": "1",
        "LANG": "zh_CN.UTF-8",
    }
    return env


def _trim(b: bytes) -> str:
    t = b.decode("utf-8", errors="replace")
    if len(t) > MAX_OUTPUT:
        t = t[:MAX_OUTPUT] + f"\n…（输出过长已截断，共 {len(t)} 字符）"
    return t


def _run_once(code: str, lang: str, stdin: str = "", timeout: float = DEFAULT_TIMEOUT) -> dict:
    lang = _norm_lang(lang)
    tmp = tempfile.mkdtemp(prefix="quizrun_")
    started = time.time()
    try:
        if lang == "python":
            exe = _python_exe()
            fname = "main.py"
            cmd = [exe, "-I", "-B", os.path.join(tmp, fname)]
        else:
            exe = _node_exe()
            fname = "main.js"
            cmd = [exe, "--no-warnings", os.path.join(tmp, fname)]
        fpath = os.path.join(tmp, fname)
        with open(fpath, "w", encoding="utf-8", newline="\n") as f:
            f.write(code or "")

        out_path = os.path.join(tmp, "_out.txt")
        err_path = os.path.join(tmp, "_err.txt")
        flags = 0
        if os.name == "nt":
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        timed_out = False
        try:
            with open(out_path, "wb") as fo, open(err_path, "wb") as fe:
                p = subprocess.Popen(
                    cmd, cwd=tmp, stdin=subprocess.PIPE, stdout=fo, stderr=fe,
                    env=_child_env(), creationflags=flags,
                )
                try:
                    p.communicate((stdin or "").encode("utf-8"), timeout=timeout)
                except subprocess.TimeoutExpired:
                    timed_out = True
                    try:
                        p.kill()
                    except Exception:
                        pass
                    try:
                        p.communicate(timeout=2)
                    except Exception:
                        pass
                exit_code = p.returncode
        except OSError as e:
            raise RunnerError(f"启动解释器失败：{e}")

        def read(pth: str) -> bytes:
            try:
                with open(pth, "rb") as fh:
                    return fh.read(MAX_OUTPUT + 4096)
            except Exception:
                return b""

        stdout = _trim(read(out_path))
        stderr = _trim(read(err_path))
        if timed_out:
            stderr = (stderr + "\n" if stderr else "") + f"运行超时（超过 {timeout:g} 秒），已终止"
        return {
            "lang": lang,
            "stdout": stdout,
            "stderr": stderr,
            "exit_code": exit_code,
            "timed_out": timed_out,
            "elapsed_ms": int((time.time() - started) * 1000),
            "ok": (not timed_out) and exit_code == 0,
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def run_code(payload: dict) -> dict:
    """直接跑一段代码：{code, lang, stdin?, timeout?}"""
    code = payload.get("code") or ""
    lang = payload.get("lang") or "python"
    stdin = payload.get("stdin") or ""
    timeout = min(max(float(payload.get("timeout") or DEFAULT_TIMEOUT), 0.5), 30.0)
    return _run_once(code, lang, stdin, timeout)


def _cmp(a: str, b: str) -> bool:
    def norm(s: str) -> str:
        return "\n".join(line.rstrip() for line in (s or "").replace("\r\n", "\n").split("\n")).strip()
    return norm(a) == norm(b)


def run_tests(code: str, lang: str, tests: list, timeout: float = DEFAULT_TIMEOUT) -> dict:
    """按测试用例逐个真的跑，返回逐条结果和是否全过。"""
    results = []
    passed = 0
    for i, t in enumerate(tests or []):
        stdin = (t.get("stdin") or "") if isinstance(t, dict) else ""
        expected = (t.get("expected") or "") if isinstance(t, dict) else ""
        try:
            r = _run_once(code, lang, stdin, timeout)
        except RunnerError as e:
            r = {"lang": lang, "stdout": "", "stderr": str(e), "exit_code": -1,
                 "timed_out": False, "elapsed_ms": 0, "ok": False}
        ok = bool(r["ok"]) and not r["timed_out"] and _cmp(r["stdout"], expected)
        if ok:
            passed += 1
        results.append({
            "index": i + 1,
            "stdin": stdin,
            "expected": expected,
            "stdout": r["stdout"],
            "stderr": r["stderr"],
            "exit_code": r["exit_code"],
            "timed_out": r["timed_out"],
            "elapsed_ms": r["elapsed_ms"],
            "passed": ok,
        })
    total = len(tests or [])
    return {
        "results": results,
        "passed": passed,
        "total": total,
        "all_passed": total > 0 and passed == total,
    }
