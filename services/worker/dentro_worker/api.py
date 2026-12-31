"""Talks to the API. Every call goes out from here; nothing ever comes in to this computer."""

from __future__ import annotations

import http.client
import json
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

CHUNK = 1 << 20
TIMEOUT = 30


class Unreachable(Exception):
    """No answer, or one that makes no sense. Worth trying again."""


class Refused(Exception):
    """The API understood and said no. Trying again changes nothing."""

    def __init__(self, status: int, code: str, *fields: str) -> None:
        super().__init__(" ".join([str(status), code, *fields]))
        self.status, self.code = status, code


class NoRedirects(urllib.request.HTTPRedirectHandler):
    """The key goes with every request, so it must not follow anybody elsewhere."""

    def redirect_request(self, *_: object) -> None:
        return None


OPENER = urllib.request.build_opener(NoRedirects)


def is_here(url: str) -> bool:
    return urlsplit(url).hostname in {"localhost", "127.0.0.1"}


def check_address(url: str) -> None:
    parts = urlsplit(url)
    if parts.scheme != "https" and not (parts.scheme == "http" and is_here(url)):
        raise ValueError(f"{parts.scheme}://{parts.hostname} is not safe: only https, or this same computer")


def patiently(attempt, tries: int = 4):
    """Short cuts are normal on a home connection."""
    for wait in (*[2**i for i in range(tries - 1)], None):
        try:
            return attempt()
        except Unreachable:
            if wait is None:
                raise
            time.sleep(wait)


class Api:
    def __init__(self, address: str, token: str) -> None:
        check_address(address)
        self.address, self.token, self.here = address.rstrip("/"), token, is_here(address)

    def ask(self, path: str, **body: object) -> dict:
        request = urllib.request.Request(  # noqa: S310  # the address was checked above
            f"{self.address}/api/worker{path}", json.dumps(body).encode(), method="POST",
            headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"},
        )  # fmt: skip
        try:
            with OPENER.open(request, timeout=TIMEOUT) as answer:
                content = answer.read()
            return json.loads(content) if content else {}
        except urllib.error.HTTPError as error:
            with error:
                try:
                    said = json.loads(error.read(10_000))
                    code, fields = str(said["error"]), [str(field) for field in said.get("fields", [])][:5]
                except (ValueError, KeyError, TypeError, OSError):
                    code, fields = "unknown", []
            if error.code >= 500 or error.code == 429:
                raise Unreachable(f"{error.code} {code}") from error
            raise Refused(error.code, code, *fields) from error
        except (OSError, http.client.HTTPException, ValueError) as error:
            raise Unreachable(str(error)) from error

    @staticmethod
    def download(url: str, target: Path, size: int) -> None:
        """Exactly `size` bytes, picking up after a cut where it was."""
        check_address(url)
        target.unlink(missing_ok=True)

        def attempt() -> None:
            have = target.stat().st_size if target.exists() else 0
            request = urllib.request.Request(url, headers={"Range": f"bytes={have}-"})  # noqa: S310
            try:
                with OPENER.open(request, timeout=TIMEOUT) as answer, target.open("ab") as file:
                    if have and answer.status != 206:
                        file.truncate(0)
                    while chunk := answer.read(CHUNK):
                        if file.tell() + len(chunk) > size:
                            raise Refused(413, "larger_than_said")
                        file.write(chunk)
            except urllib.error.HTTPError as error:
                error.close()
                if error.code < 500:
                    raise Refused(error.code, "no_video") from error
                raise Unreachable(str(error)) from error
            except (OSError, http.client.HTTPException) as error:
                raise Unreachable(str(error)) from error
            if target.stat().st_size != size:
                raise Unreachable("the download was cut")

        patiently(attempt)

    @staticmethod
    def send(url: str, source: Path) -> None:
        check_address(url)

        def attempt() -> None:
            with source.open("rb") as file:
                headers = {"Content-Length": str(source.stat().st_size), "Content-Type": "application/octet-stream"}
                request = urllib.request.Request(url, file, method="PUT", headers=headers)  # noqa: S310
                try:
                    with OPENER.open(request, timeout=120):
                        pass
                except (OSError, http.client.HTTPException) as error:
                    raise Unreachable(str(error)) from error

        patiently(attempt)
