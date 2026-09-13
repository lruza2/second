from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

from appium.webdriver.common.appiumby import AppiumBy
from appium.webdriver.webdriver import WebDriver
from selenium.common.exceptions import StaleElementReferenceException
from selenium.webdriver.support import expected_conditions as conditions
from selenium.webdriver.support.ui import WebDriverWait

from playtomic.config import settings


Result = TypeVar("Result")


def click_text(driver: WebDriver, text: str) -> None:
    locator = (AppiumBy.XPATH, f"//*[normalize-space(@text)={_xpath_literal(text)}]")
    WebDriverWait(driver, settings.wait_seconds, ignored_exceptions=(StaleElementReferenceException,)).until(
        conditions.element_to_be_clickable(locator)
    ).click()


def wait_for_text(driver: WebDriver, text: str) -> None:
    WebDriverWait(driver, settings.wait_seconds).until(
        lambda active_driver: text in active_driver.page_source
    )


def retry(action: Callable[[], Result], attempts: int = 3) -> Result:
    last_error: Exception | None = None
    for _ in range(attempts):
        try:
            return action()
        except (StaleElementReferenceException,):
            last_error = None
    raise RuntimeError("UI action failed after retries") from last_error


def _xpath_literal(value: str) -> str:
    if "'" not in value:
        return f"'{value}'"
    return 'concat(' + ', "\'", '.join(f"'{part}'" for part in value.split("'")) + ')'