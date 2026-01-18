# Viral tracked videos day-14 export

## Setup

Set your API key in the environment:

```bash
export VIRAL_API_KEY="your_api_key_here"
```

## Run

```bash
python3 export_viral_day14_views.py
```

Outputs:

- `viral_tracked_videos_day14.csv`
- `errors.log` (only when a history request fails)
