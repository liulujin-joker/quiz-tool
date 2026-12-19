"""题库刷题工具 —— 后端服务。"""
from __future__ import annotations

import json
import math
import os
import re
import random
import shutil
import tempfile
import threading
import urllib.parse
import uuid
from datetime import datetime
from typing import Optional

import uvicorn
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from . import db, extras, library, packs, runner, study, study_ai
from .ingest import ingest_file
from .ingest.parser import DEFAULT_SCORES, QTYPE_LABEL, parse, normalize_answer

BASE_DIR = db.BASE_DIR
STATIC_DIR = os.path.join(db.RES_DIR, "app", "static")
MEDIA_DIR = db.MEDIA_DIR

app = FastAPI(title="题库刷题工具")

# ---------------------------------------------------------------- 任务进度

JOBS: dict[str, dict] = {}
JOBS_LOCK = threading.Lock()


def job_new() -> str:
    jid = uuid.uuid4().hex[:12]
    with JOBS_LOCK:
        JOBS[jid] = {"status": "running", "pct": 0, "msg": "排队中…", "result": None, "error": None}
    return jid


def job_update(jid: str, pct: int, msg: str):
    with JOBS_LOCK:
        if jid in JOBS:
            JOBS[jid]["pct"] = max(0, min(100, pct))
            JOBS[jid]["msg"] = msg


def job_finish(jid: str, result=None, error: str = ""):
    with JOBS_LOCK:
        j = JOBS.get(jid)
        if not j:
            return
        if error:
            j["status"] = "error"
            j["error"] = error
            j["pct"] = 100
        else:
            j["status"] = "done"
            j["pct"] = 100
            j["msg"] = "完成"
            j["result"] = result


# ---------------------------------------------------------------- 序列化

def q_to_dict(row) -> dict:
    d = dict(row)
    d["options"] = db.load_json(d.get("options") or "[]", [])
    d["extra"] = db.load_json(d.get("extra") or "{}", {})
    if not isinstance(d["extra"], dict):
        d["extra"] = {}
    if d.get("qtype") == "code":
        d["extra"].setdefault("lang", "python")
        d["extra"].setdefault("tests", [])
    if d.get("qtype") == "blank":
        n = blank_count(d)
        d["extra"]["blank_n"] = n
        d["extra"]["blanks"] = split_blanks(d.get("answer") or "", n) or []
    d["type_label"] = QTYPE_LABEL.get(d.get("qtype", ""), d.get("qtype", ""))
    return d


def _cmp_key(s: str) -> str:
    """填空题比对键：忽略空白、全角标点与大小写。"""
    s = (s or "").replace("\u3000", "").replace(" ", "").replace("\t", "")
    s = s.replace("，", ",").replace("：", ":").replace("．", ".").replace("。", "")
    s = s.replace("（", "(").replace("）", ")").replace("＝", "=").replace("／", "/")
    return s.strip().lower()


_BLANK_GAP_US = re.compile(r"_{2,}|＿{2,}")
_BLANK_GAP_PAREN = re.compile(r"（\s*）|\(\s*\)")


def _html_plain(s: str) -> str:
    return re.sub(r"<[^>]+>", "", s or "").replace("&nbsp;", " ")


def blank_count(q) -> int:
    """按题干里的空位数量（____ 或 （ ））判断几空，至少 1。"""
    stem_raw = q.get("stem", "") if isinstance(q, dict) else q["stem"]
    stem = _html_plain(stem_raw)
    n = len(_BLANK_GAP_US.findall(stem))
    if n == 0:
        n = len(_BLANK_GAP_PAREN.findall(stem))
    return max(1, n)


def split_blanks(answer: str, n: int):
    """多空答案用「；」分开；段数不等时当作单个空（返回 None）。"""
    if n <= 1:
        return None
    parts = [p.strip() for p in re.split(r"[；;]", answer or "")]
    if len(parts) == n and all(parts):
        return parts
    return None


def _parse_num(s: str):
    """数字 / 分数 / 科学计数法 / 百分数 → float；不是数字返回 None。"""
    t = (s or "").strip().replace(" ", "").replace("\u3000", "")
    t = t.replace("−", "-").replace("－", "-").replace("＋", "+")
    if not t:
        return None
    pct = t.endswith("%") or t.endswith("％")
    if pct:
        t = t[:-1]
    fm = re.fullmatch(r"([+-]?(?:\d+(?:\.\d*)?|\.\d+))/([+-]?(?:\d+(?:\.\d*)?|\.\d+))", t)
    if fm:
        den = float(fm.group(2))
        if den == 0:
            return None
        v = float(fm.group(1)) / den
    else:
        mm = re.fullmatch(r"([+-]?(?:\d+(?:\.\d*)?|\.\d+))(?:[×xX*]10\^?([+-]?\d+)|[eE]([+-]?\d+))", t)
        if mm:
            v = float(mm.group(1)) * (10 ** int(mm.group(2) or mm.group(3)))
        elif re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)", t):
            v = float(t)
        else:
            return None
    return v / 100 if pct else v


def _blank_accept(user: str, answer: str) -> bool:
    """同一个空：answer 里用「|」分隔多个可接受写法；数字按容差比。"""
    u = (user or "").strip()
    if not u:
        return False
    nu = _parse_num(u)
    for alt in re.split(r"[|｜]", answer or ""):
        alt = alt.strip()
        if not alt:
            continue
        if _cmp_key(u) == _cmp_key(alt):
            return True
        if nu is not None:
            na = _parse_num(alt)
            if na is not None and math.isclose(nu, na, rel_tol=1e-6, abs_tol=1e-9):
                return True
    return False


def grade_blank(answer: str, user: str, n: int) -> float:
    """返回 0 / 0.5 / 1：多空按答对比例，全对 1，部分对 0.5，全错 0。"""
    blanks = split_blanks(answer, n)
    if blanks is None:
        return 1.0 if _blank_accept(user, answer) else 0.0
    parts = [p.strip() for p in re.split(r"[；;]", user or "")]
    ok = 0
    for i in range(n):
        u = parts[i] if i < len(parts) else ""
        if _blank_accept(u, blanks[i]):
            ok += 1
    if ok == 0:
        return 0.0
    return 1.0 if ok == n else 0.5


def paper_to_dict(row) -> dict:
    d = dict(row)
    d["score_rules"] = db.load_json(d.get("score_rules") or "{}", {})
    d["meta"] = db.load_json(d.get("meta") or "{}", {})
    cnt = db.q1("SELECT COUNT(*) c FROM questions WHERE paper_id=?", (d["id"],))
    d["question_count"] = cnt["c"] if cnt else 0
    return d


def subject_to_dict(row) -> dict:
    d = dict(row)
    p = db.q1("SELECT COUNT(*) c, COALESCE(SUM(total_score),0) s FROM papers WHERE subject_id=?", (d["id"],))
    qq = db.q1("SELECT COUNT(*) c FROM questions WHERE subject_id=?", (d["id"],))
    d["paper_count"] = p["c"] if p else 0
    d["question_count"] = qq["c"] if qq else 0
    return d


# ---------------------------------------------------------------- 科目

@app.get("/api/subjects")
def list_subjects():
    rows = db.q("SELECT * FROM subjects ORDER BY sort, id")
    return [subject_to_dict(r) for r in rows]


@app.post("/api/subjects")
def create_subject(payload: dict):
    name = (payload.get("name") or "").strip()
    if not name:
        raise HTTPException(400, "科目名不能为空")
    exists = db.q1("SELECT id FROM subjects WHERE name=?", (name,))
    if exists:
        raise HTTPException(400, "同名科目已存在")
    sid = db.ex("INSERT INTO subjects(name, note, created_at) VALUES(?,?,?)", (name, payload.get("note", ""), db.now()))
    return subject_to_dict(db.q1("SELECT * FROM subjects WHERE id=?", (sid,)))


@app.patch("/api/subjects/{sid}")
def update_subject(sid: int, payload: dict):
    row = db.q1("SELECT * FROM subjects WHERE id=?", (sid,))
    if not row:
        raise HTTPException(404, "科目不存在")
    name = (payload.get("name") or row["name"]).strip()
    note = payload.get("note", row["note"])
    db.ex("UPDATE subjects SET name=?, note=? WHERE id=?", (name, note, sid))
    return subject_to_dict(db.q1("SELECT * FROM subjects WHERE id=?", (sid,)))


@app.delete("/api/subjects/{sid}")
def delete_subject(sid: int):
    papers = db.q("SELECT id FROM papers WHERE subject_id=?", (sid,))
    for p in papers:
        shutil.rmtree(os.path.join(MEDIA_DIR, str(p["id"])), ignore_errors=True)
    db.ex("DELETE FROM subjects WHERE id=?", (sid,))
    return {"ok": True}


# ---------------------------------------------------------------- 试卷

@app.get("/api/subjects/{sid}/papers")
def list_papers(sid: int):
    rows = db.q("SELECT * FROM papers WHERE subject_id=? ORDER BY id DESC", (sid,))
    return [paper_to_dict(r) for r in rows]


@app.get("/api/papers/{pid}")
def get_paper(pid: int):
    row = db.q1("SELECT * FROM papers WHERE id=?", (pid,))
    if not row:
        raise HTTPException(404, "试卷不存在")
    d = paper_to_dict(row)
    cnt = db.q("SELECT qtype, COUNT(*) c, SUM(score) s FROM questions WHERE paper_id=? GROUP BY qtype", (pid,))
    d["type_stats"] = [
        {"qtype": c["qtype"], "label": QTYPE_LABEL.get(c["qtype"], c["qtype"]), "count": c["c"], "score": c["s"] or 0}
        for c in cnt
    ]
    return d


@app.patch("/api/papers/{pid}")
def update_paper(pid: int, payload: dict):
    row = db.q1("SELECT * FROM papers WHERE id=?", (pid,))
    if not row:
        raise HTTPException(404, "试卷不存在")
    title = payload.get("title", row["title"])
    if "node_id" in payload and payload.get("node_id") != "":
        try:
            nid = int(payload["node_id"]) if payload["node_id"] is not None else None
        except (TypeError, ValueError):
            raise HTTPException(400, "node_id 不合法")
        if nid is not None:
            study.ensure_migrated()
            try:
                study._node(nid)
            except HTTPException:
                raise HTTPException(400, "学习节点不存在")
            nsid = study.subject_of_node(nid)
            if nsid:
                db.ex("UPDATE papers SET subject_id=? WHERE id=?", (nsid, pid))
            db.ex("UPDATE papers SET node_id=? WHERE id=?", (nid, pid))
        else:
            db.ex("UPDATE papers SET node_id=NULL WHERE id=?", (pid,))
    score_enabled = int(payload.get("score_enabled", row["score_enabled"]))
    rules = payload.get("score_rules")
    if rules is not None:
        db.ex("UPDATE papers SET score_rules=? WHERE id=?", (json.dumps(rules, ensure_ascii=False), pid))
        # 按题型重设每题分值
        per_type = rules.get("per_type") or {}
        for qt, sc in per_type.items():
            try:
                db.ex("UPDATE questions SET score=? WHERE paper_id=? AND qtype=?", (float(sc), pid, qt))
            except (TypeError, ValueError):
                pass
    db.ex("UPDATE papers SET title=?, score_enabled=? WHERE id=?", (title, score_enabled, pid))
    total = db.q1("SELECT COALESCE(SUM(score),0) s FROM questions WHERE paper_id=?", (pid,))
    db.ex("UPDATE papers SET total_score=? WHERE id=?", (total["s"] or 0, pid))
    return paper_to_dict(db.q1("SELECT * FROM papers WHERE id=?", (pid,)))


@app.delete("/api/papers/{pid}")
def delete_paper(pid: int):
    db.ex("DELETE FROM papers WHERE id=?", (pid,))
    shutil.rmtree(os.path.join(MEDIA_DIR, str(pid)), ignore_errors=True)
    return {"ok": True}


# ---------------------------------------------------------------- 上传解析

@app.post("/api/upload")
async def upload(file: UploadFile = File(...), subject_id: int = Form(...), title: str = Form("")):
    if not db.q1("SELECT id FROM subjects WHERE id=?", (subject_id,)):
        raise HTTPException(400, "科目不存在")
    suffix = os.path.splitext(file.filename or "")[1].lower()
    if suffix not in (".docx", ".pdf", ".doc", ".txt", ".md"):
        raise HTTPException(400, f"不支持的文件类型 {suffix}")

    tmp_dir = tempfile.mkdtemp(prefix="quizup_")
    tmp_path = os.path.join(tmp_dir, "upload" + suffix)
    with open(tmp_path, "wb") as f:
        shutil.copyfileobj(file.file, f)
    size_mb = os.path.getsize(tmp_path) / 1024 / 1024

    paper_title = (title or "").strip() or os.path.splitext(file.filename or "未命名")[0]
    pid = db.ex(
        "INSERT INTO papers(subject_id, title, source_file, source_type, created_at) VALUES(?,?,?,?,?)",
        (subject_id, paper_title, file.filename, "", db.now()),
    )
    jid = job_new()

    def work():
        try:
            job_update(jid, 3, f"已接收 {file.filename}（{size_mb:.1f} MB）")
            blocks, stype = ingest_file(
                tmp_path, MEDIA_DIR, pid,
                progress=lambda p, m: job_update(jid, max(5, min(85, p)), m),
            )
            job_update(jid, 88, f"切分题目（{len(blocks)} 个文本块）…")
            items, stats = parse(blocks)
            if not items:
                raise RuntimeError("没有识别到题目。可能是扫描件 OCR 效果不佳，或文档不是题库格式。")

            job_update(jid, 94, f"入库 {len(items)} 道题…")
            rows = []
            for idx, it in enumerate(items, 1):
                it.score = DEFAULT_SCORES.get(it.qtype, 5.0)
                rows.append((
                    pid, subject_id, idx, it.qtype, it.stem,
                    json.dumps(it.options, ensure_ascii=False),
                    it.answer, normalize_answer(it.answer, it.qtype),
                    it.analysis, it.score, getattr(it, "material", "") or "", "", db.now(),
                ))
            db.exmany(
                "INSERT INTO questions(paper_id, subject_id, seq, qtype, stem, options, answer, answer_norm, analysis, score, material, tags, created_at)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", rows,
            )
            total = sum(r[9] for r in rows)
            per_type = {qt: DEFAULT_SCORES.get(qt, 5.0) for qt in stats["by_type"]}
            db.ex(
                "UPDATE papers SET source_type=?, total_score=?, score_rules=?, meta=? WHERE id=?",
                (stype, total,
                 json.dumps({"per_type": per_type, "multi_partial": "half"}, ensure_ascii=False),
                 json.dumps(stats, ensure_ascii=False), pid),
            )
            job_finish(jid, {"paper_id": pid, "stats": stats, "source_type": stype})
        except Exception as e:  # noqa: BLE001
            job_finish(jid, error=str(e))
            try:
                db.ex("DELETE FROM questions WHERE paper_id=?", (pid,))
                db.ex("DELETE FROM papers WHERE id=?", (pid,))
            except Exception:
                pass
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    threading.Thread(target=work, daemon=True).start()
    return {"job_id": jid, "paper_id": pid}


@app.get("/api/jobs/{jid}")
def job_status(jid: str):
    with JOBS_LOCK:
        j = JOBS.get(jid)
        if not j:
            raise HTTPException(404, "任务不存在")
        return dict(j)


# ---------------------------------------------------------------- 题目

@app.get("/api/papers/{pid}/questions")
def list_questions(pid: int):
    rows = db.q("SELECT * FROM questions WHERE paper_id=? ORDER BY seq, id", (pid,))
    return [q_to_dict(r) for r in rows]


@app.patch("/api/questions/{qid}")
def update_question(qid: int, payload: dict):
    row = db.q1("SELECT * FROM questions WHERE id=?", (qid,))
    if not row:
        raise HTTPException(404, "题目不存在")
    fields, args = [], []
    for key in ("qtype", "stem", "material", "analysis", "answer", "score", "tags"):
        if key in payload:
            fields.append(f"{key}=?")
            args.append(payload[key])
    if "options" in payload:
        fields.append("options=?")
        args.append(json.dumps(payload["options"], ensure_ascii=False))
    if "extra" in payload:
        ex = payload.get("extra")
        if isinstance(ex, str):
            try:
                ex = json.loads(ex)
            except Exception:
                ex = {}
        if not isinstance(ex, dict):
            ex = {}
        tests = []
        for t in (ex.get("tests") or [])[:50]:
            if not isinstance(t, dict):
                continue
            tests.append({"stdin": str(t.get("stdin") or ""), "expected": str(t.get("expected") or "")})
        lang = str(ex.get("lang") or "python").lower()
        if lang in ("py", "python3"):
            lang = "python"
        if lang in ("js", "node", "nodejs"):
            lang = "javascript"
        if lang not in ("python", "javascript"):
            lang = "python"
        fields.append("extra=?")
        args.append(json.dumps({"lang": lang, "tests": tests}, ensure_ascii=False))
    if "answer" in payload or "qtype" in payload:
        qt = payload.get("qtype", row["qtype"])
        ans = payload.get("answer", row["answer"])
        fields.append("answer_norm=?")
        args.append(normalize_answer(ans, qt))
    if fields:
        args.append(qid)
        db.ex(f"UPDATE questions SET {', '.join(fields)} WHERE id=?", args)
    # 同步试卷总分
    newrow = db.q1("SELECT paper_id FROM questions WHERE id=?", (qid,))
    if newrow:
        tot = db.q1("SELECT COALESCE(SUM(score),0) s FROM questions WHERE paper_id=?", (newrow["paper_id"],))
        db.ex("UPDATE papers SET total_score=? WHERE id=?", (tot["s"] or 0, newrow["paper_id"]))
    return q_to_dict(db.q1("SELECT * FROM questions WHERE id=?", (qid,)))


@app.delete("/api/questions/{qid}")
def delete_question(qid: int):
    row = db.q1("SELECT paper_id FROM questions WHERE id=?", (qid,))
    if not row:
        raise HTTPException(404, "题目不存在")
    db.ex("DELETE FROM questions WHERE id=?", (qid,))
    db.ex("DELETE FROM favorites WHERE question_id=?", (qid,))
    reseq(row["paper_id"])
    return {"ok": True}


def reseq(pid: int):
    rows = db.q("SELECT id FROM questions WHERE paper_id=? ORDER BY seq, id", (pid,))
    for i, r in enumerate(rows, 1):
        db.ex("UPDATE questions SET seq=? WHERE id=?", (i, r["id"]))


@app.post("/api/papers/{pid}/questions")
def create_question(pid: int):
    row = db.q1("SELECT subject_id FROM papers WHERE id=?", (pid,))
    if not row:
        raise HTTPException(404, "试卷不存在")
    mx = db.q1("SELECT COALESCE(MAX(seq),0) m FROM questions WHERE paper_id=?", (pid,))
    qid = db.ex(
        "INSERT INTO questions(paper_id, subject_id, seq, qtype, stem, options, answer, answer_norm, analysis, score, created_at)"
        " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (pid, row["subject_id"], (mx["m"] or 0) + 1, "single", "<p>新题目</p>", "[]", "", "", "", 4.0, db.now()),
    )
    return q_to_dict(db.q1("SELECT * FROM questions WHERE id=?", (qid,)))


@app.post("/api/papers/{pid}/reorder")
def reorder_questions(pid: int, payload: dict):
    ids = payload.get("ids") or []
    for i, qid in enumerate(ids, 1):
        db.ex("UPDATE questions SET seq=? WHERE id=? AND paper_id=?", (i, qid, pid))
    return {"ok": True}


# ---------------------------------------------------------------- 练习会话

def build_question_set(cfg: dict) -> list:
    mode = cfg.get("mode", "paper")
    subject_id = cfg.get("subject_id")
    paper_id = cfg.get("paper_id")
    qtypes = cfg.get("qtypes") or []
    count = cfg.get("count") or 0
    node_paper_ids = None
    if cfg.get("node_id"):
        study.ensure_migrated()
        try:
            node_paper_ids = study.paper_ids_for_node(int(cfg["node_id"]))
        except HTTPException:
            node_paper_ids = []

    if mode == "paper" and paper_id:
        if node_paper_ids is not None and paper_id not in node_paper_ids:
            return []
        sql, args = "SELECT * FROM questions WHERE paper_id=?", [paper_id]
        if qtypes:
            sql += f" AND qtype IN ({','.join('?' * len(qtypes))})"
            args += qtypes
        sql += " ORDER BY seq"
        rows = db.q(sql, args)
    elif mode in ("type", "random", "exam"):
        sql, args = "SELECT * FROM questions WHERE 1=1", []
        if paper_id:
            sql += " AND paper_id=?"
            args.append(paper_id)
        elif node_paper_ids is not None:
            if not node_paper_ids:
                sql += " AND 0"
            else:
                sql += f" AND paper_id IN ({','.join('?' * len(node_paper_ids))})"
                args += node_paper_ids
        if subject_id:
            sql += " AND subject_id=?"
            args.append(subject_id)
        if qtypes:
            sql += f" AND qtype IN ({','.join('?' * len(qtypes))})"
            args += qtypes
        sql += " ORDER BY id"
        rows = list(db.q(sql, args))
        # 随机抽题 / 模拟考 / 按题型：题量 > 0 时先打散再截断
        if count:
            random.shuffle(rows)
            rows = rows[:count]
    elif mode == "wrong":
        # 只取「最近一次作答仍然错」的题，答对即自动出本
        sql = """
        SELECT q.* FROM questions q WHERE q.id IN (
            SELECT a.question_id FROM attempts a
            WHERE a.id=(SELECT MAX(y.id) FROM attempts y WHERE y.question_id=a.question_id)
              AND ((a.correct IS NOT NULL AND a.correct<1) OR a.self_grade='wrong')
        )"""
        args = []
        if subject_id:
            sql += " AND q.subject_id=?"
            args.append(subject_id)
        if paper_id:
            sql += " AND q.paper_id=?"
            args.append(paper_id)
        elif node_paper_ids is not None:
            if not node_paper_ids:
                sql += " AND 0"
            else:
                sql += f" AND q.paper_id IN ({','.join('?' * len(node_paper_ids))})"
                args += node_paper_ids
        if qtypes:
            sql += f" AND q.qtype IN ({','.join('?' * len(qtypes))})"
            args += qtypes
        sql += " AND q.id NOT IN (SELECT question_id FROM attempts WHERE correct=1 AND session_id IN (SELECT id FROM sessions WHERE mode='wrong'))"
        rows = db.q(sql, args)
        if count:
            rows = list(rows)[:count]
    elif mode == "fav":
        sql = "SELECT q.* FROM questions q JOIN favorites f ON f.question_id=q.id WHERE 1=1"
        args = []
        if subject_id:
            sql += " AND q.subject_id=?"
            args.append(subject_id)
        if paper_id:
            sql += " AND q.paper_id=?"
            args.append(paper_id)
        elif node_paper_ids is not None:
            if not node_paper_ids:
                sql += " AND 0"
            else:
                sql += f" AND q.paper_id IN ({','.join('?' * len(node_paper_ids))})"
                args += node_paper_ids
        rows = db.q(sql, args)
    else:
        rows = []
    return [q_to_dict(r) for r in rows]


@app.post("/api/practice/start")
def start_practice(cfg: dict):
    qs = build_question_set(cfg)
    if not qs:
        raise HTTPException(400, "没有符合条件的题目")
    order = cfg.get("order", "seq")
    if order == "random":
        random.shuffle(qs)
    # 题量在**所有**模式都生效：0 = 全部；按「顺序」决定是取前 N 还是随机 N
    count = int(cfg.get("count") or 0)
    if count > 0:
        qs = qs[:count]
    qids = [x["id"] for x in qs]
    mode = cfg.get("mode", "paper")
    title = cfg.get("title") or {
        "paper": "整套卷", "type": "按题型", "random": "随机抽题",
        "wrong": "错题重刷", "fav": "收藏练习", "exam": "模拟考试",
    }.get(mode, "练习")
    max_score = sum(float(x.get("score") or 0) for x in qs)
    sid = db.ex(
        "INSERT INTO sessions(subject_id, paper_id, mode, title, config, qids, total, max_score, started_at)"
        " VALUES(?,?,?,?,?,?,?,?,?)",
        (cfg.get("subject_id"), cfg.get("paper_id"), mode, title,
         json.dumps(cfg, ensure_ascii=False), json.dumps(qids), len(qids), max_score, db.now()),
    )
    return {"session_id": sid, "total": len(qs), "max_score": max_score}


@app.get("/api/practice/{sid}")
def get_practice(sid: int):
    s = db.q1("SELECT * FROM sessions WHERE id=?", (sid,))
    if not s:
        raise HTTPException(404, "会话不存在")
    cfg = db.load_json(s["config"], {})
    qids = db.load_json(s["qids"], [])
    if not qids:
        return {"session": dict(s), "questions": [], "attempts": []}
    ph = ",".join("?" * len(qids))
    rows = db.q(f"SELECT * FROM questions WHERE id IN ({ph})", qids)
    by_id = {r["id"]: q_to_dict(r) for r in rows}
    questions = [by_id[i] for i in qids if i in by_id]
    atts = db.q("SELECT * FROM attempts WHERE session_id=?", (sid,))
    return {
        "session": dict(s),
        "config": cfg,
        "questions": questions,
        "attempts": [dict(a) for a in atts],
    }


@app.post("/api/practice/{sid}/answer")
def save_answer(sid: int, payload: dict):
    s = db.q1("SELECT * FROM sessions WHERE id=?", (sid,))
    if not s:
        raise HTTPException(404, "会话不存在")
    qid = int(payload["question_id"])
    qrow = db.q1("SELECT * FROM questions WHERE id=?", (qid,))
    if not qrow:
        raise HTTPException(404, "题目不存在")
    user_answer = payload.get("user_answer", "")
    correct = None
    code_result = None
    cfg = db.load_json(s["config"], {})
    reveal = cfg.get("reveal", "immediate")
    qt = qrow["qtype"]
    need_self = 0
    if qt in ("single", "multi", "judge"):
        u = normalize_answer(user_answer, qt)
        a = qrow["answer_norm"] or normalize_answer(qrow["answer"], qt)
        if not a:
            need_self = 1  # 没有标准答案：交给做题的人自己判
        elif qt == "multi":
            correct = 1 if u and set(u) == set(a) else 0
        else:
            correct = 1 if u and u == a else 0
    elif qt == "blank":
        a = qrow["answer"] or ""
        if not a.strip():
            need_self = 1
        else:
            rb = grade_blank(a, user_answer or "", blank_count(qrow))
            correct = 1 if rb >= 1 else (0.5 if rb > 0 else 0)
    elif qt == "code":
        extra = db.load_json(qrow["extra"] or "{}", {}) or {}
        tests = extra.get("tests") or []
        if tests:
            # 用文档/老师给的测试用例真跑一遍，全过才算对
            code_result = runner.run_tests(user_answer or "", extra.get("lang") or "python", tests)
            correct = 1 if code_result["all_passed"] else 0
        else:
            need_self = 1
    ex = db.q1("SELECT id FROM attempts WHERE session_id=? AND question_id=?", (sid, qid))
    if ex:
        db.ex("UPDATE attempts SET user_answer=?, correct=?, spent_ms=?, flagged=?, answered_at=? WHERE id=?",
              (user_answer, correct if reveal == "immediate" else None,
               int(payload.get("spent_ms") or 0), int(payload.get("flagged") or 0), db.now(), ex["id"]))
    else:
        db.ex(
            "INSERT INTO attempts(session_id, question_id, subject_id, user_answer, correct, spent_ms, flagged, answered_at)"
            " VALUES(?,?,?,?,?,?,?,?)",
            (sid, qid, qrow["subject_id"], user_answer, correct if reveal == "immediate" else None,
             int(payload.get("spent_ms") or 0), int(payload.get("flagged") or 0), db.now()),
        )
    return {"ok": True, "correct": correct if reveal == "immediate" else None,
            "need_self": need_self, "code_result": code_result}


@app.post("/api/practice/{sid}/self")
def self_grade(sid: int, payload: dict):
    """无标准答案的题：做题的人自己判对错，写进 self_grade。"""
    qid = int(payload["question_id"])
    grade = (payload.get("grade") or "").strip()
    if grade not in ("right", "half", "wrong", ""):
        raise HTTPException(400, "grade 只能是 right / half / wrong")
    qrow = db.q1("SELECT * FROM questions WHERE id=?", (qid,))
    if not qrow:
        raise HTTPException(404, "题目不存在")
    ex = db.q1("SELECT id FROM attempts WHERE session_id=? AND question_id=?", (sid, qid))
    if ex:
        db.ex("UPDATE attempts SET self_grade=?, answered_at=? WHERE id=?", (grade, db.now(), ex["id"]))
    else:
        db.ex(
            "INSERT INTO attempts(session_id, question_id, subject_id, user_answer, correct,"
            " self_grade, answered_at) VALUES(?,?,?,'',NULL,?,?)",
            (sid, qid, qrow["subject_id"], grade, db.now()),
        )
    cv = {"right": 1, "half": 0.5, "wrong": 0}.get(grade)
    db.ex("UPDATE attempts SET correct=? WHERE session_id=? AND question_id=?",
          (cv, sid, qid))
    return {"ok": True, "grade": grade}


def grade_all(sid: int) -> dict:
    s = db.q1("SELECT * FROM sessions WHERE id=?", (sid,))
    cfg = db.load_json(s["config"], {})
    qids = db.load_json(s["qids"], [])
    partial = db.load_json(
        (db.q1("SELECT score_rules FROM papers WHERE id=?", (s["paper_id"],)) or {"score_rules": "{}"})["score_rules"], {}
    ).get("multi_partial", "half")

    score = 0.0
    max_score = 0.0
    correct_count = 0
    objective = 0
    self_total = 0
    self_done = 0
    detail = []
    for qid in qids:
        qrow = db.q1("SELECT * FROM questions WHERE id=?", (qid,))
        if not qrow:
            continue
        att = db.q1("SELECT * FROM attempts WHERE session_id=? AND question_id=? ORDER BY id DESC", (sid, qid))
        user = att["user_answer"] if att else ""
        qt = qrow["qtype"]
        qscore = float(qrow["score"] or 0)
        max_score += qscore
        ratio = 0.0
        verdict = "unanswered"
        if qt in ("single", "multi", "judge", "blank") and (
            qrow["answer_norm"] or normalize_answer(qrow["answer"] or "", qt)
        ):
            objective += 1
            u = normalize_answer(user, qt)
            a = qrow["answer_norm"] or normalize_answer(qrow["answer"], qt)
            if not u:
                verdict = "unanswered" if not (user or "").strip() else "wrong"
            elif qt == "multi":
                us, as_ = set(u), set(a)
                if us == as_:
                    ratio, verdict = 1.0, "right"
                elif us < as_ and partial == "half":
                    ratio, verdict = 0.5, "half"
                else:
                    verdict = "wrong"
            elif qt == "blank":
                rb = grade_blank(qrow["answer"] or "", user, blank_count(qrow))
                if rb >= 1:
                    ratio, verdict = 1.0, "right"
                elif rb > 0:
                    ratio, verdict = 0.5, "half"
                else:
                    verdict = "wrong"
            else:
                if u == a:
                    ratio, verdict = 1.0, "right"
                else:
                    verdict = "wrong"
            if verdict == "right":
                correct_count += 1
        elif qt == "code" and (db.load_json(qrow["extra"] or "{}", {}) or {}).get("tests"):
            # 有测试用例的编程题：交卷时按真实运行结果判分
            objective += 1
            extra = db.load_json(qrow["extra"] or "{}", {}) or {}
            if not (user or "").strip():
                verdict = "unanswered"
            else:
                rr = runner.run_tests(user, extra.get("lang") or "python", extra.get("tests") or [])
                if rr["all_passed"]:
                    ratio, verdict = 1.0, "right"
                    correct_count += 1
                else:
                    verdict = "wrong"
        else:
            self_total += 1
            sg = (att["self_grade"] if att else "") or ""
            if sg == "right":
                ratio, verdict = 1.0, "right"
                correct_count += 1
                self_done += 1
            elif sg == "half":
                ratio, verdict = 0.5, "half"
                self_done += 1
            elif sg == "wrong":
                verdict = "wrong"
                self_done += 1
            elif user:
                verdict = "pending"
        score += qscore * ratio
        if att:
            cv = 1 if verdict == "right" else (0.5 if verdict == "half" else (0 if verdict == "wrong" else None))
            db.ex("UPDATE attempts SET correct=? WHERE id=?", (cv, att["id"]))
        detail.append({
            "question_id": qid, "seq": qrow["seq"], "qtype": qt,
            "type_label": QTYPE_LABEL.get(qt, qt), "user_answer": user,
            "answer": qrow["answer"], "verdict": verdict, "ratio": ratio, "score": qscore * ratio,
        })
    return {
        "score": round(score, 2), "max_score": round(max_score, 2),
        "correct": correct_count, "objective": objective, "total": len(qids),
        "self_total": self_total, "self_done": self_done,
        "detail": detail,
    }


@app.post("/api/practice/{sid}/submit")
def submit_practice(sid: int, payload: Optional[dict] = None):
    s = db.q1("SELECT * FROM sessions WHERE id=?", (sid,))
    if not s:
        raise HTTPException(404, "会话不存在")
    payload = payload or {}
    for item in payload.get("self_grades", []) or []:
        db.ex("UPDATE attempts SET self_grade=? WHERE session_id=? AND question_id=?",
              (item.get("grade", ""), sid, int(item["question_id"])))
    res = grade_all(sid)
    db.ex(
        "UPDATE sessions SET status='done', finished_at=?, score=?, max_score=? WHERE id=?",
        (db.now(), res["score"], res["max_score"], sid),
    )
    return res


@app.get("/api/practice/{sid}/result")
def practice_result(sid: int):
    s = db.q1("SELECT * FROM sessions WHERE id=?", (sid,))
    if not s:
        raise HTTPException(404, "会话不存在")
    qids = db.load_json(s["qids"], [])
    rows = db.q(f"SELECT * FROM questions WHERE id IN ({','.join('?' * len(qids) or '?')})", qids) if qids else []
    by_id = {r["id"]: q_to_dict(r) for r in rows}
    atts = {a["question_id"]: dict(a) for a in db.q("SELECT * FROM attempts WHERE session_id=?", (sid,))}
    items = []
    for qid in qids:
        q = by_id.get(qid)
        if not q:
            continue
        a = atts.get(qid, {})
        items.append({"question": q, "attempt": a})
    sumrow = db.q1(
        "SELECT COUNT(*) n, SUM(CASE WHEN correct=1 THEN 1 ELSE 0 END) ok,"
        " SUM(CASE WHEN correct IS NULL THEN 1 ELSE 0 END) pend,"
        " SUM(CASE WHEN self_grade IS NOT NULL AND self_grade<>'' THEN 1 ELSE 0 END) selfdone"
        " FROM attempts WHERE session_id=?",
        (sid,),
    )
    sess = dict(s)
    sess["self_total"] = int(sumrow["pend"] or 0)
    sess["self_done"] = int(sumrow["selfdone"] or 0)
    return {"session": sess, "items": items}


# ---------------------------------------------------------------- 错题 / 收藏 / 统计

@app.get("/api/wrongbook")
def wrongbook(subject_id: Optional[int] = None, limit: int = 200):
    # 以「最近一次作答」为准：最近答对了就自动出本，最近还错就留在本里
    sql = ("SELECT q.*, p.title paper_title, s.name subject_name, "
           "(SELECT COUNT(*) FROM attempts x "
           "  WHERE x.question_id=q.id AND x.correct IS NOT NULL AND x.correct<1) wrong_times, "
           "a.answered_at last_at "
           "FROM questions q JOIN attempts a ON a.question_id=q.id "
           "LEFT JOIN papers p ON p.id=q.paper_id LEFT JOIN subjects s ON s.id=q.subject_id "
           "WHERE a.id=(SELECT MAX(y.id) FROM attempts y WHERE y.question_id=q.id) "
           "  AND ((a.correct IS NOT NULL AND a.correct<1) OR a.self_grade='wrong')")
    args = []
    if subject_id:
        sql += " AND q.subject_id=?"
        args.append(subject_id)
    sql += " ORDER BY last_at DESC LIMIT ?"
    args.append(limit)
    rows = db.q(sql, args)
    out = []
    for r in rows:
        d = q_to_dict(r)
        d["wrong_times"] = r["wrong_times"]
        d["last_at"] = r["last_at"]
        out.append(d)
    return out


@app.delete("/api/wrongbook/{qid}")
def clear_wrong(qid: int):
    db.ex("UPDATE attempts SET correct=1, self_grade='' WHERE question_id=?", (qid,))
    return {"ok": True}


@app.get("/api/favorites")
def list_favorites(subject_id: Optional[int] = None):
    sql = ("SELECT q.*, p.title paper_title, s.name subject_name FROM questions q "
           "JOIN favorites f ON f.question_id=q.id "
           "LEFT JOIN papers p ON p.id=q.paper_id LEFT JOIN subjects s ON s.id=q.subject_id")
    args = []
    if subject_id:
        sql += " WHERE q.subject_id=?"
        args.append(subject_id)
    sql += " ORDER BY f.created_at DESC"
    return [q_to_dict(r) for r in db.q(sql, args)]


@app.post("/api/favorites/{qid}")
def add_favorite(qid: int):
    db.ex("INSERT OR IGNORE INTO favorites(question_id, created_at) VALUES(?,?)", (qid, db.now()))
    return {"ok": True, "fav": True}


@app.delete("/api/favorites/{qid}")
def del_favorite(qid: int):
    db.ex("DELETE FROM favorites WHERE question_id=?", (qid,))
    return {"ok": True, "fav": False}


@app.get("/api/subjects/{sid}/stats")
def subject_stats(sid: int):
    total = db.q1("SELECT COUNT(*) c FROM questions WHERE subject_id=?", (sid,))
    sessions = db.q("SELECT * FROM sessions WHERE subject_id=? AND status='done' ORDER BY id DESC LIMIT 30", (sid,))
    att = db.q("SELECT COUNT(*) c, SUM(CASE WHEN correct=1 THEN 1 ELSE 0 END) ok FROM attempts WHERE subject_id=?", (sid,))
    by_type = db.q(
        "SELECT q.qtype, COUNT(a.id) n, SUM(CASE WHEN a.correct=1 THEN 1 ELSE 0 END) ok "
        "FROM questions q LEFT JOIN attempts a ON a.question_id=q.id WHERE q.subject_id=? GROUP BY q.qtype", (sid,)
    )
    return {
        "question_count": total["c"] if total else 0,
        "sessions": [dict(s) for s in sessions],
        "answered": att[0]["c"] if att else 0,
        "correct": att[0]["ok"] if att else 0,
        "by_type": [
            {"qtype": r["qtype"], "label": QTYPE_LABEL.get(r["qtype"], r["qtype"]),
             "attempts": r["n"], "correct": r["ok"] or 0}
            for r in by_type
        ],
    }


# ---------------------------------------------------------------- 导入导出

@app.get("/api/export")
def export_data(subject_id: int):
    sub = db.q1("SELECT * FROM subjects WHERE id=?", (subject_id,))
    if not sub:
        raise HTTPException(404, "科目不存在")
    papers = db.q("SELECT * FROM papers WHERE subject_id=?", (subject_id,))
    out = {"version": 1, "subject": dict(sub), "papers": []}
    for p in papers:
        qs = db.q("SELECT * FROM questions WHERE paper_id=? ORDER BY seq", (p["id"],))
        out["papers"].append({"paper": paper_to_dict(p), "questions": [q_to_dict(r) for r in qs]})
    fname = f"{sub['name']}-题库.json"
    quoted = urllib.parse.quote(fname)
    return JSONResponse(
        content=out,
        headers={"Content-Disposition": f"attachment; filename=\"quizbank.json\"; filename*=UTF-8''{quoted}"},
    )


@app.post("/api/import")
def import_data(payload: dict):
    sub_name = (payload.get("subject") or {}).get("name", "导入题库")
    row = db.q1("SELECT id FROM subjects WHERE name=?", (sub_name,))
    if row:
        sid = row["id"]
    else:
        sid = db.ex("INSERT INTO subjects(name, created_at) VALUES(?,?)", (sub_name, db.now()))
    n = 0
    for pk in payload.get("papers", []):
        p = pk.get("paper", {})
        pid = db.ex(
            "INSERT INTO papers(subject_id, title, source_file, source_type, total_score, score_enabled, score_rules, created_at)"
            " VALUES(?,?,?,?,?,?,?,?)",
            (sid, p.get("title", "导入试卷"), p.get("source_file"), p.get("source_type"),
             p.get("total_score", 0), p.get("score_enabled", 0),
             json.dumps(p.get("score_rules", {}), ensure_ascii=False), db.now()),
        )
        for q in pk.get("questions", []):
            _ex = q.get("extra", "")
            if isinstance(_ex, (dict, list)):
                _ex = json.dumps(_ex, ensure_ascii=False)
            db.ex(
                "INSERT INTO questions(paper_id, subject_id, seq, qtype, stem, options, answer, answer_norm, analysis, score, tags, material, extra, created_at)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (pid, sid, q.get("seq", 0), q.get("qtype", "single"), q.get("stem", ""),
                 json.dumps(q.get("options", []), ensure_ascii=False), q.get("answer", ""),
                 q.get("answer_norm", ""), q.get("analysis", ""), q.get("score", 0), q.get("tags", ""),
                 q.get("material", ""), _ex or "", db.now()),
            )
            n += 1
    return {"ok": True, "subject_id": sid, "questions": n}


# ---------------------------------------------------------------- 静态资源

app.include_router(extras.router)
app.include_router(library.router)
app.include_router(packs.router)
app.include_router(study.router)
app.include_router(study.lib_router)
app.include_router(study.home_router)
app.include_router(study_ai.router)


@app.middleware("http")
async def _no_cache_static(request: Request, call_next):
    """静态资源不走缓存：本地小工具，改完刷新就能看到新代码。"""
    resp = await call_next(request)
    p = request.url.path
    if p.startswith("/static") or p == "/" or p.endswith(".html"):
        resp.headers["Cache-Control"] = "no-store, must-revalidate"
    return resp


app.mount("/fonts", StaticFiles(directory=os.path.join(db.DATA_DIR, "fonts"), check_dir=False), name="fonts")
app.mount("/media", StaticFiles(directory=MEDIA_DIR, check_dir=False), name="media")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def asset_version() -> str:
    """静态资源最新修改时间，改完 JS/CSS 刷新即生效。"""
    newest = 0.0
    for root, _dirs, files in os.walk(STATIC_DIR):
        for fn in files:
            try:
                newest = max(newest, os.path.getmtime(os.path.join(root, fn)))
            except OSError:
                pass
    return str(int(newest))


@app.get("/")
def index():
    path = os.path.join(STATIC_DIR, "index.html")
    with open(path, "r", encoding="utf-8") as f:
        html = f.read().replace("__V__", asset_version())
    return HTMLResponse(html, headers={"Cache-Control": "no-store"})


@app.get("/api/health")
def health():
    return {"ok": True, "time": db.now(), "db": db.DB_PATH}


def main():
    db.init()
    host = "127.0.0.1"
    port = int(os.environ.get("QUIZ_PORT", "8766"))
    print(f"\n  题库刷题工具已启动 →  http://{host}:{port}\n")
    uvicorn.run(app, host=host, port=port, log_level="warning")


if __name__ == "__main__":
    main()
