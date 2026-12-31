import base64
import json
from datetime import timedelta

import httpx2 as httpx
import pytest
from botocore.exceptions import EndpointConnectionError
from conftest import VIDEO, count, place_id
from sqlalchemy import select, text

from dentro_api import db
from dentro_api.models import Base, Job, Link, Place, Use
from dentro_api.places import sweep
from dentro_api.security import new_code
from dentro_api.storage import Storage


def visit(client, token):
    return client.get("/api/scene", headers={"Authorization": f"Bearer {token}"})


def break_deleting(patch, folder):
    """As if the storage failed just when it had to delete something from that folder."""
    delete = Storage.delete

    def broken(self, key):
        if key.startswith(folder):
            raise EndpointConnectionError(endpoint_url="storage")
        delete(self, key)

    patch.setattr(Storage, "delete", broken)


def test_nobody_can_enter_until_the_owner_shares_it(ready, client):
    assert ready.state["links"] == []
    assert visit(client, ready.key).status_code == 404  # the owner's key is not a link
    link = ready.share()
    scene = visit(client, link["token"]).json()
    assert scene["title"] == "Grandma's kitchen"
    assert httpx.get(scene["variants"][0]["url"]).content == b"splats"
    assert ready.state["links"] == [link]  # it can be copied again later


def test_sharing_needs_them_to_know_what_is_seen(ready):
    assert ready.ask("POST", "/place/links", days=7).status_code == 422
    assert ready.ask("POST", "/place/links", days=7, agreed=False).status_code == 422
    assert ready.ask("POST", "/place/links", days=5, agreed=True).status_code == 422


def test_a_visit_does_not_wake_the_database_up(ready, client, monkeypatch):
    link = ready.share()

    def asleep():
        raise AssertionError("somebody asked the database")

    monkeypatch.setattr(db, "get_engine", asleep)
    assert visit(client, link["token"]).status_code == 200
    assert visit(client, "A" * 22).status_code == 404


def test_links_cannot_be_guessed_and_nobody_keeps_them(ready, session, storage):
    tokens = {ready.share()["token"] for _ in range(20)}
    assert len(tokens) == 20
    assert all(len(base64.urlsafe_b64decode(token + "==")) == 16 for token in tokens)
    everything = "".join(
        str(row)
        for table in Base.metadata.sorted_tables
        for row in session.execute(text(f"SELECT {table.name}::text FROM {table.name}"))
    )
    doors = [name for name, _ in storage.listing("doors/")]
    assert len(doors) == 20
    everything += "".join(name + storage.read(name).decode() for name in doors)
    for secret in (*tokens, ready.key):
        assert secret not in everything
        assert secret.encode().hex() not in everything


def test_a_revoked_link_stops_working_and_the_others_do_not(ready, client, start):
    first, second = ready.share(), ready.share(days=7)
    stranger = start("Somewhere else")
    assert stranger.ask("DELETE", f"/place/links/{first['id']}").status_code == 204
    assert visit(client, first["token"]).status_code == 200  # only its owner can revoke it
    assert ready.ask("DELETE", f"/place/links/{first['id']}").status_code == 204
    assert visit(client, first["token"]).json() == {"error": "not_found"}
    assert visit(client, second["token"]).status_code == 200


def test_a_link_that_could_not_be_closed_is_still_on_the_list(ready, client, monkeypatch):
    link = ready.share()
    with monkeypatch.context() as patch, pytest.raises(EndpointConnectionError):
        break_deleting(patch, "doors/")
        ready.ask("DELETE", f"/place/links/{link['id']}")
    assert ready.state["links"] == [link]  # nobody is told that it is closed
    assert ready.ask("DELETE", f"/place/links/{link['id']}").status_code == 204
    assert visit(client, link["token"]).status_code == 404


def test_a_link_can_expire(ready, client, ahead):
    link, forever = ready.share(days=1), ready.share()
    ahead(hours=23)
    assert visit(client, link["token"]).status_code == 200
    ahead(hours=25)
    assert visit(client, link["token"]).status_code == 404
    assert visit(client, forever["token"]).status_code == 200


def test_the_owner_can_look_without_sharing(ready, client, ahead):
    first = ready.ask("POST", "/place/preview").json()["token"]
    second = ready.ask("POST", "/place/preview").json()["token"]
    assert visit(client, first).status_code == 404  # only the last one works
    assert visit(client, second).status_code == 200
    assert ready.state["links"] == []
    ahead(minutes=61)
    assert visit(client, second).status_code == 404


def test_only_a_finished_place_can_be_shared(queued):
    owner = queued()
    assert owner.ask("POST", "/place/links", days=None, agreed=True).json() == {"error": "not_ready"}
    assert owner.ask("POST", "/place/preview").status_code == 409


@pytest.mark.parametrize("moment", ["uploading", "queued", "working", "ready"])
def test_deleting_leaves_nothing_behind(moment, request, client, session, storage, worker):
    owner = request.getfixturevalue({"uploading": "start", "ready": "ready"}.get(moment, "queued"))
    owner = owner if moment == "ready" else owner()
    if moment == "uploading":
        owner.send(VIDEO)
    job = worker.job() if moment == "working" else None
    link = owner.share() if moment == "ready" else None

    assert owner.ask("DELETE", "/place").status_code == 204
    assert owner.ask("GET", "/place").status_code == 404
    assert [name for name, _ in storage.listing("") if name != "queue/bell"] == []
    assert list(storage.uploads("")) == []
    assert [count(session, table) for table in (Place, Job, Link)] == [0, 0, 0]
    assert session.scalar(select(Use.place_id)) is None
    if job:
        assert worker.ask(f"/jobs/{job['id']}/beat", lease=job["lease"], step="train", share=0.5).status_code == 410
    if link:
        assert visit(client, link["token"]).status_code == 404


def test_a_place_whose_doors_cannot_be_closed_is_not_said_to_be_deleted(ready, client, session, monkeypatch):
    link = ready.share()
    with monkeypatch.context() as patch, pytest.raises(EndpointConnectionError):
        break_deleting(patch, "doors/")
        ready.ask("DELETE", "/place")
    assert ready.state["links"] == [link]
    assert ready.ask("DELETE", "/place").status_code == 204
    assert visit(client, link["token"]).status_code == 404
    assert count(session, Place) == 0


def test_a_deletion_that_fails_half_way_is_finished_later(ready, client, session, storage, monkeypatch):
    link = ready.share()
    with monkeypatch.context() as patch, pytest.raises(EndpointConnectionError):
        break_deleting(patch, "places/")
        ready.ask("DELETE", "/place")
    assert visit(client, link["token"]).status_code == 404  # closed to everybody already
    assert ready.ask("GET", "/place").status_code == 404
    assert count(session, Place) == 1
    sweep(session, storage)
    assert count(session, Place) == 0
    assert list(storage.listing("places/")) == []


def test_the_sweep_keeps_the_promises(start, ready, session, storage, later, monkeypatch):
    kept = place_id(session)
    abandoned = start("Never sent")
    later(Place, "created_at", days=2)
    storage.write(f"places/{kept}/video", b"should have gone")
    session.execute(text("UPDATE places SET video_bytes = 16 WHERE status = 'ready'"))
    session.commit()
    storage.write("places/00000000-0000-4000-8000-000000000000/250k.sog", b"stray")
    storage.write("doors/00", b"stray")
    ready.share(days=1)
    later(Link, "expires_at", days=3)
    ready.share()
    assert len(list(storage.listing("doors/"))) == 3
    sweep(session, storage)
    assert len(list(storage.listing("doors/"))) == 2  # the one that was over is gone, and the stray is too recent
    names = {key for key, _ in storage.listing("places/")}
    assert f"places/{kept}/video" not in names
    assert "places/00000000-0000-4000-8000-000000000000/250k.sog" in names  # too recent: it may be on its way

    listing = Storage.listing
    monkeypatch.setattr(
        Storage, "listing", lambda self, prefix: ((k, m - timedelta(hours=3)) for k, m in listing(self, prefix))
    )
    sweep(session, storage)
    assert {key for key, _ in listing(storage, "places/")} == {f"places/{kept}/250k.sog"}
    assert "doors/00" not in {key for key, _ in listing(storage, "doors/")}
    assert len(list(listing(storage, "doors/"))) == 1
    assert abandoned.ask("GET", "/place").status_code == 404
    assert ready.state["status"] == "ready"


def test_answers_are_private(ready, client):
    for answer in (visit(client, ready.share()["token"]), client.get("/api/scene"), client.get("/api/nothing")):
        assert answer.headers["cache-control"] == "no-store"
        assert "noindex" in answer.headers["x-robots-tag"]
        assert answer.headers["referrer-policy"] == "no-referrer"


def test_huge_bodies_are_not_even_read(client):
    assert client.post("/api/places", content=b"x" * 1_000_001).status_code == 413


def test_bodies_in_pieces_are_read_up_to_the_same_limit(client, code):
    asked = json.dumps({"code": code, "title": "In pieces", "bytes": 5_000_000, "agreed": True}).encode()
    pieces = iter([asked[:9], b"", asked[9:]])
    assert client.post("/api/places", content=pieces, headers={"Content-Type": "application/json"}).status_code == 201
    assert client.post("/api/places", content=iter([b"x" * 400_000] * 3)).status_code == 413


def test_codes_are_easy_to_dictate():
    codes = {new_code() for _ in range(200)}
    assert len(codes) == 200
    assert not set("".join(codes)) & set("ILOU")
