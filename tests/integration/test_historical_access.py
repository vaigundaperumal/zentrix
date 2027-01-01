from datetime import date,time
from decimal import Decimal
import unittest
from services.backend.market_data.session import Session


class HistoricalAccess(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = Session(date(2024,1,4))

    def test_fixed_quantity(self):
        for session in (self.s, Session(date(2025, 1, 2)), Session(date(2026, 12, 1))):
            self.assertEqual(session.quantity(), 65)
            self.assertEqual(session.quantity(3), 195)
        for invalid in (0, -1, 1.5, True):
            with self.assertRaises(ValueError):
                self.s.quantity(invalid)

    def test_open(self):
        t = time(9,20)
        self.assertEqual(self.s.atm(t),21600)
        self.assertEqual(self.s.straddle_open(t,21500),Decimal('114.65'))
        self.assertEqual(self.s.nearest(t,'CE',100),(Decimal('102.50'),21500))
        self.assertEqual(self.s.nearest(t,'CE',0.30)[1],22500)

    def test_stale(self):
        key = time(15,30),'CE',20600
        self.assertIsNone(self.s.completed(*key))
        self.assertEqual(self.s.close_mark(*key),(1060,time(15,29)))
        self.assertNotIn(20600,dict((k,p) for p,k in self.s.opening_chain(*key[:2])))

    def test_range(self):
        self.assertEqual(self.s.prior_range(time(9,20),time(9,21),'CE',21500),
                         (Decimal('107.55'),Decimal('102.50')))
        self.assertIsNone(self.s.prior_range(time(9,20),time(9,21),'PE',99999))

    def test_missing_day(self):
        with self.assertRaises(ValueError):
            Session(date(2026,12,8))

