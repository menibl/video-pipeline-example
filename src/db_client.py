"""
Reads per-user / per-camera mission configuration from the remote database.
All credentials are supplied via environment variables; nothing is hardcoded.
"""

import os
import logging
from typing import Optional

import psycopg2
import psycopg2.extras

logger = logging.getLogger(__name__)


def _get_connection():
    dsn = os.environ.get("DATABASE_URL")
    if dsn:
        return psycopg2.connect(dsn)
    return psycopg2.connect(
        host=os.environ["DB_HOST"],
        port=int(os.environ.get("DB_PORT", 5432)),
        dbname=os.environ["DB_NAME"],
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        connect_timeout=10,
    )


def fetch_camera_config(camera_id: str, user_id: Optional[str] = None) -> dict:
    """
    Returns the mission/config row for the given camera_id.
    If user_id is supplied, the query is additionally scoped to that user.
    """
    query = """
        SELECT
            c.id            AS camera_id,
            c.stream_url,
            c.stream_type,
            m.settings      AS mission_settings,
            u.id            AS user_id,
            u.preferences   AS user_preferences
        FROM cameras c
        JOIN missions m ON m.camera_id = c.id
        JOIN users  u ON u.id = c.user_id
        WHERE c.id = %s
    """
    params = [camera_id]

    if user_id:
        query += " AND u.id = %s"
        params.append(user_id)

    query += " LIMIT 1"

    try:
        conn = _get_connection()
        with conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(query, params)
                row = cur.fetchone()
                if row is None:
                    raise ValueError(
                        f"No camera config found for camera_id={camera_id!r}"
                    )
                return dict(row)
    except psycopg2.OperationalError as exc:
        logger.error("DB connection failed: %s", exc)
        raise
    finally:
        try:
            conn.close()
        except Exception:
            pass


def fetch_active_cameras(max_streams: int = 5) -> list[dict]:
    """Returns up to max_streams active camera configs ordered by priority."""
    query = """
        SELECT
            c.id            AS camera_id,
            c.stream_url,
            c.stream_type,
            m.settings      AS mission_settings,
            u.id            AS user_id
        FROM cameras c
        JOIN missions m ON m.camera_id = c.id
        JOIN users  u ON u.id = c.user_id
        WHERE c.active = true
        ORDER BY m.priority DESC NULLS LAST
        LIMIT %s
    """
    try:
        conn = _get_connection()
        with conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(query, [max_streams])
                return [dict(r) for r in cur.fetchall()]
    except psycopg2.OperationalError as exc:
        logger.error("DB connection failed: %s", exc)
        raise
    finally:
        try:
            conn.close()
        except Exception:
            pass
