# -*- coding: utf-8 -*-
"""学习库（v2 P0）：学科树、资料、笔记、本地个人资料库、个人主页概览。

层级：subject（学科）→ branch（方向/学段）→ textbook（教材）→ chapter（章节，可嵌套小节）
旧题库的 subjects/papers 自动迁移：每个旧科目生成一个 subject 节点，旧试卷挂到该节点下。
"""
from __future__ import annotations

import json
import mimetypes
import os
import re
import shutil
import urllib.parse
import urllib.request
from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from . import db

router = APIRouter(prefix="/api/study", tags=["study"])
lib_router = APIRouter(prefix="/api/library", tags=["library"])
home_router = APIRouter(prefix="/api/home", tags=["home"])

LIB_DIR = os.path.join(db.DATA_DIR, "library")
TEXTBOOK_DIR = os.path.join(db.DATA_DIR, "study", "textbooks")

KIND_LABEL = {"subject": "学科", "branch": "方向", "textbook": "教材", "chapter": "章节"}
CHILD_KIND = {"subject": "branch", "branch": "textbook", "textbook": "chapter", "chapter": "chapter"}
DESCEND = ("branch", "textbook", "chapter")


# ------------------------------------------------------------------ 通用
def _now() -> str:
    return db.now()


def _node(nid: int) -> dict:
    r = db.q1("SELECT * FROM tree_nodes WHERE id=?", (nid,))
    if not r:
        raise HTTPException(404, "节点不存在")
    d = dict(r)
    d["meta"] = db.load_json(d.get("meta") or "{}", {})
    return d


def _all_nodes() -> list[dict]:
    rows = db.q("SELECT * FROM tree_nodes ORDER BY sort, id")
    out = []
    for r in rows:
        d = dict(r)
        d["meta"] = db.load_json(d.get("meta") or "{}", {})
        out.append(d)
    return out


def _children_map(nodes: Optional[list[dict]] = None) -> dict[int, list[int]]:
    nodes = nodes or _all_nodes()
    by_id = {n["id"]: n for n in nodes}
    out: dict[int, list[int]] = {}
    for n in nodes:
        pid = n.get("parent_id")
        if pid is not None and pid in by_id:
            out.setdefault(pid, []).append(n["id"])
        else:
            out.setdefault(0, []).append(n["id"])
    return out


def subtree_ids(nid: int) -> list[int]:
    nodes = _all_nodes()
    cmap = _children_map(nodes)
    out: list[int] = []
    stack = [nid]
    while stack:
        cur = stack.pop()
        out.append(cur)
        stack.extend(cmap.get(cur, []))
    return out


def subject_of_node(nid: int) -> Optional[int]:
    """沿父链找学科节点对应的旧 subject_id。"""
    seen = set()
    cur = nid
    while cur and cur not in seen:
        seen.add(cur)
        r = db.q1("SELECT * FROM tree_nodes WHERE id=?", (cur,))
        if not r:
            return None
        m = db.load_json(r["meta"] or "{}", {})
        if r["kind"] == "subject" and m.get("subject_id"):
            return int(m["subject_id"])
        cur = r["parent_id"]
    return None


def subject_node_id(sid: int) -> Optional[int]:
    ensure_migrated()
    for r in db.q("SELECT id, meta FROM tree_nodes WHERE kind='subject'"):
        m = db.load_json(r["meta"] or "{}", {})
        if int(m.get("subject_id") or 0) == sid:
            return r["id"]
    return None


def paper_ids_for_node(nid: int) -> list[int]:
    """该节点范围内所有试卷 id（学科节点=该科目全部试卷）。"""
    node = _node(nid)
    if node["kind"] == "subject":
        sid = int(node["meta"].get("subject_id") or 0)
        if sid:
            return [r["id"] for r in db.q("SELECT id FROM papers WHERE subject_id=?", (sid,))]
        return []
    ids = subtree_ids(nid)
    if not ids:
        return []
    ph = ",".join("?" * len(ids))
    return [r["id"] for r in db.q(f"SELECT id FROM papers WHERE node_id IN ({ph}) ORDER BY id", ids)]


def ensure_migrated() -> None:
    """把旧科目 / 旧试卷 / 旧视频挂到树里（幂等）。"""
    os.makedirs(LIB_DIR, exist_ok=True)
    os.makedirs(TEXTBOOK_DIR, exist_ok=True)
    subs = db.q("SELECT id,name,sort,created_at FROM subjects")
    nodes = db.q("SELECT id, meta FROM tree_nodes WHERE kind='subject'")
    mapped: dict[int, int] = {}
    for n in nodes:
        m = db.load_json(n["meta"] or "{}", {})
        if m.get("subject_id"):
            mapped[int(m["subject_id"])] = n["id"]
    for s in subs:
        if s["id"] in mapped:
            continue
        nid = db.ex(
            "INSERT INTO tree_nodes(parent_id,kind,title,sort,meta,created_at,updated_at) VALUES(NULL,'subject',?,?,?,?,?)",
            (s["name"], s["sort"] or 0, json.dumps({"subject_id": s["id"]}, ensure_ascii=False), s["created_at"], _now()),
        )
        mapped[s["id"]] = nid
    for sid, nid in mapped.items():
        db.ex("UPDATE papers SET node_id=? WHERE subject_id=? AND node_id IS NULL", (nid, sid))
        db.ex("UPDATE videos SET node_id=? WHERE subject_id=? AND node_id IS NULL", (nid, sid))


def _node_legacy_sid(node: dict) -> int:
    """取节点所属旧科目 id；若不存在则创建 legacy subjects 行（保证 papers 可挂）。"""
    sid = subject_of_node(node["id"])
    if sid:
        return sid
    name = node["title"] if node["kind"] == "subject" else "未分类"
    r = db.q1("SELECT id FROM subjects WHERE name=?", (name,))
    if r:
        sid = r["id"]
    else:
        sid = db.ex("INSERT INTO subjects(name,note,sort,created_at) VALUES(?,?,?,?)", (name, "", 0, _now()))
    if node["kind"] == "subject":
        m = dict(node["meta"])
        m["subject_id"] = sid
        db.ex("UPDATE tree_nodes SET meta=? WHERE id=?", (json.dumps(m, ensure_ascii=False), node["id"]))
    return sid


# ------------------------------------------------------------------ 树
def _counts() -> dict:
    paper = {r["node_id"]: {"papers": r["c"], "questions": r["qs"]}
             for r in db.q(
                 "SELECT p.node_id AS node_id, COUNT(*) c, "
                 "COALESCE(SUM((SELECT COUNT(*) FROM questions q WHERE q.paper_id=p.id)),0) qs "
                 "FROM papers p WHERE p.node_id IS NOT NULL GROUP BY p.node_id")}
    res = {r["node_id"]: r["c"] for r in db.q("SELECT node_id, COUNT(*) c FROM resources GROUP BY node_id")}
    notes = {r["node_id"]: r["c"] for r in db.q("SELECT node_id, COUNT(*) c FROM study_notes GROUP BY node_id")}
    return {"paper": paper, "res": res, "notes": notes}


def _build_tree() -> list[dict]:
    nodes = _all_nodes()
    by_id = {n["id"]: n for n in nodes}
    cmap = _children_map(nodes)
    cnt = _counts()

    def make(nid: int) -> dict:
        n = by_id[nid]
        d = {k: n[k] for k in ("id", "parent_id", "kind", "title", "sort", "meta", "created_at")}
        pc = cnt["paper"].get(nid, {"papers": 0, "questions": 0})
        d["paper_count"] = pc["papers"]
        d["question_count"] = pc["questions"]
        d["resource_count"] = cnt["res"].get(nid, 0)
        d["note_count"] = cnt["notes"].get(nid, 0)
        kids = [make(c) for c in cmap.get(nid, [])]
        d["children"] = kids
        for k in kids:
            d["paper_count"] += k["paper_count"]
            d["question_count"] += k["question_count"]
            d["resource_count"] += k["resource_count"]
            d["note_count"] += k["note_count"]
        return d

    out = []
    for n in nodes:
        if n.get("parent_id") is None:
            out.append(make(n["id"]))
    return out


@router.get("/tree")
def tree():
    ensure_migrated()
    roots = _build_tree()
    return {"tree": roots, "total_subjects": len([r for r in roots if r["kind"] == "subject"])}


@router.post("/nodes")
def create_node(payload: dict):
    ensure_migrated()
    parent_id = payload.get("parent_id")
    title = (payload.get("title") or "").strip()
    if not title:
        raise HTTPException(400, "标题不能为空")
    if parent_id in (None, "", 0):
        parent_id = None
    kind = payload.get("kind")
    meta = payload.get("meta") or {}
    if parent_id is None:
        if kind not in (None, "subject"):
            raise HTTPException(400, "顶层只能是学科")
        kind = "subject"
        dup = [n for n in _all_nodes() if n["kind"] == "subject" and n["title"] == title]
        if dup:
            raise HTTPException(400, "已有同名学科")
        r = db.q1("SELECT id FROM subjects WHERE name=?", (title,))
        if r:
            sid = r["id"]
            db.ex("UPDATE subjects SET sort=? WHERE id=?", (int(payload.get("sort") or 0), sid))
        else:
            sid = db.ex("INSERT INTO subjects(name,note,sort,created_at) VALUES(?,?,?,?)",
                        (title, "", int(payload.get("sort") or 0), _now()))
        meta = dict(meta)
        meta["subject_id"] = sid
        nid = db.ex(
            "INSERT INTO tree_nodes(parent_id,kind,title,sort,meta,created_at,updated_at) VALUES(NULL,'subject',?,?,?,?,?)",
            (title, int(payload.get("sort") or 0), json.dumps(meta, ensure_ascii=False), _now(), _now()),
        )
        return node_detail(nid)
    p = _node(parent_id)
    want = CHILD_KIND.get(p["kind"])
    if not want:
        raise HTTPException(400, "该节点下不能添加子节点")
    if kind and kind != want:
        raise HTTPException(400, "子节点类型应为 %s" % want)
    kind = want
    do_dup = [n for n in _all_nodes() if n.get("parent_id") == parent_id and n["title"] == title]
    if do_dup:
        raise HTTPException(400, "同级已有同名节点")
    nid = db.ex(
        "INSERT INTO tree_nodes(parent_id,kind,title,sort,meta,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
        (parent_id, kind, title, int(payload.get("sort") or 0), json.dumps(meta, ensure_ascii=False), _now(), _now()),
    )
    return node_detail(nid)


@router.patch("/nodes/{nid}")
def update_node(nid: int, payload: dict):
    ensure_migrated()
    n = _node(nid)
    title = payload.get("title")
    if title is not None:
        title = title.strip()
        if not title:
            raise HTTPException(400, "标题不能为空")
        if n["kind"] == "subject":
            m = dict(n["meta"])
            sid = int(m.get("subject_id") or 0)
            if sid:
                other = db.q1("SELECT name FROM subjects WHERE id<>? AND name=?", (sid, title))
                if other:
                    raise HTTPException(400, "已有同名科目")
                db.ex("UPDATE subjects SET name=? WHERE id=?", (title, sid))
        db.ex("UPDATE tree_nodes SET title=?, updated_at=? WHERE id=?", (title, db.now(), nid))
    if "sort" in payload and payload["sort"] is not None:
        db.ex("UPDATE tree_nodes SET sort=? WHERE id=?", (int(payload["sort"]), nid))
    if isinstance(payload.get("meta"), dict):
        m = dict(n["meta"])
        for k, v in payload["meta"].items():
            if v is None:
                m.pop(k, None)
            else:
                m[k] = v
        db.ex("UPDATE tree_nodes SET meta=?, updated_at=? WHERE id=?",
              (json.dumps(m, ensure_ascii=False), db.now(), nid))
    return node_detail(nid)


@router.delete("/nodes/{nid}")
def delete_node(nid: int):
    ensure_migrated()
    n = _node(nid)
    ids = subtree_ids(nid)
    ph = ",".join("?" * len(ids))
    # 清理本地教材文件
    for r in db.q(f"SELECT local_path FROM resources WHERE node_id IN ({ph})", ids):
        p = r["local_path"] or ""
        if p and _is_inside(p, db.DATA_DIR) and os.path.isfile(p):
            try:
                os.remove(p)
            except OSError:
                pass
    if n["kind"] == "subject":
        sid = int(n["meta"].get("subject_id") or 0)
        if sid:
            # 旧媒体目录
            for p in db.q("SELECT id FROM papers WHERE subject_id=?", (sid,)):
                media = os.path.join(db.MEDIA_DIR, str(p["id"]))
                if os.path.isdir(media):
                    shutil.rmtree(media, ignore_errors=True)
            db.ex("DELETE FROM papers WHERE subject_id=?", (sid,))
            db.ex("DELETE FROM videos WHERE subject_id=?", (sid,))
            db.ex("DELETE FROM subjects WHERE id=?", (sid,))
    else:
        # 试卷退回学科层级，不跟着删
        sid = subject_of_node(nid)
        fallback = subject_node_id(sid) if sid else None
        db.ex(f"UPDATE papers SET node_id=? WHERE node_id IN ({ph})", [fallback, *ids])
    db.ex(f"DELETE FROM resources WHERE node_id IN ({ph})", ids)
    db.ex(f"DELETE FROM study_notes WHERE node_id IN ({ph})", ids)
    db.ex(f"DELETE FROM study_progress WHERE node_id IN ({ph})", ids)
    db.ex(f"DELETE FROM study_ai_cache WHERE node_id IN ({ph})", ids)
    db.ex(f"DELETE FROM text_chunks WHERE node_id IN ({ph})", ids)
    db.ex(f"DELETE FROM tree_nodes WHERE id IN ({ph})", ids)
    return {"ok": True}


def _is_inside(path: str, root: str) -> bool:
    try:
        return os.path.commonpath([os.path.abspath(path), os.path.abspath(root)]) == os.path.abspath(root)
    except Exception:
        return False


# ------------------------------------------------------------------ 资源
def _bili_parse(url: str) -> Optional[str]:
    m = re.search(r"(BV[0-9A-Za-z]{10})", url or "")
    return m.group(1) if m else None


def _bili_title(bvid: str) -> str:
    try:
        req = urllib.request.Request(
            "https://api.bilibili.com/x/web-interface/view?bvid=" + bvid,
            headers={"User-Agent": "Mozilla/5.0", "Referer": "https://www.bilibili.com/"},
        )
        with urllib.request.urlopen(req, timeout=5) as r:
            data = json.loads(r.read().decode("utf-8", "ignore"))
        return (data.get("data") or {}).get("title") or ""
    except Exception:
        return ""


def resource_dict(r) -> dict:
    d = dict(r)
    meta = db.load_json(d.get("meta") or "{}", {})
    d["meta"] = meta
    d["file_url"] = "/api/study/resources/%d/file" % d["id"] if d.get("local_path") else ""
    d["exists"] = os.path.isfile(d["local_path"]) if d.get("local_path") else False
    if d["kind"] == "video" and meta.get("bvid"):
        d["embed"] = ("https://player.bilibili.com/player.html?bvid=%s&page=%s&high_quality=1&danmaku=0&autoplay=0"
                      % (meta["bvid"], meta.get("page") or 1))
    else:
        d["embed"] = ""
    pg = db.q1("SELECT position_sec, duration_sec FROM study_progress WHERE resource_id=? ORDER BY id DESC LIMIT 1",
               (d["id"],))
    if pg:
        d["position_sec"] = pg["position_sec"] or 0
        d["duration_sec"] = pg["duration_sec"] or 0
    return d


def _add_resource(node_id: int, kind: str, title: str, url: str = "", platform: str = "",
                  local_path: str = "", meta: Optional[dict] = None, sort: int = 0) -> dict:
    rid = db.ex(
        "INSERT INTO resources(node_id,kind,title,platform,url,local_path,meta,sort,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
        (node_id, kind, title, platform, url, local_path, json.dumps(meta or {}, ensure_ascii=False), sort, _now()),
    )
    return resource_dict(db.q1("SELECT * FROM resources WHERE id=?", (rid,)))


@router.post("/nodes/{nid}/resources")
def add_resource(nid: int, payload: dict):
    ensure_migrated()
    _node(nid)
    kind = (payload.get("kind") or "link").strip()
    kind = {"bilibili": "video", "video": "video", "link": "link"}.get(kind, kind)
    if kind not in ("video", "link"):
        raise HTTPException(400, "只支持链接或视频资源；文件请上传或从资料库关联")
    url = (payload.get("url") or "").strip()
    title = (payload.get("title") or "").strip()
    if kind == "video":
        bvid = _bili_parse(url)
        if bvid:
            page = int(payload.get("page") or 1)
            if not title:
                title = _bili_title(bvid) or bvid
            canon = "https://www.bilibili.com/video/%s?p=%d" % (bvid, page)
            r = _add_resource(nid, "video", title, canon, "bilibili", "", {"bvid": bvid, "page": page})
            return r
        if not url.lower().startswith(("http://", "https://")):
            raise HTTPException(400, "请贴 B 站视频链接或完整视频地址")
        if not title:
            title = url
        return _add_resource(nid, "video", title, url, (payload.get("platform") or "link"), "", {})
    if not url.lower().startswith(("http://", "https://")):
        raise HTTPException(400, "链接需要以 http(s):// 开头")
    host = urllib.parse.urlparse(url).hostname or ""
    if not title:
        title = url
    return _add_resource(nid, "link", title, url, payload.get("platform") or host, "", {})


@router.delete("/resources/{rid}")
def delete_resource(rid: int):
    r = db.q1("SELECT * FROM resources WHERE id=?", (rid,))
    if not r:
        raise HTTPException(404, "资源不存在")
    p = r["local_path"] or ""
    if p and _is_inside(p, os.path.join(db.DATA_DIR, "study")) and os.path.isfile(p):
        try:
            os.remove(p)
        except OSError:
            pass
    db.ex("DELETE FROM text_chunks WHERE resource_id=?", (rid,))
    db.ex("DELETE FROM study_progress WHERE resource_id=?", (rid,))
    db.ex("DELETE FROM resources WHERE id=?", (rid,))
    return {"ok": True}


@router.get("/resources/{rid}/file")
def get_resource_file(rid: int):
    r = db.q1("SELECT * FROM resources WHERE id=?", (rid,))
    if not r or not r["local_path"] or not os.path.isfile(r["local_path"]):
        raise HTTPException(404, "文件不存在")
    mt = mimetypes.guess_type(r["local_path"])[0] or "application/octet-stream"
    return FileResponse(r["local_path"], media_type=mt, filename=os.path.basename(r["local_path"]))


# ------------------------------------------------------------------ 笔记
@router.post("/nodes/{nid}/notes")
def add_note(nid: int, payload: dict):
    ensure_migrated()
    _node(nid)
    title = (payload.get("title") or "").strip() or "未命名笔记"
    content = payload.get("content") or ""
    ts = payload.get("time_sec")
    ts = float(ts) if ts not in (None, "") else None
    nid2 = db.ex(
        "INSERT INTO study_notes(node_id,resource_id,time_sec,title,content,tags,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
        (nid, payload.get("resource_id"), ts, title, content, payload.get("tags") or "", _now(), _now()),
    )
    return dict(db.q1("SELECT * FROM study_notes WHERE id=?", (nid2,)))


@router.patch("/notes/{note_id}")
def update_note(note_id: int, payload: dict):
    r = db.q1("SELECT * FROM study_notes WHERE id=?", (note_id,))
    if not r:
        raise HTTPException(404, "笔记不存在")
    fields = []
    args = []
    for k in ("title", "content", "tags", "time_sec"):
        if k in payload:
            fields.append(k + "=?")
            args.append(payload[k])
    if fields:
        fields.append("updated_at=?")
        args.append(_now())
        args.append(note_id)
        db.ex("UPDATE study_notes SET %s WHERE id=?" % ",".join(fields), args)
    return dict(db.q1("SELECT * FROM study_notes WHERE id=?", (note_id,)))


@router.delete("/notes/{note_id}")
def delete_note(note_id: int):
    db.ex("DELETE FROM study_notes WHERE id=?", (note_id,))
    return {"ok": True}


# ------------------------------------------------------------------ 文本索引
def _page_of(locator: str) -> Optional[int]:
    m = re.search(r"(\d+)", locator or "")
    return int(m.group(1)) if m else None


def _split_text(text: str, size: int = 900) -> list[str]:
    text = re.sub(r"[ \t]+", " ", text or "")
    parts = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
    out: list[str] = []
    buf = ""
    for p in parts:
        if len(buf) + len(p) + 1 <= size:
            buf = (buf + "\n" + p).strip()
        else:
            if buf:
                out.append(buf)
            while len(p) > size:
                out.append(p[:size])
                p = p[size:]
            buf = p
    if buf:
        out.append(buf)
    return out


def _index_file(node_id: int, rid: int, title: str, path: str, force: bool = False) -> int:
    if not force:
        r = db.q1("SELECT COUNT(*) c FROM text_chunks WHERE resource_id=?", (rid,))
        if r and r["c"]:
            return 0
    db.ex("DELETE FROM text_chunks WHERE resource_id=?", (rid,))
    ext = os.path.splitext(path)[1].lower()
    n = 0
    try:
        if ext == ".pdf":
            import fitz  # PyMuPDF
            doc = fitz.open(path)
            for i, page in enumerate(doc, 1):
                try:
                    text = page.get_text("text", sort=True) or ""
                except Exception:
                    text = ""
                for chunk in _split_text(text, 900):
                    db.ex("INSERT INTO text_chunks(node_id,resource_id,source_title,locator,text,created_at) VALUES(?,?,?,?,?,?)",
                          (node_id, rid, title, "第 %d 页" % i, chunk, _now()))
                    n += 1
            doc.close()
        elif ext in (".txt", ".md", ".markdown", ".py", ".csv", ".json"):
            raw = open(path, "rb").read()
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                text = raw.decode("gbk", "ignore")
            for chunk in _split_text(text, 900):
                db.ex("INSERT INTO text_chunks(node_id,resource_id,source_title,locator,text,created_at) VALUES(?,?,?,?,?,?)",
                      (node_id, rid, title, "正文", chunk, _now()))
                n += 1
        elif ext == ".docx":
            try:
                from docx import Document
                d = Document(path)
                text = "\n\n".join(p.text for p in d.paragraphs if p.text.strip())
                for chunk in _split_text(text, 900):
                    db.ex("INSERT INTO text_chunks(node_id,resource_id,source_title,locator,text,created_at) VALUES(?,?,?,?,?,?)",
                          (node_id, rid, title, "正文", chunk, _now()))
                    n += 1
            except Exception:
                pass
    except Exception:
        pass
    return n


def index_node(nid: int, force: bool = False) -> int:
    """给节点子树内的 PDF/文本资源建文本索引；返回新增 chunk 数。"""
    ids = subtree_ids(nid)
    ph = ",".join("?" * len(ids))
    n = 0
    for r in db.q(f"SELECT * FROM resources WHERE node_id IN ({ph}) AND kind IN ('pdf','file')", ids):
        p = r["local_path"] or ""
        if p and os.path.isfile(p):
            n += _index_file(r["node_id"], r["id"], r["title"], p, force=force)
    return n


def chunks_for_node(nid: int) -> list[dict]:
    """取节点范围的文本块：章节按教材目录页码截取，教材取全书，学科/方向取全部。"""
    node = _node(nid)
    if node["kind"] == "chapter":
        # 找所属教材 + 顶层章页码范围
        chain = []
        cur = node
        while cur and cur.get("parent_id"):
            p = db.q1("SELECT * FROM tree_nodes WHERE id=?", (cur["parent_id"],))
            if not p:
                break
            cur = dict(p)
            cur["meta"] = db.load_json(cur.get("meta") or "{}", {})
            chain.append(cur)
        tb = next((c for c in chain if c["kind"] == "textbook"), None)
        if tb:
            top = chain[-2] if len(chain) >= 2 else node  # 教材的直接子章
            if top["kind"] != "chapter":
                top = node
            lo = int(top["meta"].get("page") or 0)
            sibs = [n for n in _all_nodes() if n.get("parent_id") == tb["id"] and n["kind"] == "chapter"]
            sibs.sort(key=lambda n: (int(n["meta"].get("page") or 10 ** 6), n["sort"], n["id"]))
            pages = [int(n["meta"].get("page") or 0) for n in sibs if n["meta"].get("page")]
            hi = None
            if lo:
                later = [p for p in pages if p > lo]
                if later:
                    hi = min(later) - 1
            rows = db.q("SELECT * FROM text_chunks WHERE node_id=? ORDER BY id", (tb["id"],))
            if lo:
                out = []
                for r in rows:
                    pg = _page_of(r["locator"])
                    if pg is None:
                        continue
                    if pg >= lo and (hi is None or pg <= hi):
                        out.append(dict(r))
                return out
            return [dict(r) for r in rows]
    ids = subtree_ids(nid)
    ph = ",".join("?" * len(ids))
    return [dict(r) for r in db.q(f"SELECT * FROM text_chunks WHERE node_id IN ({ph}) ORDER BY id", ids)]


# ------------------------------------------------------------------ 教材 PDF
@router.post("/nodes/{nid}/textbook")
async def upload_textbook(nid: int, file: UploadFile = File(...), replace_toc: int = Form(0)):
    """给教材节点上传 PDF：存文件、抽目录建章节、建文本索引。"""
    ensure_migrated()
    node = _node(nid)
    if node["kind"] != "textbook":
        raise HTTPException(400, "只能给「教材」节点上传教材 PDF")
    fname = os.path.basename(file.filename or "textbook.pdf")
    if not fname.lower().endswith(".pdf"):
        raise HTTPException(400, "只支持 PDF")
    os.makedirs(TEXTBOOK_DIR, exist_ok=True)
    path = os.path.join(TEXTBOOK_DIR, "%d.pdf" % nid)
    data = await file.read()
    if len(data) < 100:
        raise HTTPException(400, "文件为空")
    with open(path, "wb") as f:
        f.write(data)

    toc: list = []
    pages = 0
    created = 0
    try:
        import fitz
        doc = fitz.open(path)
        pages = doc.page_count
        toc = doc.get_toc(simple=True) or []
        doc.close()
    except Exception as e:
        raise HTTPException(400, "PDF 打不开：%s" % e)

    # 资源：覆盖原有教材 PDF 资源
    old = db.q("SELECT id FROM resources WHERE node_id=? AND kind='pdf'", (nid,))
    for o in old:
        db.ex("DELETE FROM text_chunks WHERE resource_id=?", (o["id"],))
        db.ex("DELETE FROM resources WHERE id=?", (o["id"],))
    rid = db.ex(
        "INSERT INTO resources(node_id,kind,title,platform,url,local_path,meta,sort,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
        (nid, "pdf", fname, "local", "", path, json.dumps({"pages": pages, "toc_count": len(toc)}, ensure_ascii=False), 0, _now()),
    )
    db.ex("UPDATE tree_nodes SET meta=json_set(COALESCE(meta,'{}'), '$.pdf_name', ?), updated_at=? WHERE id=?",
          (fname, _now(), nid))

    # 目录 → 章节点（只取顶级条目；已有章节且未 replace_toc 时不重复建）
    has_child = db.q1("SELECT COUNT(*) c FROM tree_nodes WHERE parent_id=?", (nid,))
    if toc and (replace_toc or not (has_child and has_child["c"])):
        if replace_toc:
            del_ids = [i for i in subtree_ids(nid) if i != nid]
            if del_ids:
                ph = ",".join("?" * len(del_ids))
                db.ex(f"DELETE FROM text_chunks WHERE node_id IN ({ph})", del_ids)
                db.ex(f"DELETE FROM resources WHERE node_id IN ({ph})", del_ids)
                db.ex(f"DELETE FROM study_notes WHERE node_id IN ({ph})", del_ids)
                db.ex(f"DELETE FROM study_ai_cache WHERE node_id IN ({ph})", del_ids)
                db.ex(f"DELETE FROM study_progress WHERE node_id IN ({ph})", del_ids)
                db.ex(f"DELETE FROM tree_nodes WHERE id IN ({ph})", del_ids)
        tops = [t for t in toc if int(t[0]) == 1]
        for i, t in enumerate(tops):
            title = str(t[1]).strip() or ("第 %d 章" % (i + 1))
            pg = int(t[2] or 0)
            db.ex(
                "INSERT INTO tree_nodes(parent_id,kind,title,sort,meta,created_at,updated_at) VALUES(?, 'chapter', ?, ?, ?, ?, ?)",
                (nid, title, i, json.dumps({"page": pg}, ensure_ascii=False), _now(), _now()),
            )
            created += 1
    n = index_node(nid, force=True)
    return {"ok": True, "toc_count": len(toc), "chapters_created": created, "pages": pages, "chunks": n,
            "resource": resource_dict(db.q1("SELECT * FROM resources WHERE id=?", (rid,)))}


@router.post("/nodes/{nid}/index")
def reindex(nid: int):
    n = index_node(nid, force=True)
    return {"ok": True, "chunks": n}


# ------------------------------------------------------------------ 节点详情
@router.get("/nodes/{nid}")
def node_detail(nid: int):
    ensure_migrated()
    n = _node(nid)
    nodes = _all_nodes()
    by_id = {x["id"]: x for x in nodes}
    # 面包屑
    crumbs = []
    cur = n
    seen = set()
    while cur and cur["id"] not in seen:
        seen.add(cur["id"])
        crumbs.append({"id": cur["id"], "title": cur["title"], "kind": cur["kind"]})
        pid = cur.get("parent_id")
        cur = by_id.get(pid) if pid else None
    crumbs.reverse()
    cmap = _children_map(nodes)
    cnt = _counts()

    def brief(x: dict) -> dict:
        pc = cnt["paper"].get(x["id"], {"papers": 0, "questions": 0})
        return {
            "id": x["id"], "parent_id": x["parent_id"], "kind": x["kind"], "title": x["title"],
            "meta": x["meta"], "sort": x["sort"], "created_at": x["created_at"],
            "paper_count": pc["papers"], "question_count": pc["questions"],
            "resource_count": cnt["res"].get(x["id"], 0), "note_count": cnt["notes"].get(x["id"], 0),
            "child_count": len(cmap.get(x["id"], [])),
        }

    kids = [brief(by_id[c]) for c in cmap.get(nid, []) if c in by_id]
    # 资源（带 embed）
    resources = [resource_dict(r) for r in db.q("SELECT * FROM resources WHERE node_id=? ORDER BY sort, id", (nid,))]
    # 笔记
    notes = [dict(r) for r in db.q("SELECT * FROM study_notes WHERE node_id=? ORDER BY id DESC LIMIT 200", (nid,))]
    # 试卷
    pids = paper_ids_for_node(nid)
    papers = []
    if pids:
        ph = ",".join("?" * len(pids))
        papers = [dict(r) for r in db.q(
            f"SELECT p.id, p.title, p.node_id, p.total_score, p.source_type, p.created_at, "
            f"(SELECT COUNT(*) FROM questions q WHERE q.paper_id=p.id) AS question_count "
            f"FROM papers p WHERE p.id IN ({ph}) ORDER BY p.id", pids)]
    sid = subject_of_node(nid)
    sub_node = subject_node_id(sid) if sid else None
    # AI 状态
    prov = db.q1("SELECT name, model FROM ai_providers ORDER BY is_default DESC, id LIMIT 1")
    has_sum = db.q1("SELECT id FROM study_ai_cache WHERE node_id=? AND kind='summary' ORDER BY id DESC LIMIT 1", (nid,))
    if n["kind"] in ("textbook", "chapter"):
        chunk_count = len(chunks_for_node(nid))
    else:
        ids = subtree_ids(nid)
        ph = ",".join("?" * len(ids))
        chunk_count = db.q1(f"SELECT COUNT(*) c FROM text_chunks WHERE node_id IN ({ph})", ids)["c"]
    ids = subtree_ids(nid)
    ph_ids = ",".join("?" * len(ids))
    paper_count = db.q1(f"SELECT COUNT(*) c FROM papers WHERE node_id IN ({ph_ids})", ids)["c"]
    question_count = db.q1(
        f"SELECT COUNT(*) c FROM questions WHERE paper_id IN (SELECT id FROM papers WHERE node_id IN ({ph_ids}))", ids)["c"]
    note_count = db.q1(f"SELECT COUNT(*) c FROM study_notes WHERE node_id IN ({ph_ids})", ids)["c"]
    return {
        "node": dict(n),
        "crumbs": crumbs,
        "children": kids,
        "resources": resources,
        "notes": notes,
        "papers": papers,
        "paper_count": paper_count,
        "question_count": question_count,
        "note_count": note_count,
        "subject_id": sid,
        "subject_node_id": sub_node,
        "chunk_count": chunk_count,
        "ai": {
            "provider": ({"name": prov["name"], "model": prov["model"]} if prov else None),
            "has_summary": bool(has_sum),
        },
    }


# ------------------------------------------------------------------ 本地资料库
@router.get("/catalog")
def catalog_search(q: str = "", subject: str = "", stage: str = ""):
    from . import catalog
    return {"books": catalog.search(q or None, subject or None, stage or None)}


def _lib_path(rel: str) -> str:
    rel = (rel or "").replace("\\", "/").strip("/")
    parts = [p for p in rel.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        raise HTTPException(400, "非法路径")
    abs_ = os.path.abspath(os.path.join(LIB_DIR, *parts))
    if not _is_inside(abs_, LIB_DIR):
        raise HTTPException(400, "非法路径")
    return abs_


def _rel(abs_: str) -> str:
    return os.path.relpath(abs_, LIB_DIR).replace("\\", "/")


def _entry(abs_: str, name: str) -> dict:
    is_dir = os.path.isdir(abs_)
    st = os.stat(abs_)
    return {
        "name": name,
        "path": _rel(abs_),
        "is_dir": is_dir,
        "size": 0 if is_dir else st.st_size,
        "mtime": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M"),
        "ext": "" if is_dir else os.path.splitext(name)[1].lower().lstrip("."),
    }


@lib_router.get("/list")
def lib_list(path: str = ""):
    ensure_migrated()
    abs_ = _lib_path(path)
    if not os.path.isdir(abs_):
        raise HTTPException(404, "目录不存在")
    entries = []
    for name in sorted(os.listdir(abs_)):
        if name.startswith("."):
            continue
        try:
            entries.append(_entry(os.path.join(abs_, name), name))
        except OSError:
            continue
    entries.sort(key=lambda e: (not e["is_dir"], e["name"].lower()))
    rel = _rel(abs_)
    return {"path": "" if rel == "." else rel, "entries": entries}


@lib_router.post("/folder")
def lib_folder(payload: dict):
    ensure_migrated()
    path = payload.get("path") or ""
    name = (payload.get("name") or "").strip()
    if not name or "/" in name or "\\" in name or name in (".", ".."):
        raise HTTPException(400, "文件夹名不合法")
    target = _lib_path(os.path.join(path, name))
    os.makedirs(target, exist_ok=True)
    return {"ok": True, "path": _rel(target)}


@lib_router.post("/upload")
async def lib_upload(path: str = Form(""), files: list[UploadFile] = File(...)):
    ensure_migrated()
    folder = _lib_path(path)
    if not os.path.isdir(folder):
        raise HTTPException(404, "目录不存在")
    saved = []
    for f in files:
        name = os.path.basename(f.filename or "file")
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip() or "file"
        base, ext = os.path.splitext(name)
        target = os.path.join(folder, name)
        k = 1
        while os.path.exists(target):
            target = os.path.join(folder, "%s (%d)%s" % (base, k, ext))
            k += 1
        data = await f.read()
        with open(target, "wb") as out:
            out.write(data)
        saved.append(_entry(target, os.path.basename(target)))
    return {"ok": True, "saved": saved}


@lib_router.post("/rename")
def lib_rename(payload: dict):
    src = _lib_path(payload.get("path") or "")
    name = (payload.get("name") or "").strip()
    if not name or "/" in name or "\\" in name or name in (".", ".."):
        raise HTTPException(400, "名称不合法")
    if not os.path.exists(src):
        raise HTTPException(404, "文件不存在")
    dst = os.path.join(os.path.dirname(src), name)
    if os.path.exists(dst):
        raise HTTPException(400, "已有同名文件")
    os.rename(src, dst)
    return {"ok": True, "entry": _entry(dst, name)}


@lib_router.delete("/file")
def lib_delete(path: str = ""):
    target = _lib_path(path)
    if not path or target == os.path.abspath(LIB_DIR):
        raise HTTPException(400, "不能删除根目录")
    if not os.path.exists(target):
        raise HTTPException(404, "不存在")
    if os.path.isdir(target):
        shutil.rmtree(target)
    else:
        os.remove(target)
    return {"ok": True}


@lib_router.get("/preview")
def lib_preview(path: str = ""):
    target = _lib_path(path)
    if not os.path.isfile(target):
        raise HTTPException(404, "文件不存在")
    mt = mimetypes.guess_type(target)[0] or "application/octet-stream"
    return FileResponse(target, media_type=mt)


@lib_router.post("/open")
def lib_open(payload: dict):
    target = _lib_path(payload.get("path") or "")
    if not os.path.exists(target):
        raise HTTPException(404, "不存在")
    try:
        if os.name == "nt":
            os.startfile(target)  # type: ignore[attr-defined]
        else:
            raise HTTPException(400, "仅支持 Windows")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(400, "打开失败：%s" % e)
    return {"ok": True}


@lib_router.post("/attach")
def lib_attach(payload: dict):
    """把资料库里的文件挂到某个学习节点上（不移动原文件）。"""
    ensure_migrated()
    src = _lib_path(payload.get("path") or "")
    nid = int(payload.get("node_id") or 0)
    node = _node(nid)
    if not os.path.isfile(src):
        raise HTTPException(404, "文件不存在")
    ext = os.path.splitext(src)[1].lower()
    kind = "pdf" if ext == ".pdf" else "file"
    title = payload.get("title") or os.path.basename(src)
    r = _add_resource(nid, kind, title, "", "library", src, {"library": True, "ext": ext})
    if ext in (".pdf", ".txt", ".md", ".docx"):
        _index_file(nid, r["id"], title, src, force=True)
    return r


@lib_router.get("/stats")
def lib_stats():
    ensure_migrated()
    n_files = 0
    n_dirs = 0
    size = 0
    for root, dirs, files in os.walk(LIB_DIR):
        n_dirs += len(dirs)
        for f in files:
            n_files += 1
            try:
                size += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return {"files": n_files, "dirs": n_dirs, "size": size}


# ------------------------------------------------------------------ 个人主页概览
@home_router.get("/overview")
def home_overview():
    ensure_migrated()
    roots = _build_tree()
    flat = []

    def walk(ns):
        for n in ns:
            flat.append(n)
            walk(n.get("children", []))

    walk(roots)
    counts = {
        "subjects": sum(1 for n in flat if n["kind"] == "subject"),
        "textbooks": sum(1 for n in flat if n["kind"] == "textbook"),
        "chapters": sum(1 for n in flat if n["kind"] == "chapter"),
        "papers": db.q1("SELECT COUNT(*) c FROM papers")["c"],
        "questions": db.q1("SELECT COUNT(*) c FROM questions")["c"],
        "notes": db.q1("SELECT COUNT(*) c FROM study_notes")["c"],
        "resources": db.q1("SELECT COUNT(*) c FROM resources")["c"],
        "sessions": db.q1("SELECT COUNT(*) c FROM sessions")["c"],
    }
    recent_notes = [dict(r) for r in db.q(
        "SELECT sn.id, sn.node_id, sn.title, sn.content, sn.created_at, tn.title AS node_title "
        "FROM study_notes sn LEFT JOIN tree_nodes tn ON tn.id=sn.node_id ORDER BY sn.id DESC LIMIT 5")]
    recent_nodes = []
    for n in flat:
        if n["kind"] in ("textbook", "chapter"):
            recent_nodes.append({
                "id": n["id"], "kind": n["kind"], "title": n["title"],
                "updated_at": db.q1("SELECT updated_at FROM tree_nodes WHERE id=?", (n["id"],))["updated_at"] or "",
            })
    recent_nodes.sort(key=lambda x: x["updated_at"] or "", reverse=True)
    recent_nodes = recent_nodes[:6]
    prov = db.q1("SELECT name, model FROM ai_providers ORDER BY is_default DESC, id LIMIT 1")
    lib_top = []
    try:
        for name in sorted(os.listdir(LIB_DIR))[:6]:
            p = os.path.join(LIB_DIR, name)
            if not name.startswith("."):
                lib_top.append(_entry(p, name))
    except OSError:
        pass
    last_sess = db.q1(
        "SELECT id, title, mode, finished_at FROM sessions WHERE status='open' "
        "AND started_at >= datetime('now','localtime','-1 day') ORDER BY id DESC LIMIT 1")
    return {
        "counts": counts,
        "recent_notes": recent_notes,
        "recent_nodes": recent_nodes,
        "library": lib_top,
        "ai": ({"name": prov["name"], "model": prov["model"]} if prov else None),
        "current_session": ({"id": last_sess["id"], "title": last_sess["title"], "mode": last_sess["mode"]} if last_sess else None),
    }
