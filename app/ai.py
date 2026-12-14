"""AI 接入层：只用 OpenAI 兼容协议（/chat/completions、/models）。

故意不引第三方 SDK：DeepSeek、Kimi、通义、智谱、OpenAI、本地 ollama、vLLM
全都是这一套，urllib 直接打就行，少一个依赖少一处升级地雷。
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Iterable, Iterator, Optional

from . import db
from .ingest.blocks import html_to_text

TIMEOUT = 120


class AIError(RuntimeError):
    pass


def _provider_row(pid: Optional[int]) -> dict:
    if pid:
        row = db.q1("SELECT * FROM ai_providers WHERE id=?", (pid,))
    else:
        row = db.q1("SELECT * FROM ai_providers WHERE is_default=1 ORDER BY id LIMIT 1")
        if not row:
            row = db.q1("SELECT * FROM ai_providers ORDER BY id LIMIT 1")
    if not row:
        raise AIError("还没有配置 AI 服务，先在设置页加一个（DeepSeek / Kimi / 本地 ollama 都行）")
    return dict(row)


def public_provider(p: dict) -> dict:
    """给前端看的版本：key 打码，只留末 4 位。"""
    p = dict(p)
    key = p.get("api_key") or ""
    p["has_key"] = bool(key)
    p["api_key"] = ("*" * max(0, len(key) - 4) + key[-4:]) if key else ""
    return p


def _headers(p: dict) -> dict:
    h = {"Content-Type": "application/json"}
    if p.get("api_key"):
        h["Authorization"] = "Bearer " + p["api_key"]
    return h


def _url(p: dict, path: str) -> str:
    base = (p.get("base_url") or "").rstrip("/")
    if not base:
        raise AIError("服务地址为空")
    return base + path


def list_models(p: dict) -> list[str]:
    req = urllib.request.Request(_url(p, "/models"), headers=_headers(p), method="GET")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        raise AIError(f"HTTP {e.code}：{e.read()[:200].decode('utf-8', 'ignore')}")
    except Exception as e:
        raise AIError(f"连不上 {p.get('base_url')}：{e}")
    items = data.get("data") or data.get("models") or []
    out = []
    for it in items:
        if isinstance(it, dict):
            name = it.get("id") or it.get("name")
            if name:
                out.append(name)
    return out


def _payload(p: dict, messages: list[dict], stream: bool, **kw) -> dict:
    body = {
        "model": p.get("model"),
        "messages": messages,
        "temperature": kw.get("temperature", p.get("temperature", 0.3)),
        "stream": stream,
    }
    mt = kw.get("max_tokens") or p.get("max_tokens")
    if mt:
        body["max_tokens"] = int(mt)
    return body


def chat(p: dict, messages: list[dict], **kw) -> str:
    req = urllib.request.Request(
        _url(p, "/chat/completions"),
        data=json.dumps(_payload(p, messages, False, **kw)).encode("utf-8"),
        headers=_headers(p),
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        detail = e.read()[:400].decode("utf-8", "ignore")
        raise AIError(f"HTTP {e.code}：{detail}")
    except Exception as e:
        raise AIError(f"请求失败：{e}")
    try:
        return data["choices"][0]["message"]["content"] or ""
    except Exception:
        raise AIError("返回格式不是 OpenAI 兼容格式：" + json.dumps(data)[:300])


def chat_stream(p: dict, messages: list[dict], **kw) -> Iterator[str]:
    req = urllib.request.Request(
        _url(p, "/chat/completions"),
        data=json.dumps(_payload(p, messages, True, **kw)).encode("utf-8"),
        headers=_headers(p),
        method="POST",
    )
    try:
        resp = urllib.request.urlopen(req, timeout=TIMEOUT)
    except urllib.error.HTTPError as e:
        detail = e.read()[:400].decode("utf-8", "ignore")
        raise AIError(f"HTTP {e.code}：{detail}")
    except Exception as e:
        raise AIError(f"请求失败：{e}")
    with resp:
        for raw in resp:
            line = raw.decode("utf-8", "ignore").strip()
            if not line or not line.startswith("data:"):
                continue
            chunk = line[5:].strip()
            if chunk == "[DONE]":
                break
            try:
                obj = json.loads(chunk)
            except Exception:
                continue
            choices = obj.get("choices") or []
            if not choices:
                continue
            delta = choices[0].get("delta") or {}
            piece = delta.get("content")
            if piece:
                yield piece


# ---------------- 做题相关的固定提示词 ----------------

SYS_TUTOR = (
    "你是一位耐心的学科老师，正在帮学生理解一道练习题。"
    "只讲这道题，别扩展无关知识。用简体中文，条理清楚，可用短列表。"
    "公式用 LaTeX 行内写法，例如 $E=mc^2$。"
)

SYS_GRADER = (
    "你是阅卷老师。按「参考答案」和「评分要点」给学生的答案打分。"
    "严格但讲道理：踩到要点给分，写错或漏点扣分，答非所问给 0。"
    "只输出一行 JSON，不要任何解释、不要 markdown 代码块。"
)


def answer_messages(q: dict) -> list[dict]:
    """只让模型给答案，格式卡死，方便回填。"""
    qt = q.get("qtype")
    if qt in ("single", "multi"):
        want = '只输出选项字母，多选按字母顺序连写，例如 "AC"。' if qt == "multi" else '只输出一个选项字母，例如 "B"。'
    elif qt == "judge":
        want = '只输出「对」或「错」。'
    else:
        want = "只输出答案本身（数值或短语），不要写单位解释、不要写过程。"
    prompt = (
        _q_brief(q).replace("【参考答案】", "【候选答案，可能是错的】")
        + f"\n\n请判断这道题的正确答案。{want} 答案不确定时输出 ?"
    )
    return [
        {"role": "system", "content": "你是严谨的题库校对员，只给答案，不解释。"},
        {"role": "user", "content": prompt},
    ]


SYS_SOLVER = (
    "你是学科老师，独立解题。只回答这一道题，用简体中文。"
    "第一行只写最终答案，第二行起用一两句话说明理由。"
)


def solve_messages(q: dict) -> list[dict]:
    """做题时现场让 AI 解一遍：答案与理由分开，便于展示。"""
    qt = q.get("qtype") or ""
    if qt in ("single", "multi"):
        want = "第一行只写选项字母" + ("（多选按字母顺序连写，如 ABD）" if qt == "multi" else "")
    elif qt == "judge":
        want = "第一行只写「对」或「错」"
    elif qt == "code":
        want = "第一行写「答案：」后用 ``` 代码块给出一份完整可运行的参考代码，之后用一两句话说明思路"
    elif qt == "blank":
        want = "第一行只写要填的最终结果"
    else:
        want = "第一行只写最终答案（数值或简短结论）"
    prompt = (
        _q_brief(q).replace("【参考答案】", "【候选答案，可能是错的，请独立判断】")
        + f"\n\n请独立解出这道题。{want}；第二行起用一两句话说明理由。"
    )
    return [
        {"role": "system", "content": SYS_SOLVER},
        {"role": "user", "content": prompt},
    ]


def parse_solve(text: str, qt: str) -> dict:
    """把「第一行答案 + 后续解释」拆开；模型不听话时尽量兜底。"""
    raw = (text or "").strip()
    if not raw:
        return {"answer": "", "explain": ""}
    lines = raw.splitlines()
    first = lines[0].strip()
    if qt == "code":
        m = re.search(r"```[a-zA-Z0-9_+-]*\s*\n(.*?)```", raw, re.S)
        code = (m.group(1) if m else raw).strip()
        rest = raw.replace(m.group(0), "").strip() if m else ""
        return {"answer": code[:4000], "explain": rest[:2000]}
    first_clean = re.sub(r"^(最终答案|正确答案|答案|答)\s*[:：]?\s*", "", first).strip()
    if qt in ("single", "multi"):
        m = re.search(r"[A-H]+", first_clean.upper())
        ans = m.group(0) if m else clean_answer(raw, qt)
        if qt == "multi" and ans:
            ans = "".join(sorted(set(ans)))[:4]
        else:
            ans = ans[:1]
    elif qt == "judge":
        ans = clean_answer(first_clean, qt) or clean_answer(raw, qt)
    else:
        ans = first_clean[:200] if first_clean else clean_answer(raw, qt)
        if ans in ("?", "？"):
            ans = ""
    explain = "\n".join(lines[1:]).strip()[:2000]
    return {"answer": ans.strip(), "explain": explain}


def clean_answer(text: str, qt: str) -> str:
    t = (text or "").strip().strip("`").strip()
    t = re.sub(r"^(答案|答|正确答案)\s*[:：]?\s*", "", t)
    if qt in ("single", "multi"):
        m = re.search(r"[A-H]+", t.upper())
        return m.group(0)[:4] if m else ""
    if qt == "judge":
        if re.search(r"[对√正确真]", t):
            return "对"
        if re.search(r"[错×误假]", t):
            return "错"
        return ""
    t = t.split("\n")[0].strip()
    return "" if t in ("?", "？") else t[:80]


def _q_brief(q: dict) -> str:
    lines = [f"【题型】{q.get('qtype')}", "【题干】" + html_to_text(q.get("stem") or "")]
    for o in q.get("options") or []:
        lines.append(f"{o.get('key')}. {html_to_text(o.get('text') or '')}")
    if q.get("answer"):
        lines.append("【参考答案】" + html_to_text(q.get("answer") or ""))
    if q.get("analysis"):
        lines.append("【已有解析】" + html_to_text(q.get("analysis") or ""))
    return "\n".join(lines)


def explain_messages(q: dict, style: str = "normal") -> list[dict]:
    tone = {
        "brief": "给最关键的 3 句话，别啰嗦。",
        "deep": "展开讲：这道题考什么概念、每个选项为什么对或错、易混点在哪。",
    }.get(style, "讲清正确答案的思路，别超过 300 字。")
    return [
        {"role": "system", "content": SYS_TUTOR},
        {"role": "user", "content": _q_brief(q) + f"\n\n{tone}"},
    ]


def grade_messages(q: dict, user_answer: str) -> list[dict]:
    full = float(q.get("score") or 0) or 5
    prompt = (
        _q_brief(q)
        + f"\n【学生答案】{user_answer}\n【满分】{full}\n\n"
        + '输出格式：{"score": 数字, "comment": "两三句点评，指出漏了哪个要点"}'
        + f"\nscore 必须是 0 到 {full} 之间的数字，可以带 0.5。"
    )
    return [
        {"role": "system", "content": SYS_GRADER},
        {"role": "user", "content": prompt},
    ]


def parse_grade(text: str, full: float) -> dict:
    """从模型输出里抠出 score/comment，容错到没脾气。"""
    raw = (text or "").strip()
    obj = None
    m = re.search(r"\{.*\}", raw, re.S)
    if m:
        try:
            obj = json.loads(m.group(0))
        except Exception:
            obj = None
    if obj is None:
        sm = re.search(r"(?:score|得分|评分)\s*[:：]?\s*([0-9]+(?:\.[0-9]+)?)", raw, re.I)
        cm = re.search(r"(?:comment|点评|评语|理由|说明)\s*[:：]\s*(.+)", raw, re.I | re.S)
        obj = {
            "score": float(sm.group(1)) if sm else 0,
            "comment": (cm.group(1).strip() if cm else raw[:300]),
        }
    try:
        score = float(obj.get("score") or 0)
    except Exception:
        # 模型偶尔给 "3/6" 这种写法
        mm = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*/\s*([0-9]+(?:\.[0-9]+)?)", str(obj.get("score") or ""))
        score = float(mm.group(1)) if mm else 0.0
    score = max(0.0, min(score, full))
    return {"score": round(score * 2) / 2, "comment": str(obj.get("comment") or "").strip()}


def save_note(question_id: int, kind: str, content: str, provider: str = "") -> None:
    db.ex(
        "INSERT INTO ai_notes (question_id, kind, provider, content, created_at) VALUES (?,?,?,?,?)",
        (question_id, kind, provider, content, db.now()),
    )


def latest_note(question_id: int, kind: str = "explain") -> Optional[dict]:
    row = db.q1(
        "SELECT * FROM ai_notes WHERE question_id=? AND kind=? ORDER BY id DESC LIMIT 1",
        (question_id, kind),
    )
    return dict(row) if row else None
