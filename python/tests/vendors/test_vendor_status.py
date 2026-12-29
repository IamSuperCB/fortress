"""The reachability check: faked C-ECHO outcomes, then a real system on the loopback."""

import pytest
from dicom.network import free_port
from pynetdicom import AE
from pynetdicom.sop_class import Verification

from iamsupercb import config
from iamsupercb.dicom.errors import DicomError
from iamsupercb.dicom.scu import echo
from iamsupercb.vendors.base import check_status
from iamsupercb.vendors.sectra.settings import SectraSettings

pytestmark = pytest.mark.usefixtures("app_root")


@pytest.mark.parametrize(
    ("code", "reachable", "text"),
    [
        (0x0000, True, "answered the C-ECHO"),
        (None, False, "did not answer"),
        (0xC000, False, "status 0xC000"),
    ],
)
def test_outcomes_are_reported(monkeypatch, code, reachable, text):
    monkeypatch.setattr(echo, "c_echo", lambda settings, remote: code)
    status = check_status(SectraSettings(host="pacs", port=104))
    assert (status.vendor, status.reachable, status.status_code) == ("sectra", reachable, code)
    assert text in status.detail
    assert "SECTRA" in status.detail and "pacs:104" in status.detail


def test_no_association_is_reported_not_raised(monkeypatch):
    def fail(settings, remote):
        raise DicomError("nothing answered there")

    monkeypatch.setattr(echo, "c_echo", fail)
    status = check_status(SectraSettings())
    assert (status.reachable, status.status_code, status.detail) == (
        False,
        None,
        "nothing answered there",
    )


def test_the_vendors_settings_reach_the_echo_and_the_scu_document_has_no_say(monkeypatch):
    seen = []
    monkeypatch.setattr(echo, "c_echo", lambda *given: seen.append(given) or 0)
    config.save_config("dicom_scu", {"ae_title": "OTHER", "tls": True})
    check_status(SectraSettings(host="h", port=9, remote_ae="D", ae_title="ME", timeout=2))
    ((scu, remote),) = seen
    assert (remote.host, remote.port, remote.ae_title) == ("h", 9, "D")
    assert (scu.ae_title, scu.timeout, scu.tls) == ("ME", 2, False)


def test_a_real_system_is_reachable_and_a_closed_port_is_not():
    system = AE(ae_title="PACS_AE")
    system.add_supported_context(Verification)
    port = free_port()
    server = system.start_server(("127.0.0.1", port), block=False)
    try:
        up = check_status(
            SectraSettings(host="127.0.0.1", port=port, remote_ae="PACS_AE", timeout=5)
        )
        assert (up.reachable, up.status_code) == (True, 0), up.detail
    finally:
        server.shutdown()
    down = check_status(SectraSettings(host="127.0.0.1", port=free_port(), timeout=2))
    assert (down.reachable, down.status_code) == (False, None)
