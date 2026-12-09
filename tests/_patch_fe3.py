# -*- coding: utf-8 -*-
"""修正 aiFill：用自带进度条元素，confirmBox 只用两个参数。"""
import io

p = "app/static/js/view_review.js"
s = io.open(p, encoding="utf-8").read()

start = s.index("  async aiFill(pid) {")
end = s.index("  async saveAll() {")
new = '''  async aiFill(pid) {
    const ok = await confirmBox(
      '用当前 AI 接口给缺答案的题补答案？每补一题发一次请求，题多的时候要等几分钟；补出来的答案会标上 AI，需要你核对。',
      '开始补',
    );
    if (!ok) return;
    const tip = document.createElement('div');
    tip.className = 'toast';
    tip.textContent = '准备中…';
    tip.style.transition = 'none';
    $('#toast-wrap').appendChild(tip);
    const stop = () => tip.remove();

    let left = 1;
    let done = 0;
    let guard = 0;
    while (left > 0 && guard++ < 300) {
      let r;
      try {
        r = await API.ai.fillAnswers(pid, { limit: 20 });
      } catch (e) {
        toast('补答案失败：' + e.message, 'err');
        break;
      }
      done += r.done;
      left = r.left;
      tip.textContent = `已补 ${done} 题，还剩 ${left} 题（${r.provider}）`;
      if (r.errors && r.errors.length) { toast('接口报错：' + r.errors[0].error, 'err'); break; }
      if (r.done === 0 && left > 0) { toast('接口没给出可用答案，先停下', 'err'); break; }
    }
    stop();
    toast(`补齐完成，共 ${done} 题；标 AI 的请核对`, 'ok');
    Review.render(pid);
  },

'''
s = s[:start] + new + s[end:]
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("aiFill rewritten")
