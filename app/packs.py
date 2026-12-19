""".qzpack 题包：把一份试卷连图一起导出，别人导入即可用。

包结构（zip）：
  manifest.json   {format, version, created_at, subject, paper, question_count}
  paper.json      试卷字段（不含 id）
  questions.json  题目数组（seq/qtype/stem/options/answer/analysis/score/tags）
  media/…         被引用到的图片，路径与库里相同（<paper_id>/<hash>.png）
"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import urllib.parse
import zipfile

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import Response

from . import db

router = APIRouter()

FMT = "qzpack"
VERSION = 1
MEDIA_URL = re.compile(r"/media/([0-9A-Za-z_./-]+)")

Q_FIELDS = ("seq", "qtype", "stem", "material", "options", "answer", "analysis", "score", "tags", "extra")


def _media_refs(*texts) -> set[str]:
    out: set[str] = set()
    for t in texts:
        if not t:
            continue
        for m in MEDIA_URL.finditer(str(t)):
            out.add(m.group(1).lstrip("/"))
    return out


@router.get("/api/papers/{pid}/pack")
def export_pack(pid: int):
    paper = db.q1("SELECT * FROM papers WHERE id=?", (pid,))
    if not paper:
        raise HTTPException(404, "试卷不存在")
    subj = db.q1("SELECT * FROM subjects WHERE id=?", (paper["subject_id"],)) or {"name": "未命名科目"}
    qs = db.q("SELECT * FROM questions WHERE paper_id=? ORDER BY seq, id", (pid,))

    refs: set[str] = set()
    q_json = []
    for q in qs:
        d = dict(q)
        refs |= _media_refs(d["stem"], d.get("material") or "", d["answer"], d["analysis"], d["options"])
        q_json.append({k: d.get(k) for k in Q_FIELDS})

    manifest = {
        "format": FMT,
        "version": VERSION,
        "created_at": db.now(),
        "subject": subj["name"],
        "paper": paper["title"],
        "question_count": len(q_json),
        "total_score": paper["total_score"],
        "score_enabled": paper["score_enabled"],
        "score_rules": db.load_json(paper["score_rules"] or "{}", {}),
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        z.writestr("paper.json", json.dumps(
            {"title": paper["title"], "score_rules": manifest["score_rules"],
             "score_enabled": paper["score_enabled"], "total_score": paper["total_score"]},
            ensure_ascii=False, indent=2))
        z.writestr("questions.json", json.dumps(q_json, ensure_ascii=False, indent=2))
        missing = 0
        for rel in sorted(refs):
            src = os.path.join(db.MEDIA_DIR, rel.replace("/", os.sep))
            if os.path.exists(src):
                z.write(src, "media/" + rel)
            else:
                missing += 1
        if missing:
            manifest["missing_media"] = missing
    data = buf.getvalue()
    safe = re.sub(r'[\\/:*?"<>|]', "_", f"{subj['name']}-{paper['title'] or '试卷'}")[:60]
    fname = f"{safe}.qzpack"
    ascii_name = re.sub(r"[^A-Za-z0-9._-]", "_", fname) or "paper.qzpack"
    encoded = urllib.parse.quote(fname)
    return Response(
        content=data,
        media_type="application/zip",
        headers={"Content-Disposition":
                 f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{encoded}"},
    )


@router.post("/api/packs/import")
async def import_pack(
    file: UploadFile = File(...),
    subject: str = Form(""),
    as_new_subject: bool = Form(False),
):
    raw = await file.read()
    if not raw[:2] == b"PK":
        raise HTTPException(400, "这不是 .qzpack（应为 zip 包）")
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        raise HTTPException(400, "压缩包损坏")
    names = set(zf.namelist())
    if "questions.json" not in names:
        raise HTTPException(400, "包里没有 questions.json，不是题包")
    try:
        manifest = json.loads(zf.read("manifest.json").decode("utf-8")) if "manifest.json" in names else {}
        questions = json.loads(zf.read("questions.json").decode("utf-8"))
        paper_meta = json.loads(zf.read("paper.json").decode("utf-8")) if "paper.json" in names else {}
    except json.JSONDecodeError:
        raise HTTPException(400, "包里的 JSON 坏了")
    if not isinstance(questions, list) or not questions:
        raise HTTPException(400, "包里没有题目")

    # 科目：按名字找，找不到就建
    sname = (subject or manifest.get("subject") or "导入的题库").strip()
    row = db.q1("SELECT * FROM subjects WHERE name=?", (sname,))
    if row and as_new_subject:
        base, i = sname, 2
        while db.q1("SELECT id FROM subjects WHERE name=?", (sname,)):
            sname = f"{base} ({i})"
            i += 1
        row = None
    if row:
        sid = row["id"]
    else:
        sid = db.ex("INSERT INTO subjects(name, note, created_at) VALUES(?,?,?)",
                    (sname, "从题包导入", db.now()))

    ptitle = (paper_meta.get("title") or manifest.get("paper") or "导入的试卷").strip()
    pid = db.ex(
        "INSERT INTO papers(subject_id,title,source_file,source_type,total_score,score_enabled,score_rules,meta,created_at)"
        " VALUES(?,?,?,?,?,?,?,?,?)",
        (
            sid, ptitle, "qzpack", "pack",
            float(paper_meta.get("total_score") or 0),
            int(paper_meta.get("score_enabled") or 0),
            json.dumps(paper_meta.get("score_rules") or {}, ensure_ascii=False),
            json.dumps({"imported_from": manifest.get("created_at", "")}, ensure_ascii=False),
            db.now(),
        ),
    )

    # 图片：解到 /media/<newpid>/ 下，同名 hash 保持
    if not os.path.isdir(os.path.join(db.MEDIA_DIR, str(pid))):
        os.makedirs(os.path.join(db.MEDIA_DIR, str(pid)), exist_ok=True)
    media_map = {}
    for n in names:
        if not n.startswith("media/") or n.endswith("/"):
            continue
        rel = n[len("media/"):]
        data = zf.read(n)
        old_pid_part, _, fname = rel.partition("/")
        target_rel = f"{pid}/{fname}" if old_pid_part.isdigit() else f"{pid}/{rel.replace('/', '_')}"
        with open(os.path.join(db.MEDIA_DIR, target_rel.replace("/", os.sep)), "wb") as f:
            f.write(data)
        media_map[f"/media/{rel}"] = f"/media/{target_rel}"

    def remap(text: str) -> str:
        if not text:
            return text or ""
        for old, new in media_map.items():
            text = text.replace(old, new)
        return text

    n = 0
    for q in questions:
        qtype = (q.get("qtype") or "single").strip()
        stem = remap(q.get("stem") or "")
        material = remap(q.get("material") or "")
        opts = q.get("options") or "[]"
        if isinstance(opts, str):
            try:
                opts_list = json.loads(opts)
            except json.JSONDecodeError:
                opts_list = []
        else:
            opts_list = opts
        for o in opts_list:
            o["text"] = remap(o.get("text") or "")
        _ex = q.get("extra") or ""
        if isinstance(_ex, (dict, list)):
            _ex = json.dumps(_ex, ensure_ascii=False)
        db.ex(
            "INSERT INTO questions(paper_id,subject_id,seq,qtype,stem,options,answer,answer_norm,analysis,score,tags,material,extra,created_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                pid, sid, int(q.get("seq") or n + 1), qtype, stem,
                json.dumps(opts_list, ensure_ascii=False),
                remap(q.get("answer") or ""),
                "",
                remap(q.get("analysis") or ""),
                float(q.get("score") or 0),
                q.get("tags") or "",
                material,
                _ex or "",
                db.now(),
            ),
        )
        n += 1
    db.ex("UPDATE papers SET total_score=COALESCE(NULLIF(total_score,0), (SELECT COALESCE(SUM(score),0) FROM questions WHERE paper_id=?)) WHERE id=?",
          (pid, pid))
    return {"ok": True, "subject_id": sid, "paper_id": pid, "questions": n, "media": len(media_map)}


@router.post("/api/packs/inspect")
async def inspect_pack(file: UploadFile = File(...)):
    raw = await file.read()
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            m = json.loads(zf.read("manifest.json").decode("utf-8")) if "manifest.json" in zf.namelist() else {}
            qn = len(json.loads(zf.read("questions.json").decode("utf-8"))) if "questions.json" in zf.namelist() else 0
            media = len([n for n in zf.namelist() if n.startswith("media/") and not n.endswith("/")])
    except Exception as e:
        raise HTTPException(400, f"读不了这个包：{e}")
    return {"manifest": m, "questions": qn, "media": media}


# ------------------------------------------------------------------ 全库备份

@router.get("/api/backup")
def backup_all():
    """整库打包（quiz.db + media），换机器直接覆盖回去。"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for root, _dirs, files in os.walk(db.DATA_DIR):
            for f in files:
                if f.endswith(("-wal", "-shm")):
                    continue
                full = os.path.join(root, f)
                rel = os.path.relpath(full, db.DATA_DIR)
                if rel.startswith("videos" + os.sep) or rel.startswith("books" + os.sep):
                    continue  # 体积大头：视频和书不进备份
                z.write(full, rel)
    return Response(content=buf.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="quiz-backup.zip"'})
