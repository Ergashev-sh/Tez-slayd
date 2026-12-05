"""Order state machine tests using isolated SQLite databases."""

import sqlite3
import unittest

import miniapp_routes


class OrderLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        miniapp_routes._ensure_orders_table(self.conn)
        self.conn.execute(
            """INSERT INTO miniapp_orders
               (telegram_id,topic,slide_count,template_id,template_name,amount_uzs,status)
               VALUES(123,'Test topic',10,'academic-blue','Academic',5000,'queued')"""
        )
        self.order_id = int(self.conn.execute(
            "SELECT id FROM miniapp_orders"
        ).fetchone()["id"])
        miniapp_routes._record_order_event(
            self.conn, self.order_id, None, "queued", actor_telegram_id=123,
            details="order_created_and_debited",
        )

    def tearDown(self):
        self.conn.close()

    def test_valid_retry_and_delivery_transitions_are_audited(self):
        self.assertEqual(
            miniapp_routes._transition_order(self.conn, self.order_id, "processing"),
            "updated",
        )
        self.assertEqual(
            miniapp_routes._transition_order(self.conn, self.order_id, "queued"),
            "updated",
        )
        self.assertEqual(
            miniapp_routes._transition_order(
                self.conn, self.order_id, "processing", details="retry_started"
            ),
            "updated",
        )
        self.assertEqual(
            miniapp_routes._transition_order(
                self.conn, self.order_id, "sent", file_name="result.pptx"
            ),
            "updated",
        )
        events = self.conn.execute(
            "SELECT from_status,to_status FROM miniapp_order_events WHERE order_id=? ORDER BY id",
            (self.order_id,),
        ).fetchall()
        self.assertEqual(
            [(row["from_status"], row["to_status"]) for row in events],
            [(None, "queued"), ("queued", "processing"),
             ("processing", "queued"), ("queued", "processing"),
             ("processing", "sent")],
        )

    def test_terminal_order_cannot_be_reopened_or_refunded(self):
        miniapp_routes._transition_order(self.conn, self.order_id, "processing")
        miniapp_routes._transition_order(self.conn, self.order_id, "sent")
        self.assertEqual(
            miniapp_routes._transition_order(self.conn, self.order_id, "processing"),
            "invalid_transition",
        )
        self.assertEqual(
            self.conn.execute(
                "SELECT status FROM miniapp_orders WHERE id=?", (self.order_id,)
            ).fetchone()["status"],
            "sent",
        )

    def test_same_state_transition_is_idempotent(self):
        self.assertEqual(
            miniapp_routes._transition_order(self.conn, self.order_id, "queued"),
            "unchanged",
        )
        self.assertEqual(
            self.conn.execute(
                "SELECT COUNT(*) FROM miniapp_order_events WHERE order_id=?",
                (self.order_id,),
            ).fetchone()[0],
            1,
        )

    def test_unknown_order_is_not_mutated(self):
        self.assertEqual(
            miniapp_routes._transition_order(self.conn, 9999, "processing"),
            "not_found",
        )


if __name__ == "__main__":
    unittest.main()
