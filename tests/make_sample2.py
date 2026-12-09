# -*- coding: utf-8 -*-
"""第二份样本：题干里不带答案，答案统一放在卷末。"""
import os
from docx import Document

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "sample_keyend.docx")


def main():
    doc = Document()
    doc.add_paragraph("计算机网络 期中测试")
    doc.add_paragraph("一、选择题（每小题 2 分）")
    doc.add_paragraph("1．OSI 参考模型共分为几层？（　　）")
    doc.add_paragraph("A．4 层　　B．5 层　　C．6 层　　D．7 层")
    doc.add_paragraph("2．TCP 协议工作在（　　）")
    doc.add_paragraph("A．网络层　　B．传输层　　C．应用层　　D．数据链路层")
    doc.add_paragraph("3．下列属于应用层协议的是（　　）")
    doc.add_paragraph("A．HTTP　　B．IP　　C．ARP　　D．PPP")
    doc.add_paragraph("4．子网掩码 255.255.255.0 对应的前缀长度是（　　）")
    doc.add_paragraph("A．/8　　B．/16　　C．/24　　D．/32")
    doc.add_paragraph("5．三次握手中，第二次报文携带的标志位是（　　）")
    doc.add_paragraph("A．SYN　　B．ACK　　C．SYN+ACK　　D．FIN")
    doc.add_paragraph("二、判断题（每小题 1 分）")
    doc.add_paragraph("6．UDP 是面向连接的可靠传输协议。（　　）")
    doc.add_paragraph("7．MAC 地址长度为 48 位。（　　）")
    doc.add_paragraph("8．DNS 默认使用 TCP 53 端口完成域名解析。（　　）")
    doc.add_paragraph("三、简答题")
    doc.add_paragraph("9．简述 TCP 与 UDP 的主要区别。")
    doc.add_paragraph("")
    doc.add_paragraph("参考答案")
    doc.add_paragraph("1-5 DBCAC")
    doc.add_paragraph("6.× 7.√ 8.×")
    doc.add_paragraph("9．TCP 面向连接、可靠、有序、开销大；UDP 无连接、不可靠、开销小、时延低。")
    doc.save(OUT)
    print("saved", OUT)


if __name__ == "__main__":
    main()
