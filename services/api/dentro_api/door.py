"""The way in for visitors. It only uses the standard library, and that is on purpose.

On a free plan almost every visit is the first after a quiet while, and finds everything asleep. Loading the rest of the
API takes over a second there, so it waits until somebody needs it.
"""

import asyncio
import hashlib
import hmac
import json
import logging
import os
import ssl
import time
import urllib.error
import urllib.request
from collections.abc import Awaitable, Callable, MutableMapping
from datetime import UTC, datetime
from functools import cached_property, lru_cache
from importlib import import_module
from importlib.util import find_spec
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit
from uuid import UUID

from .headers import page_headers
from .security import Keyring

log = logging.getLogger("dentro")

VIEW_SECONDS = 600  # how long a visit already open survives its link
MOST_BYTES = 1 << 20

Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
App = Callable[[Message, Receive, Send], Awaitable[None]]


def folder(place: UUID | str) -> str:
    return f"places/{place}/"


def door_of(token: bytes) -> str:
    """Named after the digest, so whoever reads the names of the files cannot open any."""
    return f"doors/{token.hex()}"


def now() -> datetime:
    return datetime.now(UTC)


@lru_cache
def certificates() -> ssl.SSLContext:
    """The ones boto3 brings, so visits trust the same as the rest of the API on any host. This does not load it."""
    library = find_spec("botocore")
    assert library and library.origin
    return ssl.create_default_context(cafile=Path(library.origin).with_name("cacert.pem"))


class Shelf:
    """Reads the storage. The library that does everything else with it takes too long to load."""

    def __init__(self, endpoint: str, bucket: str, region: str, key: str, secret: str) -> None:
        self.endpoint, self.bucket, self.region = endpoint.rstrip("/"), bucket, region
        self._key, self._secret = key, secret

    def address(self, name: str, seconds: int, at: datetime | None = None) -> str:
        """An address that opens one file for a while: AWS Signature Version 4, in the query."""
        stamp = (at or datetime.now(UTC)).strftime("%Y%m%dT%H%M%SZ")
        scope = f"{stamp[:8]}/{self.region}/s3/aws4_request"
        path = quote(f"/{self.bucket}/{name}", safe="/~")
        query = "&".join(
            f"{field}={quote(value, safe='~')}"
            for field, value in (
                ("X-Amz-Algorithm", "AWS4-HMAC-SHA256"),
                ("X-Amz-Credential", f"{self._key}/{scope}"),
                ("X-Amz-Date", stamp),
                ("X-Amz-Expires", str(seconds)),
                ("X-Amz-SignedHeaders", "host"),
            )
        )
        host = urlsplit(self.endpoint).netloc
        request = "\n".join(("GET", path, query, f"host:{host}", "", "host", "UNSIGNED-PAYLOAD"))
        signed = "\n".join(("AWS4-HMAC-SHA256", stamp, scope, hashlib.sha256(request.encode()).hexdigest()))
        key = f"AWS4{self._secret}".encode()
        for part in (*scope.split("/"), signed):
            key = hmac.digest(key, part.encode(), hashlib.sha256)
        return f"{self.endpoint}{path}?{query}&X-Amz-Signature={key.hex()}"

    def read(self, name: str) -> bytes | None:
        for wait in (0.1, 0.4, None):
            try:
                address = self.address(name, 60)
                with urllib.request.urlopen(address, timeout=5, context=certificates()) as answer:  # noqa: S310  # ours
                    return bytes(answer.read(MOST_BYTES))
            except urllib.error.HTTPError as error:
                error.close()
                if error.code == 404:
                    return None
                if error.code < 500 or wait is None:
                    raise
            except OSError:
                if wait is None:
                    raise
            time.sleep(wait)
        return None


class Door:
    """Lets visitors in, and hands everything else to the rest of the API, loaded the first time it is needed."""

    def __init__(self, rest: str = "dentro_api.main:create_app") -> None:
        self._where = rest

    @cached_property
    def rest(self) -> App:
        module, _, function = self._where.partition(":")
        app: App = getattr(import_module(module), function)()
        return app

    @cached_property
    def shelf(self) -> Shelf:
        endpoint, bucket, key, secret = (os.environ[f"DENTRO_S3_{n}"] for n in ("ENDPOINT", "BUCKET", "KEY", "SECRET"))
        return Shelf(endpoint, bucket, os.environ.get("DENTRO_S3_REGION", "auto"), key, secret)

    @cached_property
    def keys(self) -> Keyring:
        return Keyring(os.environ["DENTRO_SECRET"])

    def visit(self, authorization: str) -> tuple[int, dict[str, Any]]:
        """Everything needed to walk in. A wrong, closed or expired link all get the same answer."""
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not 0 < len(token) <= 200:
            return 401, {"error": "no_key"}
        try:
            found = self.shelf.read(door_of(self.keys.link(token)))
        except OSError:
            log.exception("the storage does not answer")
            return 503, {"error": "try_again"}
        door = json.loads(found) if found else None
        if not door or (door["until"] and datetime.fromisoformat(door["until"]) <= now()):
            return 404, {"error": "not_found"}
        scene = door["scene"]
        variants = [
            variant | {"url": self.shelf.address(folder(door["place"]) + variant["file"], VIEW_SECONDS)}
            for variant in scene["variants"]
        ]
        return 200, scene | {"variants": variants}

    async def __call__(self, scope: Message, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            while (await receive())["type"] == "lifespan.startup":
                await send({"type": "lifespan.startup.complete"})
            return await send({"type": "lifespan.shutdown.complete"})
        if (scope["type"], scope.get("method"), scope["path"]) != ("http", "GET", "/api/scene"):
            return await self.rest(scope, receive, send)

        given = dict(scope["headers"]).get(b"authorization", b"").decode("latin-1")
        status, answer = await asyncio.to_thread(self.visit, given)
        body = json.dumps(answer, separators=(",", ":")).encode()
        headers = page_headers(self.shelf.endpoint) | {
            "Cache-Control": "no-store",
            "Content-Type": "application/json",
            "Content-Length": str(len(body)),
        }
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": [(name.lower().encode(), value.encode()) for name, value in headers.items()],
            }
        )
        await send({"type": "http.response.body", "body": body})
