CREATE TABLE IF NOT EXISTS videos (
    video_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    source TEXT NOT NULL,
    thumbnail_path TEXT NOT NULL,
    video_url TEXT,
    playlist_id TEXT,
    video_path TEXT,
    author_name TEXT
);

CREATE TABLE IF NOT EXISTS playback_usage (
    device_id             TEXT NOT NULL,
    video_id              TEXT NOT NULL,
    watched_seconds       REAL NOT NULL DEFAULT 0,
    last_position_seconds REAL,
    created_at            DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_watched_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (device_id, video_id)
);