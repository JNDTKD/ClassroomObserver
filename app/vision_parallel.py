"""Process-grouped vision workers (one independent MediaPipe stack per group).

The Python pipeline is a single worker thread, while MediaPipe/TFLite tasks are
not safe to share between threads.  For large classes we therefore split the
calibrated seats into column/row ordered groups and give each group its own
spawned worker process.  The parent still performs the global one-to-one face
assignment and the event engine; each worker only runs Pose/FaceLandmarker on
its fixed seats.
"""
from __future__ import annotations

import multiprocessing as mp
import os
import time
import traceback
from pathlib import Path

import numpy as np

from .events import Observation


def auto_worker_count(seats: list[dict], configured: int = 0) -> int:
    if not seats:
        return 0
    try:
        requested = int(configured or 0)
    except (TypeError, ValueError):
        requested = 0
    if requested > 0:
        return max(1, min(requested, len(seats)))
    # One worker per logical CPU, capped to keep model memory reasonable.
    return max(1, min(int(os.cpu_count() or 4), 8, len(seats)))


def split_seats_for_workers(seats: list[dict], workers: int, axis: str = "auto") -> list[list[dict]]:
    """Split seats into balanced groups along row or column order.

    ``axis='col'`` orders by (column, row); ``axis='row'`` orders by
    (row, column); adjacent seats in that order stay together and each group
    gets roughly the same number of people ("N people per group").  ``auto``
    chooses the axis with more distinct levels.
    """
    if not seats:
        return []
    if axis not in ("row", "col"):
        nrows = len({s.get("row") for s in seats})
        ncols = len({s.get("col") for s in seats})
        axis = "col" if ncols >= nrows else "row"
    key = (lambda s: (s.get("col", 0), s.get("row", 0))) if axis == "col" else (lambda s: (s.get("row", 0), s.get("col", 0)))
    ordered = sorted(seats, key=key)
    n = max(1, min(int(workers or 1), len(ordered)))
    base, extra = divmod(len(ordered), n)
    groups: list[list[dict]] = []
    start = 0
    for i in range(n):
        size = base + (1 if i < extra else 0)
        groups.append(ordered[start:start + size])
        start += size
    return [g for g in groups if g]


def _recv(conn, timeout: float):
    if not conn.poll(timeout):
        raise TimeoutError("vision worker did not respond")
    return conn.recv()


def _worker_main(conn, models_dir: str, seats: list[dict], use_fallback: bool) -> None:
    """Child process entry.  Loads its own models and serves fixed seats."""
    try:
        from .vision import VisionEngine
        vision = VisionEngine(Path(models_dir))
        vision.use_yunet_fallback = bool(use_fallback)
        conn.send(("ready", len(seats)))
        while True:
            msg = conn.recv()
            if msg is None:
                break
            frame, targets, now, wanted = msg
            try:
                vision.set_frame_targets(frame, targets)
                wanted_set = set(wanted) if wanted else None
                out: list[Observation] = []
                for seat in seats:
                    if wanted_set is not None and seat.get("id") not in wanted_set:
                        continue
                    try:
                        out.append(vision.analyze_seat(frame, seat, now))
                    except Exception:
                        traceback.print_exc()
                conn.send(("obs", out))
            except Exception:
                conn.send(("error", traceback.format_exc()))
    except Exception:
        try:
            conn.send(("error", traceback.format_exc()))
        except Exception:
            pass
    finally:
        try:
            vision.close()
        except Exception:
            pass
        try:
            conn.close()
        except Exception:
            pass


class ParallelVisionPool:
    """Persistent one-worker-per-seat-group pool for the offline pass."""
    def __init__(self, seats: list[dict], models_dir, workers: int = 0,
                 axis: str = "auto", use_fallback: bool = False):
        self.seats = list(seats)
        self.groups = split_seats_for_workers(
            self.seats, auto_worker_count(self.seats, workers), axis)
        self._ctx = mp.get_context("spawn")
        self._entries: list[tuple] = []
        self._models_dir = str(models_dir)
        self._use_fallback = bool(use_fallback)

    def start(self) -> None:
        if self._entries:
            return
        for index, group in enumerate(self.groups):
            parent, child = self._ctx.Pipe(duplex=True)
            proc = self._ctx.Process(
                target=_worker_main,
                args=(child, self._models_dir, group, self._use_fallback),
                name=f"vision-group-{index}",
                daemon=True,
            )
            proc.start()
            child.close()
            self._entries.append((parent, proc, group))
        for parent, proc, group in self._entries:
            try:
                msg = _recv(parent, 120.0)
            except Exception:
                self.stop()
                raise RuntimeError("视觉分组进程启动超时")
            if isinstance(msg, tuple) and msg and msg[0] == "error":
                self.stop()
                raise RuntimeError(f"视觉分组进程启动失败: {msg[1]}")

    def analyze(self, frame, targets: dict[str, dict], now: float,
                seat_ids: list[str] | None = None) -> list[Observation]:
        if not self._entries:
            raise RuntimeError("视觉分组进程未启动")
        wanted = set(seat_ids) if seat_ids is not None else None
        active = []
        for parent, proc, group in self._entries:
            if wanted is not None and not any(s.get("id") in wanted for s in group):
                continue
            parent.send((frame, targets, now, list(wanted) if wanted is not None else None))
            active.append((parent, proc))
        observations: list[Observation] = []
        for parent, proc in active:
            msg = _recv(parent, 180.0)
            if isinstance(msg, tuple) and msg and msg[0] == "error":
                raise RuntimeError(f"视觉分组进程失败: {msg[1]}")
            if isinstance(msg, tuple) and len(msg) == 2 and msg[0] == "obs":
                observations.extend(msg[1])
            else:
                raise RuntimeError("视觉分组进程返回异常")
        return observations

    def stop(self) -> None:
        entries = self._entries
        self._entries = []
        for parent, proc, group in entries:
            try:
                parent.send(None)
            except Exception:
                pass
        for parent, proc, group in entries:
            try:
                proc.join(3.0)
            except Exception:
                pass
            if proc.is_alive():
                try:
                    proc.terminate()
                    proc.join(1.0)
                except Exception:
                    pass
            try:
                parent.close()
            except Exception:
                pass

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.stop()
