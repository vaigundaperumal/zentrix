"""Run with the project venv. No broker or network access required."""
from datetime import datetime
from uuid import uuid4
import duckdb
from audit_dte_0 import DATA, OPTIONS, STAGE, audit

DB = DATA / 'database/nifty_market.duckdb'
SPOT = DATA / 'processed/spot/nifty_spot_2024_2026.parquet'


def migrate():
    with duckdb.connect(str(DB)) as db:
        q = db.execute
        q("SET TimeZone='Asia/Kolkata'")
        q("SET threads=4")
        q("SET enable_progress_bar=false")
        q("SET memory_limit='2GB'")
        q("BEGIN")
        batch = str(uuid4())
        q("""INSERT INTO ingestion_batches(batch_id,index_name,dte,started_at,status)
            VALUES (?, 'NIFTY',0,localtimestamp,'RUNNING')""",[batch])
        q("""CREATE TEMP TABLE contracts AS SELECT trading_date,expiry_date,strike::INTEGER strike,
             option_type,status,candle_count,raw_file,error_message FROM read_csv_auto(?)
             WHERE dte=0""",[str(OPTIONS/'download_manifest.csv')])
        q("""CREATE TEMP TABLE bars AS SELECT ts::DATE trading_date,
             ts AT TIME ZONE 'Asia/Kolkata' AS timestamp, strike::INTEGER strike, side AS option_type,
             o AS open,h AS high,l AS low,c AS close,v AS volume,oi AS open_interest
             FROM read_csv(?,header=true,columns={'ts':'TIMESTAMP','strike':'INTEGER','side':'VARCHAR',
             'o':'DECIMAL(12,4)','h':'DECIMAL(12,4)','l':'DECIMAL(12,4)','c':'DECIMAL(12,4)',
             'v':'BIGINT','oi':'BIGINT'})""",[str(STAGE)])
        def check(sql):
            bad = q(sql).fetchmany(3)
            if bad:
                raise ValueError((sql,bad))
        q("""CREATE OR REPLACE TABLE dte0_invalid AS SELECT * FROM bars WHERE low<0 OR high<greatest(open,close,low)
            OR low>least(open,close) OR volume<0 OR open_interest<0
            OR open+high+low+close IS NULL OR volume IS NULL OR open_interest IS NULL""")
        check("""SELECT * FROM contracts FULL JOIN
             (SELECT trading_date,strike,option_type,count(*) n FROM bars GROUP BY ALL)
             USING(trading_date,strike,option_type)
             WHERE status IS NULL OR coalesce(n,0)<>candle_count""")
        q("""CREATE TEMP TABLE minutes AS SELECT trading_date,timestamp,open,high,low,close,volume
             FROM read_parquet(?) WHERE trading_date IN (SELECT trading_date FROM contracts)""",[str(SPOT)])
        check('SELECT timestamp FROM minutes GROUP BY timestamp HAVING count(*)>1')
        q("""CREATE TEMP TABLE repeated AS
            SELECT trading_date,timestamp,strike,option_type,count(*) copies,
            count(distinct (open,high,low,close,volume,open_interest)) variants
            FROM bars GROUP BY ALL HAVING count(*)>1""")
        q("""CREATE OR REPLACE TABLE dte0_duplicates AS
             SELECT * FROM bars JOIN repeated USING(trading_date,timestamp,strike,option_type)""")
        q("""CREATE OR REPLACE TABLE dte0_unmatched AS
             SELECT * FROM bars ANTI JOIN minutes USING(trading_date,timestamp)""")
        q("""CREATE TEMP TABLE clean AS SELECT b.* FROM bars b
             ANTI JOIN dte0_invalid USING(trading_date,timestamp,strike,option_type)
             SEMI JOIN minutes USING(trading_date,timestamp)
             ANTI JOIN repeated USING(trading_date,timestamp,strike,option_type)
             UNION ALL SELECT DISTINCT d.* EXCLUDE(copies,variants) FROM dte0_duplicates d
             ANTI JOIN dte0_invalid USING(trading_date,timestamp,strike,option_type)
             SEMI JOIN minutes USING(trading_date,timestamp) WHERE variants=1""")
        print(q("SELECT count(*),sum(copies-1),countif(variants>1) FROM repeated").fetchall())
        print('Unmatched',q('SELECT count(*) FROM dte0_unmatched').fetchall())
        check("""SELECT trading_date FROM contracts ANTI JOIN clean USING(trading_date)""")
        kind = q("SELECT table_type FROM information_schema.tables WHERE table_name='nifty_dte_0'").fetchone()
        if kind == ('BASE TABLE',):
            check('SELECT 1 FROM nifty_dte_0 LIMIT 1')
            q('DROP TABLE nifty_dte_0')
        elif kind:
            q('DROP VIEW nifty_dte_0')
        q("""CREATE TABLE IF NOT EXISTS option_bars AS SELECT 0::UTINYINT dte,
             trading_date AS expiry_date,* FROM bars LIMIT 0""")
        q("DELETE FROM option_bars WHERE dte=0")
        q("""INSERT INTO option_bars SELECT 0,trading_date,* FROM clean
             ORDER BY trading_date,option_type,strike,timestamp""")
        q("""CREATE OR REPLACE TABLE nifty_spot_1m AS SELECT trading_date,timestamp,open,high,low,close,volume
             FROM read_parquet(?) ORDER BY timestamp""",[str(SPOT)])
        q('CREATE OR REPLACE TABLE dte0_contracts AS SELECT * FROM contracts')
        q("""CREATE VIEW nifty_dte_0 AS WITH chains AS (
            SELECT trading_date,timestamp,
            map(list(strike) FILTER(option_type='CE'),list([open,high,low,close,volume,open_interest])
                FILTER(option_type='CE')) ce,
            map(list(strike) FILTER(option_type='PE'),list([open,high,low,close,volume,open_interest])
                FILTER(option_type='PE')) pe,
            list(strike ORDER BY open,strike) FILTER(option_type='CE') pc,
            list(strike ORDER BY open,strike) FILTER(option_type='PE') pp
            FROM option_bars WHERE dte=0 GROUP BY trading_date,timestamp)
            SELECT trading_date,timestamp,to_json(struct_pack(open:=s.open,high:=s.high,
            low:=s.low,close:=s.close,volume:=s.volume)) spot,
            coalesce(to_json(ce),'{}') options_ce,coalesce(to_json(pe),'{}') options_pe,
            coalesce(to_json(pc),'[]') premium_call,coalesce(to_json(pp),'[]') premium_put
            FROM nifty_spot_1m s LEFT JOIN chains USING(trading_date,timestamp)
            WHERE trading_date IN (SELECT trading_date FROM dte0_contracts)""")
        check("""SELECT trading_date,timestamp,strike,option_type FROM option_bars WHERE dte=0
            GROUP BY ALL HAVING count(*)>1""")
        check("""SELECT * FROM clean EXCEPT ALL SELECT * EXCLUDE(dte,expiry_date)
            FROM option_bars WHERE dte=0""")
        print(q("""SELECT count(*),count(distinct trading_date),sum(json_array_length(premium_call)),
              sum(json_array_length(premium_put)) FROM nifty_dte_0""").fetchall())
        q("""UPDATE ingestion_batches SET completed_at=clock_value, status='COMPLETED_WITH_GAPS',
            contracts_processed=(SELECT count(*) FROM contracts WHERE status='DOWNLOADED'),
            failed_files=(SELECT count(*) FROM contracts WHERE status='FAILED'),
            candles_inserted=(SELECT count(*) FROM clean) FROM (SELECT ?::TIMESTAMP clock_value)
            WHERE batch_id=?""",[datetime.now(),batch])
        q('COMMIT')
        print('Committed',batch)


if __name__ == '__main__':
    audit()
    migrate()
    STAGE.unlink()


