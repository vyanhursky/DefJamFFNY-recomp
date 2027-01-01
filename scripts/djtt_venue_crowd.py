"""Translate verified PSP spectator positions to FFNY's stage declarations."""
import math
import re
import struct
from xml.etree import ElementTree as ET

from hd_assets import unpack_refpack


def native_crowd(donor, stem, archive):
    data = donor.get(stem + '.cpd')
    if data is None:
        return (), ()
    if len(data) < 4:
        raise ValueError('truncated PSP spectator position stream')
    count, = struct.unpack_from('<I', data)
    row = struct.Struct('<4fI')
    if len(data) != 4 + count * row.size or not 0 < count <= 16:
        raise ValueError('unexpected PSP spectator position count')

    def stock_section(xml, tag):
        name = tag.encode('ascii')
        sections = re.findall(rb'<' + name + rb'>.*?</' + name + rb'>', xml, re.S)
        section, = sections
        return ET.fromstring(section)

    foundation = unpack_refpack(archive['V2BG_02A.xml'])
    setup = tuple(stock_section(foundation, tag) for tag in
                  ('crowdsmodelratio', 'crowdvoltage', 'crowdgroup'))
    for node in setup[-1]:
        node.text = '1'
    placements = ET.Element('crowdposition')
    ET.SubElement(placements, 'counts').text = str(count)
    for index, (x, y, z, yaw, group) in enumerate(row.iter_unpack(data[4:]), 1):
        if group != 0 or not all(map(math.isfinite, (x, y, z, yaw))):
            raise ValueError('unqualified PSP spectator placement')
        actor = ET.SubElement(placements, 'crowd')
        ET.SubElement(actor, 'name').text = f'crowd_act1_C0_{index}'
        ET.SubElement(actor, 'translate').text = f'{x:.5f},{y:.5f},{z:.5f}'
        ET.SubElement(actor, 'rotate').text = f'0.00,{yaw:.5f},0.00'
    return (placements,), setup
