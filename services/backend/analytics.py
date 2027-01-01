"""Read-only broker snapshots. No trading session or order endpoints."""
from datetime import datetime
from zoneinfo import ZoneInfo
from threading import Lock
from time import monotonic
from math import isfinite
from pathlib import Path
from fastapi import APIRouter, HTTPException, Request
from dotenv import dotenv_values

router = APIRouter()
markets = {'NSE':('NIFTY','BANKNIFTY','FINNIFTY','MIDCPNIFTY','NIFTYNXT50'),
           'BSE':('SENSEX','BANKEX'), 'MCX':('CRUDEOIL','GOLD','SILVER','NATURALGAS','COPPER','MCXBULLDEX','MCXENRGDEX','MCXMETLDEX')}
lock = Lock()
cache = {}
client = None


def number(x):
    try:
        n = float(x)
        return n if isfinite(n) else None
    except (ValueError,TypeError):
        return None


def normalize(data):
    spot = number(data.get('spot',{}).get('ltp'))
    if not spot or spot<0:
        raise ValueError('Reference unavailable')
    rows = {}
    for side in ('call','put'):
        for item in data[side]:
            k = number(item['inst']['strkPrc'])
            if not k: continue
            oi = item.get('oi') or {}
            cur,prev = number(oi.get('cur')),number(oi.get('prev'))
            delta = number(oi.get('chg')) if cur is not None else None
            if delta is None and cur is not None and prev is not None:
                delta = cur-prev
            rows.setdefault(k,{'strike':k})[side] = dict(price=number(item['quote'].get('ltp')),oi=cur,change=delta)
    if not rows: raise ValueError('No contracts')
    atm = min(rows,key=lambda k:(abs(k-spot),-k)) if min(rows)<=spot<=max(rows) else None
    meta = data.get('common_data') or {}
    lot = number(meta.get('mktLot'))
    multiplier = number(meta.get('multiplier',1))
    return dict(spot=spot,atm=atm,lotSize=lot,multiplier=multiplier,rows=[rows[k] for k in sorted(rows)])


def cached(key,seconds,load):
    now = monotonic()
    if key not in cache or now-cache[key][0]>=seconds:
        value = load()
        cache[key] = now,value
    return cache[key][1]


@router.get('/api/market')
def snapshot(request:Request, market:str='NSE', symbol:str='NIFTY', expiry:str=''):
    global client
    if request.client.host not in ('127.0.0.1','::1','testclient') or request.url.hostname not in ('127.0.0.1','localhost','::1','testserver') or request.headers.get('x-zentrix-market')!='read':
        raise HTTPException(403,'Local workspace only')
    return quotes(market,symbol,expiry)


def quotes(market='NSE',symbol='NIFTY',expiry=''):
    global client
    if symbol not in markets.get(market,()):
        raise HTTPException(422,'Unknown instrument')
    with lock:
        try:
            if client is None:
                from neo_api_client import NeoAPI
                key = dotenv_values(Path(__file__).resolve().parents[2]/'.env')['KOTAK_CONSUMER_KEY']
                client = NeoAPI(consumer_key=key,environment='prod')
            params = dict(exchange=market.lower()+'_fo',underlying=symbol,instrument_type='option')
            today = datetime.now(ZoneInfo('Asia/Kolkata')).date().isoformat()
            dates = cached((symbol,today),300,lambda:sorted(x for x in client.expiries(**params)['expiries'] if x>=today))
            if not dates: raise HTTPException(404,'Kotak returned no listed option expiries for this instrument.')
            expiry = expiry or dates[0]
            if expiry not in dates: raise HTTPException(422,'Select a listed expiry.')
            def fetch():
                result = normalize(client.option_chain(**params,expiry=expiry,count=150 if market=="MCX" else 30))
                return dict(**result,expiry=expiry,expiries=dates,received=datetime.now(ZoneInfo('Asia/Kolkata')).isoformat())
            return cached((market,symbol,expiry),0.95,fetch)
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(503,'No usable Kotak snapshot. Check instrument availability, connection and market-data access.') from None
