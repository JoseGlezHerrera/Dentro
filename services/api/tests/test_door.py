"""Letting visitors in quickly: without the database, and without loading what they do not need."""

import subprocess
import sys
import urllib.error
import urllib.request
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from dentro_api import door


@pytest.fixture
def shelf(app):
    return app.shelf


@pytest.mark.parametrize("name", ["places/0f/250k.sog", "doors/00ff", "a b/ñ+~(1).sog"])
def test_it_signs_exactly_like_the_library(shelf, storage, name):
    theirs = storage.get_url(name, 600)
    signed_at = datetime.strptime(parse_qs(urlsplit(theirs).query)["X-Amz-Date"][0], "%Y%m%dT%H%M%SZ")
    assert shelf.address(name, 600, signed_at.replace(tzinfo=UTC)) == theirs


def test_a_visit_loads_nothing_else(ready):
    token = ready.share()["token"]
    script = f"""
import sys
from index import app
status, scene = app.visit("Bearer {token}")
assert status == 200 and scene["variants"][0]["url"], (status, scene)
heavy = {{"fastapi", "starlette", "pydantic", "sqlalchemy", "psycopg", "boto3", "botocore"}} & set(sys.modules)
assert not heavy, heavy
"""
    done = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr


def test_a_short_cut_with_the_storage_goes_unnoticed(ready, client, monkeypatch):
    link, real, cuts = ready.share(), urllib.request.urlopen, [ConnectionResetError(), TimeoutError()]

    def flaky(*args, **options):
        if cuts:
            raise cuts.pop()
        return real(*args, **options)

    monkeypatch.setattr(urllib.request, "urlopen", flaky)
    assert client.get("/api/scene", headers={"Authorization": f"Bearer {link['token']}"}).status_code == 200


def test_without_the_storage_it_asks_to_try_again(client, monkeypatch):
    def down(*_, **__):
        raise urllib.error.URLError("down")

    monkeypatch.setattr(urllib.request, "urlopen", down)
    answer = client.get("/api/scene", headers={"Authorization": "Bearer " + "A" * 22})
    assert (answer.status_code, answer.json()) == (503, {"error": "try_again"})


@pytest.mark.parametrize("given", [{}, {"Authorization": "Bearer "}, {"Authorization": "Basic abc"}])
def test_without_a_link_there_is_no_door(client, given):
    answer = client.get("/api/scene", headers=given)
    assert (answer.status_code, answer.json()) == (401, {"error": "no_key"})
    assert client.get("/api/scene", headers={"Authorization": "Bearer " + "A" * 201}).status_code == 401


def test_starting_and_stopping_loads_nothing():
    with TestClient(door.Door("nowhere:nothing")):
        pass
