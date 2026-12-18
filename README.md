# RedHat Reward Zone — Mypaymentvault email batch processor

Processes Gmail emails with subject **Your Prepaid MasterCard**, opens each
[My Payment Vault](https://account.mypaymentvault.com) token link, and runs
**Save for Later** (without combining tokens, to avoid the 5% fee).

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env: GMAIL_USER, GMAIL_PASSWORD (Google app password), optional VAULT_*
# Set BROWSER_NAME=uc (recommended; see Browser below)
```

## Browser (undetected Chrome)

My Payment Vault uses **reCAPTCHA v3**. Standard Selenium Firefox exposes
`navigator.webdriver` and gets a low score, so login fails even with the
correct password. Use **undetected-chromedriver** instead:

```env
BROWSER_NAME=uc
HEADLESS=false
```

The driver:

1. Prefers **Google Chrome** (`google-chrome-stable`) over Fedora **Chromium**.

   Chromium’s version often differs and will break the session if the wrong binary is picked.
2. Reads the installed **major version** (`google-chrome --version`) and

   downloads a matching ChromeDriver. Do **not** hardcode `version_main`
     (that used to be pinned to 150; it breaks after Chrome updates).
3. Stores cookies in `chrome_profile/` so the vault session can be reused.

Optional overrides in `.env` if auto-detect is wrong:

```env
UC_CHROME_BINARY=/usr/bin/google-chrome-stable
# UC_CHROME_VERSION=157
UC_CHROME_DATA_DIR=/home/carias/PycharmProjects/rh-elite-award/chrome_profile
```

### First run

The Chrome binary and `~/.local/share/undetected_chromedriver/` cache do
**not** survive a reinstall. `chrome_profile/` may still be on disk if
`$HOME` was kept, but vault cookies usually expire.

1. Install **Google Chrome** (not only Fedora Chromium).
2. Warm the session once (log in manually in the window that opens):

```bash
python warmup.py
```

3. Then run the batch as usual.

If ChromeDriver and Chrome disagree (`SessionNotCreatedException`: driver
supports version N, browser is M), delete the cached driver and retry:

```bash
rm -f ~/.local/share/undetected_chromedriver/undetected_chromedriver
python warmup.py
```

## Usage

```bash
# List pending emails (no browser)
python main.py process-emails --dry-run

# Process first 3
python main.py process-emails --limit 3

# Full batch: skip completed entries in state/processed.json, retry failed ones
python main.py process-emails --resume

# Re-run completed tokens too
python main.py process-emails --force
```

## Flow per email

The script will follow this steps:

1. Opens `/token/{id}` from email
2. Accepts cookies → Continue / login
3. Save for Later → scroll agreement → Agree → Confirm

Progress is stored in `state/processed.json`. Failed runs save screenshots under `logs/`.



When all emails have been processed, create a new card with:
