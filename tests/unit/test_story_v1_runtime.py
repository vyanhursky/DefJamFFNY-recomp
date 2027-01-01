"""The story adapter operates on the existing data-only campaign schema."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
from pathlib import Path
import sys
from threading import Event

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'setup')]
import campaign_pack
import story_v1_runtime
from story_v1_runtime import Progress, StoryRuntime
del sys.path[:2]


ROSTER = {'rival': 0, 'champion': 31, 'challenger': 45}
VENUES = {'dock': 4, 'gym': 9}


def pack():
    return {
        'schema': 1,
        'id': 'harbor',
        'name': 'Harbor Cup',
        'version': '1.0.0',
        'adapter': 'story-v1',
        'data': {
            'start': 'pier',
            'fights': {
                'pier': dict(title='At the pier', opponent='rival', venue='dock', win='final', loss='retry'),
                'final': dict(title='Final', opponent='champion', venue='gym', win='end', loss='rematch'),
                'rematch': dict(title='Last chance', opponent='challenger', venue='dock', win='final', loss='end'),
            },
        },
    }


def test_retry_branches_and_loss_end_survive_restart(tmp_path):
    manifest = pack()
    folder = tmp_path / manifest['id']
    folder.mkdir()
    (folder / 'campaign.json').write_bytes(json.dumps(manifest).encode())
    manifest = campaign_pack.load(folder)
    assert manifest['adapter'] == 'story-v1'
    root = tmp_path / 'progress'

    runtime = StoryRuntime(manifest, ROSTER, VENUES, root)
    first = runtime.next_match()
    assert (first.fight_id, first.title, first.opponent_id, first.venue_id, first.attempt) == (
        'pier', 'At the pier', 0, 4, 1,
    )
    assert not root.exists()
    retried = runtime.resolve_match(first, 'loss')
    assert retried == Progress(1, 'pier', 'pier', 'loss')
    assert runtime.resolve_match(first, 'loss') == retried
    with pytest.raises(ValueError, match='current story match'):
        runtime.resolve_match(first, 'win')

    resumed = StoryRuntime(manifest, ROSTER, VENUES, root)
    second = resumed.next_match()
    assert second == replace(first, attempt=2)
    resumed.resolve_match(second, 'win')
    final = resumed.next_match()
    assert (final.fight_id, final.opponent_id, final.venue_id, final.attempt) == ('final', 31, 9, 3)
    resumed.resolve_match(final, 'loss')
    last_chance = resumed.next_match()
    assert last_chance.fight_id == 'rematch'
    ended = resumed.resolve_match(last_chance, 'loss')
    assert ended == Progress(4, None, 'rematch', 'loss')
    assert resumed.resolve_match(last_chance, 'loss') == ended
    assert StoryRuntime(manifest, ROSTER, VENUES, root).next_match() is None


def test_win_end_and_separate_pack_versions_graphs_and_profiles(tmp_path):
    manifest = pack()
    root = tmp_path / 'player-a'
    runtime = StoryRuntime(manifest, ROSTER, VENUES, root)
    first = runtime.next_match()
    runtime.resolve_match(first, 'win')
    final = runtime.next_match()
    with pytest.raises(ValueError, match='win or loss'):
        runtime.resolve_match(final, 'draw')
    assert runtime.resolve_match(final, 'win') == Progress(2, None, 'final', 'win')

    version = dict(manifest, version='1.1.0')
    different_campaign = dict(manifest, id='river')
    changed_graph = pack()
    changed_graph['data']['fights']['pier']['title'] = 'A different pier'
    alternatives = [StoryRuntime(other, ROSTER, VENUES, root) for other in
                    (version, different_campaign, changed_graph)]
    alternatives.append(StoryRuntime(manifest, ROSTER, VENUES, tmp_path / 'player-b'))
    assert len({runtime.progress_path, *(other.progress_path for other in alternatives)}) == 5
    for other in alternatives:
        assert other.next_match().attempt == 1
        with pytest.raises(ValueError, match='current story match'):
            other.resolve_match(first, 'win')

    revision = json.loads(runtime.progress_path.read_bytes())
    alternatives[0].progress_path.write_text(json.dumps(revision), encoding='utf-8')
    with pytest.raises(ValueError, match='campaign identity differs'):
        alternatives[0].next_match()


@pytest.mark.parametrize(
    ('roster', 'venues', 'error'),
    [
        ({'rival': 0, 'champion': 31}, VENUES, 'roster ID: challenger'),
        (ROSTER, {'dock': 4, 'gym': True}, 'venue ID: gym'),
    ],
)
def test_unavailable_host_ids_refuse_before_progress(tmp_path, roster, venues, error):
    with pytest.raises(ValueError, match=error):
        StoryRuntime(pack(), roster, venues, tmp_path)
    assert not list(tmp_path.iterdir())


def test_result_follows_full_plan_and_failed_write_preserves_progress(tmp_path, monkeypatch):
    runtime = StoryRuntime(pack(), ROSTER, VENUES, tmp_path)
    first = runtime.next_match()
    with pytest.raises(ValueError, match='current story match'):
        runtime.resolve_match(replace(first, venue_id=20), 'win')

    def failed_write(path, content):
        raise OSError('simulated write failure')

    with monkeypatch.context() as patch:
        patch.setattr(story_v1_runtime, 'atomic', failed_write)
        with pytest.raises(OSError, match='simulated write failure'):
            runtime.resolve_match(first, 'win')
    assert runtime.next_match() == first
    assert runtime.resolve_match(first, 'win').fight_id == 'final'

    # A host roster update preserves the logical position. A plan issued
    # with old native IDs cannot settle a match under the new host mapping.
    changed = StoryRuntime(pack(), dict(ROSTER, champion=32), VENUES, tmp_path)
    assert changed.next_match().opponent_id == 32
    with pytest.raises(ValueError, match='current story match'):
        changed.resolve_match(runtime.next_match(), 'win')


def test_corrupt_transition_is_not_treated_as_a_new_game(tmp_path):
    runtime = StoryRuntime(pack(), ROSTER, VENUES, tmp_path)
    runtime.resolve_match(runtime.next_match(), 'win')
    saved = json.loads(runtime.progress_path.read_bytes())
    saved['fight_id'] = 'rematch'
    runtime.progress_path.write_text(json.dumps(saved), encoding='utf-8')
    with pytest.raises(ValueError, match='position differs'):
        runtime.next_match()


def test_competing_results_cannot_overwrite_the_committed_match(tmp_path, monkeypatch):
    first = StoryRuntime(pack(), ROSTER, VENUES, tmp_path)
    second = StoryRuntime(pack(), ROSTER, VENUES, tmp_path)
    plan = first.next_match()
    entered, release = Event(), Event()
    write = story_v1_runtime.atomic

    def hold_write(path, content):
        entered.set()
        assert release.wait(5)
        write(path, content)

    monkeypatch.setattr(story_v1_runtime, 'atomic', hold_write)
    with ThreadPoolExecutor() as threads:
        winner = threads.submit(first.resolve_match, plan, 'win')
        try:
            assert entered.wait(5)
            with pytest.raises(OSError):
                second.resolve_match(plan, 'loss')
        finally:
            release.set()
        assert winner.result().fight_id == 'final'
    with pytest.raises(ValueError, match='current story match'):
        second.resolve_match(plan, 'loss')
