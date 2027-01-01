"""Generate local service credentials once. Never overwrite existing settings."""
from pathlib import Path
import secrets

password = secrets.token_hex(24)
with (Path(__file__).resolve().parents[1] / '.env').open('x', encoding='ascii') as env:
    env.write(f'POSTGRES_PASSWORD={password}\n')
    env.write(f'DATABASE_URL=postgresql://nifty_user:{password}@127.0.0.1:5433/nifty_platform\n')
    env.write('REDIS_URL=redis://127.0.0.1:6379\n')
