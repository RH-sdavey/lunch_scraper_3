"""Paleta."""

import re
from datetime import date
from typing import override

from ...models import DayMenu, Kind
from ...parsing import LONG_DATE, MONTHS, Line, dish_from, fold, price_of, weekday_of
from ...scraper import Scraper


class Paleta(Scraper, id="paleta"):
    """Dates every day in full, and puts each price on the line after its dish."""

    name = "Paleta"
    city, area = "Ostrava", "Ostrava"
    url = "https://www.paletarestaurant.cz/menu/menu.php"
    website = "https://www.paletarestaurant.cz/"

    @override
    def parse(self, lines: list[Line], today: date) -> list[DayMenu]:
        days: list[DayMenu] = []
        waiting = None  # a dish still missing its price
        for line in lines:
            heading = LONG_DATE.search(line) if weekday_of(line) is not None else None
            if heading:
                day, month, year = heading.groups()
                when = date(int(year or today.year), MONTHS[month.lower()], int(day))
                days.append(DayMenu(day=when, line=line.number))
                waiting = None
            elif not days:
                continue
            elif re.fullmatch(r"\d{2,4}\s*Kč", line):
                if waiting:
                    days[-1].dishes.append(
                        dish_from(waiting, price=price_of(line), price_line=line)
                    )
                waiting = None
            elif "polevka" in fold(line) and not days[-1].dishes:
                name = re.sub(r"\(.*", "", line)  # "(soup is FREE with a menu)"
                days[-1].dishes.append(dish_from(line, Kind.SOUP, name=name))
            else:
                waiting = line
        return days
