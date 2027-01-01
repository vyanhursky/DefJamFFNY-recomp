#!/usr/bin/env python3
"""Private source-bound PCM16 narration packs; no sample-trimming/parity claim.

Hashes bind the original ATRAC3 files to the previously measured FFmpeg9 PCM16
reference. Decoder padding is retained. Converted media never belongs in Git.
"""
import argparse
import json
from pathlib import Path
import struct
import subprocess
from djtt_animation import private_output
from djtt_narration_audio import wave_metadata
from djtt_narration_timeline import require
from djtt_story_campaign import digest,json_bytes,write_once

MAGIC=b'DJNA1\0\0\0'
HEADER=struct.Struct('<8sIIIIII')
MAX_BYTES=32*1024*1024
PINS={1: ('7227d7dde4cefcc8d0f4d0cddf4138f74319e93707e13215255a0281b7b47cea', '6b04594b8e517c1284524953323baaddf6f9a8f5f4cd9e7d5d06e4437968a1e0', 3725312), 2: ('62a36a0ee8d6623785f6cf18ceff4471a2211ca47594713d1b1f74994c5cd904', 'f6d96ebbe322acf6bc948021cf5c392ff0cc604cc28f55b80ab1ee04648720de', 572416), 3: ('4f987f0f87be050a90d21f7ac6b1841fd7a94801a5b59bff05e37ac6d17a6bb5', '0f6ec3cc5f13d1069140cbb370f9cafcceaa61816e6ec660408b92a04d7ee3ed', 953344), 4: ('f17c2a0326e821db384ce7adb8f558b9049d66ca4bd0c4436ea62149fd5479b7', '7478d3e38524097649d22dfdd4476ae294d4a0b65c17f774b1775e2dbb3580e8', 908288), 5: ('7170195ae043236cae1707394e08fa7395f3acde5e65729b785d6250bd71a5e9', '4ee374f061e561f0bc21162dc98a220c9382cc4befee8706c9249164c225e3fd', 901120), 6: ('9d951fd6206e5620bf4852391da97b79ef132258b26ae0eed71956ec4bc51c13', 'c2eed6af60f599bb8d52bbc67e29b84ddbaf70f20045182314ce07816fced238', 892928), 7: ('f26f4f45cedca05461df0766cfc6c5109831f74dd068c096cc70f795cca9f896', '515b4b273b989b22c1fa1ba3d4eb6d93e0b4dba32b39f5866020ef37c5aeb0f9', 858112), 8: ('2d319305c9ef4bb60edcd81be4f54c27385d22ea777422c735ca782bfca68946', '5d1e6c5ec82705edced1bdece05a4ed6ab985aaae0eccdd83b7d1217d20f80c3', 498688), 9: ('fd6307ca0f567186484819606d4293e993310d43c1676586b7e8edaf90ef2e15', '26c9cc2368e7c56ebe77b153d64ff511bc587eb156fb078a60a6858c3b5e0933', 820224), 10: ('f9ddce9c65c081fab0d0b21be9fc8ced1765883419a3827295c2a029a6a2170a', '48e57afd2b0579749e89ce11810d43ba8beab80d709c3210373fd3c8607ff24a', 870400), 11: ('471f342cceb4c95a7b51de5da9678bb7d16dd29867ce49b2ff09d5b30fa2feeb', '737d36cfcaf3d88b7c355325aad7d556431dc40aa49c6737663100ee4394e658', 1016832), 12: ('c419a03b70604db73431c3386e2f6801841fa3b534c576757c7be76c0b022c1a', 'ebd986712670bcd6cd8fef89d90481e870871b2ac7d4effa5997dd33a1749c28', 1124352)}


# FFmpeg 9.0.2 on Windows and Linux x64 rounds ATRAC samples differently from arm64.
WINDOWS_PCM = {1: '2006f11ffa71d514678792b3d8be46e06318ab306a5debe32b92d2d760b7ef0c', 2: '74a9e8afde7486a9ed05121b11e9a2225a7783b31396d49273d0236460887554', 3: 'c5da8ce1da5cfd5d3891e4a808f3c723f2a9be671be4ae59a19c962f794f54f9', 4: '6413efd2d5abfef2315aa7ec4e6c39ad0e5053a0a419513f3e9552844e206b7f', 5: '8002458d6c7a1782d757e92a888cc526bc205dca993d76fddcbbbf963a79917b', 6: '83605c7f2b89467ba670faf340da0c26a7a32d8aee13738adba2e36d2af04c13', 7: '4fad4867c1b09ffea3a5956c5bcd381662455e8c3ddb1f4b6f48d31b75e1f866', 8: '26eda1e24b2c8520d8e233943356857128c1d1510145cbcd6e7beb9003bf26ff', 9: '750b3172cbceca61bc65873ee19a35998cb8fb01b40e9381dcb49bc959a54747', 10: '28ea83e0c78aaaffac2bcbbaed461131c94acc37637da8cae052a7dddd08207b', 11: '906f80684794a8ebd97aa0960b786d561298ce48d17bca1d556b2c7b90d4ea0b', 12: 'c1075661b168587c249f44e5e0b3d9593e85b98ce6947392dc4853f94e94cca5'}

def valid_pcm(i,sha):
    return sha in (PINS[i][1], WINDOWS_PCM[i])


def encode_voice(pcm):
    require(isinstance(pcm,bytes)and 0<len(pcm)<=MAX_BYTES-32 and len(pcm)%4==0,'voice PCM extent differs')
    frames=len(pcm)//4;require(frames<=44100*180,'voice duration exceeds bound')
    return HEADER.pack(MAGIC,44100,2,16,frames,len(pcm),0)+pcm


def decode_voice(raw):
    require(isinstance(raw,bytes)and HEADER.size<=len(raw)<=MAX_BYTES,'voice stream extent differs')
    magic,rate,channels,bits,frames,size,reserved=HEADER.unpack_from(raw)
    require((magic,rate,channels,bits,reserved)==(MAGIC,44100,2,16,0)and 0<frames<=44100*180 and
        size==frames*4 and len(raw)==HEADER.size+size,'voice header or exact EOF differs')
    return raw[HEADER.size:]


def source(usrdir,i):
    relative=f'eaj/music/flashsound{i:02d}.ast';path=Path(usrdir)/relative
    raw=path.read_bytes();require(digest(raw)==PINS[i][0],'narration source AST differs')
    return relative,path,raw,wave_metadata(raw)


def build(args):
    from djtt_move_probe import BOOT_SHA
    require(digest(args.elf.read_bytes())==BOOT_SHA,'requires audited donor executable')
    root=private_output(args.work);root.mkdir(parents=True,exist_ok=False);rows=[]
    version=subprocess.run([str(args.ffmpeg),'-version'],check=True,capture_output=True,text=True).stdout.splitlines()[0]
    for i,pin in PINS.items():
        relative,path,raw,wave=source(args.usrdir,i)
        result=subprocess.run([str(args.ffmpeg),'-nostdin','-hide_banner','-loglevel','error','-i',str(path),
            '-vn','-c:a','pcm_s16le','-f','s16le','-'],check=True,capture_output=True)
        pcm=result.stdout
        require(not result.stderr and valid_pcm(i,digest(pcm))and len(pcm)==pin[2]*4,'decode differs from qualified PCM16 reference')
        require(path.read_bytes()==raw,'narration source changed during decode')
        binary=encode_voice(pcm);write_once(root/f'{i:03d}.voice',binary)
        rows.append(dict(notification=i,source=relative,source_sha256=pin[0],pcm_sha256=digest(pcm),frames=pin[2],
            voice_sha256=digest(binary),voice_bytes=len(binary),wave=wave))
    manifest=dict(schema='djtt-narration-voice-pack-1',elf_sha256=BOOT_SHA,ffmpeg_sha256=digest(args.ffmpeg.read_bytes()),
        ffmpeg_version=version,records=rows,scope='Full FFmpeg9 PCM16 reference including decoder padding; no PSP decode/latency/end-order parity.')
    raw=json_bytes(manifest);write_once(root/'manifest.json',raw)
    return dict(records=len(rows),pcm_bytes=sum(r['frames']*4 for r in rows),manifest_sha256=digest(raw))


class Voices:
    def __init__(self,root,elf,usrdir):
        from djtt_move_probe import BOOT_SHA
        self.root=Path(root);self.usrdir=Path(usrdir)
        with(self.root/'manifest.json').open('rb')as f:raw=f.read(65537)
        require(len(raw)<=65536,'voice manifest exceeds bound')
        try:value=json.loads(raw)
        except (ValueError,UnicodeDecodeError)as e:raise ValueError('invalid voice manifest')from e
        require(value.get('schema')=='djtt-narration-voice-pack-1'and value.get('elf_sha256')==digest(elf.read_bytes())==BOOT_SHA,'voice image binding differs')
        rows=value.get('records');require(isinstance(rows,list)and len(rows)==12,'voice resource count differs')
        self.records={};self.data={};self.source=digest(raw)
        for row in rows:
            i=row.get('notification');require(type(i)is int and i in PINS and i not in self.records,'voice identifier differs')
            pin=PINS[i]
            require((row.get('source_sha256'),row.get('frames'))==(pin[0],pin[2]) and valid_pcm(i,row.get('pcm_sha256')) and
                row.get('source')==f'eaj/music/flashsound{i:02d}.ast'and row.get('voice_bytes')==32+4*pin[2],'voice reference declaration differs')
            self.records[i]=row

    def voice(self,page):
        i=page.get('notification')
        if page.get('kind')!='notification'or i not in self.records:return None
        row=self.records[i];relative,path,raw,wave=source(self.usrdir,i)
        require(wave==row['wave'],'voice source metadata differs')
        if i not in self.data:
            with(self.root/f'{i:03d}.voice').open('rb')as f:binary=f.read(MAX_BYTES+1)
            pcm=decode_voice(binary)
            require(digest(pcm)==row['pcm_sha256']and len(pcm)==4*PINS[i][2]and digest(binary)==row['voice_sha256']and len(binary)==row['voice_bytes'],'voice payload differs from fixed reference')
            self.data[i]=binary
        return dict(voice=self.data[i],evidence=dict(schema='djtt-narration-voice-presentation-1',source_manifest_sha256=self.source,
            notification=i,source_sha256=row['source_sha256'],pcm_sha256=row['pcm_sha256'],voice_sha256=row['voice_sha256'],
            frames=row['frames'],rate=44100,channels=2,bits=16,mode='Full reference PCM16; ANM clock governs stop/skip'))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('elf','usrdir','ffmpeg','work'):p.add_argument('--'+name,type=Path,required=True)
    print(json.dumps(build(p.parse_args()),indent=2))
