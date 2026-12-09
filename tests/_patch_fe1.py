# -*- coding: utf-8 -*-
"""前端接线：无答案题自评 + 校对页 AI 补答案 + 结果页自评统计。"""
import io


def patch(path, pairs):
    s = io.open(path, encoding="utf-8").read()
    for old, new in pairs:
        assert old in s, (path, old[:60])
        s = s.replace(old, new, 1)
    io.open(path, "w", encoding="utf-8", newline="\n").write(s)
    print("patched", path)


# ---------------------------------------------------------------- api.js
patch("app/static/js/api.js", [
    (
        "    answer: (id, data) => API.post(`/api/practice/${id}/answer`, data),",
        "    answer: (id, data) => API.post(`/api/practice/${id}/answer`, data),\n"
        "    self: (id, data) => API.post(`/api/practice/${id}/self`, data),",
    ),
    (
        "    grade: (qid, answer) => API.post('/api/ai/grade', { question_id: qid, user_answer: answer }),",
        "    grade: (qid, answer) => API.post('/api/ai/grade', { question_id: qid, user_answer: answer }),\n"
        "    fillAnswers: (pid, cfg) => API.post(`/api/papers/${pid}/ai-answers`, cfg || {}),",
    ),
])

# ------------------------------------------------------------ view_practice.js
patch("app/static/js/view_practice.js", [
    (
        "        const div = h(`<div class=\"${cls.join(' ')}\"><div class=\"k\">${k}</div>"
        "<div class=\"rich\">${k === '对' ? '正确' : '错误'}</div></div>`);",
        "        const div = h(`<div class=\"${cls.join(' ')}\"><div class=\"k\">${k}</div>"
        "<div class=\"rich\">${k === '对' ? '正确' : '错误'}</div></div>`);",
    ),
    # 答案区：无标准答案时给自评判定
    (
        """    if (showAns || (PS.reveal === 'end' && false)) {
      const ans = h(`<div class="answer-box">
        <div class="answer-line"><span class="lbl">答案</span><span class="answer-val">${esc(q.answer || '（未录入）')}</span></div>""",
        """    const noAns = !(q.answer || '').trim();
    if (noAns && st.locked && st.needSelf) {
      area.appendChild(h(`<div class="answer-box">
        <div class="small muted">这道题文档里没有标准答案，按你的判断自评，会计入错题本</div>
        <div class="row" style="margin-top:8px" id="self-grade">
          <button class="btn sm" data-g="right">答对了</button>
          <button class="btn sm" data-g="half">半对</button>
          <button class="btn sm" data-g="wrong">答错了</button>
        </div></div>`));
      $$('#self-grade .btn', area).forEach(b => b.onclick = async () => {
        b.disabled = true;
        try {
          await API.practice.self(PS.sid, { question_id: q.id, grade: b.dataset.g });
          st.selfGrade = b.dataset.g;
          toast('已记录', 'ok');
          this.renderQuestion();
        } catch (e) { b.disabled = false; toast('保存失败：' + e.message, 'err'); }
      });
    }
    if (showAns || (PS.reveal === 'end' && false)) {
      const ans = h(`<div class="answer-box">
        <div class="answer-line"><span class="lbl">答案</span><span class="answer-val">${esc(q.answer || '（未录入）')}</span></div>""",
    ),
    # commit: 记录 need_self
    (
        """    await this.save(q, st);
    if (this.PS.reveal === 'immediate') {
      st.locked = true;
      st.verdict = judgeLocal(q, user);""",
        """    const resp = await this.save(q, st);
    if (this.PS.reveal === 'immediate') {
      st.locked = true;
      st.needSelf = !!(resp && resp.need_self);
      st.verdict = st.needSelf ? null : judgeLocal(q, user);""",
    ),
    # save 返回值
    (
        """    try {
      await API.practice.answer(this.PS.sid, {
        question_id: q.id, user_answer: user, spent_ms: 0, flagged: st.flagged ? 1 : 0,
      });
    } catch (e) { console.warn(e); }""",
        """    try {
      return await API.practice.answer(this.PS.sid, {
        question_id: q.id, user_answer: user, spent_ms: 0, flagged: st.flagged ? 1 : 0,
      });
    } catch (e) { console.warn(e); return null; }""",
    ),
])
