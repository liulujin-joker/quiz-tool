# -*- coding: utf-8 -*-
"""HTTP 端到端冒烟测试：建科目 → 上传 → 读题 → 练习 → 交卷 → 结果 → 导出。"""
import io
import json
import mimetypes
import os
import sys
import time
import urllib.request
import urllib.error
import uuid

BASE = os.environ.get("QUIZ_BASE", "http://127.0.0.1:8766")
HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.join(HERE, "sample_math.docx")

ok_count = 0
fail_count = 0


def check(name, cond, extra=""):
    global ok_count, fail_count
    if cond:
        ok_count += 1
        print(f"  [PASS] {name} {extra}")
    else:
        fail_count += 1
        print(f"  [FAIL] {name} {extra}")


def req(method, path, body=None, raw=False):
    url = BASE + path
    data = None
    headers = {}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    r = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(r, timeout=120) as resp:
            payload = resp.read()
            return json.loads(payload.decode("utf-8")) if not raw else payload
    except urllib.error.HTTPError as e:
        print("   HTTP", e.code, e.read()[:300])
        raise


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
    data = body.getvalue()
    r = urllib.request.Request(BASE + path, data=data, method="POST",
                              headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(r, timeout=180) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main():
    print("== health")
    h = req("GET", "/api/health")
    check("health", h.get("ok") is True, h.get("db", ""))

    print("== subject")
    sub = req("POST", "/api/subjects", {"name": "高中数学(自测 " + time.strftime("%H%M%S") + ")", "note": "smoke"})
    sid = sub["id"]
    check("create subject", bool(sid), f"id={sid}")

    print("== upload")
    up = post_multipart("/api/upload", {"subject_id": sid, "title": "第一章 综合练习"},
                        "file", SAMPLE)
    jid = up["job_id"]
    check("upload accepted", bool(jid), f"job={jid}")
    job = None
    for _ in range(120):
        job = req("GET", f"/api/jobs/{jid}")
        if job.get("status") in ("done", "error", "failed"):
            break
        time.sleep(0.5)
    check("job done", job.get("status") == "done", json.dumps(job, ensure_ascii=False)[:200])
    pid = (job.get("result") or {}).get("paper_id") or up.get("paper_id")
    check("paper id", bool(pid), f"pid={pid}")

    print("== questions")
    qs = req("GET", f"/api/papers/{pid}/questions")
    check("question count", len(qs) == 8, f"got {len(qs)}")
    types = [q["qtype"] for q in qs]
    check("type coverage", set(types) == {"single", "multi", "judge", "blank", "short"}, str(sorted(set(types))))
    with_opt = [q for q in qs if q.get("options")]
    check("options parsed", len(with_opt) == 3, f"{len(with_opt)} 题带选项")
    with_ans = [q for q in qs if q.get("answer")]
    check("answers parsed", len(with_ans) == 8, f"{len(with_ans)}/8")
    img = [q for q in qs if "img" in (q.get("stem") or "")]
    check("image kept", len(img) == 1, img[0]["stem"][-60:] if img else "")
    greek = [q for q in qs if "α" in (q.get("stem") or "")]
    check("greek kept", len(greek) >= 1, "")
    sup = [q for q in qs if "<sup>" in (q.get("stem") or "")]
    check("superscript kept", len(sup) == 1, "")

    if img:
        src = img[0]["stem"].split('src="')[1].split('"')[0]
        raw = req("GET", src, raw=True)
        check("image served", len(raw) > 500, f"{src} -> {len(raw)} bytes")

    print("== practice (整套卷 / 交卷后对答案)")
    st = req("POST", "/api/practice/start", {
        "mode": "paper", "subject_id": sid, "paper_id": pid,
        "reveal": "end", "order": "seq", "count": 0, "qtypes": [], "minutes": 0,
    })
    psid = st["session_id"]
    data = req("GET", f"/api/practice/{psid}")
    check("session questions", len(data["questions"]) == 8, f"{len(data['questions'])}")
    check("reveal=end", (data.get("config") or {}).get("reveal") == "end", "")

    # 逐题作答：前 3 题故意答错
    answers = {}
    for i, q in enumerate(data["questions"]):
        qt = q["qtype"]
        if qt in ("single", "multi"):
            right = q.get("answer") or "A"
            val = right if i >= 3 else ("B" if right != "B" else "A")
        elif qt == "judge":
            right = q.get("answer") or "对"
            val = right if i >= 3 else ("错" if right == "对" else "对")
        else:
            val = "测试作答内容"
        answers[q["id"]] = val
        req("POST", f"/api/practice/{psid}/answer",
            {"question_id": q["id"], "user_answer": val, "spent_ms": 1000, "flagged": 0})

    res = req("POST", f"/api/practice/{psid}/submit", {})
    check("submit ok", res.get("ok") is True or "score" in res, json.dumps(res, ensure_ascii=False)[:160])

    got = req("GET", f"/api/practice/{psid}/result")
    items = got["items"]
    check("result items", len(items) == 8, f"{len(items)}")
    sess = got["session"]
    check("status done", sess["status"] == "done", sess["status"])
    obj = [it for it in items if it["question"]["qtype"] in ("single", "multi", "judge", "blank")]
    right = [it for it in obj if it["attempt"] and it["attempt"].get("correct") == 1]
    check("objective graded", len(right) == 2, f"对 {len(right)}/{len(obj)}，应为 2")
    check("score computed", float(sess["score"] or 0) > 0, f"score={sess['score']}/{sess['max_score']}")

    print("== 错题本")
    wb = req("GET", f"/api/wrongbook?subject_id={sid}")
    expect_wrong = len(obj) - len(right)
    check("wrongbook 收录错题", len(wb) == expect_wrong, f"{len(wb)}，预计 {expect_wrong}")

    print("== 按题型练习")
    st2 = req("POST", "/api/practice/start", {
        "mode": "type", "subject_id": sid, "qtypes": ["single"], "reveal": "immediate", "count": 0,
    })
    d2 = req("GET", f"/api/practice/{st2['session_id']}")
    check("type filter", all(q["qtype"] == "single" for q in d2["questions"]) and len(d2["questions"]) == 2,
          f"{len(d2['questions'])} 题")

    print("== 收藏")
    fid = qs[0]["id"]
    req("POST", f"/api/favorites/{fid}")
    favs = req("GET", "/api/favorites")
    check("favorite", any((f.get("question") or f).get("id") == fid for f in favs), f"{len(favs)}")

    print("== 导出")
    exp = req("GET", f"/api/export?subject_id={sid}")
    check("export", (exp.get("subject") and exp.get("papers")), f"{len(exp.get('papers', []))} 卷")

    print(f"\n===== PASS {ok_count} / FAIL {fail_count}")
    return 0 if fail_count == 0 else 1


# ---------------------------------------------------------------- 收尾清理
def _cleanup_test_subjects():
    """测试里造的「自测 / 导入」科目不留在正式库。"""
    try:
        for s_ in req("GET", "/api/subjects"):
            nm = s_.get("name", "")
            if "自测" in nm or "导入" in nm:
                req("DELETE", f"/api/subjects/{s_['id']}")
                print("  cleanup:", nm)
    except Exception as e:
        print("  cleanup skipped:", e)


if __name__ == "__main__":
    code = main()
    _cleanup_test_subjects()
    sys.exit(code)
