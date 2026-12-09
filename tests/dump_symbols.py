# -*- coding: utf-8 -*-
"""打印几处公式 span 的字体与码位，反推 Symbol 字体的映射。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fitz  # noqa: E402

PDF = r"D:\Users\joker\Desktop\2026版大学物理习题册-下-学生版.pdf"


def main() -> None:
    doc = fitz.open(PDF)
    for pno in (0, 1):
        page = doc[pno]
        d = page.get_text("dict")
        for blk in d["blocks"]:
            if blk.get("type") != 0:
                continue
            for line in blk["lines"]:
                for sp in line["spans"]:
                    t = sp["text"]
                    if any(ch in t for ch in "¥ò∫∞Δ"):
                        print("p%d font=%-28s size=%.1f text=%r codes=%s"
                              % (pno + 1, sp["font"], sp["size"], t,
                                 [hex(ord(c)) for c in t]))
    doc.close()


if __name__ == "__main__":
    main()
