"""Puts the app together: ``uvicorn lunch.main:app``."""

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress
from datetime import datetime
from http import HTTPStatus
from zoneinfo import ZoneInfo

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from . import __version__
from .checker import Checker, new_client
from .config import PACKAGE, Settings
from .errors import NotFound
from .restaurants import load_all
from .store import MenuStore
from .web import router, templates

CONTENT_POLICY = "; ".join(
    (
        "default-src 'self'",
        "img-src 'self' https: data:",  # a menu posted as a picture stays on the restaurant's site
        "frame-src https://www.menicka.cz",  # the one widget
        "style-src-attr 'unsafe-inline'",  # the reading's line-by-line delays
        "frame-ancestors 'none'",
        "base-uri 'none'",
        "form-action 'self'",
    )
)


def create_app(
    settings: Settings | None = None,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
    clock: Callable[[], datetime] | None = None,
) -> FastAPI:
    """The whole app.

    Parameters
    ----------
    settings
        Read from the environment by default.
    transport
        What carries the requests to the restaurants. Tests pass one that answers from saved pages.
    clock
        What tells the time. Tests pass one that has stopped.
    """
    settings = settings or Settings()
    clock = clock or (lambda: datetime.now(ZoneInfo(settings.timezone)))
    load_all()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with new_client(transport) as client:
            store = MenuStore(settings.data_dir / "menus.json")
            app.state.checker = Checker(store, client, clock)
            rounds = None
            if settings.scheduler:
                rounds = asyncio.create_task(app.state.checker.run_forever())
            yield
            if rounds:
                rounds.cancel()
                with suppress(asyncio.CancelledError):
                    await rounds

    app = FastAPI(
        title="Lunch Scraper",
        version=__version__,
        description="Daily lunch menus, read from each restaurant's own website.",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.mount("/static", StaticFiles(directory=PACKAGE / "static"), name="static")
    app.include_router(router)
    app.middleware("http")(add_security_headers)
    app.add_exception_handler(NotFound, refuse)
    app.add_exception_handler(HTTPException, refuse)
    app.add_exception_handler(RequestValidationError, refuse)
    return app


async def add_security_headers(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Tell the browser to load nothing the pages don't need."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if request.url.path != "/docs":  # FastAPI's own page loads its viewer from a CDN
        response.headers["Content-Security-Policy"] = CONTENT_POLICY
    return response


async def refuse(request: Request, error: Exception) -> Response:
    """The one answer to a request the app can't serve: a page for people, JSON for programs."""
    if isinstance(error, RequestValidationError):
        status, message = 422, "Part of this address doesn't make sense, such as its date."
    elif isinstance(error, HTTPException):
        status = error.status_code
        message = NotFound.message if status == 404 else HTTPStatus(status).phrase
    else:
        status, message = 404, str(error)
    if "text/html" in request.headers.get("accept", ""):
        context = {"message": message}
        return templates.TemplateResponse(request, "refused.html", context, status_code=status)
    return JSONResponse({"detail": message}, status_code=status)


logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
app = create_app()
