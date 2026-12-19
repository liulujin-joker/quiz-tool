# -*- coding: utf-8 -*-
"""内置「主流课本」目录：按学科/方向收录常见教材，选中后直接生成教材节点 + 章节目录。

说明：这里只存教材目录信息（书名、章节标题），不包含教材正文；正文需要用户上传 PDF
（或后续接入电子教材）。目录用于让用户「先建课本，再按章学习/挂资料」。
"""
from __future__ import annotations

from typing import List, Optional

# subject: 学科名；stage: 方向/学段；book: 书名；publisher/edition；chapters: 章标题
CATALOG: List[dict] = [
    # ---------- 数学 ----------
    {"subject": "数学", "stage": "小学", "book": "人教版 小学数学 五年级上册", "publisher": "人民教育出版社",
     "chapters": ["小数乘法", "位置", "小数除法", "可能性", "简易方程", "多边形的面积", "数学广角——植树问题"]},
    {"subject": "数学", "stage": "初中", "book": "人教版 初中数学 七年级上册", "publisher": "人民教育出版社",
     "chapters": ["有理数", "整式的加减", "一元一次方程", "几何图形初步"]},
    {"subject": "数学", "stage": "初中", "book": "人教版 初中数学 八年级上册", "publisher": "人民教育出版社",
     "chapters": ["三角形", "全等三角形", "轴对称", "整式的乘法与因式分解", "分式"]},
    {"subject": "数学", "stage": "高中", "book": "人教A版 高中数学 必修第一册", "publisher": "人民教育出版社",
     "chapters": ["集合与常用逻辑用语", "一元二次函数、方程和不等式", "函数的概念与性质", "指数函数与对数函数", "三角函数"]},
    {"subject": "数学", "stage": "大学", "book": "同济大学《高等数学》上册（第七版）", "publisher": "高等教育出版社",
     "chapters": ["函数与极限", "导数与微分", "微分中值定理与导数的应用", "不定积分", "定积分", "定积分的应用", "微分方程"]},
    {"subject": "数学", "stage": "大学", "book": "同济大学《线性代数》（第六版）", "publisher": "高等教育出版社",
     "chapters": ["行列式", "矩阵及其运算", "矩阵的初等变换与线性方程组", "向量组的线性相关性", "相似矩阵及二次型", "线性空间与线性变换"]},
    {"subject": "数学", "stage": "大学", "book": "浙大《概率论与数理统计》（第四版）", "publisher": "高等教育出版社",
     "chapters": ["概率论的基本概念", "随机变量及其分布", "多维随机变量及其分布", "随机变量的数字特征", "大数定律及中心极限定理", "样本及抽样分布", "参数估计", "假设检验"]},
    # ---------- 英语 ----------
    {"subject": "英语", "stage": "大学", "book": "新概念英语 第二册", "publisher": "外语教学与研究出版社",
     "chapters": ["Unit 1: A private conversation", "Unit 1: Breakfast or lunch?", "Unit 2: A cold welcome", "Unit 2: An exciting trip", "Unit 3: No wrong numbers", "Unit 3: Percy Buttons"]},
    {"subject": "英语", "stage": "大学", "book": "大学英语四级核心词汇", "publisher": "自编目录",
     "chapters": ["List 1 高频词", "List 2 学术词", "List 3 生活词", "List 4 短语搭配", "写作常用句型"]},
    {"subject": "英语", "stage": "高中", "book": "人教版 高中英语 必修第一册", "publisher": "人民教育出版社",
     "chapters": ["Welcome Unit", "Unit 1 Teenage Life", "Unit 2 Travelling Around", "Unit 3 Sports and Fitness", "Unit 4 Natural Disasters", "Unit 5 Languages Around the World"]},
    # ---------- 物理 ----------
    {"subject": "物理", "stage": "高中", "book": "人教版 高中物理 必修第一册", "publisher": "人民教育出版社",
     "chapters": ["运动的描述", "匀变速直线运动的研究", "相互作用——力", "运动和力的关系"]},
    {"subject": "物理", "stage": "大学", "book": "马文蔚《物理学》（第七版）上册", "publisher": "高等教育出版社",
     "chapters": ["质点运动学", "牛顿定律", "动量守恒定律和能量守恒定律", "刚体的转动", "静电场", "静电场中的导体和电介质", "恒定磁场"]},
    # ---------- 思政 ----------
    {"subject": "思政", "stage": "大学", "book": "《毛泽东思想和中国特色社会主义理论体系概论》（2023年版）", "publisher": "高等教育出版社",
     "chapters": ["马克思主义中国化时代化的历史进程与理论成果", "毛泽东思想及其历史地位", "新民主主义革命理论", "社会主义改造理论", "社会主义建设道路初步探索的理论成果", "邓小平理论", "“三个代表”重要思想", "科学发展观", "习近平新时代中国特色社会主义思想"]},
    {"subject": "思政", "stage": "大学", "book": "《习近平新时代中国特色社会主义思想概论》（2023年版）", "publisher": "高等教育出版社",
     "chapters": ["新时代坚持和发展中国特色社会主义", "以中国式现代化全面推进中华民族伟大复兴", "坚持党的全面领导", "坚持以人民为中心", "全面深化改革开放", "推动高质量发展", "教育、科技、人才"]},
    # ---------- 计算机 ----------
    {"subject": "计算机", "stage": "大学", "book": "《C 程序设计》（谭浩强 第五版）", "publisher": "清华大学出版社",
     "chapters": ["程序设计与C语言", "数据类型、运算符与表达式", "最简单的C程序设计——顺序程序设计", "选择结构程序设计", "循环结构程序设计", "数组", "函数", "指针", "结构体与共用体", "文件"]},
    {"subject": "计算机", "stage": "大学", "book": "《数据结构》（严蔚敏）", "publisher": "清华大学出版社",
     "chapters": ["绪论", "线性表", "栈和队列", "串、数组和广义表", "树和二叉树", "图", "查找", "排序"]},
]


def search(q: Optional[str] = None, subject: Optional[str] = None, stage: Optional[str] = None) -> List[dict]:
    rows = CATALOG
    if subject:
        rows = [r for r in rows if r["subject"] == subject]
    if stage:
        rows = [r for r in rows if r["stage"] == stage]
    if q:
        qq = q.strip().lower()
        rows = [r for r in rows if qq in (r["book"] + r.get("publisher", "") + r["subject"] + r["stage"]).lower()]
    out = []
    for r in rows:
        d = dict(r)
        d["key"] = "%s|%s|%s" % (r["subject"], r["stage"], r["book"])
        out.append(d)
    return out


def by_key(key: str) -> Optional[dict]:
    for r in search():
        if r["key"] == key:
            return r
    return None
