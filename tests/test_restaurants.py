"""Every parser against saved copies of its restaurant's page, from two different weeks.

When a restaurant redesigns its site, save the new page as a fixture and these show what broke.
"""

from datetime import date, datetime

import httpx
import pytest

from lunch.checker import new_client
from lunch.errors import LayoutChanged, RestaurantError
from lunch.models import Kind
from lunch.scraper import Scraper

NOVEMBER = date(2026, 11, 14)
DECEMBER = date(2026, 12, 18)
TEXT_MENUS = {
    "kaskada": "kaskada.html",
    "moravska-chalupa": "moravska_chalupa.html",
    "paleta": "paleta.html",
    "u-rady": "u_rady_menu.pdf",
}


def summary(day):
    return [(dish.kind.value, dish.name, dish.price) for dish in day.dishes]


def test_every_restaurant_registered_itself():
    assert set(TEXT_MENUS) | {"u-stura", "obecni-dum-koberice"} == set(Scraper.registry)


@pytest.mark.parametrize(("restaurant_id", "page"), TEXT_MENUS.items())
def test_a_whole_week_is_read(read, restaurant_id, page):
    menu = read(restaurant_id, f"december/{page}", DECEMBER)
    week = [day for day in menu.days if day.day.weekday() < 5]
    assert [day.day for day in week] == [date(2026, 12, day) for day in range(14, 19)]
    for day in week:
        mains = [dish for dish in day.dishes if dish.kind is Kind.MAIN]
        assert len(mains) >= 3
        assert all(100 <= dish.price <= 400 for dish in mains)
        assert all(len(dish.name) > 8 for dish in mains)


@pytest.mark.parametrize("week", ["november", "december"])
@pytest.mark.parametrize(("restaurant_id", "page"), TEXT_MENUS.items())
def test_every_dish_points_at_the_text_it_came_from(read, restaurant_id, page, week):
    menu = read(restaurant_id, f"{week}/{page}", NOVEMBER if week == "november" else DECEMBER)
    for day in menu.days:
        for dish in day.dishes:
            source = " ".join(menu.reading.text[number] for number in dish.lines)
            first_word = dish.name.removeprefix("Business: ").split()[0].strip(",")
            assert first_word in source


def test_kaskada_picks_the_newest_week_not_the_hidden_old_ones(read):
    menu = read("kaskada", "november/kaskada.html", NOVEMBER)
    monday, tuesday = menu.days[:2]
    assert monday.day == date(2026, 11, 16)
    assert monday.dishes[0].name.startswith("Papriková zelná")
    assert [dish.price for dish in monday.dishes] == [39, 149, 169, 279]
    assert tuesday.dishes == []
    assert "svátek" in tuesday.note.lower()


def test_kaskada_adds_the_dessert_to_its_dish(read):
    monday = read("kaskada", "december/kaskada.html", DECEMBER).days[0]
    assert monday.dishes[-1].name.endswith("hranolky + Italská zmrzlina dle denní nabídky")
    assert len(monday.dishes[-1].lines) == 3


def test_moravska_chalupa(read):
    menu = read("moravska-chalupa", "november/moravska_chalupa.html", NOVEMBER)
    monday = summary(menu.days[0])
    assert monday[0] == ("soup", "Vývar s nudlemi", None)
    assert monday[1] == ("main", "Pikantní kuřecí nudličky, jasmínová rýže", 169)
    assert monday[3][1].startswith("Business: Pečený králík")
    assert monday[3][2] == 299
    # "We cook only one menu" is not a dish.
    assert [name for _, name, _ in summary(menu.days[2])] == ["Kulajda", "Vepřové rizoto se sýrem"]


def test_paleta(read):
    monday, tuesday = read("paleta", "november/paleta.html", NOVEMBER).days[:2]
    assert monday.day == date(2026, 11, 9)
    assert monday.dishes[0].name.startswith("Smažené krůtí řízečky")
    assert monday.dishes[0].price == 169
    assert tuesday.dishes[2].price == 184


def test_paleta_keeps_the_free_soup(read):
    monday = read("paleta", "december/paleta.html", DECEMBER).days[0]
    assert summary(monday)[0] == ("soup", "Hrachová polévka s uzeninou", None)
    assert len(monday.dishes) == 5


def test_u_rady_pdf(read):
    monday, tuesday = read("u-rady", "november/u_rady_menu.pdf", NOVEMBER).days[:2]
    assert summary(monday) == [
        ("soup", "Francouzská cibulačka", None),
        ("main", "Segedinský guláš, houskový knedlík", 159),
        ("main", "Smažená kuřecí játra, bramborová kaše, ledový salát se špekem", 169),
        ("main", "Hovězí steak, omáčka z pečených paprik, hranolky", 219),
    ]
    assert tuesday.dishes == []
    assert "Státní svátek" in tuesday.note


def test_u_rady_joins_a_dish_that_runs_on_to_a_second_line(read):
    monday = read("u-rady", "december/u_rady_menu.pdf", DECEMBER).days[0]
    name = "Smažený karbanátek plněný nivou, bramborová kaše, zelný salát s křenem"
    assert summary(monday)[2] == ("main", name, 169)
    assert len(monday.dishes[2].lines) == 2


def test_u_stura_finds_the_menu_picture(read):
    menu = read("u-stura", "november/u_stura.html", NOVEMBER)
    assert menu.picture.startswith("https://cdn1.artcltn.com/storage/")
    assert menu.picture.endswith("/listopad2.png")


@pytest.mark.parametrize("restaurant_id", ["kaskada", "moravska-chalupa", "paleta", "u-stura"])
def test_a_page_without_a_menu_says_so(restaurant_id):
    with pytest.raises(LayoutChanged):
        Scraper.registry[restaurant_id]().read(b"<html><p>Zavreno</p></html>", DECEMBER)


def test_a_missing_pdf_says_so():
    with pytest.raises(LayoutChanged, match="no PDF"):
        Scraper.registry["u-rady"]().find_pdf(b"<html><a href='/kontakt'>Kontakt</a></html>")


@pytest.mark.live
@pytest.mark.parametrize("restaurant_id", sorted(Scraper.registry))
async def test_the_real_website_today(restaurant_id):
    async with new_client() as client:
        try:
            menu = await Scraper.registry[restaurant_id]().scrape(client, datetime.now().date())
        except (RestaurantError, httpx.HTTPError) as error:
            pytest.fail(f"{restaurant_id}: {error}")
    assert menu.days or menu.picture or menu.widget
