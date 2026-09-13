from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from decimal import Decimal


@dataclass(frozen=True)
class CoachingRecord:
    venue: str | None
    coach: str | None
    activity: str | None
    session_type: str
    date: str | None
    start_time: str | None
    duration_minutes: int | None
    price: Decimal | None
    currency: str | None
    spots_available: int | None
    level: str | None
    location_text: str | None
    availability_status: str
    collected_at: datetime
    raw_text: str
    dedupe_key: str
    booking_reference: str | None
    source: str = "playtomic_android_ui"

    def database_values(self) -> dict[str, object]:
        values = asdict(self)
        values["price"] = str(self.price) if self.price is not None else None
        values["collected_at"] = self.collected_at.isoformat()
        return values