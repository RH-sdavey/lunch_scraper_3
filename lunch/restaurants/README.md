# Adding a restaurant

A restaurant is one module in the folder of its area. Importing it registers it, so there is no list to update.

## 1. Pick how it publishes its menu

| It publishes | Base class | You write |
|---|---|---|
| Text on a web page | `Scraper` | `parse()` |
| A PDF linked from a page | `PdfScraper` | `parse()` |
| A picture | `PictureScraper` | nothing but its details |
| A widget from another site | `WidgetScraper` | the widget's address, also allowed in `CONTENT_POLICY` in `main.py` |

A restaurant that only posts on Facebook can't be added. A program can't read it.

## 2. Save its page

Put it in `tests/fixtures/`, in the folder for the month. The parser is written and tested against this copy, so the real site is left alone while you work.

## 3. Write the parser

`parse()` gets the menu's lines, already tidied, and returns the days:

```python
class Example(Scraper, id="example"):
    """Puts the soup first, then each dish with its price on the same line."""

    name = "Example"
    city, area = "Ostrava", "city centre"
    url = "https://example.com/menu"
    markers = ("Pondělí", "Pátek")

    @override
    def parse(self, lines: list[Line], today: date) -> list[DayMenu]:
        week = require_week(lines[0], today)
        days = []
        for day, body in days_of_week(lines, week):
            for line in body:
                kind = Kind.MAIN if day.dishes else Kind.SOUP
                day.dishes.append(dish_from(line, kind))
            days.append(day)
        return days
```

`parsing.py` does the Czech parts:

- `require_week()` finds which week the menu is for, in any of the ways restaurants write it, and refuses a menu with no date.
- `days_of_week()` splits the lines at the weekday headings.
- `dish_from()` takes the name and price out of a line and remembers where the line stood. That's what lights up on the reading page, so build dishes with it.

If the page is laid out so that its menu is hard to find, set `markers` to words that only the menu's own block has together, or override `find_menu()`.

## 4. Test it

Add the page to `tests/test_restaurants.py`. It then has to pass the shared checks: five days, sensible prices, and every dish traceable to its text. Add a test of its own for anything unusual about it.

```bash
pytest tests/test_restaurants.py
pytest -m live -k example
```

Last, open `/restaurants/example` and look at which lines stayed dark. Any dish among them was missed.
