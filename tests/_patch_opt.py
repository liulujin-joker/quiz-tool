# -*- coding: utf-8 -*-
"""练习页选项补齐新版 CSS 类：opt-key / opt-body / on / done / correct / wrong。"""
import io

p = "app/static/js/view_practice.js"
s = io.open(p, encoding="utf-8").read()


def rep(old, new):
    global s
    assert old in s, old[:80]
    s = s.replace(old, new, 1)


rep(
    """        const sel = st.sel.includes(o.key);
        const cls = ['opt'];
        if (sel) cls.push('sel');
        if (st.locked) cls.push('locked');
        if (showAns && q.answer) {
          if (q.answer.includes(o.key)) cls.push('right');
          else if (sel) cls.push('wrong');
        }
        const div = h(`<div class="${cls.join(' ')}"><div class="k">${esc(o.key)}</div><div class="rich" style="flex:1">${o.text}</div></div>`);""",
    """        const sel = st.sel.includes(o.key);
        const cls = ['opt'];
        if (sel) cls.push('on');
        if (st.locked) cls.push('done');
        if (showAns && q.answer) {
          if (q.answer.includes(o.key)) cls.push('correct');
          else if (sel) cls.push('wrong');
        }
        const div = h(`<div class="${cls.join(' ')}"><div class="opt-key">${esc(o.key)}</div><div class="opt-body">${o.text}</div></div>`);""",
)

rep(
    """        const sel = st.text === k;
        const cls = ['opt'];
        if (sel) cls.push('sel');
        if (st.locked) cls.push('locked');
        if (showAns) { if (q.answer === k) cls.push('right'); else if (sel) cls.push('wrong'); }
        const div = h(`<div class="${cls.join(' ')}"><div class="k">${k}</div><div class="rich">${k === '对' ? '正确' : '错误'}</div></div>`);""",
    """        const sel = st.text === k;
        const cls = ['opt'];
        if (sel) cls.push('on');
        if (st.locked) cls.push('done');
        if (showAns && q.answer) {
          if (q.answer === k) cls.push('correct');
          else if (sel) cls.push('wrong');
        }
        const div = h(`<div class="${cls.join(' ')}"><div class="opt-key">${k}</div><div class="opt-body">${k === '对' ? '正确' : '错误'}</div></div>`);""",
)

io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("options aligned to new css")
