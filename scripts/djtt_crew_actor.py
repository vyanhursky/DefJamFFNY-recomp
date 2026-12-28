"""Donor fighter-choice semantics, independent of native player configuration.

Rows preserve the occupied crew order and duplicates. A chosen donor roster ID
is written only to eligible unassigned stage actors. Health lookup then uses
its first matching crew slot, which can differ from the highlighted UI row.
"""
from djtt_campaign_recruitment import crew
from djtt_story_rewards import read


def offered_rows(profile):return (-1,*crew(profile))


def selected_actor(profile,row):
    rows=offered_rows(profile)
    if type(row)is not int or not 0<=row<len(rows):raise ValueError('fighter choice outside offered rows')
    actor=rows[row]
    slot=0 if actor==-1 else crew(profile).index(actor)+1
    return actor,slot


def commit_actor(state,profile,row):
    if len(state)!=4096 or len(profile)!=8192:raise ValueError('fighter choice requires whole donor pages')
    actor,_=selected_actor(profile,row);out=bytearray(state)
    if row:
        count=read(state,0x219,'b')
        if not 0<=count<=3:raise ValueError('fighter-choice stage count outside bounded record')
        for stage in range(count):
            at=0x220+60*stage
            if read(state,at)==0 and read(state,at+4,'b')==-1:out[at+4]=actor
    return bytes(out)
