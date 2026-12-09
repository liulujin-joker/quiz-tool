"""用 Python 直接打本地 API，避免 PowerShell 引号地狱。"""
import json
import sys
import urllib.request

B = "http://127.0.0.1:8766"


def req(method, path, payload=None, timeout=60):
    body = json.dumps(payload).encode() if payload is not None else None
    r = urllib.request.Request(B + path, data=body, method=method,
                               headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        raw = resp.read().decode()
        return json.loads(raw) if raw.strip() else {}


if __name__ == "__main__":
    p = req("POST", "/api/ai/providers/preset", {"preset": "ollama", "name": "本地 Ollama"})
    print("ollama provider:", p["id"], p["name"], p["base_url"], p["model"])
    app = req("GET", "/api/settings/appearance")
    print("appearance keys:", list(app)[:6])
