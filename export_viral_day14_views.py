#!/usr/bin/env python3
import csv
import datetime as dt
import json
import os
import random
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

import urllib.error
import urllib.parse
import urllib.request


BASE_URL = "https://viral.app/api/v1"
CSV_HEADERS = [
    "post date",
    "name",
    "Video",
    "video posted",
    "platform",
    "checking date",
    "views (after 14 days)",
]


def _today_date_str() -> str:
    return dt.date.today().strftime("%Y-%m-%d")


def _read_api_key() -> str:
    api_key = os.environ.get("VIRAL_API_KEY", "").strip()
    if not api_key:
        print("VIRAL_API_KEY is not set in environment", file=sys.stderr)
        sys.exit(1)
    return api_key


def _request_json(url: str, api_key: str, max_retries: int = 5) -> Any:
    headers = {"x-api-key": api_key}
    attempt = 0
    _request_json.last_error = None
    while True:
        attempt += 1
        req = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = resp.read().decode("utf-8")
                return json.loads(data)
        except urllib.error.HTTPError as e:
            status = e.code
            if status == 429 or 500 <= status < 600:
                if attempt <= max_retries:
                    delay = 2 ** (attempt - 1)
                    time.sleep(delay)
                    continue
            _request_json.last_error = e
            return None
        except urllib.error.URLError as e:
            if attempt <= max_retries:
                delay = 2 ** (attempt - 1)
                time.sleep(delay)
                continue
            _request_json.last_error = e
            return None
        except Exception as e:
            _request_json.last_error = e
            return None


def _fetch_all_videos(api_key: str, errors_log_path: str) -> List[Dict[str, Any]]:
    page = 1
    per_page = 100
    all_videos: List[Dict[str, Any]] = []
    while True:
        query = urllib.parse.urlencode(
            {
                "page": page,
                "perPage": per_page,
                "sortCol": "publishedAt",
                "sortDir": "desc",
            }
        )
        url = f"{BASE_URL}/videos/tracked?{query}"
        payload = _request_json(url, api_key)
        if payload is None or not isinstance(payload, dict):
            _log_fetch_error(
                errors_log_path,
                url,
                page,
                _error_status(_request_json.last_error),
                str(_request_json.last_error),
            )
            break
        data = payload.get("data", [])
        if not isinstance(data, list):
            _log_fetch_error(
                errors_log_path,
                url,
                page,
                _error_status(_request_json.last_error),
                "data is not a list",
            )
            break
        all_videos.extend(data)
        page_count = payload.get("pageCount", page)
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

    target_date = published_date + dt.timedelta(days=14)
    if dt.date.today() < target_date:
        return None

    time.sleep(random.uniform(0.1, 0.2))
    url = f"{BASE_URL}/videos/{platform}/{platform_video_id}/history"
    history_payload = _request_json(url, api_key)
    if history_payload is None:
        _log_error(
            errors_log_path,
            platform,
            platform_video_id,
            _error_status(_request_json.last_error),
            str(_request_json.last_error),
        )
        return None

    if not isinstance(history_payload, list):
        _log_error(errors_log_path, platform, platform_video_id, "N/A", "history payload not a list")
        return None

    for entry in history_payload:
        date_str = entry.get("date") if isinstance(entry, dict) else None
        entry_date = _parse_date(date_str)
        if entry_date and entry_date >= target_date:
            return entry.get("viewCount") if isinstance(entry, dict) else None
    return None


def _error_status(err: Exception) -> str:
    if isinstance(err, urllib.error.HTTPError):
        return str(err.code)
    return "N/A"


def _log_error(path: str, platform: str, platform_video_id: str, status: str, message: str) -> None:
    line = f"{platform},{platform_video_id},{status},{message}\n"
    with open(path, "a", encoding="utf-8") as f:
        f.write(line)


def _log_fetch_error(path: str, endpoint: str, page: int, status: str, message: str) -> None:
    line = f"{endpoint},{page},{status},{message}\n"
    with open(path, "a", encoding="utf-8") as f:
        f.write(line)


def main() -> int:
    api_key = _read_api_key()
    checking_date = _today_date_str()
    errors_log_path = os.path.join(os.getcwd(), "errors.log")

    videos = _fetch_all_videos(api_key, errors_log_path)

    output_path = os.path.join(os.getcwd(), "viral_tracked_videos_day14.csv")
    with open(output_path, "w", encoding="utf-8", newline="") as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=CSV_HEADERS)
        writer.writeheader()

        for video in videos:
            platform = video.get("platform", "")
            platform_video_id = video.get("platformVideoId", "")
            account_username = video.get("accountUsername", "")
            published_date_str = video.get("publishedDate", "")
            published_at = video.get("publishedAt")

            published_date = _parse_date(published_date_str)
            views_after_14 = _get_views_after_14_days(
                api_key,
                platform,
                platform_video_id,
                published_date,
                errors_log_path,
            )

            row = {
                "post date": published_date_str,
                "name": account_username,
                "Video": _video_url(platform, account_username, platform_video_id),
                "video posted": "Yes" if published_at else "No",
                "platform": platform,
                "checking date": checking_date,
                "views (after 14 days)": "" if views_after_14 is None else views_after_14,
            }
            writer.writerow(row)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
