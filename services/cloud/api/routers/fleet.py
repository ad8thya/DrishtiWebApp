import logging

from contracts import BusPosition
from fastapi import APIRouter, Query

from ..deps import State

log = logging.getLogger("urban-twin.fleet")
router = APIRouter(prefix="/api", tags=["fleet"])


async def merged_fleet(state: State) -> list[BusPosition]:
    """Combines latest PostGIS bus_positions with live memory state."""
    by_id: dict[str, BusPosition] = {}
    try:
        from db import BusPosition as BusPosRow, session_scope
        from sqlalchemy import func, select

        subq = (
            select(BusPosRow.bus_id, func.max(BusPosRow.ts).label("max_ts"))
            .group_by(BusPosRow.bus_id)
            .subquery()
        )
        stmt = select(BusPosRow).join(
            subq, (BusPosRow.bus_id == subq.c.bus_id) & (BusPosRow.ts == subq.c.max_ts)
        )
        async with session_scope() as session:
            result = await session.execute(stmt)
            for row in result.scalars().all():
                by_id[row.bus_id] = BusPosition(
                    bus_id=row.bus_id,
                    route_id=row.route_id,
                    lat=row.lat,
                    lon=row.lon,
                    speed_kmph=row.speed_kmph,
                    heading_deg=row.heading_deg,
                    passenger_count=row.passenger_count,
                    ts=row.ts,
                )
    except Exception as exc:
        log.warning("Postgres fleet query fallback to memory (%s)", exc)

    # Live memory overlays Postgres
    for bus_id, pos in state.buses.items():
        by_id[bus_id] = pos

    return list(by_id.values())


@router.get("/fleet", response_model=list[BusPosition], summary="Live bus positions")
async def fleet(
    state: State,
    route_id: str | None = Query(default=None, description="filter to one route"),
) -> list[BusPosition]:
    positions = await merged_fleet(state)
    if route_id:
        positions = [position for position in positions if position.route_id == route_id]
    return sorted(positions, key=lambda position: position.bus_id)


@router.get("/fleet/{bus_id}", response_model=BusPosition, summary="One bus")
async def one_bus(bus_id: str, state: State) -> BusPosition:
    from fastapi import HTTPException

    positions = {pos.bus_id: pos for pos in await merged_fleet(state)}
    position = positions.get(bus_id)
    if position is None:
        raise HTTPException(status_code=404, detail=f"no live position for {bus_id}")
    return position
