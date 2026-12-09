# -*- coding: utf-8 -*-
"""index.html 的静态资源版本号改成运行时注入：__V__ → 静态目录最新 mtime。"""
import io
import re

# 1) index.html 用占位符
p = "app/static/index.html"
s = io.open(p, encoding="utf-8").read()
s = re.sub(r"\?v=[0-9A-Za-z]+", "?v=__V__", s)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("placeholder:", re.findall(r'\?v=[^"]+', s)[:2])

# 2) 根路由动态注入
m = "app/main.py"
t = io.open(m, encoding="utf-8").read()
old = '''@app.get("/")
def index():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))'''
new = '''def asset_version() -> str:
    """静态资源最新修改时间，改完 JS/CSS 刷新即生效。"""
    newest = 0.0
    for root, _dirs, files in os.walk(STATIC_DIR):
        for fn in files:
            try:
                newest = max(newest, os.path.getmtime(os.path.join(root, fn)))
            except OSError:
                pass
    return str(int(newest))


@app.get("/")
def index():
    path = os.path.join(STATIC_DIR, "index.html")
    with open(path, "r", encoding="utf-8") as f:
        html = f.read().replace("__V__", asset_version())
    return HTMLResponse(html, headers={"Cache-Control": "no-store"})'''
assert old in t
t = t.replace(old, new, 1)
if "HTMLResponse" not in t.split("\n\n")[0] and "from fastapi.responses import" in t:
    t = re.sub(
        r"from fastapi\.responses import ([^\n]+)",
        lambda mo: "from fastapi.responses import " + mo.group(1)
        + ("" if "HTMLResponse" in mo.group(1) else ", HTMLResponse"),
        t,
        count=1,
    )
io.open(m, "w", encoding="utf-8", newline="\n").write(t)
print("route patched")
