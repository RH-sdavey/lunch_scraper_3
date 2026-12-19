"""Restaurace U Rady."""

import re
from datetime import date
from typing import override

from ...models import DayMenu, Kind
from ...parsing import Line, clean_dish, days_of_week, dish_from, fold, price_of, require_week
from ...scraper import PdfScraper

FOOTER = ("po domluve", "coca cola", "salatek", "seznam alergenu")


class URady(PdfScraper, id="u-rady"):
    """Numbers its mains in Roman numerals, and lets a long dish run on to a second line."""

    name = "Restaurace U Rady"
    city, area = "Ostrava", "city centre"
    url = "https://restauraceurady.cz/tydenni-menu/"

    @override
    def parse(self, lines: list[Line], today: date) -> list[DayMenu]:
        week = require_week(lines[0] if lines else "", today)
        days = []
        for day, body in days_of_week(lines, week):
            for index, line in enumerate(body):
                text = fold(line)
                latest = day.dishes[-1] if day.dishes else None
                if text.startswith(FOOTER):
                    break
                if "svatek" in text:
                    day.note = " – ".join(body[index : index + 2])
                    break
                if re.match(r"[IVX]+\.", line):
                    day.dishes.append(dish_from(line))
                elif latest is None:
                    day.dishes.append(dish_from(line, Kind.SOUP))
                elif latest.kind is Kind.MAIN and latest.price is None:
                    latest.name += f", {clean_dish(line)}"
                    latest.price = price_of(line)
                    latest.lines.append(line.number)
            days.append(day)
        return days
