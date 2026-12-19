"""What the pages show: the right day, each restaurant's card, the week, and search."""

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from enum import StrEnum

from .errors import NotFound
from .models import DayMenu, Dish, Entry, Menu
from .parsing import find_week, fold, week_start
from .scraper import Scraper
from .store import MenuStore

NEXT_DAY_FROM = 15  # lunch is over by then, so the next lunch day is the useful one


class State(StrEnum):
    """What a restaurant has for a day."""

    DISHES = "dishes"
    PICTURE = "picture"
    WIDGET = "widget"
    CLOSED = "closed"  # it posted this week, with nothing on this day
    WAITING = "waiting"  # it hasn't posted this week

    @property
    def has_food(self) -> bool:
        """Whether there is something to choose from."""
        return self in (State.DISHES, State.PICTURE, State.WIDGET)


@dataclass
class Card:
    """One restaurant on one day. The JSON API returns the same thing."""

    id: str
    name: str
    city: str
    area: str
    website: str
    publishes: str
    state: State
    dishes: list[Dish] = field(default_factory=list)
    note: str | None = None
    picture: str | None = None
    widget: str | None = None
    error: str | None = None
    checked_at: datetime | None = None
    readable: bool = False  # whether there is a page showing how the menu was read


@dataclass
class WeekRow:
    """One restaurant's week: what it has on each working day."""

    id: str
    name: str
    states: list[State]


@dataclass
class Match:
    """A dish found by searching."""

    dish: Dish
    day: date
    restaurant_id: str
    restaurant: str


@dataclass
class SourceLine:
    """A line of a restaurant's page, and what was made of it."""

    text: str
    role: str | None = None  # "week", "day", "soup", "main" or "note"; None when it was skipped
    dish: int | None = None  # the dish's place in its day


@dataclass
class ReadDay:
    """The lines one day was read from, beside the result."""

    start: int  # the first line's number
    lines: list[SourceLine] = field(default_factory=list)
    menu: DayMenu | None = None  # the lines before the first day have none


def lunch_day(now: datetime) -> date:
    """The day people are choosing for: today, tomorrow once lunch is over, Monday at weekends."""
    day = now.date()
    if now.hour >= NEXT_DAY_FROM:
        day += timedelta(days=1)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day


def opening_day(store: MenuStore, now: datetime) -> date:
    """The day to open on: the lunch day, or the latest earlier one while nobody has posted it."""
    wanted = lunch_day(now)
    posted = {
        menu.day
        for restaurant_id in Scraper.registry
        if (entry := store.get(restaurant_id)) and entry.menu
        for menu in entry.menu.days
        if menu.dishes and menu.day <= wanted
    }
    return max(posted, default=wanted)


def working_week(day: date) -> list[date]:
    """Monday to Friday of a day's week."""
    monday = week_start(day)
    return [monday + timedelta(days=offset) for offset in range(5)]


def state_of(menu: Menu | None, day: date) -> State:
    """What a menu has for a day."""
    if menu and menu.picture:
        return State.PICTURE
    if menu and menu.widget:
        return State.WIDGET
    if menu and (found := menu.for_day(day)) and found.dishes:
        return State.DISHES
    posted = menu and any(week_start(other.day) == week_start(day) for other in menu.days)
    return State.CLOSED if posted else State.WAITING


def scraper_for(restaurant_id: str) -> type[Scraper]:
    """A restaurant by its id.

    Raises
    ------
    NotFound
        When there is no such restaurant.
    """
    if restaurant_id not in Scraper.registry:
        raise NotFound("There's no restaurant at this address.")
    return Scraper.registry[restaurant_id]


def card_for(store: MenuStore, restaurant_id: str, day: date) -> Card:
    """One restaurant's card for a day."""
    scraper = scraper_for(restaurant_id)
    entry = store.get(restaurant_id) or Entry(checked_at=datetime.min)
    menu = entry.menu
    found = menu.for_day(day) if menu else None
    return Card(
        id=scraper.id,
        name=scraper.name,
        city=scraper.city,
        area=scraper.area,
        website=scraper.website or scraper.url,
        publishes=scraper.publishes,
        state=state_of(menu, day),
        dishes=found.dishes if found else [],
        note=found.note if found else None,
        picture=menu.picture if menu else None,
        widget=menu.widget if menu else None,
        error=entry.error,
        checked_at=None if entry.checked_at == datetime.min else entry.checked_at,
        readable=bool(menu and menu.reading),
    )


def cards_for(store: MenuStore, day: date) -> list[Card]:
    """Every restaurant's card for a day: menus as dishes first, then the rest by name."""
    cards = [card_for(store, restaurant_id, day) for restaurant_id in Scraper.registry]
    order = list(State)
    return sorted(cards, key=lambda card: (order.index(card.state), card.name))


def week_rows(store: MenuStore, day: date) -> list[WeekRow]:
    """What every restaurant has on each working day of a day's week."""
    rows = []
    for card in cards_for(store, day):
        entry = store.get(card.id)
        menu = entry.menu if entry else None
        states = [state_of(menu, weekday) for weekday in working_week(day)]
        rows.append(WeekRow(card.id, card.name, states))
    return rows


def search(store: MenuStore, words: str, day: date) -> list[Match]:
    """The dishes in a day's week that contain every word, whatever the case or diacritics."""
    wanted = fold(words).split()
    if not wanted:
        return []
    week = working_week(day)
    matches = [
        Match(dish, menu.day, scraper.id, scraper.name)
        for scraper in Scraper.registry.values()
        if (entry := store.get(scraper.id)) and entry.menu
        for menu in entry.menu.days
        if menu.day in week
        for dish in menu.dishes
        if all(word in fold(dish.name) for word in wanted)
    ]
    return sorted(matches, key=lambda match: (match.day, match.restaurant, match.dish.price or 0))


def how_it_was_read(menu: Menu) -> list[ReadDay]:
    """The restaurant's own text, cut into days, each line marked with what was made of it."""
    if menu.reading is None:
        return []
    lines = [SourceLine(text) for text in menu.reading.text]
    parts = [ReadDay(start=0)]
    headings = {day.line: day for day in menu.days if day.line is not None}
    for number, line in enumerate(lines):
        if number in headings:
            line.role = "day"
            parts.append(ReadDay(start=number, menu=headings[number]))
        parts[-1].lines.append(line)
    for day in menu.days:
        for place, dish in enumerate(day.dishes):
            for number in dish.lines:
                lines[number].role, lines[number].dish = dish.kind.value, place
    for part in parts:
        mark_dates_and_notes(part, menu.days[0].day)
    return [part for part in parts if part.lines]


def mark_dates_and_notes(part: ReadDay, first_day: date) -> None:
    """Mark the line that dates the week, and the lines a holiday's note came from."""
    for line in part.lines:
        if part.menu is None and find_week(line.text, first_day):
            line.role = "week"
        elif part.menu and part.menu.note and line.role is None and line.text in part.menu.note:
            line.role = "note"
