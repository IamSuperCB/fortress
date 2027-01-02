"""The note routes: an edit from end to end, each status, and who sees what."""

from pathlib import Path

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from api.webapp import make_app, signed_in
from iamsupercb import config, paths, profiles
from iamsupercb.fastapi.auth.principal import Principal
from iamsupercb.notes.locations import add_external, core_location
from iamsupercb.notes.store import MAX_NOTE_BYTES, Notes, User

PNG = b"\x89PNG\r\n\x1a\nx"
CORE = "/api/core/notes/core"
ANN = Principal("msal:1", "msal", "Ann")
KEY_HOLDER = Principal("ed25519:abc", "ed25519", "laptop")


@pytest.fixture
def owner(app: FastAPI) -> TestClient:
    """A browser signed in to solitude."""
    return signed_in(app)


def make(client: TestClient, path: str = "a.md", content: str = "one", base: str = CORE, **more):
    """Create a note."""
    response = client.post(f"{base}/note", json={"path": path, "content": content, **more})
    assert response.status_code == 201, response.text
    return response.json()


def take(client: TestClient, path: str = "a.md", base: str = CORE) -> dict:
    """Check a note out."""
    response = client.post(f"{base}/checkout", json={"path": path})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize("base", [CORE, "/api/profiles/default/notes"])
def test_an_edit_from_end_to_end(owner: TestClient, base: str) -> None:
    """Create, read, check out, save, add a picture, check in and delete."""
    made = make(owner, "ideas/a.md", base=base)
    assert made == {
        "path": "ideas/a.md",
        "visibility": None,
        "content": "one",
        "revision": made["revision"],
        "modified": made["modified"],
        "lock": None,
    }
    listed = owner.get(f"{base}/files").json()
    assert listed["notes"][0]["path"] == "ideas/a.md"
    assert (listed["truncated"], listed["writeable"], listed["has_visibility"]) == (
        False,
        True,
        False,
    )
    assert owner.get(f"{base}/note?path=ideas/a.md").json() == made

    taken = take(owner, "ideas/a.md", base)
    assert taken["lock"]["mine"] is True
    saved = owner.put(
        f"{base}/note?path=ideas/a.md", json={"content": "two", "revision": taken["revision"]}
    )
    assert (saved.status_code, saved.json()["content"]) == (200, "two")

    added = owner.post(f"{base}/image?path=ideas/a.md&name=shot.png", content=PNG)
    assert added.status_code == 201, added.text
    assert added.json() == {
        "link": "![shot](a.md.assets/shot.png)",
        "path": "ideas/a.md.assets/shot.png",
    }
    picture = owner.get(f"{base}/image?path=ideas/a.md.assets/shot.png")
    assert (picture.content, picture.headers["content-type"]) == (PNG, "image/png")
    assert picture.headers["x-content-type-options"] == "nosniff"
    assert picture.headers["cache-control"] == "private, no-store"

    freed = owner.post(f"{base}/checkin", json={"path": "ideas/a.md"})
    assert freed.json()["lock"] is None
    take(owner, "ideas/a.md", base)
    deleted = owner.delete(f"{base}/note?path=ideas/a.md")
    assert (deleted.status_code, deleted.content) == (204, b"")
    assert owner.get(f"{base}/files").json()["notes"] == []


@pytest.mark.parametrize("content_type", ["image/png", "application/json", None])
def test_a_picture_is_taken_as_sent(owner: TestClient, content_type: str | None) -> None:
    """Whatever the request calls it."""
    make(owner)
    take(owner)
    headers = {"Content-Type": content_type} if content_type else {}
    added = owner.post(f"{CORE}/image?path=a.md&name=p.png", content=PNG, headers=headers)
    assert added.status_code == 201, added.text


def test_notes_are_kept_apart(owner: TestClient) -> None:
    """The core's and each profile's."""
    profiles.create_profile("Work")
    make(owner, base="/api/profiles/work/notes")
    assert owner.get(f"{CORE}/files").json()["notes"] == []
    assert owner.get("/api/profiles/default/notes/files").json()["notes"] == []
    assert len(owner.get("/api/profiles/Work/notes/files").json()["notes"]) == 1


def test_answers_are_not_cached(owner: TestClient) -> None:
    """A note stays in no browser or proxy."""
    make(owner)
    for address in ("/api/core/notes", f"{CORE}/files", f"{CORE}/note?path=a.md"):
        assert owner.get(address).headers["cache-control"] == "no-store", address


def test_a_change_needs_a_check_out(owner: TestClient, app: FastAPI) -> None:
    """423 without one, or with someone else's, which the web can't force."""
    made = make(owner)
    change = {"content": "two", "revision": made["revision"]}
    response = owner.put(f"{CORE}/note?path=a.md", json=change)
    assert (response.status_code, response.json()) == (423, {"detail": "check the note out first"})
    assert owner.delete(f"{CORE}/note?path=a.md").status_code == 423

    Notes(core_location(), User("os:other", "other")).check_out("a.md")
    held = {"detail": "the note is checked out by other"}
    for response in (
        owner.put(f"{CORE}/note?path=a.md", json=change),
        owner.post(f"{CORE}/checkout", json={"path": "a.md"}),
        owner.post(f"{CORE}/checkin", json={"path": "a.md"}),
        owner.post(f"{CORE}/image?path=a.md&name=p.png", content=PNG),
    ):
        assert (response.status_code, response.json()) == (423, held)
    refused = owner.post(f"{CORE}/checkin", json={"path": "a.md", "force": True})
    assert refused.status_code == 422
    assert owner.get(f"{CORE}/note?path=a.md").json()["lock"]["user"] == "other"


def test_a_conflict(owner: TestClient) -> None:
    """409 when the note changed, and when it exists already."""
    made = make(owner)
    take(owner)
    (core_location().root / "a.md").write_text("by hand")
    response = owner.put(
        f"{CORE}/note?path=a.md", json={"content": "two", "revision": made["revision"]}
    )
    assert response.status_code == 409
    assert owner.post(f"{CORE}/note", json={"path": "a.md"}).status_code == 409


@pytest.mark.parametrize(
    ("method", "address", "options", "status"),
    [
        ("get", f"{CORE}/note?path=none.md", {}, 404),
        ("get", f"{CORE}/image?path=none.png", {}, 404),
        ("get", "/api/core/notes/external:none/files", {}, 404),
        ("get", "/api/core/notes/profile:default/files", {}, 404),
        ("get", "/api/core/notes/other/files", {}, 404),
        ("get", "/api/profiles/nobody/notes/files", {}, 404),
        ("get", "/api/profiles/a.b/notes/files", {}, 422),
        ("get", f"{CORE}/note", {}, 422),
        ("get", f"{CORE}/note?path=../a.md", {}, 422),
        ("get", f"{CORE}/note?path=%2Fetc%2Fpasswd", {}, 422),
        ("get", f"{CORE}/image?path=..%2Fa.png", {}, 422),
        ("get", f"{CORE}/note?path=a.md&visibility=shared", {}, 422),
        ("get", f"{CORE}/note?path=a.html", {}, 415),
        ("get", f"{CORE}/image?path=a.svg", {}, 415),
        ("post", f"{CORE}/image?path=a.md&name=p.png", {"content": b"text"}, 415),
        ("post", f"{CORE}/image?path=a.md&name=p.png", {"content": PNG + b"x" * 10485760}, 413),
        ("post", f"{CORE}/note", {"json": {"path": "b.md", "content": "x" * 1048577}}, 413),
        ("post", f"{CORE}/note", {"json": {"path": "b.md", "owner": "me"}}, 422),
        ("post", f"{CORE}/note", {"json": {"path": "b.md", "content": "\ud800"}}, 422),
    ],
)
def test_each_refusal(
    owner: TestClient, method: str, address: str, options: dict, status: int
) -> None:
    """A status and a short detail, with no server path."""
    make(owner)
    take(owner)
    if "json" in options and "\ud800" in str(options["json"].get("content")):
        body = b'{"path": "b.md", "content": "\\ud800"}'
        options = {"content": body, "headers": {"Content-Type": "application/json"}}
    response = owner.request(method.upper(), address, **options)
    assert response.status_code == status, response.text[:200]
    assert str(paths.app_root()) not in response.text


@pytest.mark.parametrize("base", [CORE, "/api/profiles/default/notes"])
@pytest.mark.parametrize(("method", "route"), [("post", "note"), ("put", "note?path=a.md")])
@pytest.mark.parametrize("token", [{}, {"Authorization": "Bearer not-a-token"}])
def test_nothing_of_a_note_is_read_before_sign_in(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch, base: str, method: str, route: str, token: dict
) -> None:
    """A note's body may be megabytes, and reading it costs many times that in memory."""
    read = []
    stream = Request.stream

    async def noting(self: Request):
        read.append(self.url.path)
        async for chunk in stream(self):
            yield chunk

    monkeypatch.setattr(Request, "stream", noting)
    response = TestClient(app, base_url="http://localhost").request(
        method,
        f"{base}/{route}",
        content=b"{not json",
        headers={"Content-Type": "application/json", **token},
    )
    assert (response.status_code, read) == (401, [])


def test_a_request_far_too_large(owner: TestClient) -> None:
    """Refused before the notes see it."""
    make(owner)
    take(owner)
    response = owner.post(f"{CORE}/image?path=a.md&name=p.png", content=b"x" * (12 * 1024 * 1024))
    assert response.status_code == 413


def test_external_folders(owner: TestClient, tmp_path: Path) -> None:
    """Listed by name only, and read-only unless registered otherwise."""
    for name in ("read", "write", "gone"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "a.md").write_text(name)
    add_external("read", str(tmp_path / "read"))
    add_external("write", str(tmp_path / "write"), writeable=True)
    add_external("gone", str(tmp_path / "gone"))
    (tmp_path / "gone" / "a.md").unlink()
    (tmp_path / "gone").rmdir()

    listed = owner.get("/api/core/notes")
    assert listed.json() == {
        "locations": [
            {"id": "core", "writeable": True, "has_visibility": False},
            {"id": "external:read", "writeable": False, "has_visibility": False},
            {"id": "external:write", "writeable": True, "has_visibility": False},
        ]
    }
    base = "/api/core/notes/external:read"
    assert owner.get(f"{base}/note?path=a.md").json()["content"] == "read"
    response = owner.post(f"{base}/checkout", json={"path": "a.md"})
    assert (response.status_code, response.json()) == (
        403,
        {"detail": "external:read is read-only"},
    )
    assert owner.post(f"{base}/note", json={"path": "b.md"}).status_code == 403
    assert owner.get("/api/core/notes/external:gone/files").status_code == 404
    take(owner, base="/api/core/notes/external:write")
    for name in ("read", "write"):
        response = owner.get(f"/api/core/notes/external:{name}/files")
        assert str(tmp_path) not in response.text


def test_multitude() -> None:
    """Private notes are their writer's; only the creator takes a shared one away."""
    app = make_app("multitude")
    host, ann = signed_in(app), signed_in(app, ANN)
    assert host.get("/api/core/notes").json()["locations"][0]["has_visibility"] is True
    assert make(host, "mine.md")["visibility"] == "private"
    make(host, "ours.md", visibility="shared")

    listed = ann.get(f"{CORE}/files").json()
    assert listed["has_visibility"] is True
    assert [(n["path"], n["visibility"]) for n in listed["notes"]] == [("ours.md", "shared")]
    assert ann.get(f"{CORE}/note?path=mine.md").status_code == 404
    assert ann.get(f"{CORE}/note?path=mine.md&visibility=private").status_code == 404

    take(ann, "ours.md")
    assert ann.delete(f"{CORE}/note?path=ours.md").status_code == 403
    response = ann.post(f"{CORE}/visibility", json={"path": "ours.md", "visibility": "private"})
    assert response.status_code == 403
    ann.post(f"{CORE}/checkin", json={"path": "ours.md"})

    take(host, "ours.md")
    hidden = host.post(f"{CORE}/visibility", json={"path": "ours.md", "visibility": "private"})
    assert hidden.json()["visibility"] == "private"
    assert ann.get(f"{CORE}/files").json()["notes"] == []


def test_registered_folders_of_a_shared_app_are_the_owners(tmp_path: Path) -> None:
    """Nobody else who signs in sees one, reads it or changes it."""
    app = make_app("multitude")
    folder = tmp_path / "docs"
    folder.mkdir()
    (folder / "a.md").write_text("theirs")
    add_external("docs", str(folder), writeable=True)
    base = "/api/core/notes/{location}"
    routes = [
        (method.upper(), path)
        for path, methods in app.openapi()["paths"].items()
        if path.startswith(base)
        for method in methods
    ]
    assert len(routes) == 10

    for who in (ANN, KEY_HOLDER):
        other = signed_in(app, who)
        listed = other.get("/api/core/notes").json()["locations"]
        assert [location["id"] for location in listed] == ["core"]
        for method, path in routes:
            # A name that is registered and one that is not are refused alike.
            for name in ("docs", "none"):
                address = path.replace("{location}", f"external:{name}")
                response = other.request(method, address)
                assert (response.status_code, response.json()) == (
                    403,
                    {"detail": "Only the server's own account can see this."},
                ), (method, address)
    assert [file.name for file in folder.iterdir()] == ["a.md"]

    host = signed_in(app)
    listed = host.get("/api/core/notes").json()["locations"]
    assert [location["id"] for location in listed] == ["core", "external:docs"]
    docs = "/api/core/notes/external:docs"
    assert host.get(f"{docs}/note?path=a.md").json()["content"] == "theirs"
    take(host, base=docs)


@pytest.mark.parametrize("who", [ANN, KEY_HOLDER])
def test_registered_folders_of_solitude_are_open_to_whoever_signs_in(
    app: FastAPI, tmp_path: Path, who: Principal
) -> None:
    """It has one user, however they sign in."""
    (tmp_path / "docs").mkdir()
    add_external("docs", str(tmp_path / "docs"))
    client = signed_in(app, who)
    listed = client.get("/api/core/notes").json()["locations"]
    assert [location["id"] for location in listed] == ["core", "external:docs"]
    assert client.get("/api/core/notes/external:docs/files").status_code == 200


def test_solitude_has_no_visibility(owner: TestClient) -> None:
    """There is one user."""
    make(owner)
    take(owner)
    response = owner.post(f"{CORE}/visibility", json={"path": "a.md", "visibility": "shared"})
    assert (response.status_code, response.json()) == (
        422,
        {"detail": "notes here have no private or shared"},
    )


def test_a_broken_settings_document(owner: TestClient, tmp_path: Path) -> None:
    """The server's own fault, answered without detail."""
    config.save_config("notes", {"external": "nonsense"}, paths.CORE)
    response = owner.get("/api/core/notes")
    assert (response.status_code, response.json()) == (
        500,
        {"detail": "The server can't use its data."},
    )


def test_the_largest_note_and_a_large_picture_are_taken(owner: TestClient) -> None:
    """Their routes allow what the others don't, also for text that JSON must escape."""
    content = "\x01" * MAX_NOTE_BYTES  # six bytes each as JSON, the longest there is
    make(owner, "big.md", content)
    taken = take(owner, "big.md")
    saved = owner.put(
        f"{CORE}/note?path=big.md", json={"content": content, "revision": taken["revision"]}
    )
    assert saved.status_code == 200, saved.text
    picture = PNG + b"x" * (2 * 1024 * 1024)
    added = owner.post(f"{CORE}/image?path=big.md&name=big.png", content=picture)
    assert added.status_code == 201, added.text


@pytest.mark.parametrize("route", ["note", "checkout", "checkin", "visibility"])
def test_many_unknown_keys_are_one_problem_not_one_each(owner: TestClient, route: str) -> None:
    """Two of these routes read a large body, so each error must not cost memory."""
    body = {"path": "a.md", **{f"k{n}": 1 for n in range(1000)}}
    response = owner.post(f"{CORE}/{route}", json=body)
    assert response.status_code == 422
    assert [error["type"] for error in response.json()["detail"]] == ["value_error"]
