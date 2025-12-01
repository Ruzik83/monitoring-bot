# config.py
from pathlib import Path
from dotenv import load_dotenv
import os
#bu bot bahodirov rozimurod tomonidan ishlab chiqilgan
# Load .env from project root
env_path = Path(__file__).parent / ".env"
load_dotenv(dotenv_path=env_path)

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./monitor.db").strip()
TIMEZONE = os.getenv("TIMEZONE", "Asia/Tashkent").strip()
ADMIN_ID = 


# Safety check
if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN is not set. Put it into .env file.")
