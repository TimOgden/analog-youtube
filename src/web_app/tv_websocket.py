# tv_websocket.py

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from src.web_app.websocket_manager import tv_connections

router = APIRouter()


async def authenticate_device(device_id: str, token: str) -> bool:
    """
    Replace this with your actual device-token lookup.
    Verify that the token belongs to this device and hasn't been revoked.
    """
    # return await verify_device_token(device_id, token)
    raise NotImplementedError("Device authentication not implemented yet")


@router.websocket("/ws/tv/{device_id}")
async def tv_websocket(websocket: WebSocket, device_id: str):
    await websocket.accept()

    authenticated = False

    try:
        while True:
            message = await websocket.receive_json()

            message_type = message.get("type")
            payload = message.get("payload") or {}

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
                print(f"TV {device_id} is ready")

            elif message_type == "PLAYBACK_EVENT":
                print(f"Playback event from {device_id}: {payload}")

            elif message_type == "HEARTBEAT":
                await tv_connections.send(device_id, "HEARTBEAT_ACK")

            else:
                print(f"Unknown message from {device_id}: {message}")

    except WebSocketDisconnect:
        pass

    finally:
        if authenticated:
            tv_connections.unregister(device_id, websocket)
