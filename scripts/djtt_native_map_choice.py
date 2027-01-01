"""Admit an observed native Map choice, independently of QA navigation input.

The cached full source view is immutable except for observed phone read flags.
No preferred venue, directional input, offer refresh or combat result is
selected here. A stale native choice waits for its explicit read-view binding.
"""
from djtt_story_campaign import digest


class MapChoice:
    def __init__(self,sync):
        self.sync=sync
        self.claimed=False

    def ready(self):
        s=self.sync
        if self.claimed or not s.synced or s.reader.pending is not None or s.reader.cycle!=s.reader.ids or s.selection is None:
            return None
        token=digest(s.accepted.encode())
        if s.selection_token!=token:
            return None
        venue=next((v for v in s.source['native_venues']if v['source_id']==s.selection['source']and v['fe_id']==s.selection['pin']),None)
        if venue is None:
            raise ValueError('actual native Map choice is not an offered qualified venue')
        return dict(venue=dict(venue),selection=dict(text=s.selection['text'],log_end=s.selection['log_end']),hub_sha256=token,read_sync=s.report())

    def claim(self):
        proof=self.ready()
        if proof is None:
            raise ValueError('native Map choice is absent, consumed or waiting for observed reads')
        self.claimed=True
        return proof
