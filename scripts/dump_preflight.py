"""Bounded setup checks for user-selected game copies, before extraction or build."""
import hashlib
import importlib.util
import re
import struct


class DumpProblem(ValueError):
    def __init__(self, message, detail):
        super().__init__(message)
        self.detail = detail


SECTOR = 2048
ARCHIVES = (
    ('ZIP', (b'PK\x03\x04', b'PK\x05\x06', b'PK\x07\x08')),
    ('7z', (b'7z\xbc\xaf\x27\x1c',)),
    ('RAR', (b'Rar!\x1a\x07\x00', b'Rar!\x1a\x07\x01\x00')),
)
SUPPORTED = 'Choose the USA Xbox release of Def Jam: Fight for NY.'
TRY_AGAIN = 'Dump or copy the game again, then choose that copy.'
UNKNOWN_IMAGE = 'Setup could not recognize this disc image. Choose an uncompressed USA Xbox ISO or an extracted game folder.'


def read_at(stream, offset, size):
    stream.seek(offset)
    return stream.read(size)


def check_xbe(read, size, manifest):
    # XBE header and certificate offsets: https://xboxdevwiki.net/XBE
    header = read(0, 0x11c)
    malformed = 'The Xbox executable looks incomplete or damaged. ' + TRY_AGAIN
    if len(header) != 0x11c or header[:4] != b'XBEH':
        raise DumpProblem(malformed, 'Missing XBE header or magic')
    base = struct.unpack_from('<I', header, 0x104)[0]
    certificate = struct.unpack_from('<I', header, 0x118)[0]
    offset = certificate - base
    if not 0 <= offset <= size - 0xa4:
        raise DumpProblem(malformed, 'XBE certificate is outside the file')
    cert = read(offset, 0xa4)
    if len(cert) != 0xa4:
        raise DumpProblem(malformed, 'Short XBE certificate')
    title_id = struct.unpack_from('<I', cert, 8)[0]
    if title_id != int(manifest['title_id'], 16):
        title = cert[12:92].decode('utf-16-le', errors='replace').split('\0', 1)[0]
        title = ''.join(c for c in title if c.isprintable()).strip()
        game = f'This is “{title}”, a different Xbox game.' if title else 'This is a different Xbox game.'
        raise DumpProblem(f'{game} {SUPPORTED}', f'XBE title ID 0x{title_id:08X}')
    region = struct.unpack_from('<I', cert, 0xa0)[0]
    if region == 2:
        raise DumpProblem('This is the Japanese Xbox release. ' + SUPPORTED, 'XBE region 0x2')
    if region == 4:
        raise DumpProblem('This is the European (PAL) Xbox release. ' + SUPPORTED, 'XBE region 0x4')
    expected = manifest['xbe']
    # The small executable is the only file we hash here. Do not read beyond its
    # known size, even when a disc entry claims to be several gigabytes long.
    if size != expected['size'] or hashlib.sha256(read(0, size)).hexdigest() != expected['sha256']:
        raise DumpProblem('This Xbox copy has a different or damaged game executable. ' + SUPPORTED,
                          'XBE size or SHA-256 differs from the USA manifest')


def other_console(stream, header):
    # Raw GameCube: https://www.wiibrew.org/wiki/Wii_Disc
    if header[0x1c:0x20] == b'\xc2\x33\x9f\x3d':
        return 'GameCube'
    # Read only the ISO 9660 primary descriptor and bounded root directory.
    # https://ecma-international.org/publications-and-standards/standards/ecma-119/
    for sector in range(16, 32):
        descriptor = read_at(stream, sector * SECTOR, SECTOR)
        if len(descriptor) != SECTOR or descriptor[1:7] != b'CD001\x01' or descriptor[0] == 255:
            break
        if descriptor[0] == 1:
            root_sector = struct.unpack_from('<I', descriptor, 158)[0]
            root_size = struct.unpack_from('<I', descriptor, 166)[0]
            if struct.unpack_from('<H', descriptor, 128)[0] == SECTOR:
                return iso9660_console(stream, root_sector, root_size)
            break
    return None


def iso9660_console(stream, sector, size):
    root = read_at(stream, sector * SECTOR, min(size, 64 * SECTOR))
    ps2 = False
    offset = 0
    while offset < len(root):
        length = root[offset]
        if not length:
            offset = (offset // SECTOR + 1) * SECTOR
            continue
        entry = root[offset:offset + length]
        if len(entry) < 34 or length > SECTOR - offset % SECTOR or entry[32] > length - 33:
            break
        name = entry[33:33 + entry[32]].split(b';', 1)[0].upper()
        folder = entry[25] & 2
        if name == b'PSP_GAME' and folder:
            return 'PSP'
        if name == b'SYSTEM.CNF' and not folder:
            boot_sector, = struct.unpack_from('<I', entry, 2)
            boot_size, = struct.unpack_from('<I', entry, 10)
            boot = read_at(stream, boot_sector * SECTOR, min(boot_size, SECTOR))
            ps2 = bool(re.search(rb'(?mi)^\s*BOOT2\s*=', boot))
        offset += length
    return 'PlayStation 2' if ps2 else None


def check_image(path, manifest, xdvdfs_path):
    with path.open('rb') as stream:
        size = path.stat().st_size
        header = stream.read(32)
        for name, signatures in ARCHIVES:
            if header.startswith(signatures):
                raise DumpProblem(f'This is a {name} archive. Extract the game image or folder inside it first, '
                                  'then choose that.', f'{name} file signature')
        # CCI and CISO are documented at https://github.com/purelogiccode/XISOSharp/wiki/compression
        for magic, name in ((b'CCIM', 'CCI'), (b'CISO', 'CSO')):
            if header.startswith(magic):
                raise DumpProblem(f'This is a compressed disc image ({name}). Convert it to an uncompressed ISO '
                                  'first, then choose that.', f'{name} file signature')

        # Use the same partition layouts and root directory reader as extraction.
        spec = importlib.util.spec_from_file_location('setup_xdvdfs', xdvdfs_path)
        xdvdfs = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(xdvdfs)
        for base in xdvdfs.BASE_CANDIDATES:
            desc = read_at(stream, base + 32 * SECTOR, SECTOR)
            if desc.startswith(xdvdfs.MAGIC):
                break
        else:
            console = other_console(stream, header)
            if console:
                raise DumpProblem(f'This is a {console} disc image. {SUPPORTED}', f'{console} disc signature')
            raise DumpProblem(UNKNOWN_IMAGE, 'No XDVDFS descriptor at a supported partition offset')

        minimum = manifest['expected_total_bytes_approx']

        def incomplete(detail):
            available = (size - base) / 1e9
            raise DumpProblem(f'This Xbox image looks incomplete ({available:.2f} of at least '
                              f'{minimum / 1e9:.2f} GB of game data). {TRY_AGAIN}', detail)

        if len(desc) < 28:
            incomplete('Short XDVDFS volume descriptor')
        root_sector, root_size = struct.unpack_from('<II', desc, 20)
        if base + root_sector * SECTOR + root_size > size:
            incomplete('XDVDFS root directory extends past the image')
        if not 0 < root_size <= 256 * SECTOR:
            raise DumpProblem(UNKNOWN_IMAGE, f'Invalid XDVDFS root directory size {root_size}')

        with xdvdfs.Xiso(str(path)) as iso:
            entry = iso.find(manifest['xbe']['filename'])
        if not entry or entry.is_dir:
            raise DumpProblem('This Xbox image has no default.xbe. ' + TRY_AGAIN, 'No XBE in the XDVDFS root')
        offset = base + entry.sector * SECTOR
        if offset + entry.size > size:
            incomplete('XDVDFS default.xbe extends past the image')
        check_xbe(lambda start, length: read_at(stream, offset + start, length), entry.size, manifest)
        if size - base < minimum:
            incomplete('Image payload is smaller than the verified files')


def check_dump(path, manifest, xdvdfs_path):
    try:
        if path.is_dir():
            name = manifest['xbe']['filename']
            xbe = path / name
            if not xbe.is_file():
                # Offer only an immediate child and leave the choice to the player.
                children = sorted(p.name for p in path.iterdir() if p.is_dir() and (p / name).is_file())
                suggestion = (f'Choose the “{children[0]}” folder inside it.' if len(children) == 1 else
                              f'Choose a subfolder that contains {name}.' if children else
                              f'Choose the folder that contains {name}, or the disc image.')
                raise DumpProblem(f'This folder has no {name}. {suggestion}', 'Missing executable at folder root')
            with xbe.open('rb') as stream:
                check_xbe(lambda offset, size: read_at(stream, offset, size), xbe.stat().st_size, manifest)
            if any(not (path / name).exists() for name in manifest['required_paths']):
                raise DumpProblem('This extracted game folder is missing files. ' + TRY_AGAIN,
                                  'One or more required manifest paths are missing')
        elif path.is_file():
            check_image(path, manifest, xdvdfs_path)
        else:
            raise DumpProblem('Setup could not find your game copy. Choose the disc image or extracted folder again.',
                              f'Path does not exist or is not a regular file or folder: {path}')
    except OSError as exc:
        raise DumpProblem('Setup could not read your game copy. Check that the drive is connected and you can open '
                          'the file, then choose it again.', str(exc)) from exc
