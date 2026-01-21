"""CSV export functions."""

import csv
import datetime as dt
import os
from typing import Any, Dict, List

from .config import CSV_HEADERS
from .logger import logger
from .models import VideoWithViews
from .utils import video_url


def write_videos_to_csv(
    videos_with_views: List[VideoWithViews],
    output_path: str,
    checking_date: str,
) -> None:
    """Write video data to CSV file."""
    output_dir = os.path.dirname(output_path)
    if output_dir and not os.path.exists(output_dir):
        os.makedirs(output_dir, exist_ok=True)

    with open(output_path, "w", encoding="utf-8", newline="") as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=CSV_HEADERS)
        writer.writeheader()

        for video_with_views in videos_with_views:
            video = video_with_views.video
            views_after_14 = video_with_views.views_after_14_days

            post_date = video.published_date or video.created_at or ""
            if post_date and "T" in post_date:
                try:
                    dt_obj = dt.datetime.fromisoformat(post_date.replace("Z", "+00:00"))
                    post_date = dt_obj.strftime("%Y-%m-%d")
                except ValueError:
                    pass

            row: Dict[str, Any] = {
                "post date": post_date,
                "name": video.username or "",
                "Video": video_url(video.platform, video.username, video.platform_video_id),
                "video posted": "Yes" if video.published_at else "No",
                "platform": video.platform or "",
                "checking date": checking_date,
                "views (after 14 days)": (
                    "not yet 14 days old" if views_after_14 is None else views_after_14
                ),
            }
            writer.writerow(row)

    logger.info(f"Wrote {len(videos_with_views)} videos to {output_path}")
