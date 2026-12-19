"""Moravská chalupa."""

from datetime import date
from typing import override

from ...models import DayMenu, Kind
from ...parsing import Line, clean_dish, days_of_week, dish_from, fold, price_of, require_week
from ...scraper import Scraper

SECTIONS = ("polevka", "hlavni jidlo", "business menu")


class MoravskaChalupa(Scraper, id="moravska-chalupa"):
    """Groups each day under headings, and prints one price for all the ordinary mains."""

    name = "Moravská chalupa"
    city, area = "Ostrava", "Ostrava"
    url = "https://www.moravskachalupa.cz/denni-menu"
    markers = ("Týdenní menu", "Pondělí", "Pátek")

    @override
    def parse(self, lines: list[Line], today: date) -> list[DayMenu]:
        week = require_week(" ".join(lines[:3]), today)
        menu_price = next((price_of(line) for line in lines if "menu cena" in fold(line)), None)
        days = []
        for day, body in days_of_week(lines, week):
            section = None
            for line in body:
                text = fold(line)
                heading = next((name for name in SECTIONS if text.startswith(name)), None)
                if heading:
                    section = heading
                elif "menu cena" in text or "varime pouze" in text:  # "we cook only one menu"
                    continue
                elif section == "polevka":
                    day.dishes.append(dish_from(line, Kind.SOUP))
                elif section == "hlavni jidlo":
                    day.dishes.append(dish_from(line, price=menu_price))
                elif section == "business menu":
                    day.dishes.append(dish_from(line, name=f"Business: {clean_dish(line)}"))
            days.append(day)
        return days
