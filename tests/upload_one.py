# -*- coding: utf-8 -*-
"""上传单个文件：python tests/upload_one.py <file> <subject_id> [title]"""
import io
import json
import mimetypes
import os
import sys
import time
import urllib.request
import uuid

BASE = "http://127.0.0.1:8766"


def post_multipart(path, fields, file_field, file_path):
    boundary = "----qw" + uuid.uuid4().hex
    body = io.BytesIO()

    def w(s):
        body.write(s if isinstance(s, bytes) else s.encode("utf-8"))

    for k, v in fields.items():
        w(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n")
    name = os.path.basename(file_path)
    ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
    w(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{file_field}\"; filename=\"{name}\"\r\n"
      f"Content-Type: {ctype}\r\n\r\n")
    w(open(file_path, "rb").read())
    w(f"\r\n--{boundary}--\r\n")
    r = urllib.request.Request(BASE + path, data=body.getvalue(), method="POST",
                              headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(r, timeout=180) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get(path):
    with urllib.request.urlopen(BASE + path, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def main():
    f = sys.argv[1]
    sid = int(sys.argv[2])
    title = sys.argv[3] if len(sys.argv) > 3 else os.path.splitext(os.path.basename(f))[0]
    up = post_multipart("/api/upload", {"subject_id": sid, "title": title}, "file", f)
    jid = up["job_id"]
    job = None
    for _ in range(120):
        job = get(f"/api/jobs/{jid}")
        if job.get("status") in ("done", "error", "failed"):
            break
        time.sleep(0.5)
    print(json.dumps(job, ensure_ascii=False)[:400])
    pid = (job.get("result") or {}).get("paper_id")
    print("paper_id", pid)
    qs = get(f"/api/papers/{pid}/questions")
    for q in qs:
        print(q["seq"], q["qtype"], (q["stem"] or "")[:80].replace("\n", " "), "|", q["answer"])


if __name__ == "__main__":
    main()
