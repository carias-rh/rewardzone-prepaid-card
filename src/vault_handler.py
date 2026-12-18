"""Selenium automation for My Payment Vault Save for Later flow.

Uses undetected-chromedriver with a persistent profile to bypass
reCAPTCHA v3 scoring. Human-like behavior is injected before
protected actions to maintain a high trust score.
"""

import logging
import re
import shutil
import subprocess
from pathlib import Path

import undetected_chromedriver as uc
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from . import config
from . import selectors as sel
from .human import human_type, random_delay, random_mouse_movement, warm_up_page

logger = logging.getLogger(__name__)


class TokenAlreadyUsedError(Exception):
    """Raised when the vault page reports the token has already been claimed."""


_CHALLENGE_INDICATORS = (
    "password",
    "verify",
    "challenge",
    "captcha",
    "login",
    "sign in",
    "authenticate",
)

# Prefer Google Chrome over Fedora Chromium (UC's finder is a set, so order is random).
_CHROME_BINARY_NAMES = (
    "google-chrome-stable",
    "google-chrome",
    "chrome",
    "chromium-browser",
    "chromium",
)


def _resolve_chrome_binary() -> str:
    configured = (config.UC_CHROME_BINARY or "").strip()
    if configured:
        path = Path(configured).expanduser()
        if not path.is_file():
            raise FileNotFoundError(f"UC_CHROME_BINARY not found: {configured}")
        return str(path.resolve())
    for name in _CHROME_BINARY_NAMES:
        found = shutil.which(name)
        if found:
            return found
    raise FileNotFoundError(
        "No Chrome/Chromium binary found. Install google-chrome-stable "
        "or set UC_CHROME_BINARY."
    )


def _chrome_major_version(binary: str) -> int:
    configured = (config.UC_CHROME_VERSION or "").strip()
    if configured:
        return int(configured)
    out = subprocess.check_output(
        [binary, "--version"], text=True, stderr=subprocess.STDOUT
    )
    match = re.search(r"\b(\d+)\.", out)
    if not match:
        raise RuntimeError(f"Could not parse Chrome version from: {out.strip()!r}")
    return int(match.group(1))


class VaultHandler:
    def __init__(
        self,
        driver: WebDriver | None = None,
        timeout: int | None = None,
        logs_dir: Path | None = None,
    ):
        self.timeout = timeout or config.VAULT_STEP_TIMEOUT
        self.logs_dir = logs_dir or config.LOGS_DIR
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self._owns_driver = driver is None
        self.driver = driver or self._create_driver()
        self.wait = WebDriverWait(self.driver, self.timeout)

    def _create_driver(self) -> WebDriver:
        """Create a browser instance.

        Preferred: BROWSER_NAME=uc → undetected-chromedriver with persistent
        profile (best reCAPTCHA v3 bypass).
        Fallback: "chrome" (standard) or "firefox".
        """
        if config.BROWSER_NAME == "uc":
            return self._create_uc_driver()

        if config.BROWSER_NAME == "chrome":
            from selenium import webdriver
            options = webdriver.ChromeOptions()
            options.add_argument("--window-size=1600,1200")
            if config.HEADLESS:
                options.add_argument("--headless=new")
            return webdriver.Chrome(options=options)

        from selenium import webdriver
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

    def _create_uc_driver(self) -> uc.Chrome:
        """Create an undetected Chrome instance with persistent profile."""
        profile_dir = Path(config.UC_CHROME_DATA_DIR)
        profile_dir.mkdir(parents=True, exist_ok=True)

        options = uc.ChromeOptions()
        options.add_argument(f"--user-data-dir={profile_dir}")
        options.add_argument("--window-size=1600,1200")
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_argument("--lang=en-US,en")

        if config.HEADLESS:
            options.add_argument("--headless=new")

        binary = _resolve_chrome_binary()
        version_main = _chrome_major_version(binary)
        print(
            f"  → launching Chrome {version_main} ({binary}); "
            "first run may download chromedriver …"
        )
        driver = uc.Chrome(
            options=options,
            browser_executable_path=binary,
            version_main=version_main,
            use_subprocess=True,
        )
        try:
            driver.execute_cdp_cmd(
                "Network.setUserAgentOverride",
                {
                    "userAgent": driver.execute_script(
                        "return navigator.userAgent"
                    ).replace("Headless", "")
                },
            )
        except Exception:
            pass
        logger.info("Launched undetected Chrome with profile: %s", profile_dir)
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
        random_delay(1.5, 3.0)

        self.accept_vault_cookies()
        warm_up_page(self.driver)

        if self._is_token_already_used():
            raise TokenAlreadyUsedError(
                f"Token {token} has already been added to an account"
            )

        if self._is_challenge_page():
            print(f"  → challenge/login page detected, handling …")
            self._handle_challenge()

        print(f"  → waiting for redemption page …")
        self.wait_for_redemption_page()

        warm_up_page(self.driver)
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

    def _is_token_already_used(self) -> bool:
        """Return True when the login page shows a 'token already claimed' alert."""
        from selenium.webdriver.common.by import By

        try:
            els = self.driver.find_elements(*sel.TOKEN_ALREADY_USED)
            for el in els:
                if sel.TOKEN_ALREADY_USED_TEXT in el.text.lower():
                    return True
            # Fallback: scan page source for the key phrase
            if sel.TOKEN_ALREADY_USED_TEXT in self.driver.page_source.lower():
                return True
        except Exception:
            pass
        return False

    def _is_challenge_page(self) -> bool:
        """Detect if the current page is a reCAPTCHA/login challenge."""
        try:
            page_source = self.driver.page_source.lower()
            url = self.driver.current_url.lower()
            if "login" in url or "challenge" in url:
                return True
            return any(ind in page_source for ind in _CHALLENGE_INDICATORS)
        except Exception:
            return False

    def _handle_challenge(self) -> None:
        """Handle the password/login challenge page with human-like input.

        Injects mouse activity before interacting with the form to boost
        the reCAPTCHA v3 score, then fills credentials with realistic typing.
        If automated login fails, falls back to manual login prompt.
        """
        from selenium.webdriver.common.by import By

        warm_up_page(self.driver)
        random_delay(1.0, 4.0)
        random_mouse_movement(self.driver, steps=4)

        password_fields = self.driver.find_elements(
            By.CSS_SELECTOR,
            "input[type='password'], input[name*='pass'], input[name*='Pass']"
        )
        username_fields = self.driver.find_elements(
            By.CSS_SELECTOR,
            "input[type='email'], input[type='text'][name*='user'], "
            "input[type='text'][name*='User'], input[name*='email'], "
            "input[name*='Email'], input[name*='username']"
        )

        if not password_fields:
            print("  → no password field found; waiting for page to load …")
            return

        try:
            if username_fields and config.VAULT_USERNAME:
                user_field = username_fields[0]
                user_field.click()
                random_delay(0.3, 0.7)
                random_mouse_movement(self.driver, steps=2)
                user_field.clear()
                human_type(user_field, config.VAULT_USERNAME)
                random_delay(0.5, 1.2)

            pwd_field = password_fields[0]
            random_mouse_movement(self.driver, steps=2)
            pwd_field.click()
            random_delay(0.3, 0.8)
            pwd_field.clear()
            human_type(pwd_field, config.VAULT_PASSWORD)

            random_delay(0.8, 1.5)
            random_mouse_movement(self.driver, steps=2)

            submit_btns = self.driver.find_elements(
                By.CSS_SELECTOR,
                "button[type='submit'], input[type='submit'], "
                "button:not([type='button'])"
            )
            if submit_btns:
                self.driver.execute_script(
                    "arguments[0].scrollIntoView({block: 'center'});",
                    submit_btns[0],
                )
                random_delay(0.5, 1.0)
                submit_btns[0].click()
            else:
                from selenium.webdriver.common.keys import Keys
                pwd_field.send_keys(Keys.RETURN)

            print("  → credentials submitted, waiting for redirect …")
        except Exception as e:
            logger.warning("Automated challenge handling failed: %s", e)
            print("  → automated login failed; waiting for page to load …")

    def _click_first(self, locator_list: tuple, step_name: str) -> None:
        last_err: Exception | None = None
        for locator in locator_list:
            try:
                el = self.wait.until(EC.element_to_be_clickable(locator))
                self.driver.execute_script(
                    "arguments[0].scrollIntoView({block: 'center'});", el
                )
                random_delay(0.4, 1.0)
                random_mouse_movement(self.driver, steps=1)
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
                    random_delay(0.3, 0.8)
                    btn.click()
                    logger.debug("Accepted cookies")
                    random_delay(0.5, 1.0)
                    return
                except TimeoutException:
                    continue
        except TimeoutException:
            logger.debug("No cookie banner found")

    def warm_up_session(self) -> None:
        """Visit the domain homepage to establish cookies and reCAPTCHA trust.

        Call once after creating the driver (before processing any tokens).
        If the profile already has a valid session this is a fast no-op.
        """
        current_url = self.driver.current_url or ""
        if "mypaymentvault.com" in current_url:
            return
        print("  → warming up session on mypaymentvault.com …")
        self.driver.get("https://account.mypaymentvault.com")
        random_delay(2.0, 4.0)
        warm_up_page(self.driver)
        self.accept_vault_cookies()
        random_delay(1.0, 2.0)
        logger.info("Session warm-up complete")

    def ensure_vault_login(self, return_url: str | None = None) -> None:
        """Run cookie warm-up and automated login if a challenge page is shown."""
        warm_up_page(self.driver)
        if not self._is_challenge_page():
            return
        print("  → challenge/login page detected, handling …")
        self._handle_challenge()
        random_delay(2.0, 4.0)
        if return_url and return_url.lower() not in (self.driver.current_url or "").lower():
            print(f"  → returning to {return_url}")
            self.driver.get(return_url)
            random_delay(1.0, 2.0)
            self.accept_vault_cookies()

    def expand_mywallet_saved_tokens(self) -> None:
        """Open the saved-identifiers collapse panel before selecting checkboxes."""
        print("  → expanding saved identifiers …")
        toggle = None
        for locator in sel.MYWALLET_SHOW_SAVED_TOKENS_SELECTORS:
            try:
                toggle = WebDriverWait(self.driver, 15).until(
                    EC.element_to_be_clickable(locator)
                )
                break
            except TimeoutException:
                continue
        if toggle is None:
            raise TimeoutException(
                "Saved identifiers expand control (MyWallet_Btn_ShowDetails) not found"
            )

        self.driver.execute_script(
            "arguments[0].scrollIntoView({block: 'center'});", toggle
        )
        random_delay(0.4, 0.9)

        expanded = (toggle.get_attribute("aria-expanded") or "").lower() == "true"
        if not expanded:
            try:
                panels = self.driver.find_elements(*sel.MYWALLET_SAVED_TOKENS_COLLAPSE)
                expanded = any(
                    "show" in (panel.get_attribute("class") or "")
                    for panel in panels
                )
            except Exception:
                pass

        if not expanded:
            try:
                toggle.click()
            except Exception:
                self.driver.execute_script("arguments[0].click();", toggle)
            random_delay(0.6, 1.2)

        try:
            WebDriverWait(self.driver, self.timeout).until(
                EC.visibility_of_element_located(sel.MYWALLET_TOKENS_LIST)
            )
        except TimeoutException:
            WebDriverWait(self.driver, self.timeout).until(
                EC.visibility_of_element_located(sel.MYWALLET_TOKEN_CHECKBOX)
            )
        print("  → saved identifiers panel open")

    def wait_for_mywallet_tokens(self) -> None:
        """Wait for the MyWallet page (automated login if needed)."""
        locators = [
            EC.presence_of_element_located(loc)
            for loc in (
                *sel.MYWALLET_SHOW_SAVED_TOKENS_SELECTORS,
                sel.SAVED_TOKENS_HEADING,
                sel.MYWALLET_TOKENS_LIST,
                sel.MYWALLET_TOKEN_CHECKBOX,
                sel.COMBINE_DASHBOARD,
            )
        ]

        print(f"  → waiting up to {config.LOGIN_WAIT_TIMEOUT}s for MyWallet …")
        try:
            WebDriverWait(self.driver, config.LOGIN_WAIT_TIMEOUT).until(
                EC.any_of(*locators)
            )
            print("  → MyWallet ready")
            return
        except TimeoutException:
            pass

        if self._is_challenge_page():
            print("  → challenge still visible, retrying login …")
            self._handle_challenge()

        print(
            f"  → waiting up to {config.MANUAL_LOGIN_WAIT_TIMEOUT}s "
            f"for MyWallet …"
        )
        try:
            WebDriverWait(self.driver, config.MANUAL_LOGIN_WAIT_TIMEOUT).until(
                EC.any_of(*locators)
            )
            print("  → MyWallet ready")
        except TimeoutException:
            raise TimeoutException(
                "MyWallet page did not load within timeout. "
                "Check the browser and retry."
            ) from None

    def wait_for_redemption_page(self) -> None:
        """Wait for the redemption page to appear.

        Polls automatically — no terminal input required. If a challenge
        page is still visible after the first wait, credentials may already
        have been submitted and we just keep polling until redirect completes.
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

        if self._is_challenge_page():
            print("  → challenge still visible, retrying login …")
            self._handle_challenge()

        print(
            f"  → waiting up to {config.MANUAL_LOGIN_WAIT_TIMEOUT}s "
            f"for card selection page …"
        )
        try:
            WebDriverWait(self.driver, config.MANUAL_LOGIN_WAIT_TIMEOUT).until(
                EC.any_of(*redemption_locators)
            )
            print(f"  → card selection page ready")
        except TimeoutException:
            raise TimeoutException(
                "Redemption page did not appear within timeout. "
                "Check the browser and retry."
            )

    def click_save_for_later(self) -> None:
        self._ensure_not_combine_ui()
        random_delay(0.8, 1.5)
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
        random_delay(0.5, 1.0)
        for locator in (sel.SUCCESS_SAVE_FOR_LATER, sel.SUCCESS_HEADING):
            try:
                els = self.driver.find_elements(*locator)
                if any(e.is_displayed() for e in els):
                    return True
            except Exception:
                continue
        return False

    def scroll_agreement_to_bottom(self) -> None:
        random_delay(0.8, 1.5)
        self._click_first(sel.SCROLL_SELECTORS, "Scroll to bottom")
        random_delay(0.5, 1.0)

    def accept_terms(self) -> None:
        self._click_first(sel.ACCEPT_TERMS_SELECTORS, "Accept terms")
        random_delay(0.5, 1.0)

    def confirm_redemption(self) -> None:
        """Click Confirm on the Review and Confirm page."""
        self._click_first(sel.CONFIRM_SELECTORS, "Confirm")
        random_delay(1.0, 2.0)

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
