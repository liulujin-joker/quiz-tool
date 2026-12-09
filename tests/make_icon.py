"""生成应用图标 app.ico：深色圆角底 + 蓝色渐变卡片 + 对勾。多尺寸。"""
import os
from PIL import Image, ImageDraw, ImageFilter

OUT_DIR = "assets"
os.makedirs(OUT_DIR, exist_ok=True)
S = 512
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

# 背景：圆角方块，深蓝到靛蓝竖向渐变
bg = Image.new("RGBA", (S, S), (0, 0, 0, 0))
bd = ImageDraw.Draw(bg)
for y in range(S):
    t = y / (S - 1)
    r = int(23 + (56 - 23) * t)
    g = int(29 + (70 - 29) * t)
    b = int(46 + (140 - 46) * t)
    bd.line([(0, y), (S, y)], fill=(r, g, b, 255))
mask = Image.new("L", (S, S), 0)
ImageDraw.Draw(mask).rounded_rectangle([0, 0, S - 1, S - 1], radius=112, fill=255)
img.paste(bg, (0, 0), mask)

# 卡片（白）：代表试卷
card = [128, 118, 384, 404]
d.rounded_rectangle(card, radius=34, fill=(255, 255, 255, 255))

# 卡片上三条“题目”线
line_color = (203, 213, 235, 255)
for i, w in enumerate([190, 150, 170]):
    y = 178 + i * 46
    d.rounded_rectangle([164, y, 164 + w, y + 16], radius=8, fill=line_color)

# 对勾（成功/刷题）：渐变蓝绿
check = [(178, 330), (232, 384), (352, 262)]
d.line(check, fill=(37, 99, 235, 255), width=38, joint="curve")
for p in check:
    d.ellipse([p[0] - 19, p[1] - 19, p[0] + 19, p[1] + 19], fill=(37, 99, 235, 255))

# 右上角一点高光
glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
ImageDraw.Draw(glow).ellipse([300, 24, 500, 224], fill=(34, 211, 238, 70))
img = Image.alpha_composite(img, glow.filter(ImageFilter.GaussianBlur(28)))

sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)]
ico = os.path.join(OUT_DIR, "app.ico")
img.resize((256, 256), Image.LANCZOS).save(ico, format="ICO", sizes=sizes)
img.resize((256, 256), Image.LANCZOS).save(os.path.join(OUT_DIR, "app.png"))
print("wrote", ico, os.path.getsize(ico), "bytes")
