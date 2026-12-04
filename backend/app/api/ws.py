"""WebSocket endpoint streaming live simulated telemetry frames."""

from __future__ import annotations

import asyncio
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

ws_router = APIRouter()


@ws_router.websocket("/ws/telemetry")
async def telemetry_websocket(websocket: WebSocket) -> None:
    """Stream TelemetryFrame JSON payloads at the simulator sample rate."""
    await websocket.accept()
    mgr = websocket.app.state.sim_manager
    queue = mgr.subscribe()
    try:
        # Send latest snapshot immediately upon connect
        initial_frame = await mgr.get_latest_telemetry()
        await websocket.send_json(initial_frame.model_dump())

        while True:
            frame = await queue.get()
            await websocket.send_json(frame.model_dump())
    except WebSocketDisconnect:
        pass
    except asyncio.CancelledError:
        pass
    finally:
        mgr.unsubscribe(queue)
