from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from conftest import SCENE, count, job_row, place_id
from sqlalchemy.exc import OperationalError

from dentro_api.db import get_session
from dentro_api.models import Job, Place, Use
from dentro_api.settings import get_settings


def test_first_come_first_served_and_nobody_gets_the_same_job(queued, worker):
    owners = [queued(str(i)) for i in range(4)]
    assert [o.state["ahead"] for o in owners] == [0, 1, 2, 3]
    with ThreadPoolExecutor(6) as several:
        jobs = [job for job in several.map(lambda _: worker.job(), range(6)) if job]
    assert len({job["id"] for job in jobs}) == 4


def test_a_job_goes_from_the_queue_to_a_place_you_can_enter(queued, worker, session, storage):
    owner = queued()
    job = worker.job()
    assert job["video"]["bytes"] > 0
    assert worker.ask(f"/jobs/{job['id']}/beat", lease=job["lease"], step="train", share=0.4).status_code == 204
    state = owner.state
    assert (state["status"], state["step"], state["share"]) == ("working", "train", 0.4)

    assert worker.finish(job).json() == {"error": "missing_file", "file": "250k.sog"}
    worker.send_scene(job)
    assert worker.finish(job).status_code == 204
    assert worker.finish(job).status_code == 204  # the first answer may have been lost
    assert owner.state["status"] == "ready"
    assert [key.rsplit("/")[-1] for key, _ in storage.listing("places/")] == ["250k.sog"]  # the video is gone
    assert session.query(Place.video_bytes, Place.scene_bytes).one() == (0, 6)


def test_a_worker_that_dies_loses_the_job(queued, worker, later):
    owner = queued()
    dead = worker.job()
    assert worker.job() is None
    later(Job, "leased_until", minutes=5)
    assert owner.state["status"] == "queued"

    alive = worker.job()
    assert (alive["id"], alive["attempt"]) == (dead["id"], 2)
    for path, body in (
        ("beat", {"step": "train", "share": 0.5}),
        ("release", {}),
        ("outputs", {"files": [{"file": "a.sog", "bytes": 1}]}),
        ("done", {"scene": SCENE}),
    ):
        answer = worker.ask(f"/jobs/{dead['id']}/{path}", lease=dead["lease"], **body)
        assert answer.json() == {"error": "gone"}, path
    assert worker.ask(f"/jobs/{alive['id']}/beat", lease=alive["lease"], step="train", share=0.5).status_code == 204


def test_a_late_worker_can_go_on_if_nobody_took_its_job(queued, worker, later):
    queued()
    job = worker.job()
    later(Job, "leased_until", minutes=5)
    assert worker.ask(f"/jobs/{job['id']}/beat", lease=job["lease"], step="train", share=0.5).status_code == 204
    assert worker.job() is None


def test_a_job_that_keeps_killing_its_worker_is_dropped(queued, worker, later, storage, session):
    owner = queued()
    for attempt in range(1, get_settings().attempts + 1):
        assert worker.job()["attempt"] == attempt
        later(Job, "leased_until", minutes=5)
    assert worker.job() is None
    assert (owner.state["status"], owner.state["problem"]) == ("failed", {"code": "internal"})
    assert list(storage.listing("places/")) == []
    assert count(session, Use) == 0


def test_playing_does_not_use_up_the_tries(queued, worker):
    owner = queued()
    for _ in range(get_settings().attempts + 2):
        job = worker.job()
        assert job["attempt"] == 1
        assert worker.ask(f"/jobs/{job['id']}/release", lease=job["lease"]).status_code == 204
    assert owner.state["status"] == "queued"


def test_a_stumble_is_tried_again_later(queued, worker, later, session):
    owner = queued()
    job = worker.job()
    worker.ask(f"/jobs/{job['id']}/failed", lease=job["lease"], problem={"code": "internal"}, retry=True)
    answer = worker.claim()
    assert answer["job"] is None
    assert 50 <= answer["again_in"] <= 62
    assert owner.state["status"] == "queued"
    later(Job, "not_before", minutes=2)
    assert worker.job()["attempt"] == 2


def test_a_bad_recording_says_what_went_wrong_and_keeps_nothing(queued, worker, storage, session):
    owner = queued()
    job = worker.job()
    problem = {"code": "lost", "placed": 25, "total": 79, "gaps": [[10.0, 14.3]]}
    assert worker.ask(f"/jobs/{job['id']}/failed", lease=job["lease"], problem=problem, retry=False).status_code == 204
    assert (owner.state["status"], owner.state["problem"]) == ("failed", problem)
    assert list(storage.listing("places/")) == []
    assert count(session, Use) == 0  # they can try again today


def test_a_usable_recording_comes_with_a_warning(queued, worker):
    owner = queued()
    job = worker.job()
    worker.send_scene(job)
    warning = {"code": "lost", "placed": 80, "total": 100}
    assert worker.finish(job, warning=warning).status_code == 204
    assert (owner.state["status"], owner.state["problem"]) == ("ready", warning)


def test_the_page_knows_when_the_computer_is_off(queued, worker, later):
    owner = queued()
    assert owner.state["asleep"] is False
    later(Job, "created_at", "not_before", minutes=5)
    assert owner.state["asleep"] is True
    second = queued("Another")
    worker.job()
    assert second.state["asleep"] is False  # it is on, busy with the first one


def test_asking_without_news_leaves_the_database_asleep(app, queued, worker, client):
    bell = worker.claim()["bell"]

    def unreachable():
        class Asleep:
            def __getattr__(self, _):
                raise OperationalError("asleep", None, Exception())

        yield Asleep()

    app.rest.dependency_overrides[get_session] = unreachable
    try:
        assert worker.claim(bell=bell) == {"bell": bell, "job": None, "gone": [], "again_in": None}
    finally:
        app.rest.dependency_overrides.clear()
    queued()
    assert worker.claim(bell=bell)["job"]


def test_the_worker_learns_what_to_wipe(queued, worker, session):
    owner, other = queued(), uuid4()
    job = worker.job()
    worker.ask(f"/jobs/{job['id']}/release", lease=job["lease"])
    bell = worker.claim(keeping=[job["place"], str(other)])
    assert bell["gone"] == [str(other)]
    owner.ask("DELETE", "/place")
    after = worker.claim(bell=bell["bell"], keeping=[job["place"]])
    assert after["gone"] == [job["place"]]


@pytest.mark.parametrize(
    "change",
    [
        {"variants": [SCENE["variants"][0] | {"file": "../../other/video"}]},
        {"variants": [SCENE["variants"][0]] * 2},
        {"variants": []},
        {"frames": [{"p": [0, 0, float("inf")], "q": [0, 0, 0, 1]}] * 2},
        {"backdrop": ["red", "url(javascript:1)"]},
        {"title": "<b>hello</b>"},
    ],
)
def test_a_scene_is_checked_even_if_it_comes_from_our_worker(queued, worker, session, change):
    queued()
    job = worker.job()
    import json

    body = json.dumps({"lease": job["lease"], "scene": SCENE | change})
    token = get_settings().worker_token.get_secret_value()
    answer = worker.client.post(
        f"/api/worker/jobs/{job['id']}/done",
        content=body,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    assert answer.status_code == 422
    assert job_row(session).state == "running"
    assert place_id(session)
