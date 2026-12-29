"""Observed shop spending cannot become campaign earnings or reroll offers."""

from dataclasses import replace
import json
from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import djtt_hub as hub
import djtt_native_shop_wallet as wallet
from djtt_story_campaign import digest, json_bytes
from djtt_story_rewards import write
from test_djtt_hub_venue_policy import setup_source


@pytest.fixture
def offered(tmp_path, monkeypatch):
    parent, services = setup_source(tmp_path, monkeypatch)
    p = bytearray(parent.profile)
    write(p, 0x18, 5800)
    write(p, 0x1C, 465)
    return (
        hub.snapshot(replace(parent, profile=bytes(p)), services, retail_venues=True),
        services,
    )


def purchase(h, **changes):
    values = dict(
        bank="1" * 16,
        episode="2" * 64,
        index=0,
        ordinal=1,
        shop=5,
        action="purchase",
        arguments=[0, 1],
        before=wallet.balances(h.checkpoint.profile),
        after=dict(cash=5800, dp=460),
        native_before="3" * 64,
        native_after="4" * 64,
    )
    values.update(changes)
    return wallet.operation(h, **values)


def signed(value):
    value = dict(value)
    value["operation"] = digest(
        json_bytes({k: v for k, v in value.items() if k != "operation"})
    )
    return value


def test_five_dp_purchase_and_refund_roundtrip_without_offer_or_rng_change(offered):
    old, services = offered
    original = old.encode()
    row = purchase(old)
    spent = wallet.apply(old, row)
    assert wallet.balances(spent.checkpoint.profile) == dict(cash=5800, dp=460)
    assert wallet.apply(spent, row) is spent
    assert (
        spent.parent == old.parent
        and spent.proof == old.proof
        and spent.selection == old.selection
    )
    for key in (
        "state",
        "unlocks",
        "frontend",
        "rng_words",
        "rng_front",
        "rng_rear",
        "rng_draws",
        "receipts",
        "earnings_receipt",
    ):
        assert getattr(spent.checkpoint, key) == getattr(old.checkpoint, key)
    changed = [
        i
        for i, (a, b) in enumerate(
            zip(old.checkpoint.profile, spent.checkpoint.profile)
        )
        if a != b
    ]
    assert changed == [0x1C]
    assert hub.decode_hub(spent.encode(), services) == spent
    refund = purchase(
        spent,
        ordinal=2,
        action="refund",
        before=dict(cash=5800, dp=460),
        after=dict(cash=5800, dp=465),
        native_before="4" * 64,
        native_after="5" * 64,
        refund_of=row["operation"],
    )
    restored = wallet.apply(spent, refund)
    assert (
        restored.checkpoint.profile == old.checkpoint.profile
        and restored.encode() != original
    )
    assert hub.decode_hub(restored.encode(), services) == restored
    assert (
        old.encode() == original
        and json.loads(original)["hub"]["schema"] == hub.RETAIL_SCHEMA
    )


def test_phone_reads_and_shop_spending_replay_together(offered):
    old, services = offered
    spent = wallet.apply(old, purchase(old))
    read = hub.read_message(spent, 0)
    assert hub.decode_hub(read.encode(), services) == read and read.reads == (0,)
    alternative = wallet.apply(hub.read_message(old, 0), purchase(old))
    assert alternative.encode() == read.encode()
    with pytest.raises(ValueError, match="economic migration"):
        hub.migrate_original_venues(read, services)


@pytest.mark.parametrize(
    "changes",
    [
        dict(bank="bad"),
        dict(index=True),
        dict(ordinal=0),
        dict(shop=6),
        dict(arguments=[]),
        dict(arguments=[-2147483649]),
        dict(after=dict(cash=5800, dp=466)),
        dict(after=dict(cash=5800, dp=465)),
        dict(after=dict(cash=-1, dp=460)),
        dict(after=dict(cash=5800, dp=True)),
        dict(native_after="3" * 64),
        dict(refund_of="a" * 64),
        dict(arguments=[0, False]),
        dict(arguments=[0, 1, 2]),
        dict(action="refund"),
        dict(action="income"),
        dict(before=dict(cash=5800, dp=10000000)),
    ],
)
def test_malformed_and_unearned_credits_cannot_enter_wallet(offered, changes):
    h, _ = offered
    with pytest.raises(ValueError):
        purchase(h, **changes)


def test_stale_or_wrong_offer_and_conflicting_repeated_callback_refuse(offered):
    h, _ = offered
    first = purchase(h)
    spent = wallet.apply(h, first)
    for row in (
        purchase(h, ordinal=2),
        signed(dict(first, parent="f" * 64)),
        signed(dict(first, offer="e" * 64)),
        purchase(
            spent,
            native_before="4" * 64,
            native_after="6" * 64,
            after=dict(cash=5800, dp=455),
        ),
    ):
        with pytest.raises(ValueError):
            wallet.apply(spent, row)
    assert wallet.balances(spent.checkpoint.profile)["dp"] == 460


def test_bank_character_episode_order_and_refund_provenance(offered):
    h, _ = offered
    first = purchase(h)
    spent = wallet.apply(h, first)
    for changes in (dict(bank="a" * 16), dict(index=1), dict(ordinal=1)):
        row = purchase(
            spent,
            ordinal=2,
            after=dict(cash=5800, dp=455),
            **{k: v for k, v in changes.items() if k != "ordinal"}
        )
        if "ordinal" in changes:
            row = signed(dict(row, ordinal=changes["ordinal"]))
        with pytest.raises(ValueError):
            wallet.apply(spent, row)
    second = purchase(spent, episode="6" * 64, after=dict(cash=5800, dp=455))
    later = wallet.apply(spent, second)
    with pytest.raises(ValueError, match="episode order"):
        wallet.apply(later, purchase(later, ordinal=3, after=dict(cash=5800, dp=450)))
    for changes in (
        dict(refund_of="f" * 64),
        dict(arguments=[1, 1]),
        dict(after=dict(cash=5800, dp=466)),
    ):
        kw = dict(
            ordinal=2,
            action="refund",
            after=dict(cash=5800, dp=465),
            refund_of=first["operation"],
        )
        kw.update(changes)
        with pytest.raises(ValueError):
            wallet.apply(spent, purchase(spent, **kw))
    refund = purchase(
        spent,
        ordinal=2,
        action="refund",
        after=dict(cash=5800, dp=465),
        refund_of=first["operation"],
    )
    refunded = wallet.apply(spent, refund)
    with pytest.raises(ValueError, match="already refunded"):
        wallet.apply(
            refunded,
            purchase(
                refunded,
                ordinal=3,
                action="refund",
                after=dict(cash=5800, dp=470),
                refund_of=first["operation"],
            ),
        )


def test_rehashed_outer_and_operation_cannot_hide_forged_balances(offered):
    h, services = offered
    spent = wallet.apply(h, purchase(h))
    outer = json.loads(spent.encode())
    row = outer["hub"]["wallet"][0]
    row["after"]["dp"] = 450
    outer["hub"]["wallet"][0] = signed(row)
    outer["sha256"] = digest(json_bytes(outer["hub"]))
    with pytest.raises(ValueError, match="does not reproduce"):
        hub.decode_hub(json_bytes(outer), services)
    outer = json.loads(spent.encode())
    outer["hub"]["wallet"] = []
    outer["sha256"] = digest(json_bytes(outer["hub"]))
    with pytest.raises(ValueError, match="wallet schema"):
        hub.decode_hub(json_bytes(outer), services)


def test_legacy_hub_bytes_do_not_gain_optional_fields(offered):
    h, services = offered
    outer = json.loads(h.encode())
    assert set(outer["hub"]) == {
        "schema",
        "parent",
        "checkpoint",
        "selection",
        "proof",
        "reads",
    }
    assert hub.decode_hub(h.encode(), services).encode() == h.encode()


def test_application_inherits_original_venue_policy_with_wallet_extension(offered):
    from campaign_app import inherit_hub_policy
    from types import SimpleNamespace

    h, _ = offered
    spent = wallet.apply(h, purchase(h))
    args = SimpleNamespace(retail_hub_offers=False)
    inherit_hub_policy(args, json.loads(spent.encode()))
    assert args.retail_hub_offers


def test_signed_native_save_uses_actual_cash_and_dp_offsets(offered):
    import struct
    from test_djtt_native_save_journal import profile
    from djtt_native_cap_photo import FILE_DELTA, _save

    h, _ = offered
    raw = bytearray(profile())
    struct.pack_into("<III", raw, FILE_DELTA + 0x20, 5800, 123456, 465)
    native = _save.resign(raw, _save.PORT_KEY)
    assert wallet.native_saved_balances(native) == dict(cash=5800, dp=465)
    wallet.require_saved_wallet(h, native)
    raw[FILE_DELTA + 0x28] ^= 1
    changed = _save.resign(raw, _save.PORT_KEY)
    with pytest.raises(ValueError, match="signed native wallet differs"):
        wallet.require_saved_wallet(h, changed)
    with pytest.raises(ValueError, match="signatures"):
        wallet.native_saved_balances(bytes(raw))


def test_wallet_keeps_its_own_copy_of_admitted_observation(offered):
    h, _ = offered
    row = purchase(h)
    spent = wallet.apply(h, row)
    before = spent.encode()
    row["before"]["dp"] = 999
    row["after"]["dp"] = 0
    assert spent.encode() == before


def test_refund_cannot_cross_episode_even_with_matching_bank_item_and_delta(offered):
    old, _ = offered
    first = purchase(old)
    spent = wallet.apply(old, first)
    refund = purchase(
        spent,
        episode="e" * 64,
        action="refund",
        after=dict(cash=5800, dp=465),
        native_before="4" * 64,
        native_after="5" * 64,
        refund_of=first["operation"],
    )
    with pytest.raises(ValueError, match="another episode"):
        wallet.apply(spent, refund)
    assert wallet.balances(spent.checkpoint.profile)["dp"] == 460
