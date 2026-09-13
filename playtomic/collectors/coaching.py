from __future__ import annotations

import logging
from datetime import datetime, timezone

from appium.webdriver.webdriver import WebDriver

from playtomic.parsers.coaching import parse_private_class_cards
from playtomic.storage.models import CoachingRecord
from playtomic.utils.ui import click_text, wait_for_text


LOGGER = logging.getLogger(__name__)


class CoachingCollector:
    """Reads coaching offers exposed by the app. It never selects a booking action."""

    def __init__(self, driver: WebDriver) -> None:
        self.driver = driver

    def navigate_to_private_classes(self) -> None:
        if "Book private class" in self.driver.page_source:
            self.driver.back()
            wait_for_text(self.driver, "Classes")
        if "Private classes" not in self.driver.page_source:
            if "Classes" not in self.driver.page_source:
                self._navigate_to_learn()
            if "Private classes" not in self.driver.page_source:
                click_text(self.driver, "Clinics")
                wait_for_text(self.driver, "Activity type")
                click_text(self.driver, "Private classes")
                click_text(self.driver, "Apply filters")
        wait_for_text(self.driver, "Private classes")
        LOGGER.info("Opened Learn > Private classes")

    def collect_private_offers(self) -> list[CoachingRecord]:
        self.navigate_to_private_classes()
        records_by_key: dict[str, CoachingRecord] = {}
        for scroll_index in range(12):
            records = parse_private_class_cards(
                self.driver.page_source,
                collected_at=datetime.now(timezone.utc),
            )
            records_by_key.update({record.dedupe_key: record for record in records})
            LOGGER.info("List pass %d found %d cards", scroll_index + 1, len(records))
            if not self._scroll_list():
                break
        LOGGER.info("Found %d unique private-class cards", len(records_by_key))
        return list(records_by_key.values())

    def _navigate_to_learn(self) -> None:
        for _ in range(3):
            if "Learn" in self.driver.page_source:
                break
            self.driver.back()
            wait_for_text(self.driver, "Learn")
        click_text(self.driver, "Learn")
        wait_for_text(self.driver, "Classes")
        LOGGER.info("Opened Learn")

    def _scroll_list(self) -> bool:
        before = self.driver.page_source
        self.driver.execute_script(
            "mobile: scrollGesture",
            {"left": 42, "top": 752, "width": 996, "height": 1300, "direction": "down", "percent": 0.8},
        )
        return self.driver.page_source != before