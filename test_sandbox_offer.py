"""Local checks for the capped sandbox offer and its confirmation contract."""

import unittest

from sandbox_offer import SandboxTestFill, acknowledged_order_uuid, build_test_confirmation, build_test_offer


class SandboxOfferTests(unittest.TestCase):
    def setUp(self):
        self.strikes = [
            {"sport_event_id": 1, "strike_id": "one"},
            {"sport_event_id": 2, "strike_id": "two"},
        ]
        request = {"parlay_id": "demo", "quantity": 10, "market_strikes": self.strikes}
        self.offer = build_test_offer(request, {"one", "two"}, 0)
        self.event = {
            "parlay_id": "demo", "quantity": 3, "price": 0.75, "order_uuid": "order-demo",
            "market_strikes": self.strikes, "valid_until": 12_000_000_000,
        }

    def test_offer_serializes_capped_stake_and_optional_provider_signature(self):
        request = {
            "parlay_id": "demo", "quantity": 10, "market_strikes": self.strikes,
            "signature": "opaque-sandbox-value",
        }
        offer = build_test_offer(request, {"one", "two"}, 0)
        self.assertEqual(offer["signature"], "opaque-sandbox-value")
        self.assertEqual(offer["offers"][0]["max_risk"], 1)
        self.assertEqual(offer["offers"][0]["price"], 0.25)
        self.assertEqual(offer["offers"][0]["valid_until"], 15_000_000_000)
        self.assertEqual(offer["offers"][0]["estimated_price"], [
            {"strike_id": "one", "price": 0.5},
            {"strike_id": "two", "price": 0.5},
        ])

    def test_acknowledgment_requires_success_and_order_uuid(self):
        self.assertEqual(acknowledged_order_uuid({"success": True, "order_uuid": "test"}), "test")
        self.assertEqual(acknowledged_order_uuid({
            "success": True, "data": {"offers": [{"order_uuid": "test"}]},
        }), "test")
        for response in ({"success": True}, {"order_uuid": "test"}, {"success": False, "order_uuid": "test"}):
            with self.subTest(response=response), self.assertRaises(ValueError):
                acknowledged_order_uuid(response)

    def test_confirmation_preserves_maker_price_and_exact_legs(self):
        confirmation = build_test_confirmation(self.offer, self.event, 1)
        self.assertEqual(confirmation["confirmed_price"], 0.75)
        self.assertEqual(confirmation["order_uuid"], "order-demo")
        self.assertIsNone(confirmation["confirmed_quantity"])
        self.assertEqual(confirmation["price_probability"][0]["max_risk"], 1)
        self.assertEqual(confirmation["price_probability"][0]["strikes"], [
            {"strike_id": "one", "probability": 0.5},
            {"strike_id": "two", "probability": 0.5},
        ])

    def test_confirmation_rejects_wrong_request_price_size_or_expiry(self):
        for update in (
            {"parlay_id": "other"}, {"price": 0.25}, {"quantity": 3.01},
            {"quantity": "NaN"}, {"valid_until": 1}, {"order_uuid": ""},
            {"market_strikes": [{"strike_id": "one"}, {"strike_id": "other"}]},
        ):
            with self.subTest(update=update):
                self.assertIsNone(build_test_confirmation(self.offer, {**self.event, **update}, 1))


    def test_fill_ignores_other_orders_and_confirms_at_most_once(self):
        fill = SandboxTestFill()
        fill.track(self.offer, {"success": True, "offers": [{"order_uuid": "order-demo"}]})
        confirmations = []
        self.assertIsNone(fill.handle("price.confirm.new", {**self.event, "order_uuid": "other"},
                                      1, confirmations.append))
        self.assertEqual(confirmations, [])
        for _ in range(2):
            self.assertIsNone(fill.handle("price.confirm.new", self.event, 1, confirmations.append))
        self.assertEqual(len(confirmations), 1)
        self.assertEqual(fill.handle("order.finalized", {**self.event, "status": "finalized"},
                                     1, confirmations.append), 0)


if __name__ == "__main__":
    unittest.main()
