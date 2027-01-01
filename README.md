# Zentrix AI

A local Windows workspace for testing NIFTY expiry-day options strategies. Build a strategy, compare variations, inspect individual trades and review equity and drawdown. The repository includes the frontend build, Python backend, MCP tools and historical data.

## Run on another Windows PC

1. Install **64-bit Python 3.12** with the Python launcher and **Docker Desktop** with Linux containers. Start Docker Desktop. Allow several GB of free disk space.
2. Download this repository with **Code → Download ZIP** and extract it to a short path on a local NTFS drive, such as C:\Zentrix. Alternatively run `git clone https://github.com/vaigundaperumal/zentrix.git`.
3. Double-click **Setup Local.bat**. The first run downloads dependencies and container images, then processes 36 monthly archives. Leave the terminal open while the importer runs. This can take several minutes even when the last progress line hasn't changed.
4. Open [Zentrix](http://127.0.0.1:8768/) if the browser does not open automatically. Create your own local account. Open Manual Builder and select a historical expiry to run a backtest.
5. Run **Setup Local.bat** again for future sessions. It reuses the local database. Stop the web server with Ctrl+C. Run `docker compose stop` to stop the local containers.

## What gets installed

- The dataset in `data/` includes NIFTY spot candles, original Breeze option candle JSON in monthly XZ files, a contract universe and a download manifest. It covers one-minute **0 DTE** CE and PE contracts from 2024 through partial December 2026. The archive contains 153 expiry sessions from 4 January 2024 to 1 December 2026. Of 14,482 contract entries, 14,427 were downloaded, 52 returned no data and 3 failed. Expect the audit status COMPLETED_WITH_GAPS. The replay distinguishes observed bars, forward-filled bars and minutes without a prior quote. No broker login is needed for historical backtests.
- The installer verifies the archive checksum and builds `storage/database/nifty_market.duckdb` locally. It audits raw files, loads spot and options, verifies the database and builds replay tables. Temporary extracted files are removed. The original files stay available. Each monthly XZ stream stores a JSON filename and byte count on a single line, followed by that many unmodified JSON bytes. The installer also joins the four film parts for the landing page. Historical candles belong in DuckDB.
- PostgreSQL stores your own accounts and strategies on localhost port 5433. Redis uses localhost port 6379. The setup generates a random local database password in `.env`. Keep this file private and retain it with the matching Docker volumes. Do not copy someone else's configuration.
- The web server listens on localhost port 8768. Use a machine where these ports are available. Setup does not create a public tunnel.
- Live feeds and local language models are optional and require separate configuration. No broker credentials, model weights, private account records or trading sessions are included. Paper simulations and backtests do not predict returns.

## Development

The prebuilt UI runs without Node. To rebuild after editing frontend source, run `npm ci` then `npm run build` inside `frontend`. To verify historical data, run `.venv\Scripts\python.exe scripts\database\verify_dte_0.py` from the project root with the application closed.

## Data and third-party assets

The [MIT license](LICENSE) applies to original software only. Market data, trademarks, logos, fonts and third-party dependencies retain their respective rights. Historical data is provided for research, with no guarantee of accuracy or completeness.
