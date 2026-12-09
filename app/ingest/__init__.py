"""统一入口：按文件类型分派到 docx / pdf 解析链路。"""
from __future__ import annotations

import os

from .blocks import Block
from .docx_ingest import ingest_docx
from .pdf_ingest import ingest_pdf


def ingest_file(path: str, media_dir: str, paper_id: int, progress=None) -> tuple[list[Block], str]:
    ext = os.path.splitext(path)[1].lower()
    if ext == ".docx":
        return ingest_docx(path, media_dir, paper_id, progress)
    if ext == ".doc":
        raise RuntimeError("不支持 Word 97-2003 的 .doc，请用 Word 另存为 .docx 后再上传。")
    if ext == ".pdf":
        return ingest_pdf(path, media_dir, paper_id, progress)
    if ext in (".txt", ".md"):
        from .plain_ingest import ingest_text
        return ingest_text(path, progress)
    raise RuntimeError(f"不支持的文件类型：{ext}")
