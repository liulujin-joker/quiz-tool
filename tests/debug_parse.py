# -*- coding: utf-8 -*-
"""对任意文档跑一遍解析，打印题目统计与每题首行。

用法：python tests/debug_parse.py 文件路径 [最多打印几条]
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.ingest import docx_ingest, pdf_ingest  # noqa: E402
from app.ingest.parser import parse  # noqa: E402


def main():
    path = sys.argv[1]
    limit = int(sys.argv[2]) if len(sys.argv) > 2 else 40
    import tempfile

    if path.lower().endswith(".pdf"):
        blocks = pdf_ingest.read(path)
    else:
        media = tempfile.mkdtemp(prefix="dbgmedia_")
        blocks, _ = docx_ingest.ingest_docx(path, media, 0)
    print("blocks:", len(blocks))
    items, stats = parse(blocks)
    print("stats:", {k: v for k, v in stats.items() if k != "by_type"}, stats.get("by_type"))
    print("questions:", len(items))
    for it in items[:limit]:
        stem = (it.stem or "").replace("\n", " ")[:70]
        print(f"[{it.num}] {it.qtype:5s} opts={len(it.options)} ans={it.answer[:12]!r} | {stem}")


if __name__ == "__main__":
    main()
