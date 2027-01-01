"""Crash recovery must pair the signed native credit with one source revision."""

import copy, json, struct, sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from test_djtt_native_save_journal import store, publish


from djtt_owned_settlement import Settlements
from djtt_native_save_journal import NativeSaveJournal
from djtt_native_cap_photo import _save
from djtt_story_campaign import digest, json_bytes


def request():
    return dict(
        bank="1" * 16,
        menu=1,
        nonce="2" * 64,
        profile=0,
        match=1,
        token="3" * 64,
        plan="4" * 64,
        initial="5" * 64,
        result="6" * 64,
        summary="7" * 64,
        receipt="8" * 64,
        next="9" * 64,
        cash_before=0,
        dp_before=0,
        cash_after=50,
        dp_after=0,
    )


@pytest.fixture
def staged(store):
    data, j, who, raw, target = store
    parent = publish(j, who, raw)
    settlements = Settlements(j)
    p = request()
    p.update(bank=j.bank, next=digest(b"actual replayed source Hub fixture"))
    evidence = dict(original_progression_checked=True, fixture_not_game_evidence=True)
    p["receipt"] = digest(json_bytes(evidence))
    before = raw[0x80:]
    after = bytearray(before)
    struct.pack_into("<I", after, 0x20, 50)
    after = bytes(after)

    def stage():
        return settlements.stage(
            b"actual replayed source Hub fixture",
            who,
            slot="character-one",
            parent=parent["commit"],
            request=p,
            evidence=evidence,
            before=before,
            after=after,
        )

    operation = stage()
    native = bytearray(raw)
    native[0x80:] = after
    native[0x80 + 0x18A] = 44
    native = _save.resign(native, _save.PORT_KEY)
    return data, j, settlements, operation, who, target, native, parent, stage


def test_crash_before_original_save_abandons_uncredited_source(staged):
    data, j, s, op, who, target, native, parent, stage = staged
    rows = Settlements(NativeSaveJournal(data, j.bank)).recover()
    assert len(rows) == 1 and rows[0]["status"] == "abandoned-before-native-save"
    assert (
        j.load(0)["source"]["commit"] == parent["commit"] and j.load(0)["source"]["record"]["revision"] == 1
    )
    assert s.recover() == []


def test_crash_after_original_save_recovers_without_fabricating_callback(staged):
    data, j, s, op, who, target, native, parent, stage = staged
    target.write_bytes(native)
    with pytest.raises(ValueError, match="outside"):
        j.load(0)
    recovered = Settlements(NativeSaveJournal(data, j.bank))
    rows = recovered.recover()
    assert len(rows) == 1 and rows[0]["status"] == "published"
    assert (
        recovered.recover() == []
        and j.load(0)["source"]["record"]["revision"] == 2
        and j.load(0)["source"]["checkpoint"] == b"actual replayed source Hub fixture"
    )
    assert s.finish(op) == rows[0] and j.load(0)["registry"]["native_snapshot"] == digest(native)


def test_abandoned_settlement_must_match_the_durable_outcome(staged):
    _, journal, settlements, _, who, target, native, parent, _ = staged
    assert settlements.recover()[0]["status"] == "abandoned-before-native-save"
    target.write_bytes(native)
    with pytest.raises(ValueError, match="conflicts with the signed character"):
        settlements.recover()
    assert journal.load(0, check_native=False)["registry"]["commit"] == parent["commit"]
    publish(journal, who, native, parent=parent["commit"], payload=b"an independent valid later save")
    assert settlements.recover() == []


@pytest.mark.parametrize("damaged_abandonment", (False, True))
def test_runtime_recovers_later_crib_save_across_settlement_history(
    staged, tmp_path, monkeypatch, damaged_abandonment
):
    from djtt_native_runtime import Runtime, SCHEMA
    from djtt_native_session_data import nonce
    from djtt_owned_crib_save import CribSaves, completion_receipt, dispatch_receipt

    data, journal, settlements, old, who, target, _, parent, _ = staged
    assert settlements.recover()[0]["status"] == "abandoned-before-native-save"
    if damaged_abandonment:
        (settlements.root / "receipts" / (old + ".json")).write_bytes(b"{}")
    before = target.read_bytes()
    cache = bytearray(before[0x80:])
    cache[8] = 1
    cache[0x140] ^= 1
    cache = bytes(cache)
    process = "b" * 64
    request = dict(
        bank=journal.bank,
        menu=1,
        nonce=nonce(process, 1),
        profile=0,
        ordinal=1,
        token="c" * 64,
        event_process=process,
        event_sequence=5,
        event_digest="d" * 64,
    )
    saves = CribSaves(journal, require_bound_io=True)
    operation = saves.stage(
        b"later observed Crib save",
        who,
        slot="character-one",
        parent=parent["commit"],
        request=request,
        cache=cache,
        evidence={},
    )
    for kind, receipt in (
        ("dispatched", dispatch_receipt(request, cache, operation)),
        ("native-complete", completion_receipt(request, cache, operation)),
    ):
        (saves.root / "witnesses" / (operation + "-" + kind + ".json")).write_bytes(json_bytes(receipt))
    changed = _save.resign(before[:0x80] + cache, _save.PORT_KEY)
    target.write_bytes(changed)
    monkeypatch.setenv("RECOMP_DJTT_PHONE_EVENTS", "1")
    monkeypatch.setattr(Runtime, "prepare_menus", lambda self, first: (1, False))
    config = dict(schema=SCHEMA, bank=journal.bank, data_root=str(data))
    if damaged_abandonment:
        with pytest.raises(ValueError, match="receipt"):
            Runtime(config, tmp_path / "session", process, tmp_path / "run.log")
        assert journal.load(0, check_native=False)["registry"]["commit"] == parent["commit"]
    else:
        Runtime(config, tmp_path / "session", process, tmp_path / "run.log")
        Runtime(config, tmp_path / "reopened-session", process, tmp_path / "run.log")
        assert journal.load(0)["source"]["record"]["revision"] == 2
    assert target.read_bytes() == changed


@pytest.mark.parametrize("point", ("after-intent", "after-source-commit", "after-registry"))
def test_interrupted_publication_recovers_exactly_one_award(staged, point):
    data, j, s, op, who, target, native, parent, stage = staged
    target.write_bytes(native)

    def crash(where):
        if where == point:
            raise RuntimeError("simulated worker exit")

    j.fault = crash
    with pytest.raises(RuntimeError):
        s.finish(op)
    recovered = Settlements(NativeSaveJournal(data, j.bank))
    assert recovered.recover()[0]["status"] == "published"
    assert recovered.journal.load(0)["source"]["record"]["revision"] == 2 and recovered.recover() == []


def test_duplicate_staging_is_same_intent_and_cannot_credit_again(staged):
    data, j, s, op, who, target, native, parent, stage = staged
    assert stage() == op
    target.write_bytes(native)
    a = s.finish(op)
    assert s.finish(op) == a and j.load(0)["source"]["record"]["revision"] == 2


@pytest.mark.parametrize("fault", ("cash", "style", "signature", "name", "stale-parent", "blob", "intent"))
def test_changed_save_or_staged_source_refuses_without_overwrite(staged, fault):
    data, j, s, op, who, target, native, parent, stage = staged
    changed = bytearray(native)
    if fault == "cash":
        struct.pack_into("<I", changed, 0xA0, 51)
    if fault == "style":
        changed[0x80 + 0x140] ^= 1
    if fault == "name":
        changed[0x8C] = ord("X")
    if fault in ("cash", "style", "name"):
        changed = _save.resign(changed, _save.PORT_KEY)
    if fault == "signature":
        changed[-1] ^= 1
    if fault == "stale-parent":
        publish(j, who, target.read_bytes(), parent=parent["commit"], payload=b"another unrelated save")
    if fault == "blob":
        (s.root / "blobs" / digest(b"actual replayed source Hub fixture")).write_bytes(b"corrupt")
    if fault == "intent":
        (s.root / "intents" / (op + ".json")).write_bytes(b"{}")
    target.write_bytes(changed)
    with pytest.raises(ValueError):
        s.finish(op)
    assert target.read_bytes() == changed and j.library.load("djtt", "character-one")["record"][
        "revision"
    ] == (2 if fault == "stale-parent" else 1)


def test_settlement_recovery_refuses_empty_terminal_receipt(staged):
    _, journal, settlements, operation, who, target, _, parent, _ = staged
    before = target.read_bytes()
    (settlements.root / "receipts" / f"{operation}.json").write_bytes(b"")
    with pytest.raises(ValueError, match="receipt"):
        settlements.recover()
    assert journal.load(who["native_profile_index"])["registry"]["commit"] == parent["commit"]
    assert target.read_bytes() == before


@pytest.mark.parametrize("change", (False, True))
def test_checked_settlement_requires_witness_and_recovers_once(store, change):
    from djtt_owned_settlement import completion_witness

    data, journal, who, raw, target = store
    parent = publish(journal, who, raw)
    settlements = Settlements(journal)
    payload = b"checked fight progression"
    p = request()
    before = raw[0x80:]
    proposed = bytearray(before)
    p.update(bank=journal.bank, next=digest(payload), cash_after=50 if change else p["cash_before"])
    struct.pack_into("<I", proposed, 0x20, p["cash_after"])
    after = bytes(proposed)
    evidence = {"progression_fixture": True}
    p["receipt"] = digest(json_bytes(evidence))
    operation = settlements.stage(
        payload,
        who,
        slot="character-one",
        parent=parent["commit"],
        request=p,
        evidence=evidence,
        before=before,
        after=after,
        checked=True,
    )
    if change:
        target.write_bytes(_save.resign(raw[:0x80] + after, _save.PORT_KEY))
    expected = "without checked write/close evidence" if change else "has not reached"
    with pytest.raises(ValueError, match=expected):
        settlements.finish(operation)
    witness = settlements.root / "witnesses" / f"{operation}-native-complete.json"
    record = completion_witness(operation, p, digest(before), digest(after))
    witness.write_bytes(json_bytes({**record, "native_file_flushed": False}))
    with pytest.raises(ValueError, match="witness differs"):
        settlements.finish(operation)
    witness.write_bytes(json_bytes(record))
    recovered = Settlements(NativeSaveJournal(data, journal.bank))
    (receipt,) = recovered.recover()
    assert receipt["status"] == "published"
    assert recovered.recover() == []
    assert recovered.finish(operation) == receipt
    saved = recovered.journal.load(0)
    assert saved["source"]["record"]["revision"] == 2 and saved["source"]["checkpoint"] == payload
    assert (target.read_bytes() == raw) is not change


def test_late_checked_completion_conflicts_with_abandonment_even_with_same_signed_bytes(store):
    from djtt_owned_settlement import completion_witness

    _, journal, who, raw, target = store
    parent = publish(journal, who, raw)
    settlements = Settlements(journal)
    payload = b"zero credit with original continuation"
    evidence = {"progression_fixture": True}
    p = {
        **request(),
        "bank": journal.bank,
        "cash_after": 0,
        "next": digest(payload),
        "receipt": digest(json_bytes(evidence)),
    }
    cache = raw[0x80:]
    operation = settlements.stage(
        payload,
        who,
        slot="character-one",
        parent=parent["commit"],
        request=p,
        evidence=evidence,
        before=cache,
        after=cache,
        checked=True,
    )
    (abandoned,) = settlements.recover()
    assert abandoned["status"] == "abandoned-before-native-save"
    witness = settlements.root / "witnesses" / f"{operation}-native-complete.json"
    witness.write_bytes(json_bytes(completion_witness(operation, p, digest(cache), digest(cache))))
    with pytest.raises(ValueError, match="conflicts with checked completion witness"):
        settlements.recover()
    assert journal.load(0)["registry"]["commit"] == parent["commit"]
    assert target.read_bytes() == raw


@pytest.mark.parametrize("changed", (False, True))
def test_installed_recovery_requires_checked_native_result_evidence(staged, changed):
    data, journal, _, _, who, target, native, parent, _ = staged
    if changed:
        target.write_bytes(native)
    snapshot = target.read_bytes()
    recovered = Settlements(NativeSaveJournal(data, journal.bank), require_checked=True)
    with pytest.raises(ValueError, match="pending legacy settlement"):
        recovered.recover()
    assert target.read_bytes() == snapshot
    assert journal.load(0, check_native=False)["registry"]["commit"] == parent["commit"]
