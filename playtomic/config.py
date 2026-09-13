from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parent.parent
PACKAGE_DIR = PROJECT_DIR / "playtomic"


@dataclass(frozen=True)
class Settings:
    appium_url: str = "http://127.0.0.1:4723"
    device_name: str = "emulator-5554"
    app_package: str = "com.playtomic"
    diagnostics_dir: Path = PACKAGE_DIR / "data" / "diagnostics"
    database_path: Path = PACKAGE_DIR / "data" / "playtomic.sqlite"
    wait_seconds: int = 12


settings = Settings()