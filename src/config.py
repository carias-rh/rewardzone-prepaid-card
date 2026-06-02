"""Load settings from environment."""

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
STATE_DIR = PROJECT_ROOT / "state"
LOGS_DIR = PROJECT_ROOT / "logs"
PROCESSED_STATE_FILE = STATE_DIR / "processed.json"

load_dotenv(PROJECT_ROOT / ".env")


def _env_bool(key: str, default: bool = False) -> bool:
    val = os.getenv(key, str(default)).lower()
    return val in ("1", "true", "yes", "on")


def _env_int(key: str, default: int) -> int:
    try:
        return int(os.getenv(key, str(default)))
    except ValueError:
        return default


GMAIL_USER = os.getenv("GMAIL_USER", "")
GMAIL_PASSWORD = os.getenv("GMAIL_PASSWORD", "")
EMAIL_SUBJECT_FILTER = os.getenv("EMAIL_SUBJECT_FILTER", "Your Prepaid MasterCard")
EMAIL_FROM_FILTER = os.getenv("EMAIL_FROM_FILTER", "")
IDENTITY_EMAIL_SUBJECT = os.getenv(
    "IDENTITY_EMAIL_SUBJECT", "Your Identity Verification Code"
)

VAULT_LOGIN_URL = os.getenv("VAULT_LOGIN_URL", "https://account.mypaymentvault.com/Login")
VAULT_USERNAME = os.getenv("VAULT_USERNAME", "")
VAULT_PASSWORD = os.getenv("VAULT_PASSWORD", "")

BATCH_DELAY_SECONDS = _env_int("BATCH_DELAY_SECONDS", 2)
BROWSER_RESTART_EVERY = _env_int("BROWSER_RESTART_EVERY", 25)
VAULT_STEP_TIMEOUT = _env_int("VAULT_STEP_TIMEOUT", 30)
PAGE_READY_TIMEOUT = _env_int("PAGE_READY_TIMEOUT", 3)

BROWSER_NAME = os.getenv("BROWSER_NAME", "firefox").lower()
HEADLESS = _env_bool("HEADLESS", False)
FIREFOX_PROFILE = os.getenv("FIREFOX_PROFILE", "")

# reCAPTCHA Enterprise runs on Continue; Selenium often fails the invisible check
MANUAL_LOGIN_CONTINUE = _env_bool("MANUAL_LOGIN_CONTINUE", True)
BOT_CHECK_TIMEOUT = _env_int("BOT_CHECK_TIMEOUT", 45)

TOKEN_URL_PATTERN = r"https://account\.mypaymentvault\.com/token/[A-F0-9]+"
