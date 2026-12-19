# -*- coding: utf-8 -*-
"""学习库 AI 助教：基于资料的学习总结、智能问答、AI 出题。

把「AI 调理好」的重点放在：
1. 只喂给模型它需要的资料（检索 Top-K + 笔记），控制上下文预算，省钱省时；
2. 提示词强制引用来源编号 [n]、资料没写就明说、不许编造出处；
3. 输出做一次解析与校验（JSON 出题 → 逐题校验题干/选项/答案，不合格的丢掉）；
4. 总结结果缓存（study_ai_cache），同一节点不重复调用；
5. 问答保留最近几轮上下文，模型/接口走设置里的默认 provider（Ollama 本地/DeepSeek 均可）。
"""
from __future__ import annotations

import json
import re
from typing import Any, Optional

from fastapi import APIRouter, HTTPException

from . import ai, db, study
from .ingest import parser as P

router = APIRouter(prefix="/api/ai/study", tags=["study-ai"])

MAX_CTX_CHARS = 6500
MAX_NOTES_CHARS = 1800
HISTORY_TURNS = 6
HISTORY_CHARS = 900


# ------------------------------------------------------------------ 上下文
def _subtree_notes(ids: list[int], limit: int = 20) -> list[dict]:
    if not ids:
        return []
    ph = ",".join("?" * len(ids))
    rows = db.q(f"SELECT * FROM study_notes WHERE node_id IN ({ph}) ORDER BY id DESC LIMIT ?", [*ids, limit])
    return [dict(r) for r in rows]


def _ensure_indexed(nid: int) -> None:
    node = study._node(nid)
    # 教材/章节：索引所属教材（或自身）的资源；学科/方向：整棵子树
    if node["kind"] == "chapter":
        # 找所属教材
        cur = node
        tb = None
        for _ in range(8):
            pid = cur.get("parent_id")
            if not pid:
                break
            cur = study._node(pid)
            if cur["kind"] == "textbook":
                tb = cur
                break
        if tb:
            study.index_node(tb["id"], force=False)
        else:
            study.index_node(nid, force=False)
    else:
        study.index_node(nid, force=False)


def _bigrams(s: str) -> set[str]:
    s = re.sub(r"\s+", "", (s or "").lower())
    return {s[i:i + 2] for i in range(max(0, len(s) - 1))}


def _pick_chunks(chunks: list[dict], query: Optional[str], budget: int) -> list[dict]:
    if not chunks:
        return []
    if query:
        qb = _bigrams(query)
        scored = []
        for c in chunks:
            tb = _bigrams(c.get("text") or "")
            score = len(qb & tb) + 0.01 * min(len(tb), 200)
            scored.append((score, c))
        scored.sort(key=lambda x: -x[0])
        order = [c for _, c in scored]
    else:
        # 无查询：均匀抽样，覆盖整本资料
        n = len(chunks)
        order = [chunks[i] for i in sorted({int(i * n / 12) for i in range(min(12, n))})]
    out, used = [], 0
    seen = set()
    for c in order:
        if c["id"] in seen:
            continue
        t = c.get("text") or ""
        if used + len(t) > budget and out:
            continue
        out.append(c)
        seen.add(c["id"])
        used += len(t)
        if used >= budget:
            break
    return out


def _build_context(nid: int, query: Optional[str], budget: int = MAX_CTX_CHARS) -> tuple[str, list[dict], dict]:
    _ensure_indexed(nid)
    node = study._node(nid)
    ids = study.subtree_ids(nid)
    chunks = study.chunks_for_node(nid)
    picked = _pick_chunks(chunks, query, budget)
    notes = _subtree_notes(ids, limit=12)
    parts: list[str] = []
    sources: list[dict] = []
    used = 0
    for i, c in enumerate(picked, 1):
        title = c.get("source_title") or node["title"]
        loc = c.get("locator") or ""
        tag = f"【资料 {i}｜{title} · {loc}】"
        parts.append(tag + "\n" + (c.get("text") or "").strip())
        sources.append({"n": i, "title": title, "locator": loc})
        used += len(c.get("text") or "")
    n_used = 0
    note_parts = []
    for nt in notes:
        t = (nt.get("title") or "笔记") + "\n" + (nt.get("content") or "").strip()
        if n_used + len(t) > MAX_NOTES_CHARS:
            break
        n_used += len(t)
        note_parts.append(t)
        sources.append({"n": len(sources) + 1, "title": "笔记：" + (nt.get("title") or "笔记"), "locator": ""})
    ctx = ""
    if parts:
        ctx += "【学习资料】\n" + "\n\n".join(parts)
    else:
        ctx += "【学习资料】\n（该节点下还没有可检索的教材正文：用户可能未上传 PDF，或资料只有外链/视频。）\n"
    if note_parts:
        ctx += "\n\n【我的笔记】\n" + "\n\n".join(
            f"【笔记 {len(picked) + j + 1}】{t}" for j, t in enumerate(note_parts))
    meta = {"chunks_total": len(chunks), "chunks_used": len(picked), "notes_used": len(note_parts), "chars": used}
    return ctx, sources, meta


# ------------------------------------------------------------------ 提示词
SYS_ASK = """你是一位严谨、耐心的课程助教，正在辅导一名学生。
规则：
1. 优先依据用户给出的【学习资料】和【我的笔记】回答，并用 [编号] 标注引用来源（如 [1]、[2]）。
2. 资料里没有的内容，要明确说「资料中未涉及」，再用你的通用知识补充，并标注「（补充）」。
3. 不编造出处、公式或数据；不确定就直说。
4. 用中文回答，先给结论，再分步骤/分点解释；公式用 $...$ 包裹；不要啰嗦。
5. 如果学生的问题与学习无关，简短回应后把话题引回学习。"""

SYS_SUMMARY = """你是一位擅长整理知识的学习规划师。请根据【学习资料】和【我的笔记】写一份结构化学习总结。
要求：
1. 严格依据资料，引用来源用 [编号] 标注；资料没覆盖的部分不要编造。
2. 用 Markdown 输出，固定包含以下小节：
## 一句话概览
## 核心概念
## 关键公式与结论
## 易错点与提醒
## 自测 3 问（附答案要点）
3. 中文，总字数 400~900 字，条理清晰，不要寒暄。"""

SYS_QUIZ = """你是一位出题专家。请只依据【学习资料】和【我的笔记】出一组练习题，并且只输出一个 JSON 数组，不要输出任何额外文字或 Markdown 代码块。
每个元素格式：
{"qtype":"single","stem":"题干","options":[{"key":"A","text":"选项内容"}],"answer":"A","analysis":"解析","score":4}
规则：
- qtype 只能是 single(单选) / multi(多选) / judge(判断) / blank(填空) / short(简答) / calc(计算) 之一。
- single：4 个选项 A-D，answer 是 1 个大写字母；multi：4 个选项，answer 是 2~4 个大写字母（如 "ABD"）。
- judge：options 为 []，answer 只能是 "对" 或 "错"。
- blank：题干中用 ____ 表示空，answer 为简短答案（不超过 20 字）。
- short/calc：options 为 []，answer 写答案要点（不超过 120 字），analysis 写解题思路。
- 题干不要带题号；不要出与资料无关的题；不要重复；解析要说明依据。
- 如果资料不足以出够题目，宁可少出，不要编造。"""


def _provider() -> dict:
    try:
        p = ai._provider_row(None)
    except Exception as e:
        raise HTTPException(400, str(e))
    return p


def _pub(p: dict) -> dict:
    return {"name": p.get("name") or "", "model": p.get("model") or ""}


def _clean_hist(history: Any) -> list[dict]:
    out = []
    if not isinstance(history, list):
        return out
    for m in history[-HISTORY_TURNS:]:
        if not isinstance(m, dict):
            continue
        role = m.get("role")
        content = str(m.get("content") or "")
        if role not in ("user", "assistant") or not content.strip():
            continue
        out.append({"role": role, "content": content[:HISTORY_CHARS]})
    return out


# ------------------------------------------------------------------ JSON 解析
def _extract_json_array(text: str) -> Optional[list]:
    s = (text or "").strip()
    if s.startswith("```"):
        s = re.sub(r"^```[a-zA-Z]*\s*", "", s)
        s = re.sub(r"\s*```$", "", s)
    try:
        v = json.loads(s)
        if isinstance(v, list):
            return v
        if isinstance(v, dict):
            for k in ("questions", "items", "data"):
                if isinstance(v.get(k), list):
                    return v[k]
    except Exception:
        pass
    i, j = s.find("["), s.rfind("]")
    if i >= 0 and j > i:
        try:
            v = json.loads(s[i:j + 1])
            if isinstance(v, list):
                return v
        except Exception:
            pass
    return None


# ------------------------------------------------------------------ 接口
@router.get("/status")
def status(node_id: int):
    study.ensure_migrated()
    study._node(node_id)
    _ensure_indexed(node_id)
    node = study._node(node_id)
    ids = study.subtree_ids(node_id)
    ph = ",".join("?" * len(ids))
    chunks = len(study.chunks_for_node(node_id))
    notes = db.q1(f"SELECT COUNT(*) c FROM study_notes WHERE node_id IN ({ph})", ids)["c"]
    prov = db.q1("SELECT name, model FROM ai_providers ORDER BY is_default DESC, id LIMIT 1")
    has_sum = db.q1("SELECT id FROM study_ai_cache WHERE node_id=? AND kind='summary' ORDER BY id DESC LIMIT 1", (node_id,))
    return {
        "node_id": node_id, "kind": node["kind"], "title": node["title"],
        "chunks": chunks, "notes": notes,
        "has_summary": bool(has_sum),
        "provider": ({"name": prov["name"], "model": prov["model"]} if prov else None),
    }


@router.post("/ask")
def ask(payload: dict):
    study.ensure_migrated()
    node_id = int(payload.get("node_id") or 0)
    question = (payload.get("question") or "").strip()
    if not question:
        raise HTTPException(400, "问题不能为空")
    if len(question) > 2000:
        raise HTTPException(400, "问题太长")
    study._node(node_id)
    ctx, sources, meta = _build_context(node_id, question)
    hist = _clean_hist(payload.get("history"))
    messages = [{"role": "system", "content": SYS_ASK}]
    messages.extend(hist)
    messages.append({"role": "user", "content": ctx + "\n\n【我的问题】\n" + question})
    p = _provider()
    try:
        answer = ai.chat(p, messages, temperature=0.25, max_tokens=1600)
    except Exception as e:
        raise HTTPException(400, str(e))
    return {"answer": answer.strip(), "sources": sources, "provider": _pub(p), "meta": meta}


@router.post("/summary")
def summary(payload: dict):
    study.ensure_migrated()
    node_id = int(payload.get("node_id") or 0)
    force = bool(payload.get("force"))
    study._node(node_id)
    if not force:
        cached = db.q1("SELECT * FROM study_ai_cache WHERE node_id=? AND kind='summary' ORDER BY id DESC LIMIT 1",
                       (node_id,))
        if cached:
            return {"content": cached["content"], "cached": True,
                    "provider": {"name": cached["provider"] or "", "model": ""}, "sources": []}
    ctx, sources, meta = _build_context(node_id, None, budget=7000)
    node = study._node(node_id)
    messages = [
        {"role": "system", "content": SYS_SUMMARY},
        {"role": "user", "content": f"当前学习节点：{node['title']}\n\n{ctx}\n\n请写学习总结。"},
    ]
    p = _provider()
    try:
        content = ai.chat(p, messages, temperature=0.3, max_tokens=1800)
    except Exception as e:
        raise HTTPException(400, str(e))
    content = (content or "").strip()
    db.ex("INSERT INTO study_ai_cache(node_id,kind,provider,content,created_at) VALUES(?,?,?,?,?)",
          (node_id, "summary", _pub(p)["name"] + "/" + _pub(p)["model"], content, db.now()))
    return {"content": content, "cached": False, "provider": _pub(p), "sources": sources, "meta": meta}


def _valid_question(item: dict) -> Optional[dict]:
    if not isinstance(item, dict):
        return None
    qt = str(item.get("qtype") or "").strip().lower()
    if qt not in ("single", "multi", "judge", "blank", "short", "calc"):
        return None
    stem = str(item.get("stem") or "").strip()
    if len(stem) < 4:
        return None
    stem = re.sub(r"^\s*\d+\s*[\.、．]\s*", "", stem)
    opts = []
    raw_opts = item.get("options")
    if isinstance(raw_opts, dict):
        raw_opts = [{"key": k, "text": v} for k, v in raw_opts.items()]
    if isinstance(raw_opts, list):
        for i, o in enumerate(raw_opts[:8]):
            if isinstance(o, dict):
                k = str(o.get("key") or chr(65 + i)).strip().upper()[:1]
                t = str(o.get("text") or "").strip()
            else:
                k = chr(65 + i)
                t = str(o).strip()
            if t:
                opts.append({"key": k, "text": t})
    ans = str(item.get("answer") or "").strip()
    analysis = str(item.get("analysis") or "").strip()
    if qt in ("single", "multi"):
        if len(opts) < 2:
            return None
        keys = {o["key"] for o in opts}
        ans = P.normalize_answer(ans, qt)
        if not ans or any(c not in keys for c in ans):
            return None
        if qt == "single" and len(ans) != 1:
            return None
        if qt == "multi" and len(ans) < 2:
            return None
    elif qt == "judge":
        opts = []
        a = ans.lower()
        if a in ("对", "正确", "√", "t", "true", "是"):
            ans = "对"
        elif a in ("错", "错误", "×", "x", "f", "false", "否"):
            ans = "错"
        else:
            return None
    elif qt == "blank":
        opts = []
        if not ans:
            return None
    else:  # short calc
        opts = []
        if not ans:
            return None
    if qt in ("single", "multi", "judge", "blank") and not analysis:
        analysis = ""
    score = item.get("score")
    try:
        score = float(score)
    except Exception:
        score = 0
    if score <= 0 or score > 30:
        score = P.DEFAULT_SCORES.get(qt, 4.0)
    return {"qtype": qt, "stem": stem, "options": opts, "answer": ans, "analysis": analysis, "score": score}


@router.post("/quiz")
def quiz(payload: dict):
    study.ensure_migrated()
    node_id = int(payload.get("node_id") or 0)
    count = int(payload.get("count") or 5)
    count = max(1, min(count, 15))
    study._node(node_id)
    ctx, sources, meta = _build_context(node_id, None, budget=6500)
    node = study._node(node_id)
    messages = [
        {"role": "system", "content": SYS_QUIZ},
        {"role": "user", "content": f"学习内容：{node['title']}\n\n{ctx}\n\n请出 {count} 道题，只输出 JSON 数组。"},
    ]
    p = _provider()
    try:
        text = ai.chat(p, messages, temperature=0.4, max_tokens=2600)
    except Exception as e:
        raise HTTPException(400, str(e))
    arr = _extract_json_array(text)
    if arr is None:
        raise HTTPException(400, "AI 返回内容不是合法 JSON，请重试")
    valid = []
    for it in arr:
        q = _valid_question(it)
        if q:
            valid.append(q)
    if not valid:
        raise HTTPException(400, "AI 出的题全部未通过校验，请重试")

    # 落到题库：题干/卷挂到节点所属学科
    sid = study.subject_of_node(node_id)
    if not sid:
        name = node["title"]
        r = db.q1("SELECT id FROM subjects WHERE name=?", (name,))
        sid = r["id"] if r else db.ex("INSERT INTO subjects(name,note,sort,created_at) VALUES(?,?,?,?)", (name, "", 0, db.now()))
    title = payload.get("title") or ("AI 练习 · " + node["title"])
    total = round(sum(q["score"] for q in valid), 2)
    pid = db.ex(
        "INSERT INTO papers(subject_id,node_id,title,source_file,source_type,total_score,score_enabled,score_rules,meta,created_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?)",
        (sid, node_id, title[:80], "AI 出题", "quizgen", total, 0, "{}",
         json.dumps({"ai_generated": True, "node_id": node_id}, ensure_ascii=False), db.now()),
    )
    for i, q in enumerate(valid, 1):
        norm = P.normalize_answer(q["answer"], q["qtype"]) if q["qtype"] in ("single", "multi", "judge") else q["answer"]
        db.ex(
            "INSERT INTO questions(paper_id,subject_id,seq,qtype,stem,options,answer,answer_norm,analysis,score,tags,extra,material,created_at,answer_src) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (pid, sid, i, q["qtype"], q["stem"], json.dumps(q["options"], ensure_ascii=False),
             q["answer"], norm, q["analysis"], q["score"], "", "", "", db.now(), "ai-gen"),
        )
    return {
        "paper_id": pid, "title": title[:80], "question_count": len(valid), "total_score": total,
        "requested": count, "dropped": len(arr) - len(valid),
        "provider": _pub(p), "sources": sources, "meta": meta,
    }
