# -*- coding: utf-8 -*-
"""建科目 + 上传物理习题册 PDF（/api/upload 表单）+ 轮询任务，打印结果。"""
import json
import mimetypes
import os
import time
import urllib.request
import uuid

B = "http://127.0.0.1:8766"
PDF = r"D:\Users\joker\Desktop\2026版大学物理习题册-下-学生版.pdf"


def post_json(path, obj):
    req = urllib.request.Request(B + path, data=json.dumps(obj).encode(),
                                 method="POST", headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def get_json(path):
    with urllib.request.urlopen(B + path, timeout=60) as r:
        return json.load(r)


def upload(subject_id, path, title=""):
    boundary = "----x" + uuid.uuid4().hex
    name = os.path.basename(path)
    ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
    with open(path, "rb") as f:
        data = f.read()
    parts = []

    def field(k, v):
        parts.append(("--" + boundary).encode())
        parts.append(('Content-Disposition: form-data; name="%s"' % k).encode())
        parts.append(b"")
        parts.append(str(v).encode())

    field("subject_id", subject_id)
    field("title", title or os.path.splitext(name)[0])
    parts.append(("--" + boundary).encode())
    parts.append(('Content-Disposition: form-data; name="file"; filename="%s"' % name).encode())
    parts.append(("Content-Type: " + ctype).encode())
    parts.append(b"")
    parts.append(data)
    parts.append(("--" + boundary + "--").encode())
    body = b"\r\n".join(parts)
    req = urllib.request.Request(
        B + "/api/upload", data=body, method="POST",
        headers={"Content-Type": "multipart/form-data; boundary=" + boundary})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.load(r)


def main():
    subs = get_json("/api/subjects")
    sid = next((s["id"] for s in subs if s["name"] == "大学物理"), None)
    if sid is None:
        sid = post_json("/api/subjects", {"name": "大学物理"})["id"]
    print("subject", sid)
    res = upload(sid, PDF, "2026版大学物理习题册（下）")
    jid = res.get("job_id") or res.get("jid")
    pid = res.get("paper_id") or res.get("pid")
    print("upload ->", json.dumps(res, ensure_ascii=False)[:200])
    for _ in range(120):
        st = get_json("/api/jobs/%s" % jid)
        if st.get("status") in ("done", "error", "failed"):
            print("job:", json.dumps(st, ensure_ascii=False)[:300])
            break
        time.sleep(1)
    print("paper", pid, "questions", get_json("/api/papers/%d" % pid)["question_count"])


if __name__ == "__main__":
    main()
