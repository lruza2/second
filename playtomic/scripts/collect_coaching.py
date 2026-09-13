from __future__ import annotations

import argparse
import logging

from playtomic.collectors.coaching import CoachingCollector
from playtomic.config import settings
from playtomic.driver import create_driver
from playtomic.storage.database import CoachingDatabase
from playtomic.utils.diagnostics import capture_screen_diagnostic


def main() -> None:
    parser = argparse.ArgumentParser(description="Collect Playtomic private coaching offers visible in the app.")
    parser.add_argument("--weeks", type=int, default=4, choices=range(1, 7), metavar="1-6")
    parser.add_argument("--private-only", action="store_true", help="Kept for scheduled-command compatibility.")
    parser.add_argument("--export-dir", default=str(settings.diagnostics_dir.parent / "exports"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    database = CoachingDatabase(settings.database_path)
    database.initialize()
    driver = create_driver()
    try:
        records = CoachingCollector(driver).collect_private_offers()
        inserted, history_rows = database.save(records)
        json_path, csv_path = database.export(__import__("pathlib").Path(args.export_dir))
        logging.info("Saved %d new records and %d history observations", inserted, history_rows)
        print(f"Collected {len(records)} private offers. Requested look-ahead: {args.weeks} weeks.")
        print(f"SQLite: {settings.database_path}")
        print(f"JSON: {json_path}")
        print(f"CSV: {csv_path}")
    except Exception:
        diagnostic = capture_screen_diagnostic(driver, settings.diagnostics_dir, "collect_failure")
        logging.exception("Collection failed; diagnostic saved at %s", diagnostic)
        raise
    finally:
        driver.quit()


if __name__ == "__main__":
    main()