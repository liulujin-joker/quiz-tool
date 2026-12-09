r"""按 baseline 聚类重排 span：修「公式被拆成多行」和「上下标丢失」。

PyMuPDF 的 dict 输出里，一个视觉行常被拆成多个 line/block（公式字模逐个定位），
直接按 block 顺序拼就会把 v_p 拼成「p 换行 v」。这里改成：
1) 把整页的 span 全收集起来；
2) 按基线 y 聚类（容差随字号自适应）；
3) 类内按 x 排序拼接；
4) 用整行的主字号/主基线判断上下标，输出 <sup>/<sub>；
5) Symbol 字体的私用区字符（\uf0xx）按 Adobe Symbol 编码还原成希腊字母与运算符。
"""
from __future__ import annotations

import html as html_lib
import re

# Adobe Symbol 编码里 0x20-0x7E 与 Unicode 的差异（只列常见的希腊字母与运算符）
SYMBOL_MAP = {
    0x22: "\u2200", 0x24: "\u2203", 0x27: "\u220b", 0x2A: "\u2217", 0x2D: "\u2212",
    0x40: "\u2245", 0x5C: "\u2234", 0x5E: "\u22a5", 0x5F: "\u203e", 0x7E: "\u223c",
    0x41: "\u0391", 0x42: "\u0392", 0x43: "\u03a7", 0x44: "\u0394", 0x45: "\u0395",
    0x46: "\u03a6", 0x47: "\u0393", 0x48: "\u0397", 0x49: "\u0399", 0x4A: "\u03d1",
    0x4B: "\u039a", 0x4C: "\u039b", 0x4D: "\u039c", 0x4E: "\u039d", 0x4F: "\u039f",
    0x50: "\u03a0", 0x51: "\u0398", 0x52: "\u03a1", 0x53: "\u03a3", 0x54: "\u03a4",
    0x55: "\u03a5", 0x56: "\u03c2", 0x57: "\u03a9", 0x58: "\u039e", 0x59: "\u03a8",
    0x5A: "\u0396",
    0x61: "\u03b1", 0x62: "\u03b2", 0x63: "\u03c7", 0x64: "\u03b4", 0x65: "\u03b5",
    0x66: "\u03c6", 0x67: "\u03b3", 0x68: "\u03b7", 0x69: "\u03b9", 0x6A: "\u03d5",
    0x6B: "\u03ba", 0x6C: "\u03bb", 0x6D: "\u03bc", 0x6E: "\u03bd", 0x6F: "\u03bf",
    0x70: "\u03c0", 0x71: "\u03b8", 0x72: "\u03c1", 0x73: "\u03c3", 0x74: "\u03c4",
    0x75: "\u03c5", 0x76: "\u03d6", 0x77: "\u03c9", 0x78: "\u03be", 0x79: "\u03c8",
    0x7A: "\u03b6",
}

PUA_RE = re.compile(r"[\ue000-\uf8ff]")

# Adobe Symbol 高区（0xA0-0xFF）：∫ ∞ ± × ≤ ≥ ∂ ∑ √ ≈ ≠ …
SYMBOL_EXT = {
    0xA1: "\u03d2", 0xA2: "\u2032", 0xA3: "\u2264", 0xA4: "\u2044", 0xA5: "\u221e",
    0xA6: "\u0192", 0xAB: "\u2194", 0xAC: "\u2190", 0xAD: "\u2191", 0xAE: "\u2192",
    0xAF: "\u2193", 0xB0: "\u00b0", 0xB1: "\u00b1", 0xB2: "\u2033", 0xB3: "\u2265",
    0xB4: "\u00d7", 0xB5: "\u221d", 0xB6: "\u2202", 0xB7: "\u2022", 0xB8: "\u00f7",
    0xB9: "\u2260", 0xBA: "\u2261", 0xBB: "\u2248", 0xBC: "\u2026", 0xBD: "|",
    0xBE: "\u2014", 0xBF: "\u21b5", 0xC4: "\u2297", 0xC5: "\u2295", 0xC6: "\u2205",
    0xC7: "\u2229", 0xC8: "\u222a", 0xC9: "\u2283", 0xCA: "\u2287", 0xCB: "\u2284",
    0xCC: "\u2282", 0xCD: "\u2286", 0xCE: "\u2208", 0xCF: "\u2209", 0xD0: "\u2220",
    0xD1: "\u2207", 0xD5: "\u220f", 0xD6: "\u221a", 0xD7: "\u22c5", 0xD8: "\u00ac",
    0xD9: "\u2227", 0xDA: "\u2228", 0xDB: "\u21d4", 0xDC: "\u21d0", 0xDD: "\u21d1",
    0xDE: "\u21d2", 0xDF: "\u21d3", 0xE1: "\u2329", 0xE5: "\u2211", 0xF1: "\u232a",
    0xF2: "\u222b", 0xF3: "\u2320", 0xF5: "\u2321",
}



def fix_symbol_chars(text: str, font_name: str = "") -> str:
    """把 Symbol 字体映射出来的私用区字符还原成真正符号。"""
    if not text or not PUA_RE.search(text):
        return text
    out = []
    for ch in text:
        cp = ord(ch)
        if 0xE000 <= cp <= 0xF8FF:
            base = cp - 0xF000
            if base in SYMBOL_MAP:
                out.append(SYMBOL_MAP[base])
            elif base in SYMBOL_EXT:
                out.append(SYMBOL_EXT[base])
            elif 0x20 <= base <= 0x7E:
                out.append(chr(base))
            else:
                out.append(" ")
        elif "symbol" in (font_name or "").lower() and cp in SYMBOL_EXT:
            # 少数 PDF 不走私用区，直接把 Symbol 码当 Latin-1 输出
            out.append(SYMBOL_EXT[cp])
        else:
            out.append(ch)
    return "".join(out)


def _dominant(values: list[float], weight: list[int] | None = None) -> float:
    """加权中位数；没有权重就取中位数。"""
    if not values:
        return 0.0
    pairs = sorted(zip(values, weight or [1] * len(values)), key=lambda p: p[0])
    total = sum(w for _, w in pairs)
    if total <= 0:
        return pairs[len(pairs) // 2][0]
    acc = 0
    for v, w in pairs:
        acc += w
        if acc * 2 >= total:
            return v
    return pairs[-1][0]


def collect_spans(page, d: dict | None = None) -> list[dict]:
    """取出整页所有文字 span，带上基线、字号、字体。d 传已解析好的 dict 可省一次解析。"""
    spans: list[dict] = []
    if d is None:
        d = page.get_text("dict")
    for blk in d.get("blocks", []):
        if blk.get("type") != 0:
            continue
        for line in blk.get("lines", []):
            for sp in line.get("spans", []):
                txt = sp.get("text", "")
                if not txt or not txt.strip():
                    continue
                font = sp.get("font", "") or ""
                txt = fix_symbol_chars(txt, font)
                if not txt:
                    continue
                origin = sp.get("origin") or (0, 0)
                bbox = sp.get("bbox") or (0, 0, 0, 0)
                spans.append({
                    "text": txt,
                    "x": float(bbox[0]),
                    "y": float(origin[1]),
                    "size": float(sp.get("size", 0) or 0),
                    "font": font,
                })
    return spans


def cluster_lines(spans: list[dict]) -> list[dict]:
    """按基线把 span 聚成视觉行，行内按 x 排序。"""
    if not spans:
        return []
    med = _dominant([s["size"] for s in spans], [len(s["text"]) for s in spans])
    tol = max(2.0, med * 0.45)

    ordered = sorted(spans, key=lambda s: (s["y"], s["x"]))
    groups: list[list[dict]] = []
    for sp in ordered:
        placed = False
        # 只跟最近的几个簇比，避免连锁合并
        for g in reversed(groups[-6:]):
            gy = sum(item["y"] for item in g) / len(g)
            if abs(sp["y"] - gy) <= tol:
                g.append(sp)
                placed = True
                break
        if not placed:
            groups.append([sp])

    lines = []
    for g in groups:
        g.sort(key=lambda s: s["x"])
        weights = [len(s["text"]) for s in g]
        size = _dominant([s["size"] for s in g], weights)
        base = _dominant([s["y"] for s in g], weights)
        lines.append({"spans": g, "y": min(s["y"] for s in g),
                      "x": g[0]["x"], "size": size, "base": base})
    return lines


def line_html(line: dict) -> str:
    size = line["size"] or 0
    base = line["base"] or 0
    out = []
    for sp in line["spans"]:
        t = html_lib.escape(sp["text"])
        if not t.strip():
            if out and not out[-1].endswith(" "):
                out.append(" ")
            continue
        small = size and sp["size"] and sp["size"] < size * 0.86
        up = base and sp["y"] < base - max(1.5, size * 0.20)
        down = base and sp["y"] > base + max(1.5, size * 0.16)
        if small and up:
            out.append(f"<sup>{t}</sup>")
        elif small and (down or sp["y"] > base + size * 0.10):
            out.append(f"<sub>{t}</sub>")
        else:
            out.append(t)
    text = "".join(out)
    text = re.sub(r"</(sup|sub)>\s+<", r"</\1><", text)
    return text.strip()


LIMIT_RE = re.compile(r"^[\-\u2212]?(?:\u221e|[A-Za-z0-9\u0394\u03b1-\u03c9]{1,6}(?:\s*[\/\u00b7]\s*[A-Za-z0-9]{1,4})?)$")
INT_RE = re.compile(r"^[\u222b\u222e]")


def glue_integrals(rows: list[dict]) -> list[dict]:
    """把「上限 / ∫… / 下限」三行并成一行：∫<sup>∞</sup><sub>v0</sub>…。

    rows: [{"html": str, "text": str, ...}]，返回新列表（就地丢掉落单的极限行）。
    """
    out: list[dict] = []
    i = 0
    n = len(rows)
    while i < n:
        cur = rows[i]
        if (i + 2 < n
                and LIMIT_RE.match(cur["text"].strip())
                and INT_RE.match(rows[i + 1]["text"].strip())
                and LIMIT_RE.match(rows[i + 2]["text"].strip())
                and "\u222b" in rows[i + 1]["text"]):
            up = html_lib.escape(cur["text"].strip())
            low = html_lib.escape(rows[i + 2]["text"].strip())
            merged = dict(rows[i + 1])
            merged["html"] = merged["html"].replace(
                "\u222b", f"\u222b<sup>{up}</sup><sub>{low}</sub>", 1)
            merged["text"] = f"\u222b[{low}\u2192{up}]" + merged["text"].lstrip("\u222b")
            out.append(merged)
            i += 3
            continue
        out.append(cur)
        i += 1
    return out
