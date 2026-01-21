#!/usr/bin/env python3
"""Main entry point for viral video tracking and export."""

import argparse
import datetime as dt
import os
import sys
from dotenv import load_dotenv

from src.csv import write_videos_to_csv
from src.logger import logger 
from src.utils import read_api_key
from src.video import fetch_video_data

load_dotenv()


def main() -> int:
    """Main function to fetch video data and export to CSV."""
    parser = argparse.ArgumentParser(
        description="Export viral.app video data with 14-day views",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Get videos published on 2026-01-20
  python main.py --date 2026-01-20
  
  # Get videos that are 14 days old (published 14 days before 2026-01-20)
  python main.py --date 2026-01-20 --mode 14_days_old
  
  # Use today's date
  python main.py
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
        help="Query mode: 'published_on_date' or '14_days_old'",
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

    api_key = read_api_key()
    output_path = args.output or os.path.join(os.getcwd(), "viral_tracked_videos_day14.csv")
    checking_date = query_date

    logger.info(f"Query date: {query_date}, Mode: {args.mode}, Checking date: {checking_date}")

    # Fetch video data
    videos_with_views = fetch_video_data(
        api_key,
        query_date=query_date,
        mode=args.mode,
        checking_date=checking_date,
    )

    # Write to CSV
    write_videos_to_csv(
        videos_with_views,
        output_path,
        checking_date.strftime("%Y-%m-%d"),
    )

    logger.info(f"Completed. Exported {len(videos_with_views)} videos to {output_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
