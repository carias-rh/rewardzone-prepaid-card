#!/usr/bin/env python3
"""Select token checkboxes on My Payment Vault MyWallet page."""

import argparse
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from selenium.common.exceptions import TimeoutException
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from src import config
from src import selectors as sel
from src.vault_handler import VaultHandler

MYWALLET_URL = "https://account.mypaymentvault.com/MyWallet"
logger = logging.getLogger(__name__)


def wait_for_tokens_list(handler: VaultHandler, wallet_url: str) -> None:
    """Wait for the tokens list; fall back to manual login if automation fails."""
    locators = [
        *(
            EC.presence_of_element_located(loc)
            for loc in sel.MYWALLET_SHOW_SAVED_TOKENS_SELECTORS
        ),
        EC.presence_of_element_located(sel.SAVED_TOKENS_HEADING),
        EC.presence_of_element_located(sel.MYWALLET_TOKENS_LIST),
        EC.presence_of_element_located(sel.MYWALLET_TOKEN_CHECKBOX),
        EC.presence_of_element_located(sel.COMBINE_DASHBOARD),
    ]

    try:
        handler.wait_for_mywallet_tokens()
        return
    except TimeoutException:
        pass

    print(
        f"\n>>> Automated login did not reach MyWallet.\n"
        f">>> Log in at: {handler.driver.current_url}\n"
        f">>> Open MyWallet and wait until you see saved tokens, then press Enter."
    )
    input(">>> Press Enter when ready... ")

    try:
        WebDriverWait(handler.driver, 120).until(EC.any_of(*locators))
        print("  → tokens list ready")
    except TimeoutException:
        raise TimeoutException(
            "Tokens list did not appear after manual login. "
            "Check the browser and retry."
        ) from None


def _scroll_to_top(driver) -> None:
    driver.execute_script(
        """
        const list = document.querySelector('.tokens__list');
        if (list) list.scrollTop = 0;
        let el = list;
        while (el && el !== document.body) {
            el.scrollTop = 0;
            el = el.parentElement;
        }
        window.scrollTo(0, 0);
        """
    )


def _scroll_tokens_list(driver) -> None:
    """Scroll every scrollable ancestor of the tokens list plus the window."""
    driver.execute_script(
        """
        const list = document.querySelector('.tokens__list');
        const step = Math.max(window.innerHeight * 0.75, 350);
        const scrolled = new Set();

        function scrollEl(el) {
            if (!el || scrolled.has(el)) return;
            scrolled.add(el);
            el.scrollTop += step;
        }

        if (list) {
            scrollEl(list);
            let el = list.parentElement;
            while (el && el !== document.documentElement) {
                const style = window.getComputedStyle(el);
                const overflowY = style.overflowY;
                if (
                    (overflowY === 'auto' || overflowY === 'scroll')
                    && el.scrollHeight > el.clientHeight + 1
                ) {
                    scrollEl(el);
                }
                el = el.parentElement;
            }
        }
        window.scrollBy(0, step);
        """
    )


def select_token_checkboxes(handler: VaultHandler, count: int) -> int:
    """Select up to `count` unchecked token checkboxes, scrolling as needed."""
    driver = handler.driver
    _scroll_to_top(driver)

    selected = 0
    stagnant_rounds = 0
    max_stagnant = 8

    while selected < count and stagnant_rounds < max_stagnant:
        newly = driver.execute_script(
            """
            const need = arguments[0];
            const boxes = document.querySelectorAll(
                '.tokens__list input.form__checkbox'
            );
            let n = 0;
            for (const b of boxes) {
                if (n >= need) break;
                if (!b.checked) {
                    b.click();
                    n += 1;
                }
            }
            return n;
            """,
            count - selected,
        )
        newly = int(newly or 0)
        selected += newly
        if newly:
            print(f"  → selected {selected}/{count}")
            stagnant_rounds = 0
        if selected >= count:
            break

        before = len(driver.find_elements(*sel.MYWALLET_TOKEN_CHECKBOX))
        _scroll_tokens_list(driver)
        time.sleep(0.15)
        after = len(driver.find_elements(*sel.MYWALLET_TOKEN_CHECKBOX))
        if after <= before and newly == 0:
            stagnant_rounds += 1
            logger.debug(
                "No new checkboxes after scroll (stagnant %d/%d)",
                stagnant_rounds,
                max_stagnant,
            )
        else:
            stagnant_rounds = 0

    return selected


def run_select_tokens(
    count: int | None = None,
    *,
    wallet_url: str = MYWALLET_URL,
    pause_before_close: bool = True,
) -> int:
    """Open MyWallet, expand saved identifiers, and tick up to `count` checkboxes."""
    target = count if count is not None else config.combine_selection_count()
    if target < 1:
        raise ValueError("count must be at least 1")

    handler = VaultHandler()
    try:
        handler.warm_up_session()
        print(f"  → opening {wallet_url}")
        handler.driver.get(wallet_url)
        handler.accept_vault_cookies()
        handler.ensure_vault_login(return_url=wallet_url)
        wait_for_tokens_list(handler, wallet_url)
        handler.expand_mywallet_saved_tokens()
        selected = select_token_checkboxes(handler, target)
        print(f"\nSelected {selected} token(s) (requested {target}).")
        if selected < target:
            print("Fewer checkboxes were available or could be reached on the page.")
        if pause_before_close:
            print("Review the browser, then press Enter to close.")
            input()
        return 0 if selected > 0 else 1
    except Exception as exc:
        logger.exception("Failed to select tokens")
        path = handler.screenshot_on_error("select_tokens_fail")
        if path:
            print(f"Screenshot saved: {path}")
        print(f"\nError: {exc}")
        if pause_before_close:
            input("Press Enter to close the browser...")
        return 1
    finally:
        handler.quit()


def main() -> int:
    default_count = config.combine_selection_count()
    parser = argparse.ArgumentParser(
        description="Select saved token checkboxes on My Payment Vault MyWallet"
    )
    parser.add_argument(
        "--count",
        type=int,
        default=default_count,
        help=(
            f"Number of tokens to select (default: {default_count} from "
            f"COMBINE_TARGET_EUR/TOKEN_NOMINAL_EUR)"
        ),
    )
    parser.add_argument(
        "--url",
        default=MYWALLET_URL,
        help=f"MyWallet URL (default: {MYWALLET_URL})",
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

    if args.count < 1:
        parser.error("--count must be at least 1")

    return run_select_tokens(args.count, wallet_url=args.url, pause_before_close=True)


if __name__ == "__main__":
    raise SystemExit(main())
