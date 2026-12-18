#!/usr/bin/env python3
"""One-time session warm-up: opens Chrome (undetected), lets you log in
manually, then saves the session in chrome_profile/ for future runs.

Usage:
    python warmup.py

After running this once and logging in, subsequent `python main.py process-emails`
runs will reuse the authenticated session without triggering reCAPTCHA v3.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.vault_handler import VaultHandler


def main() -> None:
    print("Starting undetected Chrome with persistent profile …")
    print("(session will be saved in chrome_profile/)\n")

    handler = VaultHandler()
    try:
        handler.warm_up_session()

        print(
            "\n"
            "═══════════════════════════════════════════════════════════════\n"
            "  Browser is open at mypaymentvault.com.\n"
            "  → Log in manually if needed (complete any captcha/challenge)\n"
            "  → Once you see your dashboard or can access token pages,\n"
            "    come back here and press Enter.\n"
            "  The session cookies will be saved for future batch runs.\n"
            "═══════════════════════════════════════════════════════════════"
        )
        input("\nPress Enter when done … ")
        print("\nSession saved. You can now run: python main.py process-emails")
    finally:
        handler.quit()


if __name__ == "__main__":
    main()
