"""A tiny local AI-chat mock used to test the browser adapter for real.

This is NOT a real AI provider. It exists so the session save/restore, login
detection and send/capture mechanics can be tested with a real Chromium.
"""

from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LOGIN_HTML = """<!doctype html><html><head><title>Mock AI - login</title></head>
<body><h1>Mock AI</h1><a id="login-link" href="/do-login">Log in</a></body></html>"""

CHAT_HTML = """<!doctype html><html><head><title>Mock AI</title></head>
<body>
<div id="user">Demo User</div>
<h1>Mock AI Chat</h1>
<div id="messages"></div>
<textarea id="prompt-textarea" placeholder="Message"></textarea>
<button data-testid="send-button">Send</button>
<script>
document.querySelector('[data-testid="send-button"]').addEventListener('click', () => {
  const text = document.querySelector('#prompt-textarea').value;
  const user = document.createElement('div');
  user.setAttribute('data-message-author-role', 'user');
  user.textContent = text;
  document.querySelector('#messages').appendChild(user);
  setTimeout(() => {
    const bot = document.createElement('div');
    bot.setAttribute('data-message-author-role', 'assistant');
    bot.textContent = 'Echo: ' + text;
    document.querySelector('#messages').appendChild(bot);
  }, 200);
});
</script>
</body></html>"""


class MockHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # silence
        return

    def _cookie_ok(self) -> bool:
        header = self.headers.get("Cookie", "")
        return "session=ok" in header

    def do_GET(self):
        if self.path == "/do-login":
            self.send_response(302)
            self.send_header("Set-Cookie", "session=ok; Path=/")
            self.send_header("Location", "/chat")
            self.end_headers()
            return
        if self.path == "/login":
            self._html(LOGIN_HTML)
            return
        if self.path in ("/chat", "/"):
            if not self._cookie_ok():
                self.send_response(302)
                self.send_header("Location", "/login")
                self.end_headers()
                return
            self._html(CHAT_HTML)
            return
        if self.path == "/healthz":
            self._text("ok")
            return
        self.send_response(404)
        self.end_headers()

    def _html(self, body: str) -> None:
        data = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _text(self, body: str) -> None:
        data = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def start_mock_server() -> tuple[ThreadingHTTPServer, str, threading.Thread]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), MockHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{port}", thread
