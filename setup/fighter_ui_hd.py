"""Content-addressed texture-v1 overlays for Fighter PNGs."""
import hashlib
import io
import re
import tempfile
from pathlib import Path

from mods import ordinary_path,check,durable_rename,safe_relative,validate_textures,preserve_generated
PREFIX='fighter-ui-hd/'


def validate_sources(sources):
    check(type(sources) is dict and 0 < len(sources) <= 64, 'Invalid fighter HD texture set')
    for identity, spec in sources.items():
        check(type(identity) is str and re.fullmatch('[0-9a-f]{64}', identity), 'Invalid native texture ID')
        check(type(spec) is dict and set(spec) == {'path', 'sha256'}, 'Invalid fighter HD texture descriptor')
        safe_relative(spec['path'])
        check(spec['path'].endswith('.png'), 'Fighter HD textures must be PNG')
        check(type(spec['sha256']) is str and re.fullmatch('[0-9a-f]{64}', spec['sha256']), 'Invalid fighter HD PNG hash')


def read_sources(root, sources):
    from PIL import Image
    validate_sources(sources)
    root = ordinary_path(root)
    output = {}
    remaining_pixels = 64 * 1024**2
    for identity, spec in sources.items():
        path = ordinary_path(root.joinpath(*safe_relative(spec['path'])))
        check(path.is_relative_to(root), 'Fighter HD texture escapes its package')
        limit = 16 * 1024**2
        with path.open('rb') as stream:
            raw = stream.read(limit + 1)
        check(0 < len(raw) <= limit and hashlib.sha256(raw).hexdigest() == spec['sha256'],
              'Fighter HD PNG hash or size differs')
        with Image.open(io.BytesIO(raw)) as picture:
            width, height = picture.size
            check(picture.format == 'PNG' and not getattr(picture, 'is_animated', False)
                  and 32 <= width <= 2048 and 32 <= height <= 2048, 'Unsupported fighter HD PNG')
            remaining_pixels -= width * height
            check(remaining_pixels >= 0, 'Fighter HD PNGs exceed 64 megapixels per pack')
            picture.verify()
        output[identity] = raw
    return output


def compile_hd(portraits, texture_sets=()):
    images={}
    def merge(layer):
        for identity, png in layer.items():
            check(identity not in images or images[identity] == png, 'Conflicting fighter HD art for one native texture')
            images[identity] = png
    remaining = 128 * 1024**2
    for layer in texture_sets:
        remaining -= sum(len(png) for identity, png in layer.items() if identity not in images)
        check(remaining >= 0, 'Fighter HD overrides exceed 128 MiB')
        merge(layer)
    for portrait in portraits.values():
        merge(getattr(portrait, 'hd_images', {}))
    if not images:return {},{}
    check(len(images) <= 4096, 'Too many compiled fighter HD textures')
    files={PREFIX+'textures/'+key+'.png':value for key,value in sorted(images.items())}
    text='[pack]\nschema = 1\nname = Fighter UI art\npng_mips = opacity\n\n[textures]\n'+''.join(key+' = textures/'+key+'.png\n' for key in sorted(images))
    files[PREFIX+'manifest.ini']=text.encode()
    return files,{name:hashlib.sha256(data).hexdigest() for name,data in files.items()}


def validate_hd_files(report,resources):
    hashes=report.get('portrait_hd_files',{})
    check(type(hashes) is dict and len(hashes)<=4097,'Invalid fighter HD UI file set')
    if not hashes:return set()
    check(PREFIX+'manifest.ini' in hashes,'Fighter HD UI needs its manifest')
    for relative,digest in hashes.items():
        check(relative==PREFIX+'manifest.ini' or re.fullmatch(re.escape(PREFIX)+r'textures/[0-9a-f]{64}\.png',relative),'Invalid fighter HD UI cache path')
        check(relative in resources and hashlib.sha256(resources[relative]).hexdigest()==digest,'Fighter HD UI cache receipt differs')
    return set(hashes)


def stage(cache,report,mods,*,repair=False):
    hashes=report.get('portrait_hd_files',{})
    if not hashes:return None
    from fighter_registry import fingerprint
    mods=ordinary_path(mods);mods.mkdir(parents=True,exist_ok=True)
    name='fighter-ui-'+fingerprint(hashes)[:24];destination=ordinary_path(mods/name)
    payload={}
    for relative,digest in hashes.items():
        path=ordinary_path(Path(cache)/relative)
        raw=path.read_bytes()
        check(hashlib.sha256(raw).hexdigest()==digest,'Compiled HD UI changed before activation')
        payload[relative.removeprefix(PREFIX)]=raw
    def verify(folder):
        actual={p.relative_to(folder).as_posix() for p in folder.rglob('*') if ordinary_path(p).is_file()}
        check(actual==set(payload),'Generated HD UI folder has unexpected files')
        check(all((folder/n).read_bytes()==raw for n,raw in payload.items()),'Generated HD UI folder changed')
        validate_textures(folder)
    if destination.exists():
        try:
            verify(destination)
        except (ValueError, FileNotFoundError):
            if not repair:
                raise
        else:
            return destination
    with tempfile.TemporaryDirectory(prefix='.fighter-ui-stage-',dir=mods) as temporary:
        folder=Path(temporary)/name;folder.mkdir()
        for relative,raw in payload.items():
            path=folder/relative;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
        verify(folder)
        if repair:
            preserve_generated(destination)
        durable_rename(folder,destination)
    verify(destination);return destination
