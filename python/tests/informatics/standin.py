"""A stand-in for an archive on this machine, for the tests: this package's own listener, serving
made-up studies of one profile under the AE title `ARCHIVE`, and receiving them back under this
app's.
No real system is called and no real patient data is used."""

from dicom.datasets import instance

from iamsupercb import config, profiles
from iamsupercb.dicom.repo.factory import LazyArchive, archive_dir, archive_of
from iamsupercb.dicom.scp import ae_titles

#: The profile whose archive plays the one that is searched.
PACS = "pacs"
#: Two made-up studies: a CT of two instances, and a later MR.
CT, MR = "2.1", "2.2"


def configure(port: int) -> None:
    """Listen on a port as both systems, and point `solitude`'s default profile at the stand-in.

    `ARCHIVE` serves the made-up studies and may send them to `SOLITUDE`, which takes them into the
    default profile.
    """
    profiles.create_profile(PACS)
    ae_titles.change_settings(port=port, timeout=5)
    ae_titles.set_enabled(True)
    here = {"ae_title": "SOLITUDE", "host": "127.0.0.1", "port": port}
    ae_titles.put_ae_title(
        "ARCHIVE",
        {
            "profile": PACS,
            "allowed_callers": [{"ae_title": "SOLITUDE_INFO"}],
            "move_destinations": [here],
        },
    )
    ae_titles.add_callers("SOLITUDE", [{"ae_title": "ARCHIVE"}])
    archive = archive_of(PACS)
    ct = {
        "PatientID": "ZZMRN-1",
        "PatientName": "Zzpatient^Jane",
        "AccessionNumber": "ZZACC-1",
        "StudyDate": "20260102",
        "StudyTime": "090000",
        "StudyDescription": "Made-up chest",
        "ModalitiesInStudy": "CT",
    }
    for sop in ("2.1.1.1", "2.1.1.2"):
        archive.store(instance(sop, CT, "2.1.1", **ct))
    mr = {
        "PatientID": "ZZMRN-2",
        "PatientName": "Zzpatient^John",
        "AccessionNumber": "ZZACC-2",
        "StudyDate": "20260304",
        "ModalitiesInStudy": "MR",
    }
    archive.store(instance("2.2.1.1", MR, "2.2.1", **mr))
    config.save_config("informatics", {"host": "127.0.0.1", "port": port, "timeout": 5})


def received(profile: str = "default") -> list[str]:
    """The instances a profile's archive holds."""
    found = LazyArchive(archive_dir(profile)).find(instance_query())
    return sorted(str(header.SOPInstanceUID) for header in found)


def instance_query():
    """A query that matches everything."""
    from pydicom.dataset import Dataset

    return Dataset()
