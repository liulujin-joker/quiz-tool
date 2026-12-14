"""额外功能的路由：AI 接入（讲解/批改）+ 科目视频（B 站）。"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.parse
import urllib.request
import uuid
from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse

from . import ai, db, runner

router = APIRouter()

VIDEO_DIR = os.path.join(db.DATA_DIR, "videos")

# ------------------------------------------------------------------ AI 服务

BI, VI = "ai_providers", "videos"


def _prov(pid: int) -> dict:
    row = db.q1("SELECT * FROM ai_providers WHERE id=?", (pid,))
    if not row:
        raise HTTPException(404, "AI 服务不存在")
    return dict(row)


@router.get("/api/ai/providers")
def list_providers():
    rows = db.q("SELECT * FROM ai_providers ORDER BY id")
    return [ai.public_provider(dict(r)) for r in rows]


@router.post("/api/ai/providers")
def create_provider(payload: dict):
    name = (payload.get("name") or "").strip() or "未命名服务"
    base = (payload.get("base_url") or "").strip().rstrip("/")
    model = (payload.get("model") or "").strip()
    if not base or not model:
        raise HTTPException(400, "服务地址和模型名都必须填")
    key = payload.get("api_key") or ""
    is_def = 1 if payload.get("is_default") else 0
    if is_def:
        db.ex("UPDATE ai_providers SET is_default=0")
    pid = db.ex(
        "INSERT INTO ai_providers(name, base_url, api_key, model, temperature, max_tokens, is_default, created_at)"
        " VALUES(?,?,?,?,?,?,?,?)",
        (
            name,
            base,
            key,
            model,
            float(payload.get("temperature") or 0.3),
            int(payload.get("max_tokens") or 2048),
            is_def,
            db.now(),
        ),
    )
    return ai.public_provider(_prov(pid))


@router.patch("/api/ai/providers/{pid}")
def update_provider(pid: int, payload: dict):
    cur = _prov(pid)
    key = payload.get("api_key")
    if key is None or key == "":
        key = cur["api_key"]          # 前端传空 = 不修改
    if payload.get("is_default"):
        db.ex("UPDATE ai_providers SET is_default=0")
    db.ex(
        "UPDATE ai_providers SET name=?, base_url=?, api_key=?, model=?, temperature=?, max_tokens=?, is_default=? WHERE id=?",
        (
            (payload.get("name") or cur["name"]).strip(),
            (payload.get("base_url") or cur["base_url"]).strip().rstrip("/"),
            key,
            (payload.get("model") or cur["model"]).strip(),
            float(payload.get("temperature", cur["temperature"]) or 0.3),
            int(payload.get("max_tokens", cur["max_tokens"]) or 2048),
            1 if payload.get("is_default", cur["is_default"]) else 0,
            pid,
        ),
    )
    return ai.public_provider(_prov(pid))


@router.delete("/api/ai/providers/{pid}")
def delete_provider(pid: int):
    db.ex("DELETE FROM ai_providers WHERE id=?", (pid,))
    return {"ok": True}


@router.post("/api/ai/test")
def test_provider(payload: dict):
    pid = payload.get("provider_id")
    p = _prov(int(pid)) if pid else ai._provider_row(None)
    out = {"provider": p["name"], "model": p["model"]}
    try:
        models = ai.list_models(p)
        out["models"] = models[:20]
        out["models_count"] = len(models)
    except ai.AIError as e:
        out["models_error"] = str(e)
    try:
        reply = ai.chat(p, [{"role": "user", "content": "只回复两个字：可用"}], max_tokens=16)
        out["ok"] = True
        out["reply"] = reply.strip()[:50]
    except ai.AIError as e:
        out["ok"] = False
        out["error"] = str(e)
    return out


def _sse(piece: str) -> str:
    # 用 \u0000 转义换行，前端按行切
    return "data: " + json.dumps({"delta": piece}, ensure_ascii=False) + "\n\n"


@router.post("/api/ai/explain")
def explain(payload: dict):
    qid = int(payload.get("question_id") or 0)
    row = db.q1("SELECT * FROM questions WHERE id=?", (qid,))
    if not row:
        raise HTTPException(404, "题目不存在")
    q = dict(row)
    q["options"] = db.load_json(q.get("options") or "[]", [])
    style = payload.get("style") or "normal"
    pid = payload.get("provider_id")
    p = _prov(int(pid)) if pid else ai._provider_row(None)
    msgs = ai.explain_messages(q, style)

    def gen():
        buf = []
        try:
            yield _sse("")  # 先发一个空包，前端好切流
            for piece in ai.chat_stream(p, msgs):
                buf.append(piece)
                yield _sse(piece)
            text = "".join(buf).strip()
            if text:
                ai.save_note(qid, "explain", text, p["name"])
            yield "data: " + json.dumps({"done": True, "provider": p["name"]}, ensure_ascii=False) + "\n\n"
        except ai.AIError as e:
            yield "data: " + json.dumps({"error": str(e)}, ensure_ascii=False) + "\n\n"
        except Exception as e:  # 网络中断等
            yield "data: " + json.dumps({"error": f"生成中断：{e}"}, ensure_ascii=False) + "\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@router.get("/api/ai/notes/{qid}")
def get_notes(qid: int, kind: str = "explain"):
    row = ai.latest_note(qid, kind)
    return {"note": row["content"] if row else "", "created_at": row["created_at"] if row else ""}


@router.post("/api/ai/grade")
def grade(payload: dict):
    qid = int(payload.get("question_id") or 0)
    row = db.q1("SELECT * FROM questions WHERE id=?", (qid,))
    if not row:
        raise HTTPException(404, "题目不存在")
    q = dict(row)
    q["options"] = db.load_json(q.get("options") or "[]", [])
    user_answer = (payload.get("user_answer") or "").strip()
    if not user_answer:
        return {"score": 0, "comment": "没写答案", "provider": ""}
    pid = payload.get("provider_id")
    p = _prov(int(pid)) if pid else ai._provider_row(None)
    full = float(q.get("score") or 0) or 5
    try:
        text = ai.chat(p, ai.grade_messages(q, user_answer), max_tokens=400)
    except ai.AIError as e:
        raise HTTPException(502, str(e))
    res = ai.parse_grade(text, full)
    res["full"] = full
    res["provider"] = p["name"]
    res["raw"] = text[:600]
    ai.save_note(qid, "grade", json.dumps(res, ensure_ascii=False), p["name"])
    return res


# ------------------------------------------------------------------ 视频

BV_RE = re.compile(r"(BV[0-9A-Za-z]{10})")
EP_RE = re.compile(r"ep(\d+)", re.I)


def _video_dict(r) -> dict:
    d = dict(r)
    d["embed"] = (
        f"https://player.bilibili.com/player.html?bvid={d['bvid']}&page={d.get('page') or 1}"
        "&high_quality=1&danmaku=0&autoplay=0"
        if d.get("bvid")
        else ""
    )
    d["exists"] = bool(d.get("local_path")) and os.path.exists(d.get("local_path") or "")
    return d


@router.get("/api/videos")
def list_videos(subject_id: int):
    rows = db.q("SELECT * FROM videos WHERE subject_id=? ORDER BY sort, id", (subject_id,))
    return [_video_dict(r) for r in rows]


@router.post("/api/videos")
def add_video(payload: dict):
    sid = int(payload.get("subject_id") or 0)
    if not db.q1("SELECT id FROM subjects WHERE id=?", (sid,)):
        raise HTTPException(404, "科目不存在")
    url = (payload.get("url") or "").strip()
    if not url:
        raise HTTPException(400, "请填 B 站链接或 BV 号")
    m = BV_RE.search(url)
    bvid = m.group(1) if m else (url if url.startswith("BV") else "")
    if not bvid:
        raise HTTPException(400, "没认出 BV 号，把完整链接粘进来（https://www.bilibili.com/video/BV....）")
    page = payload.get("page") or 1
    title = (payload.get("title") or "").strip()
    if not title:
        title = _fetch_title(bvid) or bvid
    vid = db.ex(
        "INSERT INTO videos(subject_id, title, url, bvid, page, note, created_at) VALUES(?,?,?,?,?,?,?)",
        (sid, title, url, bvid, int(page), payload.get("note", ""), db.now()),
    )
    return _video_dict(db.q1("SELECT * FROM videos WHERE id=?", (vid,)))


def _fetch_title(bvid: str) -> str:
    try:
        req = urllib.request.Request(
            "https://api.bilibili.com/x/web-interface/view?bvid=" + bvid,
            headers={"User-Agent": "Mozilla/5.0", "Referer": "https://www.bilibili.com"},
        )
        with urllib.request.urlopen(req, timeout=8) as r:
            data = json.load(r)
        return (data.get("data") or {}).get("title") or ""
    except Exception:
        return ""


@router.patch("/api/videos/{vid}")
def update_video(vid: int, payload: dict):
    cur = db.q1("SELECT * FROM videos WHERE id=?", (vid,))
    if not cur:
        raise HTTPException(404, "视频不存在")
    c = dict(cur)
    db.ex(
        "UPDATE videos SET title=?, page=?, note=?, sort=? WHERE id=?",
        (
            (payload.get("title") or c["title"]).strip(),
            int(payload.get("page", c["page"]) or 1),
            payload.get("note", c["note"]),
            int(payload.get("sort", c["sort"]) or 0),
            vid,
        ),
    )
    return _video_dict(db.q1("SELECT * FROM videos WHERE id=?", (vid,)))


@router.delete("/api/videos/{vid}")
def delete_video(vid: int):
    row = db.q1("SELECT * FROM videos WHERE id=?", (vid,))
    if row and row["local_path"] and os.path.exists(row["local_path"]):
        try:
            os.remove(row["local_path"])
        except Exception:
            pass
    db.ex("DELETE FROM videos WHERE id=?", (vid,))
    return {"ok": True}


# ---- 下载（yt-dlp，可选）

DL_JOBS: dict[str, dict] = {}
DL_LOCK = threading.Lock()


def _dl_update(jid: str, **kw):
    with DL_LOCK:
        if jid in DL_JOBS:
            DL_JOBS[jid].update(kw)


def _ytdlp() -> str:
    for name in ("yt-dlp", "yt-dlp.exe"):
        p = shutil.which(name)
        if p:
            return p
    raise HTTPException(400, "没找到 yt-dlp，先 pip install yt-dlp")


@router.post("/api/videos/{vid}/download")
def download_video(vid: int):
    row = db.q1("SELECT * FROM videos WHERE id=?", (vid,))
    if not row:
        raise HTTPException(404, "视频不存在")
    v = dict(row)
    if not v.get("bvid"):
        raise HTTPException(400, "只有 B 站视频能下载")
    exe = _ytdlp()
    os.makedirs(os.path.join(VIDEO_DIR, str(vid)), exist_ok=True)
    jid = uuid.uuid4().hex[:12]
    with DL_LOCK:
        DL_JOBS[jid] = {"status": "running", "pct": 0, "msg": "开始下载…", "path": ""}

    def work():
        url = f"https://www.bilibili.com/video/{v['bvid']}?p={v.get('page') or 1}"
        out_tpl = os.path.join(VIDEO_DIR, str(vid), "%(title).80s.%(ext)s")
        has_ffmpeg = bool(shutil.which("ffmpeg"))
        args = [exe, "--no-playlist", "-o", out_tpl, "--newline", "--no-warnings"]
        args += ["-f", "bv*+ba/b"] if has_ffmpeg else ["-f", "b"]
        args.append(url)
        try:
            proc = subprocess.Popen(
                args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                encoding="utf-8", errors="ignore",
            )
            last = ""
            for line in proc.stdout:  # type: ignore[union-attr]
                line = line.strip()
                if not line:
                    continue
                last = line
                m = re.search(r"\[download\]\s+([\d.]+)%", line)
                if m:
                    _dl_update(jid, pct=min(99, int(float(m.group(1)))), msg=line[:120])
                elif line.startswith("[Merger]") or line.startswith("[ExtractAudio]"):
                    _dl_update(jid, pct=99, msg="合并中…")
                elif "has already been downloaded" in line:
                    _dl_update(jid, msg="已存在，跳过下载")
            proc.wait()
            files = [
                os.path.join(VIDEO_DIR, str(vid), f)
                for f in os.listdir(os.path.join(VIDEO_DIR, str(vid)))
                if not f.endswith((".part", ".ytdl"))
            ]
            if proc.returncode == 0 and files:
                path = max(files, key=os.path.getsize)
                db.ex("UPDATE videos SET local_path=? WHERE id=?", (path, vid))
                _dl_update(jid, status="done", pct=100, msg="下载完成", path=path)
            else:
                _dl_update(jid, status="error", pct=100, msg=last[:200] or "下载失败")
        except Exception as e:
            _dl_update(jid, status="error", pct=100, msg=str(e)[:200])

    threading.Thread(target=work, daemon=True).start()
    return {"job_id": jid}


@router.get("/api/videos/jobs/{jid}")
def dl_job(jid: str):
    with DL_LOCK:
        j = DL_JOBS.get(jid)
    if not j:
        raise HTTPException(404, "任务不存在")
    return j


@router.get("/api/videos/file/{vid}")
def video_file(vid: int):
    row = db.q1("SELECT local_path FROM videos WHERE id=?", (vid,))
    if not row or not row["local_path"] or not os.path.exists(row["local_path"]):
        raise HTTPException(404, "本地文件不存在")
    from fastapi.responses import FileResponse

    return FileResponse(row["local_path"])


# ------------------------------------------------------------------ 简化配置：预设厂商

AI_PRESETS_LIST = [
    {"id": "deepseek", "name": "DeepSeek", "base_url": "https://api.deepseek.com/v1",
     "models": ["deepseek-chat", "deepseek-reasoner"], "key_url": "https://platform.deepseek.com/api_keys"},
    {"id": "openai", "name": "OpenAI", "base_url": "https://api.openai.com/v1",
     "models": ["gpt-4o-mini", "gpt-4o", "gpt-4.1-mini"], "key_url": "https://platform.openai.com/api-keys"},
    {"id": "dashscope", "name": "通义千问", "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
     "models": ["qwen-plus", "qwen-max", "qwen-turbo"], "key_url": "https://bailian.console.aliyun.com/"},
    {"id": "moonshot", "name": "Kimi", "base_url": "https://api.moonshot.cn/v1",
     "models": ["moonshot-v1-8k", "moonshot-v1-32k"], "key_url": "https://platform.moonshot.cn/console/api-keys"},
    {"id": "zhipu", "name": "智谱 GLM", "base_url": "https://open.bigmodel.cn/api/paas/v4",
     "models": ["glm-4-flash", "glm-4-plus"], "key_url": "https://open.bigmodel.cn/usercenter/apikeys"},
    {"id": "siliconflow", "name": "硅基流动", "base_url": "https://api.siliconflow.cn/v1",
     "models": ["deepseek-ai/DeepSeek-V3", "Qwen/Qwen2.5-7B-Instruct"],
     "key_url": "https://cloud.siliconflow.cn/account/ak"},
    {"id": "ollama", "name": "本地 Ollama（免费、不联网）", "base_url": "http://127.0.0.1:11434/v1",
     "models": ["qwen2.5:7b", "llama3.1:8b"], "key_url": "https://ollama.com/download"},
    {"id": "custom", "name": "自定义 / 其它兼容接口", "base_url": "", "models": [], "key_url": ""},
]


@router.get("/api/ai/presets")
def ai_presets():
    return {"presets": AI_PRESETS_LIST, "configured": len(db.q("SELECT id FROM ai_providers"))}


@router.post("/api/ai/providers/preset")
def create_from_preset(payload: dict):
    pid = (payload.get("preset") or "custom").strip()
    preset = next((p for p in AI_PRESETS_LIST if p["id"] == pid), None)
    if not preset:
        raise HTTPException(400, "不认识的厂商")
    base = (payload.get("base_url") or preset["base_url"] or "").strip().rstrip("/")
    model = (payload.get("model") or "").strip()
    if not base:
        raise HTTPException(400, "自定义厂商要填服务地址")
    key = (payload.get("api_key") or "").strip()
    if preset["id"] == "ollama":
        key = key or "ollama"     # 本地服务不需要 key，但协议要求非空
        if not model:
            # 本地装了哪个模型就用哪个，别默认一个没下载的
            try:
                installed = ai.list_models({"base_url": base, "api_key": key})
                if installed:
                    model = installed[0]
            except Exception:
                pass
    if not model:
        model = (preset["models"] or ["gpt-4o-mini"])[0]
    if not key:
        raise HTTPException(400, "要填 API Key")
    name = (payload.get("name") or preset["name"]).strip()
    if payload.get("is_default", True):
        db.ex("UPDATE ai_providers SET is_default=0")
    newid = db.ex(
        "INSERT INTO ai_providers(name, base_url, api_key, model, temperature, max_tokens, is_default, created_at)"
        " VALUES(?,?,?,?,?,?,?,?)",
        (name, base, key, model, float(payload.get("temperature") or 0.3),
         int(payload.get("max_tokens") or 2048), 1 if payload.get("is_default", True) else 0, db.now()),
    )
    return ai.public_provider(_prov(newid))


@router.get("/api/ai/providers/{pid}/models")
def provider_models(pid: int):
    p = _prov(pid)
    try:
        models = ai.list_models(p)
        return {"ok": True, "models": models}
    except ai.AIError as e:
        return {"ok": False, "models": [], "error": str(e)}


# ------------------------------------------------------------------ 外观设置

DEF_APPEAR = {
    "font_family": '"Segoe UI", "Microsoft YaHei UI", system-ui, sans-serif',
    "font_size": 15,
    "line_height": 1.7,
    "radius": 12,
    "accent": "#2563eb",
    "text": "#1a1d23",
    "bg": "#f5f6f8",
    "card": "#ffffff",
    "sidebar": "#171b26",
    "wallpaper": "",
    "wallpaper_blur": 0,
    "wallpaper_dim": 0.72,
}


@router.get("/api/settings/appearance")
def get_appearance():
    raw = db.q1("SELECT value FROM settings WHERE key='appearance'")
    data = dict(DEF_APPEAR)
    if raw:
        try:
            data.update(db.load_json(raw["value"] or "{}", {}))
        except Exception:
            pass
    return data


@router.post("/api/settings/appearance")
def save_appearance(payload: dict):
    cur = get_appearance()
    for k, v in (payload or {}).items():
        if k in DEF_APPEAR:
            cur[k] = v
    db.ex("INSERT INTO settings(key,value,updated_at) VALUES('appearance',?,?) "
          "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
          (json.dumps(cur, ensure_ascii=False), db.now()))
    return cur


@router.post("/api/settings/wallpaper")
async def upload_wallpaper(file: UploadFile = File(...)):
    import shutil as _sh
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in (".jpg", ".jpeg", ".png", ".webp", ".gif"):
        raise HTTPException(400, "只支持 jpg/png/webp/gif")
    d = os.path.join(db.DATA_DIR, "wallpaper")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, "wall" + ext)
    with open(path, "wb") as f:
        f.write(await file.read())
    cur = get_appearance()
    cur["wallpaper"] = f"/api/settings/wallpaper?v={int(time.time())}"
    db.ex("INSERT INTO settings(key,value,updated_at) VALUES('appearance',?,?) "
          "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
          (json.dumps(cur, ensure_ascii=False), db.now()))
    return cur


@router.get("/api/settings/wallpaper")
def get_wallpaper():
    d = os.path.join(db.DATA_DIR, "wallpaper")
    if not os.path.isdir(d):
        raise HTTPException(404, "没有壁纸")
    for f in sorted(os.listdir(d), reverse=True):
        p = os.path.join(d, f)
        if os.path.isfile(p):
            from fastapi.responses import FileResponse

            return FileResponse(p, headers={"Cache-Control": "no-cache"})
    raise HTTPException(404, "没有壁纸")


@router.delete("/api/settings/wallpaper")
def del_wallpaper():
    d = os.path.join(db.DATA_DIR, "wallpaper")
    if os.path.isdir(d):
        shutil.rmtree(d, ignore_errors=True)
    cur = get_appearance()
    cur["wallpaper"] = ""
    db.ex("INSERT INTO settings(key,value,updated_at) VALUES('appearance',?,?) "
          "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
          (json.dumps(cur, ensure_ascii=False), db.now()))
    return cur

# ------------------------------------------------------------------ 自定义字体

FONT_DIR = os.path.join(db.DATA_DIR, "fonts")
os.makedirs(FONT_DIR, exist_ok=True)
FONT_EXT = {".ttf", ".otf", ".woff", ".woff2"}
_FONT_MAGIC = (b"\x00\x01\x00\x00", b"OTTO", b"true", b"ttcf", b"wOFF", b"wOF2")


def _font_rows() -> list:
    out = []
    for fn in sorted(os.listdir(FONT_DIR)):
        p = os.path.join(FONT_DIR, fn)
        if not os.path.isfile(p):
            continue
        ext = os.path.splitext(fn)[1].lower()
        if ext not in FONT_EXT:
            continue
        fid, _, label = fn.partition("__")
        out.append({
            "id": fid,
            "label": os.path.splitext(label or fn)[0],
            "format": ext.lstrip("."),
            "size": os.path.getsize(p),
            "url": "/fonts/" + urllib.parse.quote(fn),
            "css_family": "qfont-" + fid,
        })
    return out


@router.get("/api/settings/fonts")
def list_fonts():
    return _font_rows()


@router.post("/api/settings/fonts")
async def upload_font(file: UploadFile = File(...), label: str = Form("")):
    raw = await file.read()
    if not raw:
        raise HTTPException(400, "空文件")
    if len(raw) > 24 * 1024 * 1024:
        raise HTTPException(413, "字体文件超过 24MB，换个子集版本吧")
    ext = (os.path.splitext(file.filename or "")[1] or "").lower()
    if ext not in FONT_EXT:
        raise HTTPException(400, "只接受 .ttf / .otf / .woff / .woff2")
    if raw[:4] not in _FONT_MAGIC:
        raise HTTPException(400, "文件头不像字体，可能选错了文件")
    fid = uuid.uuid4().hex[:10]
    name = (label or os.path.splitext(os.path.basename(file.filename or ""))[0] or "自定义字体")
    name = re.sub(r'[\\/:*?"<>|]+', "_", name.strip())[:40]
    fn = fid + "__" + name + ext
    with open(os.path.join(FONT_DIR, fn), "wb") as f:
        f.write(raw)
    row = next((f for f in _font_rows() if f["id"] == fid), None)
    return row or {"ok": True}


@router.delete("/api/settings/fonts/{fid}")
def delete_font(fid: str):
    for fn in os.listdir(FONT_DIR):
        if fn.startswith(fid + "__"):
            os.remove(os.path.join(FONT_DIR, fn))
            return {"ok": True}
    raise HTTPException(404, "没有这个字体")

# ------------------------------------------------------------------ 编程题：真跑

@router.post("/api/code/run")
def code_run(payload: dict):
    """真跑一段代码。带 question_id 时按该题测试用例逐个跑；不带则自由运行。"""
    code = payload.get("code") or ""
    qid = payload.get("question_id")
    try:
        if qid:
            row = db.q1("SELECT * FROM questions WHERE id=?", (int(qid),))
            if not row:
                raise HTTPException(404, "题目不存在")
            extra = db.load_json(row["extra"] or "{}", {}) or {}
            lang = payload.get("lang") or extra.get("lang") or "python"
            tests = extra.get("tests") or []
            if tests:
                out = runner.run_tests(code, lang, tests, timeout=float(payload.get("timeout") or 5))
                return {"ok": True, "lang": lang, **out}
            # 没有测试用例：退回自由运行（有 stdin 字段就用它）
            r = runner.run_code({"code": code, "lang": lang, "stdin": payload.get("stdin") or ""})
            return {"ok": True, "tests": [], "total": 0, "passed": 0, "all_passed": False, **r}
        r = runner.run_code(payload)
        return {"ok": True, **r}
    except runner.RunnerError as e:
        raise HTTPException(400, str(e))


# ------------------------------------------------------------------ 做题时：AI 现场给答案

@router.post("/api/ai/answer")
def ai_answer(payload: dict):
    """做题/对答案时按需让 AI 现场解这道题（不改题目的标准答案，只存 AI 笔记）。"""
    qid = int(payload.get("question_id") or 0)
    force = bool(payload.get("force"))
    row = db.q1("SELECT * FROM questions WHERE id=?", (qid,))
    if not row:
        raise HTTPException(404, "题目不存在")
    if not force:
        note = ai.latest_note(qid, "answer")
        if note and note.get("content"):
            try:
                data = json.loads(note["content"])
                data["cached"] = True
                return data
            except Exception:
                pass
    q = dict(row)
    q["options"] = db.load_json(q.get("options") or "[]", [])
    try:
        p = ai._provider_row(None)
    except ai.AIError as e:
        raise HTTPException(400, str(e))
    try:
        raw = ai.chat(p, ai.solve_messages(q), max_tokens=900, temperature=0.1)
    except ai.AIError as e:
        raise HTTPException(502, str(e))
    data = ai.parse_solve(raw, q.get("qtype") or "")
    if not (data.get("answer") or "").strip():
        raise HTTPException(502, "AI 没给出可用的答案，换个模型或重试")
    data["provider"] = p.get("name", "")
    data["model"] = p.get("model", "")
    # 只保留最近一份
    db.ex("DELETE FROM ai_notes WHERE question_id=? AND kind='answer'", (qid,))
    ai.save_note(qid, "answer", json.dumps(data, ensure_ascii=False), p.get("name", ""))
    data["cached"] = False
    return data
