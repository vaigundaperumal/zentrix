"""Read-only, single-session NIFTY 0DTE access. All time keys are local IST."""
from bisect import bisect_left
from datetime import date, time
from decimal import Decimal
from pathlib import Path
from typing import NamedTuple

import duckdb

DB = Path(__file__).resolve().parents[3] / 'storage/database/nifty_market.duckdb'


class Bar(NamedTuple):
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
    oi: int | None
    source: time
    filled: bool


class Session:
    """Load once per day and reuse across independent intraday simulations."""

    # Fixed simulation assumption across all NIFTY expiry dates.
    lot_size = 65

    def quantity(self, lots: int = 1) -> int:
        """Unsigned leg quantity. Buy/sell direction is separate."""
        if type(lots) is not int or lots < 1:
            raise ValueError("Lots must be a positive integer")
        return lots * self.lot_size

    def __init__(self, day: date, db=DB):
        self.day = day
        self.bars = {}
        self.spot = {}
        self.chains = {}
        with duckdb.connect(str(db), read_only=True) as con:
            con.execute("SET TimeZone='Asia/Kolkata'")
            for ts, *values in con.execute("""
                SELECT timestamp,open,high,low,close,volume,NULL,source_ts,is_filled
                FROM bt_spot_0 WHERE trading_date=? ORDER BY timestamp
            """, [day]).fetchall():
                self.spot[ts.time()] = Bar(*values[:6], values[6].time(), values[7])
            if not self.spot:
                raise ValueError(f'No NIFTY 0DTE session for {day}')
            self.contracts = {(side, strike): status for side, strike, status in con.execute(
                'SELECT option_type,strike,status FROM dte0_contracts WHERE trading_date=?',
                [day]).fetchall()}
            for ts, calls, puts in con.execute("""
                SELECT timestamp,premium_call,premium_put FROM bt_premiums_0
                WHERE trading_date=? ORDER BY timestamp
            """, [day]).fetchall():
                minute = ts.time()
                for side, entries in [('CE', calls), ('PE', puts)]:
                    prices = []
                    for e in entries:
                        strike = e['strike']
                        bar = Bar(e['open'],e['high'],e['low'],e['close'],e['volume'],
                                  e['open_interest'],e['source_ts'].time(),e['is_filled'])
                        self.bars[minute,side,strike] = bar
                        if not bar.filled:
                            prices.append((bar.open, strike))
                    self.chains[minute,side] = tuple(prices)
        if set(self.chains) != {(t,s) for t in self.spot for s in ('CE','PE')}:
            raise ValueError('Spot and premium minutes differ')

    def opening_chain(self, minute, side):
        """Observed (open, strike) pairs only. Invalid side/time raises KeyError."""
        return self.chains[minute,side]

    def nearest(self, minute, side, target):
        target = Decimal(str(target))
        if not target.is_finite() or target < 0:
            raise ValueError('Invalid premium')
        chain = self.opening_chain(minute,side)
        i = bisect_left(chain, (target,))
        choices = list(chain[i:i+1])
        if i:
            choices.append(chain[bisect_left(chain,(chain[i-1][0],))])
        return min(choices,key=lambda p:(abs(p[0]-target),p[1]),default=None)

    def atm(self, minute):
        """50-point NIFTY grid. Halfway rounds up. Never substitute a nearby quote."""
        spot = self.spot[minute]
        if not spot.filled:
            return int((spot.open + 25) // 50) * 50

    def straddle_open(self, minute, strike):
        pair = [self.bars.get((minute,s,strike)) for s in ('CE','PE')]
        if all(b and not b.filled for b in pair):
            return sum(b.open for b in pair)

    def completed(self, minute, side, strike):
        """Only call after this minute closes. Missing or copied bars return None."""
        b = self.bars.get((minute,side,strike))
        return b if b and not b.filled else None

    def close_mark(self, minute, side, strike):
        """End-of-minute valuation and source time, including stale marks."""
        b = self.bars.get((minute,side,strike))
        return (b.close,b.source) if b else None

    def prior_range(self, start, decision, side, strike):
        """Strict [start, decision) range. Reject incomplete windows."""
        if start not in self.spot or decision not in self.spot or start >= decision:
            raise ValueError('Invalid range window')
        bars = [self.completed(t,side,strike) for t in self.spot if start <= t < decision]
        if all(bars):
            return max(b.high for b in bars), min(b.low for b in bars)


class OffsetReplay:
    """Narrow input for the minute-open simulator. No chain or closing data."""
    quantity = Session.quantity
    lot_size = Session.lot_size
    atm = Session.atm

    def __init__(self, day):
        self.day = day
        self.spot = {}
        self.bars = {}

    def completed(self, minute, side, strike):
        return self.bars.get((minute, side, strike))


class ReplayQuote(NamedTuple):
    open: Decimal
    filled: bool
    high: Decimal | None = None
    low: Decimal | None = None


def offset_sessions(selected, cfg, db=DB):
    """Resolve required strikes before transferring rows from DuckDB."""
    legs = cfg.legs + cfg.lazy
    dynamic = bool(cfg.lazy or any(l.on_stop or l.on_target for l in legs))
    entry, exit_at = time.fromisoformat(cfg.entry), time.fromisoformat(cfg.exit)
    offsets = {(l.option, l.strike.steps * (50 if l.option == 'CE' else -50)) for l in legs}
    ranges = any(l.breakout for l in legs)
    # Bound memory when many different strikes can be selected on re-entry.
    size = 12 if dynamic or len(offsets) > 4 else 160
    with duckdb.connect(str(db), read_only=True) as con:
        from threading import current_thread
        con.execute("SET threads=1" if current_thread().name.startswith("zentrix") else "SET threads=4")
        for start in range(0, len(selected), size):
            batch = selected[start:start+size]
            sessions = {day: OffsetReplay(day) for day in batch}
            wanted = set()
            for day, t, price, filled, high, low in con.execute("""
                SELECT trading_date, (timestamp AT TIME ZONE 'Asia/Kolkata')::TIME AS tm,
                       open, is_filled, high, low
                FROM bt_spot_0 WHERE trading_date IN (SELECT unnest(?::DATE[]))
                AND tm BETWEEN ? AND ? ORDER BY trading_date,tm
            """, [batch, entry, exit_at]).fetchall():
                s = sessions[day]
                s.spot[t] = ReplayQuote(price,filled,high,low)
                if not filled and (dynamic or t == entry):
                    atm = s.atm(t)
                    wanted.update((day, side, atm + delta) for side, delta in offsets)
            if wanted:
                dates, sides, strikes = map(list,zip(*wanted))
                extra = "bar.h, bar.l" if ranges else "NULL, NULL"
                rows = con.execute(f"""
                    WITH wanted AS (
                        SELECT unnest(?::DATE[]) trading_date, unnest(?::VARCHAR[]) option_type,
                               unnest(?::INTEGER[]) strike
                    )
                    SELECT trading_date,(timestamp AT TIME ZONE 'Asia/Kolkata')::TIME AS tm,
                           option_type,strike,bar.o,{extra}
                    FROM bt_grid_0 JOIN wanted USING(trading_date,option_type,strike)
                    WHERE state='OBSERVED' AND trading_date BETWEEN ? AND ? AND tm BETWEEN ? AND ?
                """, [dates,sides,strikes,min(batch),max(batch),entry,exit_at])
                while chunk := rows.fetchmany(8192):
                    for day,t,side,k,price,high,low in chunk:
                        sessions[day].bars[t,side,k] = ReplayQuote(price,False,high,low)
            yield from sessions.values()

