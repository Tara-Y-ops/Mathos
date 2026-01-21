#!/usr/bin/env python3
import argparse
import csv
import datetime as dt
import os
import random
import sys
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional
from dotenv import load_dotenv

import requests
from logger import logger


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
_last_request_status: Optional[int] = None

# Rate limiting: Add delay between requests to avoid hitting limits
_MIN_REQUEST_DELAY: float = 0.2  # Minimum delay between requests in seconds
_MAX_REQUEST_DELAY: float = 1.0  # Maximum delay between requests in seconds


@dataclass
class Video:
    """Represents a video from the viral.app API."""

    id: str
    platform: str
    platform_video_id: str
    org_account_id: str
    last_error_at: Optional[str]
    last_error_code: Optional[str]
    created_at: str
    updated_at: str
    actor_type: str
    user_id: str
    org_id: str
    username: str
    analytics_latest_load_at: Optional[str]
    org_account_max_videos: int
    # Keep these for backward compatibility with existing code
    published_date: Optional[str]
    published_at: Optional[str]

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Video":
        """Create a Video instance from API response dictionary."""
        # Extract published date from createdAt if publishedDate/publishedAt not available
        created_at = data.get("createdAt", "")
        published_date = data.get("publishedDate") or (
            created_at.split("T")[0] if created_at else None
        )
        published_at = data.get("publishedAt") or created_at

        return cls(
            id=data.get("id", ""),
            platform=data.get("platform", ""),
            platform_video_id=data.get("platformVideoId", ""),
            org_account_id=data.get("orgAccountId", ""),
            last_error_at=data.get("lastErrorAt"),
            last_error_code=data.get("lastErrorCode"),
            created_at=data.get("createdAt", ""),
            updated_at=data.get("updatedAt", ""),
            actor_type=data.get("actorType", ""),
            user_id=data.get("userId", ""),
            org_id=data.get("orgId", ""),
            username=data.get("username", ""),
            analytics_latest_load_at=data.get("analyticsLatestLoadAt"),
            org_account_max_videos=data.get("orgAccountMaxVideos", 0),
            published_date=published_date,
            published_at=published_at,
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


def _request_json(
    url: str,
    api_key: str,
    params: Optional[Dict[str, Any]] = None,
    max_retries: int = 5,
) -> Optional[Any]:
    """
    Make an API request with rate limiting and retry logic.

    Args:
        url: API endpoint URL
        api_key: API key for authentication
        params: Optional query parameters
        max_retries: Maximum number of retry attempts

    Returns:
        JSON response data or None if request failed
    """
    global _last_request_error, _last_request_status
    headers: Dict[str, str] = {"x-api-key": api_key}
    attempt: int = 0
    _last_request_error = None
    _last_request_status = None

    # Add random delay before request to avoid rate limiting
    time.sleep(random.uniform(_MIN_REQUEST_DELAY, _MAX_REQUEST_DELAY))

    while attempt < max_retries:
        attempt += 1
        try:
            resp = requests.get(url, headers=headers, params=params, timeout=30)
            _last_request_status = resp.status_code

            if resp.status_code == 200:
                return resp.json()

            # Handle rate limiting (429) with exponential backoff
            if resp.status_code == 429:
                if attempt < max_retries:
                    # Check for Retry-After header
                    retry_after = resp.headers.get("Retry-After")
                    if retry_after:
                        delay = float(retry_after)
                    else:
                        # Exponential backoff: 2^attempt seconds, max 60 seconds
                        delay = min(2**attempt, 60)
                    logger.warning(
                        f"Rate limited (429). Retrying after {delay} seconds..."
                    )
                    time.sleep(delay)
                    continue
                else:
                    _last_request_error = Exception(
                        f"Rate limit exceeded after {max_retries} attempts"
                    )
                    return None

            # Retry on server errors
            if 500 <= resp.status_code < 600:
                if attempt < max_retries:
                    delay: float = min(2 ** (attempt - 1), 30)
                    logger.warning(
                        f"Server error {resp.status_code}. Retrying after {delay} seconds..."
                    )
                    time.sleep(delay)
                    continue

            _last_request_error = Exception(
                f"HTTP {resp.status_code}: {resp.text[:100]}"
            )
            return None

        except requests.exceptions.RequestException as e:
            if attempt < max_retries:
                delay: float = min(2 ** (attempt - 1), 30)
                logger.warning(
                    f"Request exception: {e}. Retrying after {delay} seconds..."
                )
                time.sleep(delay)
                continue
            _last_request_error = e
            return None
        except Exception as e:
            _last_request_error = e
            return None

    return None


def _fetch_videos(
    api_key: str, target_date: Optional[dt.date] = None, mode: str = "published_on_date"
) -> List[Video]:
    """
    Fetch videos from the API, optionally filtered by date.

    Args:
        api_key: API key for authentication
        target_date: Target date for filtering (None = fetch all)
        mode: "published_on_date" (videos published on target_date) or
              "14_days_old" (videos published 14 days before target_date)

    Returns:
        List of Video objects matching the criteria
    """
    per_page: int = 100
    all_videos: List[Video] = []
    url: str = f"{BASE_URL}/videos/tracked"
    max_pages: int = 1000  # Safety limit

    # Calculate date range for filtering
    if target_date and mode == "14_days_old":
        # Videos published 14 days before target_date
        published_date = target_date - dt.timedelta(days=14)
        logger.info(
            f"Fetching videos published on {published_date} (14 days before {target_date})"
        )
    elif target_date:
        # Videos published on target_date
        published_date = target_date
        logger.info(f"Fetching videos published on {published_date}")
    else:
        published_date = None
        logger.info(f"Fetching all videos from {url}")

    for page in range(1, max_pages + 1):
        params: Dict[str, Any] = {
            "page": page,
            "perPage": per_page,
            "sortCol": "publishedAt",
            "sortDir": "desc",
        }

        # Note: API may not support date filtering, so we'll filter client-side
        # But we can still try to optimize by stopping early if dates are too old/new

        payload: Optional[Any] = _request_json(url, api_key, params)

        if payload is None or not isinstance(payload, dict):
            _log_fetch_error(
                url,
                page,
                _error_status(),
                str(_last_request_error) if _last_request_error else "Unknown error",
            )
            break

        data: Any = payload.get("data", [])
        if not isinstance(data, list):
            _log_fetch_error(
                url,
                page,
                _error_status(),
                "data is not a list",
            )
            break

        # If no data returned, we've reached the end
        if len(data) == 0:
            break

        # Process videos and filter by date if needed
        page_videos: List[Video] = []
        found_target_date = False

        for video_dict in data:
            if isinstance(video_dict, dict):
                video = Video.from_dict(video_dict)

                # Filter by published date if target_date is specified
                if published_date:
                    video_pub_date = _parse_date(video.published_date)
                    if video_pub_date == published_date:
                        page_videos.append(video)
                        found_target_date = True
                    elif video_pub_date and video_pub_date < published_date:
                        # Since we're sorting desc, if we see dates older than target, we can stop
                        # But we need to check if we've passed the target date
                        if mode == "published_on_date":
                            # For "published_on_date" mode, if we see older dates, we're done
                            if len(page_videos) == 0:
                                # No videos found on this page, might have passed the date
                                pass
                else:
                    # No filtering, add all videos
                    page_videos.append(video)

        all_videos.extend(page_videos)

        # If we're filtering by date and found videos, log progress
        if published_date and page_videos:
            logger.info(
                f"Page {page}: Found {len(page_videos)} videos matching date filter"
            )

        # If returned data is less than per_page, this is the last page
        if len(data) < per_page:
            break

        # Optimization: If filtering by date and we've gone past the target date, stop
        if published_date and mode == "published_on_date":
            # Check if all videos on this page are older than target_date
            all_older = True
            for video_dict in data:
                if isinstance(video_dict, dict):
                    video = Video.from_dict(video_dict)
                    video_pub_date = _parse_date(video.published_date)
                    if video_pub_date and video_pub_date >= published_date:
                        all_older = False
                        break
            if all_older and not found_target_date:
                logger.info(
                    f"Stopped at page {page}: all videos are older than target date"
                )
                break

    logger.info(f"Total videos fetched: {len(all_videos)}")
    return all_videos


def _video_url(platform: str, username: str, platform_video_id: str) -> str:
    if platform == "tiktok":
        return f"https://www.tiktok.com/@{username}/video/{platform_video_id}"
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
    checking_date: Optional[dt.date] = None,
) -> Optional[int]:
    """
    Get views count after 14 days from publication date.

    Args:
        api_key: API key for authentication
        platform: Platform name (tiktok, youtube, instagram)
        platform_video_id: Platform-specific video ID
        published_date: Video publication date
        checking_date: Date to check views (defaults to today)

    Returns:
        Views count after 14 days, or None if not available
    """
    if not published_date:
        return None

    if checking_date is None:
        checking_date = dt.date.today()

    target_date: dt.date = published_date + dt.timedelta(days=14)

    # Only fetch history if video is at least 14 days old
    if checking_date < target_date:
        return None

    url: str = f"{BASE_URL}/videos/{platform}/{platform_video_id}/history"
    history_payload: Optional[Any] = _request_json(url, api_key)

    if history_payload is None:
        _log_error(
            platform,
            platform_video_id,
            _error_status(),
            str(_last_request_error) if _last_request_error else "Unknown error",
        )
        return None

    if not isinstance(history_payload, list):
        _log_error(
            platform,
            platform_video_id,
            _error_status(),
            "history payload not a list",
        )
        return None

    # Find the first entry on or after the target date (14 days after publication)
    for entry in history_payload:
        date_str: Optional[str] = entry.get("date") if isinstance(entry, dict) else None
        entry_date: Optional[dt.date] = _parse_date(date_str)
        if entry_date and entry_date >= target_date:
            view_count: Any = (
                entry.get("viewCount") if isinstance(entry, dict) else None
            )
            if isinstance(view_count, int):
                return view_count

    return None


def _error_status() -> str:
    if _last_request_status is not None:
        return str(_last_request_status)
    return "N/A"


def _log_error(
    platform: str, platform_video_id: str, status: str, message: str
) -> None:
    logger.error(
        f"Video error - platform: {platform}, video_id: {platform_video_id}, status: {status}, message: {message}"
    )


def _log_fetch_error(endpoint: str, page: int, status: str, message: str) -> None:
    logger.error(
        f"Fetch error - endpoint: {endpoint}, page: {page}, status: {status}, message: {message}"
    )


def fetch_video_data(
    api_key: str,
    query_date: Optional[dt.date] = None,
    mode: str = "published_on_date",
    checking_date: Optional[dt.date] = None,
) -> List[VideoWithViews]:
    """
    Fetch videos and their 14-day views data from the API.

    Args:
        api_key: API key for authentication
        query_date: Date to query videos (None = all videos)
        mode: "published_on_date" (videos published on query_date) or
              "14_days_old" (videos published 14 days before query_date)
        checking_date: Date to check views (defaults to query_date or today)

    Returns:
        List of VideoWithViews containing video data and 14-day views
    """
    videos: List[Video] = _fetch_videos(api_key, query_date, mode)
    logger.info(f"Fetched {len(videos)} videos matching criteria")

    if checking_date is None:
        checking_date = query_date if query_date else dt.date.today()

    videos_with_views: List[VideoWithViews] = []
    total_videos = len(videos)

    for idx, video in enumerate(videos, 1):
        published_date: Optional[dt.date] = _parse_date(video.published_date)

        # Only fetch history for videos that are 14+ days old
        views_after_14: Optional[int] = None
        if published_date:
            target_date = published_date + dt.timedelta(days=14)
            if checking_date >= target_date:
                logger.info(
                    f"Fetching history for video {idx}/{total_videos}: {video.platform}/{video.platform_video_id}"
                )
                views_after_14 = _get_views_after_14_days(
                    api_key,
                    video.platform,
                    video.platform_video_id,
                    published_date,
                    checking_date,
                )
            else:
                logger.debug(
                    f"Skipping history for video {idx}/{total_videos}: not yet 14 days old"
                )

        videos_with_views.append(
            VideoWithViews(video=video, views_after_14_days=views_after_14)
        )

        if idx % 10 == 0:
            logger.info(f"Processed {idx}/{total_videos} videos")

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

            # Use published_date instead of created_at for post date
            post_date = video.published_date or video.created_at or ""
            # Format date if it's a datetime string
            if post_date and "T" in post_date:
                try:
                    dt_obj = dt.datetime.fromisoformat(post_date.replace("Z", "+00:00"))
                    post_date = dt_obj.strftime("%Y-%m-%d")
                except ValueError:
                    pass

            row: Dict[str, Any] = {
                "post date": post_date,
                "name": video.username or "",
                "Video": _video_url(
                    video.platform, video.username, video.platform_video_id
                ),
                "video posted": "Yes" if video.published_at else "No",
                "platform": video.platform or "",
                "checking date": checking_date,
                "views (after 14 days)": "not yet 14 days old"
                if views_after_14 is None
                else views_after_14,
            }
            writer.writerow(row)

    logger.info(f"Wrote {len(videos_with_views)} videos to {output_path}")


def main() -> int:
    """
    Main function to fetch video data and export to CSV.

    Supports two modes:
    1. published_on_date: Find videos published on a specific date
    2. 14_days_old: Find videos that are 14 days old (published 14 days before query date)
    """
    parser = argparse.ArgumentParser(
        description="Export viral.app video data with 14-day views",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Get videos published on 2026-01-20
  python export_viral_day14_views.py --date 2026-01-20
  
  # Get videos that are 14 days old (published 14 days before 2026-01-20)
  python export_viral_day14_views.py --date 2026-01-20 --mode 14_days_old
  
  # Use today's date
  python export_viral_day14_views.py
        """,
    )

    parser.add_argument(
        "--date",
        type=str,
        help="Query date in YYYY-MM-DD format (default: today)",
        default=None,
    )

    parser.add_argument(
        "--mode",
        type=str,
        choices=["published_on_date", "14_days_old"],
        default="published_on_date",
        help="Query mode: 'published_on_date' (videos published on date) or '14_days_old' (videos 14 days old)",
    )

    parser.add_argument(
        "--output",
        type=str,
        help="Output CSV file path (default: viral_tracked_videos_day14.csv)",
        default=None,
    )

    args = parser.parse_args()

    logger.info("Starting main function")

    # Parse query date
    if args.date:
        try:
            query_date = dt.datetime.strptime(args.date, "%Y-%m-%d").date()
        except ValueError:
            logger.error(f"Invalid date format: {args.date}. Use YYYY-MM-DD format.")
            return 1
    else:
        query_date = dt.date.today()
        logger.info(f"No date specified, using today: {query_date}")

    api_key: str = _read_api_key()

    # Determine output path
    if args.output:
        output_path = args.output
    else:
        output_path = os.path.join(os.getcwd(), "viral_tracked_videos_day14.csv")

    # Determine checking date (for views calculation)
    checking_date = query_date

    logger.info(f"Query date: {query_date}")
    logger.info(f"Mode: {args.mode}")
    logger.info(f"Checking date: {checking_date}")

    # Fetch video data
    videos_with_views: List[VideoWithViews] = fetch_video_data(
        api_key,
        query_date=query_date,
        mode=args.mode,
        checking_date=checking_date,
    )

    # Write to CSV
    write_videos_to_csv(
        videos_with_views, output_path, checking_date.strftime("%Y-%m-%d")
    )

    logger.info(f"Completed. Exported {len(videos_with_views)} videos to {output_path}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
