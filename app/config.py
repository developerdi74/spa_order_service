"""Конфигурация приложения.

Все настройки читаются из переменных окружения (или .env файла).
"""
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load_dotenv():
    """Минимальный загрузчик .env (без внешних зависимостей)."""
    env_path = os.path.join(BASE_DIR, ".env")
    if not os.path.exists(env_path):
        return
    with open(env_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())


_load_dotenv()

# --- Telegram ---
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
# ID чата администратора/официанта, куда прилетают заказы (можно несколько через запятую)
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")
# Необязательно: webhook/postMessage URL (альтернатива Bot API)
TELEGRAM_WEBHOOK_URL = os.environ.get("TELEGRAM_WEBHOOK_URL", "")

# --- Секрет для подписи данных ---
SECRET_KEY = os.environ.get("SECRET_KEY", "change-me-in-production")

# --- Путь к базе данных SQLite ---
DATABASE = os.environ.get(
    "DATABASE", os.path.join(BASE_DIR, "app", "instance", "orders.db")
)

# --- Каталог с изображениями товаров ---
UPLOAD_FOLDER = os.path.join(BASE_DIR, "app", "static", "uploads")
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "gif"}
MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 МБ на изображение

# Сгенерируйте хэш один раз через python: 
# from werkzeug.security import generate_password_hash; print(generate_password_hash("ваш_пароль"))
ADMIN_LOGIN = os.environ.get("ADMIN_LOGIN", "admin")
ADMIN_PASSWORD_HASH = os.environ.get("ADMIN_PASSWORD_HASH", "scrypt:32768:8:1$aZqPgPf0ubY0dsdM$09e7ea90c2bd15cf8c6981362a1f1fe71a13e5c7591692603f6aeedc85dd842bc680d6d1378752f3538f83427e705a377caf7789134d9b927b392acfaf2146b5") 

def is_telegram_configured() -> bool:
    return bool(TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID) or bool(TELEGRAM_WEBHOOK_URL)
