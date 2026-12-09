# -*- coding: utf-8 -*-
"""导出/导入回归 + 非法文件容错。用法：python tests/roundtrip.py"""
import json
import os
import sys
import time
import urllib.request

BASE = "http://127.0.0.1:8766"
HERE = os.path.dirname(os.path.abspath(__file__))


def req(method, path, data=None):
    body = json.dumps(data).encode("utf-8") if data is not None else None
    r = urllib.request.Request(BASE + path, data=body, method=method,
                               headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=60) as resp:
            raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw.strip() else {}, 200
    except urllib.error.HTTPError as e:
        return {"error": e.read().decode("utf-8", "replace")}, e.code


def main():
    ok = True

    def check(name, cond, extra=""):
        nonlocal ok
        ok = ok and bool(cond)
        print(f"  [{'PASS' if cond else 'FAIL'}] {name} {extra}")

    subs, _ = req("GET", "/api/subjects")
    sid = subs[0]["id"]
    before, _ = req("GET", f"/api/subjects/{sid}/papers")
    q_before = sum(len(req("GET", f"/api/papers/{p['id']}/questions")[0]) for p in before)

    # 导出
    r = urllib.request.Request(BASE + f"/api/export?subject_id={sid}")
    with urllib.request.urlopen(r, timeout=60) as resp:
        blob = json.loads(resp.read().decode("utf-8"))
    check("导出结构", "papers" in blob and "subject" in blob, f"{len(blob.get('papers', []))} 卷")

    # 改个名字再导入，避免与源科目重名
    blob["subject"]["name"] = blob["subject"]["name"] + "-导入" + time.strftime("%H%M%S")
    imported, code = req("POST", "/api/import", blob)
    check("导入成功", code == 200 and imported.get("ok"), str(imported)[:120])
    newsid = imported.get("subject_id")
    after, _ = req("GET", f"/api/subjects/{newsid}/papers") if newsid else ([], 0)
    q_after = sum(len(req("GET", f"/api/papers/{p['id']}/questions")[0]) for p in after)
    check("卷数一致", len(before) == len(after), f"{len(before)} -> {len(after)}")
    check("题数一致", q_before == q_after, f"{q_before} -> {q_after}")

    # 假 .doc 应给明确错误而不是崩溃
    import io
    boundary = "----rt"
    buf = io.BytesIO()
    def w(s):
        buf.write(s.encode("utf-8") if isinstance(s, str) else s)
    w(f"--{boundary}\r\nContent-Disposition: form-data; name=\"subject_id\"\r\n\r\n{sid}\r\n")
    w(f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"bad.doc\"\r\n"
      f"Content-Type: application/msword\r\n\r\n")
    buf.write(b"\xd0\xcf\x11\xe0fake old doc")
    w(f"\r\n--{boundary}--\r\n")
    r2 = urllib.request.Request(BASE + "/api/upload", data=buf.getvalue(), method="POST",
                                headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(r2, timeout=30) as resp:
            up = json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        up = json.loads(e.read().decode() or "{}")
    jid = up.get("job_id")
    if jid:
        for _ in range(40):
            job, _ = req("GET", f"/api/jobs/{jid}")
            if job.get("status") in ("done", "error", "failed"):
                break
            time.sleep(0.3)
        msg = (job.get("error") or "") + (job.get("msg") or "")
        check(".doc 明确报错", "doc" in msg.lower() or "另存" in msg, msg[:80])
    else:
        check(".doc 明确报错", bool(up.get("error") or up.get("detail")), str(up)[:80])

    print(f"\n===== {'PASS' if ok else 'FAIL'}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
