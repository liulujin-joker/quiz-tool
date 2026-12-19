"""题目切分引擎：把有序块切成题目，识别题型、选项、答案、解析。

设计原则
--------
* 规则优先、容错优先：切错了宁可在校对页改，也不能把整份文档切没。
* 答案三种位置都吃：题后紧跟 / 卷末答案表 / 两者混排。
* 题型靠「章节标题 + 选项有无 + 答案形态」三方投票，不靠单一特征。
* 真实题库文档多是「复制粘贴稿」：题号后不带空格、一行挤多个选项、
  选项之间没空格、答案表粘连（6.ABCD7.ABCD）、小节标题用（一）——
  这些都必须吃下来。

不做的猜测
----------
不猜分数、不猜题型以外的语义、不补被原文截断的选项（截断的原文本身就没内容）。
"""
from __future__ import annotations

import html as html_lib
import re
from dataclasses import dataclass, field
from typing import Optional

from .blocks import Block, html_to_text

# ---------------------------------------------------------------- 正则

CN_NUM = "一二三四五六七八九十"

SECTION_RE = re.compile(
    r"^\s*(?:[（(]\s*([" + CN_NUM + r"]{1,3})\s*[)）]\s*[、.．,，:：]?"
    r"|([" + CN_NUM + r"]{1,3})\s*[、.．,，]"
    r"|第\s*([" + CN_NUM + r"]{1,3})\s*(?:部分|大题|节|章|单元)\s*[、.．:：]?)\s*(.*)$"
)

TYPE_WORDS = [
    (r"单项?选择|单选", "single"),
    (r"多项?选择|不定项|多选", "multi"),
    (r"判断", "judge"),
    (r"填空", "blank"),
    (r"名词解释|概念解释|术语解释", "term"),
    (r"简答|问答|论述|辨析|分析题", "short"),
    (r"编程|代码题|程序设计|程序题|算法题|代码编写", "code"),
    (r"计算", "calc"),
    (r"案例|材料分析|综合题|阅读材料", "case"),
    (r"连线|匹配", "match"),
    (r"选择", "single"),
]

# 共用材料（阅读理解 / 材料题）：小节标题里出现这些词就进入材料收集
MATERIAL_HEAD_RE = re.compile(
    r"阅读理解|阅读短文|阅读材料|阅读题|材料分析|材料题|完形填空|短文填空|"
    r"阅读与理解|现代文阅读|文言文阅读|名著阅读|非连续性文本|阅读下面|阅读下列|"
    r"阅读以下|读下面|读下列|读以下"
)
# 材料引导句：「阅读下面的文字，完成……」/「根据材料……」/「材料一：」
MATERIAL_PROMPT_RE = re.compile(
    r"^\s*(?:阅读|读)(?:下面|下列|以下)|"
    r"^\s*根据(?:下面|下列|以下)?(?:的)?(?:材料|短文|文段|文字)|"
    r"^\s*材料\s*[一二三四五六七八九十\d]+\s*(?:[:：、.．]|$)"
)

# 题号：「1.」「1、」「1）」；不能把「1.2.3」这类分节号当题号，
# 但也不能拦「11.1938年11月」这种题干以数字开头的题
# 全角「．」后面紧跟数字（"5．0.5 与…"）是题干，不是小数；只有 ASCII "." 才按小数防误判
QNUM_RE = re.compile(r"^\s*(\d{1,3})\s*(?:[、．,，)）]\s*|\.\s*(?!\d))")

_BARE_OPT_SPACED = re.compile(r"(?<![A-Za-z0-9])([A-H])\s{2,}(?=[\u4e00-\u9fa5])")
_BARE_OPT_HEAD = re.compile(r"^([A-H])(?=[\u4e00-\u9fa5])")


def _normalize_opt_markers(text: str) -> str:
    """给缺分隔符的选项标记补一个点：'A 文化交流' / 'A百家争鸣' → 'A. 文化交流'。

    只补「行首字母」和「连续两个以上空格后的字母」，正文里的英文缩写不动。
    """
    if not text:
        return text
    t = _BARE_OPT_SPACED.sub(lambda m: m.group(1) + ". ", text)
    return _BARE_OPT_HEAD.sub(lambda m: m.group(1) + ". ", t)


OPT_START_RE = re.compile(r"^\s*[（(]?\s*([A-Ha-h])\s*[.、．)）]\s*")

# 宽松标记：字母前不是英文/数字即可（中文、空白、行首都算），能吃
# 「A.工人   B.农民 C.城市…」和「A.主要矛盾B.基本国情C.」两种写法
_OPT_MARK_LOOSE = re.compile(
    r"(?<![A-Za-z0-9])([A-H])(?:\s*[.．、]\s*|\s+(?=[《“\u4e00-\u9fa5]))"
    r"|([A-H])[．、]"            # 无空格粘连：mB．pV／(kT)
)

ANS_RE = re.compile(
    r"(?:【\s*(?:参考答案|正确答案|标准答案|答案)\s*】|\[\s*(?:参考答案|正确答案|答案)\s*\]"
    r"|(?:参考答案|正确答案|标准答案|答案)\s*[:：]|^\s*答案\s*(?=[A-Ha-h对错√×]))"
)
ANA_RE = re.compile(
    r"(?:【\s*(?:答案)?解析\s*】|\[\s*解析\s*\]|【\s*(?:分析|详解|点评|点睛)\s*】"
    r"|(?:答案解析|试题解析|解析|详解|分析)\s*[:：])"
)
KEY_HEAD_RE = re.compile(r"^\s*(?:参考答案(?:与解析)?|答案(?:与解析)?|标准答案|答案速查|参考答案及评分标准|答案要点)\s*$")

JUDGE_TRUE = {"对", "正确", "√", "✓", "T", "t", "TRUE", "True", "是", "Y", "y", "A"}
JUDGE_FALSE = {"错", "错误", "×", "✗", "x", "X", "F", "f", "FALSE", "False", "否", "N", "n", "B"}

DEFAULT_SCORES = {
    "single": 4.0, "multi": 4.0, "judge": 2.0, "blank": 3.0,
    "term": 3.0, "short": 6.0, "calc": 10.0, "code": 10.0, "case": 10.0,
    "match": 4.0, "other": 5.0,
}

QTYPE_LABEL = {
    "single": "单选题", "multi": "多选题", "judge": "判断题", "blank": "填空题",
    "term": "名词解释", "short": "简答题", "calc": "计算题", "code": "编程题",
    "case": "案例分析", "match": "连线题", "other": "其他",
}


# ---------------------------------------------------------------- 数据结构

@dataclass
class QItem:
    num: int = 0
    section: int = 0
    qtype: str = "single"
    stem: str = ""
    material: str = ""
    options: list = field(default_factory=list)   # [{"key": "A", "text": html}]
    answer: str = ""
    analysis: str = ""
    score: float = 0.0
    answered_inline: bool = False


# ---------------------------------------------------------------- 工具

def detect_type(text: str) -> Optional[str]:
    for pat, code in TYPE_WORDS:
        if re.search(pat, text):
            return code
    return None


def _split_tail_options(text: str, key: str):
    """选项行里还粘着后续选项时切开。

    '分清敌我的问题  D.分清对错的问题' -> ('分清敌我的问题', [('D', '分清对错的问题')])
    '脱离群众D消极腐败'               -> ('脱离群众', [('D', '消极腐败')])
    只认「下一个字母」，避免把正文里的英文字母误当选项。
    """
    if not text:
        return None
    rest, first, out, cur_key = text, None, [], key
    while True:
        nxt = chr(ord(cur_key) + 1)
        if nxt > "H":
            break
        pat = re.compile(
            r"(?<![A-Za-z0-9])" + nxt + r"(?:\s*[.．、]\s*|\s+)(?=\S)"
            r"|(?<![A-Za-z0-9])" + nxt + r"(?=[\u4e00-\u9fa5])"
        )
        m = pat.search(rest)
        if not m:
            break
        piece = rest[: m.start()].strip()
        if first is None:
            first = piece
        else:
            out.append((cur_key, piece))
        cur_key = nxt
        rest = rest[m.end():].strip()
    if first is None:
        return None
    out.append((cur_key, rest))
    return first, out


def split_options_loose(text: str) -> tuple[str, list[tuple[str, str]]]:
    """把一行里的选项全拆出来（含无空格粘连）。

    返回 (第一个选项标记之前的正文, [(字母, 选项正文), ...])。
    只接受从 A 开始、字母连续递增的序列，避免把正文里的 "B." 误当选项。
    """
    marks = [(m, ord(m.group(1) or m.group(2)) - 65) for m in _OPT_MARK_LOOSE.finditer(text or "")]
    if not marks:
        return (text or "").strip(), []
    seq = []
    want = 0
    for m, k in marks:
        if k == want:
            seq.append(m)
            want += 1
    if not seq:
        return (text or "").strip(), []
    head = (text or "")[: seq[0].start()]
    opts = []
    for i, m in enumerate(seq):
        end = seq[i + 1].start() if i + 1 < len(seq) else len(text or "")
        body = (text or "")[m.end():end].strip(" \t\r\n；;，,")
        opts.append(((m.group(1) or m.group(2)).upper(), body))
    return head.strip(), opts


def split_option_line(text: str) -> list[tuple[str, str]]:
    """兼容旧接口：一行里可能有多个选项。"""
    _, opts = split_options_loose(text)
    return opts


def _strip_leading_html(html: str, raw_prefix: str) -> str:
    """从块 HTML 里去掉开头的题号。"""
    if raw_prefix:
        if raw_prefix in html:
            return html.replace(raw_prefix, "", 1)
        esc = html_lib.escape(raw_prefix)
        if esc in html:
            return html.replace(esc, "", 1)
    return html


_P_ONLY_RE = re.compile(r"^\s*<p[^>]*>(.*)</p>\s*$", re.S | re.I)


def tidy_placeholders(text: str) -> str:
    """把题干末尾的空方括号占位符换成圆括号，避免出现「[]」。"""
    if not text:
        return text
    t = re.sub(r"[\[【]\s*[\]】]", "（　）", text)
    return re.sub(r"（\s+）（\s+）", "（　）", t)


def strip_single_p(html: str) -> str:
    """只有一层 <p> 包裹时剥掉，避免选项里套块级段落。"""
    m = _P_ONLY_RE.match(html or "")
    if not m:
        return html
    inner = m.group(1)
    if "<p" in inner.lower():
        return html
    return inner


def normalize_answer(ans: str, qtype: str) -> str:
    raw = (ans or "").replace("\u3000", " ").strip()
    # 主观题保留原文标点与换行，只清理尾部
    if qtype not in ("single", "multi", "judge"):
        return re.sub(r"(?:<br\s*/?>\s*)+$", "", raw).strip()
    a = raw.replace("．", ".").replace("，", ",").replace("：", ":")
    a = re.sub(r"^[\s:：.、]*", "", a)
    a = re.sub(r"[\s]+", "", a)
    a = a.strip("。.；;")
    if qtype in ("single", "multi"):
        letters = re.findall(r"[A-Ha-h]", a)
        seen, out = set(), []
        for ch in letters:
            u = ch.upper()
            if u not in seen:
                seen.add(u)
                out.append(u)
        return "".join(sorted(out))
    if qtype == "judge":
        if a in JUDGE_TRUE:
            return "对"
        if a in JUDGE_FALSE:
            return "错"
        return a
    return a


def _answer_letters(ans: str) -> str:
    return "".join(sorted({c.upper() for c in re.findall(r"[A-Ha-h]", ans or "")}))


JUDGE_OPTS = {
    frozenset({"正确", "错误"}), frozenset({"对", "错"}), frozenset({"√", "×"}),
    frozenset({"是", "否"}), frozenset({"true", "false"}),
}


def looks_like_judge_options(options: list) -> bool:
    if len(options) != 2:
        return False
    vals = {html_to_text(o["text"]).strip().lower() for o in options}
    vals = {v.strip("。.、 ") for v in vals}
    return frozenset(vals) in JUDGE_OPTS


def parse_answer_key(text: str) -> dict[int, str]:
    """解析卷末答案表。

    吃得下：'1-5 BCDAB'、'1.B  2.C'、'1 B'、'1.对 2.错'、
    粘连写法 '6.ABCD7.ABCD'，以及简答题整段答案 '9．TCP 面向连接……'。
    """
    key: dict[int, str] = {}
    if not text:
        return key
    buf = text

    # 1) 区间式：1-5 DBCAC / 1~5
    range_pat = re.compile(r"(\d{1,3})\s*[-—–~至]\s*(\d{1,3})\s*[:：.、．]?\s*([A-Ha-h对错√×]{1,20})")
    for m in range_pat.finditer(buf):
        a, b, letters = int(m.group(1)), int(m.group(2)), m.group(3)
        span = b - a + 1
        if 0 < span <= len(letters):
            for i in range(span):
                key.setdefault(a + i, letters[i].upper() if letters[i].isalpha() else letters[i])
        elif span > 0:
            for i, ch in enumerate(letters):
                key.setdefault(a + i, ch.upper() if ch.isalpha() else ch)
    buf = range_pat.sub(" ", buf)

    # 2) 配对式（带分隔符）：字母段遇数字自然截断，粘连答案也能拆
    pair_pat = re.compile(
        r"(?<![\d])(\d{1,3})\s*[.、．:：)）]\s*([A-Ha-h]{1,8}|对|错|√|×|正确|错误)"
    )
    for m in pair_pat.finditer(buf):
        num, val = int(m.group(1)), m.group(2)
        if val.isalpha():
            val = val.upper()
        elif val in ("正确",):
            val = "对"
        elif val in ("错误",):
            val = "错"
        key.setdefault(num, val)

    # 3) 配对式（空格分隔）：'1 B  2 C'
    space_pat = re.compile(r"(?<![\d])(\d{1,3})\s+([A-Ha-h]{1,8}|对|错|√|×)(?![\d])")
    for m in space_pat.finditer(buf):
        num, val = int(m.group(1)), m.group(2)
        key.setdefault(num, val.upper() if val.isalpha() else val)

    # 3.5) 首项丢了题号：'ABC   2.BD   3.ABCD'（原文档把「1.」吃掉）
    m0 = re.match(r"^\s*([A-H]{1,8}|对|错|√|×)(?=$|[\s,，;；])", buf)
    if m0 and 1 not in key:
        key[1] = m0.group(1)

    # 4) 长答式：'9．TCP 面向连接、可靠……'（简答题整段答案）
    for line in text.splitlines():
        m = re.match(r"^\s*(\d{1,3})\s*[.．、:：)）]\s*(.+)$", line)
        if not m:
            continue
        num, body = int(m.group(1)), m.group(2).strip()
        if num in key:
            continue
        if re.fullmatch(r"[A-Ha-h]{1,8}|对|错|√|×|正确|错误", body):
            continue
        key[num] = html_lib.escape(body)
    return key


_CHAPTER_HINT = re.compile(r"《[^》]{2,60}》|第\s*[" + CN_NUM + r"]{1,3}\s*(?:章|节|部分|单元)")


def _looks_like_question_line(text: str, next_text: str = "") -> bool:
    """答案区里出现「1.正规题干」说明题目又开始了。

    答案表里的长答行同样以数字开头（'9．TCP 面向连接、可靠……'），所以要看
    形态：题干通常以「：？」或空括号结尾，或者下一行就是选项。
    """
    m = QNUM_RE.match(text)
    if not m:
        return False
    rest = text[m.end():].strip()
    if len(rest) < 6:
        return False
    if re.fullmatch(r"[A-Ha-h]{1,8}|对|错|√|×|正确|错误", rest):
        return False
    # 这一行里还有「数字.+字母/判断符」的，是答案串（6.× 7.√ 8.×）
    if re.search(r"\d\s*[.、．:：]\s*(?:[A-Ha-h](?![a-z])|对|错|√|×)", rest):
        return False
    if rest[0] in "ABCDEFGH" and len(re.findall(r"\d+\s*[.、]", text)) >= 2:
        return False
    if rest.endswith(("：", ":", "？", "?", "）", ")")):
        return True
    if re.search(r"（\s*）|\(\s*\)|_{2,}|＿{2,}", rest):
        return True
    nxt = (next_text or "").strip()
    if nxt and OPT_START_RE.match(nxt):
        return True
    return False


# ---------------------------------------------------------------- 主流程

def parse(blocks: list[Block], key_hint: str = "") -> tuple[list[QItem], dict]:
    """返回 (题目列表, 统计信息)。"""
    items: list[QItem] = []
    cur: Optional[QItem] = None
    field_name = "stem"
    section_type: Optional[str] = None
    section_idx = 0
    expected: Optional[int] = None
    key_mode = False
    key_text_parts: list[str] = []
    all_key_parts: list[str] = []
    seg_start = 0
    pending_num: Optional[int] = None
    material_parts: list[str] = []
    collect_material = False
    stats = {"blocks": len(blocks), "key_mode_used": False, "sections": 0}

    def flush():
        nonlocal cur
        if cur is not None:
            cur.stem = tidy_placeholders(cur.stem).strip()
            if cur.stem or cur.options:
                items.append(cur)
        cur = None

    def apply_key(parts: list[str], start_idx: int):
        """把本节的答案表贴到本节题目上。

        题库文档通常每章/每题型各带一段「参考答案」，题号在每节从 1 重来，
        所以必须按「节」匹配，不能拿整篇的答案表一把梭。
        """
        blob = "\n".join(p for p in parts if p)
        km = parse_answer_key(blob) if blob else {}
        if not km:
            return
        for it in items[start_idx:]:
            if it.answer:
                continue
            cand = km.get(it.num)
            if cand:
                it.answer = cand

    def start_question(num: int, rest_html: str, raw_prefix: str):
        nonlocal cur, field_name, collect_material
        flush()
        cur = QItem(num=num, section=section_idx, qtype=section_type or "single")
        cur.material = "".join(material_parts).strip()
        collect_material = False
        body = _strip_leading_html(rest_html, raw_prefix)
        body = re.sub(r"^\s*<p[^>]*>\s*", "", body)
        body = re.sub(r"\s*</p>\s*$", "", body)
        body_text = html_to_text(body).strip()
        head, opts = split_options_loose(body_text)
        if len(opts) >= 2 and head:
            cur.stem += f"<p>{html_lib.escape(head)}</p>"
            cur.options = [{"key": k, "text": html_lib.escape(t)} for k, t in opts]
            field_name = "options"
            return
        if body.strip():
            cur.stem += f"<p>{body}</p>"
        field_name = "stem"

    for idx, b in enumerate(blocks):
        text = _normalize_opt_markers((b.text or "").strip())
        if not text and "<img" not in (b.html or ""):
            continue
        next_text = ""
        for nb in blocks[idx + 1: idx + 4]:
            nt = _normalize_opt_markers((nb.text or "").strip())
            if nt:
                next_text = nt
                break
        if pending_num is not None:
            pn = pending_num
            pending_num = None
            if text and len(text) >= 4 and not OPT_START_RE.match(text):
                start_question(pn, b.html, "")
                expected = pn + 1
                continue

        # ---- 答案区
        if key_mode:
            m_sec = SECTION_RE.match(text)
            if m_sec and detect_type(text) and "答案" not in text:
                apply_key(key_text_parts, seg_start)
                key_text_parts = []
                key_mode = False
            elif _CHAPTER_HINT.search(text) and "答案" not in text and len(text) < 80:
                apply_key(key_text_parts, seg_start)
                key_text_parts = []
                key_mode = False
                flush()
                section_idx += 1
                stats["sections"] += 1
                section_type = detect_type(text) or None
                expected = None
                seg_start = len(items)
                continue
            elif _looks_like_question_line(text, next_text):
                apply_key(key_text_parts, seg_start)
                key_text_parts = []
                key_mode = False
                # 落到下面正常流程（不 continue），把这行当新题
            else:
                key_text_parts.append(text)
                all_key_parts.append(text)
                continue

        # ---- 章节标题
        m = SECTION_RE.match(text)
        if m:
            tail = (m.group(4) or "").strip()
            head_all = text
            if (not tail) or detect_type(tail) or "答案" in tail or "评分" in tail or detect_type(head_all) or MATERIAL_HEAD_RE.search(text):
                flush()
                section_idx += 1
                stats["sections"] += 1
                section_type = detect_type(tail) or detect_type(head_all) or None
                expected = None
                material_parts = []
                collect_material = bool(MATERIAL_HEAD_RE.search(text)) and "答案" not in tail
                if re.search(r"(参考答案|答案)", tail) and len(tail) <= 24:
                    key_mode = True
                    key_text_parts = []
                    stats["key_mode_used"] = True
                    collect_material = False
                else:
                    seg_start = len(items)
                continue

        if KEY_HEAD_RE.match(text):
            flush()
            key_mode = True
            key_text_parts = []
            stats["key_mode_used"] = True
            material_parts = []
            collect_material = False
            continue

        # ---- 纯题型小标题（如单独一行「选择题」「阅读理解」）
        if len(text) <= 24 and not re.search(r"\d", text) and (detect_type(text) or MATERIAL_HEAD_RE.search(text)) and not OPT_START_RE.match(text):
            flush()
            section_idx += 1
            stats["sections"] += 1
            section_type = detect_type(text) or None
            expected = None
            material_parts = []
            collect_material = bool(MATERIAL_HEAD_RE.search(text))
            seg_start = len(items)
            continue

        # ---- 材料引导句：开始收集共用材料（挂到后面每一题上）
        if (not collect_material) and MATERIAL_PROMPT_RE.match(text) and not QNUM_RE.match(text):
            if cur is None or cur.answer:
                if cur is not None:
                    flush()
                material_parts = [b.html]
                collect_material = True
                continue

        # ---- 题号单独占一行（"1" 一行、题干在下一行）
        m_only = re.fullmatch(r"(\d{1,3})[.、．]?", text)
        if m_only and not OPT_START_RE.match(text):
            flush()
            pending_num = int(m_only.group(1))
            continue

        # ---- 新题目
        mq = QNUM_RE.match(text)
        if mq:
            num = int(mq.group(1))
            rest = text[mq.end():].strip()
            stemmy = bool(
                rest.endswith(("：", ":", "？", "?", "）", ")", "。", "；", ";"))
                or re.search(r"（\s*）|\(\s*\)|_{2,}|＿{2,}", rest)
            )
            opt_next = bool(next_text and OPT_START_RE.match(next_text))
            ok = False
            if expected is None:
                ok = num >= 1
            elif num == expected or num == expected + 1 or num == 1:
                ok = True
            elif expected < num <= expected + 50:
                ok = True
            elif num < expected and (stemmy or opt_next):
                # 小节标题没被识别时题号会重排（4、5、6…），照样算新题
                ok = True
            elif stemmy and opt_next:
                ok = True
            # 题干太短又没有选项，多半是答案行/页码，不当题目
            if ok and len(rest) < 5 and not _OPT_MARK_LOOSE.search(rest):
                ok = False
            # 防止把「1）」这种小问当成大题
            if ok and cur is not None and field_name in ("analysis",) and num != expected:
                ok = False
            if ok:
                raw_prefix = text[: mq.end()].strip()
                start_question(num, b.html, raw_prefix)
                expected = num + 1
                continue

        # ---- 题内标记（答案 / 解析）
        ma = ANS_RE.search(text)
        mb = ANA_RE.search(text)
        first = None
        if ma and (not mb or ma.start() <= mb.start()):
            first = ("ans", ma)
        elif mb:
            first = ("ana", mb)

        if first and cur is not None:
            kind, mk = first
            before_txt = text[: mk.start()].strip()
            after_txt = text[mk.end():].strip()
            # 标记前的正文归到当前字段
            if before_txt:
                if field_name == "options" and cur.options:
                    cur.options[-1]["text"] += f" {html_lib.escape(before_txt)}"
                elif field_name == "stem":
                    cur.stem += f"<p>{html_lib.escape(before_txt)}</p>"
                elif field_name == "analysis":
                    cur.analysis += f"<p>{html_lib.escape(before_txt)}</p>"
            # 标记后可能还带解析
            if kind == "ans":
                m2 = ANA_RE.search(after_txt)
                if m2:
                    cur.answer = after_txt[: m2.start()].strip()
                    cur.analysis += f"<p>{html_lib.escape(after_txt[m2.end():].strip())}</p>"
                    field_name = "analysis"
                else:
                    cur.answer = after_txt
                    field_name = "ans"
                cur.answered_inline = True
            else:
                cur.analysis += f"<p>{html_lib.escape(after_txt)}</p>"
                field_name = "analysis"
            continue

        # ---- 选项
        if cur is not None:
            t2 = text.lstrip("：:；;，,、。 ")
            mo = OPT_START_RE.match(t2)
            if mo:
                head, opts = split_options_loose(t2)
                if len(opts) >= 2:
                    cur.options.extend({"key": k, "text": html_lib.escape(v)} for k, v in opts)
                    if head:
                        cur.stem += f"<p>{html_lib.escape(head)}</p>"
                    field_name = "options"
                    continue
                key = mo.group(1).upper()
                # 选项字母回到 A，而当前题已收了 3 个以上选项 —— 原文下一题的题干
                # 在复制过程中丢了，只剩选项。单开一题并标注，免得两组选项糊在一起。
                if key == "A" and len(cur.options) >= 3:
                    nxt = (cur.num + 1) if cur.num else 1
                    start_question(
                        nxt,
                        "<p>（题干缺失：原文这道题只剩选项，可在校对页补题干）</p>",
                        "",
                    )
                    expected = nxt + 1
                    mo = OPT_START_RE.match(t2)
                    key = mo.group(1).upper()
                rest_txt = t2[mo.end():].strip()
                # 同一行里还挤着后续选项：'分清敌我  D.分清对错' / '脱离群众D消极腐败'
                tail = _split_tail_options(rest_txt, key)
                if tail and tail[0]:
                    first, more = tail
                    cur.options.append({"key": key, "text": html_lib.escape(first)})
                    cur.options.extend({"key": k, "text": html_lib.escape(v)} for k, v in more)
                    field_name = "options"
                    continue
                # 复制粘贴稿常见：选项行末尾粘着下一题的「题号+题干开头」
                glue = re.search(r"(\d{1,3})\s*[.．、]\s*(\S.{2,})$", rest_txt)
                if glue and next_text and OPT_START_RE.match(next_text) and len(cur.options) >= 1:
                    gnum, gtail = int(glue.group(1)), glue.group(2).strip()
                    prev_txt = rest_txt[: glue.start()].strip()
                    if expected is None or abs(gnum - expected) <= 2:
                        cur.options.append({"key": key, "text": html_lib.escape(prev_txt)})
                        field_name = "options"
                        start_question(gnum, html_lib.escape(gtail), "")
                        expected = gnum + 1
                        continue
                body_html = ""
                if "<img" in b.html or "<math" in b.html:
                    body_html = strip_single_p(_strip_leading_html(b.html, t2[: mo.end()])) or ""
                if not html_to_text(body_html).strip():
                    body_html = html_lib.escape(rest_txt)
                cur.options.append({"key": key, "text": body_html})
                field_name = "options"
                continue

        # ---- 普通续行
        if cur is not None:
            if field_name == "options" and cur.options:
                add = strip_single_p(b.html)
                add_txt = html_to_text(add)
                key = cur.options[-1]["key"]
                tail = _split_tail_options(add_txt, key) if add_txt else None
                if tail:
                    first, more = tail
                    cur.options[-1]["text"] += html_lib.escape(first)
                    cur.options.extend({"key": k, "text": html_lib.escape(v)} for k, v in more)
                else:
                    cur.options[-1]["text"] += add
            elif field_name == "ans":
                cur.answer += ("<br>" + html_lib.escape(text)) if cur.answer else html_lib.escape(text)
            elif field_name == "analysis":
                cur.analysis += b.html
            else:
                cur.stem += b.html
        elif cur is None and collect_material and (b.html or "").strip():
            material_parts.append(b.html)
        # 没有当前题时：卷首说明等直接忽略

    flush()

    # ---- 原文丢了「A.」时：题干末尾那一段其实就是 A 选项
    for it in items:
        _lift_first_option(it)

    # ---- 题干里内嵌的「答：」答案先切出来（比按节贴的答案表可信）
    for it in items:
        if not it.options:
            _split_inline_answer(it)

    # ---- 最后一个答案块 + 兜底答案表
    apply_key(key_text_parts, seg_start)
    if all_key_parts:
        apply_key(list(all_key_parts), 0)   # 剩下没答上的，按全文答案表兜一次
    if key_hint:
        hint_map = parse_answer_key(key_hint)
        for it in items:
            if not it.answer and hint_map.get(it.num):
                it.answer = hint_map[it.num]

    # ---- 题型判定 / 答案归一
    for it in items:
        it.qtype = infer_type(it)
        if it.qtype == "judge":
            it.answer = normalize_answer(it.answer, "judge")
        else:
            it.answer = normalize_answer(it.answer, it.qtype)
        it.score = DEFAULT_SCORES.get(it.qtype, 5.0)

    stats.update({
        "questions": len(items),
        "with_answer": sum(1 for i in items if i.answer),
        "with_options": sum(1 for i in items if i.options),
        "with_material": sum(1 for i in items if i.material),
        "by_type": {},
    })
    for it in items:
        stats["by_type"][it.qtype] = stats["by_type"].get(it.qtype, 0) + 1
    return items, stats


_INLINE_ANS_HTML = re.compile(
    r"(?:<p[^>]*>\s*|<br\s*/?>\s*)(?:参考答案|正确答案|标准答案|答案|答)\s*[:：]"
)


_TRAIL_PUNCT = "：:？?。；;，,、"


def _lift_first_option(it: QItem) -> None:
    """选项从 B 开始，说明原文的「A.」丢了，A 的内容被并进了题干末尾。

    例：题干「……以（）为开端，进入新民主主义革命阶段\\n戊戌变法」+ 选项 B/C/D
    → 把末段「戊戌变法」提成 A 选项。
    """
    if not it.options or it.options[0].get("key") != "B":
        return
    html = it.stem or ""
    idx = html.rfind("<p>")
    if idx <= 0:
        return
    tail_html = html[idx:]
    tail_txt = html_to_text(tail_html).strip()
    if not (2 <= len(tail_txt) <= 40):
        return
    if tail_txt[-1] in _TRAIL_PUNCT or "？" in tail_txt or "?" in tail_txt:
        return
    if re.search(r"^\s*[一二三四五六七八九十]、", tail_txt):
        return
    body = strip_single_p(tail_html) or html_lib.escape(tail_txt)
    it.options.insert(0, {"key": "A", "text": body})
    it.stem = html[:idx].strip()


def _split_inline_answer(it: QItem) -> None:
    """「简述……。\\n答：……」把答案从题干里分出来（简答题常见写法）。"""
    stem = it.stem or ""
    m = _INLINE_ANS_HTML.search(stem)
    if m:
        it.answer = stem[m.end():].strip()
        it.stem = stem[: m.start()].strip()
        return
    # 整题挤在一个 <p> 里：按纯文本切（有选项或题干里有图片时不切，避免误伤）
    if it.options or "<img" in stem:
        return
    plain = html_to_text(stem)
    mm = re.search(r"(?:参考答案|正确答案|标准答案|答案|答)\s*[:：]", plain)
    if not mm or mm.start() < 4:
        return
    head = plain[: mm.start()].strip()
    tail = plain[mm.end():].strip()
    if len(tail) < 2 or not head:
        return
    it.stem = f"<p>{html_lib.escape(head)}</p>"
    it.answer = html_lib.escape(tail)


def infer_type(it: QItem) -> str:
    stem_text = html_to_text(it.stem)
    if it.options:
        if looks_like_judge_options(it.options):
            return "judge"
        letters = _answer_letters(it.answer)
        if it.qtype == "multi":
            return "multi"
        if len(letters) > 1:
            return "multi"
        return "single"
    if it.qtype in ("judge", "blank", "term", "short", "calc", "code", "case", "match", "other"):
        # 选区标题是「判断题/填空题」，但题干明显是论述题：按内容改判，别硬套
        ans = (it.answer or "").strip()
        if it.qtype in ("judge", "blank") and ans not in JUDGE_TRUE | JUDGE_FALSE:
            has_gap = bool(re.search(r"_{2,}|＿{2,}|（\s*）|\(\s*\)", stem_text))
            if has_gap and len(ans) <= 20:
                return "blank"
            if len(ans) > 8 or stem_text.rstrip().endswith(("？", "?")) or re.search(
                r"(?:请)?答[:：]|回答|简述|论述|说明理由|试述|写出.*步骤", stem_text[-40:]
            ):
                return "short"
        return it.qtype
    ans = (it.answer or "").strip()
    if ans in JUDGE_TRUE or ans in JUDGE_FALSE:
        return "judge"
    if re.search(r"_{2,}|＿{2,}|（\s*）|\(\s*\)", stem_text):
        return "blank"
    return "short"
