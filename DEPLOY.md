# Video Pipeline — Deployment Guide

## Architecture

Each pipeline worker is a single Docker container that handles **one camera stream**.
Run one container per stream; up to 5 streams are supported by the included
`docker-compose.yml`.

```
Host Linux server
└── docker-compose.yml
    ├── pipeline-stream-1   (CAMERA_ID_1)
    ├── pipeline-stream-2   (CAMERA_ID_2, profile: stream2/full)
    ├── pipeline-stream-3   (CAMERA_ID_3, profile: stream3/full)
    ├── pipeline-stream-4   (CAMERA_ID_4, profile: stream4/full)
    └── pipeline-stream-5   (CAMERA_ID_5, profile: stream5/full)
```

Each container:
1. Queries the remote database for the camera's mission/config on startup
2. Opens the RTSP or RTMP stream
3. Detects motion frame-by-frame
4. Chunks motion frames into fixed-duration segments
5. Re-encodes segments to H.264 with FFmpeg
6. Runs the AI inference module (object detection) on each rendered clip

---

## Prerequisites

| Requirement | Notes |
|---|---|
| Linux host (x86-64) | Ubuntu 22.04+ or Debian 12+ recommended |
| Docker Engine 24+ | See below for installation |
| Docker Compose plugin | Included with Docker Engine 24+ |
| Network access to DB | Port 5432 must be reachable from the container host |
| Network access to streams | RTSP/RTMP ports must be reachable |

---

## Quick Start

### 1. Install Docker on a fresh Linux host

```bash
sudo bash deploy/setup.sh
```

### 2. Copy the pipeline to the target host

```bash
scp -r video-pipeline/ user@your-host:/opt/video-pipeline
```

### 3. Configure environment

```bash
cd /opt/video-pipeline
cp .env.example .env
nano .env        # fill in DB credentials and CAMERA_ID_* values
```

### 4. Build the image

```bash
docker compose build
```

### 5. Start the pipeline

**One stream (stream-1 only):**
```bash
docker compose up -d
```

**All 5 streams:**
```bash
docker compose --profile full up -d
```

**Selective streams (e.g. streams 1, 2, 3):**
```bash
docker compose --profile stream2 --profile stream3 up -d
```

### 6. Verify

```bash
docker compose ps          # all workers should show "running"
docker compose logs -f     # tail logs from all containers
docker compose logs stream-1 -f   # single container
```

### 7. Clean-host smoke test

Use the included script when validating a fresh Linux host end-to-end:

```bash
chmod +x deploy/*.sh
./deploy/smoke-test.sh .env stream-1
```

This performs:
- env validation
- `docker compose config`
- image build
- timed `stream-1` startup with live logs

---

## Environment Variables

| Variable | Required | Default | Description |
|---|---|---|---|
| `DATABASE_URL` | One of A/B | — | Full Postgres DSN (`postgresql://user:pass@host:port/db`) |
| `DB_HOST` | One of A/B | — | DB hostname or IP |
| `DB_PORT` | No | `5432` | DB port |
| `DB_NAME` | One of A/B | — | Database name |
| `DB_USER` | One of A/B | — | DB user |
| `DB_PASSWORD` | One of A/B | — | DB password |
| `CAMERA_ID_1`–`5` | Yes (per stream) | — | Camera ID as stored in the `cameras` table |
| `USER_ID_1`–`5` | No | — | Scope the DB query to a specific user |
| `LOG_LEVEL` | No | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` |
| `AI_MODEL_PATH` | No | `/models/detector.onnx` | Path inside container to ONNX model |

---

## Database Schema Requirements

The pipeline expects these tables to exist on the remote DB:

```sql
-- cameras: one row per physical camera
CREATE TABLE cameras (
    id          TEXT PRIMARY KEY,
    user_id     TEXT NOT NULL REFERENCES users(id),
    stream_url  TEXT NOT NULL,          -- rtsp:// or rtmp:// URL
    stream_type TEXT NOT NULL DEFAULT 'rtsp',
    active      BOOLEAN NOT NULL DEFAULT true
);

-- missions: per-camera operational settings
CREATE TABLE missions (
    id          SERIAL PRIMARY KEY,
    camera_id   TEXT NOT NULL REFERENCES cameras(id),
    priority    INT DEFAULT 0,
    settings    JSONB                   -- see Mission Settings below
);

-- users: referenced by cameras
CREATE TABLE users (
    id          TEXT PRIMARY KEY,
    preferences JSONB
);
```

### Mission Settings (JSONB keys)

| Key | Default | Description |
|---|---|---|
| `motion_threshold` | `25` | Pixel-difference threshold for motion |
| `motion_min_area` | `500` | Min contour area (px²) to count as motion |
| `motion_blur_size` | `21` | Gaussian blur kernel size |
| `segment_seconds` | `30` | Clip duration in seconds |
| `clips_dir` | `/data/clips` | Raw segment output directory |
| `rendered_dir` | `/data/rendered` | Re-encoded clip directory |
| `fps` | `25` | Expected input stream FPS |
| `render_crf` | `23` | H.264 quality (lower = better, larger file) |
| `render_preset` | `fast` | FFmpeg preset (`ultrafast`–`veryslow`) |
| `ai_confidence` | `0.5` | Minimum detection confidence for AI output |

---

## Volumes

| Volume | Purpose |
|---|---|
| `clips` | Raw `.mp4` segments (auto-cleaned after render) |
| `rendered` | Final H.264 clips + `.json` AI sidecar files |
| `models` | AI model files (mount your ONNX here) |

To use host-path volumes instead of named volumes, edit `docker-compose.yml`:

```yaml
volumes:
  clips:
    driver: local
    driver_opts:
      type: none
      o: bind
      device: /mnt/nas/clips
```

---

## Running on Multiple Hosts

Each remote Linux host runs its own `docker compose` stack pointing at the
same central database.  Steps are identical to the Quick Start above.

The main server only needs:
- DB port (5432) open to the remote hosts
- The rendered clips volume accessible (e.g. NFS mount or S3 sync)

---

## Updating the Image

```bash
git pull
docker compose build --no-cache
docker compose up -d        # rolling restart
```

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `CAMERA_ID env var is required` | Set `CAMERA_ID_1` in `.env` |
| `DB connection failed` | Check `DB_HOST`, firewall rules, DB user permissions |
| `Cannot open RTSP stream` | Check the `stream_url` in the DB; test with `ffplay rtsp://...` |
| `Model not found` | Mount an ONNX model to `/models/` or unset `AI_MODEL_PATH` to disable AI |
| Container keeps restarting | Run `docker compose logs stream-1` for the exception details |
