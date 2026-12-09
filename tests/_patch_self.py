# -*- coding: utf-8 -*-
"""把自评统计接进 grade_all：初始化计数、统计自评完成数、输出到结果。"""
import io

p = "app/main.py"
s = io.open(p, encoding="utf-8").read()


def rep(old, new, cnt=1):
    global s
    assert old in s, old[:70]
    s = s.replace(old, new, cnt)


rep(
    "    correct_count = 0\n    objective = 0\n    detail = []",
    "    correct_count = 0\n    objective = 0\n    self_total = 0\n    self_done = 0\n    detail = []",
)

rep(
    '            elif sg == "half":\n                ratio, verdict = 0.5, "half"',
    '            elif sg == "half":\n                ratio, verdict = 0.5, "half"\n                self_done += 1',
)

rep(
    '            elif sg == "wrong":\n                verdict = "wrong"',
    '            elif sg == "wrong":\n                verdict = "wrong"\n                self_done += 1',
)

rep(
    '        "correct": correct_count, "objective": objective, "total": len(qids),',
    '        "correct": correct_count, "objective": objective, "total": len(qids),\n'
    '        "self_total": self_total, "self_done": self_done,',
)

io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("self stats wired")
