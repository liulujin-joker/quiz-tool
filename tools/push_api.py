# -*- coding: utf-8 -*-
"""把这个仓库当前内容推到 GitHub（走 Git Data API）。

本机 github.com:443 不通、只有 api.github.com 可达，所以 git push 用不了，
这里直接建 blob/tree/commit 再移动分支指针。凭据取自 git credential（不落盘、不入库）。

用法：
    python tools/push_api.py            # 追加一个新提交
    python tools/push_api.py --message "改了什么"
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

OWNER = "liulujin-joker"
REPO = "quiz-tool"
BRANCH = "main"
API = "https://api.github.com"


def get_token() -> str:
    p = subprocess.run(
        ["git", "credential", "fill"],
        input="protocol=https\nhost=github.com\n\n",
        capture_output=True,
        text=True,
    )
    for line in p.stdout.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1].strip()
    raise SystemExit("拿不到 GitHub 凭据：先跑一次 git credential approve 或 gh auth login")


TOKEN = get_token()


def call(method: str, path: str, payload=None):
    headers = {
        "Authorization": f"token {TOKEN}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "quiz-tool-push",
    }
    data = None
    if payload is not None:
        data = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(API + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read().decode()
            return json.loads(body) if body.strip() else {}
    except urllib.error.HTTPError as e:
        raise SystemExit(f"{method} {path} -> {e.code}: {e.read().decode()[:400]}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--message", default="更新")
    args = ap.parse_args()

    names = subprocess.run(
        ["git", "-c", "core.quotepath=false", "ls-files"],
        capture_output=True, text=True, encoding="utf-8",
    ).stdout.splitlines()
    files = [f for f in names if f and os.path.isfile(f)]
    print(f"{len(files)} 个文件")

    tree = []
    for i, path in enumerate(files, 1):
        raw = open(path, "rb").read()
        blob = call("POST", f"/repos/{OWNER}/{REPO}/git/blobs",
                    {"content": base64.b64encode(raw).decode(), "encoding": "base64"})
        tree.append({"path": path.replace(os.sep, "/"), "mode": "100644",
                     "type": "blob", "sha": blob["sha"]})
        if i % 20 == 0:
            print(f"  {i}/{len(files)}")

    t = call("POST", f"/repos/{OWNER}/{REPO}/git/trees", {"tree": tree})
    parents = [call("GET", f"/repos/{OWNER}/{REPO}/git/ref/heads/{BRANCH}")["object"]["sha"]]
    commit = call("POST", f"/repos/{OWNER}/{REPO}/git/commits",
                  {"message": args.message, "tree": t["sha"], "parents": parents})
    call("PATCH", f"/repos/{OWNER}/{REPO}/git/refs/heads/{BRANCH}",
         {"sha": commit["sha"], "force": True})
    print("pushed:", commit["sha"][:10])
    print(f"https://github.com/{OWNER}/{REPO}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
