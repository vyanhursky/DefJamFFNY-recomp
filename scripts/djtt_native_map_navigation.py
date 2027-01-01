"""Bounded frontend QA over actual native Map highlight callbacks.

This navigates a visible menu only. It never chooses source events, rolls RNG,
presses combat buttons or infers a successful selection from an input alone.
"""
from collections import deque

DIRECTIONS=('up','right','down','left')


class Navigator:
    def __init__(self,allowed,target,*,settle=1.5,max_moves=64):
        self.allowed=frozenset(allowed)
        if type(target)is not int or target not in self.allowed or not self.allowed or settle<=0 or max_moves<4:raise ValueError('invalid native Map navigation boundary')
        self.target=target;self.settle=settle;self.max_moves=max_moves;self.current=None;self.info_end=0;self.pending=None;self.edges={};self.moves=[];self.selected=False;self.bootstrap=0
    def observe(self,source,log_end):
        if type(source)is not int or source not in self.allowed or type(log_end)is not int or log_end<=self.info_end:raise ValueError('native Map highlight is undeclared or stale')
        self.current=source;self.info_end=log_end
    def _frontier(self):
        queue=deque([(self.current,())]);seen={self.current}
        while queue:
            node,path=queue.popleft()
            if any((node,key)not in self.edges for key in DIRECTIONS):return path
            for key in DIRECTIONS:
                other=self.edges.get((node,key))
                if other is not None and other not in seen:seen.add(other);queue.append((other,(*path,key)))
        raise ValueError('native Map target is unreachable through observed visible highlights')
    def step(self,elapsed):
        if self.selected:return None
        if self.pending is not None:
            old,key,when,boundary=self.pending
            if elapsed-when<self.settle:return None
            if old is not None:
                # No fresh callback after the settling interval means the
                # original frontend kept the same highlighted button.
                other=self.current if self.info_end>boundary else old
                self.edges[old,key]=other
            self.pending=None
        if self.current==self.target:
            self.selected=True;row=dict(key='a',source=self.current,elapsed=elapsed,info_log_end=self.info_end);self.moves.append(row);return row
        if len(self.moves)>=self.max_moves:raise ValueError('native Map QA movement bound exceeded')
        if self.current is None:
            if self.bootstrap>=4:raise ValueError('native Map never reported an offered highlight')
            key=DIRECTIONS[self.bootstrap];self.bootstrap+=1
        else:
            key=next((k for k in DIRECTIONS if(self.current,k)not in self.edges),None)
            if key is None:
                path=self._frontier()
                if not path:raise ValueError('native Map frontier has no actionable edge')
                key=path[0]
        row=dict(key=key,source=self.current,elapsed=elapsed,info_log_end=self.info_end);self.moves.append(row);self.pending=(self.current,key,elapsed,self.info_end);return row
