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

BATCH_DELAY_SECONDS = float(os.getenv("BATCH_DELAY_SECONDS", "0.5"))
BROWSER_RESTART_EVERY = _env_int("BROWSER_RESTART_EVERY", 50)
VAULT_STEP_TIMEOUT = _env_int("VAULT_STEP_TIMEOUT", 20)
PAGE_READY_TIMEOUT = _env_int("PAGE_READY_TIMEOUT", 3)

BROWSER_NAME = os.getenv("BROWSER_NAME", "firefox").lower()
HEADLESS = _env_bool("HEADLESS", False)
FIREFOX_PROFILE = os.getenv("FIREFOX_PROFILE", "")

# undetected-chromedriver persistent profile (survives reCAPTCHA v3)
UC_CHROME_DATA_DIR = os.getenv(
    "UC_CHROME_DATA_DIR",
    str(PROJECT_ROOT / "chrome_profile"),
)
# Optional: pin Chrome binary / major version (empty = auto-detect)
UC_CHROME_BINARY = os.getenv("UC_CHROME_BINARY", "")
UC_CHROME_VERSION = os.getenv("UC_CHROME_VERSION", "")

LOGIN_WAIT_TIMEOUT = _env_int("LOGIN_WAIT_TIMEOUT", 45)
MANUAL_LOGIN_WAIT_TIMEOUT = _env_int("MANUAL_LOGIN_WAIT_TIMEOUT", 180)

# MyWallet combine: max ~1000 EUR face value per virtual card, then a flat 5 EUR fee
COMBINE_TARGET_EUR = _env_int("COMBINE_TARGET_EUR", 1000)
TOKEN_NOMINAL_EUR = _env_int("TOKEN_NOMINAL_EUR", 20)
CARD_FEE_EUR = _env_int("CARD_FEE_EUR", 5)


def combine_selection_count() -> int:
    """How many saved tokens to tick per combined card (face value at the site cap)."""
    if TOKEN_NOMINAL_EUR <= 0:
        return 50
    return max(1, COMBINE_TARGET_EUR // TOKEN_NOMINAL_EUR)

# Seconds to pause between actions to mimic human behavior (keep short; recaptcha needs motion, not long sleeps)
HUMAN_DELAY_MIN = float(os.getenv("HUMAN_DELAY_MIN", "0.2"))
HUMAN_DELAY_MAX = float(os.getenv("HUMAN_DELAY_MAX", "0.6"))

TOKEN_URL_PATTERN = r"https://account\.mypaymentvault\.com/token/[A-F0-9]+"
