"""Bounded renderer evidence shared by standalone and continuous scene actions."""
from pathlib import Path
import re


class UiTrace:
    def __init__(self,position=0,late_capture=None):
        if type(position) is not int or position<0:raise ValueError('invalid scene log boundary')
        self.position=position;self.rest=b'';self.pages=[];self.acks=[];self.events=[];self.pictures=[];self.animations=[];self.fighters=[];self.menus=[];self.crews=[];self.voices=[];self.blobs=[];self.page_blobs={};self.typefaces=set();self.voice_states={};self.voice_failures=set();self.voice_confirms=set();self.scene_ends=set()
        self.dialogue_views=[];self.map_positions=[];self.map_markers=[];self.cinematic_views=[]
        self.late_capture=late_capture;self.late_capture_seen=False

    def poll(self,path,limit=None):
        if limit is not None and (type(limit) is not int or limit<self.position):
            raise ValueError('invalid scene log end boundary')
        with Path(path).open('rb') as f:
            f.seek(self.position)
            while True:
                length=65536 if limit is None else min(65536,limit-self.position)
                if not length:break
                block=f.read(length)
                if not block:break
                self.position+=len(block);lines=(self.rest+block).split(b'\n');self.rest=lines.pop()
                for line in lines:
                    if line.startswith(b'[FUNCCALL] Game.StartGame('):
                        raise ValueError('scene-only interval unexpectedly started a fight')
                    if line.startswith(b'[DJTT-STORY-CAPTURE]'):
                        # The already captured parent result may flush its exact
                        # log line just after the controller opens the scene.
                        if not self.pages and not self.late_capture_seen and line==self.late_capture:
                            self.late_capture_seen=True;continue
                        raise ValueError('scene-only interval unexpectedly captured a fight')
                    for kind,field,label in (('FIGHTER','row','fighters'),('MENU','row','menus'),('CREW','mask','crews')):
                        prefix=f'[DJTT-{kind}-SELECTION]'.encode('ascii')
                        if line.startswith(prefix):
                            selected=re.fullmatch(re.escape(prefix)+rb' token=([0-9a-f]{64}) '+field.encode('ascii')+rb'=([0-9]+); UI rows? only',line)
                            if not selected:raise ValueError('malformed renderer selection evidence')
                            token=selected[1].decode('ascii');values=getattr(self,label)
                            if not self.pages or self.pages[-1]!=token or token in self.acks or any(t==token for t,_ in self.fighters+self.menus+self.crews):
                                raise ValueError('renderer selection is duplicated or outside PAGE/ACK')
                            values.append((token,int(selected[2])))
                    if line.startswith(b'[DJTT-MAP-CURSOR]'):
                        position=re.fullmatch(rb'\[DJTT-MAP-CURSOR\] token=([0-9a-f]{64}) row=([0-9]{1,2}); source destination drawn',line)
                        if not position:raise ValueError('malformed Map cursor evidence')
                        token=position[1].decode('ascii');row=int(position[2])
                        if not self.pages or self.pages[-1]!=token or token in self.acks or row>=32:raise ValueError('Map cursor outside PAGE/ACK or native bounds')
                        self.map_positions.append((token,row))
                    if line.startswith(b'[DJTT-DIALOGUE-VIEW]'):
                        view=re.fullmatch(rb'\[DJTT-DIALOGUE-VIEW\] token=([0-9a-f]{64}) offset=([0-3]) lines=([1-8]); five source lines drawn',line)
                        if not view:raise ValueError('malformed dialogue scroll evidence')
                        token=view[1].decode('ascii');offset,lines=int(view[2]),int(view[3]);prior=[v for v in self.dialogue_views if v[0]==token]
                        if not self.pages or self.pages[-1]!=token or token in self.acks or offset>max(0,lines-5)or(not prior and offset!=0)or(prior and(prior[-1][2]!=lines or abs(prior[-1][1]-offset)!=1)):
                            raise ValueError('dialogue view outside its source scroll window')
                        self.dialogue_views.append((token,offset,lines))
                    if line.startswith(b'[DJTT-MAP-MARKER]'):
                        marker=re.fullmatch(rb'\[DJTT-MAP-MARKER\] token=([0-9a-f]{64}) row=([0-9]+); source selected marker drawn',line)
                        if not marker:raise ValueError('malformed source Map marker evidence')
                        token=marker[1].decode('ascii');row=int(marker[2])
                        if not self.pages or self.pages[-1]!=token or token in self.acks or row>=32:raise ValueError('source Map marker outside PAGE/ACK')
                        self.map_markers.append((token,row))
                    if line.startswith(b'[DJTT-CINEMATIC-VIEWPORT]'):
                        view=re.fullmatch(rb'\[DJTT-CINEMATIC-VIEWPORT\] token=([0-9a-f]{64}) window=([0-9]{1,5})x([0-9]{1,5}) rect=([0-9]{1,5}),([0-9]{1,5}),([0-9]{1,5}),([0-9]{1,5}); fitted source 480x272 scene drawn',line)
                        if not view:raise ValueError('malformed cinematic viewport evidence')
                        token=view[1].decode('ascii');ww,wh,x,y,w,h=(int(v)for v in view.groups()[1:])
                        if not 1<=ww<=32768 or not 1<=wh<=32768:raise ValueError('cinematic window outside native bounds')
                        scale=min(ww/480,wh/272);expected=((ww-480*scale)/2,(wh-272*scale)/2,480*scale,272*scale)
                        if not w or not h or x+w>ww+1 or y+h>wh+1 or any(abs(a-b)>1 for a,b in zip((x,y,w,h),expected)):
                            raise ValueError('cinematic viewport does not fit the source canvas')
                        if not self.pages or self.pages[-1]!=token or token in self.acks or any(row[0]==token for row in self.cinematic_views):
                            raise ValueError('cinematic viewport duplicated or outside PAGE/ACK')
                        self.cinematic_views.append((token,ww,wh,x,y,w,h))
                    blob=re.fullmatch(rb'\[DJTT-MEDIA-BLOB\] token=([0-9a-f]{64}) kind=(voice|scene|rgba|typeface) sha256=([0-9a-f]{64}) bytes=([0-9]+); loaded bytes verified',line)
                    if blob:self.blobs.append((blob[1].decode('ascii'),blob[2].decode('ascii'),blob[3].decode('ascii'),int(blob[4])))
                    font=re.fullmatch(rb'\[DJTT-TYPEFACE-DRAW\] token=([0-9a-f]{64}); source glyphs drawn',line)
                    if font:self.typefaces.add(font[1].decode('ascii'))
                    ending=re.match(rb'\[DJTT-SCENE-END\] token=([0-9a-f]{64}) ',line)
                    if ending:self.scene_ends.add(ending[1].decode('ascii'))
                    confirm=re.fullmatch(rb'\[DJTT-NARRATION-CONFIRM\] token=([0-9a-f]{64}); voice confirmation accepted',line)
                    if confirm:
                        token=confirm[1].decode('ascii')
                        if token not in self.pages or token in self.acks or token in self.voice_confirms or token in self.voice_failures or (self.voice_states.get(token)!='playing'and token not in self.scene_ends):
                            raise ValueError('invalid renderer voice confirmation boundary')
                        self.voice_confirms.add(token)
                    state=re.match(rb'\[DJTT-NARRATION-VOICE\] token=([0-9a-f]{64}) action=(pause|resume|stop|refused)[ ;]',line)
                    if state:
                        token=state[1].decode('ascii');value=state[2].decode('ascii')
                        prior=self.voice_states.get(token)
                        if value=='pause'and prior!='playing'or value=='resume'and prior!='paused':raise ValueError('invalid voice pause/resume transition')
                        if value=='refused':self.voice_failures.add(token)
                        self.voice_states[token]={'pause':'paused','resume':'playing','stop':'stopped','refused':'failed'}[value]
                    voice=re.fullmatch(rb'\[DJTT-NARRATION-VOICE\] token=([0-9a-f]{64}) action=start frames=([0-9]+) rate=([0-9]+) channels=([0-9]+) gain=[0-9.]+ driver=[^ ;]+; host PCM16 playback',line)
                    if voice:
                        token=voice[1].decode('ascii')
                        if (token in self.pages or any(v[0]==token for v in self.voices)or
                                self.pages and self.pages[-1]not in self.acks):raise ValueError('narration voice restarted or started after PAGE')
                        self.voices.append((token,int(voice[2]),int(voice[3]),int(voice[4])));self.voice_states[token]='playing'
                    animation=re.fullmatch(rb'\[DJTT-SCENE-ANIMATION\] token=([0-9a-f]{64}) frames=([0-9]+) textures=([0-9]+) duration_ms=([0-9]+); source keys playing',line)
                    if animation:self.animations.append((animation[1].decode('ascii'),int(animation[2]),int(animation[3]),int(animation[4])))
                    picture=re.fullmatch(rb'\[DJTT-SCENE-PICTURE\] token=([0-9a-f]{64}) width=([0-9]+) height=([0-9]+); source RGBA drawn',line)
                    if picture:self.pictures.append((picture[1].decode('ascii'),int(picture[2]),int(picture[3])))
                    match=re.match(rb'\[DJTT-SCENE-(PAGE|ACK)\] token=([0-9a-f]{64})(?: drawn_frames=(\d+))?;',line)
                    if match:
                        token=match[2].decode('ascii')
                        if match[1]==b'PAGE':
                            if token in self.voice_states and self.voice_states[token]!='playing':raise ValueError('voice not playing at PAGE')
                            self.page_blobs[token]={(t,k)for t,k,_,_ in self.blobs if t==token}
                            self.pages.append(token);self.events.append(('page',token))
                        else:
                            if int(match[3] or 0)<3:raise ValueError('scene confirmed before its minimum draw count')
                            if token in self.voice_states and self.voice_states[token]!='playing'and token not in self.voice_confirms and token not in self.scene_ends:raise ValueError('voice ended before its ACK boundary')
                            views=[(offset,lines)for t,offset,lines in self.dialogue_views if t==token]
                            if views and views[-1][0]!=max(0,views[-1][1]-5):raise ValueError('dialogue confirmed before its final rendered lines')
                            self.acks.append(token)
                            self.events.append(('ack',token))
        if limit is not None and self.position!=limit:
            raise ValueError('scene log ends before its saved boundary')
