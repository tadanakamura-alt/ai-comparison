#!/usr/bin/env python3
"""
AI Comparison Proxy Server
Run: python3 server.py
"""

import json
import urllib.request
import urllib.error
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path

import os
PORT        = int(os.environ.get("PORT", 3000))
PUBLIC      = Path(__file__).parent / "public"
CONFIG_FILE = Path(__file__).parent / "config.json"   # APIキー永続化ファイル


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print(f"  {self.address_string()} {fmt % args}")

    # ── Static files + config GET ─────────────────────────────────────────────
    def do_GET(self):
        path = self.path.split("?")[0]

        # APIキー設定の読み込み
        if path == "/api/config":
            self._serve_config()
            return

        if path == "/":
            path = "/index.html"
        filepath = PUBLIC / path.lstrip("/")
        if filepath.exists() and filepath.is_file():
            ctype = "text/html" if path.endswith(".html") else "application/octet-stream"
            data = filepath.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", len(data))
            self.end_headers()
            self.wfile.write(data)
        else:
            self.send_error(404)

    def _serve_config(self):
        data = CONFIG_FILE.read_bytes() if CONFIG_FILE.exists() else b"{}"
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", len(data))
        self.end_headers()
        self.wfile.write(data)

    # ── POST dispatcher ───────────────────────────────────────────────────────
    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body   = json.loads(self.rfile.read(length))

        # APIキー設定の保存（JSON レスポンス）
        if self.path == "/api/config":
            self._save_config(body)
            return

        # SSE ストリーミングエンドポイント
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()

        try:
            if self.path == "/api/openai":
                self._proxy_openai(body)
            elif self.path == "/api/gemini":
                self._proxy_gemini(body)
            elif self.path == "/api/claude":
                self._proxy_claude(body)
            else:
                self._sse({"error": "Unknown endpoint"})
        except BrokenPipeError:
            pass
        except Exception as e:
            try:
                self._sse({"error": str(e)})
            except Exception:
                pass

    def _save_config(self, body):
        try:
            CONFIG_FILE.write_text(
                json.dumps(body, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            resp = b'{"ok":true}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", len(resp))
            self.end_headers()
            self.wfile.write(resp)
        except Exception as e:
            self.send_error(500, str(e))

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    # ── SSE helpers ───────────────────────────────────────────────────────────
    def _sse(self, obj):
        line = f"data: {json.dumps(obj, ensure_ascii=False)}\n\n"
        self.wfile.write(line.encode())
        self.wfile.flush()

    def _sse_done(self):
        self.wfile.write(b"data: [DONE]\n\n")
        self.wfile.flush()

    def _stream_sse(self, upstream_req):
        try:
            with urllib.request.urlopen(upstream_req) as resp:
                buf = b""
                while True:
                    chunk = resp.read(512)
                    if not chunk:
                        break
                    buf += chunk
                    while b"\n" in buf:
                        line_b, buf = buf.split(b"\n", 1)
                        line = line_b.decode("utf-8", errors="replace").rstrip("\r")
                        yield line
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="replace")
            try:
                msg = json.loads(err_body).get("error", {})
                if isinstance(msg, dict):
                    msg = msg.get("message", str(msg))
            except Exception:
                msg = err_body[:300]
            self._sse({"error": msg})
            return

    # ── OpenAI ────────────────────────────────────────────────────────────────
    # Web検索あり → Responses API (/v1/responses)
    # Web検索なし → Chat Completions API (/v1/chat/completions)
    def _proxy_openai(self, body):
        api_key    = body.get("apiKey", "")
        model      = body.get("model", "gpt-5.4")
        prompt     = body.get("prompt", "")
        web_search = body.get("webSearch", False)

        if web_search:
            # ── Responses API（web_search_preview 対応）──────────────────────
            req_body = {
                "model": model,
                "input": prompt,
                "tools": [{"type": "web_search_preview"}],
                "stream": True,
            }
            req = urllib.request.Request(
                "https://api.openai.com/v1/responses",
                data=json.dumps(req_body).encode(),
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            for line in self._stream_sse(req):
                if not line.startswith("data: "):
                    continue
                raw = line[6:].strip()
                if not raw or raw == "[DONE]":
                    continue
                try:
                    parsed = json.loads(raw)
                    t = parsed.get("type", "")
                    if t == "response.output_text.delta":
                        delta = parsed.get("delta", "")
                        if delta:
                            self._sse({"content": delta})
                    elif t == "response.web_search_call.in_progress":
                        # ✅ 正しいイベント名（searching は公式仕様に存在しない）
                        self._sse({"info": "🔍 Web検索中…"})
                    elif t == "response.web_search_call.completed":
                        self._sse({"info": None})
                    elif t == "response.failed":
                        msg = parsed.get("response", {}).get("error", {}).get("message", "Unknown error")
                        self._sse({"error": msg})
                        return
                except Exception:
                    pass
            self._sse_done()

        else:
            # ── Chat Completions API ─────────────────────────────────────────
            req_body = {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": True,
            }
            req = urllib.request.Request(
                "https://api.openai.com/v1/chat/completions",
                data=json.dumps(req_body).encode(),
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            for line in self._stream_sse(req):
                if not line.startswith("data: "):
                    continue
                raw = line[6:].strip()
                if raw == "[DONE]":
                    self._sse_done()
                    continue
                try:
                    parsed = json.loads(raw)
                    choice = parsed.get("choices", [{}])[0]
                    delta  = choice.get("delta", {})
                    if delta.get("content"):
                        self._sse({"content": delta["content"]})
                except Exception:
                    pass

    # ── Gemini ────────────────────────────────────────────────────────────────
    # Web検索: Google Search Grounding
    def _proxy_gemini(self, body):
        api_key    = body.get("apiKey", "")
        model      = body.get("model", "gemini-3.1-pro-preview")
        prompt     = body.get("prompt", "")
        web_search = body.get("webSearch", False)

        req_body = {
            "contents": [{"parts": [{"text": prompt}]}]
        }
        if web_search:
            req_body["tools"] = [{"google_search": {}}]

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:streamGenerateContent?alt=sse&key={api_key}"
        )
        req = urllib.request.Request(
            url,
            data=json.dumps(req_body).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        # ✅ Gemini は検索開始を示す専用イベントがないため、
        #    Web検索ONの場合はリクエスト開始時点でインジケータを表示し、
        #    最初のテキストチャンクが届いた時点でクリアする
        if web_search:
            self._sse({"info": "🔍 Google検索中…"})
        first_text = True

        for line in self._stream_sse(req):
            if not line.startswith("data: "):
                continue
            try:
                parsed    = json.loads(line[6:].strip())
                candidate = parsed.get("candidates", [{}])[0]

                for part in candidate.get("content", {}).get("parts", []):
                    text = part.get("text")
                    if text:
                        if web_search and first_text:
                            # 最初のテキストが来たら「検索中」インジケータをクリア
                            self._sse({"info": None})
                            first_text = False
                        self._sse({"content": text})
            except Exception:
                pass

        self._sse_done()

    # ── Claude ────────────────────────────────────────────────────────────────
    # Web検索: web_search_20250305 tool
    def _proxy_claude(self, body):
        api_key    = body.get("apiKey", "")
        model      = body.get("model", "claude-opus-4-6")
        prompt     = body.get("prompt", "")
        web_search = body.get("webSearch", False)

        req_body = {
            "model": model,
            "max_tokens": 4096,
            "messages": [{"role": "user", "content": prompt}],
            "stream": True,
        }
        if web_search:
            req_body["tools"] = [{
                "type": "web_search_20250305",
                "name": "web_search",
                "max_uses": 5,
            }]

        # ✅ anthropic-beta ヘッダーは web_search_20250305 には不要（公式仕様）
        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }

        req = urllib.request.Request(
            "https://api.anthropic.com/v1/messages",
            data=json.dumps(req_body).encode(),
            headers=headers,
            method="POST",
        )

        in_tool_use = False

        for line in self._stream_sse(req):
            if not line.startswith("data: "):
                continue
            try:
                parsed = json.loads(line[6:].strip())
                etype  = parsed.get("type", "")

                if etype == "content_block_start":
                    block = parsed.get("content_block", {})
                    btype = block.get("type", "")
                    # ✅ Web検索はサーバー側ツール → "server_tool_use"（"tool_use" ではない）
                    if btype == "server_tool_use":
                        in_tool_use = True
                        self._sse({"info": "🔍 Web検索中…"})
                    elif btype == "text":
                        in_tool_use = False
                        self._sse({"info": None})   # 検索完了 → インジケータ消去

                elif etype == "content_block_delta":
                    delta = parsed.get("delta", {})
                    if delta.get("type") == "text_delta" and not in_tool_use:
                        text = delta.get("text")
                        if text:
                            self._sse({"content": text})

            except Exception:
                pass

        self._sse_done()


if __name__ == "__main__":
    server = HTTPServer(("", PORT), Handler)
    print(f"\n  AI Comparison running → http://localhost:{PORT}\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n  Stopped.")
