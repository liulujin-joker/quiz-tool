# -*- coding: utf-8 -*-
"""恢复会话时：无标准答案的题标 needSelf，且不要用 judgeLocal 误判错误。"""
import io

p = "app/static/js/view_practice.js"
s = io.open(p, encoding="utf-8").read()

old = """      if (cfg.reveal === 'end') st.locked = !!v;
      else if (v) { st.locked = true; st.verdict = judgeLocal(data.questions.find(x => x.id === a.question_id), v); }"""

new = """      const qq = data.questions.find(x => x.id === a.question_id) || {};
      st.needSelf = !(qq.answer || '').trim();
      if (cfg.reveal === 'end') st.locked = !!v;
      else if (v) {
        st.locked = true;
        if (a.self_grade) { st.selfGrade = a.self_grade; st.verdict = a.self_grade === 'right' ? 'right' : a.self_grade === 'half' ? 'half' : 'wrong'; }
        else if (!st.needSelf) st.verdict = judgeLocal(qq, v);
      }"""

assert old in s
s = s.replace(old, new, 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("restore patched")
