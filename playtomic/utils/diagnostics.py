from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree

from appium.webdriver.webdriver import WebDriver


LOGGER = logging.getLogger(__name__)


def capture_screen_diagnostic(driver: WebDriver, output_dir: Path, label: str) -> Path:
    """Persist the observable UI state for selector discovery and failed navigation."""
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    directory = output_dir / f"{timestamp}_{label}"
    directory.mkdir(parents=True, exist_ok=True)

    page_source = driver.page_source
    (directory / "page_source.xml").write_text(page_source, encoding="utf-8")
    driver.get_screenshot_as_file(str(directory / "screenshot.png"))

    root = ElementTree.fromstring(page_source)
    visible_texts: list[str] = []
    clickable_elements: list[dict[str, str]] = []
    for node in root.iter():
        text = node.attrib.get("text", "").strip()
        content_desc = node.attrib.get("content-desc", "").strip()
        if text:
            visible_texts.append(text)
        if node.attrib.get("clickable") == "true":
            clickable_elements.append(
                {
                    "class": node.attrib.get("class", ""),
                    "text": text,
                    "content_desc": content_desc,
                    "resource_id": node.attrib.get("resource-id", ""),
                    "bounds": node.attrib.get("bounds", ""),
                    "enabled": node.attrib.get("enabled", ""),
                }
            )

    (directory / "visible_texts.txt").write_text("\n".join(visible_texts), encoding="utf-8")
    (directory / "clickable_elements.json").write_text(
        json.dumps(clickable_elements, indent=2, ensure_ascii=True), encoding="utf-8"
    )
    LOGGER.info("Saved diagnostic at %s", directory)
    return directory