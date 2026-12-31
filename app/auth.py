"""Local web login, sessions, auto-login and invite codes.

Security model for this prototype (see docs/PRIVACY_AND_LIMITS.md):
- First web access sets an administrator name + password (PBKDF2-HMAC-SHA256).
- LAN clients must log in (admin password or invite code); the native student
  window and overlay use the trusted localhost path.
- "自动登录" creates a 14-day session bound to the client IP; without it the
  browser session lasts 12 hours and the cookie is not persisted.
- Invite codes are generated/revoked by the administrator in the web UI;
  invited users get the "teacher" role (view/confirm/pause/start/stop only).
- First login shows a one-time reminder (modal) which is acknowledged via API.
"""
from __future__ import annotations

import hashlib
import os
import re
import secrets
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path

PBKDF2_ITERATIONS = 260_000
AUTO_LOGIN_SECONDS = 14 * 24 * 3600
SESSION_SECONDS = 12 * 3600
INVITE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
PAIRING_TTL_SECONDS = 300
PAIRING_MAX_TTL_SECONDS = 600
MAX_FAILURES = 5
FAILURE_WINDOW = 300.0
LOCK_SECONDS = 60.0


def normalize_ip(ip: str | None) -> str:
    value = (ip or "").strip()
    if value.startswith("::ffff:"):
        value = value[7:]
    return value or "unknown"


def _hash_password(password: str, salt: bytes, iterations: int) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations).hex()


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _clean_code(value: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (value or "").upper())


class AuthManager:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.RLock()
        self._failures: dict[str, list[float]] = {}
        self._init_db()

    # ------------------------------------------------------------- storage
    @contextmanager
    def _db(self):
        con = sqlite3.connect(str(self.path), timeout=10)
        con.row_factory = sqlite3.Row
        try:
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    def _init_db(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._db() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    role TEXT NOT NULL,
                    name TEXT NOT NULL,
                    ip TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    expires_at REAL NOT NULL,
                    auto_login INTEGER NOT NULL DEFAULT 0,
                    first_login INTEGER NOT NULL DEFAULT 0,
                    invite_id INTEGER
                );
                CREATE TABLE IF NOT EXISTS invites (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    code TEXT NOT NULL,
                    code_norm TEXT NOT NULL UNIQUE,
                    label TEXT NOT NULL DEFAULT '',
                    created_at REAL NOT NULL,
                    expires_at REAL NOT NULL,
                    revoked INTEGER NOT NULL DEFAULT 0,
                    used_count INTEGER NOT NULL DEFAULT 0,
                    last_used_at REAL
                );
                CREATE TABLE IF NOT EXISTS pair_codes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    code TEXT NOT NULL,
                    code_norm TEXT NOT NULL UNIQUE,
                    label TEXT NOT NULL DEFAULT '',
                    created_at REAL NOT NULL,
                    expires_at REAL NOT NULL,
                    used_at REAL,
                    used_by_ip TEXT
                );
                """
            )

    def _meta(self, con: sqlite3.Connection, key: str, default: str = "") -> str:
        row = con.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def _set_meta(self, con: sqlite3.Connection, key: str, value: str) -> None:
        con.execute(
            "INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )

    def setup_required(self) -> bool:
        with self._db() as con:
            return not bool(self._meta(con, "admin_name"))

    # ------------------------------------------------------------- passwords
    def _check_failures(self, ip: str) -> None:
        entry = self._failures.get(ip)
        if not entry:
            return
        now = time.time()
        if entry[2] > now:
            raise PermissionError("尝试次数过多，请稍后再试")
        if now - entry[1] > FAILURE_WINDOW:
            self._failures.pop(ip, None)

    def _record_failure(self, ip: str) -> None:
        now = time.time()
        entry = self._failures.get(ip)
        if not entry or now - entry[1] > FAILURE_WINDOW:
            entry = [0.0, now, 0.0]
        entry[0] += 1
        if entry[0] >= MAX_FAILURES:
            entry[2] = now + LOCK_SECONDS
        self._failures[ip] = entry

    def _clear_failures(self, ip: str) -> None:
        self._failures.pop(ip, None)

    def _create_session(
        self,
        con: sqlite3.Connection,
        role: str,
        name: str,
        ip: str,
        auto_login: bool,
        first_login: bool,
        invite_id: int | None = None,
    ) -> dict:
        token = secrets.token_urlsafe(32)
        now = time.time()
        expires = now + (AUTO_LOGIN_SECONDS if auto_login else SESSION_SECONDS)
        con.execute(
            "INSERT INTO sessions(id,role,name,ip,created_at,expires_at,auto_login,first_login,invite_id) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (_hash_token(token), role, name, normalize_ip(ip), now, expires, int(auto_login), int(first_login), invite_id),
        )
        return {
            "token": token,
            "role": role,
            "name": name,
            "ip": normalize_ip(ip),
            "auto_login": bool(auto_login),
            "expires_at": expires,
            "max_age": AUTO_LOGIN_SECONDS if auto_login else 0,
            "first_login_notice": bool(first_login),
        }

    def setup_admin(self, name: str, password: str, auto_login: bool, ip: str) -> dict:
        name = (name or "").strip()
        password = password or ""
        if not name:
            raise ValueError("请填写管理员名称")
        if len(name) > 40:
            raise ValueError("名称不能超过 40 个字符")
        if len(password) < 8:
            raise ValueError("密码至少需要 8 位")
        if len(password) > 128:
            raise ValueError("密码过长")
        with self._lock, self._db() as con:
            if self._meta(con, "admin_name"):
                raise RuntimeError("管理员已设置，请直接登录")
            salt = os.urandom(16)
            iterations = PBKDF2_ITERATIONS
            digest = _hash_password(password, salt, iterations)
            now = time.time()
            self._set_meta(con, "admin_name", name)
            self._set_meta(con, "admin_salt", salt.hex())
            self._set_meta(con, "admin_hash", digest)
            self._set_meta(con, "admin_iterations", str(iterations))
            self._set_meta(con, "admin_created_at", str(now))
            self._set_meta(con, "first_login_pending", "1")
            session = self._create_session(con, "admin", name, ip, auto_login, True)
            con.commit()
            return session

    def login(self, name: str, password: str, auto_login: bool, ip: str) -> dict:
        name = (name or "").strip()
        password = password or ""
        ip = normalize_ip(ip)
        with self._lock, self._db() as con:
            self._check_failures(ip)
            admin_name = self._meta(con, "admin_name")
            if not admin_name:
                raise RuntimeError("尚未设置管理员，请先完成首次设置")
            salt = bytes.fromhex(self._meta(con, "admin_salt", "00") or "00")
            digest = self._meta(con, "admin_hash")
            try:
                iterations = int(self._meta(con, "admin_iterations", str(PBKDF2_ITERATIONS)))
            except ValueError:
                iterations = PBKDF2_ITERATIONS
            candidate = _hash_password(password, salt, iterations)
            if name != admin_name or not secrets.compare_digest(candidate, digest):
                self._record_failure(ip)
                wait = self._failures.get(ip, [0, 0, 0])[2]
                if wait > time.time():
                    raise PermissionError("名称或密码不正确；尝试次数过多，请 60 秒后再试")
                raise PermissionError("名称或密码不正确")
            self._clear_failures(ip)
            first = self._meta(con, "first_login_pending", "0") != "0"
            session = self._create_session(con, "admin", admin_name, ip, auto_login, first)
            con.commit()
            return session

    def invite_login(self, code: str, display_name: str, auto_login: bool, ip: str) -> dict:
        norm = _clean_code(code)
        display_name = (display_name or "").strip() or "受邀教师"
        if len(display_name) > 40:
            raise ValueError("名称不能超过 40 个字符")
        if len(norm) < 4:
            raise ValueError("请输入邀请码")
        now = time.time()
        with self._lock, self._db() as con:
            row = con.execute("SELECT * FROM invites WHERE code_norm=?", (norm,)).fetchone()
            if not row:
                raise PermissionError("邀请码不存在")
            if row["revoked"]:
                raise PermissionError("邀请码已撤销")
            if row["expires_at"] < now:
                raise PermissionError("邀请码已过期，请向管理员索取新的邀请码")
            first = row["used_count"] == 0
            con.execute(
                "UPDATE invites SET used_count=used_count+1, last_used_at=? WHERE id=?",
                (now, row["id"]),
            )
            session = self._create_session(con, "teacher", display_name, ip, auto_login, first, row["id"])
            con.commit()
            return session

    # ------------------------------------------------------------- QR pairing
    def create_pair_code(self, label: str = "", ttl_seconds: int = PAIRING_TTL_SECONDS) -> dict:
        """Create a one-time teacher pairing code; invalidate older unused codes.

        This is intentionally separate from long-lived invite codes: the QR is
        displayed on the host screen and consumed once by the Android app.
        """
        label = (label or "").strip()
        if len(label) > 40:
            raise ValueError("备注不能超过 40 个字符")
        try:
            ttl = int(ttl_seconds)
        except (TypeError, ValueError):
            ttl = PAIRING_TTL_SECONDS
        ttl = max(60, min(PAIRING_MAX_TTL_SECONDS, ttl))
        now = time.time()
        with self._lock, self._db() as con:
            # Only one live QR at a time: make previous unused codes stale.
            con.execute("UPDATE pair_codes SET expires_at=? WHERE used_at IS NULL AND expires_at>?", (now, now))
            for _ in range(10):
                raw = "".join(secrets.choice(INVITE_ALPHABET) for _ in range(8))
                code = raw[:4] + "-" + raw[4:]
                norm = _clean_code(code)
                try:
                    con.execute(
                        "INSERT INTO pair_codes(code,code_norm,label,created_at,expires_at) VALUES(?,?,?,?,?)",
                        (code, norm, label, now, now + ttl),
                    )
                    con.commit()
                    return {
                        "code": code,
                        "label": label,
                        "created_at": now,
                        "expires_at": now + ttl,
                        "ttl_seconds": ttl,
                    }
                except sqlite3.IntegrityError:
                    continue
        raise RuntimeError("生成配对码失败，请重试")

    def pair_login(self, code: str, display_name: str, auto_login: bool, ip: str) -> dict:
        norm = _clean_code(code)
        display_name = (display_name or "").strip() or "Android教师"
        if len(display_name) > 40:
            raise ValueError("名称不能超过 40 个字符")
        if len(norm) < 4:
            raise ValueError("请输入配对码")
        now = time.time()
        with self._lock, self._db() as con:
            row = con.execute("SELECT * FROM pair_codes WHERE code_norm=?", (norm,)).fetchone()
            if not row:
                raise PermissionError("配对码不存在或已失效，请在电脑上重新生成二维码")
            if row["used_at"] is not None:
                raise PermissionError("配对码已使用，请在电脑上重新生成二维码")
            if row["expires_at"] < now:
                raise PermissionError("配对码已过期，请在电脑上重新生成二维码")
            cur = con.execute(
                "UPDATE pair_codes SET used_at=?, used_by_ip=? WHERE id=? AND used_at IS NULL",
                (now, normalize_ip(ip), row["id"]),
            )
            if cur.rowcount != 1:
                raise PermissionError("配对码已使用，请在电脑上重新生成二维码")
            session = self._create_session(con, "teacher", display_name, ip, auto_login, True)
            con.commit()
            return session

    # ------------------------------------------------------------- sessions
    def get_session(self, token: str | None, ip: str) -> dict | None:
        if not token:
            return None
        now = time.time()
        with self._db() as con:
            row = con.execute("SELECT * FROM sessions WHERE id=?", (_hash_token(token),)).fetchone()
            if not row or row["expires_at"] < now:
                return None
            if row["ip"] != normalize_ip(ip):
                return None
            return {
                "role": row["role"],
                "name": row["name"],
                "ip": row["ip"],
                "auto_login": bool(row["auto_login"]),
                "first_login_notice": bool(row["first_login"]),
                "expires_at": row["expires_at"],
                "invite_id": row["invite_id"],
                "created_at": row["created_at"],
            }

    def ack_notice(self, token: str | None, ip: str) -> bool:
        if not token:
            return False
        now = time.time()
        with self._lock, self._db() as con:
            row = con.execute("SELECT * FROM sessions WHERE id=?", (_hash_token(token),)).fetchone()
            if not row or row["expires_at"] < now or row["ip"] != normalize_ip(ip):
                return False
            con.execute("UPDATE sessions SET first_login=0 WHERE id=?", (_hash_token(token),))
            if row["role"] == "admin":
                self._set_meta(con, "first_login_pending", "0")
            con.commit()
            return True

    def logout(self, token: str | None) -> None:
        if not token:
            return
        with self._lock, self._db() as con:
            con.execute("DELETE FROM sessions WHERE id=?", (_hash_token(token),))
            con.commit()

    def cleanup(self) -> None:
        now = time.time()
        with self._lock, self._db() as con:
            con.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
            con.execute("DELETE FROM pair_codes WHERE expires_at < ?", (now - 3600,))
            con.commit()

    # ------------------------------------------------------------- invites
    def create_invite(self, label: str, days: int = 7) -> dict:
        label = (label or "").strip()
        if len(label) > 40:
            raise ValueError("备注不能超过 40 个字符")
        try:
            days = int(days)
        except (TypeError, ValueError):
            days = 7
        days = max(1, min(30, days))
        now = time.time()
        for _ in range(10):
            raw = "".join(secrets.choice(INVITE_ALPHABET) for _ in range(8))
            code = raw[:4] + "-" + raw[4:]
            norm = _clean_code(code)
            try:
                with self._lock, self._db() as con:
                    cur = con.execute(
                        "INSERT INTO invites(code,code_norm,label,created_at,expires_at) VALUES(?,?,?,?,?)",
                        (code, norm, label, now, now + days * 86400),
                    )
                    con.commit()
                    row = con.execute("SELECT * FROM invites WHERE id=?", (cur.lastrowid,)).fetchone()
                    return self._invite_dict(row, now)
            except sqlite3.IntegrityError:
                continue
        raise RuntimeError("生成邀请码失败，请重试")

    def _invite_dict(self, row: sqlite3.Row, now: float | None = None) -> dict:
        now = time.time() if now is None else now
        return {
            "id": row["id"],
            "code": row["code"],
            "label": row["label"],
            "created_at": row["created_at"],
            "expires_at": row["expires_at"],
            "revoked": bool(row["revoked"]),
            "expired": row["expires_at"] < now,
            "used_count": row["used_count"],
            "last_used_at": row["last_used_at"],
        }

    def list_invites(self) -> list[dict]:
        now = time.time()
        with self._db() as con:
            rows = con.execute("SELECT * FROM invites ORDER BY id DESC LIMIT 100").fetchall()
            return [self._invite_dict(row, now) for row in rows]

    def revoke_invite(self, invite_id: int) -> bool:
        with self._lock, self._db() as con:
            cur = con.execute("UPDATE invites SET revoked=1 WHERE id=?", (int(invite_id),))
            con.commit()
            return cur.rowcount > 0

    def admin_name(self) -> str:
        with self._db() as con:
            return self._meta(con, "admin_name")
