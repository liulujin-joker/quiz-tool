"""PDF -> 有序块：文字版走 PyMuPDF，扫描页走 OCR。"""
from __future__ import annotations

import html as html_lib
import os
import re
import uuid

import fitz  # PyMuPDF

from .blocks import Block
from .ocr import ocr_lines

HEADER_FOOTER_RE = re.compile(
    r"^\s*(第\s*\d+\s*页(\s*[/，,]?\s*共\s*\d+\s*页)?|\d+\s*/\s*\d+|-\s*\d+\s*-|Page\s*\d+.*)\s*$",
    re.I,
)


def _span_html(span: dict, med_size: float = 0, base_y: float = 0) -> str:
    t = html_lib.escape(span.get("text", ""))
    if not t:
        return ""
    flags = int(span.get("flags", 0))
    size = float(span.get("size", 0) or 0)
    # 用小字号 + 基线上移/下移判断上下标（很多 PDF 不带 flag）
    if med_size and size and size < med_size * 0.82:
        oy = float((span.get("origin") or (0, base_y))[1])
        if base_y and oy < base_y - med_size * 0.22:
            return f"<sup>{t}</sup>"
        if base_y and oy > base_y + med_size * 0.16:
            return f"<sub>{t}</sub>"
    if flags & 1:      # superscript
        return f"<sup>{t}</sup>"
    if flags & 16:     # bold
        return f"<strong>{t}</strong>"
    return t


def _line_html(line: dict) -> str:
    spans = line.get("spans", [])
    sizes = sorted(float(s.get("size", 0) or 0) for s in spans if s.get("text", "").strip())
    med = sizes[len(sizes) // 2] if sizes else 0
    base_y = max((float((s.get("origin") or (0, 0))[1]) for s in spans), default=0)
    return "".join(_span_html(s, med, base_y) for s in spans)


def _save_image(block: dict, media_dir: str, paper_id: int) -> str | None:
    data = block.get("image")
    if not data:
        return None
    ext = block.get("ext", "png") or "png"
    if ext not in ("png", "jpg", "jpeg", "webp", "bmp", "gif"):
        ext = "png"
    target_dir = os.path.join(media_dir, str(paper_id))
    os.makedirs(target_dir, exist_ok=True)
    name = f"{uuid.uuid4().hex[:12]}.{ext}"
    path = os.path.join(target_dir, name)
    with open(path, "wb") as f:
        f.write(data)
    return f"/media/{paper_id}/{name}"


def ingest_pdf(path: str, media_dir: str, paper_id: int, progress=None) -> tuple[list[Block], str]:
    doc = fitz.open(path)
    total_pages = len(doc)
    items: list[tuple[float, float, Block]] = []
    ocr_pages = 0
    for pno in range(total_pages):
        page = doc[pno]
        if progress:
            progress(5 + int(70 * (pno + 1) / max(1, total_pages)), f"解析第 {pno + 1}/{total_pages} 页…")
        raw_text = page.get_text("text") or ""
        is_scan = len(re.sub(r"\s", "", raw_text)) < 25
        page_h = page.rect.height or 1

        if is_scan:
            ocr_pages += 1
            pix = page.get_pixmap(dpi=220)
            tmp = os.path.join(media_dir, f".ocr_{uuid.uuid4().hex}.png")
            os.makedirs(os.path.dirname(tmp), exist_ok=True)
            pix.save(tmp)
            try:
                for ln in ocr_lines(tmp):
                    if ln["y"] < page_h * 0.05 and HEADER_FOOTER_RE.match(ln["text"]):
                        continue
                    if ln["y"] > page_h * 0.95 and HEADER_FOOTER_RE.match(ln["text"]):
                        continue
                    if HEADER_FOOTER_RE.match(ln["text"]):
                        continue
                    h = f"<p>{html_lib.escape(ln['text'])}</p>"
                    items.append((ln["y"] + pno * 10000, ln["x"], Block("para", h, ln["text"], pno + 1)))
            finally:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
            continue

        d = page.get_text("dict")
        for blk in d.get("blocks", []):
            bbox = blk.get("bbox") or (0, 0, 0, 0)
            y, x = bbox[1], bbox[0]
            if blk.get("type") == 1:  # image
                src = _save_image(blk, media_dir, paper_id)
                if not src:
                    continue
                w = bbox[2] - bbox[0]
                hgt = bbox[3] - bbox[1]
                if w < 24 or hgt < 24:
                    continue
                block = Block("para", f'<p><img src="{src}" alt="配图"></p>', "", pno + 1)
                items.append((y + pno * 10000, x, block))
                continue
            # text block -> split into lines, each a separate block
            for line in blk.get("lines", []):
                lh = _line_html(line).strip()
                if not lh:
                    continue
                text = re.sub(r"<[^>]+>", "", lh).strip()
                if HEADER_FOOTER_RE.match(text):
                    continue
                lb = line.get("bbox") or (0, 0, 0, 0)
                items.append((lb[1] + pno * 10000, lb[0], Block("para", f"<p>{lh}</p>", text, pno + 1)))

    items.sort(key=lambda t: (t[0], t[1]))
    blocks = [it[2] for it in items]
    doc.close()
    source_type = "pdf-ocr" if ocr_pages and ocr_pages >= max(1, total_pages * 0.6) else "pdf-text"
    if progress:
        progress(80, f"共 {total_pages} 页，其中 {ocr_pages} 页走 OCR")
    return blocks, source_type
