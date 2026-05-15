# Video Pipeline Docker Setup

This project runs one pipeline worker per camera in Docker, with configuration
loaded from a real Postgres database.

## Quick test with real DB

```bash
cp .env.example .env
./deploy/validate-env.sh .env
```

Set at least these values in `.env`:

```dotenv
# Either DATABASE_URL OR DB_* fields
DB_HOST=<postgres-host-or-ip>
DB_PORT=5432
DB_NAME=<database-name>
DB_USER=<database-user>
DB_PASSWORD=<database-password>

# Required: camera ID that already exists in cameras.id
CAMERA_ID_1=<existing-camera-id>

# Optional: constrain to one user
# USER_ID_1=<existing-user-id>
```

Run one stream:

```bash
docker compose build
docker compose up stream-1
```

Run the clean-host smoke check:

```bash
chmod +x deploy/*.sh
./deploy/smoke-test.sh .env stream-1
```

See `RUNBOOK.md` for full Linux/WSL deployment and multi-stream execution.
