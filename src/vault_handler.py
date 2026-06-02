"""Selenium automation for My Payment Vault Save for Later flow."""

import logging
import time
from pathlib import Path

from selenium import webdriver
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from . import config
from . import selectors as sel

logger = logging.getLogger(__name__)


class VaultHandler:
    def __init__(
        self,
        driver: webdriver.Firefox | webdriver.Chrome | None = None,
        timeout: int | None = None,
        logs_dir: Path | None = None,
    ):
        self.timeout = timeout or config.VAULT_STEP_TIMEOUT
        self.logs_dir = logs_dir or config.LOGS_DIR
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self._owns_driver = driver is None
        self.driver = driver or self._create_driver()
        self.wait = WebDriverWait(self.driver, self.timeout)

    def _create_driver(self) -> webdriver.Firefox | webdriver.Chrome:
        if config.BROWSER_NAME == "chrome":
            options = webdriver.ChromeOptions()
            options.add_argument("--window-size=1600,1200")
            if config.HEADLESS:
                options.add_argument("--headless=new")
            return webdriver.Chrome(options=options)
        options = webdriver.FirefoxOptions()
        if config.HEADLESS:
            options.add_argument("-headless")
        if config.FIREFOX_PROFILE:
            options.add_argument("-profile")
            options.add_argument(config.FIREFOX_PROFILE)
            logger.info("Using Firefox profile: %s", config.FIREFOX_PROFILE)
        driver = webdriver.Firefox(options=options)
        driver.set_window_size(1600, 1200)
        return driver

    def quit(self) -> None:
        if self._owns_driver and self.driver:
            try:
                self.driver.quit()
            except WebDriverException:
                pass
            self.driver = None

    def process(self, vault_url: str, screenshot_prefix: str = "fail") -> bool:
        """Run full Save for Later flow for one token URL."""
        token = _short_token(vault_url)
        self._guard_no_combine_page(vault_url)
        print(f"  → navigating to {token}")
        self.driver.get(vault_url)
        time.sleep(1)
        self.accept_vault_cookies()
        print(f"  → waiting for redemption page …")
        self.wait_for_redemption_page()
        print(f"  → clicking Save for Later")
        self.click_save_for_later()
        if self._is_success_page():
            print(f"  → success (direct)")
            logger.info("Vault flow completed (no terms step) for %s", token)
            return True
        print(f"  → confirming redemption")
        self.confirm_redemption()

        print(f"  → scrolling agreement to bottom")
        self.scroll_agreement_to_bottom()
        print(f"  → accepting terms")
        self.accept_terms()
        print(f"  → done")
        logger.info("Vault flow completed for %s", token)
        return True

    def _guard_no_combine_page(self, url: str) -> None:
        if "combine" in url.lower():
            raise RuntimeError("Refusing combine URL to avoid 5% fee")

    def _click_first(self, locator_list: tuple, step_name: str) -> None:
        last_err: Exception | None = None
        for locator in locator_list:
            try:
                el = self.wait.until(EC.element_to_be_clickable(locator))
                self.driver.execute_script(
                    "arguments[0].scrollIntoView({block: 'center'});", el
                )
                time.sleep(0.3)
                el.click()
                logger.debug("Clicked %s via %s", step_name, locator)
                return
            except Exception as e:
                last_err = e
        raise TimeoutException(f"{step_name}: no clickable element") from last_err

    def accept_vault_cookies(self) -> None:
        try:
            short_wait = WebDriverWait(self.driver, 3)
            for locator in sel.COOKIE_SELECTORS:
                try:
                    btn = short_wait.until(EC.element_to_be_clickable(locator))
                    btn.click()
                    logger.debug("Accepted cookies")
                    time.sleep(0.5)
                    return
                except TimeoutException:
                    continue
        except TimeoutException:
            logger.debug("No cookie banner found")

    def wait_for_redemption_page(self) -> None:
        """Wait for the redemption page to appear.

        With a valid Firefox session cookie this resolves in seconds.
        If the session has expired the login page appears instead — the user
        is prompted to log in manually, then we wait up to MANUAL_LOGIN_WAIT_TIMEOUT
        for the redemption page to appear.
        """
        redemption_locators = [
            EC.presence_of_element_located(loc)
            for loc in (
                sel.SAVE_FOR_LATER,
                sel.REDEMPTION_OPTIONS_HEADING,
                sel.SAVE_FOR_LATER_OPTION,
            )
        ]

        print(f"  → waiting up to {config.LOGIN_WAIT_TIMEOUT}s for card selection page …")
        try:
            WebDriverWait(self.driver, config.LOGIN_WAIT_TIMEOUT).until(
                EC.any_of(*redemption_locators)
            )
            print(f"  → card selection page ready")
            return
        except TimeoutException:
            pass

        # Redemption page did not appear — session likely expired, ask for manual login
        print(
            f"\n>>> Session may have expired. Log in at:\n"
            f">>>   {self.driver.current_url}\n"
            f">>> Then press Enter here once you see the card selection page."
        )
        input(">>> Press Enter when ready... ")

        try:
            WebDriverWait(self.driver, config.MANUAL_LOGIN_WAIT_TIMEOUT).until(
                EC.any_of(*redemption_locators)
            )
        except TimeoutException:
            raise TimeoutException(
                "Redemption page did not appear after manual login. "
                "Check the browser and retry."
            )

    @staticmethod
    def _prompt_for_manual_login(message: str) -> None:
        print(f"\n>>> {message}")
        input(">>> Press Enter when ready... ")

    def click_save_for_later(self) -> None:
        self._ensure_not_combine_ui()
        time.sleep(1)
        self._click_first(sel.SAVE_FOR_LATER_SELECTORS, "Save for Later")

    def _ensure_not_combine_ui(self) -> None:
        try:
            els = self.driver.find_elements(*sel.COMBINE_DASHBOARD)
            if els and any(e.is_displayed() for e in els):
                raise RuntimeError(
                    "Combine tokens UI detected — aborting to avoid 5% fee"
                )
        except RuntimeError:
            raise
        except Exception:
            pass

    def _is_success_page(self) -> bool:
        time.sleep(0.5)
        for locator in (sel.SUCCESS_SAVE_FOR_LATER, sel.SUCCESS_HEADING):
            try:
                els = self.driver.find_elements(*locator)
                if any(e.is_displayed() for e in els):
                    return True
            except Exception:
                continue
        return False

    def scroll_agreement_to_bottom(self) -> None:
        time.sleep(1)
        self._click_first(sel.SCROLL_SELECTORS, "Scroll to bottom")
        time.sleep(0.5)

    def accept_terms(self) -> None:
        self._click_first(sel.ACCEPT_TERMS_SELECTORS, "Accept terms")
        time.sleep(0.5)

    def confirm_redemption(self) -> None:
        """Click Confirm on the Review and Confirm page."""
        self._click_first(sel.CONFIRM_SELECTORS, "Confirm")
        time.sleep(1)

    def screenshot_on_error(self, prefix: str) -> Path | None:
        path = self.logs_dir / f"{prefix}.png"
        try:
            self.driver.save_screenshot(str(path))
            return path
        except WebDriverException:
            return None


def _short_token(url: str) -> str:
    if "/token/" in url:
        tid = url.split("/token/")[-1].split("?")[0]
        return f"...{tid[-8:]}" if len(tid) > 8 else tid
    return "vault"
