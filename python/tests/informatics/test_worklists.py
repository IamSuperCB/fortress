"""`iamsupercb.informatics.worklists`: one user's named lists of studies, in the profile."""

import errno
import stat
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from iamsupercb import paths
from iamsupercb.informatics import _store, worklists
from iamsupercb.informatics.worklists import (
    WorklistError,
    WorklistExistsError,
    WorklistNotFoundError,
    WorklistStorageError,
    add_study,
    create_worklist,
    delete_worklist,
    list_worklists,
    remove_study,
)
from iamsupercb.profiles import create_profile, delete_profile

pytestmark = pytest.mark.usefixtures("app_root")

ANN, BOB = "os:ann", "msal:oid-bob"


def directory():
    return paths.ephemeral_dir() / "informatics" / "worklists"


def files():
    return sorted(directory().glob("*.json"))


def names(owner):
    return [worklist.name for worklist in list_worklists(owner)]


def test_nothing_is_there_or_created_before_the_first_worklist():
    assert list_worklists(ANN) == []
    assert not directory().exists()


def test_worklists_are_kept_in_the_order_made_with_their_studies_in_the_order_added():
    monday = create_worklist(ANN, "  Monday  ")
    create_worklist(ANN, "Friday")
    first = add_study(ANN, monday.id, patient_id="P1", mrn_integration_id="MRN", user_id="ann")
    second = add_study(ANN, monday.id, accession_number="A2")
    assert names(ANN) == ["Monday", "Friday"]
    assert list_worklists(ANN)[0].studies == [first, second]
    assert (first.patient_id, first.mrn_integration_id, first.user_id) == ("P1", "MRN", "ann")
    assert second.patient_id is None and second.user_id is None


def test_values_are_trimmed_and_blank_ones_left_out():
    monday = create_worklist(ANN, "Monday")
    study = add_study(ANN, monday.id, patient_id=" P1 ", accession_number="  ", user_id="")
    assert study.patient_id == "P1"
    assert study.accession_number is None and study.user_id is None


@pytest.mark.parametrize(
    "values",
    [
        {},
        {"patient_id": " ", "accession_number": ""},
        {"mrn_integration_id": "MRN", "user_id": "ann"},
        {"patient_id": "a&b"},
        {"patient_id": "a%b"},
        {"patient_id": "a\x9fb"},
        {"patient_id": "P1", "user_id": "John Smith"},
        {"accession_number": "A#1"},
        {"accession_number": "A=1"},
        {"patient_id": "a\x00b"},
        {"patient_id": "a\ud800"},  # half a surrogate pair cannot be written
        {"patient_id": "x" * 201},
    ],
)
def test_a_study_a_launch_could_not_use_is_refused(values):
    monday = create_worklist(ANN, "Monday")
    with pytest.raises(WorklistError):
        add_study(ANN, monday.id, **values)
    assert list_worklists(ANN)[0].studies == []


@pytest.mark.parametrize("name", ["", "   ", "x" * 101, "a\nb", "a\ud800"])
def test_an_unusable_name_is_refused(name):
    with pytest.raises(WorklistError, match="name"):
        create_worklist(ANN, name)
    assert list_worklists(ANN) == []


def test_any_other_text_is_a_name():
    create_worklist(ANN, "CT & MR / morning #2 ☀")
    assert names(ANN) == ["CT & MR / morning #2 ☀"]


def test_a_name_is_used_once_by_each_owner_whatever_its_case():
    create_worklist(ANN, "Monday")
    with pytest.raises(WorklistExistsError):
        create_worklist(ANN, " monday ")
    create_worklist(BOB, "Monday")
    assert names(ANN) == names(BOB) == ["Monday"]


def test_one_owner_cannot_reach_anothers_worklist():
    monday = create_worklist(ANN, "Monday")
    study = add_study(ANN, monday.id, patient_id="P1")
    assert list_worklists(BOB) == []
    for attempt in (
        lambda: delete_worklist(BOB, monday.id),
        lambda: add_study(BOB, monday.id, patient_id="P2"),
        lambda: remove_study(BOB, monday.id, study.id),
    ):
        with pytest.raises(WorklistNotFoundError):
            attempt()
    assert list_worklists(ANN)[0].studies == [study]


def test_removing_a_study_and_deleting_a_worklist():
    monday = create_worklist(ANN, "Monday")
    friday = create_worklist(ANN, "Friday")
    first = add_study(ANN, monday.id, patient_id="P1")
    second = add_study(ANN, monday.id, patient_id="P1")  # the same study twice is two rows
    remove_study(ANN, monday.id, first.id)
    assert list_worklists(ANN)[0].studies == [second]
    with pytest.raises(WorklistNotFoundError, match="study"):
        remove_study(ANN, monday.id, first.id)
    with pytest.raises(WorklistNotFoundError, match="study"):
        remove_study(ANN, friday.id, second.id)  # not in that list
    delete_worklist(ANN, monday.id)
    assert names(ANN) == ["Friday"]
    with pytest.raises(WorklistNotFoundError):
        delete_worklist(ANN, monday.id)


def test_there_are_limits(monkeypatch):
    monkeypatch.setattr(worklists, "MAX_WORKLISTS", 2)
    monkeypatch.setattr(worklists, "MAX_STUDIES", 1)
    monday = create_worklist(ANN, "Monday")
    create_worklist(ANN, "Friday")
    with pytest.raises(WorklistError, match="at most 2 worklists"):
        create_worklist(ANN, "Sunday")
    add_study(ANN, monday.id, patient_id="P1")
    with pytest.raises(WorklistError, match="at most 1 studies"):
        add_study(ANN, monday.id, patient_id="P2")


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permissions")
def test_the_files_are_for_the_servers_account_only():
    create_worklist(ANN, "Monday")
    (file,) = files()
    assert stat.S_IMODE(file.stat().st_mode) == 0o600
    assert stat.S_IMODE(directory().stat().st_mode) == 0o700
    assert "ann" not in file.name  # the owner is not a file name
    assert not list(directory().glob("*.tmp"))


def test_a_damaged_file_is_reported_without_its_text_and_never_replaced():
    create_worklist(ANN, "Monday")
    (file,) = files()
    file.write_text('{"worklists": [{"name": "SECRET-ID"}', encoding="utf-8")
    for attempt in (lambda: list_worklists(ANN), lambda: create_worklist(ANN, "Friday")):
        with pytest.raises(WorklistStorageError, match="is damaged") as refused:
            attempt()
        assert "SECRET-ID" not in str(refused.value)
    assert "SECRET-ID" in file.read_text(encoding="utf-8")


def test_each_profile_has_its_own_worklists_which_go_with_it():
    create_profile("work")
    create_worklist(ANN, "Work list", "work")
    kept_in = paths.ephemeral_dir("work") / "informatics" / "worklists"
    assert list_worklists(ANN) == []
    assert [worklist.name for worklist in list_worklists(ANN, "work")] == ["Work list"]
    delete_profile("work")
    assert not kept_in.exists()


def test_changes_made_at_the_same_time_are_all_kept():
    monday = create_worklist(ANN, "Monday")
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda n: add_study(ANN, monday.id, patient_id=f"P{n}"), range(40)))
    assert len(list_worklists(ANN)[0].studies) == 40


def test_a_disk_that_fails_is_reported(monkeypatch):
    create_worklist(ANN, "Monday")
    (file,) = files()

    def full(path, text):
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(_store, "write_private", full)
    with pytest.raises(WorklistError, match="Could not save your worklists: No space left"):
        create_worklist(ANN, "Friday")
    file.unlink()
    file.mkdir()
    with pytest.raises(WorklistError, match="Could not read your worklists"):
        list_worklists(ANN)


# --- kept under `sectra/` by an earlier version ----------------------------------------------


def kept_as_before() -> Path:
    """A worklist where an earlier version put it."""
    create_worklist(ANN, "Monday")
    former = paths.ephemeral_dir() / "sectra" / "worklists"
    former.parent.mkdir()
    directory().rename(former)
    return former


def test_what_an_earlier_version_kept_is_moved_and_not_rewritten() -> None:
    former = kept_as_before()
    (name,) = [path.name for path in former.glob("*.json")]
    before = (former / name).read_bytes()
    assert names(ANN) == ["Monday"]
    assert not former.exists()
    assert (directory() / name).read_bytes() == before


def test_a_change_made_first_moves_it_too() -> None:
    kept_as_before()
    create_worklist(ANN, "Friday")
    assert names(ANN) == ["Monday", "Friday"]


def test_what_can_not_be_moved_is_an_error_and_never_an_empty_list(monkeypatch) -> None:
    former = kept_as_before()

    def refuse(self, target):
        raise PermissionError(errno.EACCES, "Permission denied")

    monkeypatch.setattr(Path, "rename", refuse)
    with pytest.raises(WorklistError, match="Could not move your worklists here"):
        list_worklists(ANN)
    with pytest.raises(WorklistError, match="Could not move"):
        create_worklist(ANN, "Friday")
    assert former.exists() and not directory().exists()


def test_what_an_earlier_version_writes_after_the_move_is_said_to_be_ignored(caplog) -> None:
    create_worklist(ANN, "Monday")
    former = paths.ephemeral_dir() / "sectra" / "worklists"
    former.mkdir(parents=True)
    (former / ".mutex").touch()
    assert names(ANN) == ["Monday"]
    assert "earlier version" not in caplog.text  # nothing is lost by an empty folder
    (former / f"{'0' * 64}.json").write_text("{}", encoding="utf-8")
    assert names(ANN) == ["Monday"]
    create_worklist(ANN, "Friday")
    told = [record for record in caplog.records if "earlier version" in record.getMessage()]
    assert [record.levelname for record in told] == ["WARNING"]
    assert str(former) in told[0].getMessage() and str(directory()) in told[0].getMessage()
