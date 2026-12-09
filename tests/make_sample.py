# -*- coding: utf-8 -*-
"""生成一份覆盖多种题型/希腊字母/上下标/图片的测试 Word。"""
import os
from docx import Document
from docx.shared import Inches, Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "sample_math.docx")
IMG = os.path.join(HERE, "fig_triangle.png")


def make_fig():
    im = Image.new("RGB", (520, 320), "white")
    d = ImageDraw.Draw(im)
    d.polygon([(60, 260), (460, 260), (60, 60)], outline="black", width=3)
    d.line([(60, 230), (95, 230), (95, 260)], fill="black", width=2)
    d.text((150, 270), "B", fill="black")
    d.text((40, 260), "A", fill="black")
    d.text((40, 45), "C", fill="black")
    d.text((120, 150), "c=5", fill="black")
    d.text((300, 270), "a=3", fill="black")
    d.text((70, 210), "alpha", fill="black")
    im.save(IMG)


def para(doc, text="", bold=False, size=None, align=None):
    p = doc.add_paragraph()
    r = p.add_run(text)
    r.bold = bold
    if size:
        r.font.size = Pt(size)
    if align:
        p.alignment = align
    return p


def main():
    make_fig()
    doc = Document()
    para(doc, "高中数学 第一章 综合练习", bold=True, size=18, align=WD_ALIGN_PARAGRAPH.CENTER)
    para(doc, "姓名：__________   得分：__________", align=WD_ALIGN_PARAGRAPH.CENTER)
    para(doc, "")

    para(doc, "一、单选题（每小题 4 分，共 8 分）", bold=True)
    para(doc, "1．设函数 f(x)=sin(αx+β)，其中 α=2，β=π/3，则 f(0) 的值为（　　）")
    para(doc, "A．√3/2　　B．1/2　　C．−1/2　　D．−√3/2")
    para(doc, "【答案】A")
    para(doc, "【解析】f(0)=sin β=sin(π/3)=√3/2，故选 A。")
    para(doc, "")
    para(doc, "2．已知集合 A={x | x²−3x+2<0}，B={x | x>1}，则 A∩B=（　　）")
    para(doc, "A．(1,2)　　B．[1,2]　　C．(1,3)　　D．(0,2)")
    para(doc, "【答案】A")

    para(doc, "")
    para(doc, "二、多选题（每小题 4 分，共 4 分）", bold=True)
    para(doc, "3．下列函数中，在定义域内为偶函数的有（　　）")
    para(doc, "A．y=x²　　B．y=cos x　　C．y=x³　　D．y=|x|")
    para(doc, "【答案】ABD")

    para(doc, "")
    para(doc, "三、判断题（每小题 2 分，共 4 分）", bold=True)
    para(doc, "4．函数 y=ln x 在其定义域内单调递增。（　　）")
    para(doc, "【答案】√")
    para(doc, "5．若 α、β 为锐角，则 α+β 一定小于 π/2。（　　）")
    para(doc, "【答案】×")

    para(doc, "")
    para(doc, "四、填空题（每小题 3 分，共 6 分）", bold=True)
    p = doc.add_paragraph()
    p.add_run("6．若 tan θ = 3，则 sin")
    r = p.add_run("2"); r.font.superscript = True
    p.add_run("θ = ______。")
    para(doc, "【答案】9/10")

    p = doc.add_paragraph()
    p.add_run("7．如图，直角三角形 ABC 中 ∠C=90°，a=3，c=5，则 b = ______。")
    doc.add_picture(IMG, width=Inches(2.6))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    para(doc, "【答案】4")

    para(doc, "")
    para(doc, "五、简答题（每小题 6 分，共 6 分）", bold=True)
    para(doc, "8．简述函数在区间上单调递增的定义，并说明判断单调性的常用方法。")
    para(doc, "【答案】设函数 f(x) 的定义域为 I，区间 D⊆I。若对任意 x₁、x₂∈D 且 x₁<x₂，都有 f(x₁)<f(x₂)，则称 f(x) 在 D 上单调递增。")
    para(doc, "常用方法：定义法（作差比较）、导数法（f′(x)≥0 且不恒为 0）、图像法。")
    para(doc, "【解析】注意定义中“任意”二字不可换成“存在”。")

    doc.save(OUT)
    print("saved", OUT)


if __name__ == "__main__":
    main()
