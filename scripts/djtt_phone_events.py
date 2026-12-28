"""Validate DJEV1 native phone/save facts without reading diagnostic stderr."""
from pathlib import Path
import re

from djtt_native_session_data import hexfield, nonce
from djtt_native_phone_reads import verify_source, messages, read_message
from djtt_story_campaign import digest

MAX_ROW = 384
MAX_ROWS = 100_000
KINDS = {'bind', 'reset', 'next', 'read', 'save', 'exit'}


def require(value, message):
    if not value:
        raise ValueError(message)


def number(raw, low, high):
    require(re.fullmatch(r'0|[1-9][0-9]{0,9}', raw) is not None, 'native event integer differs')
    value = int(raw)
    require(low <= value <= high, 'native event integer outside bound')
    return value


def records(path, bank, process):
    seen = {}
    previous = (0, None)
    with Path(path).open('rb') as f:
        while raw := f.readline(MAX_ROW):
            require(raw.endswith(b'\n') and len(raw) < MAX_ROW, 'truncated or oversized native event')
            try:
                header, campaign, owner, session, serial, episode, profile, seq, token, kind, a, b, extra = raw[:-1].decode('ascii').split(' ')
            except ValueError as error:
                raise ValueError('native event fields differ') from error
            require((header, campaign, owner, session) == ('DJEV1', 'djtt', bank, process), 'native event session/bank differs')
            seq = number(seq, 1, MAX_ROWS)
            if seq in seen:
                require(seen[seq] == raw, 'conflicting duplicate native event')
                continue
            require(seq == len(seen)+1, 'native event sequence gap or reordering')
            menu = number(serial, 1, 0xffffffff)
            index = number(profile, 0, 3)
            require(episode == nonce(process, menu) and hexfield(token, 64) and kind in KINDS, 'native event episode/source differs')
            a, b = number(a, 0, 4096), number(b, 0, 171)
            require((extra == '-') if kind in ('reset', 'next', 'read') else hexfield(extra, 64), 'native event payload differs')
            require(menu > previous[0] or (menu, index) == previous, 'native event changed episode order or profile')
            previous = (menu, index)
            seen[seq] = raw
            yield menu, index, seq, token, kind, a, b, extra, raw


EMPTY_CHAIN = '0'*64


def extend_chain(chain, raw):
    return digest(chain.encode('ascii') + raw)


def executed_boundary(request, operation):
    """Expected producer state after this exact Save follows the captured prefix."""
    seq = request['event_sequence'] + 1
    row = (f"DJEV1 djtt {request['bank']} {request['event_process']} {request['menu']} "
           f"{request['nonce']} {request['profile']} {seq} {request['token']} save "
           f"{request['ordinal']} 0 {operation}\n").encode('ascii')
    return seq, extend_chain(request['event_digest'], row)


def replay(hub, services, source, path, *, bank, process, serial, operation=None, boundary=None, require_exit=True):
    """Project the active capsule, checking each applied callback and actual Save.

    With operation=None this is the pre-dispatch projection: no Save evidence
    is required, and an already-dispatched active capsule is a refusal.
    """
    import hashlib
    verify_source(hub, services, source)
    expected = messages(hub, services)
    ids = [row['id'] for row in expected]
    flags = {row['id']: row['flag'] for row in expected}
    token = digest(hub.encode())
    profile = source['native_profile_index']
    require(source['schema'] == 'djtt-native-complete-source-inbox-2'
            and source['hub_sha256'] == token and source['original_queued_messages'] == len(ids), 'native event source snapshot differs')
    bound = saved = exited = False
    cycle = None
    reads = []
    events = []
    h = hashlib.sha256()
    chain = EMPTY_CHAIN
    last_sequence = 0
    save_boundary = None
    for menu, index, seq, observed_token, kind, a, b, extra, raw in records(path, bank, process):
        chain = extend_chain(chain, raw)
        last_sequence = seq
        if menu != serial:
            continue
        require(index == profile, 'native event selected another profile')
        if observed_token != token:
            require(not bound, 'native event crossed source capsule after binding')
            continue
        require(not exited, 'native event after executed exit')
        h.update(raw)
        if kind == 'bind':
            require(not bound and (a, b, extra) == (4, len(ids), source['phone_asset']['patched_archive_sha256']), 'native event source binding differs')
            bound = True
            continue
        require(bound, 'native event before source binding')
        if kind == 'reset':
            require(not saved and (a, b) == (0, 0) and (cycle is None or cycle == ids), 'native event queue reset differs')
            cycle = []
        elif kind == 'next':
            require(not saved and cycle is not None and len(cycle) < len(ids) and (a, b) == (ids[len(cycle)], flags.get(a)), 'native event queue row differs')
            cycle.append(a)
        elif kind == 'read':
            require(not saved and cycle == ids and a in flags and b == flags[a], 'native event read not bound to received row/flag')
            flags[a] = 3
            hub = read_message(hub, a)
            row = dict(kind='read', id=a, previous=b, log_end=seq)
            reads.append(row)
            events.append(row)
        elif kind == 'save':
            require(not saved and operation is not None and (a, extra) == operation and b == 0, 'native executed Save differs from staged operation')
            saved = True
            save_boundary = (seq, chain)
            events.append(dict(kind='save', log_end=seq))
        else:
            require(saved and (a, extra) == operation and b == 0, 'native executed exit differs from staged Save')
            exited = True
            events.append(dict(kind='exit', log_end=seq))
    require(bound and (cycle is None or cycle == ids), 'native events lack a complete source queue')
    if operation is not None:
        require(saved and (exited if require_exit else not exited), 'native events lack executed Save or have the wrong exit boundary')
    if boundary is not None:
        observed = save_boundary if operation is not None else (last_sequence, chain)
        require(boundary == observed, 'native event sequence or digest differs from the Save boundary')
    return hub, dict(schema='djtt-native-source-phone-read-replay-2', evidence_transport='DJEV1',
                     before_sha256=token, after_sha256=digest(hub.encode()), read_callbacks=reads,
                     events=events, received_ids=ids, native_saved=saved, native_exited=exited,
                     offer_refreshes=0, new_fights=0, new_credits=0, log_sha256=h.hexdigest())
