"""Regression tests for sanitized ProphetX offer rejection diagnostics."""

import unittest

from sandbox_check import offer_error_detail


class OfferDiagnosticTests(unittest.TestCase):
    def render(self, message, **extra):
        return offer_error_detail({"error": "invalid_params", "message": message, **extra})

    def test_preserves_bounds_and_units_across_formats(self):
        cases = {
            "offer price is not a price between .005 and +.995 on the grid.":
                "price bounds: .005, +.995",
            "offer price must be between [-100000, +100000] for the contract.":
                "price bounds: -100000, +100000",
            "offer price must be between 5% and 95 percentage.":
                "price bounds: 5 %, 95 percentage",
            "offer price must be between 0 and 100.":
                "price bounds: 0, 100",
            "offer price must be between .01 - .99.":
                "price bounds: .01, .99",
        }
        for message, expected in cases.items():
            with self.subTest(message=message):
                self.assertIn(expected, self.render(message))

    def test_preserves_safe_suffix_without_repeating_unknown_tokens(self):
        result = self.render(
            "Offer price is not a price between 1 and 99999 on the exchange grid "
            "for account example-secret-identity.",
            detail={"api_key": "test-unused-diagnostic-credential"},
        )
        self.assertIn("on the exchange grid", result)
        self.assertNotIn("example-secret-identity", result)
        self.assertNotIn("test-unused-diagnostic-credential", result)

    def test_does_not_print_numbers_from_identifiers_or_unrelated_errors(self):
        for message in (
            "offer price must be between 12345678-1234-1234-1234-123456789012 and 1",
            "offer price must be between 1 and 1234567890123456",
            "the request id is between 1 and 2",
        ):
            with self.subTest(message=message):
                result = self.render(message)
                self.assertNotIn("price bounds:", result)
                self.assertNotIn("1234", result)
