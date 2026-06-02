"""Batch orchestration: IMAP emails → vault Save for Later."""

import logging
import time
from dataclasses import dataclass

from . import config
from .email_fetcher import VaultEmail, fetch_vault_emails, iter_pending
from .state_store import StateStore
from .vault_handler import VaultHandler

logger = logging.getLogger(__name__)


@dataclass
class BatchResult:
    total: int
    processed: int
    succeeded: int
    failed: int
    skipped: int


def process_emails(
    *,
    dry_run: bool = False,
    limit: int | None = None,
    resume: bool = True,
    force: bool = False,
) -> BatchResult:
    """
    Fetch emails and process each vault link.

    resume=True (default): skip done AND failed entries (only new).
    resume=False:          retry failed entries, but always skip done.
    force=True:            reprocess everything including done.
    """
    store = StateStore()
    emails = fetch_vault_emails()
    total = len(emails)

    def _is_done(message_id: str, token_id: str) -> bool:
        if force:
            return False
        done = store.is_done(message_id) or store.is_token_done(token_id)
        if done:
            return True
        if resume:
            # Also skip previously failed entries when resume=True
            entry = store._data.get(message_id)
            return entry is not None and entry.get("status") == "failed"
        return False

    pending = list(iter_pending(emails, _is_done))
    if limit is not None:
        pending = pending[:limit]

    skipped = total - len(pending) if resume else 0
    if dry_run:
        for i, em in enumerate(pending, 1):
            print(f"[{i}/{len(pending)}] {em.subject[:50]} → {em.token_id[:12]}...")
        print(f"Dry run: {len(pending)} pending of {total} total emails")
        return BatchResult(
            total=total,
            processed=0,
            succeeded=0,
            failed=0,
            skipped=skipped,
        )

    succeeded = 0
    failed = 0
    handler: VaultHandler | None = None

    try:
        for idx, em in enumerate(pending, 1):
            if handler is None or (
                config.BROWSER_RESTART_EVERY > 0
                and (idx - 1) % config.BROWSER_RESTART_EVERY == 0
                and idx > 1
            ):
                if handler:
                    handler.quit()
                handler = VaultHandler()

            label = f"[{idx}/{len(pending)}]"
            try:
                handler.process(em.vault_url, screenshot_prefix=f"fail-{idx}")
                store.mark_done(em.message_id, em.vault_url, em.token_id)
                succeeded += 1
                print(f"{label} OK token ...{em.token_id[-8:]}")
            except Exception as e:
                failed += 1
                err = str(e)
                store.mark_failed(em.message_id, err, em.vault_url)
                shot = handler.screenshot_on_error(f"fail-{idx}")
                shot_msg = f" screenshot={shot}" if shot else ""
                print(f"{label} FAIL ...{em.token_id[-8:]}: {err}{shot_msg}")
                logger.exception("Failed processing %s", em.message_id)

            if idx < len(pending) and config.BATCH_DELAY_SECONDS > 0:
                time.sleep(config.BATCH_DELAY_SECONDS)
    finally:
        if handler:
            handler.quit()

    return BatchResult(
        total=total,
        processed=len(pending),
        succeeded=succeeded,
        failed=failed,
        skipped=skipped,
    )
