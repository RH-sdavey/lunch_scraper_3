"""The framework a restaurant's parser plugs into.

A restaurant is one small class that registers itself and says only what is particular to it::

    class Paleta(Scraper, id="paleta"):
        name, city, area, url = ...

        def parse(self, lines, today): ...

Reading one is three steps, and a subclass overrides only the step that differs: ``fetch`` its
page, ``find_menu`` in it, and ``parse`` the lines into days and dishes.
"""

import asyncio
import io
import re
from abc import ABC, abstractmethod
from datetime import date
from time import perf_counter
from typing import ClassVar, override
from urllib.parse import urljoin

import httpx
import pdfplumber
from bs4 import BeautifulSoup

from .errors import LayoutChanged, SiteUnavailable
from .models import DayMenu, Menu, Reading
from .parsing import Line, lines_of


def soup_of(page: bytes) -> BeautifulSoup:
    """A parsed page without the parts nobody sees."""
    soup = BeautifulSoup(page, "lxml")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    return soup


async def download(client: httpx.AsyncClient, url: str) -> bytes:
    """One page or file from a restaurant's website.

    Raises
    ------
    SiteUnavailable
        When the site can't be reached or answers with an error.
    """
    try:
        response = await client.get(url)
        response.raise_for_status()
    except httpx.HTTPError as error:
        raise SiteUnavailable from error
    return response.content


class Scraper(ABC):
    """A restaurant that publishes its menu as a web page."""

    registry: ClassVar[dict[str, type["Scraper"]]] = {}
    publishes: ClassVar[str] = "a web page"

    id: ClassVar[str]
    name: ClassVar[str]
    city: ClassVar[str]
    area: ClassVar[str]
    url: ClassVar[str]
    website: ClassVar[str] = ""  # the page for people, when it isn't the one that is read
    markers: ClassVar[tuple[str, ...]] = ()  # words that only the menu's own block has together

    def __init_subclass__(cls, id: str | None = None, **kwargs: object) -> None:
        """Register a restaurant under its id. Shared base classes have none."""
        super().__init_subclass__(**kwargs)
        if id:
            cls.id = id
            Scraper.registry[id] = cls

    async def scrape(self, client: httpx.AsyncClient, today: date) -> Menu:
        """The restaurant's current menu, from its website.

        Raises
        ------
        RestaurantError
            When the site doesn't answer or the menu isn't where it should be.
        """
        started = perf_counter()
        raw = await self.fetch(client)
        fetched = perf_counter()
        menu = await asyncio.to_thread(self.read, raw, today)  # a PDF takes a while to open
        if menu.reading:
            menu.reading.fetch_ms = round((fetched - started) * 1000)
            menu.reading.read_ms = round((perf_counter() - fetched) * 1000)
        return menu

    async def fetch(self, client: httpx.AsyncClient) -> bytes:
        """The page or file that holds the menu."""
        return await download(client, self.url)

    def read(self, raw: bytes, today: date) -> Menu:
        """The menu in a page that has already been fetched."""
        lines = lines_of(self.find_menu(raw, today))
        days = self.parse(lines, today)
        if not any(day.dishes or day.note for day in days):
            raise LayoutChanged
        return Menu(days=days, reading=Reading(text=list(map(str, lines)), size=len(raw)))

    def find_menu(self, raw: bytes, today: date) -> str:
        """The text of the smallest element holding every marker, or of the whole page."""
        soup = soup_of(raw)
        block = soup.body or soup
        if self.markers:
            for element in soup.find_all(True):  # in page order, so later means deeper
                text = element.get_text(" ").lower()
                if all(marker.lower() in text for marker in self.markers):
                    block = element
        return block.get_text("\n")

    @abstractmethod
    def parse(self, lines: list[Line], today: date) -> list[DayMenu]:
        """The restaurant's own rules: lines of text in, days of dishes out."""


class PdfScraper(Scraper):
    """A restaurant that publishes the week as a PDF linked from a page."""

    publishes = "a weekly PDF"

    @override
    async def fetch(self, client: httpx.AsyncClient) -> bytes:
        page = await super().fetch(client)
        return await download(client, self.find_pdf(page))

    def find_pdf(self, page: bytes) -> str:
        """The address of the first PDF linked from the page."""
        for link in soup_of(page).find_all("a", href=re.compile(r"\.pdf($|\?)", re.I)):
            return urljoin(self.url, link["href"])
        raise LayoutChanged("There's no PDF on the restaurant's menu page.")

    @override
    def find_menu(self, raw: bytes, today: date) -> str:
        with pdfplumber.open(io.BytesIO(raw)) as pdf:
            return "\n".join(page.extract_text() or "" for page in pdf.pages)


class PictureScraper(Scraper):
    """A restaurant that posts its menu as a picture, whose address changes with every menu."""

    publishes = "a picture"
    picture = re.compile(r"\.(png|jpe?g|webp)(\?|$)", re.I)
    decoration = re.compile(r"logo|icon|favicon|flag|facebook|instagram", re.I)

    @override
    def read(self, raw: bytes, today: date) -> Menu:
        for image in soup_of(raw).find_all("img"):
            address = image.get("src") or image.get("data-src") or ""
            if self.picture.search(address) and not self.decoration.search(address):
                return Menu(picture=urljoin(self.url, address.partition("?")[0]))
        raise LayoutChanged("There's no menu picture on the restaurant's page.")

    @override
    def parse(self, lines: list[Line], today: date) -> list[DayMenu]:
        return []


class WidgetScraper(Scraper):
    """A restaurant whose menu exists only in a widget on its site: the card shows the widget."""

    publishes = "an embedded widget"
    widget: ClassVar[str]

    @override
    async def scrape(self, client: httpx.AsyncClient, today: date) -> Menu:
        return Menu(widget=self.widget)

    @override
    def parse(self, lines: list[Line], today: date) -> list[DayMenu]:
        return []
