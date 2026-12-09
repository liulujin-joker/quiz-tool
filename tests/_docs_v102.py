# -*- coding: utf-8 -*-
"""更新 README 与使用说明：自评 + AI 补答案。"""
import io

README = """
## 文档没答案也能刷：两种办法

**① 直接自评**
题卡右上角会标「无标准答案」。答完点「确认答案」后出现 **答对了 / 半对 / 答错了**，
按你的判断记账，一样进错题本、一样算分。

**② 让 AI 补**
校对页点 **✦ AI 补答案**：每题一次请求，补出来的答案在题号旁标 **AI**，
你自己核对一遍再当标准答案用（默认不动文档自带的答案，也不重复补第二次）。

## 页面数据从哪来

`GET /` 会把 `index.html` 里的 `?v=__V__` 换成静态目录最新修改时间，
所以改完 JS/CSS 刷新就生效，不用手动清缓存。
"""

p = "README.md"
s = io.open(p, encoding="utf-8").read()
if "文档没答案也能刷" not in s:
    s = s.rstrip() + "\n" + README
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("readme ok")

TXT = """
【题目没有标准答案怎么办】
1）直接自评：答完后题卡下方出现「答对了 / 半对 / 答错了」，按你的判断点一下，会计入错题本。
2）让 AI 补答案：打开这份卷子的「校对页」，点「✦ AI 补答案」。需要先在 设置 → AI 接口 配好一个接口。
   补出来的答案会标 AI，属于机器推测，务必自己过一遍。

【答案从哪来】
· 文档里写了【答案】/【参考答案】，或者卷末有「1-5 DBCAC」这种题号-答案对照，会自动对上；
· 都没有的题会标「缺答案」，可以用上面两种办法补。
"""

p2 = "docs/使用说明.txt"
t = io.open(p2, encoding="utf-8").read()
if "题目没有标准答案怎么办" not in t:
    t = t.rstrip() + "\n" + TXT
io.open(p2, "w", encoding="utf-8", newline="\n").write(t)
print("manual ok")
