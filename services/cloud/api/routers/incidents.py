"""GET /api/incidents — calls M4's incident factory. Owned by M5.

Live incidents arrive over MQTT and land in the hub. If none have arrived yet
(fresh process, replay not started) the endpoint asks M4's detector directly so
the panel has a dossier to show.
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from citydata import segment_by_id
from contracts import DetectionClass, FrameMeta, IncidentReport
from fastapi import APIRouter, HTTPException, Query

from services.edge.incidents import get_incident_detector

from ..deps import State

router = APIRouter(prefix="/api", tags=["incidents"])


import logging

log = logging.getLogger("urban-twin.incidents")


async def merged_incidents(state: State) -> list[IncidentReport]:
    """Reads incidents from PostgreSQL DB + live memory + detector bootstrap."""
    by_id: dict[UUID, IncidentReport] = {}
    try:
        from db import Incident as IncidentRow, session_scope
        from sqlalchemy import select

        async with session_scope() as session:
            stmt = select(IncidentRow).order_by(IncidentRow.ts.desc()).limit(200)
            result = await session.execute(stmt)
            for row in result.scalars().all():
                by_id[row.incident_id] = IncidentReport(
                    incident_id=row.incident_id,
                    incident_class=row.incident_class,
                    lat=row.lat,
                    lon=row.lon,
                    road_segment_id=row.road_segment_id,
                    ts=row.ts,
                    narrative=row.narrative or "",
                    plate_hash=row.plate_hash,
                    plate_text=row.plate_text,
                    confidence=row.confidence,
                )
    except Exception as exc:
        log.warning("Postgres incidents query fallback to memory (%s)", exc)

    # Live memory overlays DB
    for report in state.incidents:
        by_id[report.incident_id] = report

    if not by_id:
        for report in _bootstrap_from_detector():
            by_id[report.incident_id] = report

    return list(by_id.values())


@router.get("/incidents", response_model=list[IncidentReport], summary="Incident dossiers")
async def list_incidents(
    state: State,
    incident_class: DetectionClass | None = Query(default=None, alias="class"),
    with_plate: bool | None = Query(default=None, description="only reports with a readable plate"),
    limit: int = Query(default=100, ge=1, le=500),
) -> list[IncidentReport]:
    reports = await merged_incidents(state)

    if incident_class is not None:
        reports = [report for report in reports if report.incident_class is incident_class]
    if with_plate is not None:
        reports = [report for report in reports if (report.plate_text is not None) is with_plate]

    reports.sort(key=lambda report: report.ts, reverse=True)
    return reports[:limit]


@router.get("/incidents/{incident_id}", response_model=IncidentReport, summary="One dossier")
async def get_incident(incident_id: UUID, state: State) -> IncidentReport:
    for report in await merged_incidents(state):
        if report.incident_id == incident_id:
            return report
    raise HTTPException(status_code=404, detail=f"no incident {incident_id}")


def _bootstrap_from_detector() -> list[IncidentReport]:
    """Ask M4's detector for whatever it would produce at the scripted scene."""
    from services.edge.incidents import SCRIPTED_BUS, SCRIPTED_SEGMENT

    center = segment_by_id(SCRIPTED_SEGMENT).center
    meta = FrameMeta(
        bus_id=SCRIPTED_BUS,
        route_id="21G",
        ts=datetime.now(tz=UTC),
        lat=center[1],
        lon=center[0],
        heading_deg=200.0,
        speed_kmph=32.0,
    )
    return get_incident_detector().process([], meta)


from contracts import WatchlistEntry, WatchlistMatchAlert, WatchlistType, WSMessageType


@router.get(
    "/incidents/watchlist", response_model=list[WatchlistEntry], summary="Active police watchlist"
)
async def list_watchlist(state: State) -> list[WatchlistEntry]:
    return list(state.watchlist.values())


from pydantic import BaseModel


class WatchlistCreateReq(BaseModel):
    target_type: WatchlistType
    target_name: str
    license_plate: str | None = None


@router.post(
    "/incidents/watchlist", response_model=WatchlistEntry, summary="Add entry to watchlist"
)
async def create_watchlist_entry(req: WatchlistCreateReq, state: State) -> WatchlistEntry:
    entry = WatchlistEntry(
        target_type=req.target_type,
        target_name=req.target_name,
        license_plate=req.license_plate,
        reported_at=datetime.now(tz=UTC),
    )
    state.add_watchlist_entry(entry)
    return entry


@router.get(
    "/incidents/watchlist/matches",
    response_model=list[WatchlistMatchAlert],
    summary="Watchlist match alerts",
)
async def list_watchlist_matches(state: State) -> list[WatchlistMatchAlert]:
    return list(state.watchlist_matches)
