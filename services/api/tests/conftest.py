"""Real PostgreSQL and a real S3 store, started by test.sh. Nothing here is mocked except the video itself."""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx2 as httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from dentro_api import admin, places
from dentro_api.db import get_engine
from dentro_api.main import create_app
from dentro_api.models import Base, Job, Place
from dentro_api.settings import get_settings
from dentro_api.storage import Storage, get_storage

VIDEO = b"\0\0\0\x18ftypmp42" + bytes(range(256)) * 40
SCENE = {
    "fovY": 58.1,
    "aspect": 0.5625,
    "backdrop": ["#a09080", "#302010"],
    "roamRadius": 0.8,
    "frames": [{"p": [0, 1.4, 0], "q": [0, 0, 0, 1]}, {"p": [1, 1.4, 0], "q": [0, 0, 0, 1]}],
    "variants": [{"file": "250k.sog", "format": "sog", "splats": 250_000, "bytes": 6}],
}


@pytest.fixture(scope="session")
def app():
    get_storage().prepare(["http://localhost:8000"])
    return create_app()


@pytest.fixture(autouse=True)
def clean(app) -> Iterator[None]:
    yield
    with get_engine().begin() as connection:
        connection.execute(text(f"TRUNCATE {', '.join(t.name for t in Base.metadata.sorted_tables)}"))
    storage = get_storage()
    for key, _ in list(storage.listing("")):
        storage.delete(key)
    for key, upload, _ in list(storage.uploads("")):
        storage.cancel_upload(key, upload)


@pytest.fixture
def session() -> Iterator[Session]:
    with Session(get_engine()) as session:
        yield session


@pytest.fixture
def storage() -> Storage:
    return get_storage()


@pytest.fixture
def client(app) -> TestClient:
    return TestClient(app)


@pytest.fixture
def code(session) -> str:
    return admin.invite(session, "friends", places_per_day=10, days=None)


@dataclass
class Owner:
    """Somebody with the app in their hands."""

    client: TestClient
    key: str
    plan: dict

    def ask(self, method: str, path: str, **body) -> httpx.Response:
        options = {"json": body} if body else {}
        return self.client.request(method, f"/api{path}", headers={"Authorization": f"Bearer {self.key}"}, **options)

    @property
    def state(self) -> dict:
        return self.ask("GET", "/place").json()

    def send(self, video: bytes, plan: dict | None = None) -> None:
        for part in (plan or self.plan)["missing"]:
            start = (part["number"] - 1) * self.plan["part_bytes"]
            sent = httpx.put(part["url"], content=video[start : start + part["bytes"]])
            assert sent.status_code == 200, sent.text

    def finish(self) -> httpx.Response:
        return self.ask("POST", "/place/upload/done")

    def share(self, days: int | None = None) -> dict:
        answer = self.ask("POST", "/place/links", days=days, agreed=True)
        assert answer.status_code == 201, answer.text
        return answer.json()


@dataclass
class Worker:
    client: TestClient

    def ask(self, path: str, **body) -> httpx.Response:
        token = get_settings().worker_token.get_secret_value()
        return self.client.post(f"/api/worker{path}", headers={"Authorization": f"Bearer {token}"}, json=body)

    def claim(self, **body) -> dict:
        answer = self.ask("/claim", **body)
        assert answer.status_code == 200, answer.text
        return answer.json()

    def job(self) -> dict | None:
        return self.claim()["job"]

    def send_scene(self, job: dict, data: bytes = b"splats") -> None:
        files = [{"file": "250k.sog", "bytes": len(data)}]
        urls = self.ask(f"/jobs/{job['id']}/outputs", lease=job["lease"], files=files).json()
        assert httpx.put(urls["250k.sog"], content=data, headers=OCTETS).status_code == 200

    def finish(self, job: dict, **changes) -> httpx.Response:
        return self.ask(f"/jobs/{job['id']}/done", lease=job["lease"], scene=SCENE, **changes)


OCTETS = {"Content-Type": "application/octet-stream"}


@pytest.fixture
def worker(client) -> Worker:
    return Worker(client)


@pytest.fixture
def start(client, code):
    """Begin a place, without sending its video yet."""

    def begin(title: str = "Grandma's kitchen", size: int = len(VIDEO), code: str = code) -> Owner:
        answer = client.post("/api/places", json={"code": code, "title": title, "bytes": size, "agreed": True})
        assert answer.status_code == 201, answer.text
        return Owner(client, answer.json()["key"], answer.json()["upload"])

    return begin


@pytest.fixture
def queued(start):
    def begin(title: str = "Grandma's kitchen") -> Owner:
        owner = start(title)
        owner.send(VIDEO)
        assert owner.finish().json()["status"] == "queued"
        return owner

    return begin


@pytest.fixture
def ready(queued, worker) -> Owner:
    owner = queued()
    job = worker.job()
    worker.send_scene(job)
    assert worker.finish(job).status_code == 204
    return owner


@pytest.fixture
def later(session):
    """Let time pass for one kind of row, by moving its dates back."""

    def move(table: type[Base], *columns: str, **by: float) -> None:
        session.execute(update(table).values({c: getattr(table, c) - timedelta(**by) for c in columns}))
        session.commit()

    return move


@pytest.fixture
def ahead(monkeypatch):
    """Let time pass for whoever opens a link, by moving the API's clock forward."""
    return lambda **by: monkeypatch.setattr(places, "now", lambda: datetime.now(UTC) + timedelta(**by))


def place_id(session: Session) -> UUID:
    found = session.scalar(select(Place.id))
    assert found
    return found


def count(session: Session, table: type[Base]) -> int:
    session.rollback()
    return session.scalar(select(func.count()).select_from(table)) or 0


def job_row(session: Session) -> Job:
    session.rollback()
    found = session.scalar(select(Job))
    assert found
    return found
