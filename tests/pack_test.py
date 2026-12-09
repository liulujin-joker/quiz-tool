"""题包导出/导入闭环测试。"""
import io
import json
import os
import urllib.request

B = "http://127.0.0.1:8766"
OUT = "tests/_pack.qzpack"


def get(path, raw=False):
    with urllib.request.urlopen(B + path, timeout=120) as r:
        data = r.read()
        return data if raw else json.loads(data.decode())


def post_file(path, filepath, extra=None):
    boundary = "----qzpack"
    with open(filepath, "rb") as f:
        data = f.read()
    body = io.BytesIO()
    for k, v in (extra or {}).items():
        body.write(f"--{boundary}\r\n".encode())
        body.write(f'Content-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    body.write(f"--{boundary}\r\n".encode())
    body.write(f'Content-Disposition: form-data; name="file"; filename="{os.path.basename(filepath)}"\r\n'.encode())
    body.write(b"Content-Type: application/zip\r\n\r\n")
    body.write(data)
    body.write(f"\r\n--{boundary}--\r\n".encode())
    r = urllib.request.Request(B + path, data=body.getvalue(), method="POST",
                               headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(r, timeout=180) as resp:
        return json.loads(resp.read().decode())


if __name__ == "__main__":
    data = get("/api/papers/1/pack", raw=True)
    with open(OUT, "wb") as f:
        f.write(data)
    print("导出字节:", len(data))
    import zipfile
    with zipfile.ZipFile(OUT) as z:
        names = z.namelist()
        print("包内:", names[:6], "… 共", len(names))
        mf = json.loads(z.read("manifest.json").decode())
        print("manifest:", mf["subject"], mf["paper"], mf["question_count"], "题")

    insp = post_file("/api/packs/inspect", OUT)
    print("inspect:", insp["questions"], "题 /", insp["media"], "图")

    out = post_file("/api/packs/import", OUT, {"as_new_subject": "true"})
    print("导入:", out)
    qs = get(f"/api/papers/{out['paper_id']}/questions")
    print("导入后题数:", len(qs), "| 首题:", qs[0]["stem"][:40])
    # 校验图片是否指向新 paper 目录且文件存在
    import re
    refs = set()
    for q in qs:
        for m in re.finditer(r"/media/([^\"')\s]+)", q["stem"] + q["options"] + (q["analysis"] or "")):
            refs.add(m.group(1))
    ok = 0
    for r in refs:
        p = os.path.join("data", "media", r.replace("/", os.sep))
        ok += 1 if os.path.exists(p) else 0
    print("图片引用:", len(refs), "存在:", ok)

    # 清理：导入产生的科目/试卷不留在正式库里（按名字特征兜底扫一遍）
    try:
        subs = req("GET", "/api/subjects")
        for s_ in subs:
            nm = s_["name"]
            if "自测" in nm or "导入" in nm:
                req("DELETE", f"/api/subjects/{s_['id']}")
                print("cleanup subject", s_["id"], nm)
    except Exception as e:
        print("cleanup skipped:", e)
