"""Configuration constants for the viral video tracking system."""

from typing import List

BASE_URL: str = "https://viral.app/api/v1"
CSV_HEADERS: List[str] = [
    "post date",
    "name",
    "Video",
    "video posted",
    "platform",
    "checking date",
    "views (after 14 days)",
]

# Rate limiting configuration
MIN_REQUEST_DELAY: float = 0.2  # Minimum delay between requests in seconds
MAX_REQUEST_DELAY: float = 1.0  # Maximum delay between requests in seconds
