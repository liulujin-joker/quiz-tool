# -*- coding: utf-8 -*-
"""拿真实物理习题册跑一遍解析，看题数/选项拆分/上下标。"""
import os
import re
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.ingest import ingest_file  # noqa: E402
from app.ingest.parser import parse  # noqa: E402

PDF = r"D:\Users\joker\Desktop\2026版大学物理习题册-下-学生版.pdf"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEDIA = os.path.join(ROOT, "data", "media")


def plain(h: str) -> str:
    return re.sub(r"<[^>]+>", "", h or "").strip()


def main() -> None:
    blocks, src = ingest_file(PDF, MEDIA, 999, progress=lambda p, m: None)
    print("blocks:", len(blocks), "| source:", src)
    items, key = parse(blocks)
    print("questions:", len(items), "| answer key entries:", len(key))
    print("types:", Counter(it.qtype for it in items))
    print("with options:", sum(1 for it in items if it.options))
    print("with answer:", sum(1 for it in items if (it.answer or "").strip()))
    sup = sum(len(re.findall(r"<su[bp]>", it.stem + "".join(v for _, v in (it.options or []))))
              for it in items)
    print("sup/sub tags:", sup)

    print("\n--- 前 6 题 ---")
    for i, it in enumerate(items[:6], 1):
        print("[%d] %s | %s" % (i, it.qtype, plain(it.stem)[:90]))
        for k, v in (it.options or [])[:4]:
            print("    %s. %s" % (k, plain(v)[:60]))
        print("    ans=%r" % (it.answer,))

    print("\n--- 含上下标的题（抽 8 个） ---")
    shown = 0
    for i, it in enumerate(items, 1):
        s = it.stem + "".join(v for _, v in (it.options or []))
        if "<su" in s:
            print("[%d] %s" % (i, s[:170]))
            shown += 1
            if shown >= 8:
                break


if __name__ == "__main__":
    main()
