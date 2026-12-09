"""读书链路测试：Gutenberg 下载、本地 PDF 上传、EPUB 上传、章节读取。"""
import io
import json
import mimetypes
import os
import sys
import urllib.request

B = "http://127.0.0.1:8766"


def post_json(path, payload):
    r = urllib.request.Request(B + path, data=json.dumps(payload).encode(), method="POST",
                               headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=120) as resp:
        return json.loads(resp.read().decode())


def get_json(path):
    with urllib.request.urlopen(B + path, timeout=120) as resp:
        return json.loads(resp.read().decode())


def upload(path, filepath, title=""):
    boundary = "----qztest"
    with open(filepath, "rb") as f:
        data = f.read()
    name = os.path.basename(filepath)
    ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
    body = io.BytesIO()
    body.write(f"--{boundary}\r\n".encode())
    body.write(f'Content-Disposition: form-data; name="title"\r\n\r\n{title}\r\n'.encode())
    body.write(f"--{boundary}\r\n".encode())
    body.write(f'Content-Disposition: form-data; name="file"; filename="{name}"\r\n'.encode())
    body.write(f"Content-Type: {ctype}\r\n\r\n".encode())
    body.write(data)
    body.write(f"\r\n--{boundary}--\r\n".encode())
    r = urllib.request.Request(B + path, data=body.getvalue(), method="POST",
                               headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(r, timeout=180) as resp:
        return json.loads(resp.read().decode())


if __name__ == "__main__":
    print("== Gutenberg 搜索 'tao te ching'")
    g = get_json("/api/books/gutenberg/search?q=" + urllib.request.quote("tao te ching"))
    print("  hits:", [(i["id"], i["title"][:40]) for i in g["items"][:3]])
    if g["items"]:
        bid = g["items"][0]["id"]
        b = post_json(f"/api/books/gutenberg/{bid}", {})
        print("  下载入库:", b["id"], b["title"][:50], b["format"], b["size_mb"], "MB")

    print("== 上传本地 PDF")
    p = upload("/api/books/upload", "tests/sample_pdf.pdf", "PDF 测试")
    print("  ", p["id"], p["format"], p["size_mb"], "MB")
    mf = get_json(f"/api/books/{p['id']}/manifest")
    print("   manifest:", mf["format"], mf["url"])

    print("== 上传 EPUB（自己打一个最小 epub）")
    import zipfile
    epub_path = "tests/_mini.epub"
    with zipfile.ZipFile(epub_path, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml",
                   '<?xml version="1.0"?><container><rootfiles><rootfile full-path="OEBPS/content.opf"/></rootfiles></container>')
        z.writestr("OEBPS/content.opf",
                   '<?xml version="1.0"?><package><metadata><dc:title>小册子</dc:title></metadata>'
                   '<manifest><item id="c1" href="ch1.xhtml" media-type="application/xhtml+xml"/>'
                   '<item id="c2" href="ch2.xhtml" media-type="application/xhtml+xml"/></manifest>'
                   '<spine><itemref idref="c1"/><itemref idref="c2"/></spine></package>')
        z.writestr("OEBPS/ch1.xhtml",
                   '<html><body><h1>第一章</h1><p>这是第一段，里面有希腊字母：α β γ 和符号 ≤ ≥ √。</p></body></html>')
        z.writestr("OEBPS/ch2.xhtml", '<html><body><h1>第二章</h1><p>第二章的内容。</p></body></html>')
    e = upload("/api/books/upload", epub_path, "EPUB 测试")
    print("  ", e["id"], e["format"])
    mf = get_json(f"/api/books/{e['id']}/manifest")
    print("   toc:", [t["title"] for t in mf["toc"]], "count", mf["count"])
    ch = get_json(f"/api/books/{e['id']}/chapter/0")
    print("   chapter0:", ch["html"][:80])

    print("== 书架")
    for b in get_json("/api/books"):
        print("  ", b["id"], b["format"], b["title"][:38], b["size_mb"], "MB")
