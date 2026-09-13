from __future__ import annotations

from appium import webdriver
from appium.options.android import UiAutomator2Options
from appium.webdriver.webdriver import WebDriver

from .config import settings


def create_driver() -> WebDriver:
    options = UiAutomator2Options()
    options.platform_name = "Android"
    options.automation_name = "UiAutomator2"
    options.device_name = settings.device_name
    options.app_package = settings.app_package
    options.no_reset = True
    options.full_reset = False
    options.new_command_timeout = 120
    return webdriver.Remote(settings.appium_url, options=options)