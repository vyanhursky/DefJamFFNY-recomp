"""Build the portrait texture for the private Takeover Message Center movie."""
from io import BytesIO
from pathlib import Path
import struct

from djtt_story_campaign import digest

MOVIE = 'djttMail'
LABEL = 'TECK'  # None of the authored Takeover messages uses this stock frame.
DONOR_TEXTURE = b'87'


def texture(assets):
    from PIL import Image
    from djtt_assets import inflate, pak_entries
    from djtt_frontend_assets import dictionary

    packed = (Path(assets) / 'maestro/FE_COMMON.gz').read_bytes()
    archive = inflate(packed)
    member, = (archive[offset:offset + size] for name, offset, size in pak_entries(archive)
               if name == 'faceicon.txd')
    _, images = dictionary(member)
    photo = images['FI_83']
    if (photo['width'], photo['height']) != (32, 32):
        raise ValueError('O.G. source phone icon extent differs')
    # The original TECK shape samples the first 32 by 32 texels of its
    # 64 by 64 texture. Keep the portrait at its source size in that region.
    result = Image.new('RGBA', (64, 64))
    result.paste(Image.frombytes('RGBA', (32, 32), photo['pixels']), (0, 0))
    return result


def replace_icon(raw, image):
    from PIL import Image
    from hd_assets import shpx_images

    if digest(raw) != '8eb1951d4fdcfacfe0b8ed49a82c67a94715c1765f062d4e96b7d7966405cb30':
        raise ValueError('original phone texture archive differs')
    count = struct.unpack_from('<I', raw, 8)[0]
    directory = list(struct.iter_unpack('<4sI', raw[16:16 + count * 8]))
    (index, offset), = ((i, start) for i, (name, start) in enumerate(directory)
                       if name.rstrip() == DONOR_TEXTURE)
    word, width, height = struct.unpack_from('<IHH', raw, offset)
    if (word >> 8, word & 255, width, height) != (4128, 0x61, 64, 64):
        raise ValueError('original portrait texture layout differs')
    dds = BytesIO()
    image.save(dds, 'DDS', pixel_format='DXT3')
    encoded = dds.getvalue()
    if len(encoded) != 128 + 4096 or encoded[84:88] != b'DXT3':
        raise ValueError('Takeover portrait encoder did not preserve the native texture extent')
    start = offset + 16
    out = raw[:start] + encoded[128:] + raw[start + 4096:]
    (_, rendered), = shpx_images(out, indices={index})
    if rendered.tobytes() != Image.open(BytesIO(encoded)).convert('RGBA').tobytes():
        raise ValueError('Takeover portrait did not round-trip through the native texture archive')
    return out
