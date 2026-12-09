# -*- coding: utf-8 -*-
"""结果页：把「主观题」换成「待自评/已自评」，并显示无答案题数量。"""
import io

p = "app/static/js/view_practice.js"
s = io.open(p, encoding="utf-8").read()


def rep(old, new):
    global s
    assert old in s, old[:70]
    s = s.replace(old, new, 1)


rep(
    """          <div class="small muted" style="margin-top:6px">客观题正确率 ${objItems.length ? Math.round(objRight / objItems.length * 100) : 0}%</div>""",
    """          <div class="small muted" style="margin-top:6px">客观题正确率 ${objItems.length ? Math.round(objRight / objItems.length * 100) : 0}%${sess.self_total ? ` · 自评题 ${sess.self_done}/${sess.self_total}` : ''}</div>""",
)

rep(
    """          <div class="stat"><b>${items.length - objItems.length}</b><span>主观题</span></div>""",
    """          <div class="stat"><b>${items.length - objItems.length}</b><span>${sess.self_total ? '待自评' : '主观题'}</span></div>""",
)

io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("result stats patched")
