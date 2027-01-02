"""Turns with a system that is called: one at a time, a few waiting, none for long."""

import threading
import time
from collections.abc import Iterator

import pytest

from iamsupercb import turns

HUB = ("hub.test", 1)


class Busy(Exception):
    """What a caller makes of a hub that is busy."""


def busy() -> Busy:
    return Busy("busy")


def soon(found, within: float = 3) -> bool:
    """Whether something becomes true."""
    deadline = time.monotonic() + within
    while not found():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.01)
    return True


@pytest.fixture
def held() -> Iterator[threading.Event]:
    """Another thread has the hub until the event is set."""
    has_it, release = threading.Event(), threading.Event()

    def hold() -> None:
        with turns.turn(HUB, 5, busy):
            has_it.set()
            release.wait(5)

    holder = threading.Thread(target=hold)
    holder.start()
    assert has_it.wait(5)
    yield release
    release.set()
    holder.join(5)


def asking(outcomes: list[str]) -> threading.Thread:
    """Another thread that waits for the hub, and says how that went."""

    def ask() -> None:
        try:
            with turns.turn(HUB, 5, busy):
                outcomes.append("had it")
        except Busy:
            outcomes.append("busy")

    thread = threading.Thread(target=ask)
    thread.start()
    return thread


def test_a_few_wait_and_one_more_is_refused_at_once(
    held: threading.Event, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(turns, "MAX_WAITING", 2)
    outcomes: list[str] = []
    waiting = [asking(outcomes) for _ in range(2)]
    assert soon(lambda: turns._waiting[HUB] == 2)
    began = time.monotonic()
    with pytest.raises(Busy), turns.turn(HUB, 5, busy):
        pytest.fail("another has it")
    assert time.monotonic() - began < 1
    held.set()
    for each in waiting:
        each.join(5)
    assert outcomes == ["had it", "had it"]


def test_one_that_waits_gives_up_in_time(held: threading.Event) -> None:
    began = time.monotonic()
    with pytest.raises(Busy), turns.turn(HUB, 0.2, busy):
        pytest.fail("another has it")
    assert 0.2 <= time.monotonic() - began < 2
    assert turns._waiting[HUB] == 0
    held.set()
    with turns.turn(HUB, 5, busy):
        pass


def test_a_failure_gives_the_turn_back() -> None:
    with pytest.raises(ValueError), turns.turn(HUB, 1, busy):
        raise ValueError
    with turns.turn(HUB, 0.1, busy):
        pass


def test_another_hub_is_not_waited_for(held: threading.Event) -> None:
    with turns.turn(("other.test", 1), 0.1, busy):
        pass
