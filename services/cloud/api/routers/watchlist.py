from fastapi import APIRouter
from ..deps import State
from services.edge.watchlist.factory import get_watchlist_matcher

router = APIRouter(prefix="/api/watchlist", tags=["watchlist"])

@router.post("/entries")
async def add_watchlist_entry(name: str, photo_embedding: list[float]):
    # store into a new `watchlist_entries` table — needs a packages/db model + migration
    ...

@router.get("/matches")
async def get_matches(state: State):
    matcher = get_watchlist_matcher()
    # pull observations from state/db, run against stored watchlist entries
    ...
    return {"matches": [...]}