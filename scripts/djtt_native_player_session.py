#!/usr/bin/env python3
"""Player-owned native Crib visits until actual Save/Quit, bounded to100 fights.

Research adapter for an existing bound CAP campaign. The base controller
supplies no menu or fight input. A separate QA adapter observes0..32 actual
passive outcomes; --player enables physical controls. --commit-copy always
publishes into a new library, never the protected source slot.
"""
import json
from djtt_native_manual_hub import Controller as ManualController,QAController as ReturnQA,native_save_quit_seen
from djtt_native_choice_cycles import LiveQAController
from djtt_native_map_choice import MapChoice
from djtt_native_map_navigation import Navigator
from djtt_native_full_hub_cycles import parser,run
from djtt_native_visit_audit import replay_visit
from djtt_story_campaign import digest,json_bytes,write_once
from djtt_native_commands import CONTROLLER_RETURN_POLICY

POLICY='djtt-native-player-owned-session-1'
MAX_FIGHTS=100
MAX_QA_FIGHTS=32
FRONTEND_LOG_POLICY='complete-original-frontend-call-stream-1'


def qa_target(venues,preferred=4):
    offered={v['source_id']for v in venues}
    if not offered:raise ValueError('native QA has no currently offered destination')
    return preferred if preferred in offered else min(offered)


class Controller(ManualController):
    policy=POLICY
    final_serial=MAX_FIGHTS
    deadline_seconds=28800
    native_result_cleanup=True
    publish_verified_player_outcomes=True
    live_player=False
    qa_fights=None
    map_projection=None
    native_profile_policy=None
    native_profile_indices=(2,)
    native_controller_return=CONTROLLER_RETURN_POLICY
    native_direct_map=None
    from djtt_native_return_completion import POLICY as native_return_completion

    @staticmethod
    def configure_arguments(args):
        args.pause_on_initialization=False
        return args

    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.chained_returns=[]
        declaration=dict(schema=POLICY,policy=self.policy,max_fights=self.final_serial,
            source_slot_sha256=digest((self.root/'source-slot.json').read_bytes()),
            initial_hub_sha256=digest(self.hub.encode()),runtime_source=self.runtime_source(),native_profile_index=self.who['native_profile_index'],
            live_player=self.live_player,assisted=bool(self.args.assist),qa_fights=self.qa_fights,frontend_call_log=FRONTEND_LOG_POLICY)
        declaration['native_return_completion']=self.native_return_completion
        if self.map_projection is not None:declaration['native_map_projection']=self.map_projection
        if self.native_profile_policy is not None:declaration['native_profile_policy']=self.native_profile_policy
        if self.native_direct_map is not None:declaration['native_direct_map']=self.native_direct_map
        if self.native_controller_return is not None:declaration['native_controller_return']=self.native_controller_return
        write_once(self.root/'hub-session.json',json_bytes(declaration))

    def map_venues(self,hub):
        if self.map_projection is None:return super().map_venues(hub)
        from djtt_native_map_projection import POLICY_HASH,projected_venues
        if self.map_projection!=POLICY_HASH:raise ValueError('unknown native Map projection')
        return projected_venues(hub,self.services)

    def preferred_venue(self,hub,venues):
        if self.map_projection is None:return super().preferred_venue(hub,venues)
        from djtt_native_map_projection import preferred
        return preferred(venues)

    def environment_context(self,env):
        env['RECOMP_DJTT_NATIVE_APPEARANCE_PROBE']=str(self.root)
        env['RECOMP_DJTT_NATIVE_RESULT_CLEANUP']='1'
        env['RECOMP_DJTT_NATIVE_FULL_FE_LOG']='1'
        if self.native_direct_map is not None:
            from djtt_native_map_transition import environment_value
            env['RECOMP_DJTT_NATIVE_DIRECT_MAP']=environment_value(self.native_direct_map)
        if self.native_controller_return is not None:env['RECOMP_DJTT_NATIVE_CONTROLLER_RETURN']='1'
        return env

    def configuration_context(self,config):
        config=super().configuration_context(config)
        config['native_return_completion']=self.native_return_completion
        config.update(native_chained_visits=True,native_open_session=True,
            native_result_cleanup='original-user-id-controller-end-1')
        if self.map_projection is not None:config['native_map_projection']=self.map_projection
        if self.native_profile_policy is not None:config['native_profile_policy']=self.native_profile_policy
        if self.native_controller_return is not None:config['native_controller_return']=self.native_controller_return
        if self.live_player:
            config['native_live_player_session']=True
            if self.args.assist:config['native_human_setup_policy']='manual-start-no-scripted-combat-input-1'
        return config

    def configured_checkpoint(self,chosen):
        if self.live_player and self.args.assist:
            from djtt_native_human_hub import recover_test_checkpoint
            from djtt_full_campaign_entry import configured_start
            recovered,proof=recover_test_checkpoint(chosen,self.services)
            write_once(self.folder()/'health-fork.json',json_bytes(proof))
            return configured_start(self.services,recovered,self.args)
        return super().configured_checkpoint(chosen)

    def map_advance(self,tail,elapsed):
        # The first native visit can finish without ever selecting a fight.
        super().map_advance(tail,elapsed)
        if self.child is not None or self.phase=='combat':return
        if not native_save_quit_seen(tail.calls)or not self.visit.synced or self.visit.reader.pending is not None or self.visit.reader.cycle!=self.visit.reader.ids:return
        if self.visit.selection is not None:raise ValueError('initial Save/Quit overlaps a native fight choice')
        if not hasattr(self,'entry_closed_at'):self.entry_closed_at=elapsed
        if elapsed-self.entry_closed_at<3:return
        end=self.visit.position
        following,proof=replay_visit(self.visit_initial,self.services,self.visit_source,tail.path,self.visit_start,end,self.visit.root,require_map=False)
        if following.encode()!=self.visit.accepted.encode()or proof['sync']!=self.visit.report():raise ValueError('initial native Save/Quit differs from observed source reads')
        write_once(self.root/'entry-close-replay.json',json_bytes(proof))
        self.hub=following;self.entry_close=dict(log_start=self.visit_start,log_end=end,finish_elapsed=elapsed,phone_sync=self.visit.report())
        self.phase='done'

    def begin_return_visit(self,tail,elapsed,row):
        super().begin_return_visit(tail,elapsed,row)
        self.return_choice=MapChoice(self.return_phone)
        self.return_navigation=None
        if hasattr(self,'return_qa'):del self.return_qa

    def feed_return(self,tail,elapsed):
        if super().feed_return(tail,elapsed):return True
        if self.return_choice.ready()is None:return False
        if native_save_quit_seen(tail.calls[self.call_start:]):raise ValueError('returned Save/Quit overlaps another fight choice')
        if self.serial>=self.final_serial:raise ValueError('native session fight bound reached; no next plan released')
        proof=self.return_choice.claim()
        checked,receipt=replay_visit(self.next_hub,self.services,self.return_source,tail.path,
            self.return_visit_start,self.return_phone.position,self.return_phone.root,
            return_entry=True,result_cleanup=True)
        if checked.encode()!=self.return_phone.accepted.encode()or receipt['sync']!=proof['read_sync']:raise ValueError('returned Map choice differs from independent source replay')
        if self.manual_return['native_crib']is None:raise ValueError('next native Map choice preceded its returned Crib')
        previous=self.serial
        self.chained_returns.append(dict(serial=previous,next_serial=previous+1,return_marker=self.return_marker))
        self.serial+=1;self.folder().mkdir()
        # Preserve the initially loaded cached offer view, then bind only its
        # observed read changes at the actual choice. Never reroll offers.
        self.hub=self.next_hub;self.export_hub()
        proof.update(visit_log_start=self.return_visit_start,visit_log_end=self.return_phone.position)
        write_once(self.folder()/'map-admission.json',json_bytes(proof));write_once(self.folder()/'visit-replay.json',json_bytes(receipt))
        self.hub=checked;self.venue=proof['venue']
        self.prepare_fight(tail,elapsed,proof['selection'])
        return False

    def advance(self,tail,elapsed):
        done=super().advance(tail,elapsed)
        return done or self.phase=='done'

    def saved_reference(self,library,slot,commit):
        result=dict(library=str(library),slot=slot,commit=commit,native_venues=self.map_venues(self.hub))
        if self.map_projection is not None:result['native_map_projection']=self.map_projection
        if self.native_profile_policy is not None:result['native_profile_policy']=self.native_profile_policy
        if self.native_direct_map is not None:result['native_direct_map']=self.native_direct_map
        return result

    def report_context(self,report):
        report=super().report_context(report)
        report.update(cycles=len(self.child.events)if self.child else 0,max_fights=self.final_serial,
            native_chained_returns=self.chained_returns,entry_close=getattr(self,'entry_close',None))
        # A final QA adapter is optional. Never mistake a nonexistent adapter
        # for the live player's inputs or an incomplete QA phase.
        if hasattr(self,'entry_qa'):report['entry_qa']=dict(phase=self.entry_qa.phase,pulses=self.entry_qa.pulses)
        return report


class PlayerController(Controller):
    policy='djtt-native-live-player-owned-session-1'
    live_player=True


class ReturnedMapQA:
    """Only frontend input for the next visit; cannot emit combat input."""
    def __init__(self,owner):
        self.number=owner.serial+1;self.source=owner.return_source
        self.nav=Navigator([v['source_id']for v in self.source['native_venues']],qa_target(self.source['native_venues'],owner.target))
        self.room=None;self.room_at=0;self.map_at=None;self.info_seen=owner.return_visit_start
        self.page_at=None;self.page=None;self.seen=set();self.read_ids=set();self.inbox_exit=False

    def pulse(self,owner,label,key,when,elapsed):
        label=f'{self.number}:{label}'
        if elapsed<when or label in owner.sent:return
        with(owner.root/'live-pad.txt').open('a')as stream:stream.write(key+':180\n')
        owner.sent.add(label);owner.pulses.append(dict(label=label,key=key,elapsed=elapsed))

    def advance(self,owner,tail,elapsed):
        calls=[c.replace(' ','')for c in tail.calls[owner.call_start:]]
        screens=[(i,c)for i,c in enumerate(calls)if c.startswith('control.getscreeninfo(')]
        last=screens[-1]if screens else(-1,'')
        if last[0]!=self.room:self.room=last[0];self.room_at=elapsed
        for row in owner.return_phone.reader.reads:
            if row['previous']==2 and row['log_end']not in self.seen:
                self.page=row['log_end'];self.page_at=elapsed;self.read_ids.add(row['id']);self.seen.add(row['log_end'])
        if 'getscreeninfo(story/msgcentr'in last[1]and self.page_at is not None:
            self.pulse(owner,f'qa-continue-initial-{self.page}','a',self.page_at+8,elapsed)
        forced={r['id']for r in self.source['selected_messages']if r['flag']==2}
        if 'getscreeninfo(story/msgcentr'in last[1]and forced<=self.read_ids and owner.return_phone.synced and f'{self.number}:qa-open-initial-map'in owner.sent:
            # A new ordinary unread notification can leave native Crib focus
            # on Messages. A then opens the real inbox instead of the Map.
            self.inbox_exit=True
            self.pulse(owner,'qa-leave-ordinary-inbox','b',self.room_at+8,elapsed)
        if 'getscreeninfo(story/crib'in last[1]and forced<=self.read_ids and owner.return_phone.synced:
            self.pulse(owner,'qa-open-map-after-inbox'if self.inbox_exit else'qa-open-initial-map','a',self.room_at+12,elapsed)
        if 'getscreeninfo(battle/chsvenue'in last[1]and self.map_at is None:self.map_at=elapsed
        for row in owner.trace.events:
            if row['log_end']<=self.info_seen or not row['text'].startswith('[DJTT-NATIVE-HUB] MAP-PHOTO source='):continue
            bits=row['text'].split();identifier=int(bits[2].split('=')[1]);pin=int(bits[3].split('=')[1]);self.info_seen=row['log_end']
            if identifier==-1:continue
            venue=next((v for v in self.source['native_venues']if v['source_id']==identifier),None)
            if venue is None or venue['fe_id']!=pin or bits[-1]!='token='+digest(owner.return_phone.accepted.encode()):raise ValueError('returned QA photo differs from accepted source view')
            self.nav.observe(identifier,row['log_end'])
        if self.map_at is not None and elapsed-self.map_at>=12:
            move=self.nav.step(elapsed)
            if move:
                self.pulse(owner,f'map-move-{len(self.nav.moves)}',move['key'],elapsed,elapsed)
                owner.navigation.append(dict(serial=self.number,**move))


class QAController(LiveQAController,Controller):
    policy=POLICY
    deadline_seconds=1600
    qa_fights=2

    def reset_navigation(self,start):
        # QA can keep exercising real offers after a one-time venue disappears.
        # Only the native callbacks select it; no source offer is manufactured.
        preferred=self.target;self.target=qa_target(self.venues,preferred)
        try:return super().reset_navigation(start)
        finally:self.target=preferred

    def map_advance(self,tail,elapsed):
        if self.qa_fights:
            return super().map_advance(tail,elapsed)
        Controller.map_advance(self,tail,elapsed)
        if self.phase=='done':return
        from djtt_native_phone_probe import Controller as PhoneQA
        if not hasattr(self,'entry_qa'):self.entry_qa=PhoneQA(self.root,self.visit_source)
        self.entry_qa.advance(tail,elapsed)
        if self.entry_qa.error:raise ValueError(self.entry_qa.error)

    def return_menu_adapter(self,tail,elapsed):
        if self.serial<self.qa_fights:
            if self.return_navigation is None:self.return_navigation=ReturnedMapQA(self)
            self.return_navigation.advance(self,tail,elapsed)
        else:
            # The existing adapter expects absence, not a None placeholder.
            ReturnQA.return_menu_adapter(self,tail,elapsed)


def controller_type(source,*,player=False,qa_fights=2):
    from djtt_native_map_projection import POLICY_HASH
    projection=source.get('native_map_projection')
    if projection not in(None,POLICY_HASH):raise ValueError('source declares an unknown native Map projection')
    from djtt_native_map_transition import SUPPORTED_POLICIES
    direct=source.get('native_direct_map')
    if direct is not None and direct not in SUPPORTED_POLICIES:raise ValueError('unknown native Map transition policy')
    attrs=dict(map_projection=projection,native_direct_map=direct)
    from djtt_native_profile import POLICY_HASH as PROFILE_HASH
    profile=source.get('native_profile_policy')
    if profile not in(None,PROFILE_HASH):raise ValueError('source declares an unknown native CAP profile policy')
    if profile is not None:attrs.update(native_profile_policy=profile,native_profile_indices=tuple(range(4)))
    if not player:
        if type(qa_fights)is not int or not 0<=qa_fights<=MAX_QA_FIGHTS:raise ValueError('native QA fight request exceeds its explicit bound')
        attrs.update(qa_fights=qa_fights,deadline_seconds=max(1600,300+150*qa_fights))
    return type('RequestedPlayer'if player else'RequestedQA',(PlayerController if player else QAController,),attrs)


def audit(root,argument_file):
    from djtt_native_player_session_audit import audit as replay
    return replay(root,argument_file)


if __name__=='__main__':
    p=parser();p.description=__doc__;p.add_argument('--player',action='store_true');p.add_argument('--assist',action='store_true');p.add_argument('--qa-fights',type=int,choices=range(MAX_QA_FIGHTS+1),default=2)
    opts=p.parse_args()
    if opts.commit_copy and not opts.run:raise SystemExit('--commit-copy requires --run')
    if opts.assist and not opts.player:raise SystemExit('--assist requires --player')
    kind=controller_type(json.loads(opts.source.read_text()),player=opts.player,qa_fights=opts.qa_fights)
    print(json.dumps(run(opts,controller_type=kind,policy=kind.policy,human=opts.player,assisted=opts.assist,auditor=audit,isolated_workdir=True),indent=2))
