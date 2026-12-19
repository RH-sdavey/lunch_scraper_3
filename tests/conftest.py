"""The app as it runs, except that its clock has stopped and its internet is the saved pages."""

from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import pytest
from fastapi.testclient import TestClient

from lunch.config import Settings
from lunch.main import create_app
from lunch.restaurants import load_all
from lunch.scraper import Scraper

load_all()
FIXTURES = Path(__file__).parent / "fixtures"
PRAGUE = ZoneInfo("Europe/Prague")


class Clock:
    """A clock that shows what it is told to."""

    def __init__(self, *when: int) -> None:
        self.now = datetime(*when, tzinfo=PRAGUE)

    def __call__(self) -> datetime:
        return self.now


class Websites:
    """The restaurants' websites on one day, answered from saved pages. It counts the visits."""

    def __init__(self, folder: str) -> None:
        self.pages = {
            "https://kaskadarestaurant.cz/": f"{folder}/kaskada.html",
            "https://www.paletarestaurant.cz/menu/menu.php": f"{folder}/paleta.html",
            "https://www.moravskachalupa.cz/denni-menu": f"{folder}/moravska_chalupa.html",
            "https://restauraceurady.cz/tydenni-menu/": f"{folder}/u_rady.html",
            "https://www.restauraceustura.cz/poledniacute-menu": "november/u_stura.html",
        }
        self.pdf = FIXTURES / folder / "u_rady_menu.pdf"
        self.down: set[str] = set()
        self.visits: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.visits.append(url)
        if request.url.host in self.down:
            raise httpx.ConnectError("no route to host")
        if url.endswith(".pdf"):
            return httpx.Response(200, content=self.pdf.read_bytes())
        if url in self.pages:
            return httpx.Response(200, content=(FIXTURES / self.pages[url]).read_bytes())
        return httpx.Response(404)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def websites() -> Websites:
    return Websites("december")


@pytest.fixture
def clock() -> Clock:
    return Clock(2026, 12, 18, 11, 0)  # a Friday, just before lunch


@pytest.fixture
def empty_app(tmp_path, websites, clock):
    """The app before its first check."""
    settings = Settings(data_dir=tmp_path, scheduler=False)
    with TestClient(
        create_app(settings, transport=httpx.MockTransport(websites), clock=clock)
    ) as client:
        yield client


@pytest.fixture
def app(empty_app):
    """The app after it has checked every restaurant once."""
    empty_app.portal.call(empty_app.app.state.checker.check_all)
    return empty_app


@pytest.fixture
def read():
    """Read a saved page with a restaurant's parser, as if on the given day."""

    def read_saved(restaurant_id: str, fixture: str, today: date):
        return Scraper.registry[restaurant_id]().read((FIXTURES / fixture).read_bytes(), today)

    return read_saved
