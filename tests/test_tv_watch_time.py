import pytest

from src.web_app.websocket_manager import WatchTimeTracker


def test_watch_timer_accumulates_updates_and_pause_resume():
    timer = WatchTimeTracker()

    timer.update("video-1", now=10)
    timer.update("video-1", now=14)
    timer.pause(now=16)

    assert timer.pending_seconds == 6
    assert timer.total_seconds == 6

    timer.update("video-1", now=30)
    timer.update("video-1", now=32)

    assert timer.pending_seconds == 8
    assert timer.total_seconds == 8


def test_watch_timer_caps_gaps_between_updates():
    timer = WatchTimeTracker()

    timer.update("video-1", now=0)
    timer.update("video-1", now=100)

    assert timer.pending_seconds == 10
    assert timer.total_seconds == 10


def test_watch_timer_rejects_video_switch_without_reset():
    timer = WatchTimeTracker()
    timer.update("video-1", now=0)

    with pytest.raises(ValueError, match="different video"):
        timer.update("video-2", now=1)
