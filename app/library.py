"""读书：本地书库（PDF/EPUB/TXT）+ Gutenberg 公版书 + Z-Library 个人域名探测。"""
from __future__ import annotations

import html as html_lib
import io
import json
import os
import posixpath
import re
import urllib.parse
import urllib.request
import zipfile
from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

from . import db

router = APIRouter()

BOOK_DIR = os.path.join(db.DATA_DIR, "books")
os.makedirs(BOOK_DIR, exist_ok=True)

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122 Safari/537.36"
FMT_EXT = {"pdf": ".pdf", "epub": ".epub", "txt": ".txt", "md": ".md"}


# ------------------------------------------------------------------ 设置读写

def get_setting(key: str, default: str = "") -> str:
    row = db.q1("SELECT value FROM settings WHERE key=?", (key,))
    return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    db.ex(
        "INSERT INTO settings(key,value,updated_at) VALUES(?,?,?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
        (key, value, db.now()),
    )


# ------------------------------------------------------------------ 书库

def _book_dict(r) -> dict:
    d = dict(r)
    d["exists"] = bool(d.get("path")) and os.path.exists(d["path"])
    d["size_mb"] = round((d.get("size") or 0) / 1048576, 2)
    return d


@router.get("/api/books")
def list_books(subject_id: Optional[int] = None):
    if subject_id:
        rows = db.q("SELECT * FROM books WHERE subject_id=? ORDER BY id DESC", (subject_id,))
    else:
        rows = db.q("SELECT * FROM books ORDER BY id DESC")
    return [_book_dict(r) for r in rows]


@router.post("/api/books/upload")
async def upload_book(
    file: UploadFile = File(...),
    title: str = Form(""),
    author: str = Form(""),
    subject_id: str = Form(""),
):
    name = file.filename or "book"
    ext = os.path.splitext(name)[1].lower().lstrip(".")
    if ext not in ("pdf", "epub", "txt", "md"):
        raise HTTPException(400, f"只支持 pdf / epub / txt / md，收到 .{ext}")
    data = await file.read()
    if not data:
        raise HTTPException(400, "文件是空的")
    if ext == "pdf" and not data[:5].startswith(b"%PDF"):
        raise HTTPException(400, "这不是有效的 PDF")
    if ext == "epub" and not data[:2] == b"PK":
        raise HTTPException(400, "这不是有效的 EPUB（应为一个 zip 包）")
    sid = int(subject_id) if str(subject_id).strip().isdigit() else None
    bid = db.ex(
        "INSERT INTO books(title,author,format,path,size,source,subject_id,created_at) VALUES(?,?,?,?,?,?,?,?)",
        (
            (title or os.path.splitext(name)[0] or "未命名").strip()[:120],
            (author or "").strip()[:60],
            ext,
            "",
            len(data),
            "upload",
            sid,
            db.now(),
        ),
    )
    path = os.path.join(BOOK_DIR, f"{bid}{FMT_EXT[ext]}")
    with open(path, "wb") as f:
        f.write(data)
    db.ex("UPDATE books SET path=? WHERE id=?", (path, bid))
    return _book_dict(db.q1("SELECT * FROM books WHERE id=?", (bid,)))


@router.patch("/api/books/{bid}")
def update_book(bid: int, payload: dict):
    cur = db.q1("SELECT * FROM books WHERE id=?", (bid,))
    if not cur:
        raise HTTPException(404, "书不存在")
    c = dict(cur)
    db.ex(
        "UPDATE books SET title=?, author=?, note=?, read_pos=?, subject_id=? WHERE id=?",
        (
            (payload.get("title") or c["title"]).strip(),
            (payload.get("author", c["author"]) or "").strip(),
            payload.get("note", c["note"]),
            payload.get("read_pos", c["read_pos"]),
            payload.get("subject_id", c["subject_id"]),
            bid,
        ),
    )
    return _book_dict(db.q1("SELECT * FROM books WHERE id=?", (bid,)))


@router.delete("/api/books/{bid}")
def delete_book(bid: int):
    row = db.q1("SELECT * FROM books WHERE id=?", (bid,))
    if row and row["path"] and os.path.exists(row["path"]):
        try:
            os.remove(row["path"])
        except OSError:
            pass
    db.ex("DELETE FROM books WHERE id=?", (bid,))
    return {"ok": True}


@router.get("/api/books/{bid}/file")
def book_file(bid: int):
    row = db.q1("SELECT * FROM books WHERE id=?", (bid,))
    if not row or not row["path"] or not os.path.exists(row["path"]):
        raise HTTPException(404, "文件不存在（可能被删了）")
    media = {"pdf": "application/pdf", "epub": "application/epub+zip",
             "txt": "text/plain; charset=utf-8", "md": "text/markdown; charset=utf-8"}
    return FileResponse(row["path"], media_type=media.get(row["format"], "application/octet-stream"))


# ------------------------------------------------------------------ EPUB 解析

_IMG_TAG = re.compile(r"<img\b[^>]*>", re.I)
_SRC_ATTR = re.compile(r'(src|href)\s*=\s*["\']([^"\']+)["\']', re.I)


def _epub_root(zf: zipfile.ZipFile) -> str:
    try:
        cont = zf.read("META-INF/container.xml").decode("utf-8", "ignore")
        m = re.search(r'full-path\s*=\s*"([^"]+)"', cont)
        if m:
            return m.group(1)
    except KeyError:
        pass
    for n in zf.namelist():
        if n.lower().endswith(".opf"):
            return n
    raise HTTPException(400, "这个 EPUB 里找不到 OPF（结构损坏）")


def _epub_spine(zf: zipfile.ZipFile):
    root = _epub_root(zf)
    base = posixpath.dirname(root)
    opf = zf.read(root).decode("utf-8", "ignore")
    # manifest: id -> href / media-type
    manifest = {}
    for m in re.finditer(r"<item\b([^>]*)/?>", opf, re.I | re.S):
        attrs = dict(re.findall(r'(\w[\w:-]*)\s*=\s*"([^"]*)"', m.group(1)))
        if "id" in attrs and "href" in attrs:
            manifest[attrs["id"]] = attrs
    title = ""
    tm = re.search(r"<dc:title[^>]*>(.*?)</dc:title>", opf, re.I | re.S)
    if tm:
        title = re.sub(r"<[^>]+>", "", tm.group(1)).strip()
    items = []
    for m in re.finditer(r"<itemref\b([^>]*)/?>", opf, re.I):
        attrs = dict(re.findall(r'(\w[\w:-]*)\s*=\s*"([^"]*)"', m.group(1)))
        it = manifest.get(attrs.get("idref", ""))
        if not it:
            continue
        href = urllib.parse.unquote(it["href"])
        full = posixpath.normpath(posixpath.join(base, href)) if base else href
        items.append({"href": href, "path": full, "type": it.get("media-type", "")})
    return title, items, base


def _chapter_html(zf: zipfile.ZipFile, path: str, bid: int, base: str) -> str:
    try:
        raw = zf.read(path).decode("utf-8", "ignore")
    except KeyError:
        return "<p class='muted'>（这一节读不出来）</p>"
    body = raw
    m = re.search(r"<body\b[^>]*>(.*)</body>", raw, re.I | re.S)
    if m:
        body = m.group(1)
    body = re.sub(r"<(script|style)\b.*?</\1>", "", body, flags=re.I | re.S)

    cur_dir = posixpath.dirname(path)

    def fix_src(mo):
        attr, val = mo.group(1), mo.group(2)
        if val.startswith(("http://", "https://", "data:")):
            return mo.group(0)
        if attr.lower() == "href":
            return f'href="{html_lib.escape(val)}"'
        full = posixpath.normpath(posixpath.join(cur_dir, urllib.parse.unquote(val)))
        return f'src="/api/books/{bid}/res?path={urllib.parse.quote(full)}"'

    body = _SRC_ATTR.sub(fix_src, body)
    return body


@router.get("/api/books/{bid}/res")
def book_res(bid: int, path: str):
    row = db.q1("SELECT * FROM books WHERE id=?", (bid,))
    if not row or row["format"] != "epub" or not os.path.exists(row["path"]):
        raise HTTPException(404, "资源不存在")
    with zipfile.ZipFile(row["path"]) as zf:
        try:
            data = zf.read(path)
        except KeyError:
            raise HTTPException(404, "包内没有这个文件")
    import mimetypes

    mt = mimetypes.guess_type(path)[0] or "application/octet-stream"
    from fastapi.responses import Response

    return Response(content=data, media_type=mt, headers={"Cache-Control": "max-age=86400"})


@router.get("/api/books/{bid}/manifest")
def book_manifest(bid: int):
    row = db.q1("SELECT * FROM books WHERE id=?", (bid,))
    if not row:
        raise HTTPException(404, "书不存在")
    b = _book_dict(row)
    if b["format"] == "pdf":
        return {"format": "pdf", "title": b["title"], "url": f"/api/books/{bid}/file"}
    if b["format"] in ("txt", "md"):
        with open(b["path"], "rb") as f:
            text = f.read().decode("utf-8", "ignore")
        return {"format": b["format"], "title": b["title"], "text": text, "pos": b["read_pos"]}
    # epub
    try:
        with zipfile.ZipFile(b["path"]) as zf:
            title, items, base = _epub_spine(zf)
            toc = []
            for i, it in enumerate(items):
                name = it["href"].split("/")[-1].rsplit(".", 1)[0]
                toc.append({"index": i, "title": name, "type": it["type"]})
            return {
                "format": "epub",
                "title": title or b["title"],
                "toc": toc,
                "count": len(items),
                "pos": b["read_pos"],
            }
    except zipfile.BadZipFile:
        raise HTTPException(400, "EPUB 文件损坏")


@router.get("/api/books/{bid}/chapter/{index}")
def book_chapter(bid: int, index: int):
    row = db.q1("SELECT * FROM books WHERE id=?", (bid,))
    if not row or row["format"] != "epub":
        raise HTTPException(404, "不是 EPUB")
    with zipfile.ZipFile(row["path"]) as zf:
        title, items, base = _epub_spine(zf)
        if index < 0 or index >= len(items):
            raise HTTPException(404, "章节超出范围")
        body = _chapter_html(zf, items[index]["path"], bid, base)
        return {"index": index, "total": len(items), "html": body,
                "title": items[index]["href"].split("/")[-1].rsplit(".", 1)[0]}


# ------------------------------------------------------------------ Gutenberg

GUT_SEARCH = "https://www.gutenberg.org/ebooks/search/?query={q}"
_ROW = re.compile(r'<li class="booklink">(.*?)</li>', re.S)
_HREF = re.compile(r'href="/ebooks/(\d+)"')
_TITLE = re.compile(r'class="title">(.*?)</span>', re.S)
_SUB = re.compile(r'class="subtitle">(.*?)</span>', re.S)


def _strip(s: str) -> str:
    return html_lib.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()


@router.get("/api/books/gutenberg/search")
def gut_search(q: str):
    if not q.strip():
        return {"items": [], "source": "gutenberg"}
    url = GUT_SEARCH.format(q=urllib.parse.quote(q))
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            page = r.read().decode("utf-8", "ignore")
    except Exception as e:
        raise HTTPException(502, f"Gutenberg 连不上：{e}")
    items = []
    for row in _ROW.findall(page):
        m = _HREF.search(row)
        if not m:
            continue
        items.append({
            "id": m.group(1),
            "title": _strip((_TITLE.search(row) or [None, ""])[1]) or "(无标题)",
            "author": _strip((_SUB.search(row) or [None, ""])[1]),
        })
        if len(items) >= 20:
            break
    return {"items": items, "source": "gutenberg"}


@router.post("/api/books/gutenberg/{gid}")
def gut_download(gid: str):
    if not gid.isdigit():
        raise HTTPException(400, "编号不对")
    meta_url = f"https://www.gutenberg.org/ebooks/{gid}"
    title, author = "", ""
    try:
        req = urllib.request.Request(meta_url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=15) as r:
            page = r.read().decode("utf-8", "ignore")
        tm = re.search(r"<title>(.*?)</title>", page, re.S)
        if tm:
            title = _strip(tm.group(1)).replace(" | Project Gutenberg", "")
    except Exception:
        pass
    # 首选 txt（体积小、直接可读），失败再试 epub
    for suffix, fmt in ((f"/cache/epub/{gid}/pg{gid}.txt", "txt"),
                        (f"/ebooks/{gid}.epub3.images", "epub"),
                        (f"/ebooks/{gid}.epub.images", "epub")):
        try:
            req = urllib.request.Request(meta_url.replace(f"/ebooks/{gid}", suffix),
                                         headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                data = r.read()
            if not data or len(data) < 200:
                continue
        except Exception:
            continue
        bid = db.ex(
            "INSERT INTO books(title,author,format,path,size,source,created_at) VALUES(?,?,?,?,?,?,?)",
            (title or f"Gutenberg #{gid}", author, fmt, "", len(data), "gutenberg", db.now()),
        )
        path = os.path.join(BOOK_DIR, f"{bid}{FMT_EXT[fmt]}")
        with open(path, "wb") as f:
            f.write(data)
        db.ex("UPDATE books SET path=? WHERE id=?", (path, bid))
        db.ex("UPDATE books SET note=? WHERE id=?", (f"gutenberg:{gid}", bid))
        return _book_dict(db.q1("SELECT * FROM books WHERE id=?", (bid,)))
    raise HTTPException(502, "这本书没有可下载的 txt/epub 版本（可能只有 html 或正在维护）")


# ------------------------------------------------------------------ Z-Library

def _zlib_cfg():
    domain = get_setting("zlib_domain", "").strip().rstrip("/")
    cookie = get_setting("zlib_cookie", "").strip()
    return domain, cookie


@router.get("/api/books/zlib/status")
def zlib_status():
    domain, cookie = _zlib_cfg()
    domains = [d for d in [domain, "https://z-library.sk", "https://zh.z-library.sk", "https://zlib.pub"] if d]
    probes = []
    for d in dict.fromkeys(domains):
        ok, detail = False, ""
        try:
            req = urllib.request.Request(d + "/", headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=3.5) as r:
                ok = 200 <= r.status < 400
                detail = f"HTTP {r.status}"
        except Exception as e:
            detail = str(e)[:90]
        probes.append({"domain": d, "ok": ok, "detail": detail})
    return {
        "configured": bool(domain),
        "has_cookie": bool(cookie),
        "probes": probes,
        "reachable": any(p["ok"] for p in probes),
        "hint": "域名不可达时，界面里的 Z-Library 检索只能走你自己的代理/个人域名；本工具不内置任何代理。",
    }


@router.post("/api/books/zlib/search")
def zlib_search(payload: dict):
    q = (payload.get("q") or "").strip()
    if not q:
        return {"items": [], "reachable": False, "error": "先输关键词"}
    domain, cookie = _zlib_cfg()
    if not domain:
        return {"items": [], "reachable": False,
                "error": "还没配置个人域名。Z-Library 登录后会给一个只属于你的域名，填到设置里。"}
    url = f"{domain}/s/{urllib.parse.quote(q)}"
    headers = {"User-Agent": UA}
    if cookie:
        headers["Cookie"] = cookie
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=12) as r:
            page = r.read().decode("utf-8", "ignore")
    except Exception as e:
        return {"items": [], "reachable": False, "error": f"访问 {domain} 失败：{str(e)[:120]}"}
    items = []
    for blk in re.findall(r'<div class="book-item".*?</div>\s*</div>', page, re.S)[:20]:
        t = re.search(r'class="title"[^>]*>(.*?)<', blk, re.S)
        a = re.search(r'class="authors"[^>]*>(.*?)<', blk, re.S)
        l = re.search(r'href="(/book/[^"]+)"', blk)
        if t and l:
            items.append({
                "title": _strip(t.group(1)),
                "author": _strip(a.group(1)) if a else "",
                "url": domain + l.group(1),
            })
    return {"items": items, "reachable": True, "note": "解析规则按常见主题写的，站点改版会失效；点链接在浏览器里下载，再回到本页上传。"}


@router.post("/api/books/zlib/config")
def zlib_config(payload: dict):
    if "domain" in payload:
        set_setting("zlib_domain", (payload.get("domain") or "").strip().rstrip("/"))
    if "cookie" in payload:
        set_setting("zlib_cookie", (payload.get("cookie") or "").strip())
    d, c = _zlib_cfg()
    return {"domain": d, "has_cookie": bool(c)}
