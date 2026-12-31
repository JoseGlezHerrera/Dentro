import contextlib
from concurrent.futures import ThreadPoolExecutor

import httpx2 as httpx
import pytest
from conftest import VIDEO, count, place_id

from dentro_api import admin
from dentro_api.models import Invite, Place, Use
from dentro_api.settings import MIB, get_settings


def new(code, **changes):
    return {"code": code, "title": "Home", "bytes": len(VIDEO), "agreed": True} | changes


def test_an_invite_is_needed(client, code, session, later):
    assert client.post("/api/places", json=new("AAAA-BBBB-CCCC")).json() == {"error": "bad_code"}
    assert client.post("/api/places", json=new(code.lower().replace("-", " "))).status_code == 201

    admin.revoke(session, session.query(Invite).one().id)
    assert client.post("/api/places", json=new(code)).status_code == 403

    brief = admin.invite(session, "one day", places_per_day=1, days=1)
    later(Invite, "expires_at", days=2)
    assert client.post("/api/places", json=new(brief)).status_code == 403


@pytest.mark.parametrize(
    "changes",
    [
        {"agreed": False},
        {"title": "   "},
        {"title": "x" * 81},
        {"title": "two\nlines"},
        {"bytes": 0},
        {"unexpected": 1},
    ],
)
def test_what_does_not_make_sense_is_turned_away(client, code, changes, session):
    answer = client.post("/api/places", json=new(code, **changes))
    assert answer.status_code == 422
    assert answer.json() == {"error": "invalid", "fields": [next(iter(changes))]}
    assert code not in answer.text
    assert count(session, Place) == 0


def test_a_video_that_is_too_heavy_never_starts(client, code):
    answer = client.post("/api/places", json=new(code, bytes=get_settings().video_bytes + 1))
    assert (answer.status_code, answer.json()["error"]) == (413, "too_heavy")


def test_the_daily_quota_holds_even_when_everybody_comes_at_once(client, session):
    code = admin.invite(session, "crowd", places_per_day=3, days=None)
    with ThreadPoolExecutor(8) as crowd:
        answers = list(crowd.map(lambda _: client.post("/api/places", json=new(code)), range(8)))
    assert sorted(a.status_code for a in answers) == [201] * 3 + [429] * 5
    refused = next(a.json() for a in answers if a.status_code == 429)
    assert refused["error"] == "full_for_invite"
    assert refused["again_at"]


def test_the_quota_of_everybody_together(client, session, later):
    codes = [admin.invite(session, str(i), places_per_day=9, days=None) for i in range(2)]
    limit = get_settings().places_per_day
    for i in range(limit):
        assert client.post("/api/places", json=new(codes[i % 2])).status_code == 201
    assert client.post("/api/places", json=new(codes[0])).json()["error"] == "full_today"
    later(Use, "created_at", hours=25)
    assert client.post("/api/places", json=new(codes[0])).status_code == 201


def test_deleting_does_not_give_the_turn_back(client, session, start):
    code = admin.invite(session, "one", places_per_day=1, days=None)
    assert start(code=code).ask("DELETE", "/place").status_code == 204
    assert client.post("/api/places", json=new(code)).json()["error"] == "full_for_invite"


def test_it_stops_before_the_free_storage_runs_out(client, code, monkeypatch, start):
    start()
    monkeypatch.setattr(get_settings(), "storage_bytes", int(len(VIDEO) * 1.5))
    assert client.post("/api/places", json=new(code)).json() == {"error": "no_room"}


def test_a_video_goes_from_the_phone_to_the_queue(start, session, storage):
    owner = start("  La cocina  ")
    assert owner.state["status"] == "uploading"
    assert owner.finish().json() == {"error": "incomplete", "missing": 1}
    owner.send(VIDEO)
    state = owner.finish().json()
    assert (state["title"], state["status"], state["ahead"], state["asleep"]) == ("La cocina", "queued", 0, False)
    assert storage.size(f"places/{place_id(session)}/video") == len(VIDEO)
    assert owner.finish().json()["status"] == "queued"  # asking twice does no harm


def test_an_upload_that_was_cut_goes_on_where_it_was(start, monkeypatch, session, storage):
    monkeypatch.setattr(get_settings(), "part_bytes", 5 * MIB)
    video = VIDEO + bytes(11 * MIB)
    owner = start(size=len(video))
    assert [p["bytes"] for p in owner.plan["missing"]] == [5 * MIB, 5 * MIB, len(video) - 10 * MIB]
    owner.send(video, {"missing": owner.plan["missing"][1:]})

    again = owner.ask("POST", "/place/upload").json()
    assert [p["number"] for p in again["missing"]] == [1]
    owner.send(video, again)
    assert owner.finish().json()["status"] == "queued"
    assert storage.size(f"places/{place_id(session)}/video") == len(video)


def test_nobody_can_send_more_than_they_said(start):
    part = start().plan["missing"][0]
    for content in (VIDEO + b"more", VIDEO[:-1]):
        with contextlib.suppress(httpx.TransportError):  # the store may hang up before reading it all
            assert httpx.put(part["url"], content=content).status_code in (400, 403)


def test_something_that_is_not_a_video_never_reaches_the_queue(start, session, storage, worker):
    owner = start(size=len(VIDEO))
    owner.send(b"%PDF-1.7 " + VIDEO[9:])
    state = owner.finish().json()
    assert (state["status"], state["problem"]) == ("failed", {"code": "not_a_video"})
    assert worker.job() is None
    assert storage.size(f"places/{place_id(session)}/video") is None
    assert count(session, Use) == 0


def test_keys_open_only_their_own_door(client, start, worker):
    first, second = start("One"), start("Two")
    assert (first.state["title"], second.state["title"]) == ("One", "Two")
    for headers, status in (
        ({}, 401),
        ({"Authorization": "Bearer nonsense"}, 404),
        ({"Authorization": "Basic x"}, 401),
    ):
        assert client.get("/api/place", headers=headers).status_code == status
    assert (
        client.post("/api/worker/claim", json={}, headers={"Authorization": f"Bearer {first.key}"}).status_code == 401
    )
    first.key = get_settings().worker_token.get_secret_value()
    assert first.ask("GET", "/place").status_code == 404


def test_the_person_who_runs_it_sees_how_much_is_in_use(client, session, code):
    assert admin.summary(session)[-1] == "0 places in the last day, 0 in total, 0 MB stored"
    assert client.post("/api/places", json=new(code, bytes=3_000_000)).status_code == 201
    invite, total = admin.summary(session)
    assert "10/day  no end  friends" in invite
    assert total == "1 places in the last day, 1 in total, 3 MB stored"
