"""Local Postgres is authoritative. Redis stores expendable session data."""
import hashlib
import json
import secrets
from contextlib import contextmanager
from functools import lru_cache
from uuid import uuid4

import psycopg
from psycopg.types.json import Jsonb
from redis import Redis
from ai.health import local_url


@lru_cache
def cache():
    return Redis.from_url(local_url("REDIS_URL"), socket_timeout=3, decode_responses=True)


@contextmanager
def db():
    with psycopg.connect(local_url("DATABASE_URL"), connect_timeout=4) as conn:
        yield conn


def install():
    with db() as c:
        c.execute("""
        CREATE TABLE IF NOT EXISTS z_keys(
            digest text primary key, owner_id uuid not null, scope text not null);
        CREATE TABLE IF NOT EXISTS z_records(
            owner_id uuid not null, kind text not null, id uuid not null,
            created timestamptz default now(), body jsonb not null,
            primary key(owner_id,kind,id));
        CREATE INDEX IF NOT EXISTS z_recent ON z_records(owner_id,kind,created DESC);
        CREATE TABLE IF NOT EXISTS z_audit(
            owner_id uuid, created timestamptz default now(), tool text,
            status text, elapsed_ms integer);
        """)


def digest(key):
    return hashlib.sha256(key.encode()).hexdigest()


def issue(owner=None, scope="write"):
    token = secrets.token_urlsafe(32)
    with db() as c:
        c.execute("INSERT INTO z_keys VALUES (%s,%s,%s)", (digest(token),owner or uuid4(),scope))
    return token


def auth(token):
    with db() as c:
        row = c.execute("SELECT owner_id::text,scope FROM z_keys WHERE digest=%s",
                        (digest(token),)).fetchone()
        if not row:
            c.execute("INSERT INTO z_audit(tool,status) VALUES ('auth','denied')")
    if not row:
        raise PermissionError("Invalid workspace key")
    return row


def audit(owner, tool, status, ms=0):
    with db() as c:
        c.execute("INSERT INTO z_audit(owner_id,tool,status,elapsed_ms) VALUES (%s,%s,%s,%s)",
                  (owner,tool[:80],status,ms))


def limit(owner, bucket, maximum):
    key = f"zentrix:{owner}:{bucket}"
    with cache().pipeline() as p:
        n, _ = p.incr(key).expire(key,60,nx=True).execute()
    if n > maximum:
        raise ValueError("Rate limit reached. Retry in one minute.")


def save(owner, kind, body, key=None):
    key = key or str(uuid4())
    with db() as c:
        c.execute("""INSERT INTO z_records(owner_id,kind,id,body) VALUES (%s,%s,%s,%s)
            ON CONFLICT(owner_id,kind,id) DO UPDATE SET body=excluded.body""",
            (owner,kind,key,Jsonb(body)))
    return key


def get(owner, kind, key):
    with db() as c:
        row = c.execute("SELECT body FROM z_records WHERE owner_id=%s AND kind=%s AND id=%s",
                        (owner,kind,key)).fetchone()
    if not row:
        raise ValueError("Record unavailable")
    return row[0]


def recent(owner, kind, count=40):
    with db() as c:
        rows = c.execute("""SELECT id::text,created,body FROM z_records
            WHERE owner_id=%s AND kind=%s ORDER BY created DESC LIMIT %s""",
            (owner,kind,count)).fetchall()
    return [dict(**body,record_id=k,created=t.isoformat()) for k,t,body in rows]


def stats(owner):
    with db() as c:
        rows = c.execute("""SELECT tool,status,count(*),round(avg(elapsed_ms))
            FROM z_audit WHERE owner_id=%s GROUP BY tool,status ORDER BY tool""",(owner,))
        return [dict(tool=t,status=s,calls=n,avg_ms=int(ms or 0)) for t,s,n,ms in rows]


if __name__ == "__main__":
    install()
    print("Workspace key (keep private)",issue())
