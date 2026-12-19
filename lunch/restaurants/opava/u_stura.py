"""Restaurace U Šťura."""

from ...scraper import PictureScraper


class UStura(PictureScraper, id="u-stura"):
    """Posts a new picture on its menu page each time."""

    name = "Restaurace U Šťura"
    city, area = "Kravaře", "near Opava"
    url = "https://www.restauraceustura.cz/poledniacute-menu"
