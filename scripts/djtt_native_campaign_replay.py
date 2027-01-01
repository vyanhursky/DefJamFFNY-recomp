"""Read-only source graph replay for native Map and automatic loss epochs.

The original following state determines the next edge. Physical fights, Map
choices and native Crib returns are separate frontiers; none substitutes for
another. This module neither launches combat nor publishes campaign saves.
"""
import json
import re
from native_runtime_errors import graphics_device_lost
from pathlib import Path
from types import SimpleNamespace
from campaign_slots import CampaignSlots
from djtt_native_player_session import MAX_QA_FIGHTS
import djtt_campaign_frontend as frontend
import djtt_campaign_prototype_native as native
from djtt_campaign_plan import plan_bytes,read_initial
from djtt_story_campaign import digest,json_bytes,read_checkpoint
from djtt_story_checkpoint import encode
from djtt_native_automatic import admission,automatic_selected,request,transport_request,POLICY as AUTO_POLICY,require
from djtt_native_hub_data import source_phone_capsule,launch_epoch_request,return_epoch_request
from djtt_native_visit_audit import replay_visit
from djtt_native_commands import with_input_bootstrap,CONTROLLER_RETURN,menu_opponent_commands
from djtt_native_full_hub_cycles import arguments,qualified_venues
from djtt_native_full_hub_audit import qa_inbox_detour
from djtt_native_appearance_audit import bound_profile,controller_ids,returned_profile
from djtt_native_automatic_loss import automatic_portrait
from djtt_native_return_completion import complete as complete_return,POLICY as RETURN_POLICY
from djtt_native_graph_header import validate as validate_header
from djtt_native_profile import entry
from djtt_full_campaign_entry import configured_start
from djtt_hub import decode_hub,choose_venue,snapshot
from djtt_results_presentation import replay as replay_result,service as results_service
from djtt_story_capture import read_capture
from djtt_crew_health import mounted_source
from djtt_native_crib import NativeCribSetup
from djtt_native_manual_hub import native_save_quit_seen
from djtt_comic_presentation import scroll_requests

TAG_PREFIXES=('[DJTT-NATIVE-HUB] SELECT ','[DJTT-NATIVE-HUB] EPOCH ',
    '[DJTT-NATIVE-HUB] LAUNCH ','[DJTT-NATIVE-HUB] RETURN-EPOCH ',
    '[DJTT-NATIVE-HUB] RETURN ','[DJTT-NATIVE-HUB] REFRESH ',
    '[DJTT-NATIVE-HUB] REFRESH-STALE ','[DJTT-NATIVE-HUB] REFRESH-SELECTION ',
    '[DJTT-NATIVE-HUB] AUTOMATIC-CLEANUP ','[DJTT-NATIVE-HUB] AUTOMATIC-EXIT ',
    '[DJTT-NATIVE-HUB] AUTOMATIC-KEEP-CACHE ','[DJTT-NATIVE-HUB] AUTOMATIC-SHELL ',
    '[DJTT-NATIVE-HUB] AUTOMATIC ')


class Replay:
    def __init__(self,root,argument_file,context_class,minimum):
        self.root=Path(root);self.context=context_class;self.minimum=minimum
        self.saved=self.load('session.json');s=self.saved
        require(s['schema']==context_class.policy and s['phase']=='done'and s['save_ok']
            and not s['runtime_faults']and not s['controller_error']and s['source_slot_unchanged']
            and s['stock_unchanged']and not s['campaign_published'],'native graph is not closed/restored/provisional')
        self.count=len(s['events'])
        require(type(minimum)is int and 2<=minimum<=MAX_QA_FIGHTS and minimum<=self.count<=minimum+1
            and len(s['results'])==len(s['initializations'])==len(s['releases'])==self.count,
            'native graph physical frontier differs')
        require({p.name for p in(self.root/'session').glob('plan-*.txt')}
            =={f'plan-{n:04d}.txt'for n in range(1,self.count+1)},'native graph released another plan')
        for kind in('initial','result','summary'):
            require({p.name for p in(self.root/'session').glob('match-*-'+kind+'.bin')}
                =={f'match-{n:04d}-{kind}.bin'for n in range(1,self.count+1)},'native graph physical capture frontier differs')
        self.slot=self.load('source-slot.json');self.library=CampaignSlots(self.slot['library'])
        self.before=self.library.load('djtt',self.slot['slot']);self.who=self.slot['fighter'];self.profile=self.who['native_profile_index']
        require(self.before['commit']==self.slot['commit']and self.before['record']['fighter']==self.who
            and digest(self.before['checkpoint'])==self.slot['checkpoint_sha256'],'native graph protected source differs')
        self.args=arguments(SimpleNamespace(arguments=argument_file),self.root)
        self.declared=self.load('hub-session.json')
        validate_header(self.declared,policy=context_class.policy,
            return_policy=getattr(context_class,'native_return_completion',RETURN_POLICY),
            slot_sha=digest((self.root/'source-slot.json').read_bytes()),
            hub_sha=digest(self.before['checkpoint']),profile=self.profile,qa_fights=minimum)
        self.services=native.services_for(self.args);self.asset=self.load('asset-proof.json')
        require(self.declared['qa_fights']==minimum and not self.declared['assisted']
            and not self.declared['live_player'],'native graph requires its declared passive QA adapter')
        opts=self.load('probe-options.json')
        require(opts==dict(policy=context_class.policy,cycles=100,arguments=str(argument_file),record_returns=opts['record_returns'],isolated_working_directory=True),'native graph launch options differ')
        runtime=self.root/'runtime';env=s['identity']['environment']
        needed=dict(RECOMP_DJTT_NATIVE_HUB=str(self.root/'capsule.txt'),
            RECOMP_DJTT_NATIVE_AUTOMATIC=str(self.root/'automatic.txt'),
            RECOMP_DJTT_NATIVE_AUTOMATIC_PROOF=str(self.root/'automatic-proof.json'),RECOMP_DJTT_NATIVE_CONTROLLER_RETURN='1',
            RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR=str(self.root/'session'),RECOMP_DJTT_CAMPAIGN_V2='1',
            RECOMP_DJTT_FULL_CAMPAIGN='1',RECOMP_DJTT_FULL_PREFIGHTS='1',RECOMP_DJTT_FULL_LIVE_MENUS='1',
            RECOMP_DJTT_CAMPAIGN_LIMBS='1',RECOMP_DJTT_NATIVE_RESULT_CLEANUP='1',
            RECOMP_PAD_SCRIPT_FORMAT='seconds',RECOMP_RECORD='1'if opts['record_returns']else'0')
        unattended=native.native_input_environment(False,menu_guard=True);unattended.pop('RECOMP_PAD_SCRIPT_VIRTUAL',None)
        needed.update(unattended)
        require(env.get('RECOMP_PAD_SCRIPT_VIRTUAL')is None and env.get('RECOMP_PAD_SCRIPT_KEYS')is None,'native graph script input mode differs')
        require(all(env.get(k)==v for k,v in needed.items())and all(env.get(k)in(None,'0','off')
            for k in native.assistance_environment(True)),'native graph environment/assistance differs')
        require(s['identity']['working_directory']==str(runtime.resolve())and s['isolated_working_directory']==str(runtime)
            and s['shared_game_link_mutations']==0 and s['shared_game_link_checks']>0
            and(runtime/'game').resolve()==(self.root/'data/extracted').resolve(),'native graph mount isolation differs')
        require(s['identity']['input_schedule']['stages']==NativeCribSetup(self.who,fast=True).stages()[:2]
            and not s['identity']['input_schedule']['tail'],'native graph contains another setup/Battle input route')
        original=self.load('source.json')
        require(digest((self.root/'data/extracted/screens/screens.viv').read_bytes())==self.asset['patched_archive_sha256']
            and digest(Path(original['original_archive_path']).read_bytes())==self.asset['original_archive_sha256'],
            'native graph phone archive binding differs')
        self.stock=mounted_source(self.root/'data/extracted')
        require(self.declared.get('runtime_source')==self.stock,'native graph declared runtime source differs')
        self.tags=[];self.commands=[];self.groups={n:[]for n in range(1,self.count+1)}
        self.photos={};self.returns={};self.calls=[];self.bounds=[];self.readies=[];self.cleanups=[];self.hub_rows=[]
        current=0;offset=0
        with Path(s['log']).open('rb')as stream:
            for raw in stream:
                offset+=len(raw);require(len(raw)<=65536 and raw.endswith(b'\n'),'native graph trace line extent differs')
                text=raw.decode('ascii','replace').rstrip('\r\n')
                require(not graphics_device_lost(raw),'native graph contains graphics device loss')
                require(not text.startswith('[DJTT-NATIVE-HUB-REFUSE]'),'native graph contains a native refusal')
                if text.startswith(('[DJTT-NATIVE-HUB] LAUNCH ','[DJTT-NATIVE-HUB] AUTOMATIC ')):
                    m=re.search(r' serial=([0-9]+) ',text);require(m is not None and int(m[1])==current+1,'native graph skipped physical launch');current+=1
                if current:self.groups[current].append(text)
                if text.startswith(TAG_PREFIXES):self.tags.append(text)
                if text.startswith(('[DJTT-NATIVE-HUB]','[DJTT-NATIVE-HUB-REFUSE]','[DJTT-STORY-CAPTURE]','[DJTT-PLAN-INITIAL]')):self.hub_rows.append(offset)
                if text.startswith('[FE-INJECT-DIRECT] '):self.commands.append(text[len('[FE-INJECT-DIRECT] '):])
                if text.startswith('[FUNCCALL] '):self.calls.append((offset,text[11:]))
                if text.startswith('[DJTT-NATIVE-HUB] MAP-PHOTO '):self.photos[offset]=text
                if text.startswith('[DJTT-NATIVE-HUB] RETURN serial='):
                    n=int(re.search(r' serial=([0-9]+) ',text)[1]);require(n not in self.returns,'native graph returned an epoch twice');self.returns[n]=dict(text=text,log_end=offset)
                if text.startswith('[DJTT-NATIVE-HUB] INPUT-BOUND '):self.bounds.append(text)
                if text.startswith('[DJTT-PLAN] verified next '):self.readies.append(text)
                if text.startswith('[DJTT-NATIVE-HUB] RESULT-CLEANUP '):self.cleanups.append(text)
        require(current==self.count and len(self.bounds)==self.count,'native graph actor/input frontier differs')
        require(not any(c.lower().startswith('game.startgame(')for _,c in self.calls),'native graph includes stock menu battle selection')
        from djtt_native_automatic_probe import initial_map
        self.initial=initial_map(self.root,s,self.slot,self.services,self.args,context_class=context_class,qa_fights=minimum)
        self.hub=decode_hub(self.before['checkpoint'],self.services);self.used=[];self.wanted_tags=[];self.wanted_commands=[]
        self.wanted_ready=[];self.wanted_cleanups=[];self.nodes=[];self.visits=[];self.chains=[];self.inputs={};self.result_hashes=set()
        self.token=None;self.previous_return=None;self.expected_kind='map';self.native_returns=0;self.automatic_count=0;self.automatic_rows=[]

    def load(self,name):return json.loads((self.root/name).read_text())
    def file(self,name,value):require((self.root/name).read_bytes()==value,'native graph artifact differs: '+name)
    def venues(self,hub):
        if 'native_map_projection'in self.declared:
            from djtt_native_map_projection import POLICY_HASH,projected_venues
            require(self.declared['native_map_projection']==POLICY_HASH,'native graph Map projection differs')
            return projected_venues(hub,self.services)
        return qualified_venues(hub,self.services)
    def capsule(self,hub):return source_phone_capsule(hub,self.services,self.profile,self.venues(hub),self.asset)
    def action_inputs(self,record):
        folder=frontend.directory(self.root,record['after_match'],transaction_id=record.get('transaction_id'),
            scene_only=record.get('scene_only',False),crew_selection=False,actor_selection=False)
        for page in json.loads((folder/'action.json').read_text())['pages']:
            self.inputs[page['token']+'.press']=f'DJTI1\n{page["token"]}\n'.encode();self.inputs.update(scroll_requests(page))
    def consume(self,records):
        for a in records:
            require(a['action']not in self.used,'native graph consumed a source action twice')
            self.used.append(a['action']);self.action_inputs(a)
    def start_commands(self,plan):
        self.wanted_commands+=with_input_bootstrap(['Game.StartBattleMode()','Game.ResetMatchData()',
            'Game.SetMatchRules(0)',f'MemCard.SetBMCurrentUserIndex(0,{self.profile})','Game.StartGame()',
            f'Game.ChooseVenue({plan["venue"]})','Game.SetMatchType(0)','Controller.ControllerSetup(0,0,99,0)',
            *menu_opponent_commands(plan,full_campaign=True)])+list(CONTROLLER_RETURN)
    def prepare_selected(self,n,selected):return selected

    def verify_map_plan(self,n,venue,plan,selected,checkpoint,selection):
        from djtt_native_map_projection import verify_plan
        return verify_plan(venue,plan,self.services)

    def map_epoch(self,n):
        r=self.root;s=self.saved;stem=f'epochs/{n:04d}/';cap,view=self.capsule(self.hub)
        self.file(stem+'hub.json',self.hub.encode());self.file(stem+'source.json',json_bytes(view));self.file(stem+'capsule.txt',cap)
        record=self.load(stem+'map-admission.json');start=0 if n==1 else self.previous_return['log_end']
        require(record['visit_log_start']==start,'native graph Map visit skipped its actual return')
        updates=r/'visits/0001'if n==1 else r/f'return-visits/{n-1:04d}'
        checked,visit=replay_visit(self.hub,self.services,view,s['log'],start,record['visit_log_end'],updates,
            return_entry=n>1,result_cleanup=n>1)
        self.file(stem+'visit-replay.json',json_bytes(visit));self.wanted_tags +=[x['text']for x in visit['runtime_tags']]
        venue=visit['venue'];token=digest(checked.encode())
        expected=dict(venue=venue,selection=visit['selection'],hub_sha256=token,read_sync=visit['sync'],visit_log_start=start,visit_log_end=visit['log_end'])
        require(record==expected,'native graph Map admission differs from callbacks');self.file(stem+'native-selection.json',json_bytes(visit['selection']))
        require({x['id']for x in view['selected_messages']if x['flag']==2}<={x['id']for x in visit['phone']['read_callbacks']},'native graph Map skipped forced mail')
        selected,choice=choose_venue(checked,venue['source_id'],self.services)
        self.file(stem+'selected.json',encode(selected));self.file(stem+'selection.json',json_bytes(choice))
        cp=configured_start(self.services,self.prepare_selected(n,selected),self.args);cp,prefix=self.services.initial_frontend(cp)
        self.file(stem+'prefix-before.json',encode(cp));self.file(stem+'prefix-parent.json',json_bytes(prefix))
        records=[a for a in s['actions']if a['after_match']==n-1 and a['action']not in self.used]
        require(len(records)==(1 if prefix is not None else 0),'native graph Map prelude frontier differs')
        gate=None if n==1 else digest(json_bytes(choice))
        if prefix is not None:
            done,receipt=frontend.replay(r,cp,prefix,self.services,s['log'],records[0])
            cp,following=native.after_scene(self.services,done,receipt,n,False,self.args.scene_only_events)
            require(cp is not None and'frontend_action'not in following,'native graph Map prelude needs another event')
            path=frontend.directory(r,records[0]['after_match'],transaction_id=records[0].get('transaction_id'),scene_only=records[0].get('scene_only',False),crew_selection=False,actor_selection=False)
            require((path/'following.json').read_bytes()==json_bytes(following),'native graph Map prelude receipt differs')
            self.consume(records);gate=None if n==1 else digest(json_bytes(receipt))
        plan=self.services.plan(cp,n)
        if 'native_map_projection'in self.declared:
            self.verify_map_plan(n,venue,plan,selected,cp,choice)
        else:require(plan['venue']==venue['fe_id'],'native graph Map/arena differs')
        packed=plan_bytes(plan)if gate is None else plan_bytes(plan,gate)
        wire=launch_epoch_request(token,venue['source_id'],n,plan['checkpoint_sha256'],digest(packed))
        self.file(stem+'launch.txt',wire)
        release=self.load(stem+'launch.json');require(release==s['releases'][n-1]and release['serial']==n
            and release['checkpoint']==plan['checkpoint_sha256']and release['plan_sha256']==digest(packed)
            and release['request_sha256']==digest(wire)and not release.get('automatic'),'native graph Map release differs')
        self.wanted_tags +=[f'[DJTT-NATIVE-HUB] EPOCH version=2 serial={n} request={digest(wire)}',
            f'[DJTT-NATIVE-HUB] LAUNCH source={venue["source_id"]} serial={n} event={cp.sequence} checkpoint={plan["checkpoint_sha256"]} plan={digest(packed)}; no Battle-menu pad route']
        self.visits.append(dict(serial=n,view=view,proof=visit,record=record,previous_return=self.previous_return))
        self.hub=checked;self.token=token
        return cp,plan,packed
    def source_admission(self,n):
        return admission(self.root,self.services,n-1,self.saved['actions'],self.saved['results'][:n-1],self.saved['events'][:n-1],self.saved['log'],self.profile,policy=getattr(self.context,'automatic_source_policy',AUTO_POLICY))
    def automatic_wire(self,n,proof,hashes):
        return transport_request(getattr(self.context,'automatic_source_policy',AUTO_POLICY),proof['next_event'],profile=self.profile,parent=n-1,**hashes)
    def automatic_epoch(self,n):
        cp,plan,proof=self.source_admission(n)
        proof['token']=self.token;raw=json_bytes(proof);stem=f'epochs/{n:04d}/'
        hashes={k:proof[k]for k in('parent_plan','result','summary','receipt','checkpoint','plan')}
        hashes.update(token=self.token,proof=digest(raw));wire=self.automatic_wire(n,proof,hashes)
        self.file(stem+'automatic-proof.json',raw);self.file(stem+'automatic-request.txt',wire);self.file(stem+'automatic-checkpoint.json',encode(cp))
        require(not(self.root/(stem+'map-admission.json')).exists()and not(self.root/(stem+'hub.json')).exists(),'automatic graph epoch manufactured a Map/hub')
        release=self.load(stem+'launch.json');expected=dict(serial=n,elapsed=release['elapsed'],checkpoint=plan['checkpoint_sha256'],plan_sha256=proof['plan'],request_sha256=digest(wire),automatic=True,parent=n-1,proof_sha256=digest(raw))
        require(release==self.saved['releases'][n-1]==expected,'native graph automatic release differs')
        self.automatic_rows.append(expected)
        wanted=f'[DJTT-NATIVE-HUB] AUTOMATIC parent={n-1} serial={n} event={proof["next_event"]} token={self.token} profile={self.profile} request={digest(wire)} proof={digest(raw)} checkpoint={proof["checkpoint"]} plan={proof["plan"]}'
        self.wanted_tags +=[f'[DJTT-NATIVE-HUB] AUTOMATIC-CLEANUP serial={n-1} controllers=0; original Battle.EndUserIDThumbCtrl',
            f'[DJTT-NATIVE-HUB] AUTOMATIC-EXIT parent={n-1} request={digest(wire)}; original main-menu lifecycle bridge',
            f'[DJTT-NATIVE-HUB] AUTOMATIC-KEEP-CACHE parent={n-1} profile={self.profile} caller=0001ec84; retain already loaded selected profile during original menu bridge',
            f'[DJTT-NATIVE-HUB] AUTOMATIC-SHELL parent={n-1} request={digest(wire)}; original main-menu frontend observed',wanted]
        self.wanted_commands+=['Battle.EndUserIDThumbCtrl()','Game.StartMainMenu(3)']
        self.consume([a for ident in proof['scene_actions']for a in self.saved['actions']if a['action']==ident])
        old=(self.root/f'native-appearance-{n:04d}-automatic-parent-profile.bin').read_bytes()
        shell=(self.root/f'native-appearance-{n:04d}-automatic-shell-profile.bin').read_bytes()
        actor=(self.root/f'native-appearance-{n:04d}-actor-profile.bin').read_bytes()
        require(len(old)==len(shell)==len(actor)==0x5950 and old==shell and old[0xc:]==actor[0xc:]
            and old[8]==shell[8]==actor[8]==1,'native graph automatic bridge changed/lost the selected profile')
        self.automatic_count+=1
        return cp,plan,(self.root/f'session/plan-{n:04d}.txt').read_bytes()

    def appearance(self,n,kind):
        raw=lambda stage,part:(self.root/f'native-appearance-{n:04d}-{stage}-{part}.bin').read_bytes()
        proof=bound_profile(raw('typed','setup'),raw('actor','setup'),raw('typed','profile'),raw('actor','profile'),self.profile,self.who['name'])
        controller_ids(raw('before-controller-ids','setup'),raw('controller-ids','setup'),raw('before-controller-ids','profile'),raw('controller-ids','profile'),self.who)
        require([x for x in self.groups[n]if x.startswith('[DJTT-NATIVE-CONTROLLER-ID] ')]
            ==[f'[DJTT-NATIVE-CONTROLLER-ID] serial={n} profile={self.profile} ids=0,-2; original ControllerReturn'],
            'native graph controller-ID frontier differs')
        bound=self.bounds[n-1]
        m=re.fullmatch(r'\[DJTT-NATIVE-HUB\] INPUT-BOUND serial=([0-9]+) port=0 device=([0-9a-f]{8}) original=0001fc10 rebuilt=[01] metadata-restored=1',bound)
        require(m is not None and int(m[1])==n and int(m[2],16)!=0,'native graph human input binding differs')
        if kind=='map':
            import struct
            departed=struct.unpack_from('<I',raw('crib','setup'),0x38c)[0]
            current=struct.unpack_from('<I',raw('typed','setup'),0x38c)[0]
            require(departed and current and departed!=current,'native graph Map launch did not cross its own Crib flow')
            wanted=[f'[DJTT-NATIVE-HUB] KEEP-BATTLE-SETUP serial={n} reset={reset:08x} departed={departed:08x} current={current:08x} profile={self.profile} mask={mask}; old Crib cleanup cannot reset typed Battle state'for reset,mask in((0x1e840,1),(0x1ec50,3))]
            require([x for x in self.groups[n]if x.startswith('[DJTT-NATIVE-HUB] KEEP-BATTLE-SETUP ')]==wanted,
                'native graph Map cleanup ownership differs')
            portrait=returned_profile(self.groups[n],self.profile,n)
        else:
            require(not any(x.startswith('[DJTT-NATIVE-HUB] KEEP-BATTLE-SETUP ')for x in self.groups[n]),
                'automatic graph epoch borrowed an old Crib destructor')
            portrait=automatic_portrait(self.groups[n],self.profile,serial=n)
        return dict(character=proof,result_portrait=portrait)

    def verify_outcome(self,n,physical,cp,plan,initial):
        require((physical['winners'],physical['losers'])==(2,1),'native graph needs actual passive losses')

    def selection_continues(self,selection):
        return automatic_selected(selection)

    def continues_epoch(self,n,cp,done,receipt,following,selection):
        return self.selection_continues(selection)

    def claim_result(self,n,cp,plan,raw):
        h=digest(raw);require(h not in self.result_hashes,'native graph reused a physical result');self.result_hashes.add(h);return h

    def result(self,n,cp,plan,initial):
        r=self.root;s=self.saved;stem=f'epochs/{n:04d}/'
        raw=(r/f'session/match-{n:04d}-result.bin').read_bytes();summary=(r/f'session/match-{n:04d}-summary.bin').read_bytes()
        physical=read_capture(raw);h=self.claim_result(n,cp,plan,raw)
        self.verify_outcome(n,physical,cp,plan,initial)
        done,receipt=self.services.complete(cp,raw,summary,plan)
        self.file(f'provisional/{n:04d}-complete.json',encode(done));self.file(f'provisional/{n:04d}-receipt.json',json_bytes(receipt))
        require(s['events'][n-1]==native.event_record(n,cp,done,receipt,raw,initial),
            'native graph original result conversion/settlement differs')
        try:self.services.complete(done,raw,summary,plan)
        except ValueError:pass
        else:raise ValueError('native graph admitted duplicate settlement')
        token=replay_result(r,cp,done,receipt,results_service(self.services),n,raw,s['log'],s['results'][n-1])
        self.inputs[token+'.press']=f'DJTI1\n{token}\n'.encode()
        following,selection=self.services.following(done,receipt,n+1)
        self.file(f'provisional/{n:04d}-selection.json',json_bytes(selection))
        node=dict(serial=n,sequence=cp.sequence,kind=self.expected_kind,checkpoint_sha256=digest(encode(cp)),
            result_sha256=h,summary_sha256=digest(summary),result_summary_token=token,duplicate_refused=True)
        if self.continues_epoch(n,cp,done,receipt,following,selection):
            require(n<self.count and n not in self.returns and not(r/(stem+'returned-hub.json')).exists(),
                'native graph stopped at or invented a return for an automatic edge')
            self.expected_kind='automatic';self.nodes.append(node);return
        complete,stop,proof,post=complete_return(r,self.services,done,receipt,n,s['actions'],s['log'],scene_only_events=self.args.scene_only_events,policy=getattr(self.context,'native_return_completion',RETURN_POLICY))
        self.consume(post);self.file(stem+'return-checkpoint.json',encode(complete));self.file(stem+'return-completion.json',json_bytes(proof))
        returned=snapshot(complete,self.services,retail_venues=True);cap,view=self.capsule(returned)
        self.file(stem+'returned-hub.json',returned.encode());self.file(stem+'returned-source.json',json_bytes(view));self.file(stem+'returned-capsule.txt',cap)
        packed=(r/f'session/plan-{n:04d}.txt').read_bytes()
        wire=return_epoch_request(self.token,n,digest(packed),h,digest(summary),digest(cap));self.file(stem+'return.txt',wire)
        rows=[x for x in s['returns']if x['serial']==n]
        require(len(rows)==1 and rows[0]['request_sha256']==digest(wire)
            and rows[0]['returned_hub_sha256']==digest(returned.encode()),'native graph return record differs')
        row=rows[0]
        expected=f'[DJTT-NATIVE-HUB] RETURN serial={n} from={self.token} to={digest(returned.encode())} capsule={digest(cap)} result={h} summary={digest(summary)}'
        require(n in self.returns and self.returns[n]['text']==expected,'native graph lacks actual typed native return')
        self.wanted_tags +=[f'[DJTT-NATIVE-HUB] RETURN-EPOCH serial={n} request={digest(wire)}',expected]
        self.wanted_cleanups.append(f'[DJTT-NATIVE-HUB] RESULT-CLEANUP serial={n} controllers=0; original Battle.EndUserIDThumbCtrl')
        self.wanted_commands+=['Battle.EndUserIDThumbCtrl()',f'MemCard.SetCurrentUserIndex({self.profile},0)',
            'Controller.ControllerSetup(-1,0,99,0)','Controller.ControllerSetup(0,0,99,0)','Game.StartStoryMode(0,0)']
        require(s['releases'][n-1]['elapsed']<row['source_confirmed']<=row['native_crib']<s['elapsed'],
            'native graph returned before source/physical completion')
        self.previous_return=self.returns[n];self.native_returns+=1;self.hub=returned;self.expected_kind='map'
        node['returned_hub_sha256']=digest(returned.encode());node['return']=row;self.nodes.append(node)
        if n<self.count:
            self.chains.append(dict(serial=n,next_serial=n+1,return_marker=self.previous_return))
            return
        close=s['manual_native_return']
        require(close is not None and close['return_marker']==self.previous_return
            and close['log_start']==self.previous_return['log_end']and close['native_crib']==row['native_crib']
            and close['finish_elapsed']<s['elapsed'],'native graph final native visit boundary differs')
        final,visit=replay_visit(returned,self.services,view,s['log'],close['log_start'],close['log_end'],
            r/f'return-visits/{n:04d}',require_map=False,return_entry=True,result_cleanup=True)
        self.file(stem+'manual-return-replay.json',json_bytes(visit))
        require(close['phone_sync']==visit['sync']and{x['id']for x in view['selected_messages']if x['flag']==2}
            <={x['id']for x in visit['phone']['read_callbacks']},'native graph final phone/read closure differs')
        self.wanted_tags +=[x['text']for x in visit['runtime_tags']]
        final_calls=[c for pos,c in self.calls if close['log_start']<pos<=close['log_end']]
        require(native_save_quit_seen(final_calls),'native graph lacks actual final Save/Quit')
        require(not any(pos>close['log_end']for pos in self.hub_rows),
            'native graph omitted a late source call')
        self.file('final-hub.json',final.encode());self.file('next-capsule.txt',cap)
        self.hub=final;self.final_visit=visit;self.close=close

    def qa_inputs(self):
        s=self.saved;expected=[]
        pulses={p['label']:p for p in s['pulses']}
        require(len(pulses)==len(s['pulses']),'native graph repeats a QA pad label')
        for visit in self.visits:
            n=visit['serial'];v=visit['record']['venue'];token=visit['record']['hub_sha256']
            moves=[m for m in s['navigation']if m['serial']==n]
            require(moves and moves[-1]['key']=='a'and moves[-1]['source']==v['source_id']
                and all(m['key']in('up','down','left','right')for m in moves[:-1]),'native graph Map navigation differs')
            for i,m in enumerate(moves,1):
                require(m['info_log_end']<visit['record']['selection']['log_end'],'native graph QA used a future Map highlight')
                if m['source']is not None:
                    place=next((x for x in visit['view']['native_venues']if x['source_id']==m['source']),None)
                    require(place is not None and self.photos.get(m['info_log_end'])==f'[DJTT-NATIVE-HUB] MAP-PHOTO source={place["source_id"]} pin={place["fe_id"]} file=vp{place["fe_id"]+1} token={token}',
                        'native graph QA Map move lacks actual source photo')
                expected.append((f'{n}:map-move-{i}',m['key'],m['elapsed']))
            label=f'{n}:qa-open-initial-map';require(label in pulses,'native graph lacks its QA Map entry')
            expected.append((label,'a',pulses[label]['elapsed']))
            for read in visit['proof']['phone']['read_callbacks']:
                if read['previous']==2:
                    label=f'{n}:qa-continue-initial-{read["log_end"]}';require(label in pulses,'native graph forced phone input is missing')
                    expected.append((label,'a',pulses[label]['elapsed']))
            expected.extend(qa_inbox_detour(s['log'],visit['proof'],s['pulses'],n))
            earliest=0 if n==1 else next(x['return']['native_crib']for x in self.nodes if x['serial']==n-1)
            require(all(earliest<=p['elapsed']<=s['releases'][n-1]['elapsed']for p in s['pulses']if p['label'].startswith(str(n)+':')),
                'native graph Map QA overlapped combat')
        require({m['serial']for m in s['navigation']}=={v['serial']for v in self.visits},'automatic graph epoch contains Map navigation')
        require([(p['label'],p['key'],p['elapsed'])for p in s['pulses']]==sorted(expected,key=lambda p:p[2]),
            'native graph contains another QA pad action')
        qa=s['return_qa'];require(qa is not None and qa['phase']=='done'
            and all(self.close['start_elapsed']<=p['elapsed']<s['elapsed']and p['key']in('a','b','up','down','left','right')for p in qa['pulses']),
            'native graph final menu QA overlapped combat')
        all_pulses=sorted(s['pulses']+qa['pulses'],key=lambda p:p['elapsed'])
        require((self.root/'live-pad.txt').read_text()==''.join(p['key']+':180\n'for p in all_pulses),
            'native graph physical pad transport differs')

    def run(self):
        for n in range(1,self.count+1):
            kind=self.expected_kind
            cp,plan,packed=self.map_epoch(n)if kind=='map'else self.automatic_epoch(n)
            self.file(f'provisional/{n:04d}-before.json',encode(cp));self.file(f'session/plan-{n:04d}.txt',packed)
            initial=read_initial((self.root/f'session/match-{n:04d}-initial.bin').read_bytes(),plan)
            require(initial==self.saved['initializations'][str(n)],'native graph initialization differs')
            if n>1:self.wanted_ready.append(f'[DJTT-PLAN] verified next event={cp.sequence} serial={n} checkpoint={plan["checkpoint_sha256"]}')
            self.start_commands(plan);self.result(n,cp,plan,initial)
            self.nodes[-1]['native_character']=self.appearance(n,kind)
        s=self.saved
        require(hasattr(self,'final_visit')and self.expected_kind=='map','native graph ended before a completed source hub')
        require(self.tags==self.wanted_tags and self.commands==self.wanted_commands
            and self.readies==self.wanted_ready and self.cleanups==self.wanted_cleanups,
            'native graph command/tag/readiness frontier differs')
        require(len(s['returns'])==self.native_returns==len(self.returns)
            and s['native_chained_returns']==self.chains,'native graph return/next-Map frontier differs')
        require(s.get('automatic_events')==self.automatic_rows,'native graph automatic-event metadata differs from verified launches')
        require(self.used==[a['action']for a in s['actions']],'native graph orphaned source actions')
        require({p.name for p in(self.root/'ui-input').iterdir()}==set(self.inputs)
            and all((self.root/'ui-input'/k).read_bytes()==v for k,v in self.inputs.items()),
            'native graph orphaned/changed UI acknowledgement inputs')
        require(len([c for _,c in self.calls if c.lower().startswith('memcard.save(')])==1,
            'native graph contains another native save')
        self.qa_inputs()
        require(self.library.load('djtt',self.slot['slot'])==self.before
            and mounted_source(self.root/'data/extracted')==self.stock,'native graph protected source changed during replay')
        return dict(schema='djtt-native-source-graph-replay-1',policy=self.context.policy,
            requested_minimum=self.minimum,physical_fights=self.count,actual_losses=self.count,
            actual_map_selections=len(self.visits),automatic_encounters=self.automatic_count,
            native_crib_returns=self.native_returns,source_summaries=self.count,source_actions=self.used,
            epochs=self.nodes,initial_source_admission=self.initial,final_native_phone=self.final_visit,
            final_hub_sha256=digest(self.hub.encode()),native_entry=entry(self.root,self.who),
            native_save_quit=True,native_saves_restored=True,source_slot_unchanged=True,
            exact_native_command_replay=True,qa_combat_inputs=0,new_wins=0,new_permanent_credits=0,
            campaign_published=False,scope='Actual passive losses through original source-selected Map and automatic epochs, native character/input/results, source summaries, returned phone reads and SaveQuit. No supplied wins, exact scoring or full campaign completion claim.')


def audit(root,argument_file,*,context_class,minimum):
    return Replay(root,argument_file,context_class,minimum).run()
