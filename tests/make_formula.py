# -*- coding: utf-8 -*-
"""往 docx 里塞 OMML 公式，验证 pandoc -> MathML 链路。"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

from docx import Document

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "sample_formula.docx")

PANDOC = r"C:\ProgramData\anaconda3\Library\bin\pandoc.exe"

OMML = (
    '<m:oMathPara xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">'
    "<m:oMath>"
    "<m:r><m:t>E=m</m:t></m:r>"
    "<m:sSup><m:e><m:r><m:t>c</m:t></m:r></m:e>"
    "<m:sup><m:r><m:t>2</m:t></m:r></m:sup></m:sSup>"
    "</m:oMath></m:oMathPara>"
)


def build():
    doc = Document()
    doc.add_paragraph("二、填空题")
    p = doc.add_paragraph()
    p.add_run("1．质能方程可写为 ")
    p.add_run("PLACEHOLDER")
    p.add_run("，其中 c 为光速，求 E 与 m 的关系式。")
    doc.add_paragraph("【答案】E=mc²")
    doc.add_paragraph("2．若 α+β=π，则 cos α·cos β−sin α·sin β=______。")
    doc.add_paragraph("【答案】-1")
    doc.save(OUT)

    tmp = tempfile.mkdtemp()
    with zipfile.ZipFile(OUT) as z:
        z.extractall(tmp)
    doc_xml_path = os.path.join(tmp, "word", "document.xml")
    xml = open(doc_xml_path, encoding="utf-8").read()
    # 把占位文本所在的 run 换掉
    pat = re.compile(r"<w:r>(?:(?!</w:r>).)*?PLACEHOLDER.*?</w:r>", re.S)
    m = pat.search(xml)
    print("placeholder run found:", bool(m))
    xml = pat.sub(OMML, xml, count=1)
    open(doc_xml_path, "w", encoding="utf-8").write(xml)

    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for root, _dirs, files in os.walk(tmp):
            for f in files:
                full = os.path.join(root, f)
                z.write(full, os.path.relpath(full, tmp))
    shutil.rmtree(tmp, ignore_errors=True)
    print("saved", OUT)


def check():
    html = subprocess.run(
        [PANDOC, "-f", "docx", "-t", "html5", "--mathml", "--wrap=none", OUT],
        capture_output=True, text=True, encoding="utf-8",
    )
    out = html.stdout or ""
    print("pandoc rc:", html.returncode, "stderr:", (html.stderr or "")[:200])
    print("has <math>:", "<math" in out)
    i = out.find("<math")
    if i >= 0:
        print(out[max(0, i - 120): i + 400])


if __name__ == "__main__":
    build()
    check()
