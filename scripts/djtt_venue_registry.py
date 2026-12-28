#!/usr/bin/env python3
"""Versioned venue registration and local Battle smoke test.

Generation 1 supports one additional registration backed by a complete stock
scene. It uses the original frontend dispatcher and installs no global override.
"""
import argparse
import hashlib
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import re

from djtt_animation import private_output
from test_evidence import digest, telemetry_events, tree_manifest

VERSION = 1
CLONE_KEY = 'djtt.probe.dragon_house'
RULES = 'normal-1v1'
CAPABILITIES = ('stock-scene', 'normal-1v1')
SCENE = 'V2BG_05A'
FRONTEND_ID = 8
MATCH_TYPE = 5
SOURCE_HASHES = {
    'default.xbe': '31cc0d11f7c656b1a6f337fdf7d9bbaac9df11c324a2fb881f7eb639d4be00c2',
    'venue.xml': '95f91e547eafefed60b0fad92cdd8e441d03cd668fe580510bb076d255517f1a',
    'assets/v2bg.viv': 'aeedbdaea3711dbc923b00bd5f31a472fe91bc2e861ca9fe9a8f76c74b9b3e26',
}
ARCHIVE_MEMBERS = (
    'V2BG_05A.xml', 'V2BG_05A_O.xml', 'V2BG_05A.cli', 'V2BG_05A.o', 'V2BG_05A.xsh',
)
LOADER_CALLS = {
    '00095B95': 'collision',
    '00095BF7': 'stage_environment',
    '000D8336': 'effects',
    '0006ED69': 'scene_resource',
}
LOADER_TRACE = re.compile(r'^\[TRACE\] -> .* \(0x001E46E0\)  from=([0-9A-F]{8}) esp=([0-9A-F]{8}) ', re.M)
LOADER_RETURN = re.compile(r'^\[TRACE\] <- .* \(0x001E46E0\)  esp=([0-9A-F]{8}) eax=([0-9A-F]{8}) ', re.M)
LOADER_ARGUMENT = re.compile(r'^\s*arg1 -> \[[0-9A-F]{8}\]:((?: [0-9A-F]{8}){12})$', re.M)
LOADER_PATH = re.compile(rb'assets[/\\]v2bg\.viv\|([A-Za-z0-9_.]+)', re.I)
REQUEST_LINE = re.compile(r'^\[START\] venue\(script\)=(-?\d+)\s+fighters\(', re.M)


@dataclass(frozen=True)
class VenueRequest:
    version: int
    key: str
    rules: str
    requires: tuple[str, ...] = ()


@dataclass(frozen=True)
class VenueBinding:
    version: int
    key: str
    rules: str
    capabilities: tuple[str, ...]
    package_sha256: str
    stock_scene: str
    host_frontend_id: int
    host_match_type: int


def manifest():
    return dict(schema='djtt-venue-pack-1', engine='djffny-ea073',
                key=CLONE_KEY, display_name='Dragon House registration probe',
                backend='stock-scene', scene=SCENE, rules=RULES,
                capabilities=list(CAPABILITIES), host_inputs=SOURCE_HASHES,
                scene_members=list(ARCHIVE_MEMBERS))


def verify_host(host):
    for name, expected in SOURCE_HASHES.items():
        path = host / name
        if not path.is_file() or digest(path) != expected:
            raise ValueError(f'missing or incompatible host venue input: {name}')


def manifest_bytes():
    return (json.dumps(manifest(), indent=2, sort_keys=True) + '\n').encode('utf-8')


def install(path, host):
    verify_host(host)
    output = private_output(path)
    if host.resolve() in output.parents:
        raise ValueError('install the venue manifest outside the original dump')
    with output.open('xb') as stream:
        stream.write(manifest_bytes())


def resolve(request, path, host):
    if type(request.version) is not int or request.version != VERSION:
        raise ValueError('incompatible venue request version')
    if request.key != CLONE_KEY:
        raise ValueError(f'unregistered venue key: {request.key}')
    if request.rules != RULES or any(item not in CAPABILITIES for item in request.requires):
        raise ValueError('venue does not support the requested rules or capabilities')
    if path is None or not path.is_file():
        raise ValueError(f'venue package is missing: {request.key}')
    expected = manifest_bytes()
    with path.open('rb') as stream:
        raw = stream.read(len(expected) + 1)
    if raw != expected:
        raise ValueError(f'incompatible venue package: {request.key}')
    verify_host(host)
    return VenueBinding(VERSION, request.key, request.rules, CAPABILITIES,
                        hashlib.sha256(raw).hexdigest(), SCENE, FRONTEND_ID, MATCH_TYPE)


def loader_resources(log):
    """Bind original path arguments to successful returns at measured call sites."""
    resources = []
    calls = list(LOADER_TRACE.finditer(log))
    for index, call in enumerate(calls):
        role = LOADER_CALLS.get(call[1])
        if role is None:
            continue
        end = calls[index + 1].start() if index + 1 < len(calls) else len(log)
        argument = LOADER_ARGUMENT.search(log, call.end(), end)
        returned = LOADER_RETURN.search(log, call.end(), end)
        if argument is None or returned is None or returned[1] != call[2] or int(returned[2], 16) == 0:
            continue
        raw = b''.join(int(word, 16).to_bytes(4, 'little') for word in argument[1].split())
        match = LOADER_PATH.fullmatch(raw.split(b'\0', 1)[0])
        if match is None:
            continue
        member = match[1].decode('ascii')
        if role == 'scene_resource':
            if member.casefold().endswith('_o.xml'):
                role = 'stage_objects'
            else:
                role = {'.o': 'geometry', '.xsh': 'materials', '.irr': 'lighting',
                        '.jdi': 'animation'}.get(Path(member).suffix.casefold(), role)
        resources.append(dict(role=role, member=member, caller=call[1]))
    return resources


def smoke(binding, output, seconds, require_result, trace_loader):
    import harness

    data = Path(harness.guarded_data_root(harness.data_dir()))
    before = tree_manifest(data / 'save')
    route = harness.ROUTES['fight-result' if require_result else 'fight']
    resolved = asdict(binding)
    print('[DJTT-VENUE-RESOLVED] ' + json.dumps(resolved, sort_keys=True), flush=True)
    environment = {'RECOMP_FE_INJECT': f'game.choosevenue#1=>Game.ChooseVenue({binding.host_frontend_id})',
                   'RECOMP_START_LOG': '1', 'RECOMP_TEST_OBSERVATIONS': '1'}
    if trace_loader:
        environment.update(RECOMP_TRACE_ARGS='2', RECOMP_TRACE_DEREF='1', RECOMP_TRACE_BUDGET='2500')
    run = harness.run_game(
        output.stem, stages=route['stages'], tail=route['tail'],
        shots='@game.startgame(,12,30,50', secs=seconds,
        until=route['until'], after=route['after'],
        env=environment, inherit_recomp=False,
    )
    faults = harness.run_faults(run)
    start_requests = [int(value) for value in REQUEST_LINE.findall(run.text)]
    records, invalid = telemetry_events(run.text)
    starts = [event for event in records if event['event'] == 'match_start']
    results = [event for event in records if event['event'] == 'result']
    damage_count = sum(event['event'] == 'damage' for event in records)
    resources = loader_resources(run.text) if trace_loader else []
    images = [harness.bmp_to_png(path) for path in run.shots()]
    restored = before == tree_manifest(data / 'save')
    if (start_requests != [binding.host_frontend_id] or invalid or
            [event['match_type'] for event in starts] != [binding.host_match_type]):
        faults.append('original StartGame request or physical match initialization differs')
    if trace_loader:
        expected = {'collision': '.cli', 'stage_environment': '.xml', 'effects': '.pfx',
                    'stage_objects': '_o.xml', 'geometry': '.o', 'materials': '.xsh'}
        actual = {(row['role'], row['member'].casefold()) for row in resources}
        if not {(role, binding.stock_scene.casefold() + ext) for role, ext in expected.items()} <= actual:
            faults.append('original venue resource paths differ or loader tracing was not enabled at lift time')
    if len(images) < 2 or not restored or not damage_count:
        faults.append('missing combat damage, captures, or complete save-tree hash match')
    if require_result and (not harness.reached(run.summary, route['until']) or len(starts) != 1 or
                           len(results) != 1 or results[0]['match'] != starts[0]['match'] or
                           results[0].get('decisive') is not True or results[0].get('time_up') is not False):
        faults.append('missing decisive result for the initialized match or native summary')
    observation = dict(resolved=resolved, original_startgame_fe_ids=start_requests,
                       actual_match_start=starts, actual_results=results, combat_damage_events=damage_count,
                       actual_loader_resources=resources, private_log=run.log,
                       images=[dict(path=path, sha256=digest(path)) for path in images],
                       complete_save_restored=restored, save_files=before,
                       build=run.identity, faults=faults)
    with output.open('x', encoding='utf-8') as stream:
        json.dump(observation, stream, indent=2, sort_keys=True)
        stream.write('\n')
    print('[DJTT-VENUE-OBSERVED] ' + json.dumps(dict(
        key=binding.key, original_startgame_fe_ids=start_requests, match_start=starts,
        result=results, loader_resources=resources, report=str(output), faults=faults)), flush=True)
    return 1 if faults else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='operation', required=True)
    prepare = sub.add_parser('install-probe', help='create the local manifest for the stock scene probe')
    prepare.add_argument('--host', required=True, type=Path)
    prepare.add_argument('--pack', required=True, type=Path)
    launch = sub.add_parser('run', help='resolve an additional key and run a guarded native Battle')
    launch.add_argument('--key', required=True)
    launch.add_argument('--rules', required=True)
    launch.add_argument('--pack', required=True, type=Path)
    launch.add_argument('--out', required=True, type=Path)
    launch.add_argument('--seconds', type=int, default=145)
    launch.add_argument('--require-result', action='store_true')
    launch.add_argument('--trace-loader', action='store_true',
                        help='require a diagnostic lift tracing 0x001E46E0')
    args = parser.parse_args()
    try:
        if args.operation == 'install-probe':
            install(args.pack, args.host)
            return 0
        if not 1 <= args.seconds <= 900:
            raise ValueError('seconds must be in 1..900')
        output = private_output(args.out)
        if output.exists():
            raise ValueError('venue run evidence already exists')
        repo = Path(__file__).resolve().parents[1]
        data = os.environ.get('DEFJAM_DATA')
        if not data or (Path(data) / 'extracted').resolve() != (repo / 'game').resolve():
            raise ValueError('DEFJAM_DATA/extracted must resolve to this checkout’s game directory')
        binding = resolve(VenueRequest(VERSION, args.key, args.rules, ('stock-scene',)), args.pack, repo / 'game')
        return smoke(binding, output, args.seconds, args.require_result, args.trace_loader)
    except (OSError, ValueError) as ex:
        parser.exit(2, f'{ex}\n')


if __name__ == '__main__':
    raise SystemExit(main())
