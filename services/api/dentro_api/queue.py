"""The queue: rows in PostgreSQL that one worker at a time can hold.

A job is lent for a couple of minutes. The worker renews the loan while it works; if it dies, the loan runs
out and the job goes to whoever asks next. Every loan has its own number, so a worker that comes back from
the dead cannot finish a job that is no longer its own.
"""

from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.orm import Session

from .models import Job, JobState, Place, Status, Use
from .problems import Problem

BELL = "queue/bell"  # an object in the storage that changes whenever there may be work
LIVE = (JobState.WAITING, JobState.RUNNING)


def claim(session: Session, *, lease_seconds: int, attempts: int) -> Job | None:
    """The oldest job nobody holds, now lent to the caller."""
    lapsed = and_(Job.state == JobState.RUNNING, Job.leased_until < func.now())
    # A job that keeps killing its worker must not do it forever.
    hopeless = select(Job).where(lapsed, Job.attempts >= attempts).with_for_update(skip_locked=True)
    for lost in session.scalars(hopeless):
        give_up(session, lost, {"code": "internal"})
    ready = and_(Job.state == JobState.WAITING, Job.not_before <= func.now())
    job = session.scalar(
        select(Job).where(or_(ready, and_(lapsed, Job.attempts < attempts)))
        .order_by(Job.created_at).limit(1).with_for_update(skip_locked=True)
    )  # fmt: skip
    if job:
        job.state, job.attempts = JobState.RUNNING, job.attempts + 1
        job.lease, job.leased_until = uuid4(), func.now() + timedelta(seconds=lease_seconds)
        job.step = job.share = None
    session.commit()
    return job


def seconds_until_next(session: Session) -> int | None:
    """When a job that is waiting for another try, or held by a silent worker, comes free."""
    when = func.min(func.greatest(Job.not_before, Job.leased_until))
    left = session.scalar(select(func.extract("epoch", when - func.now())).where(Job.state.in_(LIVE)))
    return None if left is None else max(1, int(left) + 1)


def held(session: Session, job_id: UUID, lease: UUID, *states: JobState) -> Job:
    """The job, if the caller still holds it. Otherwise it has to drop it."""
    job = session.scalar(select(Job).where(Job.id == job_id, Job.lease == lease).with_for_update())
    if not job or job.state not in (states or (JobState.RUNNING,)):
        raise Problem(410, "gone")
    return job


def renew(job: Job, *, lease_seconds: int, step: str, share: float) -> None:
    job.leased_until = func.now() + timedelta(seconds=lease_seconds)
    job.step, job.share = step, share


def release(job: Job) -> None:
    """Handed back because this computer is needed for something else. It does not count as a try."""
    job.state, job.lease, job.leased_until = JobState.WAITING, None, None
    job.attempts -= 1
    job.not_before = func.now()
    job.step = job.share = None


def retry_or_give_up(session: Session, job: Job, problem: dict[str, Any], *, retry: bool, attempts: int) -> None:
    if not retry or job.attempts >= attempts:
        return give_up(session, job, problem)
    job.state, job.lease, job.leased_until = JobState.WAITING, None, None
    job.not_before = func.now() + timedelta(minutes=4 ** (job.attempts - 1))
    job.step = job.share = None


def give_up(session: Session, job: Job, problem: dict[str, Any]) -> None:
    job.state, job.leased_until = JobState.FAILED, None
    fail(session, job.place, problem)


def fail(session: Session, place: Place, problem: dict[str, Any]) -> None:
    """Whoever got nothing keeps their turn of the day."""
    place.status, place.problem, place.finished_at = Status.FAILED, problem, func.now()
    session.execute(delete(Use).where(Use.place_id == place.id))
