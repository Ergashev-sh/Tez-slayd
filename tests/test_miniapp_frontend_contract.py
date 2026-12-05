"""Regression checks for the Mini App browser-to-API contract."""

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
BRIDGE = ROOT / "New dizayn" / "src" / "static" / "js" / "miniapp-bridge.js"


class MiniAppFrontendContractTests(unittest.TestCase):
    def test_presentation_create_sends_required_idempotency_key(self) -> None:
        source = BRIDGE.read_text(encoding="utf-8")
        self.assertIn('idempotency_key: pendingOrderRequest.key', source)
        self.assertIn('key: makeIdempotencyKey()', source)

    def test_ambiguous_network_failure_reuses_same_order_key(self) -> None:
        source = BRIDGE.read_text(encoding="utf-8")
        self.assertIn('if (error.status && error.status >= 400 && error.status < 500)', source)
        self.assertIn('pendingOrderRequest = null;', source)

    def test_order_key_changes_when_payload_changes(self) -> None:
        source = BRIDGE.read_text(encoding="utf-8")
        self.assertIn('pendingOrderRequest.fingerprint !== requestFingerprint', source)


if __name__ == "__main__":
    unittest.main()
