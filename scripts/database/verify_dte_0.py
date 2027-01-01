"""Read-only integrity checks and example queries for the NIFTY market store."""
import duckdb
from migrate_dte_0 import DB

SUMMARY = """
SELECT option_type, count(*) candles, count(distinct trading_date) sessions,
       count(distinct (trading_date,strike)) contracts, min(timestamp), max(timestamp)
FROM option_bars WHERE dte=0 GROUP BY option_type ORDER BY option_type
"""
COVERAGE = """
WITH expected AS (
    SELECT trading_date, count(*) contracts FROM dte0_contracts GROUP BY trading_date
), actual AS (
    SELECT trading_date, count(*) candles FROM option_bars WHERE dte=0 GROUP BY trading_date
)
SELECT trading_date, count(*) AS minute_count, contracts, candles,
       count(*) * contracts - candles AS missing_contract_minutes
FROM nifty_spot_1m JOIN expected USING(trading_date) JOIN actual USING(trading_date)
GROUP BY trading_date,contracts,candles ORDER BY missing_contract_minutes DESC
"""
NEAREST = """
SELECT strike,open FROM option_bars
WHERE dte=0 AND trading_date=? AND timestamp=?::TIMESTAMPTZ AND option_type=?
ORDER BY abs(open-?),strike LIMIT 1
"""
CHAINS = """
WITH expected AS (
 SELECT trading_date,timestamp,
 list(strike ORDER BY open,strike) FILTER(option_type='CE') ce,
 list(strike ORDER BY open,strike) FILTER(option_type='PE') pe
 FROM option_bars WHERE dte=0 GROUP BY trading_date,timestamp
)
SELECT count(*),count(distinct timestamp),
 countif(premium_call::INTEGER[] IS DISTINCT FROM coalesce(ce,[])
      OR premium_put::INTEGER[] IS DISTINCT FROM coalesce(pe,[])
      OR len(json_keys(options_ce))<>coalesce(len(ce),0)
      OR len(json_keys(options_pe))<>coalesce(len(pe),0)
      OR NOT json_valid(spot))
FROM nifty_dte_0 LEFT JOIN expected USING(trading_date,timestamp)
"""


def verify():
    with duckdb.connect(str(DB),read_only=True) as db:
        q=db.execute
        q("SET TimeZone='Asia/Kolkata'")
        q("SET threads=4")
        q("SET enable_progress_bar=false")
        q("SET memory_limit='2GB'")
        print(q(SUMMARY).fetchall())
        coverage=q(COVERAGE).fetchall()
        print("Missing contract minutes",sum(r[-1] for r in coverage),coverage[:3])
        print("Nearest",q(NEAREST,['2024-01-04','2024-01-04 09:20:00+05:30','CE',100]).fetchall())
        print(q("""SELECT trading_date, count(*),countif(variants>1) FROM dte0_duplicates
                   GROUP BY trading_date ORDER BY trading_date""").fetchall())
        print(q("SELECT * FROM ingestion_batches ORDER BY started_at DESC LIMIT 1").fetchall())
        total,unique,bad=q(CHAINS).fetchone()
        print("Minutes, unique, invalid",total,unique,bad)
        if not total or total!=unique or bad:
            raise ValueError('Invalid minute chains')


if __name__=='__main__':
    verify()


