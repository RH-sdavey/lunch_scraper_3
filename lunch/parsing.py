"""Shared helpers for Czech lunch menus: weekdays, dates, prices and allergen codes."""

import re
import unicodedata
from collections.abc import Iterable, Iterator
from datetime import date, timedelta

from .errors import LayoutChanged
from .models import DayMenu, Dish, Kind

WEEKDAYS = ("pondělí", "úterý", "středa", "čtvrtek", "pátek", "sobota", "neděle")
MONTHS = {
    "ledna": 1,
    "února": 2,
    "března": 3,
    "dubna": 4,
    "května": 5,
    "června": 6,
    "července": 7,
    "srpna": 8,
    "září": 9,
    "října": 10,
    "listopadu": 11,
    "prosince": 12,
}
LONG_DATE = re.compile(rf"(\d{{1,2}})\.\s*({'|'.join(MONTHS)})\s*(\d{{4}})?", re.I)
DATE_RANGE = re.compile(
    r"(?P<day>\d{1,2})\s*\.?\s*(?:(?P<month>\d{1,2})\s*\.)?\s*(?:\d{4})?"  # 16. | 16.11. | 16
    r"\s*(?:[-–]\s*(?:do\s*)?|do\s*)"  # - | do
    r"(?P<end_day>\d{1,2})\s*\.\s*(?P<end_month>\d{1,2})(?!\d)\s*\.?\s*(?P<year>\d{4})?",
    re.I,
)
PRICE = re.compile(r"(\d{2,4})\s*(?:,\s*[-–]?\s*(?:Kč)?|Kč|CZK)(?!\d)", re.I)
LEADERS = re.compile(r"[.…]{3,}.*$")
NUMBERING = re.compile(r"^\s*(?:[IVX]+\.|\d+[.)])\s*")
ALLERGENS = re.compile(r"\*?\s*\(\s*(?:A\s*)?[\d\s,.a-z]+\)\s*$", re.I)


class Line(str):
    """A line of text that remembers where on the page it stood."""

    number: int

    def __new__(cls, text: str, number: int) -> "Line":
        """Build the line from its text and its position."""
        line = super().__new__(cls, text)
        line.number = number
        return line


def lines_of(text: str) -> list[Line]:
    """The lines that say something, tidied and numbered from 0."""
    tidy = (" ".join(raw.split()) for raw in text.splitlines())
    return [Line(line, number) for number, line in enumerate(filter(None, tidy))]


def fold(text: str) -> str:
    """Lower case without diacritics: ``Pondělí`` becomes ``pondeli``."""
    decomposed = unicodedata.normalize("NFD", text.lower())
    return "".join(char for char in decomposed if unicodedata.category(char) != "Mn")


FOLDED_WEEKDAYS = tuple(fold(name) for name in WEEKDAYS)


def weekday_of(line: str) -> int | None:
    """The weekday a line starts with, Monday being 0: ``PONDĚLÍ:``, ``Středa``."""
    start = re.match(r"\w+", fold(line.strip()))
    if start and start.group() in FOLDED_WEEKDAYS:
        return FOLDED_WEEKDAYS.index(start.group())
    return None


def split_by_weekday(lines: Iterable[Line]) -> dict[int, list[Line]]:
    """The lines under each weekday's heading, the heading itself first."""
    days: dict[int, list[Line]] = {}
    current: list[Line] | None = None
    for line in lines:
        weekday = weekday_of(line)
        if weekday is not None:
            current = days[weekday] = []
        if current is not None:
            current.append(line)
    return days


def days_of_week(lines: Iterable[Line], monday: date) -> Iterator[tuple[DayMenu, list[Line]]]:
    """Each weekday on the menu as an empty day, with the lines its dishes are in."""
    for weekday, (heading, *body) in sorted(split_by_weekday(lines).items()):
        yield DayMenu(day=monday + timedelta(days=weekday), line=heading.number), body


def price_of(line: str) -> int | None:
    """The price in crowns: ``| 149,- Kč``, ``169 Kč`` or ``……159,-``."""
    match = PRICE.search(line)
    return int(match.group(1)) if match else None


def clean_dish(text: str) -> str:
    """A dish's name alone, without numbering, allergen codes, dotted leaders or price."""
    text = PRICE.sub("", LEADERS.sub("", text)).strip(" |")
    text = NUMBERING.sub("", text)
    for _ in range(2):  # "(200g) (A 1,3)"
        text = ALLERGENS.sub("", text.strip())
    text = re.sub(r"\s+([,.])", r"\1", text.rstrip("* "))
    text = re.sub(r",(?=[^\W\d])", ", ", text)
    return " ".join(text.split()).strip(" ,|")


def dish_from(
    line: Line,
    kind: Kind = Kind.MAIN,
    *,
    name: str | None = None,
    price: int | None = None,
    price_line: Line | None = None,
) -> Dish:
    """A dish that remembers where it was read.

    Parameters
    ----------
    line
        The line with the dish's name, and its price unless one of the next two says otherwise.
    kind
        Soup or main course.
    name
        The part of the line that is the name, when it isn't all of it.
    price
        A price printed once for several dishes.
    price_line
        The line holding the price, when it has one of its own.
    """
    sources = [line] if price_line is None else [line, price_line]
    if price is None:
        price = next(filter(None, map(price_of, sources)), None)
    return Dish(clean_dish(name or line), kind, price, [source.number for source in sources])


def week_start(day: date) -> date:
    """The Monday of a day's week."""
    return day - timedelta(days=day.weekday())


def nearest_date(day: int, month: int, year: str | None, today: date) -> date:
    """The date meant by a day and month; without a year, the one closest to today."""
    if year:
        return date(int(year), month, day)
    candidates = [date(today.year + offset, month, day) for offset in (-1, 0, 1)]
    return min(candidates, key=lambda candidate: abs(candidate - today))


def find_week(text: str, today: date) -> date | None:
    """The Monday of the week a menu is for, or None when the text has no date.

    Restaurants write it as ``16.-20.11.2026``, ``od 9.11.- 13.11.2026``, ``16-20.11.``,
    ``14.-18.12``, ``OD 16.11. DO 20.11.2026`` or ``Pondělí, 9. listopadu 2026``.
    """
    if match := DATE_RANGE.search(text):
        end_month = int(match["end_month"])
        start_month = int(match["month"] or end_month)
        end = nearest_date(int(match["end_day"]), end_month, match["year"], today)
        # The year belongs to the last day: 28.12.-1.1.2027 starts in 2026.
        start_year = end.year - (start_month > end_month)
        return week_start(date(start_year, start_month, int(match["day"])))
    if match := LONG_DATE.search(text):
        day, month, year = match.groups()
        return week_start(nearest_date(int(day), MONTHS[month.lower()], year, today))
    return None


def require_week(text: str, today: date) -> date:
    """The Monday of the week a menu is for.

    Raises
    ------
    LayoutChanged
        When the text doesn't say. Guessing could pass last week's menu off as this week's.
    """
    week = find_week(text, today)
    if week is None:
        raise LayoutChanged("The menu doesn't say which week it's for.")
    return week
