from __future__ import annotations

import hashlib
import re
from datetime import datetime
from decimal import Decimal
from xml.etree import ElementTree

from playtomic.storage.models import CoachingRecord


PRICE_PATTERN = re.compile(r"(?P<currency>[£$€])\s?(?P<amount>\d+(?:[.,]\d{1,2})?)")
DURATION_PATTERN = re.compile(r"(?P<minutes>\d+)(?:\s*,\s*\d+)*\s*min", re.IGNORECASE)


def parse_private_class_cards(page_source: str, collected_at: datetime) -> list[CoachingRecord]:
    root = ElementTree.fromstring(page_source)
    records: list[CoachingRecord] = []
    for node in root.iter():
        if node.attrib.get("clickable") != "true":
            continue
        texts = _descendant_texts(node)
        if not texts or texts[0].casefold() != "private class":
            continue
        record = _record_from_card(texts, collected_at)
        if record:
            records.append(record)
    return records


def _record_from_card(texts: list[str], collected_at: datetime) -> CoachingRecord | None:
    coach_index = _index_of(texts, "Coach")
    if coach_index is None or coach_index + 1 >= len(texts):
        return None
    coach = texts[coach_index + 1]
    duration = _first_duration(texts)
    price, currency = _first_price(texts)
    venue, location_text = _venue_and_location(texts, coach_index + 2)
    activity = texts[1] if len(texts) > 1 else None
    raw_text = "\n".join(texts)
    dedupe_fields = (venue, coach, activity, "private_class", duration, location_text)
    dedupe_key = hashlib.sha256("|".join(str(item or "") for item in dedupe_fields).encode()).hexdigest()
    return CoachingRecord(
        venue=venue,
        coach=coach,
        activity=activity,
        session_type="private_class",
        date=None,
        start_time=None,
        duration_minutes=duration,
        price=price,
        currency=currency,
        spots_available=None,
        level=None,
        location_text=location_text,
        availability_status="offer_available",
        collected_at=collected_at,
        raw_text=raw_text,
        dedupe_key=dedupe_key,
        booking_reference=None,
    )


def _descendant_texts(node: ElementTree.Element) -> list[str]:
    return [text.strip() for child in node.iter() if (text := child.attrib.get("text", "").strip())]


def _index_of(texts: list[str], value: str) -> int | None:
    for index, text in enumerate(texts):
        if text.casefold() == value.casefold():
            return index
    return None


def _first_duration(texts: list[str]) -> int | None:
    for text in texts:
        match = DURATION_PATTERN.fullmatch(text)
        if match:
            return int(match.group("minutes"))
    return None


def _first_price(texts: list[str]) -> tuple[Decimal | None, str | None]:
    for text in texts:
        match = PRICE_PATTERN.fullmatch(text)
        if match:
            amount = Decimal(match.group("amount").replace(",", "."))
            return amount, match.group("currency")
    return None, None


def _venue_and_location(texts: list[str], start_index: int) -> tuple[str | None, str | None]:
    for index in range(start_index, len(texts) - 1):
        if re.search(r"\d+\s*(mi|km)\b", texts[index + 1], re.IGNORECASE):
            return texts[index], texts[index + 1]
    return None, None