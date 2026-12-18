# RedHat Reward Zone — Mypaymentvault email batch processor

Processes Gmail emails with subject **Your Prepaid MasterCard**, opens each
[My Payment Vault](https://account.mypaymentvault.com) token link, and runs
**Save for Later** on every award. Tokens stay in **Identificadores guardados**
until you combine them into a prepaid card on MyWallet (a flat **5 EUR** fee is
charged when the virtual card is created; see [End-to-end flow](#end-to-end-flow)).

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

# Full batch without MyWallet selection at the end
python main.py process-emails --no-select-tokens

# Inspect state/processed.json
python main.py list

# Mark a token done without opening the browser (e.g. handled manually)
python main.py mark-done --token-url 'https://account.mypaymentvault.com/token/...'
```

When a **full** `process-emails` run finishes with **no failures** and **no
pending** emails left, the CLI automatically runs **MyWallet token selection**
(same as `select_tokens.py`). Use `--no-select-tokens` to disable. Runs with
`--limit` or `--dry-run` never trigger this step.

Progress is stored in `state/processed.json`. Failed runs save screenshots under
`logs/`.

## End-to-end flow

High-level pipeline from Gmail award to a combined prepaid card:

```mermaid
flowchart LR
  A[Gmail token emails] --> B[process-emails]
  B --> C[Auto-login + reCAPTCHA bypass]
  C --> D[Save for Later per token]
  D --> E[MyWallet saved identifiers]
  E --> F[select_tokens]
  F --> G[Manual combine on site]
  G --> H[Virtual prepaid card]
```

### 1. Gmail batch — Save for Later

For each email link, undetected Chrome:

1. Opens `/token/{id}`.
2. **Auto-login** using `VAULT_USERNAME` / `VAULT_PASSWORD` when a challenge page
   appears.
<img width="803" height="696" alt="Screenshot From 2026-12-18 17-05-37" src="https://github.com/user-attachments/assets/c716d05e-f1c7-4b0e-b35a-cecd53fc25eb" />

3. Injects **short mouse movement and typing jitter** (`HUMAN_DELAY_MIN` /
   `HUMAN_DELAY_MAX`, `src/human.py`) so reCAPTCHA v3 scores stay high without
   long idle sleeps.
4. Clicks **Save for Later** (Spanish: *Guardar para más adelante*), accepts terms,
   and confirms. Combine is deferred until MyWallet so you can fill a **1000 EUR**
   card in one go (the **5 EUR** fee is charged once when that card is created).
<img width="1467" height="629" alt="Screenshot From 2026-12-18 17-06-05" src="https://github.com/user-attachments/assets/cf4692fc-5b3c-4939-8540-c0edd255c500" />


### 2. MyWallet — saved identifiers

Saved tokens appear under **Identificadores guardados** on
[MyWallet](https://account.mypaymentvault.com/MyWallet). Each identifier is
typically **20 EUR** face value (verify on your awards).

### 3. Select identifiers for combine

`select_tokens.py` (or the automatic step after `process-emails`):

1. Logs in with the same Chrome profile and credentials.
2. Expands the **Identificadores guardados** panel (`MyWallet_Btn_ShowDetails`).
3. Ticks checkboxes for **50 tokens by default** (1000 EUR face value).
<img width="1700" height="981" alt="Screenshot From 2026-12-18 17-03-47" src="https://github.com/user-attachments/assets/390c3bb8-224f-440d-a190-1218259cc21d" />



You then complete **Combine** and card creation in the browser yourself. This repo
does not click **Combine** — only selects identifiers.

### Combine limits (planning)

| Item | Typical value |
|------|----------------|
| Max face value per virtual card | **1000 EUR** (`COMBINE_TARGET_EUR`) |
| Nominal per RH award token | **20 EUR** (`TOKEN_NOMINAL_EUR`) |
| Tokens to select per run | **50** (`1000 ÷ 20`) |
| Fee when the virtual card is created | **5 EUR** fixed (`CARD_FEE_EUR`) |
| Balance on the new card | **995 EUR** (1000 − 5) |

Override in `.env`:

```env
COMBINE_TARGET_EUR=1000
TOKEN_NOMINAL_EUR=20
CARD_FEE_EUR=5
```

If you have more than one batch-worth saved, run `select_tokens` again after
creating each card (or use `--count`).

## Select tokens (MyWallet) — manual run

```bash
# Default count: 50 tokens (1000 EUR face)
python select_tokens.py

# Explicit count
python select_tokens.py --count 25

python select_tokens.py --url https://account.mypaymentvault.com/MyWallet -v
```

The browser stays open after selection so you can finish **Combine** on the site,
then press Enter in the terminal to close Chrome.
