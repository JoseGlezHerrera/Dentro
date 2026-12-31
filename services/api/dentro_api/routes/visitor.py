"""For whoever gets a link."""

from typing import Any

from fastapi import APIRouter

from .. import places
from ..problems import Problem
from . import Config, Files, Key, Keys

router = APIRouter()


@router.get("/scene")
def visit(token: Key, storage: Files, settings: Config, keys: Keys) -> dict[str, Any]:
    """Everything needed to walk in. A wrong, closed or expired link all get the same answer.

    It never asks the database: that one goes to sleep when nobody uses it, and takes over a second to wake up.
    """
    found = places.knock(storage, keys.link(token))
    if not found:
        raise Problem(404, "not_found")
    place, scene = found
    variants = [
        variant | {"url": storage.get_url(places.folder(place) + variant["file"], settings.view_url_seconds)}
        for variant in scene["variants"]
    ]
    return scene | {"variants": variants}
