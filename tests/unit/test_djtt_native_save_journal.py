"""Persistence failure injection; these fixtures do not qualify game outcomes."""

from pathlib import Path
import json
import struct
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from campaign_slots import fighter
from djtt_native_cap_photo import _save, FILE_DELTA, PROFILE_BYTES
from djtt_native_save_journal import NativeSaveJournal

BANK = "d7c3000000000001"


def profile(name="AAA"):
    r = bytearray(PROFILE_BYTES)
    r[:4] = b"20CM"
    struct.pack_into("<III", r, 4, len(r), 0x40, len(r) - 0x8C)
    r[0x8C : 0x8C + len(name)] = name.encode("ascii")
    r[FILE_DELTA + 0x140 : FILE_DELTA + 0x144] = bytes([1, 255, 255, 98])
    r[FILE_DELTA + 0x4D93] = 98
    r[FILE_DELTA + 0x4D8A] = 1
    return _save.resign(r, _save.PORT_KEY)


@pytest.fixture
def store(tmp_path):
    data = tmp_path / "runtime-data"
    data.mkdir()
    journal = NativeSaveJournal(data, BANK)
    who = fighter("AAA", "004100410041", 0)
    raw = profile()
    target = journal.native_path(who)
    target.parent.mkdir(parents=True)
    target.write_bytes(raw)
    return data, journal, who, raw, target


def write_native(target, raw, number):
    changed = bytearray(raw)
    changed[FILE_DELTA + 0xFC] = number
    changed = _save.resign(changed, _save.PORT_KEY)
    target.write_bytes(changed)
    return changed


def publish(journal, who, native, *, parent=None, payload=b"fixture source checkpoint", evidence="b" * 64):
    return journal.publish("character-one", payload, who, native, expected=parent, evidence=evidence)


def test_new_and_following_save_publish_once_and_join_native_snapshot(store):
    data, journal, who, raw, target = store
    a = publish(journal, who, raw)
    assert a["revision"] == 1 and journal.load(0)["source"]["checkpoint"] == b"fixture source checkpoint"
    second = write_native(target, raw, 5)
    b = publish(journal, who, second, parent=a["commit"], payload=b"following fixture source checkpoint")
    assert b["revision"] == 2 and b == publish(
        journal, who, second, parent=a["commit"], payload=b"following fixture source checkpoint"
    )
    assert (
        journal.recover() == [] and journal.load(0)["registry"]["native_snapshot"] == b["native_snapshot"]
    )
    assert target.read_bytes() == second and not (data / "save/UserData/45410049").exists()


@pytest.mark.parametrize("stage", ("after-intent", "after-source-commit", "after-registry"))
def test_interrupted_save_recovers_to_exactly_one_revision(store, stage):
    data, journal, who, raw, target = store
    first = publish(journal, who, raw)
    second = write_native(target, raw, 6)

    def crash(where):
        if where == stage:
            raise RuntimeError("simulated worker exit")

    journal.fault = crash
    with pytest.raises(RuntimeError, match="simulated worker"):
        publish(journal, who, second, parent=first["commit"], payload=b"closed fixture source save")
    recovered = NativeSaveJournal(data, BANK)
    receipts = recovered.recover()
    assert (
        len(receipts) == 1
        and receipts[0]["revision"] == 2
        and recovered.load(0)["source"]["checkpoint"] == b"closed fixture source save"
    )
    assert recovered.recover() == []
    assert (
        publish(recovered, who, second, parent=first["commit"], payload=b"closed fixture source save")
        == receipts[0]
    )


@pytest.mark.parametrize("stage", ("after-intent", "after-source-commit", "after-registry"))
def test_first_character_save_can_recover_without_a_prior_registry(store, stage):
    data, journal, who, raw, _ = store

    def crash(where):
        if where == stage:
            raise RuntimeError("simulated worker exit")

    journal.fault = crash
    with pytest.raises(RuntimeError):
        publish(journal, who, raw)
    recovered = NativeSaveJournal(data, BANK)
    assert recovered.recover()[0]["revision"] == 1
    assert recovered.load(0)["source"]["record"]["fighter"] == who


def test_stale_parent_refuses_before_creating_poisoned_pending_intent(store):
    _, j, who, raw, _ = store
    a = publish(j, who, raw)
    b = publish(j, who, raw, parent=a["commit"], payload=b"second state")
    before = sorted(p.name for p in (j.root / "transactions").iterdir())
    with pytest.raises(ValueError, match="rebase"):
        publish(j, who, raw, parent=a["commit"], payload=b"stale third state")
    assert (
        before == sorted(p.name for p in (j.root / "transactions").iterdir())
        and j.recover() == []
        and j.load(0)["source"]["commit"] == b["commit"]
    )


def test_unregistered_parent_cannot_create_a_pending_transaction(store):
    _, j, who, raw, _ = store
    with pytest.raises(ValueError, match="registered parent"):
        publish(j, who, raw, parent="f" * 64)
    assert not list((j.root / "transactions").iterdir())


def test_changed_native_file_prevents_recovery_without_reverting_it(store):
    data, j, who, raw, target = store
    a = publish(j, who, raw)
    second = write_native(target, raw, 6)
    j.fault = lambda where: (_ for _ in ()).throw(RuntimeError("exit")) if where == "after-intent" else None
    with pytest.raises(RuntimeError):
        publish(j, who, second, parent=a["commit"], payload=b"closed source save")
    third = write_native(target, raw, 7)
    recovered = NativeSaveJournal(data, BANK)
    with pytest.raises(ValueError, match="changed before"):
        recovered.recover()
    assert (
        target.read_bytes() == third
        and recovered.library.load("djtt", "character-one")["commit"] == a["commit"]
    )


@pytest.mark.parametrize("kind", ("native-snapshots", "checkpoints", "transactions"))
def test_changed_staged_records_cannot_move_source_pointer(store, kind):
    data, j, who, raw, target = store
    a = publish(j, who, raw)
    second = write_native(target, raw, 8)
    j.fault = lambda where: (_ for _ in ()).throw(RuntimeError("exit")) if where == "after-intent" else None
    with pytest.raises(RuntimeError):
        publish(j, who, second, parent=a["commit"], payload=b"second state")
    pending = next(
        p for p in (j.root / "transactions").iterdir() if not (j.root / "receipts" / p.name).exists()
    )
    v = json.loads(pending.read_bytes())
    target = (
        pending
        if kind == "transactions"
        else j.root
        / kind
        / ((v["native_snapshot"] if kind == "native-snapshots" else v["checkpoint"]) + ".bin")
    )
    target.write_bytes(b"changed staged data")
    with pytest.raises(ValueError):
        NativeSaveJournal(data, BANK).recover()
    assert j.library.load("djtt", "character-one")["commit"] == a["commit"]


def test_admission_load_refuses_a_character_changed_outside_closed_save(store):
    _, j, who, raw, target = store
    a = publish(j, who, raw)
    write_native(target, raw, 9)
    with pytest.raises(ValueError, match="outside"):
        j.load(0)
    assert j.load(0, check_native=False)["source"]["commit"] == a["commit"]


def test_source_ownership_cannot_be_stock_story_or_a_symlink(store, tmp_path):
    data, _, _, _, _ = store
    with pytest.raises(ValueError, match="ownership"):
        NativeSaveJournal(data, BANK, campaign="djffny")
    other = tmp_path / "other"
    other.mkdir()
    d = tmp_path / "linked"
    d.mkdir()
    (d / "campaigns").mkdir()
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(other), str(d / "campaigns/djtt"))
    else:
        (d / "campaigns/djtt").symlink_to(other, target_is_directory=True)
    with pytest.raises(ValueError, match="symlink"):
        NativeSaveJournal(d, BANK)
    assert not list(other.iterdir())


@pytest.mark.parametrize("change", ("truncated", "revision", "commit"))
def test_recovery_does_not_skip_a_corrupt_existing_receipt(store, change):
    _, j, who, raw, target = store
    old = publish(j, who, raw)
    path = j.root / "receipts" / (old["operation"] + ".json")
    damaged = dict(old)
    if change == "truncated":
        path.write_bytes(b'{"')
    else:
        damaged[change] = 2 if change == "revision" else "b" * 64
        path.write_text(json.dumps(damaged))
    with pytest.raises((ValueError, OSError)):
        j.recover()
    assert target.read_bytes() == raw and j.load(0)["source"]["commit"] == old["commit"]
