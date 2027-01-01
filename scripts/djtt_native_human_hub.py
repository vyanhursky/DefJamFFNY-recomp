#!/usr/bin/env python3
"""Prepare one assisted human Dan G win through the actual native DJFFNY hub.

Default is offline preflight only. --run requires the owner to play; it never
supplies combat input or a result. A loss still returns safely to the native
hub but cannot pass/publish the winning gate. No second fight is launched.
"""
import json
from pathlib import Path
from types import SimpleNamespace
from campaign_slots import CampaignSlots
from djtt_hub import decode_hub,choose_venue
from djtt_story_campaign import digest,json_bytes,write_once
from djtt_story_checkpoint import encode
from djtt_native_full_hub_cycles import Controller as FullController,arguments,native_destination
from djtt_full_campaign_entry import configured_start

POLICY='djtt-native-human-dang-hub-win-1'


def recover_test_checkpoint(cp,services):
    """Explicit test-only health fork; no fight, cash, statistics or earned heal."""
    from dataclasses import replace
    from djtt_story_rewards import read,write
    from djtt_story_result import retain_health
    from djtt_story_result_probe import ResultOracle
    state=bytearray(cp.state);state[0x1f0]=0
    frontend=bytearray(cp.frontend);frontend[0x80]=0;write(frontend,0x18,86);write(frontend,0x28,0)
    health=cp.profile[0x8c:0xa8]
    if getattr(services,'_native_human_health_oracle',None)is None:services._native_human_health_oracle=ResultOracle(services.args.elf,(services.args.assets/'maestro/fightername.xml').read_bytes())
    original=services._native_human_health_oracle.transfer_health(bytes(state),cp.profile,bytes(frontend),health,0)
    recovered=retain_health(bytes(state),cp.profile,bytes(frontend),health,0)
    if read(recovered,0x8c,'f')!=read(recovered,0x90,'f')or recovered[:0x8c]!=cp.profile[:0x8c]or recovered[0xa8:]!=cp.profile[0xa8:]:raise ValueError('human health fork changed non-CAP-health bytes')
    proof=dict(policy='djtt-native-human-staged-full-recovery-1',before_checkpoint_sha256=digest(encode(cp)),before_profile_sha256=digest(cp.profile),after_profile_sha256=digest(recovered),before_health=read(cp.profile,0x8c,'f'),after_health=read(recovered,0x8c,'f'),original_full_recovery=original,new_results=0,new_credits=0,earned_healing=False,scope='Explicit test-only CAP full recovery through original health transfer with controlled easy-recovery inputs; campaign/frontend pages and all other profile fields remain unchanged.')
    return replace(cp,profile=recovered,sources={**cp.sources,'native_human_staged_recovery':digest(json_bytes(proof))}),proof


class Controller(FullController):
    policy=POLICY
    final_serial=1
    allowed_outcomes=frozenset({(1,2),(2,1)})
    deadline_seconds=2700
    @staticmethod
    def configure_arguments(args):
        args.pause_on_initialization=False
        return args
    def configuration_context(self,config):
        config=super().configuration_context(config);config['native_human_setup_policy']='manual-start-no-scripted-combat-input-1'
        return config
    def configured_checkpoint(self,chosen):
        recovered,proof=recover_test_checkpoint(chosen,self.services);write_once(self.folder()/'health-fork.json',json_bytes(proof))
        return configured_start(self.services,recovered,self.args)
    def ready_after_initialization(self):
        if not self.child.initial_seen or(self.root/'ready.json').exists():return
        write_once(self.root/'ready.json',json_bytes(dict(initialization=self.child.initial_seen[1],serial=1,status='Combat initialized. Click the game window and play after the intro; no automatic pause.')))
    def advance(self,tail,elapsed):
        closed=super().advance(tail,elapsed)
        if self.phase=='combat':self.ready_after_initialization()
        return closed


def audit(root,argument_file):
    from djtt_native_full_hub_audit import audit as replay
    return replay(root,argument_file,policy=POLICY,count=1,human=True,assisted=True)


def prepare(opts):
    from djtt_animation import private_output
    from djtt_campaign_prototype_native import services_for
    root=private_output(opts.work);root.mkdir(parents=True,exist_ok=False);record=json.loads(opts.source.read_text());library=CampaignSlots(record['library']);before=library.load('djtt',record['slot'])
    if before['commit']!=record['commit']:raise ValueError('human native source changed')
    args=arguments(opts,root/'live');args.assist=True;args.human_playtest=True;args.passive_chain=False;args.confirm_frontend=False;services=services_for(args);hub=decode_hub(before['checkpoint'],services);venue=native_destination(hub,services)
    if venue['source_id']!=16 or venue['fe_id']!=17:raise ValueError('queued native human test requires offered The Limit / temporary Gun Hill')
    selected,proof=choose_venue(hub,16,services);recovered,health_fork=recover_test_checkpoint(selected,services);cp=configured_start(services,recovered,args);cp,prefix=services.initial_frontend(cp);plan=services.preview_plan(cp,1);action=services.frontend_action(cp,prefix)if prefix is not None else None
    if plan['sequence']!=1044 or plan['venue']!=17:raise ValueError('human native preflight selected another event or physical arena')
    report=dict(schema=POLICY,source=str(opts.source),source_commit=before['commit'],source_checkpoint_sha256=digest(before['checkpoint']),source_fighter=before['record']['fighter'],selected_checkpoint_sha256=digest(encode(selected)),prelude_pages=len(action['pages'])if action else 0,sequence=1044,opponent='Dan G',physical_venue='Gun Hill Garage',source_venue='The Limit (explicit temporary replacement)',health_fork=health_fork,assistance='Explicit staged starting-health recovery, player-only infinite health and full Blazin; source scoring remains provisional.',native_launches=0,new_fights=0,new_results=0,new_credits=0,source_unchanged=library.load('djtt',record['slot'])==before,run_work=str(root/'live'))
    if not report['source_unchanged']:raise ValueError('human preflight changed source')
    write_once(root/'preflight.json',json_bytes(report));write_once(root/'instructions.txt',('Prepared, not launched.\n\n1. The setup automatically reaches the native Map and chooses The Limit / temporary Gun Hill Garage. Do not navigate the stock Shop District.\n2. Read the '+str(report['prelude_pages'])+' story pages; press A to continue each page.\n3. Click the game window. Once the intro finishes and the health bars appear, begin playing. This test does not automatically pause.\n4. Win the fight. Player-only infinite health and full Blazin are enabled.\n5. Press A through the source result summary and any source story pages.\n6. When the original native Crib/phone appears, put the controller down. The remaining native Messages/Map/Save-Quit checks are automatic. No second win is needed.\n7. Report when the game exits, or immediately if it crashes or stalls. A loss is recorded honestly and cannot pass the winning gate.\n\nStarting health is restored only on an explicitly labelled test fork, not as earned campaign healing. Original native saves and source slot remain protected; any qualified winning publication goes to a new copied library only.\n').encode())
    return report


if __name__=='__main__':
    from djtt_native_full_hub_cycles import parser,run
    p=parser();p.description=__doc__;opts=p.parse_args()
    if opts.commit_copy and not opts.run:raise SystemExit('--commit-copy requires --run')
    print(json.dumps(run(opts,controller_type=Controller,policy=POLICY,human=True,assisted=True,auditor=audit,isolated_workdir=True)if opts.run else prepare(opts),indent=2))
