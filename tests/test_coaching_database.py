from dataclasses import replace
from datetime import datetime, timezone
from decimal import Decimal
from tempfile import TemporaryDirectory
from unittest import TestCase

from playtomic.storage.database import CoachingDatabase
from playtomic.storage.models import CoachingRecord


class CoachingDatabaseTests(TestCase):
    def test_price_change_updates_current_record_and_keeps_history(self) -> None:
        with TemporaryDirectory() as directory:
            database = CoachingDatabase(__import__("pathlib").Path(directory) / "coaching.sqlite")
            database.initialize()
            original = _record(Decimal("175"))
            self.assertEqual(database.save([original]), (1, 1))
            self.assertEqual(database.save([replace(original, price=Decimal("185"))]), (0, 1))

            connection = database._connect()
            try:
                current = connection.execute("SELECT price FROM coaching").fetchone()
                history_count = connection.execute("SELECT COUNT(*) FROM coaching_history").fetchone()[0]
            finally:
                connection.close()
            self.assertEqual(current["price"], "185")
            self.assertEqual(history_count, 2)


def _record(price: Decimal) -> CoachingRecord:
    return CoachingRecord(
        venue="Padel Up",
        coach="Majed Yousif",
        activity="Padel",
        session_type="private_class",
        date=None,
        start_time=None,
        duration_minutes=60,
        price=price,
        currency="$",
        spots_available=None,
        level=None,
        location_text="25mi · Sterling",
        availability_status="offer_available",
        collected_at=datetime(2026, 9, 13, tzinfo=timezone.utc),
        raw_text="example",
        dedupe_key="stable-key",
        booking_reference=None,
    )