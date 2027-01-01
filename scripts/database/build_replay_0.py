"""Build a dense 0DTE replay grid without changing observed market data."""
from migrate_dte_0 import DB
import duckdb


def store_chains(q):
    """Persist both sides in opening-premium order within the replay transaction."""
    q("""CREATE OR REPLACE TABLE bt_premiums_0 AS
         WITH entries AS (
             SELECT trading_date,timestamp,option_type,
                    struct_pack(open:=open,strike:=strike,high:=high,low:=low,
                                close:=close,volume:=volume,open_interest:=open_interest,
                                is_filled:=is_filled,source_ts:=source_ts) AS candle
             FROM bt_option_bars_0
         ), chains AS (
             SELECT trading_date,timestamp,
                    list(candle ORDER BY candle.open,candle.strike)
                        FILTER (option_type='CE') AS premium_call,
                    list(candle ORDER BY candle.open,candle.strike)
                        FILTER (option_type='PE') AS premium_put
             FROM entries GROUP BY trading_date,timestamp
         )
         SELECT trading_date,timestamp,coalesce(premium_call,[]) AS premium_call,
                coalesce(premium_put,[]) AS premium_put
         FROM bt_spot_0 LEFT JOIN chains USING(trading_date,timestamp)
         ORDER BY trading_date,timestamp""")
    # Struct comparison uses the first two fields (open, strike) for unique strikes.
    counts = q("""SELECT count(*),count(distinct timestamp),
                  sum(len(premium_call)+len(premium_put)),
                  countif(premium_call<>list_sort(premium_call,'ASC')
                       OR premium_put<>list_sort(premium_put,'ASC'))
                  FROM bt_premiums_0""").fetchone()
    minutes, bars = q("""SELECT (SELECT count(*) FROM bt_spot_0),
                                (SELECT count(*) FROM bt_option_bars_0)""").fetchone()
    if counts != (minutes, minutes, bars, 0):
        raise ValueError(f'Invalid premium lists: {counts}')
    print('Premium minutes, unique minutes, entries, unsorted:', counts)


def build():
    with duckdb.connect(str(DB)) as db:
        q = db.execute
        q("SET TimeZone='Asia/Kolkata'")
        q("SET threads=4")
        q("SET memory_limit='2GB'")
        q("SET enable_progress_bar=false")
        q("BEGIN")
        q("""CREATE TEMP TABLE observed AS
            SELECT * EXCLUDE(dte,expiry_date) FROM option_bars WHERE dte=0
            UNION ALL BY NAME SELECT * FROM dte0_unmatched""")
        def reject(sql):
            if q(sql).fetchone():
                raise ValueError(sql)
        reject("""SELECT 1 FROM observed GROUP BY trading_date,timestamp,strike,option_type
                  HAVING count(*)>1""")
        reject("""SELECT 1 FROM observed WHERE volume<0 OR open_interest<0 OR low<0
                  OR high<greatest(open,close,low) OR low>least(open,close)""")
        q("""CREATE TEMP TABLE clock_grid AS
            SELECT trading_date,unnest(generate_series(min(timestamp),max(timestamp),
                   INTERVAL 1 MINUTE)) AS timestamp FROM (
                SELECT trading_date,timestamp FROM nifty_spot_1m
                WHERE trading_date IN (SELECT trading_date FROM dte0_contracts)
                UNION ALL SELECT trading_date,timestamp FROM dte0_unmatched
            ) GROUP BY trading_date""")
        q("""CREATE OR REPLACE TABLE bt_spot_0 AS
            SELECT g.*,s.timestamp AS source_ts,g.timestamp<>s.timestamp AS is_filled,
                   s.open,s.high,s.low,s.close,s.volume
            FROM clock_grid g ASOF LEFT JOIN nifty_spot_1m s
            ON g.trading_date=s.trading_date AND g.timestamp>=s.timestamp""")
        reject("SELECT 1 FROM bt_spot_0 WHERE source_ts IS NULL OR open+high+low+close IS NULL OR volume IS NULL")
        q("""CREATE OR REPLACE TABLE bt_grid_0 AS
            WITH grid AS (
                SELECT trading_date,expiry_date,strike,option_type,timestamp
                FROM dte0_contracts JOIN clock_grid USING(trading_date)
            ), carried AS (
                SELECT g.*,last_value(CASE WHEN b.timestamp IS NOT NULL THEN
                       struct_pack(ts:=b.timestamp,o:=b.open,h:=b.high,l:=b.low,
                                   c:=b.close,v:=b.volume,oi:=b.open_interest)
                       END IGNORE NULLS) OVER (
                       PARTITION BY g.trading_date,g.expiry_date,g.strike,g.option_type
                       ORDER BY g.timestamp ROWS UNBOUNDED PRECEDING) AS bar
                FROM grid g LEFT JOIN observed b USING(trading_date,timestamp,strike,option_type)
            )
            SELECT *,CASE WHEN bar IS NULL THEN 'NO_PRIOR' WHEN bar.ts=timestamp
                     THEN 'OBSERVED' ELSE 'FORWARD_FILLED' END AS state
            FROM carried ORDER BY trading_date,option_type,strike,timestamp""")
        q("""CREATE OR REPLACE VIEW bt_option_bars_0 AS
            SELECT 0::UTINYINT AS dte,expiry_date,trading_date,timestamp,strike,option_type,
                   bar.o AS open,bar.h AS high,bar.l AS low,bar.c AS close,bar.v AS volume,
                   bar.oi AS open_interest,bar.ts AS source_ts,state='FORWARD_FILLED' AS is_filled
            FROM bt_grid_0 WHERE state<>'NO_PRIOR'""")
        reject("""SELECT 1 FROM bt_option_bars_0 WHERE source_ts>timestamp OR source_ts IS NULL
              OR source_ts::DATE<>trading_date OR open+high+low+close IS NULL
              OR volume IS NULL OR open_interest IS NULL""")
        reject("""SELECT 1 FROM bt_grid_0 GROUP BY trading_date,strike,option_type
              HAVING count(*)<>376 OR count(distinct timestamp)<>376""")
        reject("""SELECT 1 FROM bt_option_bars_0 a LEFT JOIN observed b
              ON a.source_ts=b.timestamp AND a.trading_date=b.trading_date AND a.strike=b.strike
              AND a.option_type=b.option_type WHERE a.is_filled AND
              (a.open,a.high,a.low,a.close,a.volume,a.open_interest) IS DISTINCT FROM
              (b.open,b.high,b.low,b.close,b.volume,b.open_interest)""")
        print(q("SELECT state,count(*) FROM bt_grid_0 GROUP BY state").fetchall())
        print(q("SELECT count(*),countif(is_filled) FROM bt_spot_0").fetchall())
        store_chains(q)
        q("COMMIT")


if __name__ == '__main__':
    build()
