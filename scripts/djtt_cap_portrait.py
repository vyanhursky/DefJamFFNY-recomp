"""Source-bound dynamic CAP portrait from the original full profile snapshot.

The small campaign checkpoint preserves only the texture prefix. The full
snapshot must match its original source hash; neither portrait nor profile is
fabricated or replaced. Output is a point-sampled preview, not PSP pixel parity.
"""
from pathlib import Path
import struct
from djtt_story_campaign import digest

PROFILE_BYTES=141804
TEXTURE_AT=0x15d8
TEXTURE_END=0x119dc
UV_BITS=(0x3e000000,0x3f3aaaab,0x3eb2d2d3,0x3f5b4b4b)
POLICY='djtt-source-cap-profile-portrait-1'


def require(ok,message):
    if not ok:raise ValueError(message)


class CapPortrait:
    def __init__(self,path):
        with Path(path).open('rb')as stream:raw=stream.read(PROFILE_BYTES+1)
        require(len(raw)==PROFILE_BYTES,'CAP portrait requires the complete original profile')
        self.profile_sha=digest(raw);self.prefix=raw[TEXTURE_AT:8192]
        texture=raw[TEXTURE_AT:TEXTURE_END]
        require(len(texture)==4+1024+65536 and texture[:4]==bytes((4,4,1,0)),'CAP portrait format/header differs')
        palette=texture[4:1028];indices=texture[1028:]
        lo,hi,bottom,top=(struct.unpack('<f',struct.pack('<I',v))[0]for v in UV_BITS)
        # Original material vertices BL,BR,TR,TL map to
        # (hi,top),(hi,bottom),(lo,bottom),(lo,top): rotate the stored
        # linear palette raster, retaining the source's fractional UV crop.
        pixels=bytearray()
        for y in range(135):
            u=lo+(hi-lo)*(y+.5)/135
            for x in range(128):
                v=top+(bottom-top)*(x+.5)/128
                i=indices[int(v*256)*256+int(u*256)];pixels.extend(palette[i*4:i*4+4])
        self.pixels=bytes(pixels)
        self.evidence=dict(policy=POLICY,profile_sha256=self.profile_sha,profile_bytes=PROFILE_BYTES,
            texture_range=[TEXTURE_AT,TEXTURE_END],texture_sha256=digest(texture),header=list(texture[:4]),
            palette_sha256=digest(palette),linear_indices_sha256=digest(indices),
            retained_texture_prefix_sha256=digest(self.prefix),uv_float32_bits=list(UV_BITS),
            raster_layout='Original 167868 copies a 256x256 linear indexed raster and 256 RGBA palette entries.',
            sampling='Point-sampled source UV preview; PSP sampler/interpolation/pixel parity unqualified.')

    def image(self,cp,*,source,event,event_sha256,speaker_slot):
        require(cp.sources.get('profile')==self.profile_sha,'CAP portrait full profile is not the checkpoint source')
        require(cp.profile[TEXTURE_AT:]==self.prefix,'CAP portrait retained texture prefix changed')
        return dict(width=128,height=135,pixels=self.pixels,portrait=True,evidence=dict(
            schema='djtt-cap-portrait-presentation-1',source_service_sha256=source,event=event,event_sha256=event_sha256,
            speaker_slot=speaker_slot,side=speaker_slot//2,roster=-1,name='Created fighter',portrait_key=None,
            rgba_sha256=digest(self.pixels),width=128,height=135,**self.evidence))
