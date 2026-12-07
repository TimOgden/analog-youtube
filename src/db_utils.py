from contextlib import contextmanager
import os
import pathlib
import sqlite3
import logging
from typing import Iterator

DATABASE_PATH = pathlib.Path(os.getenv('database_path', './data/analog-youtube.db'))
SCHEMA_PATH = pathlib.Path(os.getenv('schema_path', './schema/schema.sql'))
UPDATES_PATH = pathlib.Path(os.getenv('updates_path', './schema/updates.sql'))

logger = logging.getLogger()

def initialize_database() -> None:
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    SCHEMA_PATH.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(DATABASE_PATH) as connection:
        connection.execute("PRAGMA journal_mode=WAL")

        with open(SCHEMA_PATH, 'r') as f:
            connection.executescript(f.read())

        with open(UPDATES_PATH, 'r') as f:
            connection.executescript(f.read())

        connection.commit()


@contextmanager
def get_connection(test: bool = False) -> Iterator[sqlite3.Connection]:
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        if test:
            connection.rollback()
        else:
            connection.close()


def log_watch_time(conn: sqlite3.Connection, device_id: str, video_id: str,
                   elapsed_time: float) -> float:
    # video = conn.execute(
    #     "SELECT source FROM videos WHERE video_id = ?",
    #     (video_id,),
    # ).fetchone()
    # if video is None:
    #     raise ValueError(f"Unknown video: {video_id}")

    conn.execute(
        """
        INSERT INTO playback_usage (device_id, video_id, watched_seconds)
        VALUES (?, ?, ?)
        ON CONFLICT(device_id, video_id) DO UPDATE SET
            watched_seconds = playback_usage.watched_seconds + excluded.watched_seconds,
            last_watched_at = CURRENT_TIMESTAMP
        """,
        (device_id, video_id, elapsed_time),
    )
    total = conn.execute(
        """
        SELECT watched_seconds
        FROM playback_usage
        WHERE device_id = ? AND video_id = ?
        """,
        (device_id, video_id),
    ).fetchone()

    logger.info(f'Logged {elapsed_time:.2f} seconds to device {device_id} video {video_id}' \
                f' for a total of {total["watched_seconds"]:.2f} seconds')
    return float(total["watched_seconds"])
