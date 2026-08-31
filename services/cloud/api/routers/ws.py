"""WS /ws/live — the realtime channel. Owned by M5.

One envelope shape for everything (``contracts.WSMessage``), discriminated on
``type``. M6 writes one parser and never has to renegotiate.

On connect the client gets a HELLO carrying the whole current picture, so the
map is correct immediately rather than filling in as messages trickle past.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging

from contracts import WSMessage, WSMessageType
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from ..hub import broadcaster, state

log = logging.getLogger("urban-twin.ws")
router = APIRouter(tags=["realtime"])


@router.websocket("/ws/live")
async def live(websocket: WebSocket) -> None:
    await websocket.accept()
    queue = broadcaster.subscribe()
    log.info("websocket connected (%d total)", broadcaster.subscriber_count)

    try:
        hello_msg = await _hello()
        await websocket.send_text(hello_msg.model_dump_json())
        pump = asyncio.create_task(_pump(websocket, queue))
        try:
            # we do not expect client messages, but reading keeps the socket
            # honest and gives us a clean disconnect signal
            while True:
                await websocket.receive_text()
        finally:
            pump.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await pump
    except WebSocketDisconnect:
        pass
    except Exception:
        log.exception("websocket failed")
    finally:
        broadcaster.unsubscribe(queue)
        log.info("websocket closed (%d remain)", broadcaster.subscriber_count)


async def _pump(websocket: WebSocket, queue: asyncio.Queue[str]) -> None:
    while True:
        message = await queue.get()
        await websocket.send_text(message)


async def _hello() -> WSMessage:
    from datetime import UTC, datetime
    from .events import merged_events
    from .fleet import merged_fleet
    from .incidents import merged_incidents

    events_list = await merged_events(state)
    fleet_list = await merged_fleet(state)
    incidents_list = await merged_incidents(state)

    return WSMessage(
        type=WSMessageType.HELLO,
        ts=datetime.now(tz=UTC),
        payload={
            "buses": [position.model_dump(mode="json") for position in fleet_list],
            "events": [event.model_dump(mode="json") for event in events_list],
            "incidents": [
                incident.model_dump(mode="json") for incident in incidents_list[:50]
            ],
            "server_time": datetime.now(tz=UTC).isoformat(),
        },
    )
