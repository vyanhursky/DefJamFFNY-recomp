#!/usr/bin/env python3
"""Check selected native CAP data through the actual Map-to-battle handoff.

Requires the complete movement-only host-to-human-fighter gate, the original
profile snapshots and the two scoped stale-Crib cleanup observations. This
qualifies native appearance identity/data; rendered appearance is reviewed
separately against native Wardrobe captures, never inferred from CAP97 alone.
"""
import json
from pathlib import Path
import re
import struct
from djtt_story_campaign import digest,json_bytes,write_once
from djtt_native_input_probe import audit as input_audit


def require(value,message):
    if not value:raise ValueError(message)


def bound_profile(typed,actor,before,after,profile,name):
    require(len(typed)==len(actor)==0x1ad4 and len(before)==len(after)==0x5950,'incomplete native appearance snapshots')
    require(type(profile)is int and 0<=profile<=3,'native profile outside bound')
    require(before[0xc:]==after[0xc:],'selected native appearance/profile data changed through actor creation')
    actual=before[0xc:0x1c].split(b'\0',1)[0].decode('ascii')
    require(actual==name,'native profile name differs from bound character')
    for label,data in [('typed',typed),('actor',actor)]:
        require(data[0x1aaa]==99 and data[0x1aab]==0 and data[0x1abd]==profile and data[0x1e8]==1,
            label+' lost selected CAP appearance/control/profile routing')
        require(struct.unpack_from('<I',data,0x178)[0]==0 and struct.unpack_from('<I',data,0x344)[0]==1,
            label+' is not a human native Battle setup')
    return dict(profile=profile,name=actual,profile_body_sha256=digest(before[0xc:]),
        typed_setup_sha256=digest(typed),actor_setup_sha256=digest(actor),
        native_custom_character=True,frontend=99,logical_pad=0)


def audit(root,argument_file):
    root=Path(root).resolve();accepted=input_audit(root,argument_file)
    require((root/'acceptance.json').read_bytes()==json_bytes(accepted),'movement input acceptance changed')
    saved=json.loads((root/'session.json').read_text());source=json.loads((root/'source-slot.json').read_text());who=source['fighter']
    require(saved['identity']['environment'].get('RECOMP_DJTT_NATIVE_APPEARANCE_PROBE')==str(root),'appearance snapshot output belongs to another run')
    path=lambda stage,kind:root/f'native-appearance-0001-{stage}-{kind}.bin'
    binding=bound_profile(path('typed','setup').read_bytes(),path('actor','setup').read_bytes(),
        path('typed','profile').read_bytes(),path('actor','profile').read_bytes(),who['native_profile_index'],who['name'])
    crib=path('crib','setup').read_bytes();typed=path('typed','setup').read_bytes()
    departed=struct.unpack_from('<I',crib,0x38c)[0];current=struct.unpack_from('<I',typed,0x38c)[0]
    require(departed and current and departed!=current,'appearance does not cross the actual original Crib/Battle flow boundary')
    kept=[]
    pattern=r'\[DJTT-NATIVE-HUB\] KEEP-BATTLE-SETUP serial=1 reset=([0-9a-f]{8}) departed=([0-9a-f]{8}) current=([0-9a-f]{8}) profile=([0-3]) mask=([1-3]); old Crib cleanup cannot reset typed Battle state'
    with Path(saved['log']).open()as stream:
        for line in stream:
            if line.startswith('[DJTT-NATIVE-HUB] KEEP-BATTLE-SETUP '):
                match=re.fullmatch(pattern,line.strip());require(match is not None,'unknown cleanup preservation observation')
                kept.append((int(match[1],16),int(match[2],16),int(match[3],16),int(match[4]),int(match[5])))
    require(kept==[(0x1e840,departed,current,binding['profile'],1),(0x1ec50,departed,current,binding['profile'],3)],'cleanup ownership observations differ or repeat')
    require(all((root/f'native-appearance-0001-actor-{kind}.bin').exists()for kind in('setup','profile')),'missing physical actor appearance observation')
    return dict(schema='djtt-native-selected-cap-data-and-input-acceptance-1',source_commit=source['commit'],character=binding,
        complete_human_input_path=True,movement_acceptance_sha256=digest((root/'acceptance.json').read_bytes()),
        departed_flow=departed,current_battle_flow=current,stale_crib_resets_suppressed=2,
        original_profile_unchanged=True,new_attacks=0,new_results=0,new_credits=0,
        rendered_appearance_qualified=False,
        scope='Selected native CAP profile/appearance routing and actual human movement only. Review the actual fight captures against the native Wardrobe before claiming rendered appearance.')


def returned_profile(lines,profile,serial=1):
    """Bind the two cache invalidations to the real original result portrait."""
    require(type(profile)is int and 0<=profile<=3,'native returned profile outside bound')
    require(type(serial)is int and 1<=serial<=100,'native returned epoch outside bound')
    kept=[];portraits=[]
    for line in lines:
        if line.startswith('[DJTT-NATIVE-HUB] KEEP-PROFILE-CACHE '):
            require(not portraits,'native cache observation followed original portrait creation')
            m=re.fullmatch(r'\[DJTT-NATIVE-HUB\] KEEP-PROFILE-CACHE serial=([1-9][0-9]*) profile=([0-3]) caller=([0-9a-f]{8}) mask=([1-3]); retain loaded selected profile only',line.strip())
            require(m is not None,'unbound native profile-cache observation')
            require(int(m[1])==serial,'native cache observation belongs to another epoch')
            kept.append((int(m[2]),int(m[3],16),int(m[4])))
        if line.startswith('[DJTT-NATIVE-PORTRAIT] '):
            require(kept==[(profile,0x1ec84,1),(profile,0xc1daa,3)],'portrait factory preceded complete selected cache preservation')
            m=re.fullmatch(r'\[DJTT-NATIVE-PORTRAIT\] controllers=([0-9a-f]{8}),([0-9a-f]{8}),([0-9a-f]{8}),([0-9a-f]{8}) profile=([0-3]) loaded=([0-9]+) photo=([0-9]+); original portrait factory',line.strip())
            require(m is not None,'unbound original native portrait observation')
            require(int(m[1],16)!=0 and int(m[5])==profile and m[6]=='1'and m[7]=='1','selected loaded native profile lacks its original portrait controller')
            portraits.append([int(m[i],16)for i in range(1,5)])
    require(kept==[(profile,0x1ec84,1),(profile,0xc1daa,3)],'selected native profile cache invalidations differ or repeat')
    require(len(portraits)==1,'original results portrait factory frontier differs')
    return dict(profile=profile,selected_loaded_cache_retained=2,original_portrait_controllers=portraits[0])


def audit_return(root,argument_file):
    from djtt_native_manual_hub import audit as replay
    root=Path(root).resolve();accepted=replay(root,argument_file)
    require((root/'acceptance.json').read_bytes()==json_bytes(accepted),'closed native return acceptance changed')
    saved=json.loads((root/'session.json').read_text());source=json.loads((root/'source-slot.json').read_text())
    with Path(saved['log']).open()as stream:binding=returned_profile(stream,source['fighter']['native_profile_index'])
    return dict(schema='djtt-native-selected-profile-results-return-1',source_commit=source['commit'],character=binding,
        native_results=True,native_crib_return=True,native_save_quit=True,native_saves_restored=True,
        acceptance_sha256=digest((root/'acceptance.json').read_bytes()),
        scope='One real passive outcome through original selected-profile portrait creation, source settlement, native Crib and Save/Quit. Rendered appearance has a separate movement/capture qualification.')


def controller_ids(before,after,old_profile,new_profile,who):
    proof=bound_profile(before,after,old_profile,new_profile,who['native_profile_index'],who['name'])
    expected=bytearray(before[0x1aa9:0x1abd]);expected[4]=0;expected[9]=0xfe
    require(before[0x1aac]==0 and before[0x1ab1]in(0xff,0x9d),'native controller-return input ports differ')
    require(after[0x1aa9:0x1abd]==bytes(expected),'native controller-return changed another setup record or wrong IDs')
    require(all(struct.unpack_from('<II',v,0x178)==(0,1)for v in(before,after)),
        'native controller-return changed the human/AI roles')
    return dict(policy='original-controller-return-1',ids=[0,-2],character=proof,
        before_records_sha256=digest(before[0x1aa9:0x1abd]),after_records_sha256=digest(after[0x1aa9:0x1abd]),
        native_profile_body_unchanged=True,human_ai_roles_unchanged=True)


def audit_cap_epochs(root,saved,who,count,*,controller_return=False):
    """Selected CAP/portrait observations for each actual physical epoch."""
    require(type(count)is int and 1<=count<=100,'native CAP epoch count outside bound')
    groups={number:[]for number in range(1,count+1)};serial=0
    with Path(saved['log']).open()as stream:
        for line in stream:
            if line.startswith('[DJTT-NATIVE-HUB] LAUNCH '):
                m=re.search(r' serial=([0-9]+) ',line);require(m is not None,'continuous launch lacks epoch')
                current=int(m[1]);require(current==serial+1 and current in groups,'continuous appearance epoch frontier differs');serial=current
            if line.startswith(('[DJTT-NATIVE-HUB] KEEP-PROFILE-CACHE ','[DJTT-NATIVE-HUB] KEEP-BATTLE-SETUP ','[DJTT-NATIVE-PORTRAIT] ','[DJTT-NATIVE-CONTROLLER-ID] ')):
                require(serial in groups,'continuous appearance observation precedes actual launch');groups[serial].append(line)
    require(serial==count,'continuous appearance launch count differs')
    proofs=[]
    for number in range(1,count+1):
        raw=lambda stage,kind:(root/f'native-appearance-{number:04d}-{stage}-{kind}.bin').read_bytes()
        binding=bound_profile(raw('typed','setup'),raw('actor','setup'),raw('typed','profile'),raw('actor','profile'),who['native_profile_index'],who['name'])
        departed=struct.unpack_from('<I',raw('crib','setup'),0x38c)[0];current=struct.unpack_from('<I',raw('typed','setup'),0x38c)[0]
        require(departed and current and departed!=current,'continuous character did not cross its own old Crib/current Battle boundary')
        expected=[f'[DJTT-NATIVE-HUB] KEEP-BATTLE-SETUP serial={number} reset={reset:08x} departed={departed:08x} current={current:08x} profile={binding["profile"]} mask={mask}; old Crib cleanup cannot reset typed Battle state'for reset,mask in((0x1e840,1),(0x1ec50,3))]
        require([line.strip()for line in groups[number]if line.startswith('[DJTT-NATIVE-HUB] KEEP-BATTLE-SETUP ')]==expected,'continuous selected-CAP cleanup ownership differs')
        profile=returned_profile(groups[number],binding['profile'],number)
        item=dict(serial=number,character=binding,original_results=profile,departed_flow=departed,current_flow=current)
        if controller_return:
            require([line.strip()for line in groups[number]if line.startswith('[DJTT-NATIVE-CONTROLLER-ID] ')]==[f'[DJTT-NATIVE-CONTROLLER-ID] serial={number} profile={binding["profile"]} ids=0,-2; original ControllerReturn'],'native original controller-return frontier differs')
            item['original_controller_ids']=controller_ids(raw('before-controller-ids','setup'),raw('controller-ids','setup'),raw('before-controller-ids','profile'),raw('controller-ids','profile'),who)
        proofs.append(item)
    return proofs


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',type=Path,required=True);parser.add_argument('--arguments',type=Path,required=True)
    parser.add_argument('--returned',action='store_true',help='Replay the closed original results/profile-cache/Crib return gate')
    options=parser.parse_args();proof=(audit_return if options.returned else audit)(options.run,options.arguments)
    write_once(options.run/('profile-return-acceptance.json'if options.returned else'appearance-acceptance.json'),json_bytes(proof));print(json.dumps(proof,indent=2))
