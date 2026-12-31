#!/usr/bin/env python3
"""人情账本：红事 / 白事 / 人情来往。Python 标准库 + SQLite，无第三方依赖。"""
import csv
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import sqlite3
import time
from datetime import datetime, timezone
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "8767"))
DB_PATH = Path(os.environ.get("DB_PATH", str(ROOT / "data" / "renqing.db")))
APP_PASSWORD = os.environ.get("APP_PASSWORD", "").strip()

CATEGORIES = ("红事", "白事", "人情来往")
DIRECTIONS = ("out", "in")  # out=我随礼支出, in=我收礼收入
RETURNED = ("pending", "done", "none")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db():
    with db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                category TEXT NOT NULL,
                event TEXT NOT NULL DEFAULT '',
                person TEXT NOT NULL,
                relation TEXT NOT NULL DEFAULT '',
                direction TEXT NOT NULL DEFAULT 'out',
                amount_cents INTEGER NOT NULL,
                method TEXT NOT NULL DEFAULT '',
                place TEXT NOT NULL DEFAULT '',
                returned TEXT NOT NULL DEFAULT 'none',
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_records_date ON records(date);
            CREATE INDEX IF NOT EXISTS idx_records_person ON records(person);
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                created_at INTEGER NOT NULL
            );
            """
        )


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get_setting(conn, key):
    row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else None


def set_setting(conn, key, value):
    conn.execute(
        "INSERT INTO settings(key,value) VALUES(?,?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )


def hash_password(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000).hex()


def password_state(conn):
    """返回 'env' / 'set' / 'unset'。"""
    if APP_PASSWORD:
        return "env"
    return "set" if get_setting(conn, "password_hash") else "unset"


def check_password(conn, password):
    if APP_PASSWORD:
        return hmac.compare_digest(password, APP_PASSWORD)
    salt = get_setting(conn, "password_salt")
    stored = get_setting(conn, "password_hash")
    if not salt or not stored:
        return False
    return hmac.compare_digest(hash_password(password, salt), stored)


def store_password(conn, password):
    salt = secrets.token_hex(16)
    set_setting(conn, "password_salt", salt)
    set_setting(conn, "password_hash", hash_password(password, salt))


def row_to_record(row):
    return {
        "id": row["id"],
        "date": row["date"],
        "category": row["category"],
        "event": row["event"],
        "person": row["person"],
        "relation": row["relation"],
        "direction": row["direction"],
        "amount": row["amount_cents"] / 100,
        "method": row["method"],
        "place": row["place"],
        "returned": row["returned"],
        "note": row["note"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def validate_record(data):
    date = str(data.get("date", "")).strip()
    if not DATE_RE.match(date):
        raise ValueError("日期格式不对")
    try:
        datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        raise ValueError("日期不存在")
    category = str(data.get("category", "")).strip()
    if category not in CATEGORIES:
        raise ValueError("类别只能是红事、白事或人情来往")
    person = str(data.get("person", "")).strip()
    if not person:
        raise ValueError("请填写对方姓名")
    if len(person) > 50:
        raise ValueError("姓名太长")
    direction = str(data.get("direction", "out")).strip()
    if direction not in DIRECTIONS:
        raise ValueError("方向不对")
    try:
        amount = float(data.get("amount", 0))
    except (TypeError, ValueError):
        raise ValueError("金额不对")
    if not (0 < amount <= 10_000_000):
        raise ValueError("金额要在 0 到 1000 万之间")
    returned = str(data.get("returned", "pending" if direction == "in" else "none")).strip()
    if returned not in RETURNED:
        returned = "pending" if direction == "in" else "none"
    if direction == "out":
        returned = "none"
    return {
        "date": date,
        "category": category,
        "event": str(data.get("event", "")).strip()[:50],
        "person": person,
        "relation": str(data.get("relation", "")).strip()[:20],
        "direction": direction,
        "amount_cents": int(round(amount * 100)),
        "method": str(data.get("method", "")).strip()[:20],
        "place": str(data.get("place", "")).strip()[:50],
        "returned": returned,
        "note": str(data.get("note", "")).strip()[:500],
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "RenqingLedger/1.0"

    def log_message(self, fmt, *args):
        pass

    # ---------- helpers ----------
    def send_json(self, obj, status=200, headers=None):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length > 20 * 1024 * 1024:
            raise ValueError("文件太大")
        raw = self.rfile.read(length) if length else b"{}"
        return json.loads(raw.decode("utf-8") or "{}")

    def session_token(self):
        raw = self.headers.get("Cookie", "")
        jar = cookies.SimpleCookie()
        try:
            jar.load(raw)
        except cookies.CookieError:
            return None
        morsel = jar.get("renqing_session")
        return morsel.value if morsel else None

    def authed(self, conn):
        token = self.session_token()
        if not token:
            return False
        row = conn.execute("SELECT created_at FROM sessions WHERE token=?", (token,)).fetchone()
        if not row:
            return False
        if time.time() - row["created_at"] > 90 * 24 * 3600:
            conn.execute("DELETE FROM sessions WHERE token=?", (token,))
            conn.commit()
            return False
        return True

    def require_auth(self, conn):
        if password_state(conn) == "unset":
            self.send_json({"error": "need_setup"}, 401)
            return False
        if not self.authed(conn):
            self.send_json({"error": "need_login"}, 401)
            return False
        return True

    def new_session(self, conn):
        token = secrets.token_urlsafe(32)
        conn.execute("INSERT INTO sessions(token,created_at) VALUES(?,?)", (token, int(time.time())))
        conn.commit()
        return {"Set-Cookie": f"renqing_session={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={90*24*3600}"}

    # ---------- routes ----------
    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/healthz":
            return self.send_json({"ok": True, "app": "renqing-ledger"})
        if path in ("/", "/index.html"):
            return self.serve_index()
        with db() as conn:
            if path == "/api/me":
                state = password_state(conn)
                return self.send_json({
                    "password_state": state,
                    "authed": state != "unset" and self.authed(conn),
                })
            if not self.require_auth(conn):
                return
            if path == "/api/records":
                rows = conn.execute(
                    "SELECT * FROM records ORDER BY date DESC, id DESC"
                ).fetchall()
                return self.send_json({"records": [row_to_record(r) for r in rows]})
            if path == "/api/export.json":
                rows = conn.execute("SELECT * FROM records ORDER BY date, id").fetchall()
                payload = {
                    "app": "renqing-ledger",
                    "version": 1,
                    "exported_at": now_iso(),
                    "records": [row_to_record(r) for r in rows],
                }
                body = json.dumps(payload, ensure_ascii=False, indent=2).encode()
                stamp = datetime.now().strftime("%Y%m%d")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Disposition", f'attachment; filename="renqing-ledger-{stamp}.json"')
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if path == "/api/export.csv":
                rows = conn.execute("SELECT * FROM records ORDER BY date, id").fetchall()
                buf = io.StringIO()
                writer = csv.writer(buf)
                writer.writerow(["日期", "类别", "事由", "对方", "关系", "方向", "金额", "方式", "地点", "回礼状态", "备注"])
                returned_cn = {"pending": "待回礼", "done": "已回礼", "none": ""}
                for r in rows:
                    rec = row_to_record(r)
                    writer.writerow([
                        rec["date"], rec["category"], rec["event"], rec["person"],
                        rec["relation"], "随礼支出" if rec["direction"] == "out" else "收礼收入",
                        f"{rec['amount']:.2f}", rec["method"], rec["place"],
                        returned_cn.get(rec["returned"], ""), rec["note"],
                    ])
                body = ("﻿" + buf.getvalue()).encode("utf-8")
                stamp = datetime.now().strftime("%Y%m%d")
                self.send_response(200)
                self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Content-Disposition", f'attachment; filename="renqing-ledger-{stamp}.csv"')
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
        return self.send_json({"error": "not_found"}, 404)

    def serve_index(self):
        index = ROOT / "index.html"
        if not index.exists():
            return self.send_json({"error": "index_missing"}, 500)
        body = index.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            data = self.read_json()
        except Exception:
            return self.send_json({"error": "请求内容不是有效 JSON"}, 400)
        with db() as conn:
            if path == "/api/setup":
                if password_state(conn) != "unset":
                    return self.send_json({"error": "已经设过密码了"}, 400)
                password = str(data.get("password", ""))
                if len(password) < 4:
                    return self.send_json({"error": "密码至少 4 位"}, 400)
                store_password(conn, password)
                conn.commit()
                return self.send_json({"ok": True}, headers=self.new_session(conn))
            if path == "/api/login":
                if password_state(conn) == "unset":
                    return self.send_json({"error": "need_setup"}, 401)
                if not check_password(conn, str(data.get("password", ""))):
                    time.sleep(0.5)
                    return self.send_json({"error": "密码不对"}, 401)
                return self.send_json({"ok": True}, headers=self.new_session(conn))
            if not self.require_auth(conn):
                return
            if path == "/api/logout":
                token = self.session_token()
                if token:
                    conn.execute("DELETE FROM sessions WHERE token=?", (token,))
                    conn.commit()
                return self.send_json(
                    {"ok": True},
                    headers={"Set-Cookie": "renqing_session=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"},
                )
            if path == "/api/change-password":
                if APP_PASSWORD:
                    return self.send_json({"error": "密码由环境变量 APP_PASSWORD 管理，请改环境变量"}, 400)
                if not check_password(conn, str(data.get("old_password", ""))):
                    return self.send_json({"error": "原密码不对"}, 401)
                new_password = str(data.get("new_password", ""))
                if len(new_password) < 4:
                    return self.send_json({"error": "新密码至少 4 位"}, 400)
                store_password(conn, new_password)
                conn.execute("DELETE FROM sessions")
                conn.commit()
                return self.send_json({"ok": True}, headers=self.new_session(conn))
            if path == "/api/records":
                try:
                    rec = validate_record(data)
                except ValueError as exc:
                    return self.send_json({"error": str(exc)}, 400)
                ts = now_iso()
                cur = conn.execute(
                    "INSERT INTO records(date,category,event,person,relation,direction,"
                    "amount_cents,method,place,returned,note,created_at,updated_at) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (rec["date"], rec["category"], rec["event"], rec["person"],
                     rec["relation"], rec["direction"], rec["amount_cents"],
                     rec["method"], rec["place"], rec["returned"], rec["note"], ts, ts),
                )
                conn.commit()
                row = conn.execute("SELECT * FROM records WHERE id=?", (cur.lastrowid,)).fetchone()
                return self.send_json({"record": row_to_record(row)}, 201)
            if path == "/api/import":
                records = data.get("records")
                if not isinstance(records, list):
                    return self.send_json({"error": "备份文件里没有 records"}, 400)
                try:
                    cleaned = [validate_record(r) for r in records]
                except ValueError as exc:
                    return self.send_json({"error": f"备份文件有问题：{exc}"}, 400)
                # 导入前先把现有账本快照到 data 目录，可回滚
                existing = conn.execute("SELECT * FROM records ORDER BY date, id").fetchall()
                if existing:
                    snap_dir = DB_PATH.parent / "snapshots"
                    snap_dir.mkdir(parents=True, exist_ok=True)
                    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
                    snap = snap_dir / f"before-import-{stamp}.json"
                    snap.write_text(json.dumps({
                        "app": "renqing-ledger", "version": 1,
                        "exported_at": now_iso(),
                        "records": [row_to_record(r) for r in existing],
                    }, ensure_ascii=False, indent=2), encoding="utf-8")
                ts = now_iso()
                conn.execute("DELETE FROM records")
                conn.executemany(
                    "INSERT INTO records(date,category,event,person,relation,direction,"
                    "amount_cents,method,place,returned,note,created_at,updated_at) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    [(r["date"], r["category"], r["event"], r["person"], r["relation"],
                      r["direction"], r["amount_cents"], r["method"], r["place"],
                      r["returned"], r["note"], ts, ts) for r in cleaned],
                )
                conn.commit()
                return self.send_json({"ok": True, "imported": len(cleaned)})
        return self.send_json({"error": "not_found"}, 404)

    def do_PUT(self):
        path = urlparse(self.path).path
        match = re.match(r"^/api/records/(\d+)$", path)
        if not match:
            return self.send_json({"error": "not_found"}, 404)
        try:
            data = self.read_json()
            rec = validate_record(data)
        except ValueError as exc:
            return self.send_json({"error": str(exc)}, 400)
        except Exception:
            return self.send_json({"error": "请求内容不是有效 JSON"}, 400)
        with db() as conn:
            if not self.require_auth(conn):
                return
            cur = conn.execute(
                "UPDATE records SET date=?,category=?,event=?,person=?,relation=?,"
                "direction=?,amount_cents=?,method=?,place=?,returned=?,note=?,updated_at=? "
                "WHERE id=?",
                (rec["date"], rec["category"], rec["event"], rec["person"],
                 rec["relation"], rec["direction"], rec["amount_cents"],
                 rec["method"], rec["place"], rec["returned"], rec["note"],
                 now_iso(), int(match.group(1))),
            )
            conn.commit()
            if cur.rowcount == 0:
                return self.send_json({"error": "这条记录不存在"}, 404)
            row = conn.execute("SELECT * FROM records WHERE id=?", (int(match.group(1)),)).fetchone()
            return self.send_json({"record": row_to_record(row)})

    def do_DELETE(self):
        path = urlparse(self.path).path
        match = re.match(r"^/api/records/(\d+)$", path)
        if not match:
            return self.send_json({"error": "not_found"}, 404)
        with db() as conn:
            if not self.require_auth(conn):
                return
            cur = conn.execute("DELETE FROM records WHERE id=?", (int(match.group(1)),))
            conn.commit()
            if cur.rowcount == 0:
                return self.send_json({"error": "这条记录不存在"}, 404)
            return self.send_json({"ok": True})


def main():
    init_db()
    if not APP_PASSWORD:
        with db() as conn:
            if password_state(conn) == "unset":
                print("[renqing-ledger] 首次启动：打开网页设置访问密码（无默认密码）", flush=True)
    print(f"[renqing-ledger] listening on {HOST}:{PORT}, db={DB_PATH}", flush=True)
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
