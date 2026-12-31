#!/usr/bin/env python3
"""人情账本：红事 / 白事 / 人情来往。Python 标准库 + SQLite，无第三方依赖。"""
import base64
import csv
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import sqlite3
import threading
import time
import urllib.error
import urllib.request
import uuid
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
FAVICON_ICO_B64 = (
    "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"
    "eU826wopjQtv/0XLaVf9qHPL8y/Ubnrpj3Wfb9laafckjGO5tVUKRIRwTZV//NQpyWnfvaRz6vzvd218+vd1ry19cJJWyq+JRKyE"
    "6714S1t746JZkEvWov/QFIC8AOH+E0+stkg/FjGNeWnXhWc7PO6sGYlzFlzTMX7mzLRyberc3hLWWtNX6NAYhBBcd8okW1phbtuw"
    "Ib7usafG7nqvqcoMhyhuWch6/gqXxYJbdw88Nlf24OQvx41dLIW43ZDCSKf7oJRC1ZjRdt1JEzOjpzWkDdPUR2LP7ogg8PDEnk2b"
    "4507WqOJz/aEpZSIx2PwlfaV1ktv2dWxGBhII1Du6GzuwPH948Z+yyS6h4WYHRZC+q4Lx3GhlX/s3/xgUPChVihkwbAs2For0vot"
    "j/nOW3d1vMslDoLnmpXGCgRGAgAeGTduihJ6DgPnM9FkQRRXYARrwrEHE1iCoJnTxLyNgDelFq/8bNeu4PB0ES2DMSQBiwCxeBDX"
    "Fo0eHa2UMuwKwbb+ahyfDwvBltaUVMpesmfg8fnFAC0Z4pDz/wGw0faJ4x1EjgAAAABJRU5ErkJggg=="
)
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


def tg_config(conn):
    return {
        "botToken": get_setting(conn, "tg_bot_token") or os.environ.get("TG_BOT_TOKEN", ""),
        "chatId": get_setting(conn, "tg_chat_id") or os.environ.get("TG_CHAT_ID", ""),
        "backupTime": get_setting(conn, "tg_backup_time") or "03:00",
        "enabled": (get_setting(conn, "tg_enabled") or "0") == "1",
        "pending": (get_setting(conn, "tg_backup_pending") or "0") == "1",
        "lastStatus": get_setting(conn, "tg_last_backup_status") or "尚未执行",
        "lastDate": get_setting(conn, "tg_last_backup_date") or "",
    }


def mark_data_dirty(conn):
    try:
        version = int(get_setting(conn, "tg_data_version") or "0")
    except ValueError:
        version = 0
    set_setting(conn, "tg_data_version", str(version + 1))
    set_setting(conn, "tg_backup_pending", "1")


def send_backup_to_telegram(caption="夜间自动备份"):
    with db() as conn:
        cfg = tg_config(conn)
        version = get_setting(conn, "tg_data_version") or "0"
        rows = conn.execute("SELECT * FROM records ORDER BY date, id").fetchall()
    if not cfg["botToken"] or not cfg["chatId"]:
        raise ValueError("请先配置 Telegram Bot Token 和 Chat ID")
    payload = {"app": "renqing-ledger", "version": 1, "exported_at": now_iso(),
               "records": [row_to_record(r) for r in rows]}
    file_bytes = json.dumps(payload, ensure_ascii=False, indent=2).encode()
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    boundary = uuid.uuid4().hex
    parts = []
    for name, value in (("chat_id", cfg["chatId"]),
                        ("caption", f"人情账本{caption} {stamp}，共 {len(rows)} 笔")):
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode())
    parts.append((f"--{boundary}\r\nContent-Disposition: form-data; name=\"document\"; "
                  f"filename=\"renqing-ledger-{stamp}.json\"\r\n"
                  "Content-Type: application/json\r\n\r\n").encode())
    parts.append(file_bytes)
    parts.append(f"\r\n--{boundary}--\r\n".encode())
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{cfg['botToken']}/sendDocument",
        data=b"".join(parts), method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            result = json.loads(resp.read().decode())
        if not result.get("ok"):
            raise RuntimeError(result.get("description", "Telegram 返回失败"))
    except Exception as exc:
        with db() as conn:
            set_setting(conn, "tg_last_backup_status", f"失败 ({datetime.now():%Y-%m-%d %H:%M})：{str(exc)[:80]}")
            conn.commit()
        raise
    with db() as conn:
        set_setting(conn, "tg_last_backup_status", f"成功 ({datetime.now():%Y-%m-%d %H:%M})")
        set_setting(conn, "tg_last_backup_date", datetime.now().strftime("%Y-%m-%d"))
        if (get_setting(conn, "tg_data_version") or "0") == version:
            set_setting(conn, "tg_backup_pending", "0")
        conn.commit()


def backup_scheduler_loop():
    last_attempt = 0.0
    while True:
        try:
            with db() as conn:
                cfg = tg_config(conn)
            if cfg["enabled"] and cfg["botToken"] and cfg["chatId"] and cfg["pending"]:
                now = datetime.now()
                try:
                    hh, mm = map(int, cfg["backupTime"].split(":"))
                except ValueError:
                    hh, mm = 3, 0
                in_window = 0 <= (now.hour * 60 + now.minute) - (hh * 60 + mm) < 5
                if in_window and cfg["lastDate"] != now.strftime("%Y-%m-%d") and time.time() - last_attempt >= 60:
                    last_attempt = time.time()
                    print("[Backup Scheduler] 有数据变更，开始夜间自动备份...", flush=True)
                    try:
                        send_backup_to_telegram()
                        print("[Backup Scheduler] 夜间自动备份成功", flush=True)
                    except Exception as exc:
                        print(f"[Backup Scheduler] 发送失败，保留待备份标记重试: {exc}", flush=True)
        except Exception as exc:
            print(f"[Backup Scheduler] 异常: {exc}", flush=True)
        time.sleep(20)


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
        if path in ("/favicon.ico", "/favicon.png"):
            body = base64.b64decode(FAVICON_ICO_B64)
            self.send_response(200)
            self.send_header("Content-Type", "image/x-icon")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "public, max-age=86400")
            self.end_headers()
            self.wfile.write(body)
            return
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
            if path == "/api/tg-config":
                cfg = tg_config(conn)
                return self.send_json({
                    "enabled": cfg["enabled"], "backupTime": cfg["backupTime"],
                    "chatId": cfg["chatId"], "hasToken": bool(cfg["botToken"]),
                    "pending": cfg["pending"], "lastStatus": cfg["lastStatus"],
                })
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
            if path == "/api/tg-config":
                token = str(data.get("botToken", "")).strip()
                if token:
                    set_setting(conn, "tg_bot_token", token)
                set_setting(conn, "tg_chat_id", str(data.get("chatId", "")).strip())
                bt = str(data.get("backupTime", "03:00")).strip()
                if not re.match(r"^([01]\d|2[0-3]):[0-5]\d$", bt):
                    bt = "03:00"
                set_setting(conn, "tg_backup_time", bt)
                set_setting(conn, "tg_enabled", "1" if data.get("enabled") else "0")
                conn.commit()
                cfg = tg_config(conn)
                print(f"[Backup Scheduler] 配置已更新 | 启用: {cfg['enabled']} | 计划时间: {cfg['backupTime']}", flush=True)
                return self.send_json({"ok": True, "enabled": cfg["enabled"],
                                       "backupTime": cfg["backupTime"], "chatId": cfg["chatId"],
                                       "hasToken": bool(cfg["botToken"]), "pending": cfg["pending"],
                                       "lastStatus": cfg["lastStatus"]})
            if path == "/api/backup/telegram":
                try:
                    send_backup_to_telegram("手动备份")
                    print("[Backup Scheduler] 手动发送成功", flush=True)
                except Exception as exc:
                    print(f"[Backup Scheduler] 手动发送失败: {exc}", flush=True)
                    return self.send_json({"error": str(exc)}, 400)
                with db() as conn2:
                    cfg = tg_config(conn2)
                return self.send_json({"ok": True, "lastStatus": cfg["lastStatus"], "pending": cfg["pending"]})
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
                mark_data_dirty(conn)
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
                mark_data_dirty(conn)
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
            if cur.rowcount:
                mark_data_dirty(conn)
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
            if cur.rowcount:
                mark_data_dirty(conn)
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
    threading.Thread(target=backup_scheduler_loop, daemon=True).start()
    print(f"[renqing-ledger] listening on {HOST}:{PORT}, db={DB_PATH}", flush=True)
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
