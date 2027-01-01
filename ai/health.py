"""Read-only local service probes. Never print connection strings."""
from urllib.parse import urlsplit
from dotenv import dotenv_values
import os
import ollama
import psycopg
import redis
import duckdb
from ai.config import ROOT, HOST, MODEL_NAME
from services.backend.market_data.session import DB


def local_url(key):
    value = os.getenv(key) or dotenv_values(ROOT / ".env").get(key)
    if not value or urlsplit(value).hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("Expected a local service URL")
    return value


def postgres():
    with psycopg.connect(local_url("DATABASE_URL"), connect_timeout=4) as db:
        return db.execute("SELECT 1").fetchone() == (1,)


def cache():
    with redis.Redis.from_url(local_url("REDIS_URL"), socket_timeout=3,
                              socket_connect_timeout=3) as client:
        return client.ping()


def market():
    with duckdb.connect(str(DB), read_only=True) as db:
        return bool(db.execute("SELECT 1 FROM bt_option_bars_0 LIMIT 1").fetchone())


def model():
    return any(m.model == MODEL_NAME for m in ollama.Client(
        host=HOST, timeout=5, trust_env=False).list().models)


def check():
    ok = True
    for name, probe in [("DuckDB", market), ("PostgreSQL", postgres),
                        ("Redis", cache), (MODEL_NAME, model)]:
        try:
            status = "ready" if probe() else "missing"
        except Exception as exc:
            status = type(exc).__name__
        print(name, status)
        ok &= status == "ready"
    return ok


if __name__ == "__main__":
    raise SystemExit(0 if check() else 1)
