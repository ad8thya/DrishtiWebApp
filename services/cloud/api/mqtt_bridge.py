"""MQTT → LiveState bridge. Owned by M5.

paho-mqtt is a threaded, blocking client, so it runs on its own thread and
hands messages back to the event loop with ``call_soon_threadsafe``. Doing this
the other way round — awaiting inside the paho callback — deadlocks the client
under load, which is a fun thing to discover during a demo.

If the broker is unreachable the bridge logs and keeps retrying. The API still
serves; it just has no live fleet.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from contracts import (
    ALL_INCIDENTS,
    ALL_OBSERVATIONS,
    ALL_POSITIONS,
    BusPosition,
    IncidentReport,
    Observation,
    WSMessageType,
)

from .config import ApiSettings
from .hub import Broadcaster, LiveState

log = logging.getLogger("urban-twin.mqtt")


class MqttBridge:
    def __init__(self, settings: ApiSettings, state: LiveState, broadcaster: Broadcaster) -> None:
        self.settings = settings
        self.state = state
        self.broadcaster = broadcaster
        self._client: Any = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self.connected = False
        self._obs_buffer: list[Observation] = []
        self._pos_buffer: list[BusPosition] = []
        self._inc_buffer: list[IncidentReport] = []
        self._flush_task: asyncio.Task[None] | None = None

    # ── lifecycle ───────────────────────────────────────────────────────────
    def start(self, loop: asyncio.AbstractEventLoop) -> None:
        try:
            import paho.mqtt.client as mqtt
        except ImportError:  # pragma: no cover
            log.warning("paho-mqtt not installed — running without live telemetry")
            return

        self._loop = loop
        self._client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=f"{self.settings.MQTT_CLIENT_PREFIX}-api",
        )
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_message = self._on_message
        try:
            self._client.connect_async(self.settings.MQTT_HOST, self.settings.MQTT_PORT, 60)
            self._client.loop_start()
            self._flush_task = loop.create_task(self._periodic_flush())
        except Exception:
            log.exception("mqtt connect failed — the API will serve without live data")

    def stop(self) -> None:
        if self._flush_task is not None:
            self._flush_task.cancel()
        if self._client is not None:
            self._client.loop_stop()
            self._client.disconnect()
            self.connected = False

    async def _periodic_flush(self) -> None:
        while True:
            await asyncio.sleep(2.0)
            await self._flush_buffers()

    async def _flush_buffers(self) -> None:
        if not (self._obs_buffer or self._pos_buffer or self._inc_buffer):
            return

        obs_to_flush = list(self._obs_buffer)
        pos_to_flush = list(self._pos_buffer)
        inc_to_flush = list(self._inc_buffer)

        self._obs_buffer.clear()
        self._pos_buffer.clear()
        self._inc_buffer.clear()

        try:
            from db import (
                Bus as BusRow,
                BusPosition as BusPosRow,
                Incident as IncidentRow,
                Observation as ObsRow,
                point,
                session_scope,
            )
            from sqlalchemy.dialects.postgresql import insert

            async with session_scope() as session:
                if pos_to_flush:
                    bus_rows = [{"bus_id": p.bus_id} for p in pos_to_flush]
                    bus_stmt = insert(BusRow).values(bus_rows)
                    await session.execute(bus_stmt.on_conflict_do_nothing(index_elements=[BusRow.bus_id]))

                    pos_rows = [
                        {
                            "bus_id": p.bus_id,
                            "route_id": p.route_id,
                            "ts": p.ts,
                            "geom": point(p.lat, p.lon),
                            "speed_kmph": p.speed_kmph,
                            "heading_deg": p.heading_deg,
                            "passenger_count": p.passenger_count,
                        }
                        for p in pos_to_flush
                    ]
                    await session.execute(insert(BusPosRow).values(pos_rows))

                if obs_to_flush:
                    obs_rows = [
                        {
                            "obs_id": o.obs_id,
                            "bus_id": o.bus_id,
                            "route_id": o.route_id,
                            "ts": o.ts,
                            "geom": point(o.lat, o.lon),
                            "gps_accuracy_m": o.gps_accuracy_m,
                            "heading_deg": o.heading_deg,
                            "speed_kmph": o.speed_kmph,
                            "detection_class": str(o.detection_class),
                            "raw_confidence": o.raw_confidence,
                            "severity": str(o.severity) if o.severity else None,
                            "evidence_uri": o.evidence_uri,
                        }
                        for o in obs_to_flush
                    ]
                    obs_stmt = insert(ObsRow).values(obs_rows)
                    await session.execute(obs_stmt.on_conflict_do_nothing(index_elements=[ObsRow.obs_id]))

                if inc_to_flush:
                    inc_rows = [
                        {
                            "incident_id": i.incident_id,
                            "incident_class": str(i.incident_class),
                            "ts": i.ts,
                            "geom": point(i.lat, i.lon),
                            "road_segment_id": i.road_segment_id,
                            "reported_by_bus": "MTC-SYSTEM",
                            "narrative": i.narrative or "",
                            "confidence": i.confidence,
                            "plate_hash": i.plate_hash,
                            "plate_text": i.plate_text,
                        }
                        for i in inc_to_flush
                    ]
                    inc_stmt = insert(IncidentRow).values(inc_rows)
                    await session.execute(inc_stmt.on_conflict_do_nothing(index_elements=[IncidentRow.incident_id]))
        except Exception as exc:
            log.warning("MQTT DB batch flush fallback (%s)", exc)

    # ── paho callbacks (these run on the paho thread) ───────────────────────
    def _on_connect(
        self, client: Any, userdata: Any, flags: Any, rc: Any, props: Any = None
    ) -> None:
        self.connected = True
        log.info("mqtt connected to %s:%s", self.settings.MQTT_HOST, self.settings.MQTT_PORT)
        client.subscribe([(ALL_POSITIONS, 0), (ALL_OBSERVATIONS, 0), (ALL_INCIDENTS, 0)])

    def _on_disconnect(self, client: Any, userdata: Any, *args: Any) -> None:
        self.connected = False
        log.warning("mqtt disconnected — paho will retry")

    def _on_message(self, client: Any, userdata: Any, message: Any) -> None:
        if self._loop is None:
            return
        try:
            payload = json.loads(message.payload.decode())
        except (UnicodeDecodeError, json.JSONDecodeError):
            log.warning("undecodable mqtt payload on %s", message.topic)
            return
        self._loop.call_soon_threadsafe(self._dispatch, message.topic, payload)

    # ── event-loop side ─────────────────────────────────────────────────────
    def _dispatch(self, topic: str, payload: dict[str, Any]) -> None:
        try:
            if topic.endswith("/position"):
                position = BusPosition.model_validate(payload)
                self.state.upsert_bus(position)
                self._pos_buffer.append(position)
                self.broadcaster.publish(WSMessageType.BUS_POSITION, payload)
            elif topic.endswith("/observation"):
                obs = Observation.model_validate(payload)
                self.state.add_observation(obs)
                self._obs_buffer.append(obs)
            elif topic.endswith("/incident"):
                incident = IncidentReport.model_validate(payload)
                self.state.add_incident(incident)
                self._inc_buffer.append(incident)
                self.broadcaster.publish(WSMessageType.INCIDENT, payload)
        except Exception:
            log.exception("failed to handle mqtt message on %s", topic)
