"""The routes: pages for people, fragments for HTMX, and JSON for programs."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from . import board
from .board import Card, State
from .checker import Checker
from .config import PACKAGE
from .errors import NotFound
from .scraper import Scraper

router = APIRouter()
templates = Jinja2Templates(directory=PACKAGE / "templates")


def current_checker(request: Request) -> Checker:
    """The app's one checker, which holds the store and the clock."""
    return request.app.state.checker


Current = Annotated[Checker, Depends(current_checker)]
Words = Annotated[str, Query(max_length=60)]


def day_name(day: date) -> str:
    """A day as it is written on the page: ``Monday 14 December``."""
    return f"{day:%A} {day.day} {day:%B}"


def relative_day(day: date, today: date) -> str:
    """``Today``, ``Tomorrow``, or the day's name."""
    near = {today: "Today", today + timedelta(days=1): "Tomorrow"}
    return near.get(day, f"{day:%A}")


templates.env.filters["day_name"] = day_name


def day_view(checker: Checker, day: date) -> dict:
    """What the part of the page that changes with the day needs."""
    now = checker.clock()
    wanted = board.lunch_day(now)
    cards = board.cards_for(checker.store, day)
    return {
        "day": day,
        "today": now.date(),
        "relative": relative_day(day, now.date()),
        "wanted": wanted,
        "cards": cards,
        "week": board.working_week(day),
        "rows": board.week_rows(checker.store, day),
        "example": next((card.id for card in cards if card.readable), None),
    }


# ---------- Pages ----------


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
def home(
    request: Request, checker: Current, day: date | None = None, q: Words = ""
) -> HTMLResponse:
    """Every restaurant's menu for a day."""
    chosen = day or board.opening_day(checker.store, checker.clock())
    context = day_view(checker, chosen) | {
        "opened_by_itself": day is None,
        "words": q,
        "matches": board.search(checker.store, q, chosen),
    }
    return templates.TemplateResponse(request, "home.html", context)


@router.get("/search", response_class=HTMLResponse, include_in_schema=False)
def search(request: Request, checker: Current, day: date, q: Words = "") -> HTMLResponse:
    """The dishes that match, as a fragment."""
    context = {"words": q, "matches": board.search(checker.store, q, day)}
    return templates.TemplateResponse(request, "_matches.html", context)


@router.get("/restaurants/{restaurant_id}", response_class=HTMLResponse, include_in_schema=False)
def reading(request: Request, checker: Current, restaurant_id: str) -> HTMLResponse:
    """How one restaurant's menu was read."""
    scraper = board.scraper_for(restaurant_id)
    entry = checker.store.get(restaurant_id)
    if not (entry and entry.menu and entry.menu.reading):
        raise NotFound("This restaurant's menu isn't read from text, so there's nothing to show.")
    menu = entry.menu
    cards = board.cards_for(checker.store, checker.clock().date())
    context = {
        "restaurant": scraper,
        "website": scraper.website or scraper.url,
        "reading": menu.reading,
        "parts": board.how_it_was_read(menu),
        "dishes": sum(len(day.dishes) for day in menu.days),
        "readable": sorted((card for card in cards if card.readable), key=lambda card: card.name),
    }
    return templates.TemplateResponse(request, "reading.html", context)


@router.post(
    "/restaurants/{restaurant_id}/refresh", response_class=HTMLResponse, include_in_schema=False
)
async def refresh(
    request: Request, checker: Current, restaurant_id: str, day: date
) -> HTMLResponse:
    """Check one restaurant again and return its card, as a fragment."""
    board.scraper_for(restaurant_id)
    await checker.check(restaurant_id)
    card = board.card_for(checker.store, restaurant_id, day)
    context = {"card": card, "day": day, "today": checker.clock().date()}
    return templates.TemplateResponse(request, "_card.html", context)


# ---------- JSON API ----------


@dataclass
class Restaurant:
    """A restaurant the app knows."""

    id: str
    name: str
    city: str
    area: str
    website: str
    publishes: str


@dataclass
class DayBoard:
    """Every restaurant's menu for one day."""

    day: date
    restaurants: list[Card]


@router.get("/api/restaurants", tags=["Menus"])
def restaurants() -> list[Restaurant]:
    """Every restaurant, and how it publishes its menu."""
    return [
        Restaurant(
            id=scraper.id,
            name=scraper.name,
            city=scraper.city,
            area=scraper.area,
            website=scraper.website or scraper.url,
            publishes=scraper.publishes,
        )
        for scraper in Scraper.registry.values()
    ]


@router.get("/api/menus", tags=["Menus"])
def menus(checker: Current, day: date | None = None) -> DayBoard:
    """Every restaurant's menu for a day, by default the next lunch day."""
    chosen = day or board.lunch_day(checker.clock())
    return DayBoard(chosen, board.cards_for(checker.store, chosen))


# ---------- HomeHub and health checks ----------


@router.get("/health", tags=["Status"])
def health() -> dict[str, bool]:
    """Whether the app is up."""
    return {"ok": True}


@router.get("/status", tags=["Status"])
def status(checker: Current) -> dict:
    """A few facts for a dashboard tile."""
    now = checker.clock()
    day = board.lunch_day(now)
    cards = board.cards_for(checker.store, day)
    broken = [card.name for card in cards if card.error]
    checks: list[datetime] = [card.checked_at for card in cards if card.checked_at]
    posted = sum(card.state is State.DISHES for card in cards)
    return {
        "ok": not broken,
        "facts": [
            {
                "label": f"Menus for {relative_day(day, now.date()).lower()}",
                "value": f"{posted} of {len(cards)}",
            },
            {"label": "Last checked", "value": f"{max(checks):%H:%M}" if checks else "not yet"},
            {"label": "Parsers needing a look", "value": ", ".join(broken) or "none"},
        ],
    }
