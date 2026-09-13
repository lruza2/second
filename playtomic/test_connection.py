from appium import webdriver
from appium.options.android import UiAutomator2Options

options = UiAutomator2Options()
options.platform_name = "Android"
options.automation_name = "UiAutomator2"
options.device_name = "emulator-5554"
options.app_package = "com.playtomic"
options.no_reset = True
options.full_reset = False

driver = webdriver.Remote(
    "http://127.0.0.1:4723",
    options=options,
)

print("Conectado ao Playtomic")
print(driver.page_source)

driver.quit()