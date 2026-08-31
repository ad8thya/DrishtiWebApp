"""GET /api/analytics/summary — the KPI strip. Owned by M5."""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime, timedelta

from contracts import TERMINAL_STATUSES, AnalyticsSummary, RiskBand, WorkflowStatus
from fastapi import APIRouter

from services.cloud.intelligence.recommend import get_recommendation_engine
from services.cloud.intelligence.traffic_analytics import get_traffic_analyzer
from services.cloud.intelligence.urban_risk import get_risk_scorer
from services.edge.incidents.near_miss import scripted_near_misses

from ..deps import State
from ..intel_context import build_risk_context
from .events import merged_events
from .fleet import merged_fleet

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/summary", response_model=AnalyticsSummary, summary="Top-bar KPIs")
async def summary(state: State) -> AnalyticsSummary:
    now = datetime.now(tz=UTC)
    events = await merged_events(state)
    fleet_list = await merged_fleet(state)

    by_status = Counter(str(event.status) for event in events)
    by_class = Counter(str(event.detection_class) for event in events)
    open_events = sum(1 for event in events if event.status not in TERMINAL_STATUSES)

    conditions = get_traffic_analyzer().analyze(state.recent_observations(2000))
    speeds = [condition.avg_speed_kmph for condition in conditions.values()]
    avg_speed = sum(speeds) / len(speeds) if speeds else 0.0

    day_ago = now - timedelta(hours=24)
    incidents_today = sum(1 for incident in state.incidents if incident.ts >= day_ago)

    breaches = sum(
        1
        for event in events
        if event.sla_due is not None
        and event.sla_due < now
        and event.status not in TERMINAL_STATUSES
    )

    resolved = [
        event
        for event in events
        if event.status in {WorkflowStatus.RESOLVED, WorkflowStatus.VERIFIED}
    ]
    avg_resolution = (
        sum((event.last_seen - event.first_seen).total_seconds() for event in resolved)
        / len(resolved)
        / 3600.0
        if resolved
        else 0.0
    )

    scorer = get_risk_scorer()
    engine = get_recommendation_engine()
    critical_risk_roads = 0
    open_recommendations = 0
    for road_id, condition in conditions.items():
        ctx = build_risk_context(road_id, state, condition)
        if scorer.score(road_id, ctx).band is RiskBand.CRITICAL:
            critical_risk_roads += 1
        open_recommendations += len(engine.recommend(road_id, ctx))

    near_misses_7d = len(scripted_near_misses(now))

    return AnalyticsSummary(
        generated_at=now,
        buses_online=len(fleet_list),
        km_surveyed_today=round(state.km_surveyed, 1),
        open_events=open_events,
        events_by_status=dict(by_status),
        events_by_class=dict(by_class),
        avg_network_speed_kmph=round(avg_speed, 1),
        incidents_today=incidents_today,
        sla_breaches=breaches,
        avg_resolution_hours=round(avg_resolution, 1),
        critical_risk_roads=critical_risk_roads,
        open_recommendations=open_recommendations,
        near_misses_7d=near_misses_7d,
    )
