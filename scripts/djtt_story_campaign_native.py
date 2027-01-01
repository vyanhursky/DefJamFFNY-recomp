"""Check active game ownership and validate campaign sources."""
import csv
import os
from pathlib import Path
import subprocess
from djtt_story_campaign import digest, read_checkpoint


def native_processes(windows=None):
    """Do not let the legacy harness terminate another workstream's preview."""
    windows=os.name=='nt' if windows is None else windows
    command=(['tasklist','/FI','IMAGENAME eq defjam_recomp.exe','/FO','CSV','/NH'] if windows
             else ['pgrep','-x','defjam_recomp'])
    result=subprocess.run(command,capture_output=True,text=True)
    if windows:
        if result.returncode:raise RuntimeError('cannot verify native process ownership')
        return tuple(int(row[1]) for row in csv.reader(result.stdout.splitlines())
                     if len(row)>1 and row[0].lower()=='defjam_recomp.exe' and row[1].isdigit())
    if result.returncode not in (0,1):raise RuntimeError('cannot verify native process ownership')
    return tuple(int(word) for word in result.stdout.split() if word.isdigit())


def validate_sources(args, *, opening_only=True):
    """Check every audited campaign input before opening native save state."""
    cp=read_checkpoint(args.checkpoint);m=args.assets/'maestro'
    if opening_only and cp.sequence!=1:raise ValueError('native pilot starts at the opening checkpoint')
    paths=dict(elf=args.elf,host=args.host/'default.xbe',names=m/'fightername.xml',
        main=args.assets/'main_all.dat',common=m/'fe_common/FE_COMMON.gz',groups=m/'venue_id.xml',
        conditions=m/'arisedata/evt0.bin',messages=m/'arisedata/msg0.bin',
        first_sequence=m/'arisedata/se0001.bin',second_sequence=m/'arisedata/se1169.bin',
        fighters=args.assets/'fighter.xml',venues=args.assets/'venue.xml',
        host_fighters=args.host/'fighter.xml',host_venues=args.host/'venue.xml')
    if not opening_only and cp.sequence!=1:
        offered=f'offered_sequence_{cp.sequence}'
        key=offered if offered in cp.sources else f'automatic_sequence_{cp.sequence}'
        paths[key]=m/f'arisedata/se{cp.sequence:04d}.bin'
    for key,path in paths.items():
        if cp.sources.get(key)!=digest(path.read_bytes()):raise ValueError('campaign input version differs: '+key)
    return cp,paths
