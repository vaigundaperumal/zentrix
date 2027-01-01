"""Build with python -m services.backend.market_data.fast after a market data refresh."""
import json
from decimal import Decimal
from functools import lru_cache
import os
from pathlib import Path
import tempfile

import duckdb
import numpy as np

from .session import DB, ReplayQuote, Session

ROOT = DB.parent.parent / 'replay_cache'
MISSING = -1


def revision(db):
    st = db.stat()
    return ROOT / f'v2-{st.st_size}-{st.st_mtime_ns}'


def build(db=DB):
    dest = revision(db)
    if (dest/'index.json').exists():
        return
    ROOT.mkdir(exist_ok=True,parents=True)
    tmp = Path(tempfile.mkdtemp(dir=ROOT))
    offsets = {}
    with duckdb.connect(str(db), read_only=True) as con, (tmp/'prices.bin').open('wb') as output:
        con.execute('SET threads=3')
        dates = [r[0] for r in con.execute('SELECT DISTINCT trading_date FROM bt_spot_0 ORDER BY 1').fetchall()]
        for i in range(0, len(dates), 12):
            batch = dates[i:i+12]
            a = con.execute("""
                SELECT trading_date AS day, (option_type='PE')::INTEGER AS side,
                       (epoch((timestamp AT TIME ZONE 'Asia/Kolkata')::TIME)//60)::INTEGER AS minute,
                       strike, (bar.o*10000)::BIGINT AS op, (bar.h*10000)::BIGINT AS hi,
                       (bar.l*10000)::BIGINT AS lo
                FROM bt_grid_0 WHERE state='OBSERVED' AND trading_date BETWEEN ? AND ?
            """, [batch[0],batch[-1]]).fetchnumpy()
            for day in batch:
                take = a['day'] == np.datetime64(day)
                strikes, col = np.unique(a['strike'][take],return_inverse=True)
                minute = a['minute'][take]
                if not len(minute):
                    raise ValueError(f'No observations for {day}')
                start = int(minute.min())
                # First row stores strike keys and the first minute. Subsequent
                # rows interleave calls and puts. Keep all four decimal places.
                data = np.full((1+2*(int(minute.max())-start+1),len(strikes),3),MISSING,np.int64)
                data[0,:,0] = strikes
                data[0,0,1] = start
                idx = 1+2*(minute-start)+a['side'][take]
                for j,name in enumerate(('op','hi','lo')):
                    values = a[name][take]
                    if np.ma.is_masked(values) or (values<0).any():
                        raise ValueError(f'Invalid observed bar on {day}')
                    data[idx,col,j] = values
                offsets[day.isoformat()] = (output.tell()//8, data.shape)
                output.write(data.tobytes())
    if revision(db)!=dest:
        raise RuntimeError('Market data changed while building')
    (tmp/'index.json').write_text(json.dumps(offsets))
    tmp.rename(dest)
    print(len(dates),'sessions indexed')


@lru_cache(maxsize=1)
def spots(db, rev):
    result = {}
    with duckdb.connect(str(db),read_only=True) as con:
        for day,t,o,filled,h,l in con.execute("""
            SELECT trading_date,(timestamp AT TIME ZONE 'Asia/Kolkata')::TIME AS tm,
                   open,is_filled,high,low FROM bt_spot_0 ORDER BY trading_date,tm
        """).fetchall():
            result.setdefault(day,{})[t] = ReplayQuote(o,filled,h,l)
    return result


@lru_cache(maxsize=8192)
def price(raw):
    return Decimal(raw).scaleb(-4)


@lru_cache(maxsize=1)
def mapped(folder):
    positions = json.loads((folder/'index.json').read_text())
    raw = np.asarray(np.memmap(folder/'prices.bin',dtype=np.int64,mode='r'))
    return {day:raw[start:start+int(np.prod(shape))].reshape(shape)
            for day,(start,shape) in positions.items()}


class FastSession:
    lot_size = Session.lot_size
    quantity = Session.quantity
    atm = Session.atm
    nearest = Session.nearest

    def __init__(self, day, spot, data, ranges):
        self.day,self.spot,self.ranges = day,spot,ranges
        self.data = data
        self.keys = {int(k):i for i,k in enumerate(self.data[0,:,0])}
        self.start = int(self.data[0,0,1])
        self.chains = {}

    def row(self,t,side):
        return 1+2*(t.hour*60+t.minute-self.start)+(side=='PE')

    def clock(self,start,end,live):
        """Time-only exits still require observed opens for every held minute."""
        if start not in self.spot or end not in self.spot or start>=end:
            yield from self.spot
            return
        yield start
        complete = all(not q.filled for t,q in self.spot.items() if start<t<=end)
        for position in live.values():
            side = position['leg'].option
            a,b = self.row(start,side),self.row(end,side)
            j = self.keys[position['k']]
            if b>=len(self.data) or np.any(self.data[a:b+1:2,j,0]==MISSING):
                complete = False
                break
        if complete:
            yield end
        else:
            # Replay normally to retain the first gap and its exact reason.
            yield from (t for t in self.spot if start<t<=end)

    def completed(self,t,side,strike):
        i,j = self.row(t,side),self.keys.get(strike)
        if j is None or not 0<i<len(self.data):
            return None
        raw = int(self.data[i,j,0])
        if raw==MISSING:
            return None
        if self.ranges:
            return ReplayQuote(price(raw),False,price(int(self.data[i,j,1])),price(int(self.data[i,j,2])))
        return ReplayQuote(price(raw),False)

    def opening_chain(self,t,side):
        if (t,side) not in self.chains:
            i = self.row(t,side)
            values = self.data[i,:,0].tolist() if 0<i<len(self.data) else []
            self.chains[t,side] = tuple(sorted((price(v),k) for v,k in zip(values,self.keys) if v!=MISSING))
        return self.chains[t,side]

    def straddle_open(self,t,strike):
        a,b = (self.completed(t,side,strike) for side in ('CE','PE'))
        if a and b:
            return a.open+b.open


def indexed(selected,cfg,db):
    folder = revision(db)
    if not (folder/'index.json').is_file():
        return None
    arrays = mapped(folder)
    if any(d.isoformat() not in arrays for d in selected):
        return None
    data = spots(db,folder)
    ranges = any(l.breakout for l in cfg.legs+cfg.lazy)
    return (FastSession(d,data[d],arrays[d.isoformat()],ranges) for d in selected)


if __name__=='__main__':
    build()
