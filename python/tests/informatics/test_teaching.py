"""`iamsupercb.informatics.teaching`: the profile's shared teaching files."""

import errno
import json
import stat
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest

from iamsupercb import paths
from iamsupercb.informatics import _store, teaching
from iamsupercb.informatics.teaching import (
    CaseFields,
    TeachingError,
    TeachingExistsError,
    TeachingForbiddenError,
    TeachingNotFoundError,
    TeachingStorageError,
    add_case,
    create_file,
    delete_file,
    list_files,
    remove_case,
    update_case,
)
from iamsupercb.profiles import clone_profile, create_profile, delete_profile

pytestmark = pytest.mark.usefixtures("app_root")

ANN, BOB = "os:ann", "msal:oid-bob"


def directory():
    return paths.ephemeral_dir() / "informatics" / "teaching"


def files():
    return sorted(directory().glob("*.json"))


def names():
    return [document.name for document in list_files()[0]]


def cases_of(file_id):
    (document,) = [d for d in list_files()[0] if d.id == file_id]
    return document.cases


def fields(**values):
    return CaseFields(**{"title": "Ring lesion", "patient_id": "P1", **values})


def made(name="Neuro", owner=ANN):
    return create_file(owner, owner.partition(":")[2], name)


def test_nothing_is_there_or_created_before_the_first_teaching_file():
    assert list_files() == ([], 0)
    assert not directory().exists()


def test_files_are_listed_oldest_first_with_their_cases_in_the_order_added():
    neuro = made("  Neuro  ")
    made("Chest", BOB)
    first = add_case(ANN, neuro.id, fields(title="One"))
    second = add_case(ANN, neuro.id, fields(title="Two", patient_id=None, accession_number="A2"))
    assert names() == ["Neuro", "Chest"]
    assert [(d.owner, d.author) for d in list_files()[0]] == [(ANN, "ann"), (BOB, "oid-bob")]
    assert cases_of(neuro.id) == [first, second]
    assert first.created == first.updated


def test_every_field_is_kept_trimmed_and_blank_ones_are_left_out():
    case = add_case(
        ANN,
        made().id,
        CaseFields(
            title="  Ring lesion ",
            diagnosis=" Abscess ",
            modality="MR",
            body_region="Head",
            subspecialty="Neuro",
            difficulty="Basic",
            tags=[" ring ", "DWI", "Ring", "", "  "],
            clinical_history="Fever.\r\nHeadache.\n",
            findings="\tRing enhancement",
            differential="   ",
            teaching_points="Check DWI: it restricts.",
            confirmed_by="Surgery",
            references="https://example.org/a?b=1&c=2#d",
            patient_id=" P1 ",
            mrn_integration_id="MRN",
            accession_number="",
            acc_no_integration_id=None,
        ),
    )
    assert (case.title, case.diagnosis, case.modality) == ("Ring lesion", "Abscess", "MR")
    assert (case.body_region, case.subspecialty, case.difficulty) == ("Head", "Neuro", "Basic")
    assert case.tags == ["ring", "DWI"]  # once each, as first written
    assert case.clinical_history == "Fever.\nHeadache."
    assert case.findings == "Ring enhancement"
    assert case.differential is None
    assert case.references == "https://example.org/a?b=1&c=2#d"
    assert (case.patient_id, case.accession_number) == ("P1", None)
    assert case.confirmed_by == "Surgery"


@pytest.mark.parametrize(
    "values",
    [
        {"title": " "},
        {"title": "x" * 201},
        {"title": "a\nb"},
        {"diagnosis": "x" * 201},
        {"patient_id": " "},  # neither a patient nor an accession
        {"patient_id": "a&b"},
        {"patient_id": "a%b"},
        {"accession_number": "A #1"},
        {"mrn_integration_id": "a=b"},
        {"modality": "mr"},
        {"body_region": "Elbow"},
        {"subspecialty": "Feet"},
        {"difficulty": "Hard"},
        {"confirmed_by": "Me"},
        {"findings": "x" * 4001},
        {"findings": "a\x00b"},
        {"teaching_points": "a\ud800"},  # half a surrogate pair cannot be written
        {"tags": ["a,b"]},
        {"tags": ["x" * 51]},
        {"tags": [f"t{n}" for n in range(21)]},
    ],
)
def test_an_unusable_case_is_refused(values):
    neuro = made()
    with pytest.raises(TeachingError):
        add_case(ANN, neuro.id, fields(**values))
    assert cases_of(neuro.id) == []


@pytest.mark.parametrize("name", ["", "   ", "x" * 101, "a\nb", "a\ud800"])
def test_an_unusable_name_is_refused(name):
    with pytest.raises(TeachingError, match="name"):
        create_file(ANN, "ann", name)
    assert list_files() == ([], 0)


def test_a_name_is_used_once_in_the_profile_whoever_asks():
    made("Neuro")
    for owner in (ANN, BOB):
        with pytest.raises(TeachingExistsError):
            create_file(owner, "x", " neuro ")
    assert names() == ["Neuro"]


def test_changing_a_case_replaces_what_it_says_and_keeps_its_place():
    neuro = made()
    first = add_case(ANN, neuro.id, fields(title="One", diagnosis="Old", tags=["a"]))
    add_case(ANN, neuro.id, fields(title="Two"))
    changed = update_case(ANN, neuro.id, first.id, fields(title="One again"))
    assert (changed.id, changed.created) == (first.id, first.created)
    assert changed.updated >= first.updated
    assert (changed.title, changed.diagnosis, changed.tags) == ("One again", None, [])
    assert [case.title for case in cases_of(neuro.id)] == ["One again", "Two"]


def test_only_its_owner_changes_a_teaching_file():
    neuro = made()
    case = add_case(ANN, neuro.id, fields())
    for attempt in (
        lambda: delete_file(BOB, neuro.id),
        lambda: add_case(BOB, neuro.id, fields()),
        lambda: update_case(BOB, neuro.id, case.id, fields(title="Mine now")),
        lambda: remove_case(BOB, neuro.id, case.id),
    ):
        with pytest.raises(TeachingForbiddenError):
            attempt()
    assert cases_of(neuro.id) == [case]


def test_whoever_may_delete_any_can_remove_anothers_but_not_change_it():
    neuro = made()
    case = add_case(ANN, neuro.id, fields())
    for change in (
        lambda: add_case(BOB, neuro.id, fields()),
        lambda: update_case(BOB, neuro.id, case.id, fields()),
        lambda: remove_case(BOB, neuro.id, case.id),
        lambda: delete_file(BOB, neuro.id),
    ):
        with pytest.raises(TeachingForbiddenError):
            change()
    delete_file(BOB, neuro.id, any_owner=True)
    assert names() == [] and files() == []
    with pytest.raises(TeachingNotFoundError):
        delete_file(BOB, neuro.id, any_owner=True)


def test_removing_a_case_and_deleting_a_teaching_file():
    neuro = made()
    chest = made("Chest")
    first = add_case(ANN, neuro.id, fields())
    second = add_case(ANN, neuro.id, fields())
    remove_case(ANN, neuro.id, first.id)
    assert cases_of(neuro.id) == [second]
    with pytest.raises(TeachingNotFoundError, match="case"):
        remove_case(ANN, neuro.id, first.id)
    with pytest.raises(TeachingNotFoundError, match="case"):
        update_case(ANN, chest.id, second.id, fields())  # not in that file
    delete_file(ANN, neuro.id)
    assert names() == ["Chest"]
    with pytest.raises(TeachingNotFoundError):
        delete_file(ANN, neuro.id)


@pytest.mark.parametrize(
    "file_id", ["..", "../worklists/x", "a" * 31, "A" * 32, "g" * 32, "a" * 32 + "\n"]
)
def test_an_id_that_is_not_one_never_becomes_a_path(file_id):
    made()
    with pytest.raises(TeachingNotFoundError):
        delete_file(ANN, file_id)
    with pytest.raises(TeachingNotFoundError):
        add_case(ANN, file_id, fields())
    assert names() == ["Neuro"]


def test_there_are_limits(monkeypatch):
    monkeypatch.setattr(teaching, "MAX_FILES", 2)
    monkeypatch.setattr(teaching, "MAX_CASES", 1)
    neuro = made()
    made("Chest")
    with pytest.raises(TeachingError, match="at most 2 teaching files"):
        made("Abdomen", BOB)
    add_case(ANN, neuro.id, fields())
    with pytest.raises(TeachingError, match="at most 1 cases"):
        add_case(ANN, neuro.id, fields())


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permissions")
def test_the_files_are_for_the_servers_account_only():
    made()
    (file,) = files()
    assert stat.S_IMODE(file.stat().st_mode) == 0o600
    assert stat.S_IMODE(directory().stat().st_mode) == 0o700
    assert not list(directory().glob("*.tmp"))


@pytest.mark.parametrize(
    "damage",
    [
        lambda text: '{"cases": [{"patient_id": "SECRET-ID"}',
        lambda text: json.dumps({**json.loads(text), "id": "0" * 32, "name": "SECRET-ID"}),
    ],
    ids=["not JSON", "another file's id"],
)
def test_a_damaged_file_is_counted_without_its_text_and_never_replaced(damage, caplog):
    neuro = made()
    made("Chest")
    path = directory() / f"{neuro.id}.json"
    path.write_text(damage(path.read_text(encoding="utf-8")), encoding="utf-8")
    listed, unreadable = list_files()
    assert ([d.name for d in listed], unreadable) == (["Chest"], 1)
    for attempt in (lambda: delete_file(ANN, neuro.id), lambda: add_case(ANN, neuro.id, fields())):
        with pytest.raises(TeachingStorageError, match="is damaged") as refused:
            attempt()
        assert "SECRET-ID" not in str(refused.value)
    assert "is damaged" in caplog.text and "SECRET-ID" not in caplog.text
    assert "SECRET-ID" in path.read_text(encoding="utf-8")


def test_each_profile_has_its_own_teaching_files_which_go_with_it():
    def names_in(profile):
        return [document.name for document in list_files(profile)[0]]

    create_profile("work")
    create_file(ANN, "ann", "Work file", "work")
    kept_in = paths.ephemeral_dir("work") / "informatics" / "teaching"
    assert names() == []
    clone_profile("work", "copy")
    assert names_in("copy") == []
    assert names_in("work") == ["Work file"]
    delete_profile("work")
    assert not kept_in.exists()


def test_changes_made_at_the_same_time_are_all_kept():
    neuro = made()
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda n: add_case(ANN, neuro.id, fields(title=f"C{n}")), range(40)))
    assert len(cases_of(neuro.id)) == 40


def test_a_disk_that_fails_is_reported(monkeypatch):
    neuro = made()

    def full(path, text):
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(_store, "write_private", full)
    with pytest.raises(TeachingError, match="Could not save the teaching file: No space left"):
        add_case(ANN, neuro.id, fields())
    path = directory() / f"{neuro.id}.json"
    path.unlink()
    path.mkdir()
    with pytest.raises(TeachingError, match="Could not read the teaching file"):
        delete_file(ANN, neuro.id)
    assert list_files() == ([], 1)


def test_other_files_and_ones_just_deleted_are_passed_over(monkeypatch):
    neuro = made()
    (directory() / "notes.json").write_text("not a teaching file", encoding="utf-8")
    assert names() == ["Neuro"] and list_files()[1] == 0

    def gone(file_id, profile):
        raise TeachingNotFoundError("No such teaching file.")

    monkeypatch.setattr(teaching, "_read", gone)
    assert list_files() == ([], 0)
    assert (directory() / f"{neuro.id}.json").exists()


def test_what_an_earlier_version_kept_is_moved_here() -> None:
    made = create_file(ANN, "Ann", "Neuro")
    former = paths.ephemeral_dir() / "sectra" / "teaching"
    former.parent.mkdir()
    directory().rename(former)
    assert names() == [made.name]
    assert not former.exists() and (directory() / f"{made.id}.json").exists()
