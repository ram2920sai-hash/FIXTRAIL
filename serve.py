import argparse
import base64
from getpass import getpass
import json
import os
import sqlite3
from http.cookies import CookieError, SimpleCookie
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

from accounts import Accounts, COOKIE_NAME, EMAIL, SESSION_AGE

ROOT = Path(__file__).resolve().parent
PROMPT = (ROOT / "repair_prompt.txt").read_text(encoding="utf-8")
ADDRESS = "127.0.0.1:8742"
ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent"


class RepairHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT / "dist"), **kwargs)

    def do_GET(self):
        if self.path == "/api/account":
            self.send_json(200, {"user": self.server.accounts.current_user(self.session_token())})
        else:
            super().do_GET()

    def session_token(self):
        cookies = SimpleCookie()
        try:
            cookies.load(self.headers.get("Cookie", ""))
        except CookieError:
            return None
        return cookies[COOKIE_NAME].value if COOKIE_NAME in cookies else None

    def send_json(self, status, payload, cookie=None):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.headers.get("Host") != ADDRESS or self.headers.get("Origin") != f"http://{ADDRESS}":
            self.send_error(403)
            return
        if self.path in {"/api/account/register", "/api/account/login", "/api/account/logout"}:
            self.handle_account()
        elif self.path == "/api/assessment":
            if not self.server.accounts.current_user(self.session_token()):
                self.send_json(401, {"error": "Sign in to analyze a product photo."})
                self.close_connection = True
                return
            self.assess()
        else:
            self.send_error(404)

    def handle_account(self):
        accounts = self.server.accounts
        previous = self.session_token()
        cookie_flags = "Path=/; HttpOnly; SameSite=Strict"
        if self.path == "/api/account/logout":
            accounts.end_session(previous)
            self.send_json(200, {"user": None}, f"{COOKIE_NAME}=; Max-Age=0; {cookie_flags}")
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 4096:
                raise ValueError
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError
            email = data.get("email", "").strip().lower()
            name = data.get("name", "").strip()
            password = data.get("password", "")
            if not EMAIL.fullmatch(email) or len(email) > 254 or not isinstance(password, str) or not 1 <= len(password) <= 128:
                raise ValueError
        except (AttributeError, TypeError, ValueError):
            self.send_json(400, {"error": "Enter a valid email and password."})
            return
        registering = self.path == "/api/account/register"
        if registering:
            if not 1 <= len(name) <= 60 or len(password) < 8:
                self.send_json(400, {"error": "Enter your name and a password of at least 8 characters."})
                return
            try:
                user = accounts.create(name, email, password)
            except sqlite3.IntegrityError:
                self.send_json(409, {"error": "An account with that email already exists. Sign in instead."})
                return
        else:
            user = accounts.verify(email, password)
            if not user:
                self.send_json(401, {"error": "Email or password is incorrect."})
                return
        token = accounts.start_session(user, previous)
        self.send_json(201 if registering else 200, {"user": user},
                       f"{COOKIE_NAME}={token}; Max-Age={SESSION_AGE}; {cookie_flags}")

    def assess(self):
        if not (key := os.environ.get("GEMINI_API_KEY", "").strip()):
            self.send_error(503)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 400000:
                self.send_error(413)
                return
            image = json.loads(self.rfile.read(size))["image"]
            if not base64.b64decode(image, validate=True).startswith(b"\xff\xd8\xff"):
                raise ValueError("JPEG required")
        except (KeyError, TypeError, ValueError):
            self.send_error(400)
            return

        payload = {
            "contents": [{"parts": [
                {"text": PROMPT},
                {"inlineData": {"mimeType": "image/jpeg", "data": image}},
            ]}],
            "generationConfig": {"responseMimeType": "application/json"},
        }
        request = Request(ENDPOINT, json.dumps(payload).encode(), {
            "Content-Type": "application/json", "x-goog-api-key": key,
        })
        try:
            with urlopen(request, timeout=80) as result:
                body = result.read()
        except (URLError, TimeoutError):
            self.send_error(502)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run FixTrail on this laptop.")
    parser.add_argument("--ask-key", action="store_true", help="Read a Gemini API key for this session only.")
    parser.add_argument('--open', action='store_true', help='Open FixTrail after the server starts.')
    parser.add_argument("--port", type=int, default=8742)
    parser.add_argument("--data", type=Path, default=ROOT / ".fixtrail-data" / "accounts.sqlite3")
    args = parser.parse_args()
    ADDRESS = f"127.0.0.1:{args.port}"
    if args.ask_key and not os.environ.get("GEMINI_API_KEY", "").strip():
        key = getpass("Gemini API key (press Enter for demo mode): ").strip()
        if key:
            os.environ["GEMINI_API_KEY"] = key
    with ThreadingHTTPServer(("127.0.0.1", args.port), RepairHandler) as server:
        server.accounts = Accounts(args.data)
        print(f"FixTrail ready at http://{ADDRESS}/", flush=True)
        if args.open:
            webbrowser.open(f'http://{ADDRESS}/')
        server.serve_forever()

