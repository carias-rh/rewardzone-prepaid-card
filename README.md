# rh-elite-award — Vault email batch processor

Processes Gmail emails with subject **Your Prepaid MasterCard**, opens each
[My Payment Vault](https://account.mypaymentvault.com) token link, and runs
**Save for Later** (without combining tokens, to avoid the 5% fee).

## Setup

```bash
cd /home/carias/PycharmProjects/rh-elite-award
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env: GMAIL_USER, GMAIL_PASSWORD (Google app password), optional VAULT_*
```

## Usage

```bash
# List pending emails (no browser)
python main.py process-emails --dry-run

# Process first 3
python main.py process-emails --limit 3

# Full batch, resume skips completed in state/processed.json
python main.py process-emails --resume

# Re-run all (ignore state)
python main.py process-emails --no-resume
```

## Flow per email

1. Open `/token/{id}` from email  
2. Accept cookies → Continue / login  
3. Save for Later → scroll agreement → Agree → Confirm  

Progress is stored in `state/processed.json`. Failed runs save screenshots under `logs/`.
