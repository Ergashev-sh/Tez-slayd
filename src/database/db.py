"""SQLite persistence layer for users, balances, transactions and manual top-ups.

All money values are stored as integer UZS (so'm), never as floating point.
Balance mutations and their ledger entries are committed in one transaction.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterator


from src.config import settings


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def _connection() -> Iterator[sqlite3.Connection]:
    database_path = settings.resolved_database_path()
    database_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database_path, timeout=15)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=15000")
        with connection:
            yield connection
    finally:
        connection.close()


def init_db() -> None:
    """Create new tables and safely migrate existing users without deleting data."""
    with _connection() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                telegram_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT NOT NULL DEFAULT '',
                last_name TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_users_created_at ON users(created_at)"
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS wallets (
                telegram_id INTEGER PRIMARY KEY,
                balance_uzs INTEGER NOT NULL DEFAULT 0 CHECK (balance_uzs >= 0),
                updated_at TEXT NOT NULL,
                FOREIGN KEY (telegram_id) REFERENCES users(telegram_id) ON DELETE RESTRICT
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS balance_transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id INTEGER NOT NULL,
                amount_uzs INTEGER NOT NULL CHECK (amount_uzs <> 0),
                balance_after_uzs INTEGER NOT NULL CHECK (balance_after_uzs >= 0),
                operation TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                reference_id INTEGER,
                idempotency_key TEXT UNIQUE,
                created_at TEXT NOT NULL,
                FOREIGN KEY (telegram_id) REFERENCES users(telegram_id) ON DELETE RESTRICT
            )
            """
        )
        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_balance_transactions_user_created
            ON balance_transactions(telegram_id, created_at DESC)
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS topup_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id INTEGER NOT NULL,
                amount_uzs INTEGER NOT NULL CHECK (amount_uzs > 0),
                receipt_file_id TEXT NOT NULL UNIQUE,
                user_note TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'approved', 'rejected')),
                reviewed_by INTEGER,
                reviewed_at TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (telegram_id) REFERENCES users(telegram_id) ON DELETE RESTRICT
            )
            """
        )
        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_topup_requests_status_created
            ON topup_requests(status, created_at)
            """
        )
        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_topup_requests_user_created
            ON topup_requests(telegram_id, created_at DESC)
            """
        )

        # Existing users receive an empty wallet. Existing users/payments are untouched.
        now = _now()
        connection.execute(
            """
            INSERT OR IGNORE INTO wallets (telegram_id, balance_uzs, updated_at)
            SELECT telegram_id, 0, ? FROM users
            """,
            (now,),
        )


def upsert_user(
    telegram_id: int,
    username: str | None,
    first_name: str | None,
    last_name: str | None,
) -> None:
    now = _now()
    with _connection() as connection:
        connection.execute(
            """
            INSERT INTO users (
                telegram_id, username, first_name, last_name, created_at, last_seen_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(telegram_id) DO UPDATE SET
                username = excluded.username,
                first_name = excluded.first_name,
                last_name = excluded.last_name,
                last_seen_at = excluded.last_seen_at
            """,
            (telegram_id, username, first_name or "", last_name or "", now, now),
        )
        connection.execute(
            """
            INSERT OR IGNORE INTO wallets (telegram_id, balance_uzs, updated_at)
            VALUES (?, 0, ?)
            """,
            (telegram_id, now),
        )


def count_users() -> int:
    with _connection() as connection:
        row = connection.execute("SELECT COUNT(*) AS total FROM users").fetchone()
        return int(row["total"])


def get_balance(telegram_id: int) -> int:
    """Return a user's balance in UZS; users without a wallet have zero balance."""
    with _connection() as connection:
        row = connection.execute(
            "SELECT balance_uzs FROM wallets WHERE telegram_id = ?",
            (telegram_id,),
        ).fetchone()
        return int(row["balance_uzs"]) if row else 0


def create_topup_request(
    telegram_id: int,
    amount_uzs: int,
    receipt_file_id: str,
    user_note: str = "",
) -> int:
    """Create a manual top-up request. A Telegram receipt file can be used once."""
    if isinstance(amount_uzs, bool) or not isinstance(amount_uzs, int) or amount_uzs <= 0:
        raise ValueError("To'ldirish summasi musbat butun son bo'lishi kerak.")
    if not receipt_file_id or not receipt_file_id.strip():
        raise ValueError("To'lov cheki fayli topilmadi.")

    now = _now()
    with _connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO topup_requests (
                telegram_id, amount_uzs, receipt_file_id, user_note,
                status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, 'pending', ?, ?)
            """,
            (telegram_id, amount_uzs, receipt_file_id.strip(), user_note.strip(), now, now),
        )
        return int(cursor.lastrowid)


def get_topup_request(request_id: int) -> dict | None:
    with _connection() as connection:
        row = connection.execute(
            "SELECT * FROM topup_requests WHERE id = ?",
            (request_id,),
        ).fetchone()
        return dict(row) if row else None


def list_pending_topups(limit: int = 50) -> list[dict]:
    safe_limit = max(1, min(int(limit), 200))
    with _connection() as connection:
        rows = connection.execute(
            """
            SELECT r.*, u.username, u.first_name, u.last_name
            FROM topup_requests AS r
            JOIN users AS u ON u.telegram_id = r.telegram_id
            WHERE r.status = 'pending'
            ORDER BY r.created_at ASC, r.id ASC
            LIMIT ?
            """,
            (safe_limit,),
        ).fetchall()
        return [dict(row) for row in rows]


def review_topup_request(
    request_id: int,
    admin_telegram_id: int,
    approve: bool,
) -> dict:
    """Approve/reject once. Approval credits wallet and writes ledger atomically.

    The caller MUST verify that admin_telegram_id is an authorized administrator.
    Returns the updated request plus balance_after_uzs.
    """
    now = _now()
    with _connection() as connection:
        request = connection.execute(
            "SELECT * FROM topup_requests WHERE id = ?",
            (request_id,),
        ).fetchone()
        if request is None:
            raise ValueError("To'ldirish arizasi topilmadi.")
        if request["status"] != "pending":
            raise ValueError("Bu ariza avval ko'rib chiqilgan.")

        new_status = "approved" if approve else "rejected"
        updated = connection.execute(
            """
            UPDATE topup_requests
            SET status = ?, reviewed_by = ?, reviewed_at = ?, updated_at = ?
            WHERE id = ? AND status = 'pending'
            """,
            (new_status, admin_telegram_id, now, now, request_id),
        )
        if updated.rowcount != 1:
            raise ValueError("Ariza boshqa administrator tomonidan ko'rib chiqilgan.")

        balance_after = None
        if approve:
            amount = int(request["amount_uzs"])
            changed = connection.execute(
                """
                UPDATE wallets
                SET balance_uzs = balance_uzs + ?, updated_at = ?
                WHERE telegram_id = ?
                """,
                (amount, now, request["telegram_id"]),
            )
            if changed.rowcount != 1:
                raise ValueError("Foydalanuvchi hamyoni topilmadi.")
            wallet = connection.execute(
                "SELECT balance_uzs FROM wallets WHERE telegram_id = ?",
                (request["telegram_id"],),
            ).fetchone()
            balance_after = int(wallet["balance_uzs"])
            connection.execute(
                """
                INSERT INTO balance_transactions (
                    telegram_id, amount_uzs, balance_after_uzs, operation,
                    description, reference_id, idempotency_key, created_at
                ) VALUES (?, ?, ?, 'topup', ?, ?, ?, ?)
                """,
                (
                    request["telegram_id"],
                    amount,
                    balance_after,
                    f"Balans to'ldirish arizasi #{request_id}",
                    request_id,
                    f"topup:{request_id}",
                    now,
                ),
            )

        result = connection.execute(
            "SELECT * FROM topup_requests WHERE id = ?",
            (request_id,),
        ).fetchone()
        payload = dict(result)
        payload["balance_after_uzs"] = balance_after
        return payload


def admin_adjust_balance(
    telegram_id: int,
    amount_uzs: int,
    admin_telegram_id: int,
    reason: str,
    idempotency_key: str | None = None,
) -> int:
    """Add/subtract balance for an existing user and record the operation.

    Positive amount adds funds; negative amount deducts funds. The caller MUST
    authorize admin_telegram_id before calling this function.
    """
    if isinstance(amount_uzs, bool) or not isinstance(amount_uzs, int) or amount_uzs == 0:
        raise ValueError("Balans o'zgarishi nol bo'lmagan butun son bo'lishi kerak.")
    if not reason or not reason.strip():
        raise ValueError("Operatsiya sababi ko'rsatilishi kerak.")

    now = _now()
    with _connection() as connection:
        changed = connection.execute(
            """
            UPDATE wallets
            SET balance_uzs = balance_uzs + ?, updated_at = ?
            WHERE telegram_id = ? AND balance_uzs + ? >= 0
            """,
            (amount_uzs, now, telegram_id, amount_uzs),
        )
        if changed.rowcount != 1:
            exists = connection.execute(
                "SELECT 1 FROM wallets WHERE telegram_id = ?",
                (telegram_id,),
            ).fetchone()
            if exists is None:
                raise ValueError("Foydalanuvchi yoki uning hamyoni topilmadi.")
            raise ValueError("Balansda yetarli mablag' yo'q.")

        wallet = connection.execute(
            "SELECT balance_uzs FROM wallets WHERE telegram_id = ?",
            (telegram_id,),
        ).fetchone()
        updated_balance = int(wallet["balance_uzs"])
        connection.execute(
            """
            INSERT INTO balance_transactions (
                telegram_id, amount_uzs, balance_after_uzs, operation,
                description, idempotency_key, created_at
            ) VALUES (?, ?, ?, 'admin_adjustment', ?, ?, ?)
            """,
            (
                telegram_id,
                amount_uzs,
                updated_balance,
                f"Admin {admin_telegram_id}: {reason.strip()}",
                idempotency_key,
                now,
            ),
        )
        return updated_balance


def get_balance_transactions(telegram_id: int, limit: int = 20) -> list[dict]:
    safe_limit = max(1, min(int(limit), 100))
    with _connection() as connection:
        rows = connection.execute(
            """
            SELECT * FROM balance_transactions
            WHERE telegram_id = ?
            ORDER BY created_at DESC, id DESC
            LIMIT ?
            """,
            (telegram_id, safe_limit),
        ).fetchall()
        return [dict(row) for row in rows]
