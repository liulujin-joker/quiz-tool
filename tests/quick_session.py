# -*- coding: utf-8 -*-
"""起一个整卷会话、按 seq 作答、交卷，并打印结果。用法：python tests/quick_session.py <paper_id> [reveal]"""
import json
import sys
import urllib.request

BASE = "http://127.0.0.1:8766"


def req(method, path, data=None):
    body = json.dumps(data).encode("utf-8") if data is not None else None
    r = urllib.request.Request(BASE + path, data=body, method=method,
                               headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=30) as resp:
        raw = resp.read().decode("utf-8")
    return json.loads(raw) if raw.strip() else {}


def main():
    pid = int(sys.argv[1])
    reveal = sys.argv[2] if len(sys.argv) > 2 else "end"
    s = req("POST", "/api/practice/start", {"mode": "paper", "subject_id": 1, "paper_id": pid,
                                            "reveal": reveal, "order": "seq",
                                            "qtypes": [], "count": 0, "minutes": 0})
    sid = s["session_id"]
    full = req("GET", f"/api/practice/{sid}")
    # 故意答错一半
    correct_map = {1: "D", 2: "B", 3: "C", 4: "A", 5: "C", 6: "错", 7: "对", 8: "错"}
    for q in full["questions"]:

        ans = correct_map.get(q["seq"], "随便写点")
        if q["seq"] in (2, 4):
            ans = "Z"  # 故意错
        req("POST", f"/api/practice/{sid}/answer", {"question_id": q["id"], "user_answer": ans})
    r = req("POST", f"/api/practice/{sid}/submit")
    print(json.dumps({"session": sid, "score": r["score"], "max": r["max_score"],
                      "correct": r["correct"], "objective": r["objective"]},
                     ensure_ascii=False))
    for d in r["detail"]:
        print(f'  {d["seq"]} {d["type_label"]} user={d["user_answer"]!r} ans={d["answer"]!r} -> {d["verdict"]} {d["score"]}')


if __name__ == "__main__":
    main()
