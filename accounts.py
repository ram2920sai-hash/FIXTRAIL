import hashlib
import re
import secrets
import sqlite3
import time
from contextlib import closing

SESSION_AGE = 7 * 24 * 60 * 60
COOKIE_NAME = "fixtrail_session"
EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")


def password_hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 600000)


def token_hash(token):
    return hashlib.sha256(token.encode("utf-8")).digest()


class Accounts:
    def __init__(self, path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as database, database:
            database.executescript("""
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    salt BLOB NOT NULL,
                    password_hash BLOB NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash BLOB PRIMARY KEY,
                    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    expires_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS sessions_expiry ON sessions(expires_at);
            """)

    def connect(self):
        database = sqlite3.connect(self.path, timeout=5)
        database.row_factory = sqlite3.Row
        database.execute("PRAGMA foreign_keys = ON")
        return database

    def create(self, name, email, password):
        user = {"id": secrets.token_hex(16), "name": name, "email": email}
        salt = secrets.token_bytes(16)
        digest = password_hash(password, salt)
        with closing(self.connect()) as database, database:
            database.execute(
                "INSERT INTO users VALUES (?, ?, ?, ?, ?)",
                (user["id"], name, email, salt, digest),
            )
        return user

    def verify(self, email, password):
        with closing(self.connect()) as database:
            row = database.execute(
                "SELECT id, name, email, salt, password_hash FROM users WHERE email = ?",
                (email,),
            ).fetchone()
        candidate = password_hash(password, row["salt"] if row else bytes(16))
        if not row or not secrets.compare_digest(candidate, row["password_hash"]):
            return None
        return {key: row[key] for key in ("id", "name", "email")}

    def start_session(self, user, previous_token):
        token = secrets.token_urlsafe(32)
        now = int(time.time())
        with closing(self.connect()) as database, database:
            database.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
            if previous_token:
                database.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash(previous_token),))
            database.execute(
                "INSERT INTO sessions VALUES (?, ?, ?)",
                (token_hash(token), user["id"], now + SESSION_AGE),
            )
        return token

    def current_user(self, token):
        if not token:
            return None
        with closing(self.connect()) as database:
            row = database.execute(
                """SELECT users.id, users.name, users.email FROM users
                   JOIN sessions ON users.id = sessions.user_id
                   WHERE sessions.token_hash = ? AND sessions.expires_at > ?""",
                (token_hash(token), int(time.time())),
            ).fetchone()
        return dict(row) if row else None

    def end_session(self, token):
        if token:
            with closing(self.connect()) as database, database:
                database.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash(token),))

