# -*- coding: utf-8 -*-
"""校对页：加「AI 补答案」按钮 + AI 来源徽标。"""
import io

p = "app/static/js/view_review.js"
s = io.open(p, encoding="utf-8").read()


def rep(old, new):
    global s
    assert old in s, old[:70]
    s = s.replace(old, new, 1)


rep(
    """          <button class="btn" id="btn-jump">跳到缺答案</button>""",
    """          ${noAns ? '<button class="btn" id="btn-ai-fill">✦ AI 补答案</button>' : ''}
          <button class="btn" id="btn-jump">跳到缺答案</button>""",
)

rep(
    """    $('#btn-jump').onclick = () => {""",
    """    const aiBtn = $('#btn-ai-fill');
    if (aiBtn) aiBtn.onclick = () => this.aiFill(pid);

    $('#btn-jump').onclick = () => {""",
)

# AI 徽标：答案来自模型时提示
rep(
    """        ${q.answer ? '' : '<span class="badge amber" style="font-size:10px">缺</span>'}""",
    """        ${q.answer ? (q.answer_src === 'ai' ? '<span class="badge amber" style="font-size:10px" title="AI 生成，需要你核对">AI</span>' : '') : '<span class="badge amber" style="font-size:10px">缺</span>'}""",
)

# 追加 aiFill 方法（放在 saveAll 之前）
rep(
    "  async saveAll() {",
    """  async aiFill(pid) {
    const ok = await confirmBox(
      '用当前 AI 接口给缺答案的题补答案？',
      '每题一次请求，144 题大概要几分钟；补出来的答案会标上 AI，需要你核对后再用。',
      '开始补',
    );
    if (!ok) return;
    const bar = toast('准备中…', 'ok', 0);
    let left = 1;
    let done = 0;
    let guard = 0;
    while (left > 0 && guard++ < 200) {
      let r;
      try {
        r = await API.ai.fillAnswers(pid, { limit: 20 });
      } catch (e) {
        toast('补答案失败：' + e.message, 'err');
        break;
      }
      done += r.done;
      left = r.left;
      if (bar && bar.box) bar.box.textContent = `已补 ${done} 题，还剩 ${left} 题（${r.provider}）`;
      if (r.errors && r.errors.length) { toast('接口报错：' + r.errors[0].error, 'err'); break; }
      if (r.done === 0 && left > 0) { toast('接口没给出可用答案，先停下', 'err'); break; }
    }
    if (bar && bar.close) bar.close();
    toast(`补齐完成，共 ${done} 题，标 AI 的需要核对`, 'ok');
    Review.render(pid);
  },

  async saveAll() {""",
)

io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("review patched")
