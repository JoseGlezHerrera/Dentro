"""What the database remembers. Nothing here identifies a person."""

from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, DateTime, Enum, ForeignKey, Index, LargeBinary, MetaData, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Status(StrEnum):
    UPLOADING = "uploading"
    QUEUED = "queued"
    READY = "ready"
    FAILED = "failed"
    DELETING = "deleting"  # nobody can reach it any more; its files are on their way out


class JobState(StrEnum):
    WAITING = "waiting"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


def words(values: type[StrEnum], name: str) -> Enum:
    """Kept as text with a check, so adding a value later is an ordinary change."""
    return Enum(
        values, name=name, native_enum=False, create_constraint=True, length=20,
        values_callable=lambda e: [v.value for v in e],
    )  # fmt: skip


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_name)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {  # noqa: RUF012
        datetime: DateTime(timezone=True),
        bytes: LargeBinary,
        dict[str, Any]: JSONB(none_as_null=True),
        Status: words(Status, "status"),
        JobState: words(JobState, "state"),
    }


class Invite(Base):
    __tablename__ = "invites"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    code: Mapped[bytes] = mapped_column(unique=True)  # digest
    label: Mapped[str]  # a note for whoever runs this, such as "neighbours"
    places_per_day: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    expires_at: Mapped[datetime | None]
    revoked_at: Mapped[datetime | None]


class Place(Base):
    __tablename__ = "places"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner: Mapped[bytes] = mapped_column(unique=True)  # digest
    title: Mapped[str]
    status: Mapped[Status] = mapped_column(default=Status.UPLOADING)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    finished_at: Mapped[datetime | None]

    upload: Mapped[str | None]  # the storage's name for an upload that is still going on
    video_bytes: Mapped[int] = mapped_column(BigInteger)  # zero once the video is gone
    scene_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    scene: Mapped[dict[str, Any] | None]
    problem: Mapped[dict[str, Any] | None]  # why it failed, or what could be better

    job: Mapped["Job | None"] = relationship(back_populates="place", cascade="all, delete-orphan", passive_deletes=True)
    links: Mapped[list["Link"]] = relationship(
        back_populates="place", cascade="all, delete-orphan", passive_deletes=True, order_by="Link.created_at"
    )


class Job(Base):
    """The queue. A worker holds a job while its lease lasts, and only with that same lease can it finish it."""

    __tablename__ = "jobs"
    __table_args__ = (Index("ix_jobs_live", "created_at", postgresql_where=text("state IN ('waiting', 'running')")),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    place_id: Mapped[UUID] = mapped_column(ForeignKey("places.id", ondelete="CASCADE"), unique=True)
    state: Mapped[JobState] = mapped_column(default=JobState.WAITING)
    attempts: Mapped[int] = mapped_column(default=0)
    not_before: Mapped[datetime] = mapped_column(server_default=func.now())
    lease: Mapped[UUID | None]
    leased_until: Mapped[datetime | None]
    step: Mapped[str | None]
    share: Mapped[float | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    place: Mapped[Place] = relationship(back_populates="job")


class Link(Base):
    __tablename__ = "links"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    place_id: Mapped[UUID] = mapped_column(ForeignKey("places.id", ondelete="CASCADE"), index=True)
    token: Mapped[bytes] = mapped_column(unique=True)  # digest
    preview: Mapped[bool] = mapped_column(default=False)  # the owner having a look; lasts an hour
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    expires_at: Mapped[datetime | None]

    place: Mapped[Place] = relationship(back_populates="links")


class Use(Base):
    """One turn of the daily quota. Outlives the place, or deleting and repeating would be free."""

    __tablename__ = "uses"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    invite_id: Mapped[UUID] = mapped_column(ForeignKey("invites.id", ondelete="CASCADE"), index=True)
    place_id: Mapped[UUID | None] = mapped_column(ForeignKey("places.id", ondelete="SET NULL"), index=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)
