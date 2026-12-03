"""Project-wide settings for GrowthPath."""

import os
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

PACKAGE_DIR = Path(__file__).resolve().parent
DATA_DIR = PACKAGE_DIR / "data"
LIBRARY_DIR = DATA_DIR / "library"
OUTPUT_DIR = PACKAGE_DIR / "output"
STATE_FILE = PACKAGE_DIR / ".state.json"
ENV_FILE = PACKAGE_DIR / ".env"

AS_OF_DATE = date(2026, 12, 3)
EXPIRY_WINDOW_DAYS = 60
HORIZON_DAYS = 90
BUDGET_SHARE = 0.10
DEFAULT_WORK_HOURS_PER_WEEK = 40

_ENV_KEYS = (
    "PROJECT_CONNECTION_STRING",
    "MODEL_DEPLOYMENT_NAME",
    "COMPOSER_MODEL_DEPLOYMENT_NAME",
    "APPLICATIONINSIGHTS_CONNECTION_STRING",
    "AZURE_EXPERIMENTAL_ENABLE_GENAI_TRACING",
    "OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT",
)


def settings() -> dict:
    """Load growthpath/.env (if present) and return the settings the code needs."""
    load_dotenv(ENV_FILE)
    return {key: os.getenv(key) for key in _ENV_KEYS}
