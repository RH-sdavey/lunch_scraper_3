"""What reading a restaurant produces: plain, typed data with no HTML in it.

The same classes are the cache file, the JSON API and what the templates draw.
"""

from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum


class Kind(StrEnum):
    """What a dish is."""

    SOUP = "soup"
    MAIN = "main"


@dataclass
class Dish:
    """One dish, and the lines of the restaurant's page it was read from."""

    name: str
    kind: Kind = Kind.MAIN
    price: int | None = None
    lines: list[int] = field(default_factory=list)


@dataclass
class DayMenu:
    """One day's dishes, or the note that explains why there are none."""

    day: date
    line: int | None = None
    dishes: list[Dish] = field(default_factory=list)
    note: str | None = None


@dataclass
class Reading:
    """How a menu was read: the text it came from, and how long each step took."""

    text: list[str]
    size: int
    fetch_ms: int = 0
    read_ms: int = 0


@dataclass
class Menu:
    """Everything one restaurant publishes, in whichever form it publishes it."""

    days: list[DayMenu] = field(default_factory=list)
    picture: str | None = None
    widget: str | None = None
    reading: Reading | None = None

    def for_day(self, day: date) -> DayMenu | None:
        """The menu for one day, if the restaurant posted one."""
        return next((menu for menu in self.days if menu.day == day), None)


@dataclass
class Entry:
    """The last good menu, and how the latest check went."""

    checked_at: datetime
    menu: Menu | None = None
    error: str | None = None
