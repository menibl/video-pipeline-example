#!/usr/bin/env bash
# WSL Setup + Local API Test for Video Pipeline
#
# Usage:
#   In WSL (Ubuntu/Debian distro), after Docker Desktop is installed:
#     bash deploy/wsl-setup-test.sh
#
# What this does:
#   1. Verifies WSL + Docker Desktop environment
#   2. Creates ~/video-pipeline and copies all files there
#   3. Starts a local test Postgres + RTSP server (MediaMTX)
#   4. Creates test database schema and seed data
#   5. Configures .env for local testing
#   6. Builds the Docker image and runs stream-1
#   7. Runs the end-to-end validation script
#   8. Reports results and offers cleanup

set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
PIPELINE_DIR="$HOME/video-pipeline"
TEST_DURATION="${TEST_DURATION:-30}"
COMPOSE_PROJECT="${COMPOSE_PROJECT:-video-pipeline-wsl-test}"

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'
info()  { echo -e "${GREEN}[INFO]${NC} $*"; }
warn()  { echo -e "${YELLOW}[WARN]${NC} $*"; }
error() { echo -e "${RED}[ERROR]${NC} $*"; }

cleanup() {
  local exit_code=$?
  info "Cleaning up test containers..."
  docker compose -p "$COMPOSE_PROJECT" down --remove-orphans 2>/dev/null || true
  docker stop rtsp-server-wsl-test test-db-wsl-test 2>/dev/null || true
  docker rm rtsp-server-wsl-test test-db-wsl-test 2>/dev/null || true
  pkill -f "ffmpeg.*rtsp://127.0.0.1:8554/test" 2>/dev/null || true
  info "Cleanup complete."
  exit "$exit_code"
}
trap cleanup EXIT

echo "====================================================="
echo "  Video Pipeline — WSL Setup + Local API Test"
echo "====================================================="
echo ""

# ── Step 1: Verify environment ────────────────────────────────────────────────
info "Step 1: Verifying environment..."

# Check if running under WSL
if ! grep -qi microsoft /proc/version 2>/dev/null; then
  warn "Not running under WSL. This script is designed for WSL2."
  warn "Continuing anyway — adjust paths if needed."
fi

# Check Docker
if ! command -v docker &>/dev/null; then
  error "Docker not found. Install Docker Desktop for Windows with WSL2 backend."
  error "See: https://docs.docker.com/desktop/wsl/"
  exit 1
fi

if ! docker info &>/dev/null; then
  error "Docker daemon not running. Start Docker Desktop and try again."
  exit 1
fi
info "Docker: $(docker --version)"
info "Compose: $(docker compose version)"

# Check and install ffmpeg
if ! command -v ffmpeg &>/dev/null; then
  info "Installing ffmpeg..."
  sudo apt-get update -q && sudo apt-get install -y --no-install-recommends ffmpeg
fi
info "ffmpeg: $(ffmpeg -version 2>&1 | head -1)"

# ── Step 2: Copy pipeline files ───────────────────────────────────────────────
info ""
info "Step 2: Copying pipeline files to ~/video-pipeline..."
mkdir -p "$PIPELINE_DIR"
rsync -avz --exclude '.env' --exclude 'deploy/wsl-setup-test.sh' \
  "$SCRIPT_DIR/" "$PIPELINE_DIR/" 2>/dev/null || \
  cp -r "$SCRIPT_DIR"/* "$PIPELINE_DIR/" 2>/dev/null || {
    error "Failed to copy pipeline files. Run this script from the pipeline directory."
    info "Try: cd video-pipeline && bash deploy/wsl-setup-test.sh"
    exit 1
  }
chmod +x "$PIPELINE_DIR/deploy/"*.sh 2>/dev/null || true
info "Files copied to $PIPELINE_DIR"

# ── Step 3: Start local test Postgres ─────────────────────────────────────────
info ""
info "Step 3: Starting local test database (Postgres 16)..."
docker rm -f test-db-wsl-test 2>/dev/null || true
docker run -d \
  --name test-db-wsl-test \
  -e POSTGRES_USER=pipeline_user \
  -e POSTGRES_PASSWORD=testpassword \
  -e POSTGRES_DB=maia \
  -p 5432:5432 \
  postgres:16

info "Waiting for Postgres to be ready..."
for i in $(seq 1 30); do
  if docker exec test-db-wsl-test pg_isready -U pipeline_user &>/dev/null; then
    info "Postgres is ready."
    break
  fi
  sleep 1
done

info "Creating test schema and seed data..."
docker exec -i test-db-wsl-test psql -U pipeline_user -d maia <<'SQL'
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
INSERT INTO users (id, preferences) VALUES ('user-test-1', '{}');
INSERT INTO cameras (id, user_id, stream_url, stream_type, active)
VALUES ('cam-test-1', 'user-test-1', 'rtsp://127.0.0.1:8554/test', 'rtsp', true);
INSERT INTO missions (camera_id, priority, settings)
VALUES ('cam-test-1', 1, '{"segment_seconds": 10, "fps": 25, "motion_threshold": 20}');
SQL
info "Test database ready with camera 'cam-test-1'."

# ── Step 4: Start local RTSP server ───────────────────────────────────────────
info ""
info "Step 4: Starting local RTSP server (MediaMTX)..."

docker rm -f rtsp-server-wsl-test 2>/dev/null || true
docker run -d \
  --name rtsp-server-wsl-test \
  --network host \
  -e MTX_PROTOCOLS=tcp \
  bluenviron/mediamtx:latest

info "Waiting for MediaMTX..."
sleep 3

info "Generating test video and pushing to RTSP server..."
ffmpeg -f lavfi -i testsrc=size=1280x720:rate=25 -t 10 /tmp/video-pipeline-test.mp4 2>/dev/null
ffmpeg -re -stream_loop -1 -i /tmp/video-pipeline-test.mp4 \
  -c copy -f rtsp rtsp://127.0.0.1:8554/test &>/dev/null &
FFMPEG_PID=$!
info "Test RTSP stream running at rtsp://127.0.0.1:8554/test"

# ── Step 5: Configure .env for local testing ──────────────────────────────────
info ""
info "Step 5: Configuring .env for local API test..."
cd "$PIPELINE_DIR"
cat > .env <<'EOF'
DB_HOST=127.0.0.1
DB_PORT=5432
DB_NAME=maia
DB_USER=pipeline_user
DB_PASSWORD=testpassword
CAMERA_ID_1=cam-test-1
LOG_LEVEL=DEBUG
EOF
info ".env configured for local Postgres + RTSP."

# ── Step 6: Build and run the pipeline ────────────────────────────────────────
info ""
info "Step 6: Building Docker image and starting pipeline..."
export COMPOSE_PROJECT_NAME="$COMPOSE_PROJECT"

info "Building image (first build may take 2-5 minutes)..."
docker compose build 2>&1 | tail -5

info "Starting stream-1..."
docker compose up -d stream-1

info "Waiting ${TEST_DURATION}s for pipeline to process video..."
sleep "$TEST_DURATION"

info "Container status:"
docker compose ps

info "Recent logs:"
docker compose logs --tail 50 stream-1

# ── Step 7: Run validation ────────────────────────────────────────────────────
info ""
info "Step 7: Running end-to-end validation..."
cd "$PIPELINE_DIR"

# Install psql client if needed for validation
if ! command -v psql &>/dev/null; then
  warn "psql not installed — installing postgresql-client for validation..."
  sudo apt-get install -y --no-install-recommends postgresql-client
fi

# Run validation script
python3 deploy/pipeline_validate.py 2>&1 || true

# ── Step 8: Summary ───────────────────────────────────────────────────────────
info ""
info "====================================================="
info "  WSL Setup + Local API Test Complete"
info "====================================================="
echo ""
info "Pipeline files:      $PIPELINE_DIR"
info "Docker image:        video-pipeline:latest"
info "Stream URL:          rtsp://127.0.0.1:8554/test"
info "Database:            postgresql://pipeline_user:testpassword@127.0.0.1:5432/maia"
info ""
info "To inspect rendered clips:"
info "  docker compose exec stream-1 ls /data/rendered/"
echo ""
info "To tail pipeline logs:"
info "  cd ~/video-pipeline && docker compose logs -f"
echo ""
info "To stop everything:"
info "  cd ~/video-pipeline && docker compose down"
info "  docker stop test-db-wsl-test rtsp-server-wsl-test"
info "  docker rm test-db-wsl-test rtsp-server-wsl-test"
echo ""
info "To run against the real API (production DB):"
info "  1. Edit ~/video-pipeline/.env with production DB credentials"
info "  2. docker compose build"
info "  3. docker compose up -d"
echo ""
info "For detailed WSL deployment instructions, see RUNBOOK.md (Part 1)."
