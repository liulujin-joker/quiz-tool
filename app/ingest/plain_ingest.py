"""纯文本 / Markdown 题库（便于手工快速建库、以及作为对照基准）。"""
from __future__ import annotations

import html as html_lib

from .blocks import Block


def ingest_text(path: str, progress=None) -> tuple[list[Block], str]:
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        raw = f.read()
    blocks = []
    for line in raw.splitlines():
        s = line.rstrip()
        if not s.strip():
            continue
        blocks.append(Block("para", f"<p>{html_lib.escape(s.strip())}</p>", s.strip()))
    if progress:
        progress(60, f"读取 {len(blocks)} 行文本")
    return blocks, "text"
