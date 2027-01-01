"""Bound a released native fight until actual actor and input initialization.

Source dialogue has already finished at release. This operational guard never
substitutes a result or advances a source checkpoint when loading stalls.
"""
from pathlib import Path
import math
from djtt_native_automatic import require


def check(root,releases,events,elapsed,*,seconds=180):
    require(type(seconds)is int and seconds>0 and isinstance(elapsed,(int,float))
        and not isinstance(elapsed,bool)and math.isfinite(elapsed),'native startup clock/bound differs')
    if not releases:return None
    row=releases[-1];serial=row['serial'];start=row['elapsed']
    require(type(serial)is int and 1<=serial<=100 and isinstance(start,(int,float))
        and not isinstance(start,bool)and math.isfinite(start)and 0<=start<=elapsed,
        'native startup release differs')
    path=Path(root)/f'session/match-{serial:04d}-initial.bin'
    initialized=path.is_file()and path.stat().st_size==10960
    prefix=f'[DJTT-NATIVE-HUB] INPUT-BOUND serial={serial} '
    bound=[x for x in events if x['text'].startswith(prefix)]
    require(len(bound)<=1,'native startup input bound more than once')
    ready=initialized and len(bound)==1
    require(ready or elapsed-start<=seconds,
        f'native startup deadline exceeded for serial{serial}: actor_initial={initialized} input_bound={bool(bound)}; no outcome substituted')
    return dict(serial=serial,initialized=initialized,input_bound=bool(bound),ready=ready,
        released=start,seconds_waiting=elapsed-start,deadline_seconds=seconds)
