"""HTML 清洗与图片重写。"""
from __future__ import annotations

import os
import re
import shutil
import uuid

from bs4 import BeautifulSoup

from .blocks import Block, html_to_text

KEEP_TAGS = {
    "p", "br", "strong", "b", "em", "i", "u", "s", "sub", "sup", "span",
    "img", "math", "mrow", "mi", "mo", "mn", "msup", "msub", "msubsup",
    "mfrac", "msqrt", "mroot", "mtable", "mtr", "mtd", "mtext", "mspace", "ms",
    "munder", "mover", "munderover", "mstyle", "mpadded", "mphantom",
    "menclose", "mmultiscripts", "mtable", "semantics", "annotation",
    "table", "thead", "tbody", "tr", "td", "th", "ul", "ol", "li",
    "code", "pre", "mark", "del", "ins", "a", "label", "font",
}


def clean_html(html: str) -> str:
    """去掉 class/style 噪音与脚本，保留语义标签。"""
    if not html:
        return ""
    soup = BeautifulSoup(html, "lxml")
    for bad in soup.find_all(["script", "style", "meta", "link", "annotation", "annotation-xml"]):
        bad.decompose()
    for el in soup.find_all(True):
        attrs = dict(el.attrs)
        keep = {}
        if el.name == "img":
            keep["src"] = attrs.get("src", "")
            keep["alt"] = attrs.get("alt", "")
            for k in ("width", "height"):
                if k in attrs:
                    keep[k] = attrs[k]
        elif el.name == "a":
            if attrs.get("href"):
                keep["href"] = attrs["href"]
        elif el.name == "math":
            for k, v in attrs.items():
                if k in ("display", "xmlns"):
                    keep[k] = v
        elif el.name in ("td", "th"):
            for k in ("colspan", "rowspan"):
                if k in attrs:
                    keep[k] = attrs[k]
        el.attrs = keep
    body = soup.body or soup
    # 行内公式：段落里还有别的字时不要按块级显示，否则会另起一行
    for m in soup.find_all("math"):
        if m.get("display") != "block":
            continue
        parent = m.parent
        if parent is None or parent.name != "p":
            continue
        own = html_to_text(str(m)).strip()
        whole = html_to_text(str(parent)).strip()
        if whole and own and whole != own:
            m["display"] = "inline"
    out = "".join(str(c) for c in body.children)
    return out.strip()


def rewrite_images(html: str, src_base: str, media_dir: str, paper_id: int) -> str:
    """把 <img src> 指向本地媒体目录，并复制文件。"""
    if "<img" not in (html or ""):
        return html
    soup = BeautifulSoup(html, "lxml")
    target_dir = os.path.join(media_dir, str(paper_id))
    os.makedirs(target_dir, exist_ok=True)
    for img in soup.find_all("img"):
        src = img.get("src", "")
        if not src:
            img.decompose()
            continue
        path = src if os.path.isabs(src) else os.path.normpath(os.path.join(src_base, src))
        if not os.path.exists(path):
            img.decompose()
            continue
        ext = os.path.splitext(path)[1].lower() or ".png"
        name = f"{uuid.uuid4().hex[:12]}{ext}"
        shutil.copyfile(path, os.path.join(target_dir, name))
        img["src"] = f"/media/{paper_id}/{name}"
    body = soup.body or soup
    return "".join(str(c) for c in body.children).strip()


def iter_body_blocks(soup) -> list:
    """把 body 展平成有序块（p / table / img）。"""
    out = []

    def walk(node):
        for child in list(node.children):
            name = getattr(child, "name", None)
            if name is None:
                continue
            if name in ("h1", "h2", "h3", "h4", "h5", "h6", "p", "div", "section", "li"):
                if child.find(["table"], recursive=False) and name == "div":
                    walk(child)
                    continue
                out.append(child)
            elif name == "table":
                out.append(child)
            elif name == "img":
                wrap = soup.new_tag("p")
                wrap.append(child.extract())
                out.append(wrap)
            elif name in ("ul", "ol"):
                for li in child.find_all("li", recursive=False):
                    out.append(li)
            else:
                if child.find(["p", "table", "img", "div"], recursive=True):
                    walk(child)

    body = soup.body or soup
    walk(body)
    return out


def table_looks_like_options(table) -> bool:
    """2x2 / 1x4 排版的选项表格。"""
    cells = [td.get_text(" ", strip=True) for td in table.find_all(["td", "th"])]
    cells = [c for c in cells if c]
    if not (2 <= len(cells) <= 8):
        return False
    hits = sum(1 for c in cells if re.match(r"^\s*[A-Ha-h]\s*[.、．)）]", c))
    return hits >= max(2, len(cells) - 1)


def split_on_br(el) -> list[str]:
    """一个段落里用软换行(<br>)塞了多行时拆开。

    真实文档里很常见：整个大题连题干带选项被粘在一两个段落里（Word 的
    Shift+Enter 软换行），不拆就会被当成一大块，题目全丢。
    """
    parts: list[str] = []
    buf: list[str] = []

    def flush():
        html = "".join(buf).strip()
        buf.clear()
        if html and html_to_text(html) or (html and "<img" in html):
            parts.append(html)

    for child in list(el.children):
        if getattr(child, "name", None) == "br":
            flush()
            continue
        buf.append(str(child))
    flush()
    return parts


def blocks_from_html(html: str) -> list[Block]:
    soup = BeautifulSoup(html, "lxml")
    blocks = []
    for el in iter_body_blocks(soup):
        if el.name == "table":
            if table_looks_like_options(el):
                for td in el.find_all(["td", "th"]):
                    h = clean_html(str(td))
                    if not html_to_text(h):
                        continue
                    blocks.append(Block("para", f"<p>{h}</p>", html_to_text(h)))
            else:
                h = clean_html(str(el))
                blocks.append(Block("table", h, html_to_text(h)))
            continue
        lines = split_on_br(el) or [str(el)]
        for line in lines:
            h = clean_html(line)
            txt = html_to_text(h)
            if not txt and "<img" not in h:
                continue
            blocks.append(Block("para", h, txt))
    return blocks
