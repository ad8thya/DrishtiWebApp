from functools import lru_cache
from .config import WatchlistConfig
from .mock import MockWatchlistMatcher
from .impl import RealWatchlistMatcher

@lru_cache
def get_watchlist_matcher():
    config = WatchlistConfig()
    if config.USE_REAL_WATCHLIST:
        return RealWatchlistMatcher(threshold=config.WATCHLIST_MATCH_THRESHOLD)
    return MockWatchlistMatcher()

def reset_watchlist_matcher():
    get_watchlist_matcher.cache_clear()