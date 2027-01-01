from datetime import date, timedelta
from decimal import Decimal
import unittest
from services.backend.performance import Assumptions, settle, drawdown, bootstrap, analyze
from services.backend.backtest import Session, simulate
from shared.strategy import Strategy


class Reports(unittest.TestCase):
    def test_fees(self):
        trade = dict(side="Sell",units=100,entry_price=100,exit_price=80,slippage=0)
        row = dict(trades=[trade])
        settle(row,Assumptions(brokerage=20))
        self.assertEqual(row["orders"],2)
        self.assertEqual(row["fees"],dict(brokerage=40,stt=15,stamp=.24,exchange=6.4,sebi=.02,ipft=0,gst=8.35))
        self.assertEqual(row["net"],1929.99)
        trade["side"]="Buy"
        settle(row,Assumptions())
        self.assertEqual(row["fees"]["stt"],12)
        self.assertEqual(row["fees"]["stamp"],.3)

    def test_recovery(self):
        rows=[dict(day=date(2024,1,1)+timedelta(days=i*7),net=v)
              for i,v in enumerate([10,-3,-4,2,5,-1])]
        risk,curve=drawdown(rows)
        self.assertEqual(risk['max_dd'],7)
        self.assertEqual(risk['recovery_days'],14)
        self.assertEqual(risk['underwater_days'],28)
        self.assertIsNone(drawdown(rows[:4])[0]['recovered'])
        self.assertEqual(curve[-1]['drawdown'],-1)

    def test_bootstrap(self):
        self.assertIsNone(bootstrap([3],100))
        self.assertEqual(bootstrap([-2,-2],100)['drawdown_p95'],4)
        self.assertEqual(bootstrap([1,3,-2],100),bootstrap([1,3,-2],100))

    def test_session(self):
        session=Session(date(2024,1,4))
        legs=[dict(id=o,option=o,side='sell',lots=1,strike=dict(method='strike_offset',steps=0))
              for o in ('CE','PE')]
        def replay(basket):
            cfg=Strategy(id='x',entry='09:35',exit='15:14',legs=legs,basket=basket)
            return simulate(session,cfg,1,Decimal('0.001'))
        row=replay({})
        report=analyze([row],Assumptions(brokerage=20,slippage_pct=.1))
        self.assertEqual(report["gross"],1257.75)
        self.assertEqual(report["orders"],4)
        self.assertEqual(report["fees"]["brokerage"],80)
        self.assertEqual(report["annual"][2024]["months"][1],row["net"])
        self.assertAlmostEqual(report['net'],report['gross']-report['charges']-report['slippage'])
        for basket,reason in [
                (dict(stop=dict(unit='inr',value=1)),'Basket stop'),
                (dict(target=dict(unit='inr',value=20)),'Basket target'),
                (dict(profit_lock=dict(trigger_inr=20,lock_inr=10),
                      trail=dict(every_inr=10,move_stop_inr=10)),'MTM trail')]:
            trades=replay(basket)['trades']
            self.assertEqual([t['reason'] for t in trades],[reason,reason])
            self.assertEqual(trades[0]['exit'],trades[1]['exit'])
