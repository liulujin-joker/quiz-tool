# -*- coding: utf-8 -*-
"""离线跑一遍 解析管线，打印结果。"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app.ingest import ingest_file          # noqa: E402
from app.ingest.parser import parse         # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


def run(path):
    media = os.path.join(HERE, "_media")
    os.makedirs(media, exist_ok=True)
    logs = []

    def prog(pct, msg):
        logs.append(f"{pct:>3}% {msg}")

    blocks, source = ingest_file(path, media, "test-paper", prog)
    print(f"=== {os.path.basename(path)}  source={source}  blocks={len(blocks)}")
    for b in blocks[:6]:
        print(f"  [{b.kind}] {b.text[:70]!r}")
    items, stats = parse(blocks, key_hint="")
    print("\n--- stats:", json.dumps(stats, ensure_ascii=False))
    print(f"--- items: {len(items)}\n")
    for it in items:
        print(f"[{it.num}] {it.qtype:6s} score={it.score}")
        print("  stem:", it.stem[:120])
        for o in it.options:
            print(f"    {o['key']}. {o['text'][:60]}")
        print("  ans :", it.answer)
        if it.analysis:
            print("  ana :", it.analysis[:100])
        print()
    return items


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "sample_math.docx")
    run(target)
