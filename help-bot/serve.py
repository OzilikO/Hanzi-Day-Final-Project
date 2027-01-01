"""The help bot without Docker, for development: the same address and answers as the
Cog container.

    python serve.py        -> http://127.0.0.1:5001/predictions
"""

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from finder import Finder
from model import MINILM

MAX_BODY = 10_000


def handler(finder: Finder) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def answer(self, status: int, body: dict) -> None:
            data = json.dumps(body, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/health-check":
                return self.answer(200, {"status": "READY"})
            return self.answer(404, {"detail": "Not found"})

        def do_POST(self):
            if self.path != "/predictions":
                return self.answer(404, {"detail": "Not found"})
            try:
                size = min(int(self.headers.get("Content-Length", 0)), MAX_BODY)
                question = json.loads(self.rfile.read(size))["input"]["question"]
                output = finder.find(question)
            except (ValueError, KeyError, TypeError, AttributeError):
                return self.answer(422, {"detail": "Send {input: {question: ...}}"})
            return self.answer(200, {"status": "succeeded", "output": output})

    return Handler


if __name__ == "__main__":
    MINILM.download()
    port = int(os.environ.get("PORT", "5001"))
    print(f"Help bot: http://127.0.0.1:{port}/predictions", flush=True)
    server = ThreadingHTTPServer(("127.0.0.1", port), handler(Finder.load()))
    server.serve_forever()
