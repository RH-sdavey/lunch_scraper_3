"""Settings, read from the environment once. Nothing else in the app reads it."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PACKAGE = Path(__file__).parent


class Settings(BaseSettings):
    """What can differ between machines, each an environment variable like ``LUNCH_DATA_DIR``."""

    model_config = SettingsConfigDict(env_prefix="LUNCH_", frozen=True)

    data_dir: Path = PACKAGE.parent / "data"
    """Where the last good menus are kept."""

    timezone: str = "Europe/Prague"
    """The restaurants' time zone, which decides what "today" is wherever the app runs."""

    scheduler: bool = True
    """Whether the app checks the restaurants by itself."""

    hub_port: int | None = None
    """The port of a HomeHub on the same machine, to link back to it."""

    portfolio_url: str = "https://rh-sdavey.github.io/sean_portfolio/"
    """Where the header links when there is no hub."""
