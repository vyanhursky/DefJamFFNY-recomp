"""Verify the generated Message Center against a local retail archive."""
import os
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'setup')]

from djtt_native_shared_phone_assets import MOVIE, patch_movie
from fighter_apt import disassemble_block, parse_character, parse_const
from hd_assets import archive_entries, unpack_refpack


@pytest.fixture(scope='module')
def phone_movies():
    data = os.environ.get('DEFJAM_DATA')
    archive = Path(data) / 'extracted/screens/screens.viv' if data else None
    if archive is None or not archive.is_file():
        pytest.skip('set DEFJAM_DATA to verify the recipe against your FFNY dump')
    outer = dict(archive_entries(archive.read_bytes()))
    parts = dict(archive_entries(unpack_refpack(outer[MOVIE])))
    original = parts['msgCentr.apt'], parts['msgCentr.const']

    def decode(raw, const):
        entry, rows = parse_const(const)
        first_frame = parse_character(raw, entry)['frames'][0]
        return [disassemble_block(raw, action['instructions_at'], rows)
                for kind, action in first_frame if kind == 'Action']

    return (decode(*original),
            decode(*patch_movie(*original)[:2]),
            decode(*patch_movie(*original, takeover=True)[:2]))


def opcodes(instructions, begin, end):
    return [row for row in instructions if begin <= row.offset < end]


def references(row, value):
    return any(repr(value) in operand for operand in row.operands)


def test_portrait_helper_is_defined_before_first_required_page(phone_movies):
    original, shared, takeover = phone_movies
    helper, setup = takeover
    assert helper[0].name == 'DefineFunction'
    assert references(helper[0], 'djttMessagePortrait')
    assert helper[0].offset > setup[0].offset
    assert original[0][0].offset == shared[0][0].offset == setup[0].offset
    assert shared[1][0].name == 'DefineFunction'

    portrait, = opcodes(setup, 0x30d9, 0x30db)
    assert references(portrait, 'djttMessagePortrait')
    # Both paths still call the same popup renderer. It now resolves the
    # fourth content field in the very first automatic call as well.
    for addr in (0x3835, 0x39a0):
        execute, = opcodes(setup, addr, addr + 2)
        assert references(execute, 'executeMessage')
    assert any(references(row, 'getID') for row in helper)


def test_newest_first_keeps_content_paired_and_required_scan_chronological(phone_movies):
    _, shared, (helper, setup) = phone_movies
    # Initial load and reload after SetMessageRead go through the same wrapper.
    for addr in (0x31ec, 0x36c6):
        (new,), (old,) = (opcodes(actions, addr, addr + 2) for actions in (setup, shared[0]))
        assert references(new, 'djttNewestFirst')
        assert references(old, 'getStoryElements')
    strings = [row.operands[0] for row in helper if row.name == 'EA_PushString']
    wrapper = strings.index("string='getStoryElements'")
    assert strings[wrapper:wrapper + 7] == [
        "string='getStoryElements'", "string='_root'", "string='aMessages'",
        "string='djttReverseRows'", "string='_root'", "string='messageContent'",
        "string='djttReverseRows'",
    ]

    # Required pages scan length - 1 through 0 and keep the original
    # force/read filters and selected-ID callbacks at the same call sites.
    scan = opcodes(setup, 0x37c1, 0x37d4)
    assert [row.name for row in scan] == [
        'EA_PushConstantByte', 'EA_PushValueOfVar', 'EA_GetNamedMember',
        'EA_GetNamedMember', 'Decrement', 'DefineLocal', 'EA_PushValueOfVar',
        'EA_PushZero', 'LessThan2', 'BranchIfTrue',
    ]
    assert references(scan[3], 'length')
    assert scan[-1].branch_target == 0x381c
    step, _, repeat = opcodes(setup, 0x3815, 0x381c)
    assert step.name == 'Decrement'
    assert repeat.branch_target == scan[6].offset
    assert [(row.name, row.operands) for row in opcodes(setup, 0x37d4, 0x3811)] == [
        (row.name, row.operands) for row in opcodes(shared[0], 0x37d4, 0x3811)
    ]
