from __future__ import annotations

import csv
import io
import json
import sqlite3
import threading
import time
from pathlib import Path

from .config import DATA_DIR, DB_PATH, EVIDENCE_DIR, ensure_dirs
from .util import iso_now

STATUS_LABELS = {
    "pending": "待确认",
    "confirmed": "已确认关注",
    "false_positive": "误报",
    "ignored": "已忽略",
}

_ACTION_MAP = {
    "confirm": "confirmed",
    "confirmed": "confirmed",
    "关注": "confirmed",
    "false_positive": "false_positive",
    "false": "false_positive",
    "误报": "false_positive",
    "ignore": "ignored",
    "ignored": "ignored",
    "忽略": "ignored",
}


class Store:
    def __init__(self, db_path: Path | None = None):
        ensure_dirs()
        self.db_path = Path(db_path) if db_path else DB_PATH
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(str(self.db_path), check_same_thread=False, timeout=10)
        self.conn.row_factory = sqlite3.Row
        with self.lock:
            self.conn.execute("PRAGMA journal_mode=WAL")
            self._create()

    def _create(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                started_at TEXT NOT NULL,
                ended_at TEXT,
                source_label TEXT,
                seats_json TEXT,
                config_json TEXT
            );
            CREATE TABLE IF NOT EXISTS events (
                id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                type TEXT NOT NULL,
                title TEXT,
                seat_ids TEXT NOT NULL,
                seat_labels TEXT NOT NULL,
                start_ts REAL NOT NULL,
                end_ts REAL NOT NULL,
                duration REAL NOT NULL,
                confidence REAL NOT NULL,
                reasons TEXT,
                status TEXT NOT NULL DEFAULT 'pending',
                note TEXT DEFAULT '',
                snapshot_path TEXT,
                created_at TEXT NOT NULL,
                reviewed_at TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_events_session ON events(session_id, start_ts);
            CREATE INDEX IF NOT EXISTS idx_events_status ON events(status);
            """
        )
        self.conn.commit()

    # ------------------------------------------------------------ sessions
    def create_session(self, source_label: str, seats: list[dict], config: dict) -> str:
        sid = "sess_" + time.strftime("%Y%m%d_%H%M%S") + "_" + str(int(time.time() * 1000) % 1000)
        with self.lock:
            self.conn.execute(
                "INSERT INTO sessions(id, started_at, source_label, seats_json, config_json) VALUES (?,?,?,?,?)",
                (sid, iso_now(), source_label, json.dumps(seats, ensure_ascii=False),
                 json.dumps(config, ensure_ascii=False)),
            )
            self.conn.commit()
        return sid

    def end_session(self, session_id: str) -> None:
        with self.lock:
            self.conn.execute("UPDATE sessions SET ended_at=? WHERE id=? AND ended_at IS NULL",
                              (iso_now(), session_id))
            self.conn.commit()

    # -------------------------------------------------------------- events
    def add_event(self, session_id: str, event: dict) -> dict:
        with self.lock:
            self.conn.execute(
                """INSERT INTO events(id, session_id, type, title, seat_ids, seat_labels, start_ts, end_ts,
                                      duration, confidence, reasons, status, note, snapshot_path, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (event["id"], session_id, event["type"], event.get("title", ""),
                 json.dumps(event.get("seat_ids", []), ensure_ascii=False),
                 json.dumps(event.get("seat_labels", []), ensure_ascii=False),
                 float(event["start_ts"]), float(event["end_ts"]), float(event.get("duration", 0.0)),
                 float(event.get("confidence", 0.0)),
                 json.dumps(event.get("reasons", []), ensure_ascii=False),
                 "pending", "", None, event.get("created_at") or iso_now()),
            )
            self.conn.commit()
        return self.get_event(event["id"]) or event

    def update_event_progress(self, event_id: str, end_ts: float, duration: float, confidence: float | None = None) -> None:
        with self.lock:
            if confidence is None:
                self.conn.execute("UPDATE events SET end_ts=?, duration=? WHERE id=? AND status='pending'",
                                  (float(end_ts), float(duration), event_id))
            else:
                self.conn.execute("UPDATE events SET end_ts=?, duration=?, confidence=? WHERE id=? AND status='pending'",
                                  (float(end_ts), float(duration), float(confidence), event_id))
            self.conn.commit()

    def review_event(self, event_id: str, action: str, note: str = "", snapshot_path: str | None = None) -> dict | None:
        status = _ACTION_MAP.get(str(action).strip().lower(), None)
        if status is None:
            raise ValueError("unknown action")
        with self.lock:
            current = self.get_event(event_id)
            if not current:
                return None
            note = str(note or "")[:300]
            snap = current.get("snapshot_path")
            if status == "confirmed":
                if snapshot_path:
                    snap = snapshot_path
            else:
                # Unconfirmed evidence is intentionally not kept for dismissed alerts.
                self._delete_snapshot(snap)
                self._delete_snapshot(snapshot_path)
                snap = None
            self.conn.execute(
                "UPDATE events SET status=?, note=?, snapshot_path=?, reviewed_at=? WHERE id=?",
                (status, note, snap, iso_now(), event_id),
            )
            self.conn.commit()
        return self.get_event(event_id)

    def _row_to_event(self, row: sqlite3.Row) -> dict:
        event = dict(row)
        for key, default in (("seat_ids", []), ("seat_labels", []), ("reasons", [])):
            try:
                event[key] = json.loads(event.get(key) or "[]")
            except (TypeError, ValueError):
                event[key] = default
        event["status_label"] = STATUS_LABELS.get(event["status"], event["status"])
        event["start_clock"] = time.strftime("%H:%M:%S", time.localtime(float(event["start_ts"])))
        event["end_clock"] = time.strftime("%H:%M:%S", time.localtime(float(event["end_ts"])))
        event["snapshot_url"] = f"/api/events/{event['id']}/snapshot" if event.get("snapshot_path") else None
        return event

    def get_event(self, event_id: str) -> dict | None:
        with self.lock:
            row = self.conn.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()
        return self._row_to_event(row) if row else None

    def list_events(self, session_id: str | None = None, limit: int = 200) -> list[dict]:
        limit = max(1, min(1000, int(limit)))
        with self.lock:
            if session_id:
                rows = self.conn.execute(
                    "SELECT * FROM events WHERE session_id=? ORDER BY start_ts DESC LIMIT ?",
                    (session_id, limit),
                ).fetchall()
            else:
                rows = self.conn.execute(
                    "SELECT * FROM events ORDER BY start_ts DESC LIMIT ?", (limit,)
                ).fetchall()
        return [self._row_to_event(r) for r in rows]

    def pending_count(self, session_id: str | None = None) -> int:
        with self.lock:
            if session_id:
                row = self.conn.execute("SELECT COUNT(*) c FROM events WHERE session_id=? AND status='pending'",
                                        (session_id,)).fetchone()
            else:
                row = self.conn.execute("SELECT COUNT(*) c FROM events WHERE status='pending'").fetchone()
        return int(row["c"]) if row else 0

    def latest_pending(self, session_id: str | None = None) -> dict | None:
        with self.lock:
            if session_id:
                row = self.conn.execute(
                    "SELECT * FROM events WHERE session_id=? AND status='pending' ORDER BY start_ts DESC LIMIT 1",
                    (session_id,),
                ).fetchone()
            else:
                row = self.conn.execute(
                    "SELECT * FROM events WHERE status='pending' ORDER BY start_ts DESC LIMIT 1"
                ).fetchone()
        return self._row_to_event(row) if row else None

    def session_stats(self, session_id: str | None) -> dict:
        counts = {"pending": 0, "confirmed": 0, "false_positive": 0, "ignored": 0, "total": 0}
        if not session_id:
            return counts
        with self.lock:
            rows = self.conn.execute(
                "SELECT status, COUNT(*) c FROM events WHERE session_id=? GROUP BY status", (session_id,)
            ).fetchall()
        for row in rows:
            counts[row["status"]] = int(row["c"])
            counts["total"] += int(row["c"])
        return counts

    def count_events(self, session_id: str | None = None) -> int:
        with self.lock:
            if session_id:
                row = self.conn.execute("SELECT COUNT(*) c FROM events WHERE session_id=?", (session_id,)).fetchone()
            else:
                row = self.conn.execute("SELECT COUNT(*) c FROM events").fetchone()
        return int(row["c"]) if row else 0

    # ------------------------------------------------------------- evidence
    def evidence_path_for(self, session_id: str, event_id: str) -> Path:
        folder = EVIDENCE_DIR / session_id
        folder.mkdir(parents=True, exist_ok=True)
        return folder / f"{event_id}.jpg"

    def relative_evidence_path(self, path: Path) -> str:
        try:
            return str(path.resolve().relative_to(DATA_DIR.resolve())).replace("\\", "/")
        except Exception:
            return str(path)

    def resolve_snapshot(self, event_id: str) -> Path | None:
        event = self.get_event(event_id)
        if not event or not event.get("snapshot_path"):
            return None
        path = (DATA_DIR / event["snapshot_path"]).resolve()
        try:
            path.relative_to(EVIDENCE_DIR.resolve())
        except ValueError:
            return None
        return path if path.exists() else None

    def _delete_snapshot(self, snapshot_path: str | None) -> None:
        if not snapshot_path:
            return
        path = (DATA_DIR / snapshot_path).resolve()
        try:
            path.relative_to(EVIDENCE_DIR.resolve())
        except ValueError:
            return
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass

    # --------------------------------------------------------------- export
    def csv_text(self, session_id: str | None = None) -> str:
        events = self.list_events(session_id=session_id, limit=1000)
        events.sort(key=lambda e: e["start_ts"])
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["会话", "事件ID", "类型", "座位", "开始时间", "结束时间", "持续秒", "置信度",
                         "触发原因", "状态", "学生姓名", "备注", "确认时间"])
        for e in events:
            writer.writerow([
                e.get("session_id", ""), e.get("id", ""), e.get("title", ""),
                " / ".join(e.get("seat_labels", [])),
                e.get("start_clock", ""), e.get("end_clock", ""),
                f"{float(e.get('duration', 0)):.1f}", f"{float(e.get('confidence', 0)):.2f}",
                "；".join(e.get("reasons", [])),
                e.get("status_label", ""), "", e.get("note", ""), e.get("reviewed_at", "") or "",
            ])
        # Excel-friendly UTF-8 BOM
        return "\ufeff" + buf.getvalue()

    # ------------------------------------------------------------ retention
    def cleanup(self, retention_days: int = 7) -> int:
        cutoff = time.time() - max(1, int(retention_days)) * 86400
        removed = 0
        with self.lock:
            rows = self.conn.execute("SELECT id, snapshot_path FROM events WHERE start_ts < ?", (cutoff,)).fetchall()
            for row in rows:
                self._delete_snapshot(row["snapshot_path"])
            if rows:
                self.conn.executemany("DELETE FROM events WHERE id=?", [(r["id"],) for r in rows])
                removed = len(rows)
            self.conn.commit()
        # Remove empty session evidence folders.
        try:
            for folder in EVIDENCE_DIR.iterdir():
                if folder.is_dir() and not any(folder.iterdir()):
                    folder.rmdir()
        except OSError:
            pass
        return removed

    def clear_all(self) -> None:
        with self.lock:
            self.conn.execute("DELETE FROM events")
            self.conn.execute("DELETE FROM sessions")
            self.conn.commit()
        try:
            if EVIDENCE_DIR.exists():
                for path in EVIDENCE_DIR.rglob("*"):
                    if path.is_file():
                        path.unlink(missing_ok=True)
                for path in sorted(EVIDENCE_DIR.rglob("*"), reverse=True):
                    if path.is_dir():
                        try:
                            path.rmdir()
                        except OSError:
                            pass
        except OSError:
            pass

    def close(self) -> None:
        with self.lock:
            try:
                self.conn.close()
            except Exception:
                pass
