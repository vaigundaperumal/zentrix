import unittest
from contextlib import nullcontext
from unittest.mock import patch
from types import SimpleNamespace
from datetime import datetime,timedelta
from uuid import uuid4
from services.backend import manual_paper as mp


class Manual(unittest.TestCase):
    def test_browserless(self):
        with mp.store.db() as db:
            db.execute("CREATE TEMP TABLE z_records (LIKE public.z_records INCLUDING ALL)")
            t=datetime(2026,12,28,11,tzinfo=mp.IST)
            snap=dict(expiry="2026-12-29",lotSize=65,multiplier=1,received=t.isoformat(),
                      rows=[dict(strike=25000,call=dict(price=100))])
            a,b=[SimpleNamespace(state=SimpleNamespace(user=[str(uuid4())])) for _ in range(2)]
            fields=dict(market="NSE",symbol="NIFTY",expiry=snap["expiry"])
            def send(action,**kw):
                return mp.command(a,mp.Command(action=action,**fields,**kw))
            def read(user=a):
                return mp.read(user,"NSE","NIFTY",mp.date.fromisoformat(snap["expiry"]))["orders"]
            def tick(n,x):
                clock.return_value=t+timedelta(seconds=n)
                snap.update(received=clock.return_value.isoformat())
                snap["rows"][0]["call"]["price"]=x
                mp.poll()
            with patch.object(mp.store,"db",lambda:nullcontext(db)),patch.object(mp,"now",return_value=t) as clock,patch.object(mp.analytics,"quotes",return_value=snap):
                send("create",name="Test")
                leg=dict(strategy="Test",side="Buy",type="call",strike=25000,lots=1)
                legs=[dict(leg,id="limit",limit=95,trail=5),dict(leg,id="stop",sl=4),dict(leg,id="target",target=10),dict(leg,id="cancel",limit=98)]
                send("submit",legs=legs)
                send("submit",legs=legs)
                send("cancel",id="cancel")
                self.assertEqual(read(b),[])
                self.assertEqual(len(read()),4)
                tick(1,94)
                self.assertEqual(read()[0]["entry"],94)
                self.assertEqual(read()[1]["reason"],"Stop")
                tick(2,112)
                self.assertEqual(read()[2]["reason"],"Target")
                self.assertEqual(read()[0]["best"],112)
                tick(3,107)
                self.assertEqual(read()[0]["reason"],"Trailing stop")
                self.assertEqual(read()[3]["reason"],"Cancelled")
                old=[dict(leg,id="old",units=65,entry=105,opened=t.isoformat(),side="Sell",trail=3)]
                send("import",legacy=old)
                tick(4,100)
                send("import",legacy=old)
                tick(5,104)
                self.assertEqual(read()[-1]["reason"],"Trailing stop")
                self.assertEqual(len(read()),5)
