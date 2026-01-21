"""Utility functions for date parsing, URL generation, and API key management."""

import datetime as dt
import os
import sys
from typing import Optional


def today_date_str() -> str:
    """Get today's date as a string in YYYY-MM-DD format."""
    return dt.date.today().strftime("%Y-%m-%d")


def read_api_key() -> str:
    """Read API key from environment variable."""
    api_key = os.environ.get("VIRAL_API_KEY", "").strip()
    if not api_key:
        print("VIRAL_API_KEY is not set in environment", file=sys.stderr)
        sys.exit(1)
    return api_key


def parse_date(date_str: Optional[str]) -> Optional[dt.date]:
    """Parse a date string in YYYY-MM-DD format to a date object."""
    if not date_str:
        return None
    try:
        return dt.datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        return None


def video_url(platform: str, username: str, platform_video_id: str) -> str:
    """Generate video URL based on platform."""
    if platform == "tiktok":
        return f"https://www.tiktok.com/@{username}/video/{platform_video_id}"
    if platform == "youtube":
        return f"https://www.youtube.com/watch?v={platform_video_id}"
    if platform == "instagram":
        return f"https://www.instagram.com/reel/{platform_video_id}/"
    return ""
