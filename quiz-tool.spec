# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包描述：onnx 无关，WebView2 + FastAPI 全量带上。

用法： python -m PyInstaller quiz-tool.spec --noconfirm
产物： dist/刷题/ （整个文件夹可压缩分发）
"""
import os
import sys

from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_dynamic_libs,
    collect_submodules,
)

block_cipher = None

# --- 静态资源：前端 + 图标 ---
datas = [
    ("app/static", "app/static"),
    ("assets", "assets"),
]
try:
    datas += collect_data_files("webview")  # WebView2 的 lib/ 与 dll
except Exception:
    pass
for extra in ("pymupdf", "pythonnet", "clr_loader", "rapidocr_onnxruntime"):
    try:
        datas += collect_data_files(extra)
    except Exception:
        pass

binaries = []
for pkg in ("webview", "clr_loader"):
    try:
        binaries += collect_dynamic_libs(pkg)
    except Exception:
        pass

hiddenimports = []
for pkg in (
    "uvicorn",
    "fastapi",
    "starlette",
    "pydantic",
    "anyio",
    "multipart",
    "webview",
    "clr_loader",
    "pythonnet",
    "clr",
    "fitz",
    "docx",
    "bs4",
    "lxml",
    "PIL",
    "sqlite3",
):
    try:
        hiddenimports += collect_submodules(pkg)
    except Exception:
        pass
# uvicorn 的动态后端靠字符串导入，补几个常见的
hiddenimports += [
    "uvicorn.logging",
    "uvicorn.loops.auto",
    "uvicorn.loops.asyncio",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan.on",
    "webview.platforms.edgechromium",
    "webview.platforms.winforms",
]

a = Analysis(
    ["run_app.py"],
    pathex=[os.path.abspath(".")],
    binaries=binaries,
    datas=datas,
    hiddenimports=sorted(set(hiddenimports)),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tests", "tkinter", "matplotlib", "pandas", "scipy",
        # 这些是本机环境里的重型 ML 库，和本应用无关，别打进来（能省 800MB+）
        "torch", "torchvision", "transformers", "polars", "pyarrow",
        "llvmlite", "numba", "sklearn", "av", "grpc", "tensorflow",
        "IPython", "jupyter", "notebook",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="QuizTool",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,          # 不要黑窗
    disable_windowed_traceback=False,
    icon="assets/app.ico",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="QuizTool",
)
