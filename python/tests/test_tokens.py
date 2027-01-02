"""Tokens and the short-lived stores."""

import json
import stat
from pathlib import Path

import jwt
import pytest

from iamsupercb.errors import StorageError
from iamsupercb.fastapi.auth.principal import Principal
from iamsupercb.fastapi.auth.stores import ExpiringStore, SpentTokens
from iamsupercb.fastapi.auth.tokens import TokenError, TokenService

SECRET = "s" * 64
ANN = Principal("os:ann", "os_user", "ann")


class Clock:
    """A time the test sets."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> Clock:
    """A settable time."""
    return Clock()


def service(tmp_path: Path, clock: Clock, **changes: object) -> TokenService:
    """A token service with short lifetimes."""
    values = {
        "secret": SECRET,
        "algorithm": "HS256",
        "issuer": "iamsupercb:testapp",
        "access_seconds": 10,
        "refresh_seconds": 100,
        "session_seconds": 1000,
        "spent": SpentTokens(tmp_path / "spent" / "tokens.json", clock),
        "clock": clock,
    }
    return TokenService(**(values | changes))


def test_each_token_lasts_as_long_as_it_should(tmp_path: Path, clock: Clock) -> None:
    """An expired token is refused."""
    tokens = service(tmp_path, clock)
    pair = tokens.issue_pair(ANN)
    assert tokens.decode(pair.access_token, "access").principal == ANN
    clock.now += 10
    with pytest.raises(TokenError):
        tokens.decode(pair.access_token, "access")
    tokens.decode(pair.refresh_token, "refresh")
    clock.now += 90
    with pytest.raises(TokenError):
        tokens.decode(pair.refresh_token, "refresh")


@pytest.mark.parametrize(
    "changes",
    [{"secret": "t" * 64}, {"issuer": "iamsupercb:other"}, {"algorithm": "HS512"}],
)
def test_a_token_from_somewhere_else(tmp_path: Path, clock: Clock, changes: dict) -> None:
    """Another secret, app or algorithm is refused."""
    token = service(tmp_path, clock, **changes).issue_pair(ANN).access_token
    with pytest.raises(TokenError):
        service(tmp_path, clock).decode(token, "access")


def test_tokens_that_are_forged(tmp_path: Path, clock: Clock) -> None:
    """Unsigned, altered, incomplete and unreadable ones are refused."""
    tokens = service(tmp_path, clock)
    claims = jwt.decode(
        tokens.issue_pair(ANN).access_token, SECRET, algorithms=["HS256"], options={"verify_exp": 0}
    )
    header, _, signature = tokens.issue_pair(ANN).access_token.split(".")
    other = tokens.issue_pair(Principal("os:eve", "os_user", "eve")).access_token.split(".")[1]
    for forged in (
        jwt.encode(claims, "", algorithm="none"),
        f"{header}.{other}.{signature}",
        jwt.encode({k: v for k, v in claims.items() if k != "exp"}, SECRET, algorithm="HS256"),
        "",
        "a.b.c",
    ):
        with pytest.raises(TokenError):
            tokens.decode(forged, "access")


def still_in(person: Principal) -> bool:
    """Everyone is let in."""
    return True


def test_a_used_refresh_token_that_comes_back_ends_the_sign_in(
    tmp_path: Path, clock: Clock, caplog: pytest.LogCaptureFixture
) -> None:
    """Whoever traded it first may not be who it was made for, so neither goes on."""
    tokens = service(tmp_path, clock)
    stolen = tokens.issue_pair(ANN).refresh_token
    elsewhere = tokens.issue_pair(ANN).refresh_token
    thief = tokens.refresh(stolen, still_in).refresh_token
    thief = tokens.refresh(thief, still_in).refresh_token
    with pytest.raises(TokenError):
        tokens.refresh(stolen, still_in)
    with pytest.raises(TokenError):
        tokens.refresh(thief, still_in)
    # Her other sign-in is none the worse.
    assert tokens.refresh(elsewhere, still_in)
    assert "a used refresh token came back: ended that sign-in of os:ann" in caplog.text


def test_a_used_token_is_no_good_at_the_moment_it_expires(tmp_path: Path, clock: Clock) -> None:
    """The record of its use is dropped then, just after it passed the check of its time."""
    later = Clock()
    spent = SpentTokens(tmp_path / "spent" / "tokens.json", later)
    tokens = service(tmp_path, clock, spent=spent)
    token = tokens.issue_pair(ANN).refresh_token
    assert tokens.refresh(token, still_in)
    clock.now += 99.9
    later.now = clock.now + 0.1
    with pytest.raises(TokenError):
        tokens.refresh(token, still_in)


def test_signing_out_with_an_earlier_token_ends_the_sign_in(tmp_path: Path, clock: Clock) -> None:
    """Even one that has expired: a later one may not have."""
    tokens = service(tmp_path, clock)
    first = tokens.issue_pair(ANN).refresh_token
    clock.now += 90
    later = tokens.refresh(first, still_in).refresh_token
    clock.now += 20  # the first has expired, the later one has not
    with pytest.raises(TokenError):
        tokens.decode(first, "refresh")
    tokens.revoke(first)
    with pytest.raises(TokenError):
        tokens.refresh(later, still_in)


def test_a_sign_in_can_be_renewed_only_so_long(tmp_path: Path, clock: Clock) -> None:
    """However often, and no token outlives it."""
    tokens = service(tmp_path, clock, session_seconds=150)
    pair = tokens.issue_pair(ANN)
    for _ in range(2):
        clock.now += 70
        pair = tokens.refresh(pair.refresh_token, still_in)
    assert pair.expires_in == 10
    clock.now += 7
    pair = tokens.refresh(pair.refresh_token, still_in)
    assert pair.expires_in == 3
    assert tokens.decode(pair.access_token, "access").expires == 1150
    clock.now += 3
    for token, kind in ((pair.access_token, "access"), (pair.refresh_token, "refresh")):
        with pytest.raises(TokenError):
            tokens.decode(token, kind)


def test_a_shorter_limit_applies_to_sign_ins_already_made(tmp_path: Path, clock: Clock) -> None:
    """The setting as it is now counts, not as it was."""
    token = service(tmp_path, clock).issue_pair(ANN).refresh_token
    clock.now += 50
    with pytest.raises(TokenError):
        service(tmp_path, clock, session_seconds=50).refresh(token, still_in)


@pytest.mark.parametrize("claim", ["sid", "auth_time"])
def test_a_token_that_names_no_sign_in(tmp_path: Path, clock: Clock, claim: str) -> None:
    """As those made before sign-ins were numbered: everyone signs in once more."""
    tokens = service(tmp_path, clock)
    claims = jwt.decode(
        tokens.issue_pair(ANN).refresh_token,
        SECRET,
        algorithms=["HS256"],
        options={"verify_exp": 0},
    )
    del claims[claim]
    with pytest.raises(TokenError):
        tokens.refresh(jwt.encode(claims, SECRET, algorithm="HS256"), still_in)


def test_used_ids_are_kept_privately_until_they_expire(tmp_path: Path, clock: Clock) -> None:
    """The record does not grow for ever."""
    path = tmp_path / "spent" / "tokens.json"
    spent = SpentTokens(path, clock)
    assert spent.spend("one", clock.now + 5, "first", clock.now + 50, "ann") is True
    assert spent.spend("one", clock.now + 5, "first", clock.now + 50, "ann") is False
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    clock.now += 6
    assert spent.spend("two", clock.now + 5, "second", clock.now + 50, "ann") is True
    # An ended sign-in is remembered for as long as any token of it could be renewed.
    assert list(json.loads(path.read_text())) == ["ended:first", "two"]
    clock.now += 50
    spent.end("third", clock.now + 50)
    assert list(json.loads(path.read_text())) == ["ended:third"]


def test_an_unreadable_record_refuses(tmp_path: Path) -> None:
    """Forgetting would let a used token work again."""
    path = tmp_path / "tokens.json"
    path.write_text("{")
    with pytest.raises(StorageError, match="can't be read"):
        SpentTokens(path).spend("one", 2**40, "first", 2**40, "ann")
    assert path.read_text() == "{"


def test_a_value_is_taken_once_and_expires(clock: Clock) -> None:
    """Late or second takers get nothing."""
    store: ExpiringStore[str] = ExpiringStore(clock=clock)
    store.put("a", "x", 5)
    store.put("b", "y", 5)
    assert store.take("a") == "x"
    assert store.take("a") is None
    clock.now += 5
    assert store.take("b") is None


def test_the_store_is_bounded(clock: Clock) -> None:
    """Asking for challenges again and again can't use up the memory."""
    store: ExpiringStore[int] = ExpiringStore(capacity=3, clock=clock)
    for number in range(10):
        store.put(str(number), number, 60)
    assert len(store) == 3
    assert store.take("0") is None
    assert store.take("9") == 9
    clock.now += 61
    store.put("new", 1, 60)
    assert len(store) == 1


def test_the_store_is_bounded_for_each_owner_and_in_all(clock: Clock) -> None:
    """A flood ends the sender's own first; from many senders it is still bounded."""
    store: ExpiringStore[int] = ExpiringStore(capacity=3, clock=clock)
    store.put("mine", 0, 60, "a")
    for number in range(10):
        store.put(f"flood{number}", number, 60, "b")
    assert len(store) == 4
    assert store.take("mine") == 0
    for owner in range(20):
        for number in range(3):
            store.put(f"{owner}-{number}", number, 60, f"owner{owner}")
    assert len(store) == 30
