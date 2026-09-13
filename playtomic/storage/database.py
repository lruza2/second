from __future__ import annotations

import csv
import hashlib
import json
import sqlite3
from contextlib import contextmanager
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from .models import CoachingRecord


class CoachingDatabase:
    def __init__(self, path: Path) -> None:
        self.path = path

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS coaching (
                    id INTEGER PRIMARY KEY,
                    source TEXT NOT NULL,
                    venue TEXT,
                    coach TEXT,
                    activity TEXT,
                    session_type TEXT NOT NULL,
                    date TEXT,
                    start_time TEXT,
                    duration_minutes INTEGER,
                    price TEXT,
                    currency TEXT,
                    spots_available INTEGER,
                    level TEXT,
                    location_text TEXT,
                    availability_status TEXT NOT NULL,
                    collected_at TEXT NOT NULL,
                    raw_text TEXT NOT NULL,
                    dedupe_key TEXT NOT NULL UNIQUE,
                    booking_reference TEXT
                );
                CREATE TABLE IF NOT EXISTS coaching_history (
                    id INTEGER PRIMARY KEY,
                    coaching_id INTEGER NOT NULL,
                    collected_at TEXT NOT NULL,
                    price TEXT,
                    currency TEXT,
                    spots_available INTEGER,
                    availability_status TEXT NOT NULL,
                    raw_text TEXT NOT NULL,
                    FOREIGN KEY(coaching_id) REFERENCES coaching(id)
                );
                """
            )
            self._migrate_dedupe_keys(connection)

    def save(self, records: Iterable[CoachingRecord]) -> tuple[int, int]:
        inserted = 0
        history_rows = 0
        with self._connection() as connection:
            for record in records:
                values = record.database_values()
                existing = connection.execute(
                    "SELECT id, price, currency, spots_available, availability_status FROM coaching WHERE dedupe_key = ?",
                    (record.dedupe_key,),
                ).fetchone()
                if existing is None:
                    columns = ", ".join(values)
                    placeholders = ", ".join(f":{column}" for column in values)
                    cursor = connection.execute(
                        f"INSERT INTO coaching ({columns}) VALUES ({placeholders})", values
                    )
                    coaching_id = cursor.lastrowid
                    inserted += 1
                    changed = True
                else:
                    coaching_id = existing["id"]
                    changed = any(
                        existing[field] != values[field]
                        for field in ("price", "currency", "spots_available", "availability_status")
                    )
                    connection.execute(
                        """UPDATE coaching SET
                        price = :price, currency = :currency, spots_available = :spots_available,
                        availability_status = :availability_status, collected_at = :collected_at,
                        raw_text = :raw_text, booking_reference = :booking_reference
                        WHERE id = :id""",
                        {"id": coaching_id, **values},
                    )
                if changed:
                    connection.execute(
                        """INSERT INTO coaching_history
                        (coaching_id, collected_at, price, currency, spots_available, availability_status, raw_text)
                        VALUES (?, ?, ?, ?, ?, ?, ?)""",
                        (
                            coaching_id,
                            values["collected_at"],
                            values["price"],
                            values["currency"],
                            values["spots_available"],
                            values["availability_status"],
                            values["raw_text"],
                        ),
                    )
                    history_rows += 1
        return inserted, history_rows

    def export(self, output_dir: Path) -> tuple[Path, Path]:
        output_dir.mkdir(parents=True, exist_ok=True)
        with self._connection() as connection:
            rows = [
                dict(row)
                for row in connection.execute("SELECT * FROM coaching ORDER BY date, start_time, venue, coach")
            ]
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        json_path = output_dir / f"coaching_{timestamp}.json"
        csv_path = output_dir / f"coaching_{timestamp}.csv"
        json_path.write_text(json.dumps(rows, indent=2, ensure_ascii=True), encoding="utf-8")
        with csv_path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=rows[0].keys() if rows else ["id"])
            writer.writeheader()
            writer.writerows(rows)
        return json_path, csv_path

    def _migrate_dedupe_keys(self, connection: sqlite3.Connection) -> None:
        rows = connection.execute("SELECT * FROM coaching ORDER BY id").fetchall()
        if not rows:
            return
        for row in rows:
            connection.execute("UPDATE coaching SET dedupe_key = ? WHERE id = ?", (f"legacy-{row['id']}", row["id"]))

        retained_ids: dict[str, int] = {}
        for row in rows:
            dedupe_key = _identity_key(row)
            prior_id = retained_ids.get(dedupe_key)
            if prior_id is None:
                retained_ids[dedupe_key] = row["id"]
                continue
            connection.execute("UPDATE coaching_history SET coaching_id = ? WHERE coaching_id = ?", (prior_id, row["id"]))
            connection.execute("DELETE FROM coaching WHERE id = ?", (row["id"],))
        for dedupe_key, coaching_id in retained_ids.items():
            connection.execute("UPDATE coaching SET dedupe_key = ? WHERE id = ?", (dedupe_key, coaching_id))

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        return connection

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = self._connect()
        try:
            with connection:
                yield connection
        finally:
            connection.close()


def _identity_key(row: sqlite3.Row) -> str:
    fields = ("venue", "coach", "activity", "session_type", "duration_minutes", "location_text")
    value = "|".join(str(row[field] or "") for field in fields)
    return hashlib.sha256(value.encode()).hexdigest()