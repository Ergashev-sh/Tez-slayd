"""Transactional wallet and manual top-up repository.

All money movements are immutable ledger entries. Callers must use the same
SQLite connection/transaction for state transitions and ledger writes.
"""
from __future__ import annotations

import secrets
import sqlite3
from datetime import datetime, timedelta, timezone

MIN_TOPUP_UZS = 5_000
PAYMENT_TTL_HOURS = 24


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime | None = None) -> str:
    return (value or utc_now()).isoformat(timespec="seconds")


def ensure_wallet_schema(conn: sqlite3.Connection) -> None:
    """Idempotently add wallet columns and payment/ledger tables without data loss."""
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
    if not columns:
        raise RuntimeError("users table must be initialized before wallet migration")
    additions = {
        "balance_uzs": "INTEGER NOT NULL DEFAULT 0",
        "is_blocked": "INTEGER NOT NULL DEFAULT 0",
        "full_name": "TEXT NOT NULL DEFAULT ''",
        "first_seen_at": "TEXT",
        "presentations_count": "INTEGER NOT NULL DEFAULT 0",
    }
    for name, declaration in additions.items():
        if name not in columns:
            conn.execute(f"ALTER TABLE users ADD COLUMN {name} {declaration}")

    conn.execute("""
        CREATE TABLE IF NOT EXISTS wallet_ledger (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER NOT NULL,
            amount_uzs INTEGER NOT NULL CHECK(amount_uzs > 0),
            direction TEXT NOT NULL CHECK(direction IN ('credit','debit')),
            reason TEXT NOT NULL,
            reference_type TEXT NOT NULL,
            reference_id TEXT NOT NULL,
            idempotency_key TEXT NOT NULL UNIQUE,
            actor_telegram_id INTEGER,
            created_at TEXT NOT NULL,
            FOREIGN KEY(telegram_id) REFERENCES users(telegram_id)
        )
    """)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_wallet_ledger_user "
        "ON wallet_ledger(telegram_id, id DESC)"
    )
    conn.execute("""
        CREATE TABLE IF NOT EXISTS manual_payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            payment_id TEXT NOT NULL UNIQUE,
            telegram_id INTEGER NOT NULL,
            amount_uzs INTEGER NOT NULL CHECK(amount_uzs >= 5000),
            status TEXT NOT NULL DEFAULT 'awaiting_receipt'
                CHECK(status IN ('awaiting_receipt','pending_review','approved','rejected','expired')),
            receipt_file_id TEXT,
            rejection_reason TEXT,
            reviewed_by INTEGER,
            reviewed_at TEXT,
            expires_at TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY(telegram_id) REFERENCES users(telegram_id)
        )
    """)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_manual_payments_status "
        "ON manual_payments(status, id DESC)"
    )
    payment_columns = {row["name"] for row in conn.execute("PRAGMA table_info(manual_payments)")}
    if "receipt_file_unique_id" not in payment_columns:
        conn.execute("ALTER TABLE manual_payments ADD COLUMN receipt_file_unique_id TEXT")
    # Keep receipt identifiers globally unique when legacy data permits it.
    # Existing duplicate records are preserved; new writes are serialized below.
    duplicate_file_id = conn.execute(
        """SELECT 1 FROM manual_payments WHERE receipt_file_id IS NOT NULL
           GROUP BY receipt_file_id HAVING COUNT(*) > 1 LIMIT 1"""
    ).fetchone()
    if not duplicate_file_id:
        conn.execute(
            """CREATE UNIQUE INDEX IF NOT EXISTS uq_manual_payments_receipt_file_id
               ON manual_payments(receipt_file_id) WHERE receipt_file_id IS NOT NULL"""
        )
    duplicate_unique_id = conn.execute(
        """SELECT 1 FROM manual_payments WHERE receipt_file_unique_id IS NOT NULL
           GROUP BY receipt_file_unique_id HAVING COUNT(*) > 1 LIMIT 1"""
    ).fetchone()
    if not duplicate_unique_id:
        conn.execute(
            """CREATE UNIQUE INDEX IF NOT EXISTS uq_manual_payments_receipt_unique_id
               ON manual_payments(receipt_file_unique_id)
               WHERE receipt_file_unique_id IS NOT NULL"""
        )
    conn.execute("""
        CREATE TABLE IF NOT EXISTS audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            actor_telegram_id INTEGER NOT NULL,
            action TEXT NOT NULL,
            target_type TEXT NOT NULL,
            target_id TEXT NOT NULL,
            details TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS admins (
            telegram_id INTEGER PRIMARY KEY,
            role TEXT NOT NULL DEFAULT 'admin',
            added_by INTEGER,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)
    admin_columns = {row["name"] for row in conn.execute("PRAGMA table_info(admins)")}
    if "role" not in admin_columns:
        conn.execute("ALTER TABLE admins ADD COLUMN role TEXT NOT NULL DEFAULT 'admin'")
    if "added_by" not in admin_columns:
        conn.execute("ALTER TABLE admins ADD COLUMN added_by INTEGER")
    if "created_at" not in admin_columns:
        conn.execute("ALTER TABLE admins ADD COLUMN created_at TEXT")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS app_settings (
            setting_key TEXT PRIMARY KEY,
            setting_value TEXT NOT NULL,
            updated_by INTEGER,
            updated_at TEXT NOT NULL
        )
    """)
    now = _iso()
    conn.executemany(
        """INSERT OR IGNORE INTO app_settings
           (setting_key, setting_value, updated_at) VALUES (?, ?, ?)""",
        [("base_price_uzs", "0", now), ("extra_slide_uzs", "0", now)],
    )
    migrated = conn.execute(
        "SELECT 1 FROM app_settings WHERE setting_key='wallet_opening_balances_migrated'"
    ).fetchone()
    if not migrated:
        conn.execute(
            """INSERT OR IGNORE INTO wallet_ledger
               (telegram_id,amount_uzs,direction,reason,reference_type,reference_id,
                idempotency_key,created_at)
               SELECT telegram_id,balance_uzs,'credit','opening_balance','migration',
                      CAST(telegram_id AS TEXT),
                      'opening-balance:' || CAST(telegram_id AS TEXT),?
               FROM users WHERE COALESCE(balance_uzs,0)>0""",
            (now,),
        )
        conn.execute(
            """INSERT OR REPLACE INTO app_settings
               (setting_key,setting_value,updated_at)
               VALUES('wallet_opening_balances_migrated','1',?)""",
            (now,),
        )


def create_topup(conn: sqlite3.Connection, telegram_id: int, amount_uzs: int) -> dict:
    if isinstance(amount_uzs, bool) or not isinstance(amount_uzs, int):
        raise ValueError("Summa butun so‘mda kiritilishi kerak.")
    if amount_uzs < MIN_TOPUP_UZS:
        raise ValueError(f"Eng kam to‘ldirish summasi {MIN_TOPUP_UZS:,} so‘m.")
    if amount_uzs > 9_007_199_254_740_991:
        raise ValueError("Summa tizim qo‘llaydigan butun son chegarasidan katta.")
    now = utc_now()
    payment_id = secrets.token_urlsafe(12)
    cur = conn.execute(
        """INSERT INTO manual_payments
           (payment_id, telegram_id, amount_uzs, expires_at, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (payment_id, telegram_id, amount_uzs,
         _iso(now + timedelta(hours=PAYMENT_TTL_HOURS)), _iso(now), _iso(now)),
    )
    return {"id": int(cur.lastrowid), "payment_id": payment_id,
            "amount_uzs": amount_uzs, "expires_at": _iso(now + timedelta(hours=PAYMENT_TTL_HOURS))}


def attach_receipt(conn: sqlite3.Connection, payment_id: str, telegram_id: int,
                   file_id: str, file_unique_id: str | None = None) -> str:
    """Attach a receipt under a write lock so duplicate checks cannot race."""
    if not isinstance(file_id, str) or not file_id.strip():
        raise ValueError("Chek fayli identifikatori noto‘g‘ri.")
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    now = utc_now()
    row = conn.execute(
        "SELECT status, expires_at, receipt_file_id FROM manual_payments "
        "WHERE payment_id=? AND telegram_id=?",
        (payment_id, telegram_id),
    ).fetchone()
    if row is None:
        return "not_found"
    if row["status"] != "awaiting_receipt":
        return "already_submitted"
    duplicate = conn.execute(
        """SELECT 1 FROM manual_payments
           WHERE payment_id<>? AND (
             receipt_file_id=? OR
             (? IS NOT NULL AND receipt_file_unique_id=?)
           ) LIMIT 1""",
        (payment_id, file_id, file_unique_id, file_unique_id),
    ).fetchone()
    if duplicate:
        return "duplicate_receipt"
    if datetime.fromisoformat(row["expires_at"]) < now:
        conn.execute(
            "UPDATE manual_payments SET status='expired', updated_at=? "
            "WHERE payment_id=? AND status='awaiting_receipt'",
            (_iso(now), payment_id),
        )
        return "expired"
    try:
        cur = conn.execute(
            """UPDATE manual_payments SET receipt_file_id=?, receipt_file_unique_id=?,
               status='pending_review', updated_at=? WHERE payment_id=? AND telegram_id=?
               AND status='awaiting_receipt' AND receipt_file_id IS NULL""",
            (file_id, file_unique_id, _iso(now), payment_id, telegram_id),
        )
    except sqlite3.IntegrityError:
        return "duplicate_receipt"
    return "submitted" if cur.rowcount == 1 else "already_submitted"


def review_topup(conn: sqlite3.Connection, payment_id: str, admin_id: int,
                 approve: bool, rejection_reason: str = "") -> dict:
    if not approve and not rejection_reason.strip():
        raise ValueError("Rad etish sababi majburiy.")
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    now = _iso()
    row = conn.execute(
        """SELECT id, telegram_id, amount_uzs, status FROM manual_payments
           WHERE payment_id=?""", (payment_id,)
    ).fetchone()
    if row is None:
        return {"result": "not_found"}
    if row["status"] != "pending_review":
        return {"result": "already_reviewed", "status": row["status"]}
    status = "approved" if approve else "rejected"
    cur = conn.execute(
        """UPDATE manual_payments SET status=?, rejection_reason=?, reviewed_by=?,
           reviewed_at=?, updated_at=? WHERE payment_id=? AND status='pending_review'""",
        (status, rejection_reason.strip()[:500] or None, admin_id, now, now, payment_id),
    )
    if cur.rowcount != 1:
        return {"result": "already_reviewed"}
    if approve:
        amount = int(row["amount_uzs"])
        inserted = conn.execute(
            """INSERT OR IGNORE INTO wallet_ledger
               (telegram_id, amount_uzs, direction, reason, reference_type,
                reference_id, idempotency_key, actor_telegram_id, created_at)
               VALUES (?, ?, 'credit', 'manual_topup', 'payment', ?, ?, ?, ?)""",
            (int(row["telegram_id"]), amount, payment_id,
             f"topup:{payment_id}", admin_id, now),
        )
        if inserted.rowcount != 1:
            raise RuntimeError("Top-up ledger idempotency conflict")
        conn.execute(
            "UPDATE users SET balance_uzs=COALESCE(balance_uzs,0)+? WHERE telegram_id=?",
            (amount, int(row["telegram_id"])),
        )
    conn.execute(
        """INSERT INTO audit_logs
           (actor_telegram_id, action, target_type, target_id, details, created_at)
           VALUES (?, ?, 'payment', ?, ?, ?)""",
        (admin_id, status, payment_id, rejection_reason.strip()[:500], now),
    )
    return {"result": status, "telegram_id": int(row["telegram_id"]),
            "amount_uzs": int(row["amount_uzs"]),
            "rejection_reason": rejection_reason.strip()[:500]}


def post_wallet_entry(conn: sqlite3.Connection, telegram_id: int, amount_uzs: int,
                      direction: str, reason: str, reference_type: str,
                      reference_id: str, idempotency_key: str,
                      actor_telegram_id: int | None = None) -> int:
    """Post one credit/debit atomically; returns the resulting balance."""
    if isinstance(amount_uzs, bool) or not isinstance(amount_uzs, int):
        raise ValueError("Wallet amount must be a positive integer.")
    if not isinstance(idempotency_key, str) or not idempotency_key.strip():
        raise ValueError("Wallet idempotency key is required.")
    if direction not in {"credit", "debit"} or amount_uzs <= 0:
        raise ValueError("Wallet entry is invalid.")
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    existing = conn.execute(
        """SELECT telegram_id,amount_uzs,direction,reason,reference_type,
                  reference_id,actor_telegram_id
           FROM wallet_ledger WHERE idempotency_key=?""",
        (idempotency_key,),
    ).fetchone()
    if existing:
        existing_identity = (
            int(existing["telegram_id"]), int(existing["amount_uzs"]),
            existing["direction"], existing["reason"], existing["reference_type"],
            existing["reference_id"], existing["actor_telegram_id"],
        )
        requested_identity = (
            telegram_id, amount_uzs, direction, reason, reference_type,
            reference_id, actor_telegram_id,
        )
        if existing_identity != requested_identity:
            raise ValueError("Idempotency key was already used for another transaction.")
        row = conn.execute("SELECT balance_uzs FROM users WHERE telegram_id=?", (telegram_id,)).fetchone()
        return int(row["balance_uzs"] or 0) if row else 0

    row = conn.execute(
        "SELECT balance_uzs FROM users WHERE telegram_id=?", (telegram_id,)
    ).fetchone()
    if row is None:
        raise ValueError("Foydalanuvchi topilmadi.")
    balance = int(row["balance_uzs"] or 0)
    if direction == "debit" and balance < amount_uzs:
        raise ValueError("Balans yetarli emas.")
    delta = amount_uzs if direction == "credit" else -amount_uzs
    conn.execute(
        "UPDATE users SET balance_uzs=COALESCE(balance_uzs,0)+? WHERE telegram_id=?",
        (delta, telegram_id),
    )
    conn.execute(
        """INSERT INTO wallet_ledger
           (telegram_id, amount_uzs, direction, reason, reference_type,
            reference_id, idempotency_key, actor_telegram_id, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (telegram_id, amount_uzs, direction, reason, reference_type,
         reference_id, idempotency_key, actor_telegram_id, _iso()),
    )
    return balance + delta


def wallet_reconciliation_report(conn: sqlite3.Connection) -> list[dict]:
    """Return accounts whose cached balance differs from the immutable ledger."""
    rows = conn.execute(
        """SELECT u.telegram_id,
                  COALESCE(u.balance_uzs, 0) AS snapshot_balance,
                  COALESCE(SUM(
                      CASE WHEN l.direction='credit' THEN l.amount_uzs
                           WHEN l.direction='debit' THEN -l.amount_uzs
                           ELSE 0 END
                  ), 0) AS ledger_balance
           FROM users AS u
           LEFT JOIN wallet_ledger AS l ON l.telegram_id=u.telegram_id
           GROUP BY u.telegram_id, u.balance_uzs
           HAVING COALESCE(u.balance_uzs, 0) != COALESCE(SUM(
               CASE WHEN l.direction='credit' THEN l.amount_uzs
                    WHEN l.direction='debit' THEN -l.amount_uzs
                    ELSE 0 END
           ), 0)
           ORDER BY u.telegram_id"""
    ).fetchall()
    return [
        {
            "telegram_id": int(row["telegram_id"]),
            "snapshot_balance": int(row["snapshot_balance"]),
            "ledger_balance": int(row["ledger_balance"]),
            "difference": int(row["snapshot_balance"]) - int(row["ledger_balance"]),
        }
        for row in rows
    ]
