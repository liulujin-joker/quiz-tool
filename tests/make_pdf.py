# -*- coding: utf-8 -*-
"""生成一份文字版 PDF 测试样本（含图片）。"""
import os
import fitz

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "sample_pdf.pdf")
IMG = os.path.join(HERE, "fig_triangle.png")

LINES = [
    "一、单选题（每小题 4 分）",
    "1．设函数 f(x)=sin(αx+β)，则 f(0) 的值等于多少（　　）",
    "A．√3/2　　B．1/2　　C．−1/2　　D．−√3/2",
    "【答案】A",
    "【解析】由 α、β 的取值可直接计算。",
    "二、多选题",
    "2．下列函数为偶函数的有（　　）",
    "A．y=x²　　B．y=cos x　　C．y=x³",
    "【答案】AB",
    "三、判断题",
    "3．函数 y=ln x 单调递增。（　　）",
    "【答案】√",
    "四、填空题",
    "4．若 tan θ=3，则 sin²θ=______。",
    "【答案】9/10",
    "五、简答题",
    "5．简述单调性的定义。",
    "【答案】对任意 x₁<x₂ 都有 f(x₁)<f(x₂)，则单调递增。",
]


def main():
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    y = 70
    for ln in LINES:
        page.insert_text((56, y), ln, fontsize=11, fontname="china-s", color=(0, 0, 0))
        y += 26
    page.insert_image(fitz.Rect(56, y + 6, 56 + 200, y + 6 + 123), filename=IMG)
    doc.save(OUT)
    print("saved", OUT)
    # 回读确认文字层
    d2 = fitz.open(OUT)
    t = d2[0].get_text()
    print("text layer chars:", len(t))
    print(t[:200].replace("\n", " | "))


if __name__ == "__main__":
    main()
