import asyncio
from datetime import date, datetime, timedelta

import httpx
import pytest

from lunch import board
from lunch.board import State
from lunch.checker import Checker, new_client, next_pause
from lunch.models import Entry
from lunch.scraper import Scraper
from lunch.store import MenuStore

FRIDAY = "2026-12-18"
PERSON = {"accept": "text/html"}


def by_id(response, restaurant_id):
    return next(each for each in response.json()["restaurants"] if each["id"] == restaurant_id)


# ---------- The right day ----------


@pytest.mark.parametrize(
    ("now", "day"),
    [
        (datetime(2026, 11, 16, 9), date(2026, 11, 16)),  # Monday morning: today
        (datetime(2026, 11, 16, 16), date(2026, 11, 17)),  # after lunch: tomorrow
        (datetime(2026, 11, 14, 10), date(2026, 11, 16)),  # Saturday: Monday
        (datetime(2026, 11, 20, 16), date(2026, 11, 23)),  # Friday evening: Monday
    ],
)
def test_lunch_day(now, day):
    assert board.lunch_day(now) == day


def test_the_page_opens_on_today(app):
    page = app.get("/").text
    assert "<h2>Friday 18 December</h2>" in page
    assert "Today" in page
    assert "Pikantní kuřecí nudličky se zeleninou" in page


def test_until_monday_is_posted_the_page_opens_on_the_latest_menu_and_says_so(app, clock):
    clock.now += timedelta(hours=7)  # Friday evening
    page = app.get("/").text
    assert "<h2>Friday 18 December</h2>" in page
    assert "Nobody has posted Monday 21 December yet" in page


def test_last_week_is_never_passed_off_as_this_week(app):
    menus = app.get("/api/menus?day=2026-12-21")
    assert by_id(menus, "kaskada")["state"] == State.WAITING
    assert by_id(menus, "kaskada")["dishes"] == []


# ---------- Pages ----------


def test_the_page_before_the_first_check(empty_app):
    page = empty_app.get("/")
    assert page.status_code == 200
    assert "Not checked yet" in page.text


def test_pictures_and_widgets_have_cards_too(app):
    page = app.get("/").text
    assert "listopad2.png" in page
    assert 'src="https://www.menicka.cz/api/iframe/?id=6942&amp;size=16"' in page


def test_how_a_menu_was_read(app):
    page = app.get("/restaurants/u-rady").text
    assert "From a weekly PDF to a menu" in page
    assert page.count('class="from-week"') == 1
    assert page.count('class="from-day"') == 5
    assert page.count('class="from-soup"') == 5


def test_only_menus_read_from_text_have_a_reading(app):
    assert app.get("/restaurants/u-stura").status_code == 404


@pytest.mark.parametrize("words", ["rizek", "ŘÍZEK", "  lopata rizek "])
def test_search_ignores_case_diacritics_and_order(app, words):
    found = app.get("/search", params={"day": FRIDAY, "q": words}).text
    assert "Vepřový řízek jako lopata" in found
    assert "Friday, Paleta, 169 Kč" in found


def test_search_without_a_match_suggests_what_to_do(app):
    found = app.get("/search", params={"day": FRIDAY, "q": "<b>sushi"}).text
    assert "No dish with “&lt;b&gt;sushi” this week" in found


# ---------- Refusals ----------


@pytest.mark.parametrize(
    ("path", "status"),
    [("/nowhere", 404), ("/restaurants/nope", 404), ("/?day=someday", 422)],
)
def test_a_person_gets_a_page_and_a_program_gets_json(app, path, status):
    person, program = app.get(path, headers=PERSON), app.get(path, headers={"accept": "*/*"})
    assert person.status_code == program.status_code == status
    assert "Not on the menu" in person.text
    assert program.json()["detail"]


def test_the_browser_may_load_nothing_from_elsewhere(app):
    policy = app.get("/").headers["content-security-policy"]
    assert "default-src 'self'" in policy
    assert "script-src" not in policy


# ---------- Checking the restaurants ----------


def test_a_restaurant_is_not_asked_twice_in_ten_minutes(app, websites, clock):
    websites.visits.clear()
    card = app.post(f"/restaurants/paleta/refresh?day={FRIDAY}")
    assert 'id="card-paleta"' in card.text
    assert websites.visits == []
    clock.now += timedelta(minutes=11)
    app.post(f"/restaurants/paleta/refresh?day={FRIDAY}")
    assert len(websites.visits) == 1


def test_two_visitors_at_once_cause_one_request(empty_app, websites):
    checker = empty_app.app.state.checker

    async def both():
        await asyncio.gather(checker.check("paleta"), checker.check("paleta"))

    empty_app.portal.call(both)
    assert len(websites.visits) == 1


def test_one_site_down_keeps_its_last_menu_and_leaves_the_others_alone(app, websites, clock):
    websites.down.add("www.paletarestaurant.cz")
    clock.now += timedelta(hours=1)
    app.portal.call(app.app.state.checker.check_all)
    menus = app.get("/api/menus")
    assert by_id(menus, "paleta")["error"] == "The restaurant's website didn't answer."
    assert by_id(menus, "paleta")["dishes"]
    assert by_id(menus, "kaskada")["error"] is None
    assert "This is the last menu that was read." in app.get("/").text


def test_a_parser_that_crashes_tells_the_visitor_nothing_technical(app, clock, monkeypatch):
    def crash(self, lines, today):
        raise IndexError("list index out of range")

    monkeypatch.setattr(Scraper.registry["paleta"], "parse", crash)
    clock.now += timedelta(hours=1)
    card = app.post(f"/restaurants/paleta/refresh?day={FRIDAY}").text
    assert "No menu found on its page" in card
    assert "index" not in card


def test_checks_are_more_frequent_on_a_weekday_morning():
    assert next_pause(datetime(2026, 12, 18, 9)) == timedelta(hours=2)
    assert next_pause(datetime(2026, 12, 18, 20)) == timedelta(hours=6)
    assert next_pause(datetime(2026, 12, 19, 9)) == timedelta(hours=6)


async def test_a_failed_round_does_not_end_the_checks(tmp_path, clock, monkeypatch):
    rounds = []

    async def check_all():
        rounds.append(1)
        if len(rounds) == 1:
            raise OSError("disk full")
        raise asyncio.CancelledError

    async with new_client(httpx.MockTransport(lambda request: httpx.Response(404))) as client:
        checker = Checker(MenuStore(tmp_path / "menus.json"), client, clock)
        monkeypatch.setattr(checker, "check_all", check_all)
        monkeypatch.setattr("lunch.checker.next_pause", lambda now: timedelta(0))
        with pytest.raises(asyncio.CancelledError):
            await checker.run_forever()
    assert len(rounds) == 2


# ---------- The cache ----------


def test_menus_survive_a_restart(app):
    store = app.app.state.checker.store
    assert MenuStore(store.path).get("u-rady") == store.get("u-rady")


@pytest.mark.parametrize("content", ["not json", '{"paleta": {}}', '{"version": 1}'])
def test_an_unreadable_cache_is_started_afresh(tmp_path, content, clock):
    path = tmp_path / "menus.json"
    path.write_text(content, "utf-8")
    store = MenuStore(path)
    assert store.get("paleta") is None
    store.put("paleta", Entry(checked_at=clock()))
    assert MenuStore(path).get("paleta") == Entry(checked_at=clock())


# ---------- For programs ----------


def test_the_api_returns_dishes_and_prices(app):
    menus = app.get("/api/menus")
    assert menus.json()["day"] == FRIDAY
    soup = by_id(menus, "kaskada")["dishes"][0]
    assert (soup["name"], soup["kind"], soup["price"]) == ("Kulajda", "soup", 39)


def test_the_api_lists_the_restaurants(app):
    listed = app.get("/api/restaurants").json()
    assert len(listed) == 6
    assert {"id", "name", "city", "area", "website", "publishes"} == set(listed[0])


def test_the_hub_tile(app):
    tile = app.get("/status").json()
    assert tile["ok"] is True
    assert [fact["value"] for fact in tile["facts"]] == ["4 of 6", "11:00", "none"]
    assert app.get("/health").json() == {"ok": True}
