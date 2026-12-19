from datetime import date

import pytest

from lunch.errors import LayoutChanged
from lunch.parsing import (
    clean_dish,
    dish_from,
    find_week,
    fold,
    lines_of,
    price_of,
    require_week,
    split_by_weekday,
    weekday_of,
)

TODAY = date(2026, 11, 14)


def test_lines_remember_where_they_stood():
    lines = lines_of("  Monday \n\n  Soup \u00a0 of the   day\n")
    assert lines == ["Monday", "Soup of the day"]
    assert [line.number for line in lines] == [0, 1]


def test_fold_drops_case_and_diacritics():
    assert fold("Příliš žluťoučký KŮŇ") == "prilis zlutoucky kun"


@pytest.mark.parametrize(
    ("line", "weekday"),
    [
        ("PONDĚLÍ:", 0),
        ("Pondělí, 9. listopadu 2026", 0),
        ("Středa ", 2),
        ("ČTVRTEK:", 3),
        ("PÁTEK", 4),
        ("Polévka: Gulášová", None),
        ("", None),
    ],
)
def test_weekday_of(line, weekday):
    assert weekday_of(line) == weekday


def test_split_by_weekday():
    lines = lines_of("Menu\nPondělí\nSoup A\nÚterý\nSoup B\nMain B")
    assert split_by_weekday(lines) == {0: ["Pondělí", "Soup A"], 1: ["Úterý", "Soup B", "Main B"]}


@pytest.mark.parametrize(
    ("line", "price"),
    [
        ("| 149,- Kč", 149),
        ("Segedinský guláš……..…159,-", 159),
        ("169 Kč", 169),
        ("39,Kč", 39),
        ("Denní menu cena : 169Kč", 169),
        ("(A 1,3,7)", None),
        ("Vývar s nudlemi (A 1,3)", None),
    ],
)
def test_price_of(line, price):
    assert price_of(line) == price


@pytest.mark.parametrize(
    ("text", "name"),
    [
        (
            "I. Segedinský guláš, houskový knedlík*(1a,3,7)….……...……159,-",
            "Segedinský guláš, houskový knedlík",
        ),
        (
            "1) Pikantní kuřecí nudličky , jasmínová rýže (A 1)",
            "Pikantní kuřecí nudličky, jasmínová rýže",
        ),
        ("Francouzská cibulačka*(1a,3,7,9)", "Francouzská cibulačka"),
        ("Gulášová ( A 1,3,7 )", "Gulášová"),
        ("Hovězí vývar (A 1,3.7 )", "Hovězí vývar"),
        ("Kuřecí řízek,salát", "Kuřecí řízek, salát"),
    ],
)
def test_clean_dish(text, name):
    assert clean_dish(text) == name


def test_a_dish_knows_its_lines():
    name, price = lines_of("Kulajda\n39 Kč")
    dish = dish_from(name, price_line=price)
    assert (dish.name, dish.price, dish.lines) == ("Kulajda", 39, [0, 1])


@pytest.mark.parametrize(
    ("text", "monday"),
    [
        ("Menu 16.-20.11.2026", date(2026, 11, 16)),
        ("Týdenní menu: od 9.11.- 13.11.2026", date(2026, 11, 9)),
        ("Obědové menu 16-20.11.", date(2026, 11, 16)),
        ("Obědové menu 14.-18.12", date(2026, 12, 14)),
        ("POLEDNÍ MENU V TÝDNU OD 16.11. DO 20.11.2026", date(2026, 11, 16)),
        ("Pondělí, 9. listopadu 2026", date(2026, 11, 9)),
        ("no dates here", None),
    ],
)
def test_find_week_in_every_format(text, monday):
    assert find_week(text, TODAY) == monday


@pytest.mark.parametrize("text", ["Menu 28.12.-1.1.", "Menu od 28.12. do 1.1.2027"])
@pytest.mark.parametrize("today", [date(2026, 12, 30), date(2027, 1, 1)])
def test_a_week_across_new_year_starts_in_the_old_one(text, today):
    assert find_week(text, today) == date(2026, 12, 28)


def test_a_menu_without_a_date_is_refused():
    with pytest.raises(LayoutChanged, match="which week"):
        require_week("Polední menu", TODAY)
