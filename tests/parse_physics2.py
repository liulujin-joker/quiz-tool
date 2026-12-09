# -*- coding: utf-8 -*-
"""跑解析并原样打印 option 结构，确认选项是真的还是打印错了。"""
import json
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


def plain(h):
    return re.sub(r"<[^>]+>", "", h or "").strip()


def main():
    blocks, src = ingest_file(PDF, MEDIA, 999, progress=lambda p, m: None)
    items, key = parse(blocks)
    print("questions:", len(items), "| types:", Counter(it.qtype for it in items))
    print("option sample raw:", json.dumps(items[0].options, ensure_ascii=False)[:300])
    print("\n--- 前 4 题 ---")
    for i, it in enumerate(items[:4], 1):
        print("[%d]" % i, it.qtype, "|", plain(it.stem)[:80])
        opts = it.options or []
        if opts and isinstance(opts[0], dict):
            for o in opts[:4]:
                print("     %s. %s" % (o.get("key"), plain(o.get("text"))[:60]))
        elif opts:
            print("     raw:", opts[:2])
    print("\n--- 积分题 7 ---")
    print(items[6].stem[:300])


if __name__ == "__main__":
    main()
