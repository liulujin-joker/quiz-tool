#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""打包入口：双击 exe 就是这个文件跑起来。

单独一个文件，PyInstaller 只需要认它；
真正的窗口/服务逻辑仍在 app/desktop.py，避免和开发版行为分叉。
"""
import os
import sys

# 冻结后把「程序所在目录」当作数据根，题库/字体/图片都落在旁边的 data/ 里，
# 这样整个文件夹可以随便复制给别人，不写注册表、不碰 %APPDATA%。
if getattr(sys, "frozen", False):
    base = os.path.dirname(sys.executable)
    os.environ.setdefault("QUIZ_BASE_DIR", base)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.desktop import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
