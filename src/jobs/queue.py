"""SQLite-backed generation queue with leases, retries and restart recovery."""
from __future__ import annotations

import json
import logging
import sqlite3
import time
from typing import Any

MAX_ATTEMPTS = 3
LEASE_SECONDS = 180
log = logging.getLogger("tez-slayd.generation-queue")
_sqlite_busy_events = 0


def record_sqlite_busy(error: sqlite3.OperationalError) -> None:
    """Count lock contention without retaining SQL, paths, or bound values."""
    global _sqlite_busy_events
    message = str(error).lower()
    if "locked" in message or "busy" in message:
        _sqlite_busy_events += 1


def queue_diagnostics(conn: sqlite3.Connection, now: float | None = None) -> dict[str, Any]:
    current = time.time() if now is None else now
    statuses = {
        str(row["status"]): int(row["total"])
        for row in conn.execute(
            "SELECT status, COUNT(*) AS total FROM generation_jobs GROUP BY status"
        ).fetchall()
    }
    leases = conn.execute(
        """SELECT
             SUM(CASE WHEN status='processing' AND locked_at IS NOT NULL AND locked_at>=? THEN 1 ELSE 0 END) AS active,
             SUM(CASE WHEN status='processing' AND locked_at IS NOT NULL AND locked_at<? THEN 1 ELSE 0 END) AS expired,
             COALESCE(SUM(CASE WHEN attempts>1 THEN attempts-1 ELSE 0 END), 0) AS retries
           FROM generation_jobs""",
        (current - LEASE_SECONDS, current - LEASE_SECONDS),
    ).fetchone()
    return {
        "statuses": statuses,
        "active_leases": int(leases["active"] or 0),
        "expired_leases": int(leases["expired"] or 0),
        "generation_retry_attempts": int(leases["retries"] or 0),
        "sqlite_busy_events": int(_sqlite_busy_events),
        "lease_seconds": LEASE_SECONDS,
    }


def _log_queue_event(event: str, **fields: Any) -> None:
    log.info(json.dumps({"event": event, **fields}, sort_keys=True, separators=(",", ":")))


def ensure_generation_jobs(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS generation_jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL UNIQUE,
            payload TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'queued'
                CHECK(status IN ('queued','processing','completed','failed')),
            attempts INTEGER NOT NULL DEFAULT 0,
            next_run_at REAL NOT NULL DEFAULT 0,
            locked_at REAL,
            last_error TEXT,
            refund_done INTEGER NOT NULL DEFAULT 0,
            progress INTEGER NOT NULL DEFAULT 0,
            progress_stage TEXT NOT NULL DEFAULT 'Navbatga olindi',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_generation_jobs_ready "
        "ON generation_jobs(status, next_run_at, id)"
    )
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(generation_jobs)")}
    if "refund_done" not in columns:
        conn.execute("ALTER TABLE generation_jobs ADD COLUMN refund_done INTEGER NOT NULL DEFAULT 0")
    if "progress" not in columns:
        conn.execute("ALTER TABLE generation_jobs ADD COLUMN progress INTEGER NOT NULL DEFAULT 0")
    if "progress_stage" not in columns:
        conn.execute("ALTER TABLE generation_jobs ADD COLUMN progress_stage TEXT NOT NULL DEFAULT 'Navbatga olindi'")


def enqueue_generation_job(conn: sqlite3.Connection, order_id: int,
                           payload: dict[str, Any]) -> None:
    ensure_generation_jobs(conn)
    conn.execute(
        """INSERT INTO generation_jobs(order_id,payload,status,next_run_at,progress,progress_stage)
           VALUES(?,?,'queued',?,5,'Navbatga olindi')""",
        (order_id, json.dumps(payload, ensure_ascii=False, separators=(",", ":")), time.time()),
    )



def update_progress(conn: sqlite3.Connection, job_id: int, progress: int,
                    stage: str, attempt: int | None = None) -> bool:
    """Persist one short progress update without changing job/retry state."""
    value = max(0, min(100, int(progress)))
    label = str(stage or "").strip()[:120] or "Jarayonda"
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    sql = """UPDATE generation_jobs
             SET progress=MAX(progress,?),progress_stage=?,updated_at=CURRENT_TIMESTAMP
             WHERE id=? AND status='processing'"""
    params: tuple = (value, label, job_id)
    if attempt is not None:
        sql += " AND attempts=?"
        params += (attempt,)
    return conn.execute(sql, params).rowcount == 1


def claim_next_job(conn: sqlite3.Connection, now: float | None = None) -> dict | None:
    current = time.time() if now is None else now
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    # Recover abandoned jobs after a worker/process crash. Attempts remain counted.
    conn.execute(
        """UPDATE generation_jobs
           SET status=CASE WHEN attempts>=? THEN 'failed' ELSE 'queued' END,
               locked_at=NULL,updated_at=CURRENT_TIMESTAMP
           WHERE status='processing' AND locked_at IS NOT NULL AND locked_at<?""",
        (MAX_ATTEMPTS, current - LEASE_SECONDS),
    )
    row = conn.execute(
        """SELECT id,order_id,payload,attempts FROM generation_jobs
           WHERE status='queued' AND next_run_at<=? ORDER BY id LIMIT 1""",
        (current,),
    ).fetchone()
    if row is None:
        return None
    cur = conn.execute(
        """UPDATE generation_jobs SET status='processing',attempts=attempts+1,
           progress=CASE WHEN progress<5 THEN 5 ELSE progress END,
           progress_stage=CASE WHEN progress_stage IS NULL OR progress_stage='' THEN 'Navbatga olindi' ELSE progress_stage END,
           locked_at=?,updated_at=CURRENT_TIMESTAMP WHERE id=? AND status='queued'""",
        (current, int(row["id"])),
    )
    if cur.rowcount != 1:
        return None
    attempt = int(row["attempts"]) + 1
    _log_queue_event("generation_job_claimed", attempt=attempt, lease_seconds=LEASE_SECONDS)
    return {
        "id": int(row["id"]),
        "order_id": int(row["order_id"]),
        "payload": json.loads(row["payload"]),
        "attempt": attempt,
    }


def renew_lease(conn: sqlite3.Connection, job_id: int, attempt: int,
                now: float | None = None) -> bool:
    """Extend a job lease only while the caller still owns this attempt."""
    current = time.time() if now is None else now
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    cur = conn.execute(
        """UPDATE generation_jobs SET locked_at=?,updated_at=CURRENT_TIMESTAMP
           WHERE id=? AND status='processing' AND attempts=?""",
        (current, job_id, attempt),
    )
    return cur.rowcount == 1


def complete_job(conn: sqlite3.Connection, job_id: int,
                 attempt: int | None = None) -> bool:
    """Complete only the currently-owned attempt; attempt fences stale workers."""
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    sql = """UPDATE generation_jobs SET status='completed',progress=100,progress_stage='Yakunlandi',
             locked_at=NULL,last_error=NULL,updated_at=CURRENT_TIMESTAMP WHERE id=? AND status='processing'"""
    params: tuple = (job_id,)
    if attempt is not None:
        sql += " AND attempts=?"
        params += (attempt,)
    cur = conn.execute(sql, params)
    return cur.rowcount == 1


def fail_job(conn: sqlite3.Connection, job_id: int, attempt: int,
             error_name: str, now: float | None = None) -> bool | None:
    """Return True for terminal failure, False for retry, None for a stale worker."""
    current = time.time() if now is None else now
    final = attempt >= MAX_ATTEMPTS
    next_run = current + min(300, 10 * (2 ** max(0, attempt - 1)))
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    job_row = conn.execute(
        "SELECT order_id FROM generation_jobs WHERE id=? AND status='processing' AND attempts=?",
        (job_id, attempt),
    ).fetchone()
    cur = conn.execute(
        """UPDATE generation_jobs SET status=?,next_run_at=?,locked_at=NULL,last_error=?,
           updated_at=CURRENT_TIMESTAMP
           WHERE id=? AND status='processing' AND attempts=?""",
        ("failed" if final else "queued", next_run, error_name[:500], job_id, attempt),
    )
    if cur.rowcount != 1:
        return None
    if final and job_row is not None:
        has_orders = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='miniapp_orders'"
        ).fetchone()
        if has_orders:
            conn.execute(
                """UPDATE miniapp_orders
                   SET status='failed',error_message=?,finished_at=CURRENT_TIMESTAMP,
                       updated_at=CURRENT_TIMESTAMP
                   WHERE id=? AND status!='sent'""",
                (error_name[:500], int(job_row["order_id"])),
            )
    _log_queue_event(
        "generation_job_failed" if final else "generation_job_retry_scheduled",
        attempt=int(attempt),
        retry_delay_seconds=0 if final else int(next_run - current),
        terminal=bool(final),
    )
    return final


def pending_failed_jobs(conn: sqlite3.Connection, limit: int = 20) -> list[dict]:
    rows = conn.execute(
        """SELECT id,order_id FROM generation_jobs
           WHERE status='failed' AND refund_done=0 ORDER BY id LIMIT ?""",
        (limit,),
    ).fetchall()
    return [{"id": int(row["id"]), "order_id": int(row["order_id"])} for row in rows]


def mark_refund_done(conn: sqlite3.Connection, job_id: int) -> None:
    conn.execute(
        "UPDATE generation_jobs SET refund_done=1,updated_at=CURRENT_TIMESTAMP WHERE id=? AND status='failed'",
        (job_id,),
    )
