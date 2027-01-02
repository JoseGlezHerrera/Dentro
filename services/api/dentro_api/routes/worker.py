"""For the computer that does the work. It always calls; nobody ever calls it."""

from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import Field, StringConstraints, model_validator
from sqlalchemy import func

from .. import places, queue
from ..door import folder
from ..models import JobState, Status
from ..problems import Problem
from ..security import same
from . import Config, Database, Files, Key
from .owner import Strict

MOST_FILE_BYTES = 40_000_000
OUTPUT_URL_SECONDS = 900
LOOK_AGAIN_SECONDS = 3600

Step = Literal["frames", "cameras", "train", "publish"]
FileName = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]{1,20}\.(sog|spz)$")]
FileBytes = Annotated[int, Field(gt=0, le=MOST_FILE_BYTES)]
Number = Annotated[float, Field(allow_inf_nan=False, ge=-100_000, le=100_000)]
Colour = Annotated[str, StringConstraints(pattern=r"^#[0-9a-f]{6}$")]


def only_the_worker(key: Key, settings: Config) -> None:
    if not same(key, settings.worker_token.get_secret_value()):
        raise Problem(401, "no_key")


router = APIRouter(prefix="/worker", dependencies=[Depends(only_the_worker)])


class Claim(Strict):
    bell: str | None = Field(default=None, max_length=64)  # the last one seen
    keeping: list[UUID] = Field(default=[], max_length=100)  # places with files left on that computer


class Held(Strict):
    lease: UUID


class Beat(Held):
    step: Step
    share: float = Field(ge=0, le=1)


class OutputFile(Strict):
    file: FileName
    bytes: FileBytes


class Outputs(Held):
    files: list[OutputFile] = Field(min_length=1, max_length=6)


class Trouble(Strict):
    code: Annotated[str, StringConstraints(pattern=r"^[a-z_]{1,30}$")]
    placed: int | None = Field(default=None, ge=0, le=100_000)
    total: int | None = Field(default=None, ge=0, le=100_000)
    gaps: list[tuple[Number, Number]] | None = Field(default=None, max_length=10)
    seconds: int | None = Field(default=None, ge=0, le=10_000_000)
    width: int | None = Field(default=None, ge=0, le=1_000_000)
    height: int | None = Field(default=None, ge=0, le=1_000_000)


class Failure(Held):
    problem: Trouble
    retry: bool


class Frame(Strict):
    p: tuple[Number, Number, Number]
    q: tuple[Number, Number, Number, Number]
    lost: bool = False  # the pictures right before this one found no place


class Variant(OutputFile):
    format: Literal["sog", "spz"]
    splats: int = Field(gt=0, le=20_000_000)


class Scene(Strict):
    """Checked although it comes from us: it was made from a stranger's video."""

    fovY: float = Field(gt=1, lt=179)
    aspect: float = Field(gt=0.1, lt=10)
    backdrop: tuple[Colour, Colour]
    roamRadius: float = Field(gt=0, le=10)
    frames: list[Frame] = Field(min_length=2, max_length=1000)
    variants: list[Variant] = Field(min_length=1, max_length=6)


class Done(Held):
    scene: Scene
    warning: Trouble | None = None

    @model_validator(mode="after")
    def names_are_unique(self) -> "Done":
        names = [variant.file for variant in self.scene.variants]
        if len(set(names)) != len(names):
            raise ValueError("two variants with the same file")
        return self


@router.post("/claim")
def claim(body: Claim, session: Database, storage: Files, settings: Config) -> dict[str, Any]:
    """Work, if there is any.

    Asking is almost free: while the bell has not changed the database is left alone, and a
    database that bills by the hour can go to sleep.
    """
    bell = (storage.read(queue.BELL) or b"").decode()
    if body.bell is not None and body.bell == bell:
        return {"bell": bell, "job": None, "gone": [], "again_in": None}
    gone = set(body.keeping) - places.is_alive(session, body.keeping) if body.keeping else set()
    job = queue.claim(session, lease_seconds=settings.lease_seconds, attempts=settings.attempts)
    if not job:
        places.sweep(session, storage)
        soon = queue.seconds_until_next(session) or LOOK_AGAIN_SECONDS
        return {"bell": bell, "job": None, "gone": gone, "again_in": min(soon, LOOK_AGAIN_SECONDS)}
    video = {"url": storage.get_url(places.video_of(job.place), 3600), "bytes": job.place.video_bytes}
    loan = {"id": job.id, "lease": job.lease, "lease_seconds": settings.lease_seconds}
    return {
        "bell": bell,
        "gone": gone,
        "again_in": 1,
        "job": loan | {"place": job.place_id, "attempt": job.attempts, "video": video},
    }


@router.post("/jobs/{job_id}/beat", status_code=204)
def beat(job_id: UUID, body: Beat, session: Database, settings: Config) -> None:
    job = queue.held(session, job_id, body.lease)
    queue.renew(job, lease_seconds=settings.lease_seconds, step=body.step, share=body.share)
    session.commit()


@router.post("/jobs/{job_id}/release", status_code=204)
def release(job_id: UUID, body: Held, session: Database) -> None:
    queue.release(queue.held(session, job_id, body.lease))
    session.commit()


@router.post("/jobs/{job_id}/failed", status_code=204)
def failed(job_id: UUID, body: Failure, session: Database, storage: Files, settings: Config) -> None:
    job = queue.held(session, job_id, body.lease)
    problem = body.problem.model_dump(exclude_none=True)
    queue.retry_or_give_up(session, job, problem, retry=body.retry, attempts=settings.attempts)
    session.commit()
    if job.state is JobState.FAILED:
        places.drop_video(session, storage, job.place)


@router.post("/jobs/{job_id}/outputs")
def outputs(job_id: UUID, body: Outputs, session: Database, storage: Files) -> dict[str, str]:
    """Where to send every file of the scene."""
    place = queue.held(session, job_id, body.lease).place_id
    return {f.file: storage.put_url(folder(place) + f.file, f.bytes, OUTPUT_URL_SECONDS) for f in body.files}


@router.post("/jobs/{job_id}/done", status_code=204)
def done(job_id: UUID, body: Done, session: Database, storage: Files) -> None:
    """Safe to repeat: the answer to the first one may have been lost."""
    job = queue.held(session, job_id, body.lease, JobState.RUNNING, JobState.DONE)
    if job.state is JobState.DONE:
        return
    place = job.place
    for variant in body.scene.variants:
        if storage.size(folder(place.id) + variant.file) != variant.bytes:
            raise Problem(409, "missing_file", file=variant.file)
    job.state, job.leased_until = JobState.DONE, None
    place.scene = body.scene.model_dump(mode="json", exclude_defaults=True)
    place.scene_bytes = sum(variant.bytes for variant in body.scene.variants)
    place.problem = body.warning.model_dump(exclude_none=True) if body.warning else None
    place.status, place.finished_at = Status.READY, func.now()
    session.commit()
    places.drop_video(session, storage, place)
