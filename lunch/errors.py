"""Everything that can go wrong on purpose. Messages are written for the person on the page."""


class LunchError(Exception):
    """The root of the app's own errors."""

    message = "Something went wrong."

    def __init__(self, message: str | None = None) -> None:
        self.message = message or self.message
        super().__init__(self.message)


class NotFound(LunchError):
    """The address names something the app doesn't have."""

    message = "There's nothing at this address."


class RestaurantError(LunchError):
    """One restaurant couldn't be read. The others carry on, and its last good menu stays up."""


class SiteUnavailable(RestaurantError):
    """The restaurant's website didn't answer, or refused."""

    message = "The restaurant's website didn't answer."


class LayoutChanged(RestaurantError):
    """The page arrived, but there was no menu where the parser looks for one."""

    message = "No menu found on its page. It may have moved, or the kitchen is closed."
