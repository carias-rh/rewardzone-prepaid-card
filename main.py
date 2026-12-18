#!/usr/bin/env python3
"""Process Prepaid MasterCard emails → My Payment Vault Save for Later."""

import argparse
import logging
import sys
from pathlib import Path

# Allow running without package install
sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.processor import process_emails
from src.state_store import StateStore


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Process vault token emails (Save for Later batch)"
    )
    parser.add_argument(
        "command",
        choices=["process-emails", "mark-done", "list"],
        help="Command to run",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="List pending emails without opening the browser",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Process at most N emails",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        default=True,
        help="Skip completed entries and retry failed ones (default)",
    )
    parser.add_argument(
        "--no-resume",
        action="store_false",
        dest="resume",
        help="Same selection as --resume: retry failed, skip done. Use --force to redo done tokens",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        default=False,
        help="Reprocess everything, including done tokens",
    )
    parser.add_argument(
        "--select-tokens",
        action="store_true",
        default=True,
        help="After a full successful batch, run MyWallet token selection (default)",
    )
    parser.add_argument(
        "--no-select-tokens",
        action="store_false",
        dest="select_tokens",
        help="Skip MyWallet selection after process-emails",
    )
    parser.add_argument(
        "--token-url",
        metavar="URL",
        help="Token URL for mark-done command",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Debug logging",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )

    if args.command == "process-emails":
        result = process_emails(
            dry_run=args.dry_run,
            limit=args.limit,
            resume=args.resume,
            force=args.force,
        )
        print(
            f"\nSummary: total={result.total} processed={result.processed} "
            f"ok={result.succeeded} fail={result.failed} skipped={result.skipped} "
            f"pending={result.pending_remaining}"
        )
        exit_code = 1 if result.failed else 0

        if (
            args.select_tokens
            and not args.dry_run
            and args.limit is None
            and result.failed == 0
            and result.pending_remaining == 0
        ):
            from select_tokens import run_select_tokens

            print(
                "\nAll inbox tokens are saved — opening MyWallet to select "
                "identifiers for combine …"
            )
            select_code = run_select_tokens(pause_before_close=True)
            if select_code != 0 and exit_code == 0:
                exit_code = select_code

        return exit_code

    if args.command == "mark-done":
        if not args.token_url:
            parser.error("mark-done requires --token-url URL")
        store = StateStore()
        key = store.mark_done_by_token(args.token_url)
        print(f"Marked done: {args.token_url}")
        print(f"State key:   {key}")
        return 0

    if args.command == "list":
        store = StateStore()
        rows = store.list_all()
        if not rows:
            print("No entries in state store.")
            return 0
        col = {"done": "✓", "failed": "✗"}.get
        for r in rows:
            status = r.get("status", "?")
            mark = col(status, "?")
            token = r.get("token_id") or r.get("vault_url", "")
            print(f"  {mark} [{status:6}] {token}")
        print(f"\nTotal: {len(rows)}")
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
