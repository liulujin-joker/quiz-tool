"""本地假 OpenAI 兼容服务，只用于验证 AI 通路（不联网、不花钱）。"""
from __future__ import annotations

import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TEXT = (
    "## 解题思路\n\n"
    "这道题考的是**分段函数求值**：先把 $x=0$ 代进对应分支。\n\n"
    "1. 因为 $0 \\le 1$，取第一支 $f(x)=2x+1$\n"
    "2. 代入得 $f(0)=2\\times 0+1=1$\n\n"
    "所以填 `1`。\n\n"
    "$$\nf(0)=\\frac{1}{2}\\cdot 2 = 1\n$$\n"
)


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path.rstrip("/") == "/v1/models":
            body = json.dumps({"object": "list", "data": [{"id": "mock-model", "object": "model"}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_error(404)

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n).decode("utf-8", "ignore") if n else "{}"
        try:
            req = json.loads(raw or "{}")
        except json.JSONDecodeError:
            req = {}
        stream = bool(req.get("stream"))
        if self.path.rstrip("/").endswith("/chat/completions"):
            if stream:
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                for i in range(0, len(TEXT), 12):
                    chunk = {
                        "choices": [{"delta": {"content": TEXT[i:i + 12]}, "index": 0}],
                        "id": "chatcmpl-mock",
                        "object": "chat.completion.chunk",
                    }
                    self.wfile.write(f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n".encode())
                    self.wfile.flush()
                    time.sleep(0.01)
                self.wfile.write(b"data: [DONE]\n\n")
                self.wfile.flush()
                return
            body = json.dumps({
                "id": "chatcmpl-mock",
                "object": "chat.completion",
                "model": req.get("model", "mock"),
                "choices": [{"index": 0, "message": {"role": "assistant",
                             "content": "SCORE: 3\nCOMMENT: 要点答到 2 个，第 3 点缺失，给 3 分。"},
                             "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30},
            }).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_error(404)


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("127.0.0.1", 8799), H)
    print("mock openai on 8799")
    srv.serve_forever()
