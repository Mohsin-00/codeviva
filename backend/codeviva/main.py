"""The server: the API, the page that uses it, and who is allowed to ask."""

from __future__ import annotations

import mimetypes
from collections.abc import AsyncIterator, Awaitable, Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from .accounts import Accounts, Refused, TooOften
from .api import Services, make_api
from .archive import Archive
from .assist import Assistant
from .errors import Problem
from .prepare import Preparer
from .settings import ONLY_HERE, Settings
from .store import Store
from .writer.model import Model

_HEADERS = {
    # Nothing but the page itself may run or be loaded, whatever a student has put into the code.
    "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
    "font-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
}


def create_app(
    settings: Settings | None = None,
    preparer: Preparer | None = None,
    store: Store | None = None,
    accounts: Accounts | None = None,
    model: Model | None = None,
) -> FastAPI:
    settings = settings or Settings.from_environment()
    store = store or Store(settings.database)
    model = model or Model(settings.model, settings.calls_per_minute)
    archive = Archive(store)
    workers = ThreadPoolExecutor(max_workers=2, thread_name_prefix="viva")
    services = Services(
        settings=settings,
        store=store,
        accounts=accounts or Accounts(store, settings.invitation),
        archive=archive,
        assistant=Assistant(store, archive, model),
        preparer=preparer or Preparer(store, settings, model=model),
        workers=workers,
    )

    @asynccontextmanager
    async def life(_: FastAPI) -> AsyncIterator[None]:
        store.give_up_unfinished()
        yield
        workers.shutdown(wait=False, cancel_futures=True)

    app = FastAPI(title="CodeViva", lifespan=life)

    @app.middleware("http")
    async def guard(request: Request, go_on: Callable[[Request], Awaitable[Response]]) -> Response:
        refusal = _refusal(request, settings)
        response = JSONResponse({"detail": refusal}, 403) if refusal else await go_on(request)
        response.headers.update(_HEADERS)
        return response

    @app.exception_handler(Problem)
    async def explain(_: Request, problem: Problem) -> JSONResponse:
        status = 401 if isinstance(problem, Refused) else 429 if isinstance(problem, TooOften) else 422
        return JSONResponse({"detail": str(problem)}, status)

    app.include_router(make_api(services))

    if settings.web.is_dir():
        # On some Windows computers these are registered as plain text, and then no browser runs them.
        mimetypes.add_type("text/javascript", ".js")
        mimetypes.add_type("text/css", ".css")
        app.mount("/", StaticFiles(directory=settings.web, html=True), name="web")
    else:

        @app.get("/", response_class=PlainTextResponse)
        def not_built() -> str:
            return (
                "The server is running, but its page has not been built yet.\n\n"
                "In the folder `frontend`, run `npm install` and then `npm run build`. "
                "After that, start CodeViva again."
            )

    return app


def _refusal(request: Request, settings: Settings) -> str:
    """Why a request is not answered. Empty if it is."""
    if not settings.accounts and (request.url.hostname or "") not in ONLY_HERE:
        # Another website could give itself the address 127.0.0.1, and read the marks.
        return "Without accounts, CodeViva only answers on this computer. See CODEVIVA_HOST in the README."
    changes_something = request.method not in ("GET", "HEAD", "OPTIONS")
    if changes_something and request.headers.get("sec-fetch-site") == "cross-site":
        return "This request came from another website."
    return ""
