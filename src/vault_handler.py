"""Selenium automation for My Payment Vault Save for Later flow."""

import logging
import random
import time
from pathlib import Path

from selenium import webdriver
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from . import config
from . import selectors as sel
from .email_fetcher import fetch_latest_verification_code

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
        self._guard_no_combine_page(vault_url)
        self.driver.get(vault_url)
        time.sleep(1)
        self.accept_vault_cookies()
        self.complete_token_login(vault_url)
        self.click_save_for_later()
        if self._is_success_page():
            logger.info("Vault flow completed (no terms step) for %s", _short_token(vault_url))
            return True
        self.confirm_redemption()
        if self._is_success_page():
            logger.info("Vault flow completed for %s", _short_token(vault_url))
            return True
        self.scroll_agreement_to_bottom()
        self.accept_terms()
        logger.info("Vault flow completed for %s", _short_token(vault_url))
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

    def _set_input_value(self, element: WebElement, value: str) -> None:
        self._human_type(element, value)

    def _human_type(self, element: WebElement, value: str) -> None:
        """Type value character-by-character with random delays to avoid reCAPTCHA detection."""
        self.driver.execute_script(
            "arguments[0].scrollIntoView({block: 'center'});", element
        )
        time.sleep(random.uniform(0.2, 0.5))
        actions = ActionChains(self.driver)
        actions.move_to_element(element).click().perform()
        time.sleep(random.uniform(0.1, 0.3))
        # Clear with Ctrl+A → Delete (avoids detectable element.clear())
        actions = ActionChains(self.driver)
        actions.key_down(Keys.CONTROL).send_keys("a").key_up(Keys.CONTROL)
        actions.send_keys(Keys.DELETE)
        actions.perform()
        time.sleep(random.uniform(0.1, 0.2))
        # Type character by character
        for ch in value:
            ActionChains(self.driver).send_keys(ch).perform()
            time.sleep(random.uniform(0.05, 0.18))
        # Verify — fall back to JS only for non-password fields (password read returns "")
        entered = element.get_attribute("value") or ""
        if entered and entered != value:
            logger.warning("Human-type mismatch, retrying with JS for non-sensitive field")
            self.driver.execute_script(
                "arguments[0].value = arguments[1];"
                "arguments[0].dispatchEvent(new Event('input', {bubbles: true}));"
                "arguments[0].dispatchEvent(new Event('change', {bubbles: true}));",
                element,
                value,
            )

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

    def complete_token_login(self, vault_url: str) -> None:
        """Token URL login: token entry, identity verify, or username/password."""
        token_id = vault_url.rstrip("/").split("/token/")[-1].split("?")[0]
        self._wait_for_page_ready()

        if self._is_identity_verification_page():
            self._complete_identity_verification()
            self._wait_for_page_ready()

        if self._is_on_redemption_page():
            return

        if self._is_token_login_page() and not self._token_already_added():
            self._submit_token(token_id)
            self._wait_for_page_ready()

        if self._is_identity_verification_page():
            self._complete_identity_verification()
            self._wait_for_page_ready()

        if self._is_on_redemption_page():
            return

        if self._token_already_added() or self._needs_username_login():
            self._login_with_credentials()
            # Only revisit the token URL if login didn't already land us somewhere useful
            if not self._is_on_redemption_page() and not self._is_saved_tokens_page():
                self._revisit_token_url(vault_url, token_id)

        if self._is_saved_tokens_page() and not self._is_on_redemption_page():
            self._open_redemption_from_saved_tokens(token_id)

    def _wait_for_page_ready(self) -> None:
        total = config.PAGE_READY_TIMEOUT * len(sel.PAGE_READY_SELECTORS)
        try:
            WebDriverWait(self.driver, total).until(
                EC.any_of(
                    *[EC.presence_of_element_located(loc) for loc in sel.PAGE_READY_SELECTORS]
                )
            )
        except TimeoutException:
            pass

    def _current_url(self) -> str:
        return (self.driver.current_url or "").lower()

    def _is_token_login_page(self) -> bool:
        return "tokenlogin" in self._current_url()

    def _is_identity_verification_page(self) -> bool:
        try:
            els = self.driver.find_elements(*sel.IDENTITY_VERIFY_HEADING)
            return any(e.is_displayed() for e in els)
        except Exception:
            return False

    def _is_on_redemption_page(self) -> bool:
        for locator in (
            sel.SAVE_FOR_LATER,
            sel.REDEMPTION_OPTIONS_HEADING,
            sel.SAVE_FOR_LATER_OPTION,
        ):
            try:
                els = self.driver.find_elements(*locator)
                if any(e.is_displayed() for e in els):
                    return True
            except Exception:
                continue
        return False

    def _is_saved_tokens_page(self) -> bool:
        try:
            els = self.driver.find_elements(*sel.SAVED_TOKENS_HEADING)
            return any(e.is_displayed() for e in els)
        except Exception:
            return False

    def _token_already_added(self) -> bool:
        try:
            els = self.driver.find_elements(*sel.TOKEN_ALREADY_ADDED)
            return any(e.is_displayed() for e in els)
        except Exception:
            return False

    def _submit_token(self, token_id: str) -> None:
        field = self.wait.until(EC.visibility_of_element_located(sel.TOKEN_INPUT))
        current = (field.get_attribute("value") or "").strip()
        if current.upper() != token_id.upper():
            self._set_input_value(field, token_id)
        self._click_first(sel.CONTINUE_SELECTORS, "Token Continue")

    def _needs_username_login(self) -> bool:
        url = self._current_url()
        if "/login" in url and "tokenlogin" not in url:
            return True
        return self._visible_username_login_form()

    def _visible_username_login_form(self) -> bool:
        try:
            user = self.driver.find_element(*sel.USERNAME_INPUT)
            pwd = self.driver.find_element(*sel.PASSWORD_INPUT)
            return user.is_displayed() and pwd.is_displayed()
        except Exception:
            return False

    def _login_with_credentials(self) -> None:
        if not config.VAULT_USERNAME:
            self._prompt_for_manual_login(
                "Complete vault login in the browser, then press Enter."
            )
            return
        try:
            short = WebDriverWait(self.driver, min(self.timeout, 10))
            if self._is_token_login_page():
                tab = short.until(EC.element_to_be_clickable(sel.USERNAME_TAB))
                tab.click()
                time.sleep(0.3)
            pwd = short.until(EC.visibility_of_element_located(sel.PASSWORD_INPUT))
            self._human_type(pwd, config.VAULT_PASSWORD)
            self._prompt_for_manual_login(
                "Password entered. Click Continue, "
                "then press Enter here once you are past login."
            )
            self._wait_for_login_completion()
        except TimeoutException as e:
            self._prompt_for_manual_login(
                "Login form not found. Complete login manually, then press Enter."
            )
            raise e

    def _report_password_fill(self, pwd_field: WebElement) -> None:
        entered = pwd_field.get_attribute("value") or ""
        expected = config.VAULT_PASSWORD
        match = entered == expected
        print(
            f">>> Password fill: {len(entered)} chars entered"
            f" (expected {len(expected)}, match={match})"
        )
        if not match:
            logger.warning(
                "Password field value mismatch (len %d vs expected %d)",
                len(entered),
                len(expected),
            )
        self._reveal_password_field()

    def _reveal_password_field(self) -> None:
        try:
            show = WebDriverWait(self.driver, 2).until(
                EC.element_to_be_clickable(sel.SHOW_PASSWORD)
            )
            show.click()
            logger.debug("Clicked show password toggle")
        except TimeoutException:
            logger.debug("Show password toggle (#showpwd) not found")

    def _is_login_challenge_visible(self) -> bool:
        if self._is_login_challenge_failed():
            return True
        try:
            els = self.driver.find_elements(*sel.BOT_CHECK_LOADING)
            if any(e.is_displayed() for e in els):
                return True
        except Exception:
            pass
        try:
            els = self.driver.find_elements(*sel.LOGIN_CHALLENGE)
            return any(e.is_displayed() for e in els)
        except Exception:
            return False

    def _is_login_challenge_failed(self) -> bool:
        try:
            els = self.driver.find_elements(*sel.LOGIN_CHALLENGE_ERROR)
            return any(e.is_displayed() for e in els)
        except Exception:
            return False

    def _wait_for_recaptcha_ready(self) -> None:
        """Give invisible reCAPTCHA Enterprise time to bind to the form."""
        try:
            WebDriverWait(self.driver, 4).until(
                lambda d: d.execute_script(
                    "return typeof grecaptcha !== 'undefined'"
                    " && !!(grecaptcha.enterprise || grecaptcha.ready);"
                )
            )
            logger.debug("reCAPTCHA Enterprise ready")
        except TimeoutException:
            logger.debug("reCAPTCHA not detected, continuing")

    def _wait_for_bot_check(self) -> None:
        """Wait for the loading spinner shown during reCAPTCHA evaluation."""
        short = WebDriverWait(self.driver, 5)
        try:
            short.until(EC.visibility_of_element_located(sel.BOT_CHECK_LOADING))
            logger.info("reCAPTCHA bot check in progress (loading spinner)...")
        except TimeoutException:
            return
        try:
            WebDriverWait(self.driver, config.BOT_CHECK_TIMEOUT).until(
                EC.invisibility_of_element_located(sel.BOT_CHECK_LOADING)
            )
            logger.info("Bot check spinner cleared")
        except TimeoutException:
            logger.warning(
                "Bot check still running after %ds", config.BOT_CHECK_TIMEOUT
            )

    def _wait_for_login_completion(self) -> None:
        if self._is_login_challenge_failed():
            self._prompt_for_manual_login(
                "reCAPTCHA blocked automated login (moving circle / challenge). "
                "Click Continue again manually or refresh and retry, then press Enter."
            )
            return
        if self._is_login_challenge_visible():
            self._wait_for_bot_check()
        short = WebDriverWait(self.driver, min(self.timeout, 10))
        if self._is_login_challenge_failed():
            self._prompt_for_manual_login(
                "reCAPTCHA challenge failed. Complete login manually, then press Enter."
            )
            return
        try:
            short.until(
                lambda _: self._is_on_redemption_page()
                or self._is_saved_tokens_page()
                or self._is_identity_verification_page()
                or (
                    not self._visible_username_login_form()
                    and not self._is_login_challenge_visible()
                    and not self._is_login_challenge_failed()
                )
            )
        except TimeoutException:
            self._prompt_for_manual_login(
                "Login did not complete. Finish any reCAPTCHA challenge "
                "and click Continue, then press Enter."
            )

    def _complete_identity_verification(self) -> None:
        code = fetch_latest_verification_code()
        if not code:
            self._prompt_for_manual_login(
                "Complete identity verification in the browser, then press Enter."
            )
            return
        field = self.wait.until(
            EC.visibility_of_element_located(sel.VERIFICATION_CODE_INPUT)
        )
        self._set_input_value(field, code)
        self._click_first((sel.VERIFY_BUTTON,), "Verify")
        time.sleep(2)

    def _revisit_token_url(self, vault_url: str, token_id: str) -> None:
        self.driver.get(vault_url)
        time.sleep(2)
        self.accept_vault_cookies()
        self._wait_for_page_ready()

        if self._is_on_redemption_page():
            return

        if self._is_identity_verification_page():
            self._complete_identity_verification()
            time.sleep(2)
            return

        if self._is_token_login_page():
            self._submit_token(token_id)
            time.sleep(2)
            self._wait_for_page_ready()
            if self._is_identity_verification_page():
                self._complete_identity_verification()

    def _open_redemption_from_saved_tokens(self, token_id: str) -> None:
        suffix = token_id[-8:]
        locators = (
            (
                By.XPATH,
                f"//*[contains(.,'{suffix}')]/ancestor::*[contains(@class,'token') or self::tr or self::li][1]"
                "//button[contains(.,'Program Details')]",
            ),
            sel.PROGRAM_DETAILS,
        )
        for locator in locators:
            try:
                btn = WebDriverWait(self.driver, 8).until(
                    EC.element_to_be_clickable(locator)
                )
                btn.click()
                time.sleep(2)
                if self._is_on_redemption_page():
                    return
            except TimeoutException:
                continue
        raise TimeoutException(
            "Saved Tokens dashboard: could not open redemption for token"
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
        if not self._is_saved_tokens_page():
            return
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
        time.sleep(1)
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
