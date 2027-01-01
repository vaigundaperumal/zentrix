"""Audit Breeze DTE 0 inputs and stage validated candles for DuckDB."""
import csv
import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'storage'
OPTIONS = DATA / 'processed/options'
STAGE = DATA / 'database/dte0_raw.csv'
KEY = ('trading_date','expiry_date','dte','strike','option_type','interval')


def records(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return {tuple(row[k] for k in KEY): row for row in unique(csv.DictReader(f))}


def unique(rows):
    seen = set()
    for row in rows:
        key = tuple(row[k] for k in KEY)
        if key in seen:
            raise ValueError(f'Duplicate contract {key}')
        seen.add(key)
        yield row


def audit():
    universe = records(OPTIONS / 'dte_0/contract_universe.csv')
    manifest = {k:r for k,r in records(OPTIONS / 'download_manifest.csv').items() if k[2]=='0'}
    if not universe or universe.keys()!=manifest.keys():
        raise ValueError('Contract universe mismatch')
    files = set((DATA / 'raw/breeze/options/dte_0').rglob('*.json'))
    with STAGE.open('w',newline='') as out:
        write = csv.writer(out).writerow
        write(['ts','strike','side','o','h','l','c','v','oi'])
        for index, ((day,expiry,_,strike,side,interval),row) in enumerate(manifest.items(), 1):
            if index % 1000 == 0:
                print(f"Auditing contract {index:,} of {len(manifest):,}", flush=True)
            if day!=expiry or side not in ('CE','PE') or interval!='1minute':
                raise ValueError(row)
            if row['status'] in ('EMPTY','FAILED'):
                continue
            path = ROOT / row['raw_file']
            if row['status']!='DOWNLOADED' or path not in files:
                raise ValueError(row)
            files.remove(path)
            raw = json.loads(path.read_bytes())
            bars = raw['Success']
            if raw['Status']!=200 or raw['Error'] or not bars or len(bars)!=int(row['candle_count']):
                raise ValueError(path)
            exp = date.fromisoformat(day).strftime('%d-%b-%Y').upper()
            right = 'Call' if side=='CE' else 'Put'

            for b in bars:
                ts = b['datetime']
                if (not ts.startswith(day+' ') or not ts.endswith(':00')
                    or b['expiry_date']!=exp or b['strike_price']!=int(strike)
                    or b['right']!=right or b['stock_code']!='NIFTY' or b['exchange_code']!='NFO'):
                    raise ValueError((path,b))
                write([ts,strike,side,b['open'],b['high'],b['low'],b['close'],b['volume'],b['open_interest']])
    if files:
        raise ValueError(f'Unlisted files: {len(files)}, e.g. {next(iter(files))}')
    print('Verified',len(manifest),'manifest entries')


if __name__=='__main__':
    audit()


