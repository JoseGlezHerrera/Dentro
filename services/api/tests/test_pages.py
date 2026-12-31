"""The built app and viewer, when the API serves them itself."""

import pytest
from fastapi.testclient import TestClient

from dentro_api import vercel
from dentro_api.main import create_app
from dentro_api.settings import get_settings


@pytest.fixture
def pages(tmp_path, monkeypatch):
    for name, content in {
        "secret.txt": "not a page",
        "site/index.html": "<p>the app</p>",
        "site/e/index.html": "<p>the viewer</p>",
        "site/assets/app-1a2b.js": "let x = 1;" * 500,
    }.items():
        (tmp_path / name).parent.mkdir(exist_ok=True, parents=True)
        (tmp_path / name).write_text(content)
    monkeypatch.setenv("DENTRO_STATIC", str(tmp_path / "site"))
    get_settings.cache_clear()
    yield TestClient(create_app())
    get_settings.cache_clear()


def test_every_address_of_the_app_opens_the_app(pages):
    for path in ("/", "/nuevo", "/sitio", "/privacidad"):
        assert pages.get(path).text == "<p>the app</p>"
    assert pages.get("/e/").text == "<p>the viewer</p>"
    assert pages.get("/assets/old-9z.js").status_code == 404


def test_nothing_outside_the_folder_is_served(pages):
    for path in ("/%2e%2e/secret.txt", "/assets/%2e%2e/%2e%2e/secret.txt", "/..%2fsecret.txt"):
        assert "not a page" not in pages.get(path).text


def test_built_files_travel_compressed_and_only_once(pages):
    built = pages.get("/assets/app-1a2b.js")
    assert built.headers["content-encoding"] == "gzip"
    assert "immutable" in built.headers["cache-control"]
    assert pages.get("/").headers["cache-control"] == "no-cache"


def test_pages_may_only_talk_to_the_api_and_the_storage(pages):
    headers = pages.get("/nuevo").headers
    allowed = dict(part.split(" ", 1) for part in headers["content-security-policy"].split("; "))
    assert allowed["connect-src"] == f"'self' {get_settings().s3_endpoint} data: blob:"
    assert allowed["default-src"] == allowed["style-src"] == "'self'"
    assert allowed["frame-ancestors"] == "'none'"
    assert headers["x-robots-tag"] == "noindex, nofollow"
    assert headers["referrer-policy"] == "no-referrer"


def test_what_the_api_says_is_never_cached(pages):
    assert pages.get("/api/scene").headers["cache-control"] == "no-store"


def test_vercel_serves_them_with_the_same_headers(pages):
    configuration = vercel.configuration(get_settings().s3_endpoint)
    everywhere, *built = configuration["headers"]
    here = pages.get("/nuevo").headers
    assert everywhere["source"] == "/(.*)"
    assert {one["key"]: one["value"] for one in everywhere["headers"]}.items() <= {
        name.title(): value for name, value in here.items()
    }.items()
    # Vercel's own patterns: a group that may be missing, such as (e/)?, takes the slash before it along.
    assert [one["source"] for one in built] == ["/assets/(.*)", "/e/assets/(.*)"]
    for one in built:
        assert one["headers"][0]["value"] == pages.get("/assets/app-1a2b.js").headers["cache-control"]


def test_on_vercel_an_address_that_does_not_exist_goes_home():
    from index import app

    visitor = TestClient(app, follow_redirects=False)
    assert visitor.get("/no-such-thing").headers["location"] == "/"
    assert visitor.get("/api/scene").status_code == 401
    for path in ("/api/nothing", "/assets/old-9z.js"):
        assert visitor.get(path).status_code == 404
