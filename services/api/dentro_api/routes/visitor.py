"""For whoever gets a link."""

from typing import Any

from fastapi import APIRouter
from sqlalchemy import func, or_, select
from sqlalchemy.orm import contains_eager

from ..models import Link, Place, Status
from ..places import folder
from ..problems import Problem
from . import Config, Database, Files, Key, Keys

router = APIRouter()


@router.get("/scene")
def visit(token: Key, session: Database, storage: Files, settings: Config, keys: Keys) -> dict[str, Any]:
    """Everything needed to walk in. A wrong, revoked or expired link all get the same answer."""
    link = session.scalar(
        select(Link).join(Link.place).options(contains_eager(Link.place)).where(
            Link.token == keys.link(token), Place.status == Status.READY,
            or_(Link.expires_at.is_(None), Link.expires_at > func.now()),
        )
    )  # fmt: skip
    if not link or not link.place.scene:
        raise Problem(404, "not_found")
    place, scene = link.place, link.place.scene
    variants = [
        variant | {"url": storage.get_url(folder(place.id) + variant["file"], settings.view_url_seconds)}
        for variant in scene["variants"]
    ]
    return scene | {"title": place.title, "variants": variants}
