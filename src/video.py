"""Video fetching and processing functions with API requests."""

import datetime as dt
import random
import time
from typing import Any, Dict, List, Optional

import requests

from .config import BASE_URL, MAX_REQUEST_DELAY, MIN_REQUEST_DELAY
from .logger import logger
from .models import Video, VideoWithViews
from .utils import parse_date


def request_json(
    url: str,
    api_key: str,
    params: Optional[Dict[str, Any]] = None,
    max_retries: int = 5,
) -> Optional[Any]:
    """Make an API request with rate limiting and retry logic."""
    headers = {"x-api-key": api_key}
    time.sleep(random.uniform(MIN_REQUEST_DELAY, MAX_REQUEST_DELAY))

    for attempt in range(1, max_retries + 1):
        try:
            resp = requests.get(url, headers=headers, params=params, timeout=30)
            if resp.status_code == 200:
                return resp.json()

            if resp.status_code == 429:
                if attempt < max_retries:
                    delay = float(resp.headers.get("Retry-After", min(2**attempt, 60)))
                    logger.warning(f"Rate limited (429). Retrying after {delay}s...")
                    time.sleep(delay)
                    continue
                logger.error(f"Rate limit exceeded after {max_retries} attempts")
                return None

            if 500 <= resp.status_code < 600:
                if attempt < max_retries:
                    delay = min(2 ** (attempt - 1), 30)
                    logger.warning(f"Server error {resp.status_code}. Retrying after {delay}s...")
                    time.sleep(delay)
                    continue
                logger.error(f"Server error {resp.status_code}: {resp.text[:100]}")
                return None

            logger.error(f"HTTP {resp.status_code}: {resp.text[:100]}")
            return None

        except requests.exceptions.RequestException as e:
            if attempt < max_retries:
                delay = min(2 ** (attempt - 1), 30)
                logger.warning(f"Request exception: {e}. Retrying after {delay}s...")
                time.sleep(delay)
                continue
            logger.error(f"Request failed: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error: {e}")
            return None

    return None


def fetch_videos(
    api_key: str,
    target_date: Optional[dt.date] = None,
    mode: str = "published_on_date",
) -> List[Video]:
    """Fetch videos from API, optionally filtered by date."""
    url = f"{BASE_URL}/videos/tracked"
    per_page = 100
    all_videos = []

    if target_date and mode == "14_days_old":
        published_date = target_date - dt.timedelta(days=14)
        logger.info(
            f"Fetching videos published on {published_date} (14 days before {target_date})"
        )
    elif target_date:
        published_date = target_date
        logger.info(f"Fetching videos published on {published_date}")
    else:
        published_date = None
        logger.info(f"Fetching all videos from {url}")

    for page in range(1, 1001):
        params = {
            "page": page,
            "perPage": per_page,
            "sortCol": "publishedAt",
            "sortDir": "desc",
        }

        payload = request_json(url, api_key, params)
        if not payload or not isinstance(payload, dict):
            logger.error(f"Failed to fetch page {page}")
            break

        data = payload.get("data", [])
        if not isinstance(data, list):
            logger.error(f"Invalid data format on page {page}")
            break

        if len(data) == 0:
            break

        page_videos = []
        for video_dict in data:
            if not isinstance(video_dict, dict):
                continue

            video = Video.from_dict(video_dict)
            if published_date:
                video_pub_date = parse_date(video.published_date)
                if video_pub_date == published_date:
                    page_videos.append(video)
            else:
                page_videos.append(video)

        all_videos.extend(page_videos)

        if published_date and page_videos:
            logger.info(
                f"Page {page}: Found {len(page_videos)} videos matching date filter"
            )

        if len(data) < per_page:
            break

        if published_date and mode == "published_on_date" and not page_videos:
            all_older = all(
                parse_date(Video.from_dict(v).published_date) < published_date
                for v in data
                if isinstance(v, dict)
            )
            if all_older:
                logger.info(
                    f"Stopped at page {page}: all videos are older than target date"
                )
                break

    logger.info(f"Total videos fetched: {len(all_videos)}")
    return all_videos


def get_views_after_14_days(
    api_key: str,
    platform: str,
    platform_video_id: str,
    published_date: Optional[dt.date],
    checking_date: Optional[dt.date] = None,
) -> Optional[int]:
    """Get views count after 14 days from publication date."""
    if not published_date:
        return None

    if checking_date is None:
        checking_date = dt.date.today()

    target_date = published_date + dt.timedelta(days=14)
    if checking_date < target_date:
        return None

    url = f"{BASE_URL}/videos/{platform}/{platform_video_id}/history"
    history_payload = request_json(url, api_key)

    if not history_payload or not isinstance(history_payload, list):
        logger.error(f"Failed to fetch history for {platform}/{platform_video_id}")
        return None

    for entry in history_payload:
        if not isinstance(entry, dict):
            continue

        date_str = entry.get("date")
        entry_date = parse_date(date_str)
        if entry_date and entry_date >= target_date:
            view_count = entry.get("viewCount")
            if isinstance(view_count, int):
                return view_count

    return None


def fetch_video_data(
    api_key: str,
    query_date: Optional[dt.date] = None,
    mode: str = "published_on_date",
    checking_date: Optional[dt.date] = None,
) -> List[VideoWithViews]:
    """Fetch videos and their 14-day views data."""
    videos = fetch_videos(api_key, query_date, mode)
    logger.info(f"Fetched {len(videos)} videos matching criteria")

    if checking_date is None:
        checking_date = query_date if query_date else dt.date.today()

    videos_with_views = []
    total_videos = len(videos)

    for idx, video in enumerate(videos, 1):
        published_date = parse_date(video.published_date)
        views_after_14 = None

        if published_date:
            target_date = published_date + dt.timedelta(days=14)
            if checking_date >= target_date:
                logger.info(
                    f"Fetching history for video {idx}/{total_videos}: "
                    f"{video.platform}/{video.platform_video_id}"
                )
                views_after_14 = get_views_after_14_days(
                    api_key,
                    video.platform,
                    video.platform_video_id,
                    published_date,
                    checking_date,
                )
            else:
                logger.debug(
                    f"Skipping video {idx}/{total_videos}: not yet 14 days old"
                )

        videos_with_views.append(
            VideoWithViews(video=video, views_after_14_days=views_after_14)
        )

        if idx % 10 == 0:
            logger.info(f"Processed {idx}/{total_videos} videos")

    return videos_with_views
