"""Checks the restaurants' websites: politely, side by side, and without one failure spreading."""

import asyncio
import logging
from collections import defaultdict
from collections.abc import Callable
from datetime import datetime, timedelta

import httpx

from .errors import LayoutChanged, RestaurantError
from .models import Entry
from .scraper import Scraper
from .store import MenuStore

log = logging.getLogger(__name__)

USER_AGENT = "Mozilla/5.0 (compatible; LunchScraper/4.1; a few checks a day)"
MIN_INTERVAL = timedelta(minutes=10)  # no restaurant is asked more often, whoever asks


def new_client(transport: httpx.AsyncBaseTransport | None = None) -> httpx.AsyncClient:
    """The HTTP client for the restaurants' websites, which says honestly what it is."""
    return httpx.AsyncClient(
        headers={"User-Agent": USER_AGENT},
        timeout=20,
        follow_redirects=True,
        transport=transport,
    )


def next_pause(now: datetime) -> timedelta:
    """How long to wait between rounds: two hours on a weekday morning, otherwise six."""
    morning = now.weekday() < 5 and 6 <= now.hour < 14
    return timedelta(hours=2 if morning else 6)


class Checker:
    """Keeps the store up to date."""

    def __init__(
        self, store: MenuStore, client: httpx.AsyncClient, clock: Callable[[], datetime]
    ) -> None:
        self.store = store
        self.client = client
        self.clock = clock
        self._locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def check(self, restaurant_id: str) -> Entry:
        """One restaurant's entry, read again unless that happened in the last ten minutes."""
        async with self._locks[restaurant_id]:  # two visitors asking at once cause one request
            previous = self.store.get(restaurant_id)
            now = self.clock()
            if previous and now - previous.checked_at < MIN_INTERVAL:
                return previous
            entry = await self._read(restaurant_id, previous, now)
            self.store.put(restaurant_id, entry)
            return entry

    async def check_all(self) -> None:
        """Check every restaurant side by side. Each is a different site and gets one visit."""
        async with asyncio.TaskGroup() as group:
            for restaurant_id in Scraper.registry:
                group.create_task(self.check(restaurant_id))

    async def run_forever(self) -> None:
        """Check every restaurant now and then, for as long as the app runs."""
        while True:
            try:
                await self.check_all()
            except Exception:  # noqa: BLE001 — a full disk today mustn't end tomorrow's checks
                log.exception("A round of checks failed")
            await asyncio.sleep(next_pause(self.clock()).total_seconds())

    async def _read(self, restaurant_id: str, previous: Entry | None, now: datetime) -> Entry:
        """A fresh entry. When reading fails, the last good menu stays, with the reason."""
        scraper = Scraper.registry[restaurant_id]()
        try:
            menu = await scraper.scrape(self.client, now.date())
        except RestaurantError as error:
            log.warning("%s: %s", restaurant_id, error.message, exc_info=error.__cause__)
            reason = error.message
        except Exception:  # noqa: BLE001 — a parser's surprise is one restaurant's problem
            log.exception("%s: its parser failed", restaurant_id)
            reason = LayoutChanged.message
        else:
            log.info("%s: read", restaurant_id)
            return Entry(checked_at=now, menu=menu)
        return Entry(checked_at=now, menu=previous.menu if previous else None, error=reason)
