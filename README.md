需求：

post date, name, Video, video posted, platform, views (after 14 days)

## 使用方法

### 环境配置

设置环境变量 `VIRAL_API_KEY`：

```bash
export VIRAL_API_KEY="your_api_key_here"
```

或使用 `.env` 文件：

```
VIRAL_API_KEY=your_api_key_here
```

### 运行

#### 基本用法

```bash
# 使用今天的日期查询
python3 main.py

# 查询指定日期发布的视频
python3 main.py --date 2026-01-20

# 查询14天前的视频（在指定日期时已发布14天）
python3 main.py --date 2026-01-20 --mode 14_days_old

# 指定输出文件路径
python3 main.py --date 2026-01-20 --output /path/to/output.csv
```

#### 参数说明

- `--date`: 查询日期，格式为 YYYY-MM-DD（默认：今天）
- `--mode`: 查询模式
  - `published_on_date`: 查询指定日期发布的视频（默认）
  - `14_days_old`: 查询在指定日期时已发布14天的视频
- `--output`: 输出 CSV 文件路径（默认：`viral_tracked_videos_day14.csv`）

#### 示例

```bash
# 获取 2026-01-20 发布的视频
python3 main.py --date 2026-01-20

# 获取在 2026-01-20 时已发布14天的视频（即 2026-01-06 发布的视频）
python3 main.py --date 2026-01-20 --mode 14_days_old
```

## API 文档

- https://viral.app/api/v1/docs

相关 API：

- https://viral.app/api/v1/docs#tag/video-analytics/GET/videos/{platform}/{platformVideoId}/history
- https://viral.app/api/v1/docs#tag/tracked-individual-videos/GET/videos/tracked
