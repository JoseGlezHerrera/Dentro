"""A place from its first byte to its last: quota, upload, state and deletion."""

import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import ColumnElement, delete, func, or_, select
from sqlalchemy.orm import Session

from .models import Invite, Job, JobState, Link, Place, Status, Use
from .problems import Problem
from .queue import BELL, LIVE, fail
from .security import Keyring
from .settings import MIB, Settings
from .storage import Storage, is_gone

log = logging.getLogger("dentro")

DAY = timedelta(days=1)
PREVIEW = timedelta(hours=1)
QUOTA_LOCK = 0x44656E74  # any number, as long as nobody else uses it
VIDEO_ATOMS = {b"ftyp", b"moov", b"mdat", b"wide", b"free", b"skip"}  # how MP4 and MOV files begin
QUIET_SECONDS = 60  # a worker that is awake takes a job well before this


def folder(place: UUID) -> str:
    return f"places/{place}/"


def video_of(place: Place) -> str:
    return folder(place.id) + "video"


def door_of(token: bytes) -> str:
    """Named after the digest, so whoever reads the names of the files cannot open any."""
    return f"doors/{token.hex()}"


def now() -> datetime:
    return datetime.now(UTC)


def ring(storage: Storage) -> None:
    """Tell the worker to look at the queue. If it fails, it looks on its own every hour."""
    try:
        storage.write(BELL, uuid4().hex.encode())
    except (BotoCoreError, ClientError):
        log.exception("could not ring the bell")


# Creating and uploading


def find_invite(session: Session, keys: Keyring, code: str) -> Invite:
    invite = session.scalar(
        select(Invite).where(
            Invite.code == keys.code(code), Invite.revoked_at.is_(None),
            or_(Invite.expires_at.is_(None), Invite.expires_at > func.now()),
        )
    )  # fmt: skip
    if not invite:
        raise Problem(403, "bad_code")
    return invite


def check_room(session: Session, settings: Settings, invite: Invite, size: int) -> None:
    """One request at a time from here to the end of the transaction, or two could take the last turn."""
    session.execute(select(func.pg_advisory_xact_lock(QUOTA_LOCK)))
    today = select(Use.created_at).where(Use.created_at > func.now() - DAY).order_by(Use.created_at)
    for code, used, limit in (
        ("full_for_invite", today.where(Use.invite_id == invite.id), invite.places_per_day),
        ("full_today", today, settings.places_per_day),
    ):
        turns = session.scalars(used).all()
        if len(turns) >= limit:
            raise Problem(429, code, again_at=turns[-limit] + DAY if limit else None)
    stored = session.scalar(select(func.coalesce(func.sum(Place.video_bytes + Place.scene_bytes), 0))) or 0
    if stored + size > settings.storage_bytes:
        raise Problem(503, "no_room")


def create(
    session: Session,
    storage: Storage,
    settings: Settings,
    keys: Keyring,
    *,
    code: str,
    title: str,
    size: int,
    owner_key: str,
) -> Place:
    invite = find_invite(session, keys, code)
    if size > settings.video_bytes:
        raise Problem(413, "too_heavy", most=settings.video_bytes)
    check_room(session, settings, invite, size)
    place = Place(id=uuid4(), owner=keys.owner(owner_key), title=title, video_bytes=size)
    place.upload = storage.start_upload(video_of(place))
    session.add(place)
    session.flush()
    session.add(Use(invite_id=invite.id, place_id=place.id))
    session.commit()
    return place


def part_sizes(total: int, part: int) -> dict[int, int]:
    return {i + 1: min(part, total - i * part) for i in range((total + part - 1) // part)}


def upload_plan(storage: Storage, settings: Settings, place: Place) -> dict[str, Any]:
    """Where to send every part that has not arrived yet. Asking again is how an upload resumes."""
    if place.status is not Status.UPLOADING or not place.upload:
        raise Problem(409, "not_uploading")
    key, sizes = video_of(place), part_sizes(place.video_bytes, settings.part_bytes)
    try:
        arrived = storage.parts(key, place.upload)
    except ClientError as error:
        if is_gone(error):
            raise Problem(410, "upload_lost") from error
        raise
    missing = {n: size for n, size in sizes.items() if arrived.get(n, ("", 0))[1] != size}
    return {
        "bytes": place.video_bytes,
        "part_bytes": settings.part_bytes,
        "missing": [
            {
                "number": n,
                "bytes": size,
                "url": storage.part_url(key, place.upload, n, size, settings.upload_url_seconds),
            }
            for n, size in missing.items()
        ],
    }


def finish_upload(session: Session, storage: Storage, settings: Settings, place: Place) -> None:
    """Close the upload and join the queue. Safe to repeat if the answer got lost on the way."""
    session.refresh(place, with_for_update=True)
    if place.status is Status.QUEUED:
        return
    if place.status is not Status.UPLOADING or not place.upload:
        raise Problem(409, "not_uploading")
    key = video_of(place)
    if storage.size(key) != place.video_bytes:
        missing = upload_plan(storage, settings, place)["missing"]
        if missing:
            raise Problem(409, "incomplete", missing=len(missing))
        storage.finish_upload(key, place.upload, storage.parts(key, place.upload))
    place.upload = None
    if storage.start_of(key, 8)[4:8] in VIDEO_ATOMS:
        place.status = Status.QUEUED
        session.add(Job(place_id=place.id))
        session.commit()
        ring(storage)
    else:
        fail(session, place, {"code": "not_a_video"})
        session.commit()
        drop_video(session, storage, place)


def drop_video(session: Session, storage: Storage, place: Place) -> None:
    """The original goes as soon as it is not needed. If it fails now, the next sweep insists."""
    try:
        storage.delete(video_of(place))
    except (BotoCoreError, ClientError):
        log.exception("could not delete the video of %s", place.id)
        return
    place.video_bytes = 0
    session.commit()


# Looking and sharing


def describe(session: Session, keys: Keyring, place: Place) -> dict[str, Any]:
    state: dict[str, Any] = {
        "title": place.title,
        "status": place.status,
        "created_at": place.created_at,
        "problem": place.problem,
        "links": [show_link(keys, link) for link in place.links if not link.preview],
    }
    if place.status is Status.QUEUED and place.job:
        job, clock = place.job, session.scalar(select(func.now()))
        working = select(Job.id).where(Job.state == JobState.RUNNING, Job.leased_until > func.now()).limit(1)
        busy = session.scalar(working) is not None
        if job.state is JobState.RUNNING and job.leased_until and clock and job.leased_until > clock:
            state |= {"status": "working", "step": job.step, "share": job.share}
        elif clock:
            ahead = select(func.count()).where(Job.state.in_(LIVE), Job.created_at < job.created_at)
            waited = clock - max(job.created_at, job.not_before)
            state |= {"ahead": session.scalar(ahead), "asleep": not busy and waited > timedelta(seconds=QUIET_SECONDS)}
    return state


def show_link(keys: Keyring, link: Link) -> dict[str, Any]:
    return {
        "id": link.id,
        "token": keys.link_token(link.id),
        "created_at": link.created_at,
        "expires_at": link.expires_at,
    }


def open_link(
    session: Session,
    storage: Storage,
    keys: Keyring,
    place: Place,
    lasting: timedelta | None,
    *,
    preview: bool = False,
) -> Link:
    session.refresh(place, with_for_update=True)  # or it could be deleted meanwhile, and leave a door behind
    if place.status is not Status.READY or not place.scene:
        raise Problem(409, "not_ready")
    if preview:
        close_links(session, storage, Link.place_id == place.id, Link.preview.is_(True))
    name = uuid4()
    link = Link(id=name, place_id=place.id, token=keys.link(keys.link_token(name)), preview=preview)
    link.expires_at = func.now() + lasting if lasting else None
    session.add(link)
    session.flush()
    session.refresh(link)
    hang_door(storage, place, link)
    session.commit()
    return link


def hang_door(storage: Storage, place: Place, link: Link) -> None:
    """All a visitor needs, left in the storage: they get in without waiting for the database to wake up."""
    door = {
        "place": str(place.id),
        "until": link.expires_at.isoformat() if link.expires_at else None,
        "scene": (place.scene or {}) | {"title": place.title},
    }
    storage.write(door_of(link.token), json.dumps(door).encode())


def knock(storage: Storage, token: bytes) -> tuple[UUID, dict[str, Any]] | None:
    """The place a link leads to and its scene. Nothing if it is wrong, closed or over."""
    found = storage.read(door_of(token), most=MIB)
    door = json.loads(found) if found else None
    if not door or (door["until"] and datetime.fromisoformat(door["until"]) <= now()):
        return None
    return UUID(door["place"]), door["scene"]


def close_links(session: Session, storage: Storage, *which: ColumnElement[bool]) -> None:
    """Doors go before rows: if one cannot go, its link is still on the list and can be closed again."""
    # Always in the same order, so two of these at once never wait for each other.
    for link in session.scalars(select(Link).where(*which).order_by(Link.id).with_for_update()).all():
        storage.delete(door_of(link.token))
        session.delete(link)
    session.flush()


# Deleting


def remove(session: Session, storage: Storage, place: Place) -> None:
    """First nobody can get in, then the files go, and the row that knows about them goes last."""
    session.refresh(place, with_for_update=True)
    close_links(session, storage, Link.place_id == place.id)
    place.status, place.title, place.scene, place.problem = Status.DELETING, "", None, None
    busy = session.execute(delete(Job).where(Job.place_id == place.id, Job.state.in_(LIVE)).returning(Job.id)).all()
    session.commit()
    if busy:
        ring(storage)  # the worker may still keep pictures of it
    if place.upload:
        storage.cancel_upload(video_of(place), place.upload)
    for key, _ in storage.listing(folder(place.id)):
        storage.delete(key)
    session.execute(delete(Place).where(Place.id == place.id))
    session.commit()


def sweep(session: Session, storage: Storage) -> None:
    """Finish what was left half done: every promise to delete is kept, even if the first try failed."""
    abandoned = (Place.status == Status.UPLOADING) & (Place.created_at < func.now() - DAY)
    for place in session.scalars(select(Place).where(or_(abandoned, Place.status == Status.DELETING))).all():
        attempt(remove, session, storage, place)
    over = Place.status.in_((Status.READY, Status.FAILED))
    for place in session.scalars(select(Place).where(over, Place.video_bytes > 0)).all():
        attempt(drop_video, session, storage, place)
    attempt(close_links, session, storage, Link.expires_at < func.now() - DAY)
    session.execute(delete(Use).where(Use.created_at < func.now() - 2 * DAY))
    session.commit()
    attempt(sweep_strays, session, storage)


def sweep_strays(session: Session, storage: Storage) -> None:
    """Files of places and links that no longer exist, such as a scene that arrived while its place was deleted."""
    clock = session.scalar(select(func.now()))
    if clock is None:
        return
    recent = clock - timedelta(hours=2)
    known = {folder(place) for place in session.scalars(select(Place.id))}
    doors = {door_of(token) for token in session.scalars(select(Link.token))}

    def is_stray(key: str, since: datetime) -> bool:
        return since < recent and key[: key.rfind("/") + 1] not in known

    for key, modified in storage.listing("places/"):
        if is_stray(key, modified):
            storage.delete(key)
    for key, modified in storage.listing("doors/"):
        if modified < recent and key not in doors:
            storage.delete(key)
    for key, upload, started in storage.uploads("places/"):
        if is_stray(key, started):
            storage.cancel_upload(key, upload)


def attempt(task: Any, session: Session, *rest: Any) -> None:
    try:
        task(session, *rest)
    except (BotoCoreError, ClientError):
        session.rollback()
        log.exception("%s has to wait for the next sweep", task.__name__)


def is_alive(session: Session, places: list[UUID]) -> set[UUID]:
    """Of these places, the ones the worker still has a reason to keep files of."""
    return set(session.scalars(select(Job.place_id).where(Job.place_id.in_(places), Job.state.in_(LIVE))))
