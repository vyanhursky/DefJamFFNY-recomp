#!/usr/bin/env python3
"""Prepare/run a full source inbox through a private native DJFFNY phone movie.

Default prepares only. --run drains actual forced messages, views Rollins in
an inbox list, and uses native Save/Quit. No fight, purchases or source credit.
--commit-copy publishes reads only into a NEW copied campaign library.
"""
import json
import os
from pathlib import Path
import shutil
from djtt_story_campaign import digest,json_bytes,write_once
from djtt_story_campaign_continuous import GuardedPoll,RuntimeFaultGate,publish
from campaign_slots import CampaignSlots
from djtt_native_crib_navigation import Navigator as CribNavigator


def prepare(opts,*,profile_indices=(2,)):
    from djtt_animation import private_output
    from djtt_inprocess_return_publish import arguments
    from djtt_campaign_prototype_native import services_for
    from djtt_native_phone_assets import patch_archive
    from djtt_native_hub_data import source_phone_capsule
    from djtt_hub import decode_hub
    root=private_output(opts.work);root.mkdir(parents=True,exist_ok=False)
    source=json.loads(opts.source.read_text());lib=CampaignSlots(source['library']);before=lib.load('djtt',source['slot'])
    if before['commit']!=source['commit']:raise ValueError('native phone source slot changed')
    args=arguments(json.loads(opts.arguments.read_text())['args']);services=services_for(args);hub=decode_hub(before['checkpoint'],services)
    who=before['record']['fighter']
    if who['native_profile_index']not in profile_indices:raise ValueError('native complete phone tour does not qualify this profile policy')
    original=Path('game').resolve(strict=True);patched,asset=patch_archive((original/'screens/screens.viv').read_bytes())
    if source.get('native_direct_map')is not None:
        from djtt_native_map_transition import SUPPORTED_POLICIES,patch_archive as patch_map
        if source['native_direct_map']not in SUPPORTED_POLICIES:raise ValueError('unknown native Map transition policy')
        patched,map_proof=patch_map(patched,policy=source['native_direct_map'])
        asset.update(native_map_transition=map_proof,patched_archive_sha256=digest(patched))
    data=root/'data';data.mkdir();ex=data/'extracted';ex.mkdir()
    for p in original.iterdir():
        if p.name!='screens':(ex/p.name).symlink_to(p)
    (ex/'screens').mkdir()
    for p in(original/'screens').iterdir():
        if p.name!='screens.viv':(ex/'screens'/p.name).symlink_to(p)
    (ex/'screens/screens.viv').write_bytes(patched);shutil.copytree(args.data_root/'save',data/'save');(data/'cache').mkdir()
    raw,record=source_phone_capsule(hub,services,who['native_profile_index'],source['native_venues'],asset)
    record.update(library=str(lib.root),slot=source['slot'],commit=before['commit'],fighter=who,shadow_data_root=str(data),original_game_link=os.readlink('game'),original_archive_path=str(original/'screens/screens.viv'))
    write_once(root/'source.json',json_bytes(record));write_once(root/'asset-proof.json',json_bytes(asset));write_once(root/'capsule.txt',raw);write_once(root/'hub-before.json',hub.encode());publish(root/'live-pad.txt',b'')
    return root,record,lib,before,args,services,hub


class Controller(GuardedPoll):
    message_id=148
    def __init__(self,root,source):
        super().__init__();self.root=root;self.source=source;self.faults=RuntimeFaultGate();self.phase='forced';self.at=0;self.sent=set();self.pulses=[];self.calls=[];self.current=None;self.current_at=0;self.manual_phone=None;self.done=None;self.page_read=None;self.page_at=None
        self.forced={r['id']for r in source['selected_messages']if r['flag']==2}
        self.inbox_navigation=CribNavigator(1);self.save_navigation=CribNavigator(5)
    def pulse(self,label,key,when,elapsed):
        if elapsed>=when and label not in self.sent:
            with(self.root/'live-pad.txt').open('a')as f:f.write(key+':180\n')
            self.sent.add(label);self.pulses.append(dict(label=label,key=key,elapsed=elapsed))
    def enter(self,phase,elapsed):self.phase=phase;self.at=elapsed
    def advance(self,tail,elapsed):
        self.faults.check(tail.path);self.calls=tail.calls;calls=[c.lower().replace(' ','')for c in tail.calls]
        if any('game.startgame('in c for c in calls):raise ValueError('native phone tour unexpectedly started combat')
        screens=[(i,c)for i,c in enumerate(calls)if c.startswith('control.getscreeninfo(')]
        if screens and screens[-1][0]!=self.current:self.current=screens[-1][0];self.current_at=elapsed
        screen=screens[-1][1]if screens else''
        read={int(c.split('(',1)[1].split(')',1)[0])for c in calls if c.startswith('crib.setmessageread(')}
        phone=sum('getscreeninfo(story/msgcentr'in c for c in calls)
        def pulse(label,key,when):self.pulse(label,key,when,elapsed)
        if self.phase=='forced':
            if 'getscreeninfo(story/msgcentr'in screen:
                opened=[(i,c)for i,c in enumerate(calls)if c.startswith('crib.setmessageread(')]
                if opened and opened[-1][0]!=self.page_read:self.page_read=opened[-1][0];self.page_at=elapsed
                if self.page_at is not None:pulse(f'continue-forced-page-{self.page_read}','a',self.page_at+10)
            if self.forced<=read and'getscreeninfo(story/crib'in screen and elapsed-self.current_at>=10:self.enter('open-inbox',elapsed)
        elif self.phase=='open-inbox':
            # Original crib frame1 can put a real Yes/No unread-message
            # popup over the menu. Its default0 is Yes: acknowledge that
            # observed prompt before expecting any camera movement.
            prompts=[i for i,c in enumerate(calls)if i>self.current and c=='loc.getstring(~crib_messagewait)']
            if prompts:
                prompt=prompts[-1]
                if getattr(self,'waiting_prompt',None)!=prompt:self.waiting_prompt=prompt;self.waiting_prompt_at=elapsed
                pulse(f'accept-unread-message-popup-{prompt}','a',self.waiting_prompt_at+3)
            else:
                move=self.inbox_navigation.step(calls,elapsed)
                if move:pulse(f'inbox-navigation-{len(self.inbox_navigation.moves)}',move['key'],elapsed)
            if 'getscreeninfo(story/msgcentr'in screen:self.manual_phone=phone;self.enter('inbox',elapsed)
        elif self.phase=='inbox':
            ids=[r['id']for r in self.source['selected_messages']]
            if self.message_id not in ids:raise ValueError('native phone tour requires its received reference message')
            index=ids.index(self.message_id)
            for i in range(index):pulse(f'inbox-down-{i+1}','down',self.at+5+i*1.2)
            selected_at=self.at+7+index*1.2;pulse(f'read-reference-{self.message_id}','a',selected_at)
            pulse('scroll-rollins-down-one','down',selected_at+4);pulse('scroll-rollins-down-two','down',selected_at+6)
            pulse('close-rollins','b',selected_at+10);pulse('leave-inbox-if-needed','b',selected_at+17)
            if 'getscreeninfo(story/crib'in screen:
                if self.message_id not in read:raise ValueError('native phone returned before its reference message was read')
                self.enter('save-icon',elapsed)
        elif self.phase=='save-icon':
            if elapsed-self.at>=9:
                move=self.save_navigation.step(calls,elapsed)
                if move:pulse(f'save-navigation-{len(self.save_navigation.moves)}',move['key'],elapsed)
            if any('~crib_conf_exit_msg'in c for c in calls):self.enter('save-popup',elapsed)
        elif self.phase=='save-popup':
            pulse('save-yes-up','up',self.at+1);pulse('save-yes-select','a',self.at+3)
            if 'getscreeninfo(intmain/mainmenu'in screen:
                if not any(c=='memcard.save(story/crib.swf)'for c in calls)or not any(c=='game.startmainmenu(3)'for c in calls):raise ValueError('native phone tour exited without Save/Quit')
                self.enter('done',elapsed);self.done=elapsed
        elif self.phase=='done':return elapsed-self.at>=3
        if elapsed>260:raise ValueError('native full phone tour deadline expired')
        publish(self.root/'progress.json',json_bytes(dict(phase=self.phase,current=screen,forced=sorted(self.forced),reads=sorted(read),pulses=self.pulses)));return False


def run(opts):
    root,source,library,before,args,services,hub=prepare(opts)
    if not opts.run:return dict(prepared=True,new_fights=0,new_credits=0,source_commit=before['commit'],received_messages=source['original_queued_messages'])
    from djtt_story_campaign_native import native_processes
    if native_processes():raise RuntimeError('another native game is running')
    from djtt_native_crib import NativeCribSetup
    from djtt_native_phone_reads import replay
    import harness
    ctl=Controller(root,source);setup=NativeCribSetup(before['record']['fighter'],fast=True);game=Path('game');old=os.readlink(game);shadow=root/'data/extracted';os.environ['DEFJAM_DATA']=str(root/'data')
    try:
        game.unlink();game.symlink_to(shadow)
        shots='@getscreeninfo(story/msgcentr,5,17,@getscreeninfo(story/msgcentr#2,3,20,24'if ctl.forced else'@getscreeninfo(story/msgcentr,3,20,24'
        result=harness.run_game('djtt-'+root.name,stages=setup.stages()[:2],shots=shots,secs=280,story=True,controller=ctl,env=dict(RECOMP_DJTT_NATIVE_HUB=str(root/'capsule.txt'),RECOMP_PAD_LIVE=str(root/'live-pad.txt'),RECOMP_RECORD='0',RECOMP_UNLOCK_ALL='0',RECOMP_PAD_SCRIPT_FORMAT='seconds'),inherit_recomp=False)
    finally:
        if native_processes():raise RuntimeError('refusing to change game mount while a native process survives')
        if game.is_symlink()and game.resolve()==shadow.resolve():game.unlink();game.symlink_to(old)
    from PIL import Image
    captures=[]
    for i,p in enumerate(result.shots()):
        dest=root/f'native-capture-{i:02d}.png';im=Image.open(p);im.save(dest);captures.append(dict(path=str(dest),source=str(p),rgba_sha256=digest(im.convert('RGBA').tobytes())))
    report=dict(schema='djtt-native-full-phone-tour-1',log=result.log,identity=result.identity,elapsed=result.elapsed,save_ok=result.save_ok,runtime_faults=harness.run_faults(result),controller_error=ctl.error,phase=ctl.phase,pulses=ctl.pulses,captures=captures,source_unchanged=library.load('djtt',source['slot'])==before,game_link_restored=os.readlink(game)==old,original_archive_unchanged=digest(Path(source['original_archive_path']).read_bytes())==source['phone_asset']['original_archive_sha256'])
    write_once(root/'route.json',json_bytes(report))
    if not report['save_ok']or report['runtime_faults']or ctl.error or ctl.phase!='done'or not all(report[k]for k in('source_unchanged','game_link_restored','original_archive_unchanged')):raise ValueError('native full phone tour did not close at the restored Save/Quit boundary')
    following,proof=replay(hub,services,source,result.log);write_once(root/'read-replay.json',json_bytes(proof));write_once(root/'hub-after.json',following.encode())
    accepted=dict(schema='djtt-native-full-phone-tour-acceptance-1',source_sha256=digest((root/'source.json').read_bytes()),route_sha256=digest((root/'route.json').read_bytes()),read_replay_sha256=digest(json_bytes(proof)),received_messages=source['original_queued_messages'],read_ids=[r['id']for r in proof['read_callbacks']],checkpoint_sha256=digest(following.encode()),source_unchanged=True,native_saves_restored=True,original_archive_unchanged=True,new_fights=0,new_credits=0)
    write_once(root/'acceptance.json',json_bytes(accepted))
    if opts.commit_copy:
        target=CampaignSlots(root/'library');shutil.copytree(library.directory('djtt',source['slot']),target.directory('djtt',source['slot']))
        operation=digest(json_bytes(dict(policy='djtt-native-phone-read-copy-1',parent=before['commit'],accepted=digest(json_bytes(accepted)))));evidence=digest(json_bytes(proof));kwargs=dict(operation=operation,evidence=evidence,expected=before['commit'])
        saved=target.commit('djtt',source['slot'],following.encode(),before['record']['fighter'],**kwargs)
        if target.commit('djtt',source['slot'],following.encode(),before['record']['fighter'],**kwargs)!=saved:raise ValueError('native phone copied read publication repeated')
        try:target.commit('djtt',source['slot'],following.encode(),before['record']['fighter'],operation='0'*64,evidence=evidence,expected=before['commit'])
        except ValueError:pass
        else:raise ValueError('native phone publication admitted stale parent')
        if library.load('djtt',source['slot'])!=before:raise ValueError('native phone publication changed original source')
        write_once(root/'publication.json',json_bytes(dict(schema='djtt-native-phone-read-copy-1',library=str(target.root),slot=source['slot'],parent=before['commit'],commit=saved['commit'],revision=saved['record']['revision'],checkpoint_sha256=digest(following.encode()),operation=operation,evidence=evidence,duplicate_identical=True,stale_parent_refused=True,source_unchanged=True,new_fights=0,new_credits=0)))
    return accepted


def parser():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    for name in('source','arguments','work'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--run',action='store_true');p.add_argument('--commit-copy',action='store_true');return p

if __name__=='__main__':
    opts=parser().parse_args()
    if opts.commit_copy and not opts.run:raise SystemExit('--commit-copy requires --run')
    print(json.dumps(run(opts),indent=2))
