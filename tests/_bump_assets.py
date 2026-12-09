# -*- coding: utf-8 -*-
"""给 index.html 的静态资源加 ?v=20261209 版本号，避免浏览器拿旧 JS/CSS。"""
import io
import re

p = "app/static/index.html"
V = "20261209b"
s = io.open(p, encoding="utf-8").read()

s = re.sub(r'(src="/static/js/[^"]+?)(\?v=[^"]*)?"', lambda m: m.group(1) + "?v=" + V + '"', s)
s = re.sub(r'(href="/static/css/[^"]+?)(\?v=[^"]*)?"', lambda m: m.group(1) + "?v=" + V + '"', s)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)

print(re.findall(r'(?:src|href)="/static/[^"]+"', s)[:4])
