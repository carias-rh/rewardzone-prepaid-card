"""Human-like behavior injection to boost reCAPTCHA v3 score."""

import random
import time

from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.remote.webdriver import WebDriver

from . import config


def random_delay(low: float | None = None, high: float | None = None) -> None:
    lo = low if low is not None else config.HUMAN_DELAY_MIN
    hi = high if high is not None else config.HUMAN_DELAY_MAX
    time.sleep(random.uniform(lo, hi))


def random_mouse_movement(driver: WebDriver, steps: int = 3) -> None:
    """Move mouse to random viewport positions to generate interaction events."""
    viewport_width = driver.execute_script("return window.innerWidth") or 1200
    viewport_height = driver.execute_script("return window.innerHeight") or 800

    actions = ActionChains(driver)
    for _ in range(steps):
        x = random.randint(100, viewport_width - 100)
        y = random.randint(100, viewport_height - 100)
        actions.move_by_offset(
            x - viewport_width // 2, y - viewport_height // 2
        )
        actions.pause(random.uniform(0.1, 1.4))

    try:
        actions.perform()
    except Exception:
        pass


def random_scroll(driver: WebDriver) -> None:
    """Scroll down and up slightly, like a human scanning the page."""
    scroll_amount = random.randint(100, 400)
    driver.execute_script(f"window.scrollBy(0, {scroll_amount})")
    time.sleep(random.uniform(0.3, 0.8))
    driver.execute_script(f"window.scrollBy(0, {-scroll_amount // 2})")


def human_type(element, text: str) -> None:
    """Type text character by character with variable delays."""
    for char in text:
        element.send_keys(char)
        time.sleep(random.uniform(0.05, 0.18))


def warm_up_page(driver: WebDriver) -> None:
    """Perform a burst of human-like activity to seed reCAPTCHA v3 scoring.

    Call this after page load but before triggering any protected action.
    """
    random_delay(1.0, 2.0)
    random_mouse_movement(driver, steps=random.randint(2, 5))
    random_delay(0.5, 1.0)
    random_scroll(driver)
    random_delay(0.5, 1.5)
    random_mouse_movement(driver, steps=random.randint(1, 3))
