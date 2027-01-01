"""Present the source's pre-creator EV0933 dialogue without a campaign checkpoint."""
from pathlib import Path
from types import SimpleNamespace

from djtt_comic_presentation import ComicPresentation, card
from djtt_full_portraits import FullPortraits
from djtt_story import event_dialogue
from djtt_story_campaign import digest, json_bytes, write_once
from djtt_story_campaign_continuous import publish


class OpeningDialogue:
    def __init__(self, elf, assets, root, nonce):
        assets = Path(assets)
        raw = (assets/'maestro/eventdata/EV0933.bin').read_bytes()
        self.event = event_dialogue(raw)
        # The original selector returns EV0933 for sequence -1 without a stage.
        self.context = SimpleNamespace(state=b'\xff'*4 + bytes(4092))
        self.root = root
        self.presentation = ComicPresentation(assets, FullPortraits(Path(elf), assets), scroll=True)
        self.action = dict(event=933, source_event_sha256=digest(raw), id=digest(json_bytes({
            'episode': nonce, 'source': digest(raw), 'presentation': self.presentation.source})))
        self.index = 0
        self.show()

    def show(self):
        source = self.event['pages'][self.index]
        token = digest(json_bytes([self.action['id'], self.index]))
        body = '\n'.join(source['lines'][:source['declared_line_count']])
        page = dict(kind='dialogue', number=self.index, source_page=self.index,
                    speaker=source['speaker_slot'], body=body, token=token)
        picture = self.presentation.image(self.context, self.action, page)
        self.media = set()
        for kind, raw in (('rgba', picture['pixels']), ('typeface', picture['typeface'])):
            write_once(self.root/f'{token}.{kind}', raw)
            self.media.add((token, kind, digest(raw), len(raw)))
        self.token, self.lines = token, source['declared_line_count']
        publish(self.root/'card.txt', card(self.action, page, picture, 'THE TAKEOVER', 'Police station'))

    def advance(self, trace):
        if self.token not in trace.acks:
            return False
        views = [(offset, lines) for token, offset, lines in trace.dialogue_views if token == self.token]
        if (not self.media.issubset(trace.blobs) or self.token not in trace.typefaces or not views
                or views[-1] != (max(0, self.lines-5), self.lines)):
            raise ValueError('opening dialogue acknowledged without its original rendered page')
        self.index += 1
        if self.index == len(self.event['pages']):
            return True
        self.show()
        return False
