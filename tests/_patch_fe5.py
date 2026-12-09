# -*- coding: utf-8 -*-
"""无答案题不再显示「答案（未录入）」这一行。"""
import io

p = "app/static/js/view_practice.js"
s = io.open(p, encoding="utf-8").read()

old = (
    '        <div class="answer-line"><span class="lbl">答案</span>'
    '<span class="answer-val">${esc(q.answer || \'（未录入）\')}</span></div>'
)
new = (
    "        ${noAns ? '' : `<div class=\"answer-line\"><span class=\"lbl\">答案</span>"
    '<span class="answer-val">${esc(q.answer)}</span></div>`}'
)
assert old in s, "answer-line not found"
s = s.replace(old, new, 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("hidden")
