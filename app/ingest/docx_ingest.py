"""Word(.docx) -> 有序块。优先 pandoc（保图片、保 OMML 公式转 MathML）。"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile

from .blocks import Block
from .htmlutil import blocks_from_html, rewrite_images

PANDOC_FALLBACKS = [
    r"C:\ProgramData\anaconda3\Library\bin\pandoc.exe",
    r"C:\Program Files\Pandoc\pandoc.exe",
]


def find_pandoc() -> str | None:
    p = shutil.which("pandoc")
    if p:
        return p
    for cand in PANDOC_FALLBACKS:
        if os.path.exists(cand):
            return cand
    return None


def ingest_docx(path: str, media_dir: str, paper_id: int, progress=None) -> tuple[list[Block], str]:
    """返回 (blocks, source_type)。"""
    if progress:
        progress(5, "调用 pandoc 转换 Word…")
    pandoc = find_pandoc()
    if not pandoc:
        raise RuntimeError("找不到 pandoc，无法解析 docx。请安装 pandoc 或改用 PDF。")

    tmp = tempfile.mkdtemp(prefix="quizdocx_")
    out_html = os.path.join(tmp, "out.html")
    media_root = os.path.join(tmp, "media_root")
    try:
        cmd = [
            pandoc, path,
            "-f", "docx",
            "-t", "html5",
            "--mathml",
            "--wrap=none",
            f"--extract-media={media_root}",
            "-o", out_html,
        ]
        proc = subprocess.run(cmd, capture_output=True, timeout=300)
        if proc.returncode != 0:
            err = proc.stderr.decode("utf-8", "ignore")[:800]
            raise RuntimeError(f"pandoc 转换失败：{err}")
        if progress:
            progress(45, "解析文档结构…")
        with open(out_html, "r", encoding="utf-8", errors="ignore") as f:
            html = f.read()

        # pandoc 把图片放在 <media_root>/media/，src 为相对 media/xxx
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html, "lxml")
        for img in soup.find_all("img"):
            src = img.get("src", "")
            if src and not src.startswith(("http://", "https://", "data:", "/")):
                img["src"] = os.path.join(media_root, src)
        html = str(soup)

        blocks = blocks_from_html(html)
        if progress:
            progress(75, "整理图片与公式…")
        for b in blocks:
            b.html = rewrite_images(b.html, media_root, media_dir, paper_id)
            # 内部绝对路径不应外泄
            b.html = b.html.replace(media_root.replace("\\", "\\\\"), "")
        return blocks, "docx"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
