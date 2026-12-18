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
        self.wait = WebDriverWait(self.driver, self.timeout, poll_frequency=0.2)
        self._cookies_dismissed = False
        self._session_trusted = False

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
        self.accept_vault_cookies()
        self._wait_for_token_landing()

        dead = self._token_dead_reason()
        if dead:
            raise TokenAlreadyUsedError(f"Token {token}: {dead}")

        if self._is_challenge_page():
            print(f"  → challenge/login page detected, handling …")
            self._handle_challenge()
        elif not self._session_trusted:
            warm_up_page(self.driver, light=True)

        print(f"  → waiting for redemption page …")
        self.wait_for_redemption_page()
        self._session_trusted = True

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
            raise RuntimeError("Refusing combine URL (virtual card fee applies there)")

    def _wait_for_token_landing(self) -> None:
        """Wait briefly for redemption, login form, or a dead-token message."""
        from selenium.webdriver.common.by import By

        try:
            WebDriverWait(self.driver, 8, poll_frequency=0.2).until(
                EC.any_of(
                    EC.presence_of_element_located(sel.TOKEN_EXPIRED_MSG),
                    EC.presence_of_element_located(sel.TOKEN_EXPIRED_MODULE),
                    EC.presence_of_element_located(sel.TOKEN_ALREADY_USED),
                    EC.presence_of_element_located(sel.SAVE_FOR_LATER),
                    EC.presence_of_element_located(sel.REDEMPTION_OPTIONS_HEADING),
                    EC.presence_of_element_located(
                        (By.CSS_SELECTOR, "input[type='password']")
                    ),
                )
            )
        except TimeoutException:
            pass

    def _token_dead_reason(self) -> str | None:
        """Return a short reason if this token is expired or already claimed."""
        try:
            for locator in (sel.TOKEN_EXPIRED_MSG, sel.TOKEN_ALREADY_USED):
                for el in self.driver.find_elements(*locator):
                    text = (el.text or "").strip()
                    if not text:
                        continue
                    lower = text.lower()
                    if any(p in lower for p in sel.TOKEN_DEAD_PHRASES):
                        return text.split("\n")[0][:120]
            source = self.driver.page_source.lower()
            for phrase in sel.TOKEN_DEAD_PHRASES:
                if phrase in source:
                    return phrase
        except Exception:
            pass
        return None

    def _is_token_already_used(self) -> bool:
        return self._token_dead_reason() is not None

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

        dead = self._token_dead_reason()
        if dead:
            raise TokenAlreadyUsedError(dead)

        warm_up_page(self.driver)
        random_delay(0.8, 1.6)
        random_mouse_movement(self.driver, steps=3, slow=True)

        dead = self._token_dead_reason()
        if dead:
            raise TokenAlreadyUsedError(dead)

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
                random_mouse_movement(self.driver, steps=1, slow=True)
                user_field.click()
                random_delay(0.5, 1.1)
                user_field.clear()
                random_delay(0.25, 0.55)
                human_type(user_field, config.VAULT_USERNAME, slow=True)
                random_delay(0.7, 1.5)

            pwd_field = password_fields[0]
            random_mouse_movement(self.driver, steps=1, slow=True)
            pwd_field.click()
            random_delay(0.45, 1.0)
            pwd_field.clear()
            random_delay(0.2, 0.5)
            human_type(pwd_field, config.VAULT_PASSWORD, slow=True)

            random_delay(0.9, 1.8)
            random_mouse_movement(self.driver, steps=2, slow=True)

            submit_btns = self.driver.find_elements(
                By.CSS_SELECTOR,
                "button[type='submit'], input[type='submit'], "
                "button:not([type='button'])"
            )
            if submit_btns:
                random_delay(0.5, 1.2)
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
                random_delay(0.12, 0.28)
                el.click()
                logger.debug("Clicked %s via %s", step_name, locator)
                return
            except Exception as e:
                last_err = e
        raise TimeoutException(f"{step_name}: no clickable element") from last_err

    def accept_vault_cookies(self) -> None:
        if self._cookies_dismissed:
            return
        for locator in sel.COOKIE_SELECTORS:
            try:
                for el in self.driver.find_elements(*locator):
                    if not el.is_displayed():
                        continue
                    el.click()
                    logger.debug("Accepted cookies")
                    self._cookies_dismissed = True
                    random_delay(0.15, 0.3)
                    return
            except Exception:
                continue
        self._cookies_dismissed = True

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
        random_delay(0.4, 0.8)
        self.accept_vault_cookies()
        if self._is_challenge_page():
            warm_up_page(self.driver)
        else:
            warm_up_page(self.driver, light=True)
            self._session_trusted = True
        logger.info("Session warm-up complete")

    def ensure_vault_login(self, return_url: str | None = None) -> None:
        """Run cookie warm-up and automated login if a challenge page is shown."""
        if not self._is_challenge_page():
            return
        print("  → challenge/login page detected, handling …")
        self._handle_challenge()
        if return_url and return_url.lower() not in (self.driver.current_url or "").lower():
            print(f"  → returning to {return_url}")
            self.driver.get(return_url)
            self.accept_vault_cookies()

    def expand_mywallet_saved_tokens(self) -> None:
        """Open the saved-identifiers collapse panel before selecting checkboxes."""
        print("  → expanding saved identifiers …")
        toggle = None
        for locator in sel.MYWALLET_SHOW_SAVED_TOKENS_SELECTORS:
            try:
                toggle = WebDriverWait(self.driver, 8, poll_frequency=0.2).until(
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
            random_delay(0.2, 0.4)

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
            WebDriverWait(
                self.driver, config.LOGIN_WAIT_TIMEOUT, poll_frequency=0.2
            ).until(EC.any_of(*locators))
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
        redemption_locs = (
            sel.SAVE_FOR_LATER,
            sel.REDEMPTION_OPTIONS_HEADING,
            sel.SAVE_FOR_LATER_OPTION,
        )

        def _ready_or_dead(_driver):
            reason = self._token_dead_reason()
            if reason:
                return ("dead", reason)
            for loc in redemption_locs:
                try:
                    if self.driver.find_elements(*loc):
                        return ("ready", None)
                except Exception:
                    continue
            return False

        print(f"  → waiting up to {config.LOGIN_WAIT_TIMEOUT}s for card selection page …")
        try:
            state, reason = WebDriverWait(
                self.driver, config.LOGIN_WAIT_TIMEOUT, poll_frequency=0.2
            ).until(_ready_or_dead)
        except TimeoutException:
            state, reason = False, None

        if state == "dead":
            raise TokenAlreadyUsedError(reason or "token expired or already used")
        if state == "ready":
            print("  → card selection page ready")
            return

        if self._is_challenge_page() and not self._token_dead_reason():
            print("  → challenge still visible, retrying login …")
            self._handle_challenge()
            dead = self._token_dead_reason()
            if dead:
                raise TokenAlreadyUsedError(dead)

        print(
            f"  → waiting up to {config.MANUAL_LOGIN_WAIT_TIMEOUT}s "
            f"for card selection page …"
        )
        try:
            state, reason = WebDriverWait(
                self.driver, config.MANUAL_LOGIN_WAIT_TIMEOUT, poll_frequency=0.2
            ).until(_ready_or_dead)
        except TimeoutException:
            raise TimeoutException(
                "Redemption page did not appear within timeout. "
                "Check the browser and retry."
            ) from None
        if state == "dead":
            raise TokenAlreadyUsedError(reason or "token expired or already used")
        print("  → card selection page ready")

    def click_save_for_later(self) -> None:
        self._ensure_not_combine_ui()
        self._click_first(sel.SAVE_FOR_LATER_SELECTORS, "Save for Later")

    def _ensure_not_combine_ui(self) -> None:
        try:
            els = self.driver.find_elements(*sel.COMBINE_DASHBOARD)
            if els and any(e.is_displayed() for e in els):
                raise RuntimeError(
                    "Combine tokens UI detected — aborting (use select_tokens.py)"
                )
        except RuntimeError:
            raise
        except Exception:
            pass

    def _is_success_page(self) -> bool:
        try:
            WebDriverWait(self.driver, 2, poll_frequency=0.15).until(
                EC.any_of(
                    EC.presence_of_element_located(sel.SUCCESS_SAVE_FOR_LATER),
                    EC.presence_of_element_located(sel.SUCCESS_HEADING),
                    EC.element_to_be_clickable(sel.CONFIRM),
                )
            )
        except TimeoutException:
            pass
        for locator in (sel.SUCCESS_SAVE_FOR_LATER, sel.SUCCESS_HEADING):
            try:
                els = self.driver.find_elements(*locator)
                if any(e.is_displayed() for e in els):
                    return True
            except Exception:
                continue
        return False

    def scroll_agreement_to_bottom(self) -> None:
        self._click_first(sel.SCROLL_SELECTORS, "Scroll to bottom")

    def accept_terms(self) -> None:
        self._click_first(sel.ACCEPT_TERMS_SELECTORS, "Accept terms")

    def confirm_redemption(self) -> None:
        """Click Confirm on the Review and Confirm page."""
        self._click_first(sel.CONFIRM_SELECTORS, "Confirm")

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
