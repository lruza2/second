from appium import webdriver
from appium.options.android import UiAutomator2Options
from appium.webdriver.common.appiumby import AppiumBy

options = UiAutomator2Options()
options.platform_name = "Android"
options.automation_name = "UiAutomator2"
options.device_name = "emulator-5554"
options.app_package = "com.playtomic"
options.no_reset = True

driver = webdriver.Remote(
    "http://127.0.0.1:4723",
    options=options,
)

elements = driver.find_elements(
    AppiumBy.CLASS_NAME,
    "android.widget.TextView"
)

texts = []

for element in elements:
    text = element.text.strip()
    if text:
        texts.append(text)

print("\n=== TEXTOS VISIVEIS NO PLAYTOMIC ===\n")

for text in texts:
    print(text)

driver.quit()