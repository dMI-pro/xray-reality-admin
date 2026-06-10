import json
import os
import secrets
from pathlib import Path

BASE_DIR = Path(os.environ.get("VPN_ADMIN_DIR", "/opt/vpn-admin"))
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "users.db"
SERVER_PATH = DATA_DIR / "server.json"
ENV_PATH = BASE_DIR / ".env"

XRAY_CONFIG = Path(os.environ.get("XRAY_CONFIG", "/usr/local/etc/xray/config.json"))
XRAY_BIN = Path(os.environ.get("XRAY_BIN", "/usr/local/bin/xray"))


def load_env_file() -> None:
    if not ENV_PATH.exists():
        return
    for line in ENV_PATH.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def get_env(key: str, default: str = "") -> str:
    return os.environ.get(key, default)


def admin_password() -> str:
    return get_env("ADMIN_PASSWORD", "changeme")


def web_port() -> int:
    return int(get_env("WEB_PORT", "8080"))


def telegram_token() -> str:
    return get_env("TELEGRAM_BOT_TOKEN", "")


def telegram_admin_ids() -> set[int]:
    raw = get_env("TELEGRAM_ADMIN_IDS", "")
    ids: set[int] = set()
    for part in raw.split(","):
        part = part.strip()
        if part.isdigit():
            ids.add(int(part))
    return ids


def ensure_data_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def load_server_config() -> dict:
    ensure_data_dir()
    if SERVER_PATH.exists():
        return json.loads(SERVER_PATH.read_text())
    return {}


def save_server_config(data: dict) -> None:
    ensure_data_dir()
    SERVER_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def generate_password(length: int = 16) -> str:
    return secrets.token_urlsafe(length)[:length]


def traffic_limit_gb() -> int:
    raw = get_env("TRAFFIC_LIMIT_GB", "3072")
    try:
        return max(int(raw), 1)
    except ValueError:
        return 3072


def traffic_billing_mode() -> str:
    mode = get_env("TRAFFIC_BILLING", "outgoing").strip().lower()
    if mode in ("outgoing", "total"):
        return mode
    return "outgoing"


def traffic_interface() -> str:
    return get_env("TRAFFIC_INTERFACE", "").strip()


def reality_port() -> int:
    raw = get_env("REALITY_PORT", "").strip()
    if raw.isdigit():
        return int(raw)
    return 0


def reality_fingerprint() -> str:
    return get_env("REALITY_FINGERPRINT", "chrome").strip() or "chrome"


def xray_api_port() -> int:
    raw = get_env("XRAY_API_PORT", "10085").strip()
    try:
        return max(int(raw), 1)
    except ValueError:
        return 10085
