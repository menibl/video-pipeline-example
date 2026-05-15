# Video Pipeline — Full Step-by-Step Runbook

This guide covers everything from a bare Linux server to a running pipeline connected
to the main server.  Follow the sections in order.

---

## Part 1 — Install Docker on the target host

> **Running on Windows (WSL2)?** Skip the Linux install steps below and follow the
> [WSL / Windows section](#wsl--windows-docker-desktop) instead.

Run these commands on the **Linux host where you want the pipeline to run**
(not on the main server, unless that is also where you want the pipeline).

### Automatic install (Ubuntu 22.04 / Debian 12)

```bash
# Copy setup.sh to the host first (see Part 2 for file-copy methods), then:
sudo bash deploy/setup.sh
```

### Manual install (if setup.sh does not apply)

```bash
# Update packages
sudo apt-get update

# Install required tools
sudo apt-get install -y ca-certificates curl gnupg lsb-release

# Add Docker's official GPG key
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
    | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
sudo chmod a+r /etc/apt/keyrings/docker.gpg

# Add the Docker repository
echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
  https://download.docker.com/linux/ubuntu \
  $(lsb_release -cs) stable" \
  | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

# Install Docker Engine
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io \
    docker-buildx-plugin docker-compose-plugin

# Enable Docker to start on boot and start it now
sudo systemctl enable --now docker

# Allow your user to run Docker without sudo (log out and back in after this)
sudo usermod -aG docker $USER
```

**Verify the install:**

```bash
docker --version          # e.g. Docker version 26.x.x
docker compose version    # e.g. Docker Compose version v2.x.x
```

### WSL / Windows — Docker Desktop

If you are running on **Windows with WSL2**, do **not** use `setup.sh` or `apt-get install docker-ce`.
Install **Docker Desktop** instead:

1. Download Docker Desktop from https://www.docker.com/products/docker-desktop/
2. Run the installer and follow the prompts.
3. Open Docker Desktop → **Settings → General** → enable **"Use the WSL 2 based engine"**.
4. Open Docker Desktop → **Settings → Resources → WSL Integration** → toggle on your WSL distro (e.g. Ubuntu).
5. Click **Apply & Restart**.

Open your WSL terminal and verify:
```bash
docker --version        # should print a version
docker compose version  # should print a version
```

If both commands work you are ready. Continue to Part 2.

### Quick-start: automated WSL setup + local API test

If you want to test the pipeline end-to-end without connecting to the production
database, use the automated script:

```bash
# From the pipeline directory in WSL:
bash deploy/wsl-setup-test.sh
```

The script automates Parts 2–4 and 7 for WSL — it copies files to `~/video-pipeline`,
starts a local Postgres + RTSP server, creates test data, builds the Docker image,
runs the pipeline, and runs `pipeline_validate.py`. See `deploy/wsl-setup-test.sh`
for details.

---

## Part 2 — Copy the pipeline files to the host

The pipeline files live on the **main server** at:
```
/paperclip/instances/default/projects/319bb925-1dd6-462a-bfed-0cf0b756c22f/fafd566b-fc04-4eb8-9f84-23fa0df4d17e/_default/
```

Choose the method that fits your setup.

---

### If your target host is a remote Linux server

**Option A — push from the main server via scp**

Run on the **main server** (replace `user@HOST` with the login and IP of the target host):

```bash
scp -r \
  /paperclip/instances/default/projects/319bb925-1dd6-462a-bfed-0cf0b756c22f/fafd566b-fc04-4eb8-9f84-23fa0df4d17e/_default/ \
  user@HOST:/opt/video-pipeline
```

**Option B — push from the main server via rsync (faster, skips unchanged files)**

```bash
rsync -avz --exclude '.env' \
  /paperclip/instances/default/projects/319bb925-1dd6-462a-bfed-0cf0b756c22f/fafd566b-fc04-4eb8-9f84-23fa0df4d17e/_default/ \
  user@HOST:/opt/video-pipeline/
```

Then on the target host verify the copy:

```bash
ls /opt/video-pipeline
# Should show: Dockerfile  DEPLOY.md  RUNBOOK.md  docker-compose.yml
#              .env.example  src/  deploy/  dashboard/
```

---

### If your target host is WSL on Windows

You do **not** need to know the WSL IP or `user@host`. Instead, **pull** the files from inside WSL.

**Quick start for WSL:**
Instead of manual file copy, run the automated script (from the pipeline directory):
```bash
bash deploy/wsl-setup-test.sh
```
This copies files, starts a local Postgres + RTSP server, builds the image, runs the
pipeline, and validates it. Jump to the script's output summary when it finishes.

If you prefer manual setup, use one of the options below.

**Option C — pull via scp from inside WSL (recommended for WSL)**

Open your WSL terminal and run (replace `server_user@SERVER_IP` with the login for the main server):

```bash
scp -r \
  server_user@SERVER_IP:/paperclip/instances/default/projects/319bb925-1dd6-462a-bfed-0cf0b756c22f/fafd566b-fc04-4eb8-9f84-23fa0df4d17e/_default/ \
  ~/video-pipeline
```

**Option D — pull via rsync from inside WSL**

```bash
rsync -avz --exclude '.env' \
  server_user@SERVER_IP:/paperclip/instances/default/projects/319bb925-1dd6-462a-bfed-0cf0b756c22f/fafd566b-fc04-4eb8-9f84-23fa0df4d17e/_default/ \
  ~/video-pipeline/
```

**Option E — copy via Windows File Explorer (no SSH needed)**

1. On the **main server**, zip the directory:
   ```bash
   cd /paperclip/instances/default/projects/319bb925-1dd6-462a-bfed-0cf0b756c22f/fafd566b-fc04-4eb8-9f84-23fa0df4d17e
   zip -r /tmp/video-pipeline.zip _default/
   ```
2. Download `/tmp/video-pipeline.zip` to your Windows machine (browser, WinSCP, or any SFTP client).
3. In Windows File Explorer, navigate to your WSL home folder:
   ```
   \\wsl$\Ubuntu\home\YOUR_USERNAME
   ```
   *(Replace `Ubuntu` with your actual distro name — visible in Docker Desktop or run `wsl --list` in PowerShell.)*
4. Paste and unzip the folder there. Rename the extracted folder to `video-pipeline`.

**Verify the copy in your WSL terminal:**

```bash
ls ~/video-pipeline
# Should show: Dockerfile  DEPLOY.md  RUNBOOK.md  docker-compose.yml
#              .env.example  src/  deploy/  dashboard/
```

> **Note for WSL users:** for the rest of this guide, replace every occurrence of
> `/opt/video-pipeline` with `~/video-pipeline`.

---

### Option F — Git clone (if the code is in a Git repo)

```bash
# On the target host (Linux or WSL):
git clone https://your-git-repo-url.git ~/video-pipeline
cd ~/video-pipeline
```

---

After copying, make sure the setup script is executable (Linux hosts only):

```bash
chmod +x /opt/video-pipeline/deploy/setup.sh
```

---

## Part 3 — Configure the environment file

On the **target host**, inside the `/opt/video-pipeline` directory:

```bash
cd /opt/video-pipeline
cp .env.example .env
nano .env          # or: vi .env
```

Fill in every value in `.env`. The minimum required fields are:

```
# Database — use ONE of the two options below
DB_HOST=192.168.1.100       # IP of the main server running Postgres
DB_PORT=5432
DB_NAME=maia
DB_USER=pipeline_user
DB_PASSWORD=YourStrongPassword

# At least one camera ID (must exist in the cameras table)
CAMERA_ID_1=cam-001
```

### Real DB API test profile (copy/paste)

If you only want to test the pipeline against your real DB via API, this is the
smallest working `.env`:

```dotenv
# Use this single DSN if you prefer (when set, DB_* is ignored):
# DATABASE_URL=postgresql://pipeline_user:password@db-host:5432/maia

DB_HOST=<real-db-host>
DB_PORT=5432
DB_NAME=<real-db-name>
DB_USER=<real-db-user>
DB_PASSWORD=<real-db-password>
CAMERA_ID_1=<camera-id-existing-in-cameras-table>

# Optional for user scoping:
# USER_ID_1=<existing-user-id>
```

Then run:

```bash
./deploy/validate-env.sh .env
docker compose build
docker compose up stream-1
```

For a clean-host smoke run that validates compose, builds the image, starts
`stream-1`, and tails logs for a fixed window:

```bash
chmod +x deploy/*.sh
./deploy/smoke-test.sh .env stream-1
```

If `stream-1` exits quickly, check logs for:
- `No camera config found` → `CAMERA_ID_1` or `USER_ID_1` does not match DB rows
- `DB connection failed` → DB host/port/credentials/network not reachable

Save and close the file.  **Never commit `.env` to Git.**

---

## Part 4 — Test WITHOUT the main server (standalone / offline mode)

This lets you verify Docker, the image build, and the pipeline logic before
touching the production database.

### 4a — Start a local test database

We use Docker to run a temporary Postgres database on the same host.

```bash
# Start a local Postgres container
docker run -d \
  --name test-db \
  -e POSTGRES_USER=pipeline_user \
  -e POSTGRES_PASSWORD=testpassword \
  -e POSTGRES_DB=maia \
  -p 5432:5432 \
  postgres:16

# Wait a few seconds for it to start, then verify
docker logs test-db | tail -5
# Should show: database system is ready to accept connections
```

### 4b — Create the schema and insert test data

```bash
# Connect to the test DB
docker exec -it test-db psql -U pipeline_user -d maia
```

Inside psql, paste and run:

```sql
-- Schema
CREATE TABLE users (
    id          TEXT PRIMARY KEY,
    preferences JSONB
);

CREATE TABLE cameras (
    id          TEXT PRIMARY KEY,
    user_id     TEXT NOT NULL REFERENCES users(id),
    stream_url  TEXT NOT NULL,
    stream_type TEXT NOT NULL DEFAULT 'rtsp',
    active      BOOLEAN NOT NULL DEFAULT true
);

CREATE TABLE missions (
    id          SERIAL PRIMARY KEY,
    camera_id   TEXT NOT NULL REFERENCES cameras(id),
    priority    INT DEFAULT 0,
    settings    JSONB
);

-- Test data
INSERT INTO users (id, preferences) VALUES ('user-test-1', '{}');

INSERT INTO cameras (id, user_id, stream_url, stream_type, active)
VALUES (
    'cam-test-1',
    'user-test-1',
    'rtsp://127.0.0.1:8554/test',   -- local test stream (see 4c)
    'rtsp',
    true
);

INSERT INTO missions (camera_id, priority, settings)
VALUES (
    'cam-test-1',
    1,
    '{"segment_seconds": 10, "fps": 25, "motion_threshold": 20}'
);
```

Type `\q` to exit psql.

### 4c — Start a fake RTSP test stream

This simulates a camera sending video.  It loops a sample video file as if it were a live camera.

```bash
# Install FFmpeg if not already present
sudo apt-get install -y ffmpeg

# Install a lightweight RTSP server
docker run -d \
  --name rtsp-server \
  --network host \
  -e MTX_PROTOCOLS=tcp \
  bluenviron/mediamtx:latest

# Generate a test video file (10 seconds, 1280x720, colour bars)
ffmpeg -f lavfi -i testsrc=size=1280x720:rate=25 -t 10 /tmp/test.mp4

# Push the test video into the RTSP server in a loop
ffmpeg -re -stream_loop -1 -i /tmp/test.mp4 \
  -c copy -f rtsp rtsp://127.0.0.1:8554/test &

echo "Test RTSP stream is running at rtsp://127.0.0.1:8554/test"
```

**Verify the test stream works:**

```bash
# Should print stream info without errors
ffprobe rtsp://127.0.0.1:8554/test
```

### 4d — Update .env to point at the local test DB

Edit `/opt/video-pipeline/.env`:

```
DB_HOST=127.0.0.1
DB_PORT=5432
DB_NAME=maia
DB_USER=pipeline_user
DB_PASSWORD=testpassword

CAMERA_ID_1=cam-test-1
LOG_LEVEL=DEBUG
```

### 4e — Build and run the pipeline

```bash
cd /opt/video-pipeline

# Build the Docker image (takes 2–5 minutes the first time)
docker compose build

# Start stream-1 (attached so you see logs immediately)
docker compose up stream-1
```

**What you should see in the logs:**

```
Fetching config for camera_id=cam-test-1 user_id=None
Pipeline starting  url=rtsp://127.0.0.1:8554/test  type=rtsp
Stream opened: rtsp://127.0.0.1:8554/test (RTSP)
Motion detected (area=...)
New segment: /data/clips/cam-test-1_1715000000.mp4
Rendering cam-test-1_1715000000.mp4 -> /data/rendered/cam-test-1_1715000000.mp4
AI result written to /data/rendered/cam-test-1_1715000000.json (0 detections)
```

**Verify clips were created:**

```bash
# In a second terminal
docker compose exec stream-1 ls /data/rendered/
# Should show .mp4 and .json files after ~10 seconds of motion
```

Press `Ctrl+C` to stop.  Run `docker compose down` to clean up containers.

### 4f — Stop the test helpers

```bash
# Kill the looping ffmpeg push
pkill -f "ffmpeg.*rtsp://127.0.0.1:8554/test" || true

# Stop test containers
docker stop rtsp-server test-db
docker rm rtsp-server test-db
```

---

## Part 5 — Connect to the main server

### 5a — Open the database port on the main server firewall

On the **main server**, allow the pipeline host IP through the Postgres port:

```bash
# UFW (Ubuntu default firewall)
sudo ufw allow from PIPELINE_HOST_IP to any port 5432

# Or iptables directly
sudo iptables -I INPUT -s PIPELINE_HOST_IP -p tcp --dport 5432 -j ACCEPT
```

Replace `PIPELINE_HOST_IP` with the actual IP address of the Linux host
running the pipeline containers.

### 5b — Create a dedicated DB user (recommended)

On the **main server**, run inside psql as a superuser:

```sql
-- Create a read/write user for the pipeline
CREATE USER pipeline_user WITH PASSWORD 'StrongPasswordHere';

-- Grant access to the pipeline tables only
GRANT SELECT ON cameras, missions, users TO pipeline_user;
```

### 5c — Allow remote connections in Postgres config (if not already)

On the **main server**, edit `/etc/postgresql/*/main/postgresql.conf`:

```
listen_addresses = '*'    # or the specific IP the main server should listen on
```

Edit `/etc/postgresql/*/main/pg_hba.conf` — add a line at the end:

```
host    maia    pipeline_user    PIPELINE_HOST_IP/32    md5
```

Reload Postgres:

```bash
sudo systemctl reload postgresql
```

### 5d — Update .env on the pipeline host

Edit `/opt/video-pipeline/.env` on the target host:

```
# Main server DB — replace with real values
DB_HOST=192.168.1.100          # or the public IP of your main server
DB_PORT=5432
DB_NAME=maia
DB_USER=pipeline_user
DB_PASSWORD=StrongPasswordHere

# Camera IDs exactly as they appear in the cameras table
CAMERA_ID_1=cam-001
# CAMERA_ID_2=cam-002   # uncomment to add streams

LOG_LEVEL=INFO
```

### 5e — Test the DB connection before starting the pipeline

```bash
# Install psql client on the pipeline host if needed
sudo apt-get install -y postgresql-client

# Test from the pipeline host
psql -h 192.168.1.100 -U pipeline_user -d maia -c "SELECT id FROM cameras LIMIT 3;"
# Should return rows, not a connection error
```

### 5f — Start the pipeline against the main server

```bash
cd /opt/video-pipeline

# Single stream
docker compose up -d stream-1

# All 5 streams
docker compose --profile full up -d

# Verify containers are running
docker compose ps

# Watch live logs
docker compose logs -f
```

---

## Part 6 — Everyday operations

### View logs

```bash
docker compose logs -f                   # all streams
docker compose logs -f stream-1          # single stream
docker compose logs --tail 100 stream-2  # last 100 lines
```

### Restart a single stream

```bash
docker compose restart stream-1
```

### Stop everything

```bash
docker compose down
```

### Update the pipeline to a new version

```bash
# Pull latest files (replace with rsync/scp if not using Git)
git -C /opt/video-pipeline pull

# Rebuild and restart (zero-downtime: stops then starts)
docker compose build
docker compose up -d
```

### Check where clips are stored

```bash
# Named volumes — find the actual path on disk
docker volume inspect video-pipeline_rendered
# Look for "Mountpoint" in the output, e.g. /var/lib/docker/volumes/video-pipeline_rendered/_data

# Or exec into a container
docker compose exec stream-1 ls /data/rendered/
```

---

---

## Part 7 — End-to-end validation

Run this after deploying the pipeline to verify every stage works correctly.

### Prerequisites

- Pipeline deployed and running (`docker compose up -d`)
- `.env` file configured with real DB credentials and camera IDs

### Run the validation script

```bash
cd /opt/video-pipeline
python3 deploy/pipeline_validate.py
```

For a targeted check:

```bash
# Quick DB connectivity test
python3 deploy/pipeline_validate.py --check-db

# Skip notification checks if readDB is not set up yet
python3 deploy/pipeline_validate.py --skip 3.4

# Validate a specific stream
python3 deploy/pipeline_validate.py --stream stream-1

# Full validation with verbose output
python3 deploy/pipeline_validate.py
```

### What each step validates

| Step | What is checked | Pass criteria |
|------|----------------|---------------|
| DB connectivity | Pipeline can reach the remote Postgres DB | psql connection succeeds |
| 3.1 — Stream reachability | Pipeline containers are running; MediaMTX API is reachable (if used) | Active containers, MediaMTX paths list contains streams |
| 3.2 — Ingest → chunker | Stream connection opened, camera config fetched, segments created | "Stream opened", "Fetching config", "New segment" in logs |
| 3.3 — Motion → YOLO → clip | Motion frames detected, clips rendered, YOLO inference runs | "Motion detected", "Rendering", "AI result written" in logs |
| 3.4 — Notification pipeline | readDB service reachable, SMS/email endpoints respond | HTTP 200 on send_sms and send_email |
| 3.5 — AI analysis | ONNX model loaded, inference produces detection results | "AI model loaded" in logs, .json files in rendered dir |

### Manual smoke test (no external DB required)

For a fully offline validation on a clean host:

```bash
# 1. Start local Postgres
docker run -d --name test-db \
  -e POSTGRES_USER=pipeline_user \
  -e POSTGRES_PASSWORD=testpassword \
  -e POSTGRES_DB=maia \
  -p 5432:5432 \
  postgres:16

# 2. Create schema and test data
docker exec test-db psql -U pipeline_user -d maia <<'SQL'
CREATE TABLE users (id TEXT PRIMARY KEY, preferences JSONB);
CREATE TABLE cameras (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), stream_url TEXT NOT NULL, stream_type TEXT NOT NULL DEFAULT 'rtsp', active BOOLEAN NOT NULL DEFAULT true);
CREATE TABLE missions (id SERIAL PRIMARY KEY, camera_id TEXT NOT NULL REFERENCES cameras(id), priority INT DEFAULT 0, settings JSONB);
INSERT INTO users (id, preferences) VALUES ('user-test-1', '{}');
INSERT INTO cameras (id, user_id, stream_url, stream_type, active) VALUES ('cam-test-1', 'user-test-1', 'rtsp://127.0.0.1:8554/test', 'rtsp', true);
INSERT INTO missions (camera_id, priority, settings) VALUES ('cam-test-1', 1, '{"segment_seconds": 10, "fps": 25, "motion_threshold": 20}');
SQL

# 3. Start MediaMTX test RTSP server
docker run -d --name rtsp-server --network host bluenviron/mediamtx:latest

# 4. Push test video stream
ffmpeg -f lavfi -i testsrc=size=1280x720:rate=25 -t 10 /tmp/test.mp4
ffmpeg -re -stream_loop -1 -i /tmp/test.mp4 -c copy -f rtsp rtsp://127.0.0.1:8554/test &

# 5. Configure .env for local test
cat > .env <<'EOF'
DB_HOST=127.0.0.1
DB_PORT=5432
DB_NAME=maia
DB_USER=pipeline_user
DB_PASSWORD=testpassword
CAMERA_ID_1=cam-test-1
LOG_LEVEL=DEBUG
EOF

# 6. Build and run pipeline
docker compose build
docker compose up -d stream-1

# 7. Run validation (wait ~15s for motion detection to kick in)
sleep 15
python3 deploy/pipeline_validate.py
```

### Expected validation output

```
INFO DB connectivity
INFO   ✓ DATABASE_URL configured
INFO ━ Step 3.1 — Stream reachability
INFO   ✓ 1 camera(s) configured: cam-test-1
INFO   ✓ 1 pipeline container(s) running
INFO   ✓   pipeline-stream-1: running
INFO ━ Step 3.2 — Ingest → chunker pipeline
INFO   ✓ [pipeline-stream-1] Stream connection established
INFO   ✓ [pipeline-stream-1] Camera config fetched from DB
INFO   ✓ [pipeline-stream-1] Segments being created
INFO   ✓ [pipeline-stream-1] No recent errors
INFO ━ Step 3.3 — Motion detection → YOLO → clip rendering
INFO   ✓ [pipeline-stream-1] Motion detected (12 time(s) in recent logs)
INFO   ✓ [pipeline-stream-1] Clip rendering active (3 clip(s))
INFO   ✓ [pipeline-stream-1] AI inference producing results (3 clip(s))
INFO   ✓ 3 rendered clip(s) available
INFO   ✓ 3 AI result file(s) available
INFO ━ Step 3.4 — Notification pipeline
INFO   ✓ readDB (localhost:5500) reachable
INFO   ✓ send_sms endpoint responds
INFO   ✓ send_email endpoint responds
INFO ━ Step 3.5 — AI analysis
INFO   ✓ [pipeline-stream-1] AI model loaded successfully
INFO   ✓ [pipeline-stream-1] YOLO producing results (0 detection(s) across recent clips)
INFO   ✓ AI model file exists at /models/detector.onnx
INFO
INFO ══════════════════════════════════════════════════
INFO All checks passed — pipeline is healthy.
INFO ══════════════════════════════════════════════════
```

## Troubleshooting quick reference

| Symptom | Cause | Fix |
|---|---|---|
| `CAMERA_ID env var is required` | `.env` not loaded | Check `.env` exists and has `CAMERA_ID_1=...` |
| `DB connection failed: could not connect to server` | Firewall or wrong host | Run the `psql` test in Step 5e; check `DB_HOST` |
| `Cannot open RTSP stream` | Wrong URL or camera offline | Test URL with `ffprobe rtsp://...` from the host |
| `No camera config found for camera_id=...` | Camera ID not in DB | Check spelling; run `SELECT id FROM cameras;` |
| Container exits immediately | Exception on startup | Run `docker compose logs stream-1` to see the error |
| Clips not appearing | No motion detected | Lower `motion_threshold` in the missions settings JSON |
| Permission denied on `/data` | Volume ownership issue | `docker compose exec stream-1 ls -la /data` |
