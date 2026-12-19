# -*- coding: utf-8 -*-
"""第三份样本：阅读理解共用材料 + 多空填空 + 同一个空多种写法。"""
import os
from docx import Document

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "sample_material.docx")


def main():
    doc = Document()
    doc.add_paragraph("语文 阅读与基础 练习")
    doc.add_paragraph("一、现代文阅读")
    doc.add_paragraph("阅读下面的文字，完成 1～2 题。")
    doc.add_paragraph("材料一：春天来了，柳树抽出了新芽。小明每天都去河边看柳树，他发现河边的柳树比院子里的柳树发芽早三天。")
    doc.add_paragraph("材料二：气象站的记录显示，河边近水处夜间温度比院子里高 1 摄氏度左右。")
    doc.add_paragraph("1．文中“小明”观察柳树的季节是（　　）")
    doc.add_paragraph("A．春天　　B．夏天　　C．秋天　　D．冬天")
    doc.add_paragraph("2．河边的柳树发芽更早的原因是什么？（　　）")
    doc.add_paragraph("A．河边水分足　　B．河边温度较高　　C．品种不同　　D．阳光更强")
    doc.add_paragraph("二、填空与计算")
    doc.add_paragraph("3．直角三角形的两条直角边分别为 3 和 4，则斜边为______，面积为______。")
    doc.add_paragraph("4．一台机器 2 小时生产 40 个零件，则 5 小时生产______个零件。")
    doc.add_paragraph("5．0.5 与 1/2 哪个大？用分数表示答案是______。")
    doc.add_paragraph("6．已知 f(x)=x²，则 f'(2)=______。")
    doc.add_paragraph("")
    doc.add_paragraph("参考答案")
    doc.add_paragraph("1．A　2．B")
    doc.add_paragraph("3．5；6")
    doc.add_paragraph("4．100")
    doc.add_paragraph("5．1/2|0.5")
    doc.add_paragraph("6．4")
    doc.save(OUT)
    print("saved", OUT)


if __name__ == "__main__":
    main()
