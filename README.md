# Lunch Scraper

[![Checks](https://github.com/RH-sdavey/lunch_scraper_3/actions/workflows/checks.yml/badge.svg)](https://github.com/RH-sdavey/lunch_scraper_3/actions/workflows/checks.yml)

**What's for lunch?** Every restaurant publishes its menu its own way: a web page, a weekly PDF, a picture, a widget. This reads them all and puts them on one page.

![The opening page: a steaming bowl on a gingham tablecloth, above the week's menus](docs/home.png)

I rebuild this project whenever I want to learn something properly. It started as a Chrome extension, then a Flask app. This is version four, and it's where I keep the things I'd reach for today.

## Watch a menu being read

The interesting part of a scraper is normally invisible, so this one shows its work. Every dish remembers the exact lines it came from. The reading page puts the restaurant's raw text beside the finished menu and lights up each line as it's used. Point at a dish to see its source.

![Lines of a restaurant's PDF on the left, and the menu they became on the right](docs/reading.png)

## How it works

```mermaid
flowchart LR
    subgraph sites [Restaurants' own websites]
        page[Web page]
        pdf[Weekly PDF]
        picture[Picture]
        widget[Widget]
    end
    sites -->|fetch| checker[Checker<br>polite, side by side]
    checker -->|find the menu, parse it| store[(Last good menus)]
    store --> pages[Pages<br>Jinja and HTMX]
    store --> api[JSON API]
```

- **A restaurant is one small class.** It registers itself and says only what is particular to it. [Adding one](lunch/restaurants/README.md) takes a saved page, a `parse()` method and a test.
- **One failure stays small.** If a site is down or redesigned, its last good menu stays up with a note, and the others carry on.
- **It's polite.** It says what it is, checks a few times a day, and never asks a restaurant more than once in ten minutes, however many people press the button.
- **It never passes last week's menu off as today's.** Each menu is dated from its own text. If the text has no date, the menu is refused.
- **Search understands Czech.** `gulas` finds `guláš`.

## What's in the toolbox

| | |
|---|---|
| **Python** | Async fetching with `httpx` and task groups, dataclasses used all the way from parser to API, type hints throughout |
| **FastAPI** | App factory, dependency injection, typed responses, generated [API docs](#api) |
| **Front end** | Server-rendered Jinja with HTMX, so it works without JavaScript. No build step, and the bowl is plain canvas |
| **Parsing** | BeautifulSoup for pages, pdfplumber for PDFs |
| **Testing** | pytest against real saved pages from two different weeks, with the network and the clock replaced |
| **Security** | A strict content security policy, nothing loaded from a CDN by the pages, a container that doesn't run as root |
| **Delivery** | Docker, and GitHub Actions that lint, test and build on every push |

## Run it

With Docker:

```bash
docker build -t lunch-scraper .
docker run --rm -p 8000:8000 lunch-scraper
```

Or with Python 3.12 or newer:

```bash
pip install -r requirements.txt
uvicorn lunch.main:app --reload
```

Then open <http://localhost:8000>. The first menus arrive within a few seconds.

`compose.yaml` is for my home server, which is why it expects a `homehub` network.

| Setting | Default | What it does |
|---|---|---|
| `LUNCH_DATA_DIR` | `data` | Where the last good menus are kept |
| `LUNCH_SCHEDULER` | `true` | Whether the app checks the restaurants by itself |
| `LUNCH_TIMEZONE` | `Europe/Prague` | What decides which day "today" is |
| `LUNCH_HUB_PORT` | none | Links back to a HomeHub on the same machine |
| `LUNCH_PORTFOLIO_URL` | my portfolio | Where the header links otherwise |

## Test it

```bash
pip install -r requirements-dev.txt
pytest              # the saved pages, no network
pytest -m live      # the restaurants' real websites
ruff check . && ruff format --check .
```

## API

| | |
|---|---|
| `GET /api/menus?day=2026-12-18` | Every restaurant's menu for a day, by default the next lunch day |
| `GET /api/restaurants` | The restaurants, and how each publishes its menu |
| `GET /status`, `GET /health` | For a dashboard tile and for the container |
| `GET /docs` | Interactive documentation |

## Where things are

```
lunch/
  main.py         puts the app together
  web.py          the routes
  board.py        what the pages show: the day, the cards, the week, search
  checker.py      when and how the restaurants are checked
  scraper.py      the framework a restaurant plugs into
  parsing.py      Czech weekdays, dates, prices and allergen codes
  store.py        the last good menus
  models.py       Dish, DayMenu, Menu
  restaurants/    one small module per restaurant
tests/fixtures/   saved menu pages the parsers are tested against
```

The font is [Mona Sans](lunch/static/assets/fonts/MONA-SANS-LICENSE.txt). The menus belong to their restaurants.
