# tv_websocket.py

import logging
import time

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from src.db_utils import get_connection, log_watch_time
from src.web_app.websocket_manager import WatchTimeTracker, tv_connections


logger = logging.getLogger()

router = APIRouter()


async def authenticate_device(device_id: str, token: str) -> bool:
    """
    Replace this with your actual device-token lookup.
    Verify that the token belongs to this device and hasn't been revoked.
    """
    # return await verify_device_token(device_id, token)
    raise NotImplementedError("Device authentication not implemented yet")


async def flush_watch_time(device_id: str, tracker: WatchTimeTracker) -> None:
    if tracker.video_id is None or tracker.pending_seconds <= 0:
        return

    with get_connection() as conn:
        log_watch_time(
            conn,
            device_id,
            tracker.video_id,
            elapsed_time=tracker.pending_seconds,
        )
    tracker.pending_seconds = 0


async def send_watch_response(
    websocket: WebSocket,
    message_type: str,
    video_id: str,
    total_seconds: float,
) -> None:
    await websocket.send_json({
        "protocol_version": 1,
        "type": message_type,
        "payload": {
            "videoId": video_id,
            "totalSeconds": total_seconds,
        },
    })


@router.websocket("/ws/tv/{device_id}")
async def tv_websocket(websocket: WebSocket, device_id: str):
    await websocket.accept()

    authenticated = False
    watch_timer = WatchTimeTracker()

    try:
        while True:
            message = await websocket.receive_json()

            message_type = message.get("type")
            payload = message.get("payload") or {}
            video_id = payload.get("videoId")

            if message.get("protocol_version") != 1:
                await websocket.close(code=1002, reason="Unsupported protocol")
                return

            # Authentication handshake
            if not authenticated:
                if message_type != "AUTH":
                    await websocket.close(code=1008, reason="Authentication required")
                    return

                # valid = await authenticate_device(
                #     device_id,
                #     payload.get("device_token", ""),
                # )
                valid = True  # For now, we just accept any device_id and token.

                if not valid:
                    await websocket.send_json({
                        "protocol_version": 1,
                        "type": "AUTH_FAILED",
                        "payload": {},
                    })
                    await websocket.close(code=1008)
                    return

                authenticated = True
                tv_connections.register(device_id, websocket)

                await websocket.send_json({
                    "protocol_version": 1,
                    "type": "AUTH_OK",
                    "payload": {},
                })

                continue

            # Messages received from an authenticated TV
            if message_type == "DEVICE_READY":
                logger.info(f"TV {device_id} is ready")

            elif message_type == "PLAYBACK_EVENT":
                if payload['event'] == 'STARTED':
                    watch_timer.video_id = payload['videoId']

            elif message_type == "HEARTBEAT":
                await tv_connections.send(device_id, "HEARTBEAT_ACK")

            elif message_type == "WATCH_UPDATE":
                if not isinstance(video_id, str) or not video_id:
                    logger.warning("WATCH_UPDATE from %s has no videoId", device_id)
                    continue
                watch_timer.video_id = video_id

                now = time.monotonic()
                if watch_timer.video_id not in (None, video_id):
                    watch_timer.pause(now)
                    await flush_watch_time(device_id, watch_timer)
                    watch_timer.reset()

                watch_timer.update(video_id, now)

            elif message_type in ("WATCH_PAUSE", "WATCH_END"):
                if not isinstance(video_id, str) or video_id != watch_timer.video_id:
                    logger.warning(
                        "%s from %s does not match the active video",
                        message_type,
                        device_id,
                    )
                    continue

                watch_timer.pause(time.monotonic())
                await flush_watch_time(device_id, watch_timer)

            else:
                logger.info(f"Unknown message from {device_id}: {message}")

    except WebSocketDisconnect:
        watch_timer.pause(time.monotonic())
        await flush_watch_time(device_id, watch_timer)

    finally:
        if authenticated:
            tv_connections.unregister(device_id, websocket)
            if watch_timer.video_id is not None:
                watch_timer.pause(time.monotonic())
                await flush_watch_time(device_id, watch_timer)
