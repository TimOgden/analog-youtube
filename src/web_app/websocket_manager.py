# websocket_manager.py

from typing import Any

from fastapi import WebSocket
from starlette.websockets import WebSocketState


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
        media_type: str = "direct",
    ) -> bool:
        return await self.send(device_id, "SUBMIT", {
            "url": url,
            "title": title,
            "media_type": media_type,
        })

    async def pause(self, device_id: str) -> bool:
        return await self.send(device_id, "PAUSE")

    async def play_pause(self, device_id: str) -> bool:
        return await self.send(device_id, "PLAY_PAUSE")

    async def resume(self, device_id: str) -> bool:
        return await self.send(device_id, "RESUME")

    async def stop(self, device_id: str) -> bool:
        return await self.send(device_id, "STOP")


tv_connections = TVConnectionManager()