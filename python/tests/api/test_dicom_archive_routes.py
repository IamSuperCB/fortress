"""The routes of a profile's DICOM archive."""

import io
import logging
import tracemalloc
import zipfile
from collections.abc import Iterator
from typing import Any

import pytest
from dicom.datasets import instance, uids
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydicom.dataset import Dataset

from api.webapp import client_of, make_app, signed_in
from iamsupercb import paths, profiles
from iamsupercb.dicom.repo.factory import LazyArchive, archive_dir, archive_of
from iamsupercb.fastapi.auth.principal import Principal

BASE = "/api/profiles/research/dicom/archive"
STUDY = f"{BASE}/studies/1.2.3"
SERIES = f"{STUDY}/series/1.2.3.1"
ONE = f"{BASE}/instances/1.2.3.1.1"
TRANSFER = f"{BASE}/transfer"
SEARCH = f"{BASE}/studies/search"
ALL = ["1.2.3.1.1", "1.2.3.1.2", "1.2.3.2.1", "2.2.2.2.2"]
ROUTES = [
    ("POST", SEARCH),
    ("GET", STUDY),
    ("GET", SERIES),
    ("GET", f"{STUDY}/zip"),
    ("GET", f"{SERIES}/zip"),
    ("GET", ONE),
    ("GET", f"{ONE}/tags"),
    ("GET", f"{ONE}/image"),
    ("GET", f"{ONE}/file"),
    ("DELETE", STUDY),
    ("DELETE", SERIES),
    ("DELETE", ONE),
    ("POST", TRANSFER),
]


@pytest.fixture(autouse=True)
def log_level() -> Iterator[None]:
    """Put the library's level back."""
    library = logging.getLogger("iamsupercb")
    before = library.level
    yield
    library.setLevel(before)


@pytest.fixture
def archive(app: FastAPI) -> LazyArchive:
    """Two studies in the profile `research`, and an empty profile `other`."""
    profiles.create_profile("research")
    profiles.create_profile("other")
    archive = archive_of("research")
    archive.store(instance())
    archive.store(instance("1.2.3.1.2", InstanceNumber=2))
    archive.store(instance("1.2.3.2.1", series="1.2.3.2"))
    archive.store(
        instance(
            "2.2.2.2.2",
            "2.2",
            "2.2.2",
            PatientID="TEST-2",
            PatientName="Other^Person",
            AccessionNumber="ACC-2",
        )
    )
    return archive


@pytest.fixture
def owner(app: FastAPI, archive: LazyArchive) -> Iterator[TestClient]:
    """A signed-in browser."""
    with signed_in(app) as client:
        yield client


def held(profile: str = "research") -> list[str]:
    """The instances a profile's archive holds."""
    return uids(archive_of(profile).find(Dataset()))


def answered(response: Any, code: int = 200) -> Any:
    """The body of a response with the status expected."""
    assert response.status_code == code, response.text
    return response.json()


def test_the_lists(owner: TestClient) -> None:
    """Studies, the series of one and the instances of a series."""
    found = answered(owner.post(SEARCH, json={}))
    assert [(each["study_uid"], each["instances"]) for each in found["studies"]] == [
        ("2.2", 1),
        ("1.2.3", 3),
    ]
    assert found["left_out"] == 0
    study = answered(owner.get(STUDY))
    assert [each["series_uid"] for each in study["series"]] == ["1.2.3.1", "1.2.3.2"]
    series = answered(owner.get(SERIES))
    assert [each["instance_uid"] for each in series["instances"]] == ["1.2.3.1.2", "1.2.3.1.1"]
    assert owner.post(SEARCH, json={}).headers["cache-control"] == "no-store"


def test_a_sorted_page_of_each_list(owner: TestClient) -> None:
    """With what is typed in the body."""
    body = {"sort": "patient_name", "descending": False, "page": 2, "size": 1}
    found = answered(owner.post(SEARCH, json=body))
    assert [each["study_uid"] for each in found["studies"]] == ["1.2.3"]
    assert (found["total"], found["all"], found["page"]) == (2, 2, 2)
    found = answered(owner.post(SEARCH, json={"patient_name": "other", "patient_id": "test-2"}))
    assert [each["study_uid"] for each in found["studies"]] == ["2.2"]
    assert (found["total"], found["all"]) == (1, 2)
    found = answered(owner.post(SEARCH, json={"accession_number": "acc-"}))
    assert [each["accession_number"] for each in found["studies"]] == ["ACC-2"]
    # The study with no accession number is last, this way round too.
    for descending in (False, True):
        body = {"sort": "accession_number", "descending": descending}
        found = answered(owner.post(SEARCH, json=body))
        assert [each["study_uid"] for each in found["studies"]] == ["2.2", "1.2.3"]
    study = answered(owner.get(f"{STUDY}?sort=instances&descending=false&size=1"))
    assert [each["series_uid"] for each in study["series"]] == ["1.2.3.2"]
    assert (study["total"], study["page"], study["study"]["instances"]) == (2, 1, 3)
    series = answered(owner.get(f"{SERIES}?sort=number&descending=true&page=5&size=1"))
    # The one with no number is last, this way round too.
    assert [each["instance_uid"] for each in series["instances"]] == ["1.2.3.1.1"]
    assert (series["total"], series["page"]) == (2, 2)
    tags = answered(owner.get(f"{ONE}/tags?sort=name&size=3&page=2"))
    assert len(tags["lines"]) == 3
    assert (tags["page"], tags["total"] > 6) == (2, True)


@pytest.mark.parametrize(
    "refused",
    [{"sort": "file"}, {"page": 0}, {"size": 0}, {"size": 201}, {"order": "up"}],
)
def test_what_a_list_refuses(owner: TestClient, refused: dict[str, object]) -> None:
    """A column it has not, and a page there can't be."""
    answered(owner.post(SEARCH, json=refused), 422)
    for address in (STUDY, SERIES, f"{ONE}/tags"):
        answered(owner.get(address, params=refused), 422)


def test_a_search_is_not_taken_from_the_address(owner: TestClient) -> None:
    """Where logs would keep a patient's name."""
    answered(owner.get(f"{STUDY}?patient_name=Test"), 422)
    answered(owner.post(SEARCH, json={"patient_name": "x" * 201}), 422)


@pytest.mark.parametrize(
    "address", [f"{BASE}/studies/9.9", f"{STUDY}/series/9.9", f"{BASE}/instances/9.9"]
)
def test_what_is_not_there(owner: TestClient, address: str) -> None:
    """A `404` that says so."""
    assert "there is no such" in answered(owner.get(address), 404)["detail"]
    assert "there is no such" in answered(owner.delete(address), 404)["detail"]
    tags = f"{BASE}/instances/9.9/tags"
    assert "there is no such" in answered(owner.get(tags), 404)["detail"]
    assert held() == ALL


def test_a_profile_without_an_archive(owner: TestClient) -> None:
    """It is empty, and looking makes nothing."""
    other = "/api/profiles/other/dicom/archive"
    empty = {"studies": [], "total": 0, "all": 0, "page": 1, "left_out": 0}
    assert answered(owner.post(f"{other}/studies/search", json={})) == empty
    assert "no such study" in answered(owner.get(f"{other}/studies/1.2.3"), 404)["detail"]
    assert "no such instance" in answered(owner.get(f"{other}/instances/1.2.3"), 404)["detail"]
    assert not archive_dir("other").parent.exists()


@pytest.mark.parametrize(("method", "address"), ROUTES)
def test_no_session(app: FastAPI, archive: LazyArchive, method: str, address: str) -> None:
    """Nothing without one."""
    with client_of(app) as client:
        assert client.request(method, address).status_code == 401
    assert held() == ALL


@pytest.mark.parametrize(
    "who",
    [Principal("ed25519:abc", "ed25519", "laptop"), Principal("msal:1", "msal", "Ann")],
    ids=["a key", "Microsoft"],
)
def test_only_the_servers_account_in_a_shared_app(who: Principal) -> None:
    """DICOM has no users, so a good session is not enough."""
    app = make_app("multitude")
    profiles.create_profile("research")
    archive_of("research").store(instance())
    with signed_in(app, who) as client:
        for method, address in ROUTES:
            body = {"destination": "default", "study_uid": "1.2.3"} if address == TRANSFER else {}
            refused = answered(client.request(method, address, json=body), 403)
            assert "server's own account" in refused["detail"], address
    assert held() == ["1.2.3.1.1"]


@pytest.mark.parametrize(("name", "code"), [("nobody", 404), ("no.such", 422)])
def test_an_unknown_profile(owner: TestClient, name: str, code: int) -> None:
    """Named in the address, or as where to send."""
    answered(owner.post(f"/api/profiles/{name}/dicom/archive/studies/search", json={}), code)
    answered(owner.post(TRANSFER, json={"destination": name, "study_uid": "1.2.3"}), code)


@pytest.mark.parametrize("wildcard", ["*", "%3F", "1.*", "1.2.%3F"])
def test_a_wildcard_names_nothing(owner: TestClient, wildcard: str) -> None:
    """Not to look, and never to delete or move."""
    for method, address in [
        ("GET", f"{BASE}/studies/{wildcard}"),
        ("GET", f"{BASE}/studies/{wildcard}/zip"),
        ("GET", f"{BASE}/instances/{wildcard}/tags"),
        ("DELETE", f"{BASE}/studies/{wildcard}"),
        ("DELETE", f"{STUDY}/series/{wildcard}"),
        ("DELETE", f"{BASE}/instances/{wildcard}"),
    ]:
        answered(owner.request(method, address), 422)
    value = wildcard.replace("%3F", "?")
    for body in ({"study_uid": value}, {"study_uid": "1.2.3", "series_uid": value}):
        answered(owner.post(TRANSFER, json=body | {"destination": "other", "move": True}), 422)
    assert held() == ALL
    assert held("other") == []


@pytest.mark.parametrize(
    ("address", "left"),
    [
        (STUDY, ["2.2.2.2.2"]),
        (SERIES, ["1.2.3.2.1", "2.2.2.2.2"]),
        (ONE, ["1.2.3.1.2", "1.2.3.2.1", "2.2.2.2.2"]),
    ],
)
def test_deleting(owner: TestClient, address: str, left: list[str]) -> None:
    """Only what was named."""
    assert answered(owner.delete(address)) == {"removed": 4 - len(left), "failed": 0}
    assert held() == left
    answered(owner.get(address), 404)


@pytest.mark.parametrize("move", [False, True])
def test_copying_and_moving(owner: TestClient, move: bool) -> None:
    """A series, then its study."""
    body = {"destination": "other", "study_uid": "1.2.3", "series_uid": "1.2.3.1", "move": move}
    assert answered(owner.post(TRANSFER, json=body)) == {
        "copied": 2,
        "skipped": 0,
        "failed": 0,
        "removed": 2 if move else 0,
    }
    assert held("other") == ["1.2.3.1.1", "1.2.3.1.2"]
    assert held() == (["1.2.3.2.1", "2.2.2.2.2"] if move else ALL)
    body = {"destination": "other", "study_uid": "1.2.3", "move": move}
    done = answered(owner.post(TRANSFER, json=body))
    assert (done["copied"], done["skipped"]) == ((1, 0) if move else (1, 2))
    assert held("other") == ["1.2.3.1.1", "1.2.3.1.2", "1.2.3.2.1"]


def test_replacing_what_is_there(owner: TestClient) -> None:
    """Only when asked to."""
    body = {"destination": "other", "study_uid": "1.2.3"}
    answered(owner.post(TRANSFER, json=body))
    assert answered(owner.post(TRANSFER, json=body))["skipped"] == 3
    assert answered(owner.post(TRANSFER, json=body | {"overwrite": True}))["copied"] == 3


def test_what_cannot_be_sent(owner: TestClient) -> None:
    """To itself, or what is not there."""
    body = {"destination": "research", "study_uid": "1.2.3", "move": True}
    assert "same archive" in answered(owner.post(TRANSFER, json=body), 409)["detail"]
    body = {"destination": "other", "study_uid": "9.9"}
    assert "nothing there" in answered(owner.post(TRANSFER, json=body), 404)["detail"]
    answered(owner.post(TRANSFER, json={"destination": "other"}), 422)
    answered(owner.post(TRANSFER, json=body | {"patient_id": "*"}), 422)
    assert held() == ALL


def test_an_instance(owner: TestClient) -> None:
    """Its elements and its picture."""
    assert answered(owner.get(ONE)) == {"frames": 1}
    found = answered(owner.get(f"{ONE}/tags?size=200"))
    assert {"Patient ID": "TEST-1"}.items() <= {
        each["name"]: each["value"] for each in found["lines"]
    }.items()
    response = owner.get(f"{ONE}/image")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.headers["cache-control"] == "private, no-store"
    assert response.content.startswith(b"\x89PNG")
    assert "no frame 1" in answered(owner.get(f"{ONE}/image?frame=1"), 422)["detail"]
    answered(owner.get(f"{ONE}/image?frame=-1"), 422)


def test_what_cannot_be_drawn(owner: TestClient, archive: LazyArchive) -> None:
    """No image, or a broken file."""
    plain = instance("5.5")
    del plain.Rows, plain.Columns, plain.PixelData
    archive.store(plain)
    assert answered(owner.get(f"{BASE}/instances/5.5"))["frames"] == 0
    assert "no image" in answered(owner.get(f"{BASE}/instances/5.5/image"), 422)["detail"]
    next(archive.root.rglob("5.5.dcm")).write_bytes(b"not a DICOM file")
    for part in ("", "/image", "/tags"):
        address = f"{BASE}/instances/5.5{part}"
        assert "can't be read" in answered(owner.get(address), 422)["detail"]


def test_a_download_is_sent_a_piece_at_a_time(
    app: FastAPI, owner: TestClient, archive: LazyArchive
) -> None:
    """An instance can be hundreds of megabytes, which are not held to be sent."""
    large = instance("7.7")
    large.PixelData = bytes(3 * 1024 * 1024 + 7)
    archive.store(large)
    sizes: list[int] = []

    async def measured(scope, receive, send):
        async def noted(message):
            if message["type"] == "http.response.body":
                sizes.append(len(message.get("body", b"")))
            await send(message)

        await app(scope, receive, noted)

    client = client_of(measured)
    client.headers["Authorization"] = owner.headers["Authorization"]
    response = client.get(f"{BASE}/instances/7.7/file")
    kept = next(archive.root.rglob("7.7.dcm")).read_bytes()
    assert response.content == kept
    assert response.headers["content-length"] == str(len(kept))
    assert len([size for size in sizes if size]) == 4 and max(sizes) == 1024 * 1024


def test_a_frame_is_drawn_without_the_whole_file(owner: TestClient, archive: LazyArchive) -> None:
    """A file can hold hundreds of frames."""
    pytest.importorskip("numpy")
    archive.store(instance("6.6", frames=64, rows=256, columns=256))
    image = f"{BASE}/instances/6.6/image"
    assert owner.get(image).status_code == 200  # what is imported and made once
    size = next(archive.root.rglob("6.6.dcm")).stat().st_size
    tracemalloc.start()
    try:
        response = owner.get(f"{image}?frame=5")
        _, most = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert response.status_code == 200 and most < size / 2


def test_downloading_an_instance(owner: TestClient, archive: LazyArchive) -> None:
    """The file as it is kept, named by its UID."""
    response = owner.get(f"{ONE}/file")
    assert response.content == next(archive.root.rglob("1.2.3.1.1.dcm")).read_bytes()
    assert response.headers["content-type"] == "application/dicom"
    assert response.headers["content-disposition"] == 'attachment; filename="1.2.3.1.1.dcm"'
    assert response.headers["cache-control"] == "private, no-store"


@pytest.mark.parametrize(
    ("address", "name", "files"), [(STUDY, "1.2.3", 3), (SERIES, "1.2.3.1", 2)]
)
def test_downloading_a_zip(owner: TestClient, address: str, name: str, files: int) -> None:
    """Every file of a study or a series."""
    response = owner.get(f"{address}/zip")
    assert response.headers["content-type"] == "application/zip"
    assert response.headers["content-disposition"] == f'attachment; filename="{name}.zip"'
    assert response.headers["cache-control"] == "private, no-store"
    with zipfile.ZipFile(io.BytesIO(response.content)) as found:
        assert found.testzip() is None
        assert len(found.namelist()) == files


def test_nothing_of_a_patient_is_logged(
    owner: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    """Who did what to how many, and no more."""
    with caplog.at_level(logging.DEBUG, logger="iamsupercb"):
        typed = {"patient_name": "Test^Patient", "patient_id": "TEST-1"}
        owner.post(SEARCH, json=typed | {"accession_number": "ACC-2"})
        owner.get(ONE)
        owner.get(f"{ONE}/tags")
        owner.post(TRANSFER, json={"destination": "other", "study_uid": "1.2.3", "move": True})
        owner.delete(f"{BASE}/studies/2.2")
    ours = "\n".join(
        record.getMessage() for record in caplog.records if record.name.startswith("iamsupercb")
    )
    assert "profile 'research': moved to 'other'" in ours
    assert "profile 'research': 1 instance(s) deleted" in ours
    secrets = ("Test^Patient", "Other^Person", "TEST-1", "TEST-2", "ACC-2")
    for secret in (*secrets, str(paths.profiles_root())):
        assert secret not in ours
