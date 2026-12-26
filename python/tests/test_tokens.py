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


def test_used_ids_are_kept_privately_until_they_expire(tmp_path: Path, clock: Clock) -> None:
    """The record does not grow for ever."""
    path = tmp_path / "spent" / "tokens.json"
    spent = SpentTokens(path, clock)
    assert spent.spend("one", clock.now + 5) is True
    assert spent.spend("one", clock.now + 5) is False
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    clock.now += 6
    assert spent.spend("two", clock.now + 5) is True
    assert list(json.loads(path.read_text())) == ["two"]


def test_an_unreadable_record_refuses(tmp_path: Path) -> None:
    """Forgetting would let a used token work again."""
    path = tmp_path / "tokens.json"
    path.write_text("{")
    with pytest.raises(StorageError, match="can't be read"):
        SpentTokens(path).spend("one", 2**40)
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
