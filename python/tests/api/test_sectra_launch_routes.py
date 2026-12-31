"""`POST .../sectra/launch`, `POST .../sectra/validate` and `GET .../sectra/unseal`: who may be
launched as, and what the one route without a session gives away."""

import base64
import json
import logging
import time
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from fastapi import FastAPI
from typer.testing import CliRunner
from vendors.launcher_helpers import KEY_B64

from api.sectra import (
    KEY_HOLDER,
    LAUNCH_URL,
    MICROSOFT_USER,
    PASSWORD_USER,
    SECTRA,
    SET_UP,
    browser,
    enable,
    opened,
)
from api.webapp import client_of, make_app
from iamsupercb import config, profiles
from iamsupercb.fastapi.auth.principal import Principal
from iamsupercb.vendors.sectra.launcher import QUERY_NAME, LaunchRequest, secure
from solitude.cli import app as solitude

LAUNCH = f"{SECTRA}/launch"
UNSEAL = f"{SECTRA}/unseal"
VALIDATE = f"{SECTRA}/validate"
PAGE_URL = f"http://localhost{UNSEAL}"  # what the page sends as fallback_url
PATIENT = {"user_id": "u1", "patient_id": "P-123"}
OTHER_KEY_B64 = base64.b64encode(bytes(range(1, 33))).decode()
UNUSABLE = "Sealed queries can't be opened here: check this profile's Sectra settings."


@pytest.fixture(autouse=True)
def log_level() -> Iterator[None]:
    """Put the library's log level back after a command sets it."""
    library = logging.getLogger("iamsupercb")
    before = library.level
    yield
    library.setLevel(before)


def post(client, body: dict) -> object:
    """A launch written out here, since the client can't send half a surrogate pair itself."""
    headers = {"content-type": "application/json"}
    return client.post(LAUNCH, content=json.dumps(body), headers=headers)


def launched(client, **body: object) -> dict[str, str]:
    """The parameters of the URL a launch gives."""
    response = client.post(LAUNCH, json={"patient_id": "P-1", **body})
    assert response.status_code == 200, response.text
    return opened(response.json()["url"])


# --- launch ----------------------------------------------------------------------------------


def test_makes_a_url_that_opens_to_what_was_asked() -> None:
    response = browser().post(LAUNCH, json=PATIENT)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["url"].startswith(LAUNCH_URL + "?")
    parameters = opened(response.json()["url"])
    assert (parameters["pat_id"], parameters["mrn_integration_id"]) == ("P-123", "MRN_GRP")
    assert parameters["user_id"] == "u1"
    assert "acc_no" not in parameters


def test_an_accession_and_explicit_integration_ids() -> None:
    parameters = launched(
        browser(),
        accession_number="A-9",
        acc_no_integration_id="OTHER_GRP",
        mrn_integration_id="OTHER_MRN",
    )
    assert (parameters["acc_no"], parameters["acc_no_integration_id"]) == ("A-9", "OTHER_GRP")
    assert parameters["mrn_integration_id"] == "OTHER_MRN"


def test_the_command_line_and_the_route_seal_the_same_request() -> None:
    client = browser()
    result = CliRunner().invoke(
        solitude, ["vendors", "sectra", "launch", "--user-id", "u1", "--patient-id", "P-123"]
    )
    assert result.exit_code == 0, result.output
    from_cli = opened(result.stdout.strip())
    from_route = opened(client.post(LAUNCH, json=PATIENT).json()["url"])
    assert {**from_cli, "time": ""} == {**from_route, "time": ""}


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"patient_id": None}, "give a patient"),
        ({"patient_id": "a&b"}, "must not contain"),
        ({"patient_id": "a\ud800"}, "must not contain"),
        ({"user_id": "a\ud800"}, "unicode"),
    ],
)
def test_a_bad_request_says_why(changes: dict, message: str) -> None:
    client = browser()
    response = post(client, {**PATIENT, **changes})
    assert response.status_code == 422
    assert "Invalid launch request" in response.text
    assert message in response.json()["detail"]


def test_an_unknown_field_is_refused_not_dropped() -> None:
    assert browser().post(LAUNCH, json={**PATIENT, "accession": "A1"}).status_code == 422


def test_without_a_secret_or_a_url_it_says_which_setting() -> None:
    client = browser()
    body = {**PATIENT, "mrn_integration_id": "MRN_GRP"}
    enable()
    assert "launch_shared_secret" in client.post(LAUNCH, json=body).json()["detail"]
    enable(launch_shared_secret=KEY_B64)
    response = client.post(LAUNCH, json=body)
    assert response.status_code == 422
    assert "launch_url" in response.json()["detail"]


def test_the_log_names_who_asked_and_as_whom_but_not_the_patient(caplog) -> None:
    client = browser()
    with caplog.at_level(logging.INFO):
        client.post(LAUNCH, json={**PATIENT, "accession_number": "ACC-SECRET-7"})
    assert "made by os:tester for PACS user 'u1'" in caplog.text
    assert "P-123" not in caplog.text and "ACC-SECRET-7" not in caplog.text


# --- which PACS user -------------------------------------------------------------------------

NOT_THE_OWNER = [
    (PASSWORD_USER, "other"),
    (KEY_HOLDER, "laptop"),
    (MICROSOFT_USER, "ann@corp.test"),
]


@pytest.mark.parametrize("app", ["solitude", "multitude"])
@pytest.mark.parametrize(("who", "own"), NOT_THE_OWNER)
def test_a_blank_pacs_user_is_the_callers_own(app: str, who: Principal, own: str) -> None:
    client = browser(who, app)
    for body in ({}, {"user_id": None}, {"user_id": "  "}, {"user_id": f" {own} "}):
        assert launched(client, **body)["user_id"] == own


@pytest.mark.parametrize(("who", "own"), NOT_THE_OWNER)
def test_in_a_shared_app_you_launch_only_as_yourself(who: Principal, own: str) -> None:
    client = browser(who, "multitude")
    for other in ("u1", own.upper(), "Ann Smith"):
        response = client.post(LAUNCH, json={"patient_id": "P-1", "user_id": other})
        assert response.status_code == 403, response.text
        assert repr(own) in response.json()["detail"]


@pytest.mark.parametrize(("app", "who"), [("multitude", None), ("solitude", KEY_HOLDER)])
def test_an_owner_names_anyone(app: str, who: Principal | None) -> None:
    assert launched(browser(who, app), user_id=" alice ")["user_id"] == "alice"


@pytest.mark.parametrize(
    ("who", "why"),
    [
        (Principal("ed25519:abc", "ed25519", "abc"), "no label"),
        (Principal("msal:1234", "msal", "Ann", "1234"), "object ID"),
        (Principal("msal:1234", "msal", "ann@corp.test"), "object ID"),
        (Principal("sso:ann", "sso", "ann"), "no user name"),
    ],
)
def test_someone_without_a_pacs_user_is_told_why(who: Principal, why: str) -> None:
    other = browser(who, "multitude")
    for body in ({}, {"user_id": who.display}):
        response = other.post(LAUNCH, json={"patient_id": "P-1", **body})
        assert response.status_code == 403, response.text
        assert why in response.json()["detail"]
    # An owner can't be defaulted either, but can name one.
    owner = browser(who, "solitude")
    response = owner.post(LAUNCH, json={"patient_id": "P-1"})
    assert response.status_code == 422
    assert "user_id" in response.json()["detail"] and why in response.json()["detail"]
    assert launched(owner, user_id="ann")["user_id"] == "ann"


def test_a_name_that_cannot_be_a_pacs_user_is_refused_not_cleaned_up() -> None:
    client = browser(Principal("ed25519:abc", "ed25519", "Ann's laptop"), "multitude")
    response = client.post(LAUNCH, json={"patient_id": "P-1"})
    assert response.status_code == 422
    assert "user_id" in response.json()["detail"]


# --- the fallback address ---------------------------------------------------------------------


def test_a_launch_url_that_is_set_wins_over_the_fallback() -> None:
    made = browser().post(LAUNCH, json={**PATIENT, "fallback_url": PAGE_URL}).json()["url"]
    assert made.startswith(LAUNCH_URL + "?sharedSecretEncryptedUrlQuery=")
    assert PAGE_URL not in made


@pytest.mark.parametrize(
    "fallback",
    ["javascript:alert(1)", "//host/x", "https://host/x?a=1", "https://host/a b", "https://", ""]
    + ["https://host/\ud800"],
)
@pytest.mark.parametrize("launch_url", [LAUNCH_URL, ""])
def test_a_fallback_must_be_an_address_a_query_can_follow(launch_url: str, fallback: str) -> None:
    client = browser()
    enable(**{**SET_UP, "launch_url": launch_url})
    response = post(client, {**PATIENT, "fallback_url": fallback})
    assert response.status_code == 422
    assert "fallback_url" in response.json()["detail"]


# --- unseal -----------------------------------------------------------------------------------


@pytest.fixture
def anonymous() -> object:
    """A browser that has signed in to nothing, with Sectra set up."""
    web = make_app()
    enable(**SET_UP)
    return client_of(web)


def sealed(seconds_ago: float = 0, key: str = KEY_B64, **changes: str) -> str:
    """A sealed query, as `name=value`."""
    then = time.time() - seconds_ago
    values = {"user_id": "u1", "patient_id": "P-123", "mrn_integration_id": "M", **changes}
    return secure(LaunchRequest(**values).plain_text(then), key, now=then)


def test_the_pages_own_url_opens_there_without_a_session() -> None:
    client = browser()
    enable(**{**SET_UP, "launch_url": ""})
    made = client.post(LAUNCH, json={**PATIENT, "fallback_url": PAGE_URL}).json()["url"]
    assert made.startswith(PAGE_URL + "?sharedSecretEncryptedUrlQuery=")
    response = client_of(client.app).get(made)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert (body["parameters"]["pat_id"], body["parameters"]["user_id"]) == ("P-123", "u1")
    assert body["utc_kind"] is True
    sealed_at = datetime.fromisoformat(body["sealed_at"])
    assert abs(datetime.now(UTC) - sealed_at).total_seconds() < 60


def test_a_plus_typed_into_the_address_still_opens(anonymous) -> None:
    for _ in range(200):  # until the value holds a "+"
        query = sealed()
        if "%2B" in query:
            break
    else:
        pytest.fail("no sealed value held a +")
    assert anonymous.get(f"{UNSEAL}?{query.replace('%2B', '+')}").status_code == 200


@pytest.mark.parametrize("header", ["Bearer garbage", "Basic abc", "Bearer"])
def test_a_token_is_neither_needed_nor_looked_at(anonymous, header: str) -> None:
    response = anonymous.get(f"{UNSEAL}?{sealed()}", headers={"Authorization": header})
    assert response.status_code == 200


@pytest.mark.parametrize(
    ("query", "stage"),
    [
        (lambda: sealed(key=OTHER_KEY_B64), "signature"),
        (lambda: sealed(3600), "expired"),
        (lambda: f"{QUERY_NAME}=not+base64!", "encoding"),
    ],
    ids=["forged", "old", "not base64"],
)
def test_what_cannot_be_opened_names_the_stage_and_nothing_else(anonymous, query, stage) -> None:
    response = anonymous.get(f"{UNSEAL}?{query()}")
    assert response.status_code == 422
    assert response.json()["detail"].startswith(f"[{stage}]")
    assert "P-123" not in response.text and KEY_B64 not in response.text


@pytest.mark.parametrize("params", [{}, {QUERY_NAME: ""}, {QUERY_NAME: "A" * 8193}])
def test_the_parameter_is_required_and_bounded(anonymous, params: dict) -> None:
    assert anonymous.get(UNSEAL, params=params).status_code == 422


def test_only_reading_it_is_open(anonymous) -> None:
    assert anonymous.post(f"{UNSEAL}?{sealed()}").status_code == 405
    assert anonymous.post(LAUNCH, json=PATIENT).status_code == 401
    assert anonymous.get(f"{SECTRA}/settings").status_code == 401
    assert anonymous.get(f"{SECTRA}/status").status_code == 401


@pytest.mark.parametrize(
    "settings",
    [{}, {"launch_shared_secret": "not a key"}, {"launch_shared_secret": KEY_B64, "port": 0}],
    ids=["no secret", "bad secret", "bad port"],
)
def test_one_message_for_anything_wrong_on_this_side(anonymous, settings, data_home) -> None:
    config.save_config("vendor_sectra", settings)
    response = anonymous.get(f"{UNSEAL}?{sealed()}")
    assert (response.status_code, response.json()) == (422, {"detail": UNUSABLE})


def test_opening_a_query_writes_no_settings(monkeypatch) -> None:
    web = make_app()
    config.save_config("vendors", {"enabled": ["sectra"]})
    monkeypatch.setenv("IAMSUPERCB_VENDORS_SECTRA_LAUNCH_SHARED_SECRET", KEY_B64)
    assert client_of(web).get(f"{UNSEAL}?{sealed()}").status_code == 200
    assert config.config_names() == ["vendors"]


@pytest.mark.parametrize("profile", ["default", "work", "nobody", "no.such", "a%20b", "damaged"])
def test_a_profile_that_cannot_open_queries_always_answers_alike(profile: str) -> None:
    web = make_app()
    profiles.create_profile("work")
    profiles.create_profile("damaged")
    config.save_config("vendor_sectra", SET_UP)
    config.save_config("vendors", {"enabled": ["nope"]}, "damaged")
    response = client_of(web).get(f"/api/profiles/{profile}/vendors/sectra/unseal?{sealed()}")
    assert (response.status_code, response.json()) == (404, {"detail": "Not Found"})


def test_each_profile_opens_with_its_own_secret() -> None:
    web = make_app()
    profiles.create_profile("Work")
    enable(**SET_UP)
    enable("Work", launch_shared_secret=OTHER_KEY_B64)
    anonymous = client_of(web)
    work = "/api/profiles/work/vendors/sectra/unseal"
    assert anonymous.get(f"{work}?{sealed(key=OTHER_KEY_B64)}").status_code == 200
    assert anonymous.get(f"{work}?{sealed()}").json()["detail"].startswith("[signature]")


@pytest.mark.parametrize(
    ("settings", "seconds_ago", "code"),
    [
        ({}, 3600, 422),
        ({"max_age_seconds": 7200}, 3600, 200),
        ({"max_age_seconds": 10}, 30, 422),
        ({}, -30, 200),
        ({"max_skew_seconds": 5}, -30, 422),
        ({"max_skew_seconds": 7200}, -3600, 200),
    ],
)
def test_the_route_follows_the_time_limits(
    anonymous, settings: dict, seconds_ago: int, code: int
) -> None:
    enable(launch_shared_secret=KEY_B64, **settings)
    response = anonymous.get(f"{UNSEAL}?{sealed(seconds_ago)}")
    assert response.status_code == code, response.text


def test_the_unseal_log_names_the_pacs_user_but_not_the_patient(anonymous, caplog) -> None:
    with caplog.at_level(logging.INFO):
        anonymous.get(f"{UNSEAL}?{sealed(accession_number='ACC-7', acc_no_integration_id='A')}")
    assert "opened for PACS user 'u1'" in caplog.text
    ours = [record.getMessage() for record in caplog.records if record.name.startswith("iamsuper")]
    assert not [line for line in ours if "P-123" in line or "ACC-7" in line]


def test_the_routes_of_the_shared_app_are_the_same() -> None:
    web: FastAPI = make_app("multitude")
    enable(**SET_UP)
    assert client_of(web).get(f"{UNSEAL}?{sealed()}").status_code == 200


# --- validate ---------------------------------------------------------------------------------


def judged(client, query: str) -> dict:
    """What the route says of a query."""
    response = client.post(VALIDATE, json={"query": query})
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    return response.json()


def failed(body: dict) -> list[str]:
    return [check["name"] for check in body["checks"] if check["result"] == "fail"]


def test_a_url_the_launch_route_makes_is_valid() -> None:
    client = browser()
    body = judged(client, client.post(LAUNCH, json=PATIENT).json()["url"])
    assert body["valid"] is True
    assert {check["result"] for check in body["checks"]} == {"pass"}
    assert (body["parameters"]["pat_id"], body["parameters"]["user_id"]) == ("P-123", "u1")
    assert body["utc_kind"] is True
    sealed_at = datetime.fromisoformat(body["sealed_at"])
    assert abs(datetime.now(UTC) - sealed_at).total_seconds() < 60


def test_a_query_that_is_not_valid_is_answered_and_not_refused() -> None:
    client = browser()
    old = judged(client, sealed(3600))
    assert (old["valid"], old["parameters"], failed(old)) == (False, None, ["age"])
    forged = judged(client, sealed(key=OTHER_KEY_B64))
    assert (forged["valid"], failed(forged)) == (False, ["signature"])
    assert (forged["sealed_at"], forged["utc_kind"], forged["parameters"]) == (None, None, None)


def test_a_sealed_time_no_calendar_has_is_not_a_server_fault() -> None:
    body = judged(browser(), secure("user_id=u1", KEY_B64, now=3.9e11))  # around the year 14000
    assert (body["sealed_at"], body["utc_kind"]) == (None, True)
    assert "age" in failed(body)


def test_validating_follows_the_time_limits() -> None:
    client = browser()
    enable(**{**SET_UP, "max_age_seconds": 7200})
    assert judged(client, sealed(3600))["valid"] is True


@pytest.mark.parametrize("app", ["solitude", "multitude"])
def test_everyone_signed_in_may_validate(app: str) -> None:
    assert judged(browser(KEY_HOLDER, app), sealed())["valid"] is True


def test_validating_needs_a_session(anonymous) -> None:
    assert anonymous.post(VALIDATE, json={"query": sealed()}).status_code == 401


def test_validating_needs_sectra_on() -> None:
    client = browser()
    config.save_config("vendors", {"enabled": []})
    assert client.post(VALIDATE, json={"query": sealed()}).status_code == 404


def test_without_a_secret_validating_says_which_setting() -> None:
    client = browser()
    enable()
    response = client.post(VALIDATE, json={"query": sealed()})
    assert response.status_code == 422
    assert "launch_shared_secret" in response.json()["detail"]


@pytest.mark.parametrize(
    "body",
    [{}, {"query": ""}, {"query": "Q" * 8193}, {"query": "Q", "profile": "work"}],
    ids=["nothing", "empty", "too long", "unknown field"],
)
def test_what_is_validated_is_bounded_and_never_repeated(body: dict) -> None:
    response = browser().post(VALIDATE, json=body)
    assert response.status_code == 422
    assert "QQQ" not in response.text


def test_a_query_is_posted_so_that_no_address_holds_it() -> None:
    assert browser().get(VALIDATE, params={"query": sealed()}).status_code == 405


def test_the_validate_log_says_who_and_how_it_went_but_nothing_of_the_query(caplog) -> None:
    client = browser()
    query = sealed(accession_number="ACC-7", acc_no_integration_id="A")
    with caplog.at_level(logging.INFO):
        judged(client, query)
        judged(client, sealed(3600))
    assert "validated by os:tester: valid" in caplog.text
    assert "validated by os:tester: not valid" in caplog.text
    ours = [record.getMessage() for record in caplog.records if record.name.startswith("iamsuper")]
    said = "\n".join(ours)
    assert "P-123" not in said and "ACC-7" not in said and query.partition("=")[2] not in said


def test_an_accession_without_its_group_is_refused_beside_a_patient() -> None:
    client = browser()
    enable(launch_shared_secret=KEY_B64, launch_url=LAUNCH_URL, mrn_integration_id="MRN_GRP")
    response = post(client, {**PATIENT, "accession_number": "A-1"})
    assert response.status_code == 422
    assert "accession_number is given without acc_no_integration_id" in response.json()["detail"]
