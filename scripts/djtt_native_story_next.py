"""Isolated wire for the source-observed Jervis70 win -> N.O.R.E.75 edge.

Formatting only: not a physical-result proof or launch authorization. The native
consumer requires its separate default-off gate; existing DJNA1/2 source
policies stay unchanged.
"""
import re

POLICY='djtt-native-jervis-nore-winning-next-3'
HASH_KEYS=('token','parent_plan','result','summary','proof','receipt','checkpoint','plan')
HASH=re.compile(r'[0-9a-f]{64}\Z')


def request(*,profile,parent,parent_event,event,**hashes):
    if type(profile)is not int or not 0<=profile<=3:raise ValueError('winning-next profile differs')
    if type(parent)is not int or not 1<=parent<=99:raise ValueError('winning-next parent differs')
    if type(parent_event)is not int or parent_event!=70 or type(event)is not int or event!=75:
        raise ValueError('winning-next source edge is not the qualified format family')
    if set(hashes)!=set(HASH_KEYS)or any(not isinstance(hashes[k],str)or not HASH.fullmatch(hashes[k])for k in HASH_KEYS):
        raise ValueError('winning-next digest binding differs')
    return ('\n'.join(['DJNA3',hashes['token'],str(profile),str(parent),str(parent+1),str(parent_event),str(event),
        *(hashes[k]for k in HASH_KEYS[1:])])+'\n').encode('ascii')


def admission(root,services,parent,actions,results,events,log,profile):
    """Require a replayed real Jervis win, original scenes and next SE75 plan."""
    from djtt_native_source_admission import replay
    return replay(root,services,parent,actions,results,events,log,profile,
        policy=POLICY,allowed_events=frozenset({75}),parent_event=70,require_win=True)
