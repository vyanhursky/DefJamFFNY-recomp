"""Noninteractive loading states between isolated campaign processes.

These cards block physical input through the existing DJTG1 renderer contract.
They are presentation states, never story acknowledgments or credit receipts.
"""
POLICY='djtt-guarded-menu-handoff-1'


def card(subtitle,body):
    return f'DJTG1\nTHE TAKEOVER\n{subtitle}\n{body}\n'.encode('ascii')


def menu_guard(result):
    kind=result['kind']
    labels={
        'start-djtt-fight':('Travelling to the fight','Preparing the arena. Please wait.'),
        'resume-djtt-campaign':('Resuming your campaign','Preparing the next story event. Please wait.'),
        'continue-required-story':('Continuing the story','Preparing the next story event. Please wait.'),
        'new-djtt-campaign':('Starting your campaign','Preparing the opening story. Please wait.'),
        'open-djtt-hub':('Opening your Crib','Loading the shared fighter. Please wait.'),
        'legacy-native-story':('Opening DJFFNY Story','Returning to the original game. Please wait.'),
        'exit':('Closing the campaign menu','Please wait.'),
    }
    if kind=='save-djtt-hub':
        destination=result.get('destination')
        if destination not in('campaigns','exit'):raise ValueError('unsupported campaign save destination')
        return card('Saving your campaign','Closing your Crib. Please wait.'if destination=='exit'else'Returning to campaign selection. Please wait.')
    if kind not in labels:raise ValueError('unsupported campaign menu handoff')
    return card(*labels[kind])


def hub_guard(selection,*,requested=False):
    if type(requested)is not bool:raise ValueError('invalid campaign handoff option')
    if requested and isinstance(selection,dict)and selection.get('hub_ready')is True:
        return card('Returning to your Crib','Saving progress and opening the room. Please wait.')
    return None
