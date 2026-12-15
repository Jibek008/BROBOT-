import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "brobot.db"


@dataclass
class Settings:
    telegram_bot_token: str
    groq_api_key: str
    groq_model: str
    max_context_messages: int = 20
    max_reply_tokens: int = 700
    max_user_message_chars: int = 4000


def load_settings() -> Settings:
    load_dotenv(BASE_DIR / ".env")

    token = (os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()
    groq_key = (os.getenv("GROQ_API_KEY") or "").strip()
    groq_model = (os.getenv("GROQ_MODEL") or "").strip() or "qwen/qwen3.8-27b"

    if not token:
        raise ValueError("TELEGRAM_BOT_TOKEN не задан. Заполни .env.")
    if not groq_key:
        raise ValueError("GROQ_API_KEY не задан. Заполни .env.")

    return Settings(
        telegram_bot_token=token,
        groq_api_key=groq_key,
        groq_model=groq_model,
    )
