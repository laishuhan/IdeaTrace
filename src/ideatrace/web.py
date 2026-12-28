"""为 IdeaTrace 提供 Web 交互前端（Apple design language）。

服务端复用 ideatrace.main 的流式能力，以 SSE（Server-Sent Events）向浏览器
推送模型回答，前端见 static/index.html。

启动：
    uv run ideatrace-web
    # 或
    uv run python -m ideatrace.web
"""

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from ideatrace.main import MODEL, SYSTEM_PROMPT, chat_stream

HOST = "127.0.0.1"
PORT = 8787

STATIC_DIR = Path(__file__).resolve().parent / "static"
INDEX_HTML = STATIC_DIR / "index.html"


class Handler(BaseHTTPRequestHandler):
    server_version = "ideatrace-web/0.1"

    def log_message(self, fmt: str, *args) -> None:  # noqa: A003
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _send_json(self, status: int, obj) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        if self.path in ("/", "/index.html"):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(INDEX_HTML.stat().st_size))
            self.end_headers()
            with INDEX_HTML.open("rb") as f:
                self.wfile.write(f.read())
        elif self.path == "/api/health":
            self._send_json(200, {"ok": True, "model": MODEL})
        else:
            self._send_json(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        if self.path != "/api/chat":
            self._send_json(404, {"error": "not found"})
            return

        length = int(self.headers.get("Content-Length", 0) or 0)
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            self._send_json(400, {"error": "请求不是合法 JSON"})
            return

        messages = payload.get("messages")
        if not isinstance(messages, list) or not messages:
            # 兼容旧的单条 message 字段
            message = (payload.get("message") or "").strip()
            if not message:
                self._send_json(400, {"error": "messages 不能为空"})
                return
            messages = [{"role": "user", "content": message}]
        if not all(
            isinstance(m, dict) and m.get("role") and m.get("content")
            for m in messages
        ):
            self._send_json(400, {"error": "messages 格式不正确"})
            return

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.end_headers()

        # 点子先例检索：为对话注入系统提示（前端未自带 system 消息时）
        if not any(m.get("role") == "system" for m in messages):
            messages = [{"role": "system", "content": SYSTEM_PROMPT}] + messages

        try:
            for delta in chat_stream(messages):
                event = f"data: {json.dumps({'delta': delta}, ensure_ascii=False)}\n\n"
                self.wfile.write(event.encode("utf-8"))
                self.wfile.flush()
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()
        except Exception as e:  # noqa: BLE001
            event = f"data: {json.dumps({'error': str(e)}, ensure_ascii=False)}\n\n"
            self.wfile.write(event.encode("utf-8"))
            self.wfile.flush()


def main() -> None:
    if not INDEX_HTML.exists():
        raise SystemExit(f"找不到前端页面：{INDEX_HTML}")
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"IdeaTrace Web 前端已启动：http://{HOST}:{PORT}")
    print(f"模型：{MODEL}   退出：Ctrl+C")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
