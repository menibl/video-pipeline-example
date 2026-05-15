#!/usr/bin/env python3
"""
Video Pipeline — End-to-end validation runner.

Usage:
  python deploy/pipeline_validate.py [--env .env] [--stream stream-1] [--check-db]

Checks all 5 phases of the pipeline without requiring the pipeline to be
actively re-deployed.  Designed to be run on the pipeline host.

Exit code: 0 = all checks pass, 1 = warnings (partial), 2 = failures.
"""

import argparse
import json
import logging
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional

logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s %(message)s",
)
log = logging.getLogger("validate")

# ── Helpers ──────────────────────────────────────────────────────────────────


def ok(msg: str) -> None:
    log.info("  ✓ %s", msg)


def warn(msg: str) -> None:
    log.warning("  ⚠ %s", msg)


def fail(msg: str) -> None:
    log.error("  ✗ %s", msg)


def run(cmd: list[str], **kwargs) -> subprocess.CompletedProcess:
    kwargs.setdefault("capture_output", True)
    kwargs.setdefault("text", True)
    return subprocess.run(cmd, **kwargs)


def has_docker() -> bool:
    return run(["docker", "--version"]).returncode == 0


def docker_ps(filter_name: str) -> list[dict]:
    """Returns running containers whose name contains filter_name."""
    r = run(
        ["docker", "ps", "--format", "{{json .}}"],
    )
    if r.returncode != 0:
        return []
    containers = []
    for line in r.stdout.strip().splitlines():
        try:
            c = json.loads(line)
            if filter_name in c.get("Names", ""):
                containers.append(c)
        except json.JSONDecodeError:
            continue
    return containers


def docker_logs(container: str, tail: int = 50) -> str:
    r = run(["docker", "logs", "--tail", str(tail), container])
    return r.stdout if r.returncode == 0 else ""


def check_binary(name: str) -> bool:
    return run(["which", name]).returncode == 0


def load_env(env_path: str) -> dict:
    env = {}
    if not Path(env_path).exists():
        return env
    for line in Path(env_path).read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        env[key.strip()] = val.strip().strip('"').strip("'")
    return env


# ── Step-specific checks ─────────────────────────────────────────────────────


def check_step_3_1_stream_reachability(env: dict) -> int:
    """Verify RTSP/RTMP streams reach the pipeline host and MediaMTX (if running)."""
    errors = 0
    log.info("━ Step 3.1 — Stream reachability")

    cameras = [
        env.get(f"CAMERA_ID_{i}")
        for i in range(1, 6)
        if env.get(f"CAMERA_ID_{i}")
    ]

    if not cameras:
        warn("No CAMERA_ID env vars found — skipping stream URL checks")
    else:
        ok(f"{len(cameras)} camera(s) configured: {', '.join(cameras)}")

    # 3.1a — Check pipeline containers are running
    containers = docker_ps("pipeline-stream")
    if containers:
        ok(f"{len(containers)} pipeline container(s) running")
        for c in containers:
            name = c.get("Names", "?")
            status = c.get("Status", "?")
            ok(f"  {name}: {status}")
    else:
        warn("No pipeline containers running — deploy with `docker compose up -d` first")
        errors += 1

    # 3.1b — Check MediaMTX is reachable (port 8554 or its API on 9997)
    mtmx_api = "http://localhost:9997"
    r = run(["curl", "-sf", f"{mtmx_api}/v3/paths/list"])
    if r.returncode == 0:
        try:
            paths = json.loads(r.stdout)
            active = [
                p
                for p in paths.get("items", [])
                if p.get("source", {}).get("type") in ("rtsp", "rtmp")
            ]
            ok(f"MediaMTX reachable ({len(active)} active path(s))")
            for p in active:
                ok(f"  {p.get('name', '?')}: {p.get('source', {})}")
        except json.JSONDecodeError:
            ok("MediaMTX reachable (path list response non-JSON)")
    else:
        warn("MediaMTX API not reachable at localhost:9997 — not required if pipeline connects directly to cameras")

    return errors


def check_step_3_2_ingest_chunker(env: dict) -> int:
    """Verify the pipeline ingests streams and produces segments."""
    errors = 0
    log.info("━ Step 3.2 — Ingest → chunker pipeline")

    containers = docker_ps("pipeline-stream")
    if not containers:
        fail("No pipeline containers — cannot verify ingest")
        return errors + 1

    for c in containers:
        name = c.get("Names", "?")
        logs = docker_logs(name)

        # Check for successful stream connections
        if "Stream opened" in logs:
            ok(f"[{name}] Stream connection established")
        else:
            warn(f"[{name}] No 'Stream opened' in recent logs — may not have connected yet")

        # Check for successful config fetch
        if "Fetching config for camera_id" in logs:
            ok(f"[{name}] Camera config fetched from DB")
        else:
            warn(f"[{name}] No config fetch in recent logs — check DB connection")

        # Check for segment creation
        if "New segment:" in logs:
            ok(f"[{name}] Segments being created")
        else:
            warn(f"[{name}] No segments created yet — may need motion to trigger")

        # Check for errors
        error_lines = [l for l in logs.splitlines() if "ERROR" in l]
        if error_lines:
            warn(f"[{name}] {len(error_lines)} error(s) in recent logs:")
            for l in error_lines[-3:]:
                warn(f"  {l.strip()}")
        else:
            ok(f"[{name}] No recent errors")

        # Check for DB failures
        if "DB connection failed" in logs:
            fail(f"[{name}] Database connection failure detected")
            errors += 1

        if "Cannot open" in logs:
            fail(f"[{name}] Cannot open stream — check RTSP/RTMP URL")
            errors += 1

    return errors


def check_step_3_3_motion_yolo_clip(env: dict) -> int:
    """Verify motion detection triggers clip rendering with YOLO inference."""
    errors = 0
    log.info("━ Step 3.3 — Motion detection → YOLO → clip rendering")

    containers = docker_ps("pipeline-stream")

    # 3.3a — Check motion detection in logs
    motion_found = False
    render_found = False
    ai_found = False
    all_logs = ""

    for c in containers:
        name = c.get("Names", "?")
        logs = docker_logs(name, tail=200)
        all_logs += logs

        if "Motion detected" in logs:
            motion_found = True
            # Count detections
            counts = logs.count("Motion detected")
            ok(f"[{name}] Motion detected ({counts} time(s) in recent logs)")

        if "Rendering" in logs and "->" in logs:
            render_found = True
            render_lines = [l for l in logs.splitlines() if "Rendering" in l]
            ok(f"[{name}] Clip rendering active ({len(render_lines)} clip(s))")

        if "AI result written" in logs:
            ai_found = True
            ai_lines = [l for l in logs.splitlines() if "AI result written" in l]
            ok(f"[{name}] AI inference producing results ({len(ai_lines)} clip(s))")

    if not motion_found:
        warn("No motion detected in any container — may need to adjust motion_threshold or verify stream has activity")

    if not render_found:
        warn("No clip rendering detected — motion may not have triggered yet")

    if not ai_found:
        warn("No AI results — model may be unavailable or no clips processed yet")

    # 3.3b — Check rendered output files via Docker volume
    if containers:
        first = containers[0]["Names"]
        r = run(["docker", "compose", "exec", "-T", first, "ls", "/data/rendered/"],
                cwd=os.path.dirname(os.path.abspath(__file__)) + "/..")
        if r.returncode == 0:
            files = [f for f in r.stdout.strip().splitlines() if f]
            mp4s = [f for f in files if f.endswith(".mp4")]
            jsons = [f for f in files if f.endswith(".json")]
            if mp4s:
                ok(f"{len(mp4s)} rendered clip(s) available")
            else:
                warn("No rendered clips in /data/rendered/ yet")
            if jsons:
                ok(f"{len(jsons)} AI result file(s) available")
            else:
                warn("No AI result files in /data/rendered/")
        else:
            warn("Could not exec into container to check rendered files")

    return errors


def check_step_3_4_notification_pipeline(env: dict) -> int:
    """Verify notification channels (push, SMS, email) are operational."""
    errors = 0
    log.info("━ Step 3.4 — Notification pipeline")

    # 3.4a — Check readDB Flask service
    r = run(["curl", "-sf", "http://localhost:5500/health"])
    if r.returncode == 0:
        ok("readDB (localhost:5500) reachable")
    else:
        warn("readDB not reachable on localhost:5500 — SMS/email notifications depend on it")
        errors += 1

    # 3.4b — Check readDB send_sms endpoint
    r = run(["curl", "-sf", "-o", "/dev/null", "-w", "%{http_code}",
             "-X", "POST", "http://localhost:5500/send_sms",
             "-H", "content-type: application/json",
             "-d", '{"phone":"+00000000000","message":"MAIA validation test"}'])
    if r.returncode == 0 and r.stdout.strip() in ("200", "201", "202"):
        ok("send_sms endpoint responds")
    else:
        warn("send_sms endpoint not responding (code: %s)", r.stdout.strip())
        errors += 1

    # 3.4c — Check readDB send_email endpoint
    r = run(["curl", "-sf", "-o", "/dev/null", "-w", "%{http_code}",
             "-X", "POST", "http://localhost:5500/send_email",
             "-H", "content-type: application/json",
             "-d", '{"to":"test@example.com","subject":"MAIA validate","body":"test"}'])
    if r.returncode == 0 and r.stdout.strip() in ("200", "201", "202"):
        ok("send_email endpoint responds")
    else:
        warn("send_email endpoint not responding (code: %s)", r.stdout.strip())
        errors += 1

    return errors


def check_step_3_5_ai_analysis(env: dict) -> int:
    """Verify AI model loading and inference output quality."""
    errors = 0
    log.info("━ Step 3.5 — AI analysis")

    containers = docker_ps("pipeline-stream")

    # 3.5a — Check if AI model is loaded
    model_in_env = env.get("AI_MODEL_PATH", "/models/detector.onnx")
    model_in_any_container = False

    for c in containers:
        name = c.get("Names", "?")
        logs = docker_logs(name, tail=100)

        if "AI model loaded from" in logs:
            model_in_any_container = True
            ok(f"[{name}] AI model loaded successfully")

        if "AI processing disabled" in logs or "Model not found" in logs:
            warn(f"[{name}] AI model not found at {model_in_env} — inference disabled")
            errors += 1

        if "Inference error on" in logs:
            fail(f"[{name}] AI inference errors detected — check model compatibility")
            errors += 1

        # Check for YOLO detection results
        detections = re.findall(r"AI result written to.*\((\d+) detections\)", logs)
        if detections:
            total = sum(int(d) for d in detections)
            ok(f"[{name}] YOLO producing results ({total} detection(s) across recent clips)")

    if not model_in_any_container and containers:
        warn("AI model not loaded in any container — check AI_MODEL_PATH")

    # 3.5b — Verify model file exists in the models volume
    if containers:
        first = containers[0]["Names"]
        r = run(["docker", "exec", first, "test", "-f", model_in_env])
        if r.returncode == 0:
            ok(f"AI model file exists at {model_in_env}")
        else:
            warn(f"AI model file not found at {model_in_env} — mount an ONNX model or set AI_MODEL_PATH")

    return errors


# ── DB connectivity check (standalone) ──────────────────────────────────────


def check_db_connectivity(env: dict) -> int:
    """Quick-check that the pipeline can reach its database."""
    errors = 0
    log.info("━ Database connectivity")

    dsn = env.get("DATABASE_URL")
    if dsn:
        ok("DATABASE_URL configured")
    elif all(k in env for k in ("DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD")):
        ok("DB_* fields configured (host=%s, db=%s)", env.get("DB_HOST"), env.get("DB_NAME"))
    else:
        fail("No database connection configured — check .env")
        return errors + 1

    # Try psql if installed
    if check_binary("psql"):
        host = env.get("DB_HOST")
        user = env.get("DB_USER")
        db = env.get("DB_NAME")
        pw = env.get("DB_PASSWORD")
        if all([host, user, db, pw]):
            r = run(
                ["psql", "-h", host, "-U", user, "-d", db, "-c", "SELECT 1 AS ok"],
                env={**os.environ, "PGPASSWORD": pw},
            )
            if r.returncode == 0:
                ok("psql connection successful")
            else:
                fail("psql connection failed — check DB host/credentials/firewall")
                errors += 1
        elif dsn:
            r = run(["psql", dsn, "-c", "SELECT 1 AS ok"])
            if r.returncode == 0:
                ok("psql connection successful (via DATABASE_URL)")
            else:
                fail("psql connection failed — check DATABASE_URL")
                errors += 1
    else:
        warn("psql not installed — install postgresql-client for DB connectivity test")

    return errors


# ── Main ─────────────────────────────────────────────────────────────────────


def main() -> int:
    parser = argparse.ArgumentParser(description="Video pipeline end-to-end validation")
    parser.add_argument("--env", default=".env", help="Path to .env file")
    parser.add_argument("--stream", default=None, help="Specific stream to check (e.g. stream-1)")
    parser.add_argument("--check-db", action="store_true", help="Run standalone DB connectivity check")
    parser.add_argument("--skip", nargs="*", default=[], help="Skip specific steps (3.1, 3.2, etc.)")
    args = parser.parse_args()

    if not Path(args.env).exists():
        log.error("Environment file not found: %s", args.env)
        log.error("Copy .env.example to .env and fill in your values.")
        return 2

    env = load_env(args.env)

    if not has_docker():
        log.warning("Docker not available — running in offline/validation mode")
        log.warning("Only DB and source-level checks will be performed.")
        log.warning("For full validation, run this script on the pipeline host.")

    total_errors = 0

    # DB connectivity (always useful)
    total_errors += check_db_connectivity(env)

    # Step 3.1 — Stream reachability
    if "3.1" not in args.skip and has_docker():
        total_errors += check_step_3_1_stream_reachability(env)

    # Step 3.2 — Ingest → chunker
    if "3.2" not in args.skip and has_docker():
        total_errors += check_step_3_2_ingest_chunker(env)

    # Step 3.3 — Motion → YOLO → clip
    if "3.3" not in args.skip and has_docker():
        total_errors += check_step_3_3_motion_yolo_clip(env)

    # Step 3.4 — Notifications
    if "3.4" not in args.skip:
        total_errors += check_step_3_4_notification_pipeline(env)

    # Step 3.5 — AI analysis
    if "3.5" not in args.skip and has_docker():
        total_errors += check_step_3_5_ai_analysis(env)

    # Summary
    log.info("")
    log.info("═" * 50)
    if total_errors == 0:
        log.info("All checks passed — pipeline is healthy.")
    else:
        log.warning("%s check(s) reported issues — review warnings above.", total_errors)
    log.info("═" * 50)

    return 0 if total_errors == 0 else (1 if total_errors < 3 else 2)


if __name__ == "__main__":
    sys.exit(main())
