"""解析中间表示：统一的文档块。

docx / PDF / OCR 三条链路最终都产出 list[Block]，
交给 parser 做题目切分。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class Block:
    kind: str = "para"          # para | table | image
    html: str = ""              # 展示用 HTML（含 <img>、MathML、<sub>/<sup>）
    text: str = ""              # 纯文本，供正则判断
    page: int = 0               # PDF 页码，docx 为 0
    meta: dict = field(default_factory=dict)


_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"[ \t\u00a0\u3000]+")


def html_to_text(html: str) -> str:
    """把 HTML 转成用于规则判断的纯文本（保留换行语义）。"""
    s = html or ""
    # MathML：去掉 TeX 注解（否则文本会重复一遍），保留 m:t 里的字面内容
    s = re.sub(r"(?is)<annotation\b[^>]*>.*?</annotation>", "", s)
    s = re.sub(r"(?i)<br\s*/?>", "\n", s)
    s = re.sub(r"(?i)</p>", "\n", s)
    s = _TAG_RE.sub("", s)
    s = s.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    s = s.replace("&quot;", '"').replace("&#39;", "'")
    return s.strip()


def norm_space(text: str) -> str:
    return _WS_RE.sub(" ", (text or "").replace("\r", "")).strip()
