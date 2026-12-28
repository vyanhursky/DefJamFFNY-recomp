"""Read the user's original tutorial XML; no retail instructions live in source.

The audited file has a malformed declaration. Only that exact first line is
removed; the remaining XML and all ordered button triplets are validated.
Source records can be compared with a hashed, populated PSP tutorial capture.
"""
import struct
import xml.etree.ElementTree as ET
from pathlib import Path

from djtt_story_campaign import digest, json_bytes
from djtt_tutorial import GROUP_NAMES, require

XML_SHA = '00969c81bbfa00a59735e7f72ef925442f8aa81e49b4cf049d911ed15c09870f'
RECORD_BASES = (0x58, 0x4524, 0x6aac)
GLYPHS = {14: 'Cross', 15: 'Circle', 16: 'Triangle', 17: 'Square',
          18: 'L', 19: 'R', 21: 'D-pad', 22: 'Analog stick'}


def tutorial_catalog(raw):
    require(digest(raw) == XML_SHA, 'requires audited tutorial.xml')
    declaration, body = raw.decode('utf-8-sig').split('\n', 1)
    require(declaration.startswith('<?xml ') and declaration.rstrip().endswith('?>'), 'tutorial declaration differs')
    root = ET.fromstring(body)
    require(root.tag == 'TUTORIAL' and [e.tag for e in root] == ['ATTACK', 'DEFENCE', 'SPECIAL'], 'tutorial groups differ')
    rows = []
    for group, (branch, count) in enumerate(zip(root, (11, 6, 8))):
        require(len(branch) == count and all(e.tag == 'ITEM' for e in branch), 'tutorial group extent differs')
        for index, item in enumerate(branch):
            parts = list(item)
            require(parts and parts[0].tag == 'NAME', 'tutorial name missing')
            name = parts[0].text or ''
            lines, buttons, pos = [], [], 1
            require(0 < len(name.encode('utf-8')) < 18, 'tutorial name exceeds original storage')
            while pos < len(parts) and parts[pos].tag == 'STR':
                line = parts[pos].text or ''
                require(len(line.encode('utf-8')) < 54 and '\x00' not in line, 'tutorial line exceeds original storage')
                lines.append(line)
                pos += 1
            require(1 <= len(lines) <= 26, 'tutorial text count differs')
            while pos < len(parts):
                require([e.tag for e in parts[pos:pos+3]] == ['BTNTYPE', 'BTNLINE', 'BTNPOS'], 'tutorial button triplet differs')
                kind, line, x = [int(e.text) for e in parts[pos:pos+3]]
                require(kind in GLYPHS and 0 <= line < len(lines) and -222 <= x <= 480, 'tutorial button outside source bounds')
                buttons.append(dict(kind=kind, name=GLYPHS[kind], line=line, source_x=x,
                                    absolute_x_bits=struct.unpack('<I', struct.pack('<f', x+222))[0]))
                pos += 3
            require(len(buttons) <= 14, 'tutorial button capacity differs')
            rows.append(dict(id=len(rows)+1, group=group, group_name=GROUP_NAMES[group],
                             group_index=index, title=name, lines=lines, buttons=buttons,
                             record_offset=RECORD_BASES[group]+index*0x640))
    return dict(schema='djtt-tutorial-source-1', xml_sha256=XML_SHA, lessons=rows,
                instruction_lines=sum(len(r['lines']) for r in rows),
                glyphs=sum(len(r['buttons']) for r in rows))


def catalog_file(assets):
    return tutorial_catalog((Path(assets)/'maestro/FE_SSHOP/tutorial.xml').read_bytes())


def compare_capture(catalog, tutorial):
    require(len(tutorial) == 0x9cdc, 'tutorial capture extent differs')
    for row in catalog['lessons']:
        at = row['record_offset']
        def text(offset, size):
            value = tutorial[at+offset:at+offset+size]
            require(b'\0' in value, 'unterminated captured tutorial text')
            return value.split(b'\0', 1)[0].decode('utf-8')
        require(text(0, 18) == row['title'], 'captured tutorial title differs')
        require(struct.unpack_from('<2I', tutorial, at+0x590) == (len(row['lines']), len(row['buttons'])), 'captured tutorial counts differ')
        require([text(18+54*i, 54) for i in range(len(row['lines']))] == row['lines'], 'captured tutorial instructions differ')
        for index, button in enumerate(row['buttons']):
            values = tuple(struct.unpack_from('<I', tutorial, at+offset+4*index)[0] for offset in (0x598, 0x5d0, 0x608))
            require(values == (button['kind'], button['line'], button['absolute_x_bits']), 'captured button diagram differs')
    return dict(lessons=25, instruction_lines=catalog['instruction_lines'], glyphs=catalog['glyphs'],
                catalog_sha256=digest(json_bytes(catalog)), tutorial_sha256=digest(tutorial))


def display_text(value):
    """The current native card renderer is ASCII; source UTF-8 stays preserved."""
    return value.replace('\u2192', '->').encode('ascii', 'strict').decode('ascii')


def instruction_pages(lesson, size=6):
    require(type(size) is int and 1 <= size <= 8, 'instruction page size outside bound')
    pages = []
    for start in range(0, len(lesson['lines']), size):
        lines = [display_text(line) for line in lesson['lines'][start:start+size]]
        buttons = [f'Line {b["line"]+1}: {b["name"]}' for b in lesson['buttons'] if start <= b['line'] < start+size]
        pages.append('\n'.join(lines) + ('\n\nPSP diagram: ' + '; '.join(buttons) if buttons else ''))
    return pages
