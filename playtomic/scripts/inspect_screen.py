from __future__ import annotations

import argparse
import logging

from playtomic.config import settings
from playtomic.driver import create_driver
from playtomic.utils.diagnostics import capture_screen_diagnostic


def main() -> None:
    parser = argparse.ArgumentParser(description="Save Playtomic's current observable UI.")
    parser.add_argument("--label", default="manual", help="Short label used in the output directory")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    driver = create_driver()
    try:
        directory = capture_screen_diagnostic(driver, settings.diagnostics_dir, args.label)
        print(f"Diagnostic saved: {directory}")
    finally:
        driver.quit()


if __name__ == "__main__":
    main()