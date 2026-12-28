"""Frontend-only QA navigation over observed original Crib camera callbacks.

The original crib movie maps0..5 to Map/Messages/Wardrobe/Options/Trophies/Exit.
A button press never establishes the highlighted item. Missing acknowledgements
are retried within a small bound; a non-Crib screen cannot emit any input.
"""
import re


class Navigator:
    def __init__(self,target,*,settle=2.0,retry=4.0,max_moves=12):
        if type(target)is not int or not 0<=target<=5 or settle<=0 or retry<=settle or max_moves<1:
            raise ValueError('invalid native Crib QA navigation boundary')
        self.target=target;self.settle=settle;self.retry=retry;self.max_moves=max_moves
        self.room=None;self.current=None;self.index=-1;self.observed_at=0
        self.pending=None;self.selected=False;self.moves=[]

    def step(self,calls,elapsed):
        normalized=[c.lower().replace(' ','')for c in calls]
        screens=[(i,c)for i,c in enumerate(normalized)if c.startswith('control.getscreeninfo(')]
        room=screens[-1]if screens else(-1,'')
        if 'getscreeninfo(story/crib'not in room[1]:return None
        if room[0]!=self.room:
            self.room=room[0];self.current=None;self.index=-1;self.pending=None;self.selected=False
        observed=[]
        for index,text in enumerate(normalized[self.room+1:],self.room+1):
            match=re.fullmatch(r'crib.selectedcamposition\(([0-9]+)\)',text)
            if match and int(match[1])<=5:observed.append((index,int(match[1])))
        if not observed:return None
        index,current=observed[-1]
        if index!=self.index:
            self.index=index;self.current=current;self.observed_at=elapsed
            if self.pending is not None and index>self.pending['index']:self.pending=None
        if self.selected or elapsed-self.observed_at<self.settle:return None
        if self.pending is not None and elapsed-self.pending['elapsed']<self.retry:return None
        if len(self.moves)>=self.max_moves:raise ValueError('native Crib QA navigation lacks acknowledged target')
        if self.current==self.target:
            key='a';self.selected=True
        else:
            right=(self.target-self.current)%6;left=(self.current-self.target)%6
            key='right'if right<left else'left'
        row=dict(key=key,source=self.current,target=self.target,elapsed=elapsed,index=self.index)
        self.moves.append(row)
        if key!='a':self.pending=row
        return row
