#!/usr/bin/env python3
import csv
import datetime as dt
import json
import os
import random
import sys
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional
from dotenv import load_dotenv

import urllib.error
import urllib.parse
import urllib.request


load_dotenv()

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

# Module-level variable to store last error from _request_json
_last_request_error: Optional[Exception] = None


@dataclass
class Video:
    """Represents a video from the viral.app API."""

    platform: str
    platform_video_id: str
    account_username: str
    published_date: Optional[str]
    published_at: Optional[str]

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Video":
        """Create a Video instance from API response dictionary."""
        return cls(
            platform=data.get("platform", ""),
            platform_video_id=data.get("platformVideoId", ""),
            account_username=data.get("accountUsername", ""),
            published_date=data.get("publishedDate", ""),
            published_at=data.get("publishedAt"),
        )


@dataclass
class VideoWithViews:
    """Represents a video with its 14-day views data."""

    video: Video
    views_after_14_days: Optional[int]


def _today_date_str() -> str:
    return dt.date.today().strftime("%Y-%m-%d")


def _read_api_key() -> str:
    api_key = os.environ.get("VIRAL_API_KEY", "").strip()
    if not api_key:
        print("VIRAL_API_KEY is not set in environment", file=sys.stderr)
        sys.exit(1)
    return api_key


def _request_json(url: str, api_key: str, max_retries: int = 5) -> Optional[Any]:
    global _last_request_error
    headers: Dict[str, str] = {"x-api-key": api_key}
    attempt: int = 0
    _last_request_error = None
    while True:
        attempt += 1
        req: urllib.request.Request = urllib.request.Request(
            url, headers=headers, method="GET"
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data: str = resp.read().decode("utf-8")
                return json.loads(data)
        except urllib.error.HTTPError as e:
            status: int = e.code
            if status == 429 or 500 <= status < 600:
                if attempt <= max_retries:
                    delay: float = 2 ** (attempt - 1)
                    time.sleep(delay)
                    continue
            _last_request_error = e
            return None
        except urllib.error.URLError as e:
            if attempt <= max_retries:
                delay: float = 2 ** (attempt - 1)
                time.sleep(delay)
                continue
            _last_request_error = e
            return None
        except Exception as e:
            _last_request_error = e
            return None


def _fetch_all_videos(api_key: str, errors_log_path: str) -> List[Video]:
    page: int = 1
    per_page: int = 100
    all_videos: List[Video] = []
    while True:
        query: str = urllib.parse.urlencode(
            {
                "page": page,
                "perPage": per_page,
                "sortCol": "publishedAt",
                "sortDir": "desc",
            }
        )
        url: str = f"{BASE_URL}/videos/tracked?{query}"
        payload: Optional[Any] = _request_json(url, api_key)
        if payload is None or not isinstance(payload, dict):
            _log_fetch_error(
                errors_log_path,
                url,
                page,
                _error_status(_last_request_error),
                str(_last_request_error) if _last_request_error else "Unknown error",
            )
            break
        data: Any = payload.get("data", [])
        if not isinstance(data, list):
            _log_fetch_error(
                errors_log_path,
                url,
                page,
                _error_status(_last_request_error),
                "data is not a list",
            )
            break
        for video_dict in data:
            if isinstance(video_dict, dict):
                all_videos.append(Video.from_dict(video_dict))
        page_count: int = payload.get("pageCount", page)
        if page >= page_count:
            break
        page += 1
    return all_videos


def _video_url(platform: str, account_username: str, platform_video_id: str) -> str:
    if platform == "tiktok":
        return f"https://www.tiktok.com/@{account_username}/video/{platform_video_id}"
    if platform == "youtube":
        return f"https://www.youtube.com/watch?v={platform_video_id}"
    if platform == "instagram":
        return f"https://www.instagram.com/reel/{platform_video_id}/"
    return ""


def _parse_date(date_str: Optional[str]) -> Optional[dt.date]:
    if not date_str:
        return None
    try:
        return dt.datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        return None


def _get_views_after_14_days(
    api_key: str,
    platform: str,
    platform_video_id: str,
    published_date: Optional[dt.date],
    errors_log_path: str,
) -> Optional[int]:
    if not published_date:
        return None

    target_date: dt.date = published_date + dt.timedelta(days=14)
    if dt.date.today() < target_date:
        return None

    time.sleep(random.uniform(0.1, 0.2))
    url: str = f"{BASE_URL}/videos/{platform}/{platform_video_id}/history"
    history_payload: Optional[Any] = _request_json(url, api_key)
    if history_payload is None:
        _log_error(
            errors_log_path,
            platform,
            platform_video_id,
            _error_status(_last_request_error),
            str(_last_request_error) if _last_request_error else "Unknown error",
        )
        return None

    if not isinstance(history_payload, list):
        _log_error(
            errors_log_path,
            platform,
            platform_video_id,
            "N/A",
            "history payload not a list",
        )
        return None

    for entry in history_payload:
        date_str: Optional[str] = entry.get("date") if isinstance(entry, dict) else None
        entry_date: Optional[dt.date] = _parse_date(date_str)
        if entry_date and entry_date >= target_date:
            view_count: Any = (
                entry.get("viewCount") if isinstance(entry, dict) else None
            )
            return view_count if isinstance(view_count, int) else None
    return None


def _error_status(err: Optional[Exception]) -> str:
    if err is None:
        return "N/A"
    if isinstance(err, urllib.error.HTTPError):
        return str(err.code)
    return "N/A"


def _log_error(
    path: str, platform: str, platform_video_id: str, status: str, message: str
) -> None:
    line = f"{platform},{platform_video_id},{status},{message}\n"
    with open(path, "a", encoding="utf-8") as f:
        f.write(line)


def _log_fetch_error(
    path: str, endpoint: str, page: int, status: str, message: str
) -> None:
    line = f"{endpoint},{page},{status},{message}\n"
    with open(path, "a", encoding="utf-8") as f:
        f.write(line)


def fetch_video_data(api_key: str, errors_log_path: str) -> List[VideoWithViews]:
    """
    Fetch all videos and their 14-day views data from the API.

    Args:
        api_key: API key for authentication
        errors_log_path: Path to log errors

    Returns:
        List of VideoWithViews containing video data and 14-day views
    """
    videos: List[Video] = _fetch_all_videos(api_key, errors_log_path)
    videos_with_views: List[VideoWithViews] = []

    for video in videos:
        published_date: Optional[dt.date] = _parse_date(video.published_date)
        views_after_14: Optional[int] = _get_views_after_14_days(
            api_key,
            video.platform,
            video.platform_video_id,
            published_date,
            errors_log_path,
        )
        videos_with_views.append(
            VideoWithViews(video=video, views_after_14_days=views_after_14)
        )

    return videos_with_views


def write_videos_to_csv(
    videos_with_views: List[VideoWithViews],
    output_path: str,
    checking_date: str,
) -> None:
    """
    Write video data to CSV file.

    Args:
        videos_with_views: List of videos with their 14-day views data
        output_path: Path to output CSV file
        checking_date: Date string for the checking date column
    """
    with open(output_path, "w", encoding="utf-8", newline="") as csvfile:
        writer: csv.DictWriter = csv.DictWriter(csvfile, fieldnames=CSV_HEADERS)
        writer.writeheader()

        for video_with_views in videos_with_views:
            video: Video = video_with_views.video
            views_after_14: Optional[int] = video_with_views.views_after_14_days

            row: Dict[str, Any] = {
                "post date": video.published_date or "",
                "name": video.account_username,
                "Video": _video_url(
                    video.platform, video.account_username, video.platform_video_id
                ),
                "video posted": "Yes" if video.published_at else "No",
                "platform": video.platform,
                "checking date": checking_date,
                "views (after 14 days)": ""
                if views_after_14 is None
                else views_after_14,
            }
            writer.writerow(row)


def main() -> int:
    api_key: str = _read_api_key()
    checking_date: str = _today_date_str()
    errors_log_path: str = os.path.join(os.getcwd(), "errors.log")
    output_path: str = os.path.join(os.getcwd(), "viral_tracked_videos_day14.csv")

    videos_with_views: List[VideoWithViews] = fetch_video_data(api_key, errors_log_path)
    write_videos_to_csv(videos_with_views, output_path, checking_date)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
