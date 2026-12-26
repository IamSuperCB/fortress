"""The listener as a server holds it: following the document and reporting."""

import logging
import socket
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from dicom.datasets import instance
from dicom.network import associate, free_port, refusal, storing
from dicom.test_tls import certificate
from iamsupercb import config, paths, profiles
from iamsupercb.dicom.scp import ae_titles
from iamsupercb.dicom.scp.service import ScpService, ScpState
from iamsupercb.dicom.scp.settings import load_scp_settings


@pytest.fixture
def port(app_root: Path) -> int:
    """A free port, set for a listener that is on and lets `CT1` call."""
    number = free_port()
    ae_titles.change_settings(port=number, enabled=True, timeout=5)
    ae_titles.add_callers("TESTAPP", [{"ae_title": "CT1"}])
    return number


@pytest.fixture
def service() -> Iterator[ScpService]:
    """A service, stopped afterwards."""
    made = ScpService()
    yield made
    made.stop()


def listening(port: int) -> bool:
    """Whether something accepts connections there."""
    with socket.socket() as probe:
        return probe.connect_ex(("127.0.0.1", port)) == 0


def until(condition: Callable[[], Any]) -> None:
    """Wait for another thread to catch up."""
    deadline = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < deadline, "it did not happen"
        time.sleep(0.02)


def test_off_until_asked(
    app_root: Path, service: ScpService, caplog: pytest.LogCaptureFixture
) -> None:
    """Nothing listens."""
    caplog.set_level(logging.INFO, "iamsupercb")
    number = free_port()
    ae_titles.change_settings(port=number)
    service.start()
    found = service.status()
    assert (found.state, found.enabled, found.started_at) == (ScpState.DISABLED, False, None)
    assert not listening(number)
    service.refresh()
    service.refresh(force=True)
    assert caplog.text.count("DICOM SCP is off") == 1


def test_turned_on_later(port: int, service: ScpService) -> None:
    """A refresh starts it."""
    ae_titles.set_enabled(False)
    service.start()
    ae_titles.set_enabled(True)
    service.refresh()
    assert service.status().state == ScpState.RUNNING and listening(port)
    ae_titles.set_enabled(False)
    service.refresh()
    ae_titles.set_enabled(True)
    service.refresh()
    assert listening(port)


def test_running(port: int, service: ScpService, caplog: pytest.LogCaptureFixture) -> None:
    """It says where, and counts what arrives."""
    caplog.set_level(logging.INFO, "iamsupercb")
    service.start()
    assert f"DICOM SCP listening on 127.0.0.1:{port} for TESTAPP -> default" in caplog.text
    found = service.status()
    assert (found.state, found.host, found.port, found.tls) == (
        ScpState.RUNNING,
        "127.0.0.1",
        port,
        False,
    )
    assert found.started_at and found.detail is None
    [title] = found.ae_titles
    assert (title.problem, title.received, title.last_activity) == (None, 0, None)
    storing(port, instance(), instance("1.2.3.1.2"))
    [title] = service.status().ae_titles
    assert title.received == 2 and title.last_activity


def test_no_ae_titles(port: int, service: ScpService, caplog: pytest.LogCaptureFixture) -> None:
    """On, and nothing to serve."""
    ae_titles.remove_ae_title("TESTAPP")
    service.start()
    assert service.status().state == ScpState.NO_AE_TITLES
    assert "DICOM SCP is on but has no AE title, so it does not listen" in caplog.text
    assert not listening(port)


def test_a_port_in_use(port: int, service: ScpService, caplog: pytest.LogCaptureFixture) -> None:
    """Failed, with a reason that names no path, until the settings change."""
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", port))
        taken.listen()
        service.start()
        found = service.status()
        assert found.state == ScpState.FAILED
        assert found.detail.startswith(f"can't listen on 127.0.0.1:{port}: ")
        assert str(paths.app_root()) not in caplog.text
        assert "The DICOM SCP did not start: can't listen" in caplog.text
    other = free_port()
    ae_titles.change_settings(port=other)
    service.refresh()
    assert service.status().state == ScpState.RUNNING
    assert listening(other)


def test_tls_files_that_can_not_be_loaded(port: int, service: ScpService, tmp_path: Path) -> None:
    """No path is told."""
    ae_titles.change_settings(tls_certfile=str(tmp_path / "no.pem"))
    service.start()
    found = service.status()
    assert (found.state, found.tls) == (ScpState.FAILED, True)
    assert str(tmp_path) not in found.detail
    assert not listening(port)


def test_an_invalid_document_stops_it(port: int, service: ScpService) -> None:
    """What was meant can't be told, so nobody is let in."""
    service.start()
    association = associate(port)
    good = config.load_config("dicom_scp", paths.CORE)
    config.save_config("dicom_scp", good | {"prot": 1}, paths.CORE)
    service.refresh()
    found = service.status()
    assert found.state == ScpState.FAILED
    assert found.detail == "config document dicom_scp is invalid: prot"
    assert not listening(port)
    until(lambda: not association.is_established)
    config.save_config("dicom_scp", good, paths.CORE)
    service.refresh()
    assert service.status().state == ScpState.RUNNING


def test_ae_title_changes_need_no_restart(port: int, service: ScpService) -> None:
    """The next association gets them; an open one keeps its terms and is counted."""
    service.start()
    started = service.status().started_at
    association = associate(port)
    until(lambda: service.status().active_associations == 1)
    assert service.status().outdated_associations == 0

    ae_titles.remove_callers("TESTAPP", [{"ae_title": "CT1"}])
    ae_titles.add_callers("TESTAPP", [{"ae_title": "CT2"}])
    service.refresh()
    found = service.status()
    assert (found.started_at, found.outdated_associations) == (started, 1)
    assert association.send_c_echo().Status == 0
    assert refusal(associate(port)) == "Calling AE title not recognised"
    second = associate(port, calling="CT2")
    assert second.is_established
    until(lambda: service.status().active_associations == 2)
    assert service.status().outdated_associations == 1
    second.release()
    association.release()
    until(lambda: service.status().active_associations == 0)


def test_a_new_port_restarts_it(port: int, service: ScpService) -> None:
    """Open associations are left to finish."""
    service.start()
    association = associate(port)
    other = free_port()
    ae_titles.change_settings(port=other)
    service.refresh()
    assert listening(other) and not listening(port)
    assert association.send_c_echo().Status == 0
    found = service.status()
    assert (found.active_associations, found.outdated_associations) == (1, 1)
    association.release()


def test_a_renewed_certificate_restarts_it(port: int, service: ScpService, tmp_path: Path) -> None:
    """The same paths with new files."""
    certificate(tmp_path, "server")
    ae_titles.change_settings(
        tls_certfile=str(tmp_path / "server.pem"), tls_keyfile=str(tmp_path / "server.key")
    )
    service.start()
    started = service.status().started_at
    service.refresh()
    assert service.status().started_at == started
    certificate(tmp_path, "server")
    service.refresh()
    assert service.status().started_at > started


def test_turning_it_off_ends_what_is_open(port: int, service: ScpService) -> None:
    """Nothing carries on."""
    service.start()
    association = associate(port)
    ae_titles.set_enabled(False)
    service.refresh()
    assert service.status().state == ScpState.DISABLED
    until(lambda: not association.is_established)
    assert not listening(port)


def test_why_an_ae_title_serves_nobody(port: int, service: ScpService) -> None:
    """Said in the status."""
    profiles.create_profile("work")
    ae_titles.put_ae_title("WORK", {"profile": "work"})
    service.start()
    problems = {title.ae_title: title.problem for title in service.status().ae_titles}
    assert problems == {"TESTAPP": None, "WORK": "no caller is allowed, so it refuses everyone"}
    (paths.profiles_root() / "work").rmdir()
    problems = {title.ae_title: title.problem for title in service.status().ae_titles}
    assert problems["WORK"] == "its profile work is gone"


def test_stopped_for_good(port: int, service: ScpService) -> None:
    """A late refresh does not bring it back."""
    service.start()
    service.stop()
    service.refresh(force=True)
    assert service.status().state == ScpState.DISABLED
    assert not listening(port)


def test_the_document_is_completed_at_start(app_root: Path, service: ScpService) -> None:
    """So every field can be seen and edited."""
    config.save_config("dicom_scp", {"enabled": False}, paths.CORE)
    service.start()
    assert config.load_config("dicom_scp", paths.CORE)["port"] == load_scp_settings().port
