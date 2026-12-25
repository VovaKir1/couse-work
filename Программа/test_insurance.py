import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from contracts import term_status
from money import parse_amount
from storage import LocalStore


class InsuranceTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = LocalStore(Path(folder.name) / "test.json")
        self.contract = dict(number=1, start="2024-01-01", end="2024-12-31",
                             amount="50000.00", terminated=None)
        self.store.data["contracts"]["rows"] = [self.contract]
        for kind in ("clinics", "services"):
            self.store.data[kind]["rows"] = [dict(number=1)]
        self.case = dict(date="2024-06-01", contract_id=1, clinic_id=1,
                         service_id=1, cost="3200.00", paid="2500.00")

    def test_balance(self):
        self.store.save("cases", self.case)
        self.assertEqual(self.store.balance(self.contract), Decimal("47500.00"))
        with self.assertRaises(ValueError):
            self.store.validate_case(dict(self.case, cost="50000", paid="47500.01"))

    def test_invalid_payments(self):
        for fields in (dict(paid="-1"), dict(paid="3201"), dict(date="2023-12-31")):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                self.store.validate_case(dict(self.case, **fields))

    def test_status(self):
        for day, expected in (("2023-12-31", "Ожидает начала"), ("2024-11-30", "Действует"),
                              ("2024-12-01", "Срок истекает"), ("2025-01-01", "Истёк")):
            self.assertEqual(term_status(self.contract, date.fromisoformat(day)), expected)

    def test_amount(self):
        self.assertEqual(parse_amount("1 200,50"), Decimal("1200.50"))
        with self.assertRaises(ValueError):
            parse_amount("10.001")
