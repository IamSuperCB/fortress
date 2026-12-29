"""Serving the web UI's build."""

import logging
from pathlib import Path

import pytest
from fastapi import FastAPI

from api.webapp import auth_settings, client_of
from iamsupercb import paths
from iamsupercb.fastapi import spa
from iamsupercb.fastapi.app import create_app
from iamsupercb.fastapi.settings import FastapiSettings
from iamsupercb.fastapi.spa import CONTENT_SECURITY_POLICY, default_dist_dir, resolve_dist_dir

PAGE = "<!doctype html><title>the UI</title>"
UI = Path(__file__).resolve().parents[3] / "react"


@pytest.fixture
def dist(tmp_path: Path) -> Path:
    """A build, with a secret beside it that must stay there."""
    build = tmp_path / "dist"
    (build / "assets").mkdir(parents=True)
    (build / "index.html").write_text(PAGE)
    (build / "help.html").write_text("<p>help</p>")
    (build / "assets" / "index-abc123.js").write_text("console.log(1)")
    (build / "favicon.svg").write_text("<svg/>")
    (tmp_path / "secret.txt").write_text("do-not-serve")
    (build / "link.txt").symlink_to(tmp_path / "secret.txt")
    return build


def serve(dist: Path | str, host: str = "127.0.0.1") -> FastAPI:
    """Solitude with that build."""
    paths.use_app("solitude")
    return create_app(FastapiSettings(host=host, spa_dist_dir=str(dist)), auth_settings())


@pytest.mark.parametrize(
    "address", ["/", "/index.html", "/notes", "/profile/work/notes/", "/?code=x"]
)
def test_the_page(dist: Path, address: str) -> None:
    """Every address the UI handles itself gets the page, checked afresh and locked down."""
    response = client_of(serve(dist)).get(address)
    assert (response.status_code, response.text) == (200, PAGE)
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["content-security-policy"] == CONTENT_SECURITY_POLICY
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"


def test_only_the_apps_own_scripts_run() -> None:
    """No inline or evaluated script, nothing from elsewhere, and no framing."""
    policy = dict(part.split(" ", 1) for part in CONTENT_SECURITY_POLICY.split("; "))
    assert policy["script-src"] == "'self'"
    assert policy["default-src"] == "'self'"
    assert policy["img-src"] == "'self' blob: data:"
    assert policy["frame-ancestors"] == "'none'"
    assert "unsafe-eval" not in CONTENT_SECURITY_POLICY


def test_the_page_carries_the_rule_for_pictures_itself() -> None:
    """Served by something else, as by `npm run dev`, it loads no picture from elsewhere either."""
    policy = dict(part.split(" ", 1) for part in CONTENT_SECURITY_POLICY.split("; "))
    rule = f'<meta http-equiv="Content-Security-Policy" content="img-src {policy["img-src"]}" />'
    assert rule in (UI / "index.html").read_text(encoding="utf-8")


def test_files(dist: Path) -> None:
    """Hashed assets are kept for good, other files are not, and every page has the policy."""
    client = client_of(serve(dist))
    asset = client.get("/assets/index-abc123.js")
    assert asset.headers["cache-control"] == "public, max-age=31536000, immutable"
    assert asset.headers["x-content-type-options"] == "nosniff"
    assert "cache-control" not in client.get("/favicon.svg").headers
    assert client.get("/help.html").headers["content-security-policy"] == CONTENT_SECURITY_POLICY


def test_an_unchanged_page_is_not_sent_again(dist: Path) -> None:
    """The browser asks and is told it has it."""
    client = client_of(serve(dist))
    tag = client.get("/").headers["etag"]
    again = client.get("/", headers={"If-None-Match": tag})
    assert (again.status_code, again.content) == (304, b"")
    assert again.headers["cache-control"] == "no-cache"


@pytest.mark.parametrize(
    "address", ["/missing.js", "/assets/missing.css", "/api", "/api/nothing", "/api/core/nothing"]
)
def test_what_is_missing_stays_missing(dist: Path, address: str) -> None:
    """A lost file or an unknown API address is not answered with the page."""
    response = client_of(serve(dist)).get(address)
    assert (response.status_code, response.json()) == (404, {"detail": "Not Found"})


@pytest.mark.parametrize(
    "address",
    ["/link.txt", "/%2e%2e/secret.txt", "/assets/%2e%2e/%2e%2e/secret.txt", "/..%2fsecret.txt"],
)
def test_nothing_outside_the_build_is_served(dist: Path, address: str) -> None:
    """Not by climbing out and not through a link."""
    response = client_of(serve(dist)).get(address)
    assert response.status_code == 404
    assert "do-not-serve" not in response.text


def test_an_absolute_path_in_an_address_is_only_an_address(dist: Path) -> None:
    """It gets the page, not the file."""
    assert client_of(serve(dist)).get("//etc/passwd").text == PAGE


def test_the_api_and_docs_come_first(dist: Path) -> None:
    """The UI takes only what is left."""
    client = client_of(serve(dist))
    assert client.get("/api/core/health").json()["app"] == "solitude"
    assert "swagger" in client.get("/docs").text.lower()
    assert client.get("/openapi.json").json()["info"]["title"] == "solitude"
    assert client.get("/api/core/paths").status_code == 401
    assert client.post("/api/core/health").status_code == 405
    assert client.post("/notes").status_code == 405


@pytest.mark.parametrize("address", ["/docs", "/redoc"])
def test_no_docs_page_on_an_open_server(dist: Path, address: str) -> None:
    """Not even the UI stands in for it."""
    assert client_of(serve(dist, host="0.0.0.0")).get(address).status_code == 404


def test_another_name_gets_no_page(dist: Path) -> None:
    """The check on the host covers the UI too."""
    assert client_of(serve(dist), "http://www.evil.example").get("/").status_code == 400


def test_without_a_build_there_is_only_the_api(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """And the log says so."""
    with caplog.at_level(logging.INFO, "iamsupercb"):
        client = client_of(serve(tmp_path / "nothing"))
    assert f"No web UI at {tmp_path / 'nothing'}: serving the API only" in caplog.text
    assert client.get("/").status_code == 404
    assert client.get("/api/core/health").status_code == 200


def test_an_installed_package_has_no_build_of_its_own(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """The setting is then the only way to serve one."""
    with caplog.at_level(logging.INFO, "iamsupercb"):
        client = client_of(serve(""))
    assert "No web UI at react/dist" in caplog.text
    assert client.get("/").status_code == 404


def test_where_the_build_is_looked_for(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The setting wins; without one it is this repository's."""
    repository = Path(__file__).resolve().parents[3]
    assert default_dist_dir() == repository / "react" / "dist"
    monkeypatch.setenv("HOME", str(tmp_path))
    assert resolve_dist_dir("~/build") == tmp_path / "build"
    monkeypatch.chdir(tmp_path)
    assert resolve_dist_dir("relative") == tmp_path / "relative"


def test_another_projects_build_is_not_served(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A package installed below a project that has a `react` folder of its own."""
    (tmp_path / "react").mkdir()
    (tmp_path / "react" / "package.json").write_text("{}")
    installed = tmp_path / ".venv/lib/python3.12/site-packages/iamsupercb/fastapi/spa/__init__.py"
    monkeypatch.setattr(spa, "__file__", str(installed))
    assert default_dist_dir() is None


def test_outside_a_repository_there_is_no_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An installed package has no `react` folder above it."""
    monkeypatch.setattr(spa, "__file__", str(tmp_path / "site-packages" / "spa.py"))
    assert default_dist_dir() is None
