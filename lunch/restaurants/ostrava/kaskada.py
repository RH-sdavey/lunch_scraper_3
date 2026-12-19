"""Kaskáda."""

from collections.abc import Iterator
from datetime import date
from typing import override

from ...errors import LayoutChanged
from ...models import DayMenu, Dish, Kind
from ...parsing import Line, days_of_week, dish_from, find_week, fold, price_of, require_week
from ...scraper import Scraper, soup_of

HEADING = "Obědové menu"


class Kaskada(Scraper, id="kaskada"):
    """Puts each dish's number, name and price on lines of their own."""

    name = "Kaskáda"
    city, area = "Ostrava", "Nová Karolina"
    url = "https://kaskadarestaurant.cz/"

    @override
    def find_menu(self, raw: bytes, today: date) -> str:
        """The newest menu on the page, which keeps old weeks hidden in its HTML."""
        blocks = []
        for heading in soup_of(raw).find_all(string=lambda text: text and HEADING in text):
            for block in heading.parents:
                text = block.get_text("\n")
                if "Pátek" in text:
                    blocks.append((find_week(text[:80], today) or date.min, text))
                    break
        if not blocks:
            raise LayoutChanged
        return max(blocks)[1]

    @override
    def parse(self, lines: list[Line], today: date) -> list[DayMenu]:
        start = next(index for index, line in enumerate(lines) if HEADING in line)
        week = require_week(lines[start], today)
        days = []
        for day, body in days_of_week(lines[start:], week):
            if day.day.weekday() < 5:
                day.note = holiday_note(body)
                day.dishes = [] if day.note else list(dishes_in(body))
                days.append(day)
        return days


def holiday_note(body: list[Line]) -> str | None:
    """The note that replaces a public holiday's dishes."""
    note = [line for line in body[:3] if "svatek" in fold(line) or "listku" in fold(line)]
    return " ".join(note) or None


def dishes_in(body: list[Line]) -> Iterator[Dish]:
    """The dishes in one day's lines."""
    latest = None
    lines = iter(body)
    for line in lines:
        start = fold(line)
        if start.startswith("dobrou chut"):
            return
        if start.startswith("polevka"):
            price_line = line if price_of(line) else next(lines, line)
            soup = line.partition(":")[2] or line
            yield dish_from(line, Kind.SOUP, name=soup, price_line=price_line)
        elif line.rstrip(".").isdigit():
            name = next(lines, None)
            if name is None:
                return
            latest = dish_from(name, price_line=None if price_of(name) else next(lines, None))
            yield latest
        elif start.startswith("k menu 3") and latest:  # the dessert that comes with the last dish
            latest.name += f" + {line.partition(':')[2].strip()}"
            latest.lines.append(line.number)
