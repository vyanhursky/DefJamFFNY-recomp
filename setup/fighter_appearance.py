"""General research appearance composition, with explicit unfulfilled gates.

New geometry/textures get a resource-owned native name and registrations. The
adapter rebuilds supported facial pose palettes in a verified donor envelope.
Other face layouts and render parameter semantics remain separate gates; no public launch capability
is implied by this module. All archive changes are composed in memory.
"""
import hashlib
import re

from fighter_archive import Archive, store
from fighter_assets import AssetError, unpack, MAX_ASSET
from fighter_cinematics import Cinematics
from fighter_elf import Model, ModelError
from fighter_entity import Entities, Entity
from fighter_geometry import Geometry
from fighter_registry import fingerprint, key
from fighter_render import RenderProgram
from fighter_resource_files import appearance_source, resource_name
from fighter_rig import Skeleton
from fighter_skin import Skin
from fighter_xsh import Textures
from fighter_model_compile import compile_geometry, layout, shape_bindings
from fighter_face import compile_palettes

MAX_APPEARANCE_BYTES = 256 * 1024**2
INJURY_TEXTURES = frozenset(('br01', 'br02'))


def require(condition, message):
    if not condition:
        raise AssetError(message)


def normalized_import(name):
    # Only per-object allocation identity and four-character texture identity
    # may differ. Shader/state expressions must otherwise match the own dump.
    return re.sub(r'SHAPENAME=[A-Za-z0-9_]{4},1;', 'SHAPENAME=XXXX,1;',
                  re.sub(r'UID=[0-9]+;', 'UID=0;', name))


def inherited_tape(model, geometry, donor, donor_name):
    """Recognize only the original unresolved tape references, never a new draw."""
    if donor_name not in ('V2IP_401A', 'V2IP_403A', 'V2IP_404A', 'V2IP_407A'):
        return set()
    retail = Geometry(donor)

    def bindings(obj, graph):
        symbols = {s for s in obj.imports if 'SHAPENAME=tape,1;' in s}
        sites = {at for at, ptr in obj.pointers.items() if ptr['symbol'] in symbols}
        rows = [(i, at + 8, items) for i, (at, name, items)
                in enumerate(shape_bindings(obj, graph)) if name == 'tape']
        require(len(symbols) == len(rows) == 1 and rows[0][2] == list(symbols),
                'Invalid retail tape table')
        return symbols, sites, rows[0][:2]

    symbols, sites, (index, table) = bindings(donor, retail)
    actual, references, (slot, current) = bindings(model, geometry)
    require(actual == symbols and slot == index and references == sites | {current},
            'Unverified tape texture reference')
    # Studio rebuilds start with a copy of the donor. Its original table and
    # draw remain in the payload even when cloth replaces the active groups.
    groups = [g for g in retail.groups if g['name'] == 'tape']
    require(len(groups) == 1 and len(groups[0]['render_resources']) == 1,
            'Unexpected retail tape material')
    draw = groups[0]['render_resources'][0]
    rm = retail.render_offsets[draw]
    commands = RenderProgram(donor, rm).matching(15)
    require(len(sites) == 2 and any(sites == {table, c.parameter + 4} for c in commands),
            'Unexpected retail tape draw')

    def draw_data(obj):
        for cmd in RenderProgram(obj, rm).commands:
            if cmd.opcode in (9, 14, 31):
                count, = obj.data_words(cmd.parameter, 1)
                stride = cmd.arguments[2] if cmd.opcode == 9 else 2 if cmd.opcode == 14 else 16
                size = count * stride
                start = obj.data_range(obj.local_pointer(cmd.parameter + 4, size), size)
                yield memoryview(obj.data)[start:start + size]
            elif cmd.opcode == 15:
                yield obj.pointers[cmd.parameter + 4]['symbol']

    for group in geometry.groups:
        for i in group['render_resources']:
            program = RenderProgram(model, geometry.render_offsets[i])
            if any(c.parameter is not None and c.parameter + 4 in references for c in program.commands):
                require(group == groups[0] and i == draw and geometry.render_offsets[i] == rm
                        and geometry.meshes[i] == retail.meshes[draw]
                        and list(draw_data(model)) == list(draw_data(donor)),
                        'Modified retail tape draw')
    return {'tape'}


class Appearance:
    def __init__(self, identifier, source, files, baseline, donor_model, budget=MAX_APPEARANCE_BYTES, *, packed_source=False):
        key(identifier); appearance_source(source)
        painted=source['format']=='eagl-appearance-png-1'
        require(set(files) == {'model', 'textures', 'face'}|({'images'} if painted else set()), 'Appearance needs all three data resources')
        for part, data in files.items():
            if part=='images':continue
            require(hashlib.sha256(data).hexdigest() == source[part]['sha256'], 'Appearance source hash changed')
        require(type(budget) is int and 0 < budget <= MAX_APPEARANCE_BYTES, 'Appearance data budget is exhausted')
        decoded, remaining = {}, budget
        for part, data in files.items():
            if part=='images':continue
            decoded[part] = unpack(data, maximum=min(MAX_ASSET, remaining))
            remaining -= len(decoded[part])
        self.hd_images={};png_receipt=None
        if painted:
            from fighter_appearance_png import paint
            decoded['textures'],self.hd_images,png_receipt=paint(decoded['textures'],source['images'],files['images'])
        model, face = Model(decoded['model'], packed_source=packed_source), Model(decoded['face'])
        studio = source['format'] == 'studio-cloth-1'
        self.injury_shapes = frozenset()
        # The Workshop names the two painted injury channels for per-costume
        # lookup. Ordinary render bindings still use the texture namespace.
        if painted and INJURY_TEXTURES <= source['images'].keys():
            body_shapes = set(Geometry(model, inspect_unreferenced_draws=packed_source).texture_shapes)
            face_shapes = {shape for name in face.imports
                           for shape in re.findall(r'(?:^|;)SHAPENAME=([A-Za-z0-9_]{4}),1;', name)}
            self.injury_shapes = INJURY_TEXTURES - body_shapes - face_shapes
        names = {key: value for key, value in source.get('shape_names', {}).items()
                 if key not in self.injury_shapes}
        if names:
            from fighter_texture_names import renamed
            model, decoded['textures'] = renamed(model, Textures(decoded['textures']), names)
            decoded['model'] = model.data
        geometry = Geometry(model, inspect_unreferenced_draws=packed_source)
        skin, skeleton = Skin(model), Skeleton(model)
        textures = Textures(decoded['textures'])
        require(set(textures.controls.values()) <= baseline.texture_controls,
                'Appearance texture controls need a verified retail template')
        original = Model(unpack(baseline.models.read(donor_model + '.o')))

        def validate_textures(obj, graph):
            allowed = baseline.shared_shapes
            if 'tape' in graph.texture_shapes and 'tape' not in textures.name_sites:
                allowed = allowed | inherited_tape(obj, graph, original, donor_model)
            graph.require_textures(textures, allowed)

        validate_textures(model, geometry)
        require(not set(map(normalized_import, model.imports | face.imports)) - baseline.imports,
                'Appearance imports require an unsupported native data library')
        programs = {RenderProgram(model, model.export_offset(name)).sha256
                    for name in model.exports if name.startswith('__RM:::')}
        require(programs <= baseline.programs, 'Appearance uses an unreviewed native render program')
        donor = Skeleton(original)
        require(skeleton.topology_sha256 == donor.topology_sha256 and skeleton.permutation == donor.permutation,
                'Appearance skeleton differs from its inherited animation rig')
        donor_face = unpack(baseline.models.read(donor_model + '_F.o'))
        face_receipt = None
        if decoded['face'] != donor_face:
            try:
                compiled_face, face_receipt = compile_palettes(face, Model(donor_face), len(skeleton.rows))
            except ModelError as error:
                raise AssetError('Unsupported authored facial palette: ' + str(error)) from error
            decoded['face'] = compiled_face.data
        if studio or geometry.unreferenced_draws:
            from fighter_studio_compile import compile_studio
            template_name = donor_model + '.o'
            compiled = compile_studio(model, geometry, Model(unpack(baseline.models.read(template_name))),
                                      resource_name(identifier) + '_alpha')
        else:
            compiled, template_name = baseline.compile_model(model, geometry, skeleton, resource_name(identifier))
        self.studio_cloth = studio or bool(geometry.unreferenced_draws)
        if studio or geometry.unreferenced_draws:
            require(set(map(normalized_import, compiled.imports)) <= baseline.imports,
                    'Rebuilt Studio model requires an unverified import')
        validate_textures(compiled, Geometry(compiled))
        decoded['model'] = compiled.data
        self.identifier, self.donor = identifier, source['donor']
        self.texture_shapes = {image['name']: image['content_sha256'] for image in textures.images}
        self.name, self.donor_model = resource_name(identifier), donor_model
        self.source_sha256 = fingerprint(source)
        self.baseline_sha256 = baseline.sha256
        self.files = {self.name + suffix: store(decoded[part])
                      for part, suffix in [('model', '.o'), ('textures', '.xsh'), ('face', '_F.o')]}
        self.byte_count = sum(map(len, self.files.values())) + sum(map(len,self.hd_images.values()))
        require(self.byte_count <= budget, 'Composed appearance data exceeds its aggregate budget')
        self.summary = {'resource': identifier, 'native_name': self.name, 'donor': self.donor,
                        'source_sha256': self.source_sha256, 'baseline_sha256': baseline.sha256,
                        'decoded_sha256': {part: hashlib.sha256(data).hexdigest() for part, data in decoded.items()},
                        'topology_sha256': skeleton.topology_sha256,
                        'face_policy': 'typed-pose-palettes' if face_receipt else 'verified-retail-donor',
                        'face_compilation': face_receipt,
                        'render_control_policy': 'verified-retail-template', 'render_template': template_name,
                        'texture_control_policy': 'verified-retail-template',
                        'texture_shape_names': names,
                        'injury_texture_shapes': sorted(self.injury_shapes),
                        'png_import':png_receipt,
                        'runtime_ready': False, 'render_parameters_validated': False}


_last_catalog = None


def verified_catalog(files, pins):
    """One process-local entry shared by staging and final composition.

    Hash the actual immutable bytes on every lookup. Never accept a disk index
    or a cache hit based only on paths, timestamps or caller-provided pins.
    """
    global _last_catalog
    require(all(type(data) is bytes for data in files.values()), 'Expected immutable retail assets')
    identity = (fingerprint(pins), tuple(sorted((key, hashlib.sha256(data).digest())
                                                for key, data in files.items())))
    previous = _last_catalog
    if previous is not None and previous[0] == identity:
        return previous[1]
    catalog = AppearanceBaseline(files, pins)
    _last_catalog = (identity, catalog)
    return catalog


class AppearanceBaseline:
    def __init__(self, files, pins):
        expected = {'models': 'v2ip_sha256', 'shared': 'blingfx_sha256', 'entities': 'entities_sha256',
                    'cinematics': 'nis_sha256', 'banks': 'v2ta_sha256'}
        require(set(files) == set(expected), 'Incomplete original appearance resources')
        for name, pin in expected.items():
            require(isinstance(files[name], bytes) and hashlib.sha256(files[name]).hexdigest() == pins.get(pin),
                    'Appearance adapter requires hash-verified original ' + name)
        self.sha256 = fingerprint({name: pins[pin] for name, pin in expected.items()})
        self.models = Archive(files['models'])
        self.entities = Entities(files['entities'], pins['entities_sha256'])
        self.cinematic_archive = Archive(files['cinematics'])
        xml = unpack(self.cinematic_archive.read('assets/IntroExtro.xml'))
        self.cinematics = Cinematics(xml, pins['intro_extro_sha256'])
        self.banks = {entry.name[:-4] for entry in Archive(files['banks']).entries if entry.name.endswith('.viv')}
        shared = Textures(unpack(Archive(files['shared']).read('assets/blingtex.xsh')))
        self.shared_shapes = {image['name'] for image in shared.images}
        self.texture_controls = set(shared.controls.values())
        self.texture_shapes = {}
        self.reserved_names = set()
        for textures in [shared] + [Textures(unpack(self.models.read(entry.name)))
                                   for entry in self.models.entries if entry.name.endswith('.xsh')]:
            self.reserved_names.update(textures.name_sites)
            self.texture_controls.update(textures.controls.values())
            for image in textures.images:
                self.texture_shapes.setdefault(image['name'], set()).add(image['content_sha256'])
        self.programs, self.imports, self.templates = set(), set(), {}
        for entry in self.models.entries:
            if not entry.name.endswith('.o'):
                continue
            model = Model(unpack(self.models.read(entry.name)))
            self.imports.update(map(normalized_import, model.imports))
            self.programs.update(RenderProgram(model, model.export_offset(name)).sha256
                                 for name in model.exports if name.startswith('__RM:::'))
            if any(name.startswith('__Model:::') for name in model.exports):
                try:
                    geometry, skeleton = Geometry(model), Skeleton(model)
                    Skin(model)
                except ModelError:
                    continue  # Unsupported original layouts are not templates.
                signature = fingerprint([layout(geometry), skeleton.topology_sha256])
                self.templates.setdefault(signature, []).append((entry.name, model))

    def compile_model(self, model, geometry, skeleton, native_name=None):
        signature = fingerprint([layout(geometry), skeleton.topology_sha256])
        failures = []
        for name, template in sorted(self.templates.get(signature, []), key=lambda pair: pair[0]):
            try:
                return compile_geometry(model, template, native_name), name
            except ModelError as error:
                failures.append(str(error))
        detail = failures[0] if failures else 'No verified retail template has this material/render layout'
        raise AssetError('Appearance geometry cannot be compiled: ' + detail)

    def compose(self, appearances):
        require(isinstance(appearances, dict) and len(appearances) <= 16384, 'Invalid appearance resource set')
        additions, entities, cinematics = {}, [], []
        shapes = {name: (set(values), 'retail') for name, values in self.texture_shapes.items()}
        local_injury_shapes = {name for appearance in appearances.values() if type(appearance) is Appearance
                               for name in appearance.injury_shapes}
        used = 0
        for identifier, appearance in sorted(appearances.items()):
            require(type(appearance) is Appearance and appearance.identifier == identifier
                    and appearance.baseline_sha256 == self.sha256, 'Appearance belongs to a different resource or baseline')
            require(not additions.keys() & appearance.files.keys(), 'Appearance resource names collide')
            for name, digest in appearance.texture_shapes.items():
                if name in appearance.injury_shapes:
                    continue
                require(name not in INJURY_TEXTURES or name not in local_injury_shapes,
                        'Shared texture binding conflicts with a local injury texture: ' + name)
                if name in shapes:
                    values, owner = shapes[name]
                    require(values == {digest}, 'Texture shape ' + name + ' conflicts between ' + owner
                            + ' and ' + identifier + '; rename the shape in both model and texture data')
                else:
                    shapes[name] = ({digest}, identifier)
            used += appearance.byte_count
            require(used <= MAX_APPEARANCE_BYTES, 'Appearance snapshot exceeds its aggregate data budget')
            additions.update(appearance.files)
            entities.append(Entity(appearance.name, appearance.name, appearance.name))
            cinematics.append(self.cinematics.inherit(appearance.name, appearance.donor_model))
        # Validate registrations before allocating the much larger model archive.
        entity = self.entities.compose(entities)
        cinematic = self.cinematics.compose(cinematics, self.banks)
        return {'assets/v2ip.viv': self.models.compose(additions=additions), 'assets/entity.xml': entity,
                'assets/nis.viv': self.cinematic_archive.compose(replacements={'assets/IntroExtro.xml': store(cinematic)})}
