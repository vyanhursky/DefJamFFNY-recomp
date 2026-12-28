"""Optional source paper for Rollins' EV0000 introduction only.

The combat stream's TutorialRuntime, lessons and detector contract stay intact.
Source media is rebuilt from the supplied dump and bound to the saved seed;
replay follows the saved policy, including for older text-only sessions.
"""
from types import SimpleNamespace
from djtt_comic_presentation import ComicPresentation, card, scroll_requests
from djtt_full_portraits import FullPortraits
from djtt_prefight_source import event_id
from djtt_story_campaign import digest, json_bytes, write_once
from djtt_story_campaign_continuous import publish
from djtt_tutorial import require, HEX
from djtt_tutorial_campaign import seed_bytes
from djtt_tutorial_native import TutorialRuntime

POLICY = 'djtt-source-tutorial-introduction-1'


def validate_options(args):
    if getattr(args, 'source_tutorial_dialogue', False):
        require(all(getattr(args, key, False) for key in
                    ('source_dialogue', 'source_dialogue_scroll', 'takeover_ui')),
                'source tutorial dialogue requires source dialogue, scroll and Takeover UI')


class TutorialPaper:
    def __init__(self, services, seed):
        services.validate(seed)
        self.seed, self.services = seed, services
        self.cp = SimpleNamespace(state=seed['pages']['state'],
                                  profile=seed['pages']['profile'][:8192], sources=seed['sources'])
        require(event_id(self.cp.state) == 0, 'tutorial introduction must use actual EV0000')
        self.presentation = ComicPresentation(services.assets,
            FullPortraits(services.elf, services.assets), scroll=True)
        self.source = digest(json_bytes(dict(policy=POLICY,
            seed_sha256=digest(seed_bytes(seed)), presentation=self.presentation.source)))
        self.configuration = dict(policy=POLICY, source=self.source)
        self.action = dict(id=self.source, event=0,
                           source_event_sha256=services.sources['tutorial_dialogue'])

    def materials(self, value, number):
        require(value['phase'] == 'intro' and len(value['options']) == 1 and
                value['options'][0]['action']['kind'] == 'confirm',
                'tutorial paper is restricted to introduction confirmation')
        require(type(number) is int and 0 <= number < len(self.services.intro['pages']),
                'tutorial introduction source page differs')
        source = self.services.intro['pages'][number]
        body = '\n'.join(source['lines'][:source['declared_line_count']])
        require(value['body'] == body and HEX.fullmatch(value['token']),
                'tutorial introduction body/token differs')
        page = dict(kind='dialogue', number=number, source_page=number,
                    speaker=source['speaker_slot'], body=body, token=value['token'])
        picture = self.presentation.image(self.cp, self.action, page)
        raw = card(self.action, page, picture, value['title'], value['subtitle'])
        record = dict(policy=POLICY, source=self.source, token=value['token'],
                      source_page=number, card_sha256=digest(raw), evidence=picture['evidence'])
        return raw, picture, record, scroll_requests(page)

    def verify(self, root, value, number, trace):
        token = value['token']; raw, picture, record, keys = self.materials(value, number)
        require((root/'views'/(token+'.card')).read_bytes() == raw and
                (root/'views'/(token+'.paper.json')).read_bytes() == json_bytes(record) and
                (root/(token+'.rgba')).read_bytes() == picture['pixels'] and
                (root/(token+'.typeface')).read_bytes() == picture['typeface'],
                'tutorial source paper/card/sidecar differs')
        expected = {(token, kind, digest(data), len(data)) for kind, data in
                    (('rgba', picture['pixels']), ('typeface', picture['typeface']))}
        blobs = [row for row in trace.blobs if row[0] == token]
        require(len(blobs) == 2 and set(blobs) == expected and
                trace.page_blobs.get(token) == {(token, 'rgba'), (token, 'typeface')},
                'tutorial PAGE lacks its verified source media')
        require([row for row in trace.pictures if row[0] == token] == [(token, 512, 512)] and
                token in trace.typefaces, 'tutorial source paper/font was not drawn')
        lines = len(value['body'].split('\n'))
        views = [(offset, count) for t, offset, count in trace.dialogue_views if t == token]
        require(views and all(n == lines for _, n in views) and
                views[-1][0] == max(0, lines-5),
                'tutorial introduction did not draw its final source window')
        return keys


def saved_paper(configuration, services, seed):
    """Saved policy selects replay; current CLI flags cannot upgrade old evidence."""
    value = configuration.get('tutorial_paper')
    if value is None:
        return None
    paper = TutorialPaper(services, seed)
    require(value == paper.configuration, 'saved tutorial source paper policy differs')
    return paper


class TutorialPaperRuntime(TutorialRuntime):
    def __init__(self, services, seed, *args, **kwargs):
        self.paper = TutorialPaper(services, seed)
        super().__init__(services, seed, *args, **kwargs)

    def show(self, value):
        if value['phase'] != 'intro':
            return super().show(value)
        token = value['token']
        raw, picture, record, _ = self.paper.materials(value, self.store.state['intro_page'])
        for name, data in ((token+'.json', json_bytes(value)), (token+'.card', raw),
                           (token+'.paper.json', json_bytes(record))):
            write_once(self.root/'views'/name, data)
        write_once(self.root/(token+'.rgba'), picture['pixels'])
        write_once(self.root/(token+'.typeface'), picture['typeface'])
        publish(self.card_path, raw); self.current = value

    def queue_test(self, elapsed):
        value = self.current
        if self.route and value['phase'] == 'intro' and value['token'] in self.shown:
            _, _, _, keys = self.paper.materials(value, self.store.state['intro_page'])
            for name, data in keys.items():
                write_once(self.root/'input'/name, data)
        return super().queue_test(elapsed)
