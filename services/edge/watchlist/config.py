from pydantic_settings import BaseSettings

class WatchlistConfig(BaseSettings):
    USE_REAL_WATCHLIST: bool = False
    WATCHLIST_MATCH_THRESHOLD: float = 0.4

    class Config:
        env_prefix = ""