import unittest
from datetime import date,datetime,timedelta
from services.backend import backtest as bt
from services.backend.paper_algo import Deployment,IST
from fastapi import HTTPException

class Paper(unittest.TestCase):
    def setUp(self):
        leg=dict(id='L1',option='CE',side='sell',lots=1,strike=dict(method='strike_offset',steps=0),
                 stop=dict(unit='premium_pct',value=25))
        self.day=date(2026,12,29)
        self.cfg=dict(id='S1',entry='09:20',exit='09:23',legs=[leg,dict(leg,id='L2',option='PE')])
        self.saved=dict(name='Paper',record_id='test',request=dict(start='2024-01-04',end='2024-01-04',
            settings=dict(slippage_pct=0),portfolio=dict(version='1.0',underlying='NIFTY',dte=0,
            strategies=[self.cfg],items=[dict(strategy_id='S1')])))
        self.job=Deployment('test',self.saved,self.day)

    def tick(self,minute,call,put=100,sec=0):
        t=datetime(2026,12,29,9,minute,sec,tzinfo=IST)
        snap=dict(expiry=str(self.day),received=t.isoformat(),spot=25004,
                  rows=[dict(strike=25000,call=dict(price=call),put=dict(price=put))])
        self.job.tick(snap,t)
        return self.job.state

    def test_same_rules_and_marks(self):
        self.assertEqual(len(self.tick(20,100)['positions']),2)
        self.assertEqual(self.tick(20,130,sec=1)['mtm'],-1950)
        self.assertEqual(len(self.tick(20,130,sec=2)['trades']),0)
        self.assertEqual(self.tick(21,130)['trades'][0]['reason'],'Stop')
        self.assertEqual(self.tick(22,135,80)['mtm'],-650)
        result=self.tick(23,150,75)
        self.assertEqual(result['status'],'Completed')
        self.assertEqual(result['realized'],-325)
        expected=bt.simulate(self.job.day,self.job.pairs[0][0],1)
        self.assertEqual(expected['pnl'],result['realized'])
        self.assertEqual([x['exit_price'] for x in expected['trades']],[x['exit_price'] for x in result['trades']])

    def test_manual_exit(self):
        self.tick(20,100)
        self.tick(20,105,sec=4)
        t=datetime(2026,12,29,9,20,4,tzinfo=IST)
        with self.assertRaises(HTTPException):
            self.job.stop(t+timedelta(seconds=10))
        self.job.stop(t)
        self.assertEqual(self.job.state['mtm'],-325)
        self.assertEqual(self.job.state['positions'],[])

    def test_missing(self):
        self.assertEqual(self.tick(20,None)['status'],'Interrupted')

    def test_missed_entry(self):
        self.assertEqual(self.tick(21,100)['status'],'Interrupted')

    def test_portfolio_stop(self):
        self.saved['request']['portfolio']['stop_inr']=500
        self.job=Deployment('test',self.saved,self.day)
        self.tick(20,100)
        state=self.tick(21,110)
        self.assertEqual([t['reason'] for t in state['trades']],['Portfolio stop']*2)
        self.assertEqual(state['status'],'Completed')

    def test_size(self):
        self.job=Deployment('test',self.saved,self.day,multiplier=3)
        self.tick(20,100)
        self.assertEqual(self.tick(20,105,sec=4)['mtm'],-975)
        self.assertEqual(Deployment('test',self.saved,self.day).pairs[0][1].multiplier,1)
        with self.assertRaises(ValueError):
            Deployment('test',self.saved,self.day,multiplier=0)

    def test_slots(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from services.backend import paper_algo as pa
        from uuid import uuid4
        request=SimpleNamespace(state=SimpleNamespace(user=['test']))
        with patch.object(pa,'active',{}), patch.object(pa.store,'get',return_value=self.saved), patch.object(pa.Deployment,'save'), patch.object(pa,'current',return_value=datetime(2026,12,1,tzinfo=IST)), patch.object(pa.analytics,'quotes',return_value={'expiries':[self.day.isoformat()]}):
            for i in range(3):
                pa.deploy(request,uuid4(),self.day)
            with self.assertRaises(HTTPException) as e:
                pa.deploy(request,uuid4(),self.day)
            self.assertEqual(e.exception.status_code,409)
            request.state.user=['other']
            pa.deploy(request,uuid4(),self.day)

    def test_join(self):
        self.job.prepare(datetime(2026,12,29,9,21,29,tzinfo=IST))
        state=self.tick(21,115,sec=30)
        self.assertEqual(state['positions'][0]['entry'],'09:21')
        self.assertEqual(state['positions'][0]['entry_price'],115)
        self.assertEqual(state['curve'][0][0],'09:21')
        with self.assertRaises(HTTPException):
            self.job.prepare(datetime(2026,12,29,9,23,tzinfo=IST))

    def test_join_basket(self):
        from unittest.mock import patch
        from services.backend import paper_algo as pa
        with patch.object(pa.store,'get',side_effect=lambda a,b,k:dict(self.saved,name=k)):
            self.job=pa.make_job('test',dict(name='Group',members=['a','b'],record_id='group'),self.day)
        self.job.prepare(datetime(2026,12,29,9,20,tzinfo=IST))
        self.assertEqual(len(self.tick(20,100)['positions']),4)
        self.assertEqual(self.tick(20,105,sec=4)['mtm'],-650)
        self.job.stop(datetime(2026,12,29,9,20,5,tzinfo=IST))
        self.assertEqual(len(self.job.state['trades']),4)

    def test_trade_today_later_contract(self):
        from services.backend import paper_algo as pa
        day=date(2026,12,28)
        t=datetime(2026,12,28,9,21,5,tzinfo=IST)
        job=pa.make_job('test',self.saved,day,contract=str(self.day))
        job.prepare(t)
        job.tick(dict(expiry=str(self.day),received=t.isoformat(),spot=25004,
                 rows=[dict(strike=25000,call=dict(price=100),put=dict(price=100))]),t)
        self.assertEqual(len(job.state['positions']),2)
        self.assertEqual(job.state['session'],str(day))
        self.assertEqual(job.state['expiry'],str(self.day))
