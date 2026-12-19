"""Obecní dům Kobeřice."""

from ...scraper import WidgetScraper


class ObecniDumKoberice(WidgetScraper, id="obecni-dum-koberice"):
    """Publishes its dishes only in the Menicka.cz widget on its own page."""

    name = "Obecní dům Kobeřice"
    city, area = "Kobeřice", "near Opava"
    url = "https://restauracekoberice.cz/denni-menu/"
    widget = "https://www.menicka.cz/api/iframe/?id=6942&size=16"
