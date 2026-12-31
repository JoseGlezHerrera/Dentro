"""For whoever recorded a place. The key they get when they start is all they need."""

from datetime import timedelta
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import delete, select

from .. import places
from ..models import Link, Place, Status
from ..problems import Problem
from ..security import new_owner_key
from . import Config, Database, Files, Key, Keys

router = APIRouter()


def printable(text: str) -> str:
    if not text.isprintable():
        raise ValueError("only visible characters")
    return text


Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80), AfterValidator(printable)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NewPlace(Strict):
    code: str = Field(max_length=40)
    title: Title
    bytes: int = Field(gt=0)
    agreed: Literal[True]  # they read where the video goes and who processes it


class NewLink(Strict):
    days: Literal[1, 7, 30] | None
    agreed: Literal[True]  # they read what whoever opens it will see


def get_place(key: Key, session: Database, keys: Keys) -> Place:
    place = session.scalar(select(Place).where(Place.owner == keys.owner(key), Place.status != Status.DELETING))
    if not place:
        raise Problem(404, "not_found")
    return place


Mine = Annotated[Place, Depends(get_place)]


@router.post("/places", status_code=201)
def create(new: NewPlace, session: Database, storage: Files, settings: Config, keys: Keys) -> dict[str, Any]:
    key = new_owner_key()
    place = places.create(
        session, storage, settings, keys, code=new.code, title=new.title, size=new.bytes, owner_key=key
    )
    return {"key": key, "upload": places.upload_plan(storage, settings, place)}


@router.get("/place")
def look(place: Mine, session: Database, keys: Keys) -> dict[str, Any]:
    return places.describe(session, keys, place)


@router.post("/place/upload")
def resume(place: Mine, storage: Files, settings: Config) -> dict[str, Any]:
    return places.upload_plan(storage, settings, place)


@router.post("/place/upload/done")
def uploaded(place: Mine, session: Database, storage: Files, settings: Config, keys: Keys) -> dict[str, Any]:
    places.finish_upload(session, storage, settings, place)
    return places.describe(session, keys, place)


@router.delete("/place", status_code=204)
def remove(place: Mine, session: Database, storage: Files) -> None:
    places.remove(session, storage, place)


@router.post("/place/preview", status_code=201)
def preview(place: Mine, session: Database, keys: Keys) -> dict[str, Any]:
    """A link for the owner's own eyes. Opening the scene with the key would leave it in the address bar."""
    session.execute(delete(Link).where(Link.place_id == place.id, Link.preview))
    return places.show_link(keys, places.open_link(session, keys, place, places.PREVIEW, preview=True))


@router.post("/place/links", status_code=201)
def share(new: NewLink, place: Mine, session: Database, keys: Keys) -> dict[str, Any]:
    lasting = timedelta(days=new.days) if new.days else None
    return places.show_link(keys, places.open_link(session, keys, place, lasting))


@router.delete("/place/links/{link}", status_code=204)
def revoke(link: UUID, place: Mine, session: Database) -> None:
    session.execute(delete(Link).where(Link.id == link, Link.place_id == place.id))
    session.commit()
