import sqlite3

import pytest

from src.db_utils import log_watch_time


@pytest.fixture
def watch_time_connection():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE videos (
            video_id TEXT PRIMARY KEY,
            source TEXT NOT NULL
        );
        CREATE TABLE playback_usage (
            device_id TEXT NOT NULL,
            video_id TEXT NOT NULL,
            source TEXT NOT NULL,
            watched_seconds REAL NOT NULL DEFAULT 0,
            last_watched_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (device_id, source, video_id)
        );
        INSERT INTO videos (video_id, source) VALUES ('video-1', 'youtube');
        """
    )
    yield conn
    conn.close()


def test_log_watch_time_accumulates_by_device_and_video(watch_time_connection):
    conn = watch_time_connection

    assert log_watch_time(conn, "tv-1", "video-1", 1.5) == 1.5
    assert log_watch_time(conn, "tv-1", "video-1", 2.25) == 3.75
    assert log_watch_time(conn, "tv-2", "video-1", 4) == 4


def test_log_watch_time_rejects_unknown_video(watch_time_connection):
    with pytest.raises(ValueError, match="Unknown video"):
        log_watch_time(watch_time_connection, "tv-1", "missing", 1)
