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


def random_mouse_movement(
    driver: WebDriver, steps: int = 3, *, slow: bool = False
) -> None:
    """Move mouse to random viewport positions to generate interaction events."""
    viewport_width = driver.execute_script("return window.innerWidth") or 1200
    viewport_height = driver.execute_script("return window.innerHeight") or 800
    pause = (0.18, 0.7) if slow else (0.04, 0.16)

    actions = ActionChains(driver)
    for _ in range(steps):
        x = random.randint(80, max(120, viewport_width - 80))
        y = random.randint(80, max(120, viewport_height - 80))
        actions.move_by_offset(
            x - viewport_width // 2, y - viewport_height // 2
        )
        actions.pause(random.uniform(*pause))

    try:
        actions.perform()
    except Exception:
        pass


def random_scroll(driver: WebDriver) -> None:
    """Scroll down and up slightly, like a human scanning the page."""
    scroll_amount = random.randint(80, 220)
    driver.execute_script(f"window.scrollBy(0, {scroll_amount})")
    time.sleep(random.uniform(0.12, 0.28))
    driver.execute_script(f"window.scrollBy(0, {-scroll_amount // 2})")


def human_type(element, text: str, *, slow: bool = False) -> None:
    """Type text character by character with variable delays."""
    lo, hi = (0.09, 0.32) if slow else (0.025, 0.08)
    for char in text:
        element.send_keys(char)
        time.sleep(random.uniform(lo, hi))
        if slow and random.random() < 0.1:
            time.sleep(random.uniform(0.35, 0.9))


def warm_up_page(driver: WebDriver, *, light: bool = False) -> None:
    """Seed reCAPTCHA v3 with short mouse/scroll activity.

    Full warm-up is for login/challenge pages. Light warm-up is enough once
    the session is already trusted.
    """
    if light:
        random_mouse_movement(driver, steps=1)
        random_delay(0.12, 0.28)
        return
    random_delay(1.0, 2.2)
    random_mouse_movement(driver, steps=4, slow=True)
    random_scroll(driver)
    time.sleep(random.uniform(0.4, 0.9))
    random_mouse_movement(driver, steps=2, slow=True)
