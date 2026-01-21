"""Data models for viral video tracking. API docs: https://viral.app/api/v1/docs"""

from dataclasses import dataclass
from typing import Any, Dict, Optional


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
