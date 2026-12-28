"""Data-only campaign packages. Runtime adapters are installed with the game."""
import json

from mod_catalogue import fields, require, slug, text, unique_object, version
from safe_fs import linked


CAPABILITY = 'campaigns-v1'
MAX_MANIFEST = 256 * 1024


def _takeover(identifier, data):
    # This adapter owns its verified donor format. A mod cannot redirect it to
    # a script, a different bank, or a different executable.
    require(identifier == 'djtt', 'The Takeover adapter requires the djtt ID')
    fields(data, 'edition')
    require(data['edition'] == 'usa', 'Unsupported Takeover edition')


def _story(identifier, data):
    """A finite branch of native FFNY fights with an optional retry on loss."""
    require(identifier != 'djtt', 'Reserved campaign ID')
    fields(data, 'start fights')
    slug(data['start'])
    fights = data['fights']
    require(isinstance(fights, dict) and 1 <= len(fights) <= 256, 'Expected 1 to 256 fights')
    require(data['start'] in fights, 'Missing first fight')
    for key, fight in fights.items():
        slug(key)
        require(key not in ('end', 'retry'), 'Reserved fight ID')
        fields(fight, 'title opponent venue win loss')
        text(fight['title'])
        require(len(fight['title'].encode()) <= 120, 'Fight title too long')
        # Logical identifiers are resolved against the host roster and arenas
        # at preparation time. No guest pointers, paths or raw menu commands.
        slug(fight['opponent'])
        slug(fight['venue'])
        for outcome in ('win', 'loss'):
            target = fight[outcome]
            slug(target)
            require(target in fights or target == 'end' or (outcome == 'loss' and target == 'retry'),
                    'Unknown fight transition')

    # Validate every node and require an ending after a finite series of wins.
    reachable, pending = set(), [data['start']]
    while pending:
        key = pending.pop()
        if key in reachable or key in ('retry', 'end'):
            continue
        reachable.add(key)
        pending.extend((fights[key]['win'], fights[key]['loss']))
    require(reachable == set(fights), 'Unreachable fight')
    complete = {'end'}
    for key in fights:
        path = set()
        while key not in complete:
            require(key not in path, 'Winning route has no ending')
            path.add(key)
            key = fights[key]['win']
        complete.update(path)


ADAPTERS = {'takeover-v1': _takeover, 'story-v1': _story}


def load(folder):
    """Return a validated data-only definition to the host adapter."""
    manifest = folder / 'campaign.json'
    require(not linked(folder) and not linked(manifest) and manifest.is_file()
            and manifest.stat().st_size <= MAX_MANIFEST, 'Missing or oversized campaign.json')
    require([p.name for p in folder.iterdir()] == ['campaign.json'], 'Unexpected campaign content')
    try:
        pack = json.loads(manifest.read_text('utf-8'), object_pairs_hook=unique_object)
    except RecursionError as error:
        raise ValueError('Excessive campaign nesting') from error
    fields(pack, 'schema id name version adapter data')
    require(type(pack['schema']) is int and pack['schema'] == 1, 'Unsupported campaign schema')
    slug(pack['id'])
    require(pack['id'] != 'ffny', 'Reserved campaign ID')
    text(pack['name'])
    require(len(pack['name'].encode()) <= 96 and '##' not in pack['name'], 'Invalid campaign name')
    version(pack['version'])
    slug(pack['adapter'])
    require(pack['adapter'] in ADAPTERS, 'Unsupported campaign adapter')
    ADAPTERS[pack['adapter']](pack['id'], pack['data'])
    return pack


def receipt(folder):
    pack = load(folder)
    return dict(category='campaigns', campaign_id=pack['id'], campaign_name=pack['name'],
                campaign_version=pack['version'], adapter=pack['adapter'],
                capabilities=[CAPABILITY, 'campaign-' + pack['adapter']], texture_ids=[], wide_ids=[])
