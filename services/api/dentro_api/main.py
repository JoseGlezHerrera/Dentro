"""The API, and the built pages when there is no CDN in front. Visits do not get here: see door.py."""

from pathlib import Path
from typing import Any

from fastapi import APIRouter, FastAPI
from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException
from starlette.middleware.gzip import GZipMiddleware
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from . import problems
from .headers import FOR_EVER, page_headers
from .routes import owner, worker
from .settings import get_settings

MOST_BODY_BYTES = 1_000_000


class Envelope:
    """Limits what comes in, and says on every answer that it is private."""

    def __init__(self, app: ASGIApp, headers: dict[str, str]) -> None:
        self.app, self.headers = app, headers

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def dressed(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in self.headers.items():
                    headers.setdefault(name, value)
                if scope["path"].startswith("/api/"):
                    headers["Cache-Control"] = "no-store"
            await send(message)

        said = dict(scope["headers"]).get(b"content-length", b"0")
        too_heavy = not said.isdigit() or int(said) > MOST_BODY_BYTES
        # Some hosts pass bodies on in pieces, without saying how long they are.
        body, more = bytearray(), True
        while more and not too_heavy:
            piece = await receive()
            if piece["type"] == "http.disconnect":
                return
            body += piece.get("body", b"")
            more, too_heavy = piece.get("more_body", False), len(body) > MOST_BODY_BYTES
        if too_heavy:
            return await problems.answer(413, "too_heavy")(scope, receive, dressed)

        whole: list[Message] = [{"type": "http.request", "body": bytes(body), "more_body": False}]

        async def again() -> Message:
            return whole.pop() if whole else await receive()

        await self.app(scope, again, dressed)


class Pages(StaticFiles):
    """Addresses of the app that are not files, such as /nuevo, open the app."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            response = await super().get_response(path, scope)
        except HTTPException as error:
            if error.status_code != 404 or Path(path).suffix:
                raise
            response = await super().get_response("index.html", scope)
        # Built files carry a digest in their name, so they never change. The rest is asked for every time.
        built = "assets" in Path(path).parts
        response.headers["Cache-Control"] = FOR_EVER if built else "no-cache"
        return response


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Dentro", openapi_url=None)
    problems.install(app)
    app.add_middleware(Envelope, headers=page_headers(settings.s3_endpoint))
    api: Any = APIRouter(prefix="/api")
    for part in (owner, worker):
        api.include_router(part.router)
    app.include_router(api)
    if settings.static:
        # Only the pages: they are the same for everybody, so their compressed size gives nothing away.
        app.mount("/", GZipMiddleware(Pages(directory=settings.static, html=True), compresslevel=6))
    return app
