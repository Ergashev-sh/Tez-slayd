"""Click Shop API and prepaid wallet primitives.

All money values are stored as whole Uzbek soum. Wallet balance changes and
ledger inserts happen in the same SQLite transaction.
"""
from __future__ import annotations

import hashlib
import hmac
import sqlite3
import uuid
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import urlencode

from src.config import settings


CLICK_PAYMENT_URL = "https://my.click.uz/services/pay"
MIN_TOPUP_UZS = 5_000
MAX_TOPUP_UZS = 2_000_000


def _connect() -> sqlite3.Connection:
    path = settings.resolved_database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=20)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=20000")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_billing_schema() -> None:
    """Create billing tables additively; never rebuild existing application tables."""
    conn = _connect()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS wallets (
                telegram_id INTEGER PRIMARY KEY,
                balance_uzs INTEGER NOT NULL DEFAULT 0 CHECK(balance_uzs >= 0),
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS wallet_transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id INTEGER NOT NULL,
                amount_uzs INTEGER NOT NULL,
                balance_after_uzs INTEGER NOT NULL,
                transaction_type TEXT NOT NULL CHECK(transaction_type IN ('topup','debit','refund','admin_adjustment')),
                external_ref TEXT UNIQUE,
                description TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS click_payment_orders (
                id TEXT PRIMARY KEY,
                telegram_id INTEGER NOT NULL,
                amount_uzs INTEGER NOT NULL CHECK(amount_uzs > 0),
                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK(status IN ('pending','prepared','paid','cancelled','expired')),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                paid_at TEXT
            );

            CREATE TABLE IF NOT EXISTS click_transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                payment_order_id TEXT NOT NULL REFERENCES click_payment_orders(id),
                click_trans_id TEXT NOT NULL UNIQUE,
                click_paydoc_id TEXT,
                merchant_prepare_id INTEGER UNIQUE,
                amount_uzs INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'prepared'
                    CHECK(status IN ('prepared','completed','cancelled')),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                completed_at TEXT
            );

            CREATE INDEX IF NOT EXISTS idx_wallet_transactions_user
                ON wallet_transactions(telegram_id, id DESC);
            CREATE INDEX IF NOT EXISTS idx_click_orders_user
                ON click_payment_orders(telegram_id, created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_click_orders_status
                ON click_payment_orders(status, created_at);

            CREATE TABLE IF NOT EXISTS website_presentation_orders (
                id TEXT PRIMARY KEY,
                telegram_id INTEGER NOT NULL,
                topic TEXT NOT NULL,
                slide_count INTEGER NOT NULL,
                design_type TEXT NOT NULL CHECK(design_type IN ('simple','pptx')),
                theme_code TEXT,
                template_id INTEGER,
                template_name TEXT NOT NULL,
                price_uzs INTEGER NOT NULL CHECK(price_uzs > 0),
                status TEXT NOT NULL DEFAULT 'awaiting_confirmation'
                    CHECK(status IN ('awaiting_confirmation','processing','completed','failed','cancelled')),
                presentation_request_id INTEGER,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE INDEX IF NOT EXISTS idx_website_orders_user
                ON website_presentation_orders(telegram_id, created_at DESC);
            """
        )
    finally:
        conn.close()


def _click_credentials_ready() -> bool:
    return bool(
        settings.click_service_id
        and settings.click_merchant_id
        and settings.click_secret_key
        and settings.public_base_url.startswith("https://")
    )


def _parse_amount(value: Any) -> int | None:
    try:
        amount = Decimal(str(value))
        if not amount.is_finite() or amount != amount.to_integral_value():
            return None
        result = int(amount)
        return result if result > 0 else None
    except (InvalidOperation, TypeError, ValueError):
        return None


def _expected_signature(data: dict[str, Any], action: int) -> str:
    parts = [
        str(data.get("click_trans_id", "")),
        str(data.get("service_id", "")),
        settings.click_secret_key,
        str(data.get("merchant_trans_id", "")),
    ]
    if action == 1:
        parts.append(str(data.get("merchant_prepare_id", "")))
    parts.extend([
        str(data.get("amount", "")),
        str(action),
        str(data.get("sign_time", "")),
    ])
    return hashlib.md5("".join(parts).encode("utf-8")).hexdigest()


def verify_click_signature(data: dict[str, Any], action: int) -> bool:
    if not _click_credentials_ready():
        return False
    try:
        if int(data.get("service_id", "")) != int(settings.click_service_id):
            return False
        if int(data.get("action", -999)) != action:
            return False
    except (TypeError, ValueError):
        return False
    supplied = str(data.get("sign_string", "")).lower()
    expected = _expected_signature(data, action)
    return bool(supplied) and hmac.compare_digest(supplied, expected)


def create_topup_order(telegram_id: int, amount_uzs: int) -> tuple[str, str]:
    """Create a pending top-up and return (order_id, Click checkout URL)."""
    if not _click_credentials_ready():
        raise RuntimeError("Click hali sozlanmagan. Merchant ma'lumotlari kerak.")
    if not isinstance(telegram_id, int) or telegram_id <= 0:
        raise ValueError("Foydalanuvchi identifikatori noto'g'ri.")
    if amount_uzs < MIN_TOPUP_UZS or amount_uzs > MAX_TOPUP_UZS:
        raise ValueError(
            f"Hisobni {MIN_TOPUP_UZS:,}–{MAX_TOPUP_UZS:,} so'm oralig'ida to'ldirish mumkin."
        )

    order_id = uuid.uuid4().hex
    conn = _connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "INSERT INTO click_payment_orders(id, telegram_id, amount_uzs) VALUES(?,?,?)",
            (order_id, telegram_id, amount_uzs),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return_url = settings.public_base_url.rstrip("/") + "/billing/return?" + urlencode({"order": order_id})
    query = urlencode({
        "service_id": settings.click_service_id,
        "merchant_id": settings.click_merchant_id,
        "amount": f"{amount_uzs:.2f}",
        "transaction_param": order_id,
        "return_url": return_url,
    })
    return order_id, f"{CLICK_PAYMENT_URL}?{query}"


def _click_response(data: dict[str, Any], error: int, note: str, **extra: Any) -> dict[str, Any]:
    result: dict[str, Any] = {
        "click_trans_id": data.get("click_trans_id", 0),
        "merchant_trans_id": data.get("merchant_trans_id", ""),
        "error": error,
        "error_note": note,
    }
    result.update(extra)
    return result


def click_prepare(data: dict[str, Any]) -> dict[str, Any]:
    """Handle Click action=0. Repeated Prepare calls return the same prepare ID."""
    if not verify_click_signature(data, 0):
        return _click_response(data, -1, "SIGN CHECK FAILED")

    order_id = str(data.get("merchant_trans_id", ""))
    amount = _parse_amount(data.get("amount"))
    click_trans_id = str(data.get("click_trans_id", ""))
    if not order_id or not click_trans_id or amount is None:
        return _click_response(data, -8, "Error in request from click")

    conn = _connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute(
            "SELECT id, payment_order_id, amount_uzs, merchant_prepare_id, status "
            "FROM click_transactions WHERE click_trans_id=?",
            (click_trans_id,),
        ).fetchone()
        if existing:
            if existing["payment_order_id"] != order_id or int(existing["amount_uzs"]) != amount:
                return _click_response(data, -8, "Error in request from click")
            if existing["status"] == "cancelled":
                return _click_response(data, -9, "Transaction cancelled")
            return _click_response(
                data, 0, "Success",
                merchant_prepare_id=int(existing["merchant_prepare_id"]),
            )

        order = conn.execute(
            "SELECT id, amount_uzs, status FROM click_payment_orders WHERE id=?",
            (order_id,),
        ).fetchone()
        if not order:
            return _click_response(data, -5, "User does not exist")
        if int(order["amount_uzs"]) != amount:
            return _click_response(data, -2, "Incorrect parameter amount")
        if order["status"] == "paid":
            return _click_response(data, -4, "Already paid")
        if order["status"] in ("cancelled", "expired"):
            return _click_response(data, -9, "Transaction cancelled")

        cursor = conn.execute(
            """
            INSERT INTO click_transactions(
                payment_order_id, click_trans_id, click_paydoc_id, amount_uzs, status
            ) VALUES(?,?,?,?, 'prepared')
            """,
            (
                order_id,
                click_trans_id,
                str(data.get("click_paydoc_id", "")),
                amount,
            ),
        )
        prepare_id = int(cursor.lastrowid)
        conn.execute(
            "UPDATE click_transactions SET merchant_prepare_id=? WHERE id=?",
            (prepare_id, prepare_id),
        )
        conn.execute(
            "UPDATE click_payment_orders SET status='prepared' WHERE id=? AND status='pending'",
            (order_id,),
        )
        conn.commit()
        return _click_response(data, 0, "Success", merchant_prepare_id=prepare_id)
    except sqlite3.IntegrityError:
        conn.rollback()
        return _click_response(data, -8, "Error in request from click")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def click_complete(data: dict[str, Any]) -> dict[str, Any]:
    """Handle Click action=1 and credit the wallet exactly once."""
    if not verify_click_signature(data, 1):
        return _click_response(data, -1, "SIGN CHECK FAILED")

    order_id = str(data.get("merchant_trans_id", ""))
    amount = _parse_amount(data.get("amount"))
    click_trans_id = str(data.get("click_trans_id", ""))
    try:
        prepare_id = int(data.get("merchant_prepare_id", ""))
        click_error = int(data.get("error", "-999"))
    except (TypeError, ValueError):
        return _click_response(data, -8, "Error in request from click")
    if not order_id or not click_trans_id or amount is None:
        return _click_response(data, -8, "Error in request from click")

    conn = _connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        transaction = conn.execute(
            """
            SELECT t.*, o.telegram_id, o.status AS order_status
            FROM click_transactions t
            JOIN click_payment_orders o ON o.id=t.payment_order_id
            WHERE t.merchant_prepare_id=? AND t.click_trans_id=?
            """,
            (prepare_id, click_trans_id),
        ).fetchone()
        if not transaction or transaction["payment_order_id"] != order_id:
            return _click_response(data, -6, "Transaction does not exist")
        if int(transaction["amount_uzs"]) != amount:
            return _click_response(data, -2, "Incorrect parameter amount")
        if transaction["status"] == "completed" or transaction["order_status"] == "paid":
            return _click_response(data, -4, "Already paid", merchant_confirm_id=prepare_id)
        if transaction["status"] == "cancelled" or transaction["order_status"] in ("cancelled", "expired"):
            return _click_response(data, -9, "Transaction cancelled", merchant_confirm_id=prepare_id)
        if click_error != 0:
            conn.execute(
                "UPDATE click_transactions SET status='cancelled' WHERE id=? AND status='prepared'",
                (transaction["id"],),
            )
            conn.execute(
                "UPDATE click_payment_orders SET status='cancelled' WHERE id=? AND status!='paid'",
                (order_id,),
            )
            conn.commit()
            return _click_response(data, -9, "Transaction cancelled", merchant_confirm_id=prepare_id)

        user_id = int(transaction["telegram_id"])
        conn.execute(
            "INSERT OR IGNORE INTO wallets(telegram_id, balance_uzs) VALUES(?,0)",
            (user_id,),
        )
        wallet = conn.execute(
            "SELECT balance_uzs FROM wallets WHERE telegram_id=?",
            (user_id,),
        ).fetchone()
        new_balance = int(wallet["balance_uzs"]) + amount
        ledger = conn.execute(
            """
            INSERT OR IGNORE INTO wallet_transactions(
                telegram_id, amount_uzs, balance_after_uzs, transaction_type,
                external_ref, description
            ) VALUES(?,?,?,?,?,?)
            """,
            (
                user_id, amount, new_balance, "topup",
                f"click:{click_trans_id}", f"Click orqali hisob to'ldirish · {order_id}",
            ),
        )
        if ledger.rowcount == 1:
            conn.execute(
                "UPDATE wallets SET balance_uzs=?, updated_at=CURRENT_TIMESTAMP WHERE telegram_id=?",
                (new_balance, user_id),
            )
        else:
            # The unique external reference already exists; never credit twice.
            wallet = conn.execute(
                "SELECT balance_uzs FROM wallets WHERE telegram_id=?",
                (user_id,),
            ).fetchone()
            new_balance = int(wallet["balance_uzs"])

        conn.execute(
            "UPDATE click_transactions SET status='completed', completed_at=CURRENT_TIMESTAMP WHERE id=?",
            (transaction["id"],),
        )
        conn.execute(
            "UPDATE click_payment_orders SET status='paid', paid_at=CURRENT_TIMESTAMP WHERE id=?",
            (order_id,),
        )
        conn.commit()
        return _click_response(data, 0, "Success", merchant_confirm_id=prepare_id)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def create_presentation_order(
    telegram_id: int,
    topic: str,
    slide_count: int,
    design_type: str,
    theme_code: str | None = None,
    template_id: int | None = None,
) -> dict[str, Any]:
    """Debit a user's wallet and create a website order atomically."""
    topic = str(topic).strip()
    if len(topic) < 3 or len(topic) > 900:
        raise ValueError("Mavzu 3–900 belgi oralig'ida bo'lishi kerak.")
    if slide_count not in (10, 15, 20):
        raise ValueError("Slaydlar soni 10, 15 yoki 20 bo'lishi kerak.")

    prices = {
        "simple": {10: 5_000, 15: 6_500, 20: 8_000},
        "pptx": {10: 6_000, 15: 8_000, 20: 10_000},
    }
    if design_type not in prices:
        raise ValueError("Dizayn turi noto'g'ri.")

    conn = _connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        if design_type == "simple":
            if theme_code != "academic" or template_id is not None:
                raise ValueError("Tanlangan HTML/CSS dizayni mavjud emas.")
            template_name = "Maximalism"
        else:
            if template_id is None or template_id <= 0:
                raise ValueError("PowerPoint shablonini tanlang.")
            template = conn.execute(
                "SELECT name FROM presentation_templates WHERE id=? AND is_active=1",
                (template_id,),
            ).fetchone()
            if not template:
                raise ValueError("Tanlangan PowerPoint shabloni mavjud emas yoki faol emas.")
            template_name = str(template["name"])

        price = prices[design_type][slide_count]
        conn.execute(
            "INSERT OR IGNORE INTO wallets(telegram_id,balance_uzs) VALUES(?,0)",
            (telegram_id,),
        )
        wallet = conn.execute(
            "SELECT balance_uzs FROM wallets WHERE telegram_id=?",
            (telegram_id,),
        ).fetchone()
        balance = int(wallet["balance_uzs"])
        if balance < price:
            raise ValueError(f"Balansingiz yetarli emas. Kerak: {price:,} so'm; mavjud: {balance:,} so'm.")
        order_id = uuid.uuid4().hex
        new_balance = balance - price
        conn.execute(
            "UPDATE wallets SET balance_uzs=?, updated_at=CURRENT_TIMESTAMP WHERE telegram_id=?",
            (new_balance, telegram_id),
        )
        conn.execute(
            """
            INSERT INTO wallet_transactions(
                telegram_id, amount_uzs, balance_after_uzs, transaction_type,
                external_ref, description
            ) VALUES(?,?,?,?,?,?)
            """,
            (
                telegram_id, -price, new_balance, "debit",
                f"web-order:{order_id}", f"Taqdimot buyurtmasi · {order_id}",
            ),
        )
        conn.execute(
            """
            INSERT INTO website_presentation_orders(
                id, telegram_id, topic, slide_count, design_type, theme_code,
                template_id, template_name, price_uzs
            ) VALUES(?,?,?,?,?,?,?,?,?)
            """,
            (
                order_id, telegram_id, topic, slide_count, design_type,
                theme_code, template_id, template_name, price,
            ),
        )
        conn.commit()
        return {
            "id": order_id,
            "telegram_id": telegram_id,
            "topic": topic,
            "slide_count": slide_count,
            "design_type": design_type,
            "theme_code": theme_code,
            "template_id": template_id,
            "template_name": template_name,
            "price_uzs": price,
            "balance_uzs": new_balance,
        }
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def set_website_order_status(
    order_id: str,
    status: str,
    presentation_request_id: int | None = None,
) -> None:
    if status not in {"awaiting_confirmation", "processing", "completed", "failed", "cancelled"}:
        raise ValueError("Website order status is invalid.")
    conn = _connect()
    try:
        conn.execute(
            """
            UPDATE website_presentation_orders
            SET status=?, presentation_request_id=COALESCE(?,presentation_request_id),
                updated_at=CURRENT_TIMESTAMP
            WHERE id=?
            """,
            (status, presentation_request_id, order_id),
        )
        conn.commit()
    finally:
        conn.close()


def refund_website_order(order_id: str, reason: str) -> bool:
    """Refund a failed website order once; return whether a refund was posted."""
    conn = _connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        order = conn.execute(
            "SELECT telegram_id, price_uzs, status FROM website_presentation_orders WHERE id=?",
            (order_id,),
        ).fetchone()
        if not order or order["status"] == "completed":
            return False
        external_ref = f"web-order-refund:{order_id}"
        existing = conn.execute(
            "SELECT 1 FROM wallet_transactions WHERE external_ref=?",
            (external_ref,),
        ).fetchone()
        if existing:
            conn.execute(
                "UPDATE website_presentation_orders SET status='failed', updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (order_id,),
            )
            conn.commit()
            return False
        user_id = int(order["telegram_id"])
        conn.execute(
            "INSERT OR IGNORE INTO wallets(telegram_id,balance_uzs) VALUES(?,0)",
            (user_id,),
        )
        wallet = conn.execute(
            "SELECT balance_uzs FROM wallets WHERE telegram_id=?",
            (user_id,),
        ).fetchone()
        new_balance = int(wallet["balance_uzs"]) + int(order["price_uzs"])
        conn.execute(
            "UPDATE wallets SET balance_uzs=?, updated_at=CURRENT_TIMESTAMP WHERE telegram_id=?",
            (new_balance, user_id),
        )
        conn.execute(
            """
            INSERT INTO wallet_transactions(
                telegram_id, amount_uzs, balance_after_uzs, transaction_type,
                external_ref, description
            ) VALUES(?,?,?,?,?,?)
            """,
            (
                user_id, int(order["price_uzs"]), new_balance, "refund",
                external_ref, f"Buyurtma bekor qilindi · {reason[:200]}",
            ),
        )
        conn.execute(
            "UPDATE website_presentation_orders SET status='failed', updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (order_id,),
        )
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def reconcile_website_orders() -> dict[str, int]:
    """Recover prepaid orders interrupted by a process restart without losing funds."""
    conn = _connect()
    to_refund: list[str] = []
    counts = {"completed": 0, "refunded": 0, "reopened": 0}
    try:
        conn.execute("BEGIN IMMEDIATE")
        rows = conn.execute(
            "SELECT id, presentation_request_id FROM website_presentation_orders WHERE status='processing'"
        ).fetchall()
        for order in rows:
            request_id = order["presentation_request_id"]
            if request_id is None:
                conn.execute(
                    "UPDATE website_presentation_orders SET status='awaiting_confirmation', "
                    "updated_at=CURRENT_TIMESTAMP WHERE id=?",
                    (order["id"],),
                )
                counts["reopened"] += 1
                continue

            request_row = conn.execute(
                "SELECT status FROM presentation_requests WHERE id=?",
                (request_id,),
            ).fetchone()
            if request_row and request_row["status"] == "completed":
                conn.execute(
                    "UPDATE website_presentation_orders SET status='completed', "
                    "updated_at=CURRENT_TIMESTAMP WHERE id=?",
                    (order["id"],),
                )
                counts["completed"] += 1
            else:
                if request_row and request_row["status"] in ("pending", "processing"):
                    conn.execute(
                        "UPDATE presentation_requests SET status='failed', "
                        "finished_at=CURRENT_TIMESTAMP, error_message=? WHERE id=?",
                        (
                            "Server qayta ishga tushgani sababli veb-buyurtma jarayoni uzildi.",
                            request_id,
                        ),
                    )
                conn.execute(
                    "UPDATE website_presentation_orders SET status='failed', "
                    "updated_at=CURRENT_TIMESTAMP WHERE id=?",
                    (order["id"],),
                )
                to_refund.append(str(order["id"]))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    for order_id in to_refund:
        if refund_website_order(order_id, "Server qayta ishga tushganda buyurtma uzildi"):
            counts["refunded"] += 1
    return counts


def get_website_orders(telegram_id: int) -> list[dict[str, Any]]:
    conn = _connect()
    try:
        rows = conn.execute(
            """
            SELECT id, topic, slide_count, template_name, price_uzs, status,
                   presentation_request_id, created_at
            FROM website_presentation_orders
            WHERE telegram_id=? ORDER BY created_at DESC LIMIT 30
            """,
            (telegram_id,),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def get_wallet_summary(telegram_id: int) -> dict[str, Any]:
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT balance_uzs FROM wallets WHERE telegram_id=?",
            (telegram_id,),
        ).fetchone()
        balance = int(row["balance_uzs"]) if row else 0
        history = conn.execute(
            """
            SELECT amount_uzs, transaction_type, description, created_at
            FROM wallet_transactions WHERE telegram_id=?
            ORDER BY id DESC LIMIT 20
            """,
            (telegram_id,),
        ).fetchall()
        return {
            "balance_uzs": balance,
            "transactions": [dict(item) for item in history],
        }
    finally:
        conn.close()
