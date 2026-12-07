# websocket_manager.py

from dataclasses import dataclass
from typing import Any

from fastapi import WebSocket
from starlette.websockets import WebSocketState


MAX_WATCH_UPDATE_DELTA_SECONDS = 10


@dataclass
class WatchTimeTracker:
    video_id: str | None = None
    last_update_at: float | None = None
    pending_seconds: float = 0
    total_seconds: float = 0

    def update(self, video_id: str, now: float) -> None:
        if self.video_id is None:
            self.video_id = video_id
        elif self.video_id != video_id:
            raise ValueError("Cannot update a different video in the same watch session")

        self._accumulate(now)
        self.last_update_at = now

    def pause(self, now: float) -> None:
        self._accumulate(now)
        self.last_update_at = None

    def reset(self) -> None:
        self.video_id = None
        self.last_update_at = None
        self.pending_seconds = 0
        self.total_seconds = 0

    def _accumulate(self, now: float) -> None:
        if self.last_update_at is None:
            return

        elapsed = max(0, now - self.last_update_at)
        self.pending_seconds += min(elapsed, MAX_WATCH_UPDATE_DELTA_SECONDS)
        self.total_seconds += min(elapsed, MAX_WATCH_UPDATE_DELTA_SECONDS)


class TVConnectionManager:
    def __init__(self):
        self.connections: dict[str, WebSocket] = {}

    def register(self, device_id: str, websocket: WebSocket):
        self.connections[device_id] = websocket

    def unregister(self, device_id: str, websocket: WebSocket):
        # Avoid removing a newer connection if this one was replaced.
        if self.connections.get(device_id) is websocket:
            del self.connections[device_id]

    def is_connected(self, device_id: str) -> bool:
        websocket = self.connections.get(device_id)
        return (
            websocket is not None
            and websocket.application_state == WebSocketState.CONNECTED
        )

    async def send(
        self,
        device_id: str,
        message_type: str,
        payload: dict[str, Any] | None = None,
    ) -> bool:
        websocket = self.connections.get(device_id)

        if not websocket:
            return False

        if websocket.application_state != WebSocketState.CONNECTED:
            self.unregister(device_id, websocket)
            return False

        try:
            await websocket.send_json({
                "protocol_version": 1,
                "type": message_type,
                "payload": payload or {},
            })
            return True
        except (RuntimeError, OSError):
            self.unregister(device_id, websocket)
            return False

    async def submit(
        self,
        device_id: str,
        url: str,
        title: str,
        video_id: str,
        media_type: str = "direct",
    ) -> bool:
        return await self.send(device_id, "SUBMIT", {
            "url": url,
            "title": title,
            "media_type": media_type,
            "video_id": video_id,
        })


tv_connections = TVConnectionManager()