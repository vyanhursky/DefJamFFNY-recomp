"""Resolve a validated story-v1 pack and track its native match progression.

Load the manifest with the campaign package validator. The host supplies
trusted roster and venue ID maps and owns match dispatch and result detection.
Pass a player-specific progress root when profiles need independent progress.
"""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import stat

from campaign_slots import atomic, data as json_bytes, locked


PROGRESS_SCHEMA = 1
MAX_PROGRESS_BYTES = 8192


@dataclass(frozen=True)
class MatchPlan:
    campaign_id: str
    campaign_version: str
    definition: str
    scope: str
    attempt: int
    fight_id: str
    title: str
    opponent_id: int
    venue_id: int


@dataclass(frozen=True)
class Progress:
    revision: int
    fight_id: str | None
    previous_fight: str | None = None
    last_result: str | None = None


@dataclass(frozen=True)
class Fight:
    title: str
    opponent_id: int
    venue_id: int
    win: str
    loss: str

    def next_fight(self, fight_id, result):
        target = self.win if result == 'win' else self.loss
        if target == 'end':
            return None
        return fight_id if target == 'retry' else target


def _native_id(ids, key, kind):
    value = ids.get(key)
    if type(value) is not int or not 0 <= value <= 0xffffffff:
        raise ValueError(f'Unknown or invalid host {kind} ID: {key}')
    return value


def _ordinary(path, expected):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if not expected(info.st_mode) or (
        getattr(info, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0)
    ):
        raise ValueError(f'Unexpected story progress path: {path}')
    return True


class StoryRuntime:
    """An isolated version of one campaign as resolved by the current host."""

    def __init__(self, pack, roster, venues, progress_root):
        if type(pack.get('schema')) is not int or pack['schema'] != 1 or pack.get('adapter') != 'story-v1':
            raise ValueError('Expected a validated story-v1 campaign')
        self.campaign_id = pack['id']
        self.campaign_version = pack['version']
        graph = pack['data']
        self.start = graph['start']
        self.fights = {
            key: Fight(row['title'], _native_id(roster, row['opponent'], 'roster'),
                       _native_id(venues, row['venue'], 'venue'), row['win'], row['loss'])
            for key, row in graph['fights'].items()
        }
        identity = {'id': self.campaign_id, 'version': self.campaign_version, 'graph': graph}
        self.definition = hashlib.sha256(json_bytes(identity)).hexdigest()
        self._directory = Path(progress_root).resolve() / 'story-v1'
        self.progress_path = self._directory / (self.definition + '.json')
        self._lock_path = self.progress_path.with_suffix('.lock')
        self._scope = hashlib.sha256(os.fsencode(os.path.normcase(self.progress_path))).hexdigest()

    def progress(self):
        """Read the current position. A missing record starts at the first fight."""
        if not _ordinary(self._directory, stat.S_ISDIR) or not _ordinary(self.progress_path, stat.S_ISREG):
            return Progress(0, self.start)
        with self.progress_path.open('rb') as stream:
            raw = stream.read(MAX_PROGRESS_BYTES + 1)
        if len(raw) > MAX_PROGRESS_BYTES:
            raise ValueError('Story progress exceeds its size limit')
        saved = json.loads(raw)
        if not isinstance(saved, dict) or set(saved) != {
            'schema', 'definition', 'revision', 'fight_id', 'previous_fight', 'last_result',
        } or type(saved['schema']) is not int or saved['schema'] != PROGRESS_SCHEMA or (
            saved['definition'] != self.definition
        ):
            raise ValueError('Story progress format or campaign identity differs')

        state = Progress(saved['revision'], saved['fight_id'], saved['previous_fight'], saved['last_result'])
        if (type(state.revision) is not int or state.revision < 1
                or not isinstance(state.previous_fight, str) or state.previous_fight not in self.fights
                or state.last_result not in ('win', 'loss')
                or (state.revision == 1 and state.previous_fight != self.start)
                or state.fight_id != self.fights[state.previous_fight].next_fight(
                    state.previous_fight, state.last_result
                )):
            raise ValueError('Story progress position differs from the campaign graph')
        return state

    def _plan(self, fight_id, attempt):
        fight = self.fights[fight_id]
        return MatchPlan(self.campaign_id, self.campaign_version, self.definition, self._scope, attempt, fight_id,
                         fight.title, fight.opponent_id, fight.venue_id)

    def next_match(self):
        """Return the same plan until a result is committed, or None at the end."""
        state = self.progress()
        if state.fight_id is None:
            return None
        return self._plan(state.fight_id, state.revision + 1)

    def resolve_match(self, plan, result):
        """Commit a host-observed win or loss and return the new position.

        A repeated submission of the latest committed result is idempotent.
        Other results must match the full current plan, including its attempt.
        """
        if result not in ('win', 'loss'):
            raise ValueError('Expected a win or loss')
        if not _ordinary(self._directory, stat.S_ISDIR):
            self._directory.mkdir(parents=True, exist_ok=True)
            _ordinary(self._directory, stat.S_ISDIR)
        _ordinary(self._lock_path, stat.S_ISREG)
        with locked(self._lock_path):
            state = self.progress()
            if state.last_result == result and plan == self._plan(state.previous_fight, state.revision):
                return state
            if state.fight_id is None or plan != self._plan(state.fight_id, state.revision + 1):
                raise ValueError('Result does not match the current story match')
            next_fight = self.fights[state.fight_id].next_fight(state.fight_id, result)
            state = Progress(state.revision + 1, next_fight, state.fight_id, result)
            atomic(self.progress_path, json_bytes({
                'schema': PROGRESS_SCHEMA,
                'definition': self.definition,
                'revision': state.revision,
                'fight_id': state.fight_id,
                'previous_fight': state.previous_fight,
                'last_result': state.last_result,
            }))
            return state
