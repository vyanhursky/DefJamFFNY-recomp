#!/usr/bin/env python3
"""Privately decode source-bound narration audio; qualify no native playback.

The FLAC reproduces this FFmpeg PCM16 reference decode. Declared sample counts
and decoder frame padding remain separate; no PSP decoder/timeline parity claim.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess

from djtt_animation import private_output
from djtt_move_probe import PSPMoveOracle,CODE_BASE


def sha(data):return hashlib.sha256(data).hexdigest()


def wave_metadata(data):
    if len(data)<12 or data[:4]!=b'RIFF' or data[8:12]!=b'WAVE' or struct.unpack_from('<I',data,4)[0]+8!=len(data):
        raise ValueError('unsupported RIFF/WAVE extent')
    at=12;chunks={}
    while at<len(data):
        if at+8>len(data):raise ValueError('truncated WAVE chunk')
        tag=bytes(data[at:at+4]);size=struct.unpack_from('<I',data,at+4)[0];end=at+8+size
        if end>len(data)or tag in chunks:raise ValueError('invalid/duplicate WAVE chunk')
        chunks[tag]=data[at+8:end];at=end+(size&1)
    if at!=len(data)or not {b'fmt ',b'fact',b'data'}<=chunks.keys():raise ValueError('incomplete WAVE structure')
    fmt=chunks[b'fmt '];fact=chunks[b'fact']
    if len(fmt)<16 or len(fact)!=8:raise ValueError('unsupported narration format/fact shape')
    codec,channels,rate,average,block,bits=struct.unpack_from('<HHIIHH',fmt)
    if (codec,channels,rate)!=(0x270,2,44100)or block<=0 or len(chunks[b'data'])%block:
        raise ValueError('requires observed stereo44100 ATRAC3 blocks')
    samples,second=struct.unpack('<II',fact)
    return dict(codec=hex(codec),channels=channels,rate=rate,average_bytes_per_second=average,
        block_bytes=block,bits_field=bits,declared_samples=samples,fact_second_word=second,
        declared_seconds=samples/rate,data_bytes=len(chunks[b'data']))


def run(args):
    root=private_output(args.work);root.mkdir(parents=True,exist_ok=False)
    oracle=PSPMoveOracle(args.elf);rows=[]
    version=subprocess.run([str(args.ffmpeg),'-version'],check=True,capture_output=True,text=True).stdout.splitlines()[0]
    def pcm(path):
        result=subprocess.run([str(args.ffmpeg),'-nostdin','-hide_banner','-loglevel','error','-i',str(path),
            '-vn','-c:a','pcm_s16le','-f','s16le','-'],check=True,capture_output=True)
        if result.stderr:raise ValueError('decoder reported an error: '+result.stderr.decode(errors='replace'))
        if not result.stdout or len(result.stdout)%4:raise ValueError('incomplete stereo PCM16 decode')
        return result.stdout
    for identifier in range(1,13):
        entry=CODE_BASE+0x2d377c+4*(identifier+31)
        pointer=struct.unpack('<I',oracle.cpu.mem_read(entry,4))[0]
        source=bytes(oracle.cpu.mem_read(pointer,96)).split(b'\0')[0].decode('ascii')
        relative=f'eaj/music/flashsound{identifier:02d}.ast'
        if source!='disc0:/PSP_GAME/USRDIR/'+relative:raise ValueError('original narration media binding differs')
        path=args.usrdir/relative;raw=path.read_bytes();metadata=wave_metadata(raw)
        reference=pcm(path);output=root/f'narration{identifier:02d}.flac'
        result=subprocess.run([str(args.ffmpeg),'-nostdin','-hide_banner','-loglevel','error','-i',str(path),
            '-vn','-c:a','flac','-sample_fmt','s16',str(output)],check=True,capture_output=True)
        if result.stderr or pcm(output)!=reference:raise ValueError('FLAC differs from the PCM16 reference')
        if path.read_bytes()!=raw:raise ValueError('source media changed during decoding')
        frames=len(reference)//4
        rows.append(dict(notification=identifier,original_table_entry=hex(entry-CODE_BASE),source=relative,
            source_sha256=sha(raw),wave=metadata,decoded_pcm16_sha256=sha(reference),decoded_frames=frames,
            decoded_seconds=frames/metadata['rate'],decoded_minus_declared_frames=frames-metadata['declared_samples'],
            flac=output.name,flac_sha256=sha(output.read_bytes()),flac_roundtrip_identical=True))
    result=dict(schema='djtt-narration-audio-reference-1',
        scope='Source-bound FFmpeg PCM16 reference and identical FLAC roundtrip; no PSP hardware decoder, sample-trimming, ANM synchronization or native audio playback qualification.',
        elf_sha256=sha(args.elf.read_bytes()),ffmpeg_sha256=sha(args.ffmpeg.read_bytes()),ffmpeg_version=version,
        native_launches=0,records=rows)
    (root/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('elf','usrdir','ffmpeg','work'):parser.add_argument('--'+name,type=Path,required=True)
    result=run(parser.parse_args());print(f"Decoded {len(result['records'])} source-bound narration tracks; all FLAC roundtrips identical.")
