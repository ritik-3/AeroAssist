import os, secrets
from pathlib import Path
from dotenv import load_dotenv
ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / '.env')

def enabled(name, default=False):
    return os.getenv(name, str(default)).lower() in ('1','true','yes')

DEMO = enabled('DEMO_MODE', True)
DB_URL = os.getenv('DATABASE_URL', 'sqlite:///' + str(ROOT / 'data' / 'aeroassist.db'))
SECRET = os.getenv('JWT_SECRET') or (secrets.token_hex(32) if DEMO else '')
if len(SECRET) < 32:
    raise RuntimeError('JWT_SECRET must contain at least 32 characters in non-demo mode')
