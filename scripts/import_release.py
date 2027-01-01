"""Build a fresh market database from the bundled NIFTY release on Windows."""
from pathlib import Path
import hashlib, json, lzma, os, re, shutil, subprocess, sys, tempfile

ROOT = Path(__file__).resolve().parents[1]
CHECKS = json.loads((ROOT/'scripts/checksums.json').read_text())


def checked(name):
    payload = (ROOT/name).read_bytes()
    if hashlib.sha256(payload).hexdigest() != CHECKS[name]:
        sys.exit(f'Checksum mismatch for {name}. Download a clean copy.')
    return payload


def unpack(work):
    data = work/'storage'
    for name, dest in [('nifty_spot_2024_2026.parquet','spot'),
                       ('download_manifest.csv','options'),
                       ('contract_universe.csv','options/dte_0')]:
        folder = data/'processed'/dest
        folder.mkdir(parents=True, exist_ok=True)
        (folder/name).write_bytes(lzma.decompress(checked(f'data/{name}.xz')))
    for year in range(2024,2027):
        for m in range(1,13):
            month = f'{m:02}'
            print('Loading', year, month, flush=True)
            folder = data/'raw/breeze/options/dte_0'/str(year)/month
            folder.mkdir(parents=True)
            from io import BytesIO
            with lzma.open(BytesIO(checked(f'data/NIFTY_DTE0_{year}_{month}.xz'))) as src:
                while header := src.readline():
                    file, size = header.decode('ascii').split()
                    if not re.fullmatch(r'nifty_[0-9_-]+_(CE|PE)\.json',file):
                        raise ValueError(file)
                    payload = src.read(int(size))
                    if len(payload) != int(size):
                        raise ValueError('Truncated contract')
                    (folder/file).write_bytes(payload)
    return data


def build():
    film = ROOT/'frontend/builder/assets/Zentrix-Research.mp4'
    if not film.exists():
        film.write_bytes(b''.join(checked(f'media/film.{i}') for i in range(4)))
    db = ROOT / 'storage/database/nifty_market.duckdb'
    if db.exists():
        import duckdb
        with duckdb.connect(str(db), read_only=True) as con:
            con.execute('select * from bt_premiums_0 limit 1').fetchone()
        print('Existing replay database retained.')
        return
    db.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT/'storage') as tmp:
        work = Path(tmp)
        scripts = work/'scripts/database'
        shutil.copytree(ROOT/'scripts/database', scripts, ignore=shutil.ignore_patterns('__pycache__'))
        data = unpack(work)
        for script in ['create_schema','migrate_dte_0','verify_dte_0','build_replay_0']:
            subprocess.run([sys.executable, str(scripts/(script+'.py'))], cwd=work, check=True)
        import duckdb
        result = data/'database'/db.name
        with duckdb.connect(str(result), read_only=True) as con:
            print(con.execute('select count(*), min(trading_date), max(trading_date) from bt_premiums_0').fetchone())
        os.link(result, db)
        print('Installed', db)


if __name__ == '__main__':
    build()
