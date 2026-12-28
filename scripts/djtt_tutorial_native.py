#!/usr/bin/env python3
"""Native tutorial campaign shell, with original text and a deferred combat seam.

Normal controls can review lessons, leave and confirm the opening Meca dialogue.
No native lesson detector is registered yet. Automated routes navigate UI only,
then stop at Meca startup; no fight outcome is generated. A reference-completed
route imports the authenticated PSP learning flags and is labelled accordingly.
"""
import argparse
import json
import os
from pathlib import Path

from djtt_animation import private_output
from djtt_tutorial import TutorialStore, require
from djtt_tutorial_campaign import TutorialServices, seed_bytes, read_seed
from djtt_tutorial_source import compare_capture
from djtt_tutorial_ui import view, card, accepted_action
from djtt_story_campaign import digest, json_bytes, write_once
from djtt_story_checkpoint import encode
from djtt_story import information_message, event_dialogue
from djtt_prefight_source import event_id, patch_opponent
from djtt_dialogue_binding import speaker_bindings
from djtt_scene_ui import UiTrace
from djtt_story_campaign_continuous import GuardedPoll, RuntimeFaultGate, publish
from djtt_story_campaign_native import native_processes
from djtt_campaign_prototype_native import native_input_environment, prototype_start
from djtt_campaign_prototype_services import prototype_plan
from djtt_campaign_plan import plan_bytes, read_initial, identity_maps
from djtt_prefight_start_native import LiveMenu
from djtt_portrait_catalog import source_images
from djtt_prefight_portraits import right_preview


def reference_flags(path, catalog):
    path=Path(path);raw=path.read_bytes()
    require(digest(raw)=='f3f7186cd95bbc4c9e082a393d0c53144f5d15e2403c789adc07181a8c64f1f0',
            'reference completion requires the preserved authentic PSP tutorial object')
    compare_capture(catalog,raw)
    from djtt_story_training_flags import FLAG_OFFSETS
    flags=[raw[at]for at in FLAG_OFFSETS]
    require(flags==[1]*25,'reference is not the authentic complete tutorial')
    return flags,digest(raw)


def tour_choice(state, value, markers):
    """Menu-only QA tour; deliberately cannot assert a combat success."""
    phase=state['phase']
    if phase=='menu':
        if 'attack'not in markers:markers.add('attack');return 'group',0
        if 'defense'not in markers:markers.add('defense');return 'group',1
        if 'special'not in markers:markers.add('special');return 'group',2
        return 'exit',None
    if phase=='lessons':
        group=state['group'];key=f'lesson-{group}'
        if key not in markers:markers.add(key);return 'lesson',(11,17,25)[group]
        return 'back',None
    if phase=='instruction':
        if state['instruction_page']+1<state['lesson_pages'][state['lesson']-1]:return 'next',None
        key=f'practice-{state["lesson"]}'
        if key not in markers:markers.add(key);return 'practice',None
        return 'back',None
    if phase=='practice':return 'cancel',None
    if phase=='exit_prompt'and'cancel-exit'not in markers:markers.add('cancel-exit');return 'back',None
    return 'confirm',None




def catalog_choice(state, value, markers):
    """Review every source lesson/page; all practice attempts remain unlearned."""
    from djtt_tutorial import GROUPS
    reviewed={i for i in range(1,26) if f'reviewed-{i}'in markers}
    phase=state['phase']
    if phase=='menu':
        for group,(low,high)in enumerate(GROUPS):
            if any(i not in reviewed for i in range(low,high+1)):return 'group',group
        return 'exit',None
    if phase=='lessons':
        low,high=GROUPS[state['group']]
        for i in range(low,high+1):
            if i not in reviewed:return 'lesson',i
        return 'back',None
    if phase=='instruction':
        if state['instruction_page']+1<state['lesson_pages'][state['lesson']-1]:return 'next',None
        key=f'practice-{state["lesson"]}'
        if key not in markers:markers.add(key);return 'practice',None
        markers.add(f'reviewed-{state["lesson"]}');return 'back',None
    if phase=='practice':return 'cancel',None
    return 'confirm',None


class TutorialMenu(LiveMenu):
    """Wake the title after long modal training, then use the established route.

    The underlying native title keeps its idle/attract timer while the research
    UI is open. Start is retried only before the first boot-save query; no
    combat input or forced frontend-state mutation is used.
    """
    def __init__(self, script, anchor):
        super().__init__(script, anchor)
        self.wake_next=None;self.boot_seen=False

    def poll(self, tail, elapsed, path):
        if self.gate is None or self.stopped:return
        if tail.saw('game.startgame('):self.stopped=True;return
        if elapsed-self.gate>180:
            raise ValueError('campaign menu setup did not reach combat within180 seconds; unfinished fight remains uncredited')
        if not self.boot_seen:
            if not tail.saw('memcard.querybootupcheck('):
                if elapsed-self.gate>100:raise ValueError('tutorial title wake did not reach save boot')
                if self.wake_next is None or elapsed>=self.wake_next:
                    with Path(path).open('a')as stream:stream.write('start:300\n')
                    self.wake_next=elapsed+2
                return
            self.boot_seen=True
            # The original group's first A is at20 seconds, shortly after its
            # Start14 pulse. Preserve a quiet2s after the real save-boot query.
            self.started[0]=elapsed-18
            self.sent.update(i for i,(group,key,_,_)in enumerate(self.steps)if group==0 and key=='start')
        super().poll(tail,elapsed,path)


def handoff_views(services, store, cp, proof, receipt):
    message=proof['message']
    text=information_message((services.assets/f'maestro/infomation/DE{message:04d}.bin').read_bytes())
    value=dict(schema='djtt-tutorial-message-view-1',revision=store.state['revision'],phase='exit_message',
               title='THE TAKEOVER / TRAINING COMPLETE'if receipt['reason']=='complete'else'THE TAKEOVER / LEAVING TRAINING',
               subtitle='Rollins unlocked'if message==110 else'Training advice',body='\n'.join(text['lines']),
               picture_actor=26,options=[dict(label='Continue',action=dict(kind='release-first-offer'))],source_message=message,
               source_message_sha256=text['sha256'],qualification=receipt['qualification'])
    if receipt['qualification']!='native-pending':value['title']='THE TAKEOVER / PSP REFERENCE COMPLETION'
    value['token']=digest(json_bytes(dict(binding=store.bootstrap['binding'],view=value)))
    views=[value]
    event=event_id(cp.state);raw=(services.assets/f'maestro/eventdata/EV{event:04d}.bin').read_bytes()
    parsed=event_dialogue(patch_opponent(raw,cp.state))
    bindings={r['slot']:r for r in speaker_bindings(patch_opponent(raw,cp.state),cp.state)}
    require(event==928 and {r['actor']for r in bindings.values()}=={-1,40},'opening Meca dialogue differs')
    for number,page in enumerate(parsed['pages']):
        actor=bindings[page['speaker_slot']]['actor']
        item=dict(schema='djtt-tutorial-first-dialogue-1',revision=store.state['revision'],phase='opening_dialogue',
            title='THE TAKEOVER / FIRST CAMPAIGN FIGHT',subtitle='Meca / Red Hook (temporary native venue)'if actor==40 else'Created fighter / Red Hook',
            body='\n'.join(page['lines'][:page['declared_line_count']]),picture_actor=40 if actor==40 else None,
            options=[dict(label='Continue',action=dict(kind='advance-handoff'))],source_event=event,
            source_event_sha256=digest(raw),page=number,speaker_slot=page['speaker_slot'])
        if receipt['qualification']!='native-pending':item['title']='THE TAKEOVER / PSP REFERENCE HANDOFF'
        item['token']=digest(json_bytes(dict(checkpoint=digest(encode(cp)),view=item)))
        views.append(item)
    return views


class TutorialRuntime(GuardedPoll):
    def __init__(self, services, seed, store, root, *, route=None, interrupt_after=None, pictures=True):
        super().__init__()
        self.services,self.seed,self.store,self.root=services,seed,store,root
        self.route,self.interrupt_after=route,interrupt_after
        self.trace,self.faults=UiTrace(),RuntimeFaultGate()
        self.current=None;self.shown={};self.ack_count=0;self.selections={};self.queued={};self.markers=set()
        self.finished=None;self.prefix_end=None;self.initial=None;self.cp=None;self.plan=None;self.exit_proof=None
        self.message_view=None;self.message_done=False;self.handoff_views=[];self.handoff_index=0;self.interrupted=False;self.handoff_at=None
        self.card_path=root/'card.txt';self.live=root/'live-pad.txt';self.ipc=root/'session'
        for directory in ('acks','input','views','attempts','session'): (root/directory).mkdir()
        write_once(self.live,b'')
        self.pictures={}
        if pictures:
            for row,image in source_images(services.elf,services.assets):
                if (row['actor'],row['right_variant'])in((26,True),(40,False)):
                    require(row['strict_member_qualified'],'opening portrait member is not qualified')
                    if row['right_variant']:pixels=right_preview(image).tobytes()
                    else:
                        from PIL import ImageOps
                        pixels=ImageOps.mirror(image.crop((3,38,131,173))).tobytes()
                    self.pictures[row['actor']]=pixels;write_once(root/f'portrait-{row["actor"]}.json',json_bytes(row))
                if set(self.pictures)=={26,40}:break
            require(set(self.pictures)=={26,40},'opening source portraits missing')
        if store.state['phase']=='exited':self.begin_exit()
        else:self.show_training()

    def show(self, value):
        token=value['token'];picture=self.pictures.get(value.get('picture_actor'))if len(value['options'])==1 else None
        write_once(self.root/'views'/(token+'.json'),json_bytes(value))
        raw=card(value,picture=picture);write_once(self.root/'views'/(token+'.card'),raw)
        if picture:write_once(self.root/(token+'.rgba'),picture)
        publish(self.card_path,raw);self.current=value

    def show_training(self):
        self.show(view(self.store,self.services.catalog,self.services.intro))
        if self.store.state['phase']=='practice':
            request=self.store.state['attempt'];write_once(self.root/'attempts'/(request['attempt']+'.json'),json_bytes(request))

    def begin_exit(self):
        receipt,closed,proof=self.services.close_journal(self.seed,self.store)
        cp,offer=self.services.first_offer(self.seed,closed,proof,receipt,venue=6)
        cp=prototype_start(cp);fighters,venues=identity_maps(self.services.assets,self.services.host,self.services.match)
        self.plan=prototype_plan(cp,1,self.services.match,fighters,venues,host=self.services.host)
        self.cp,self.exit_proof=cp,proof
        for name,value in (('exit-receipt',receipt),('exit-proof',proof),('first-offer',offer)):
            write_once(self.root/(name+'.json'),json_bytes(value))
        write_once(self.root/'provisional-first-before.json',encode(cp))
        for name,data in closed.items():write_once(self.root/(f'closed-{name}.bin'),data)
        self.handoff_views=handoff_views(self.services,self.store,cp,proof,receipt)
        self.message_view=self.handoff_views[0];self.show(self.message_view)

    def queue_test(self,elapsed):
        if not self.route:return
        value=self.current;token=value['token'];since=self.shown.get(token)
        if since is None or elapsed-since<1.0:return
        if token not in self.selections:
            if value['phase']in('exit_message','opening_dialogue'):selected=0
            elif self.route in('tour','catalog'):
                kind,number=(catalog_choice if self.route=='catalog'else tour_choice)(self.store.state,value,self.markers)
                options=[i for i,o in enumerate(value['options'])if o['action']['kind']==kind and
                         (number is None or o['action'].get('value')==number)]
                require(len(options)==1,'QA tour has no unique displayed action');selected=options[0]
            else:
                kind='exit'if value['phase']=='menu'else'confirm'
                options=[i for i,o in enumerate(value['options'])if o['action']['kind']==kind]
                require(len(options)==1,'skip route has no unique displayed action');selected=options[0]
            self.selections[token]=selected;self.queued[token]=dict(index=0,next=elapsed)
        selected=self.selections[token];queue=self.queued[token]
        if elapsed<queue['next']:return
        if queue['index']<selected:
            with self.live.open('a')as f:f.write('down:160\n')
            queue['index']+=1;queue['next']=elapsed+.45
        elif queue['index']==selected:
            write_once(self.root/'input'/(token+'.press'),f'DJTI1\n{token}\n'.encode('ascii'))
            queue['index']+=1

    def acknowledgement_directory(self):
        return self.root/'acks'

    def on_handoff_complete(self,tail,elapsed):
        # Default startup boundary; a campaign runtime may own the handoff.
        import harness
        self.menu=TutorialMenu(harness.build_pad_script(harness.ONE_ON_ONE_SETUP+['controllersetup(1,=a@24+4x6']),harness.TITLE_ANCHOR)
        write_once(self.root/'handoff-receipt.json',json_bytes(dict(schema='djtt-tutorial-handoff-1',
            exit_journal_tip=self.store.parent,confirmed_message=self.message_view['token'],confirmed_opening_pages=[v['token']for v in self.handoff_views[1:]],checkpoint_sha256=digest(encode(self.cp)),
            prefix_log_end=self.prefix_end,new_fights=0,new_wins=0,new_earnings=0)))
        publish(self.card_path,b'');publish(self.ipc/'plan-0001.txt',plan_bytes(self.plan));self.menu.release(elapsed)

    def poll_practice(self, tail, elapsed):
        """Windows subclass owns live setup, telemetry and modal/HUD routing.

        Return True after handling an observation/cancel so this tick does not
        also accept a stale UI action. Default has no native combat backend.
        """
        return False

    def record_combat_success(self, evidence):
        require(self.store.state['phase']=='practice','no active tutorial practice attempt')
        self.store.apply(self.store.action('success',evidence=evidence))
        self.show_training()

    def record_combat_cancel(self):
        require(self.store.state['phase']=='practice','no active tutorial practice attempt')
        self.store.apply(self.store.action('cancel'))
        self.show_training()

    def advance(self,tail,elapsed):
        self.faults.check(tail.path)
        if self.finished is not None:return elapsed-self.finished>=3
        if self.store.state['phase']=='practice' and self.poll_practice(tail,elapsed):return False
        if self.prefix_end is not None:
            self.menu.poll(tail,elapsed,self.live)
            path=self.ipc/'match-0001-initial.bin'
            if path.is_file()and path.stat().st_size==10960:
                self.initial=read_initial(path.read_bytes(),self.plan);self.menu.stopped=True;self.finished=elapsed
            return False
        self.trace.poll(tail.path,limit=tail.pos-len(tail.rest))
        for token in self.trace.pages:self.shown.setdefault(token,elapsed)
        token=self.current['token']
        if self.interrupt_after is not None and self.ack_count>=self.interrupt_after:
            if token in self.shown and elapsed-self.shown[token]>=2:
                self.interrupted=True;self.finished=elapsed;publish(self.card_path,b'')
            return False
        self.queue_test(elapsed)
        if token not in self.trace.acks:return False
        action=accepted_action(self.current,self.trace,(self.acknowledgement_directory()/(token+'.ack')).read_bytes())
        write_once(self.root/'views'/(token+'.confirmed.json'),json_bytes(dict(token=token,action=action,log_end=tail.pos-len(tail.rest))))
        self.ack_count+=1
        if self.current['phase']in('exit_message','opening_dialogue'):
            self.handoff_index+=1
            if self.handoff_index<len(self.handoff_views):
                self.show(self.handoff_views[self.handoff_index]);return False
            self.message_done=True;self.prefix_end=tail.pos-len(tail.rest);self.handoff_at=elapsed
            self.on_handoff_complete(tail,elapsed)
        else:
            self.store.apply(action)
            if self.store.state['phase']=='exited':self.begin_exit()
            else:self.show_training()
        return False



def audit_handoff(root, directory, services, seed, store):
    receipt,closed,proof=services.close_journal(seed,store)
    cp,offer=services.first_offer(seed,closed,proof,receipt,venue=6);cp=prototype_start(cp)
    saved=json.loads((directory/'session.json').read_text())
    require(saved.get('save_ok') is True and not saved.get('runtime_faults') and not saved.get('verification_error')
            and saved.get('first_initialization') and saved.get('phase')=='exited' and not saved.get('interrupted'),
            'tutorial startup was not restored and complete')
    require(saved['qualification']==store.bootstrap['qualification'] and saved['learned']==store.state['count'],
            'tutorial native qualification differs')
    for name,value in (('exit-receipt',receipt),('exit-proof',proof),('first-offer',offer)):
        require((directory/(name+'.json')).read_bytes()==json_bytes(value),'tutorial source replay differs: '+name)
    require((directory/'provisional-first-before.json').read_bytes()==encode(cp),'tutorial provisional checkpoint differs')
    require((directory/'closed-profile.bin').read_bytes()==closed['profile'],'tutorial closed profile differs')
    for kind in ('result','summary'):
        require(not list((directory/'session').glob(f'*-{kind}.bin')),'tutorial startup archive contains a fight result')
    expected=handoff_views(services,store,cp,proof,receipt);tokens=[v['token']for v in expected]
    handoff=json.loads((directory/'handoff-receipt.json').read_text())
    require(set(handoff)=={'schema','exit_journal_tip','confirmed_message','confirmed_opening_pages','checkpoint_sha256','prefix_log_end','new_fights','new_wins','new_earnings'}
            and handoff['schema']=='djtt-tutorial-handoff-1' and handoff['exit_journal_tip']==store.parent
            and handoff['checkpoint_sha256']==digest(encode(cp)) and handoff['confirmed_message']==tokens[0]
            and handoff['confirmed_opening_pages']==tokens[1:]
            and handoff['new_fights']==handoff['new_wins']==handoff['new_earnings']==0,'tutorial handoff receipt differs')
    trace=UiTrace();trace.poll(saved['log'],limit=handoff['prefix_log_end'])
    require(trace.pages==saved['ui_pages'] and trace.acks==saved['ui_confirmed'] and trace.acks[-len(tokens):]==tokens
            and trace.pages[-len(tokens):]==tokens and len(set(trace.acks))==len(trace.acks),'tutorial ordered confirmations differ')
    for value in expected:
        token=value['token'];require((directory/'views'/(token+'.json')).read_bytes()==json_bytes(value),'tutorial view differs from source')
        require((directory/'acks'/(token+'.ack')).read_bytes()==f'DJTA1\n{token}\n'.encode('ascii'),'tutorial handoff UI ACK differs')
    fighters,venues=identity_maps(services.assets,services.host,services.match)
    plan=prototype_plan(cp,1,services.match,fighters,venues,host=services.host)
    require(read_initial((directory/'session/match-0001-initial.bin').read_bytes(),plan)==saved['first_initialization']
            and (directory/'session/plan-0001.txt').read_bytes()==plan_bytes(plan),'tutorial initial observation/plan differs')
    require(saved['new_results']==saved['new_wins']==saved['new_earnings']==0,'tutorial archive contains fight credit')
    env=saved['identity']['environment']
    require(env.get('RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR')==str(directory/'session')
            and env.get('RECOMP_DJTT_STORY_PREVIEW')==str(directory/'card.txt'),'tutorial native paths differ')
    return cp,closed


def publish_handoff(root, directory, cp, closed, store):
    marker=dict(schema='djtt-tutorial-publication-1',run=directory.name,journal_tip=store.parent,
                checkpoint_sha256=digest(encode(cp)),profile_sha256=digest(closed['profile']),
                handoff_sha256=digest((directory/'handoff-receipt.json').read_bytes()),
                session_sha256=digest((directory/'session.json').read_bytes()))
    # The exact source run is selected before publishing either derived output.
    # Lost responses and partial output writes can finish idempotently.
    write_once(root/'publication.json',json_bytes(marker))
    write_once(root/'exit-profile.bin',closed['profile']);write_once(root/'first-before.json',encode(cp))
    return marker


def verify_published(root, services, seed, store):
    marker_path=root/'publication.json'
    marker=json.loads(marker_path.read_text()) if marker_path.exists()else None
    if marker is not None:
        require(set(marker)=={'schema','run','journal_tip','checkpoint_sha256','profile_sha256','handoff_sha256','session_sha256'}
                and marker['schema']=='djtt-tutorial-publication-1' and len(marker['run'])==4
                and marker['run'].isdigit() and marker['journal_tip']==store.parent,'tutorial publication marker differs')
        directory=root/'runs'/marker['run'];cp,closed=audit_handoff(root,directory,services,seed,store)
        require(marker['session_sha256']==digest((directory/'session.json').read_bytes())
                and marker['handoff_sha256']==digest((directory/'handoff-receipt.json').read_bytes())
                and marker['checkpoint_sha256']==digest(encode(cp)) and marker['profile_sha256']==digest(closed['profile']),
                'published tutorial source run changed')
    else:
        # Recovery for a process response lost after a restored startup. A fully
        # audited earlier run is enough; do not start another native process.
        candidates=[]
        for directory in sorted((root/'runs').iterdir()) if (root/'runs').exists()else():
            if not (directory/'session.json').is_file():continue
            saved=json.loads((directory/'session.json').read_text())
            if not saved.get('first_initialization') or not saved.get('save_ok') or saved.get('runtime_faults') or saved.get('verification_error'):continue
            cp,closed=audit_handoff(root,directory,services,seed,store);candidates.append((directory,cp,closed))
        require(candidates,'no restored tutorial startup is available for publication')
        # If duplicate old responses exist, they must represent identical source
        # outputs. One selected run is pinned; no extra progression is applied.
        directory,cp,closed=candidates[0]
        require(all(encode(p)==encode(cp) and c==closed for _,p,c in candidates),'tutorial recovery candidates disagree')
    publish_handoff(root,directory,cp,closed,store)
    return dict(verified=True,replay=True,phase='exited',learned=store.state['count'],
                qualification=store.bootstrap['qualification'],native_launches=0,new_results=0,new_earnings=0,
                checkpoint_sha256=digest(encode(cp)))


def prepare_session(args, services, root, *, combat_adapter=None):
    """One atomic preparation record recovers any partial derived-file writes."""
    import base64
    path=root/'preparation.json'
    if path.exists():
        require(args.resume,'tutorial output exists; resume explicitly')
        raw=path.read_bytes();require(len(raw)<=1024*1024,'tutorial preparation exceeds bound')
        prep=json.loads(raw)
        require(set(prep)=={'schema','seed','bootstrap','fresh_proof','catalog'} and prep['schema']=='djtt-tutorial-preparation-1'
                and raw==json_bytes(prep),'tutorial preparation schema/encoding differs')
        seed=read_seed(base64.b64decode(prep['seed'],validate=True));services.validate(seed)
        require(prep['catalog']==services.catalog and prep['bootstrap']['sources']['seed']==digest(seed_bytes(seed)),
                'tutorial preparation source differs')
        if getattr(args,'rng_words',None) is not None:
            require(list(args.rng_words)==seed['rng']['words'],'resumed tutorial research RNG differs')
        if args.fresh_profile:
            require(digest(args.fresh_profile.read_bytes())==seed['profile_origin'].get('sha256'),'resumed fresh profile differs')
        if args.reference_completed_tutorial:
            _,sha=reference_flags(args.reference_completed_tutorial,services.catalog)
            require(prep['bootstrap']['sources'].get('reference_tutorial')==sha,'resumed reference flags differ')
    else:
        require(all(p.is_file() and not p.is_symlink() and p.name.startswith('.djtt-') for p in root.iterdir()),
                'tutorial has files without a committed preparation; preserve evidence and use a fresh directory')
        seed,proof=services.fresh(0,1,profile=args.fresh_profile.read_bytes()if args.fresh_profile else None,
            rng_words=getattr(args,'rng_words',None) or (1,2,3,4))
        if args.reference_completed_tutorial:seed['qualification']='psp-reference-completion'
        bootstrap=services.bootstrap(seed,detector_policy=getattr(combat_adapter,'policy',None))
        if args.reference_completed_tutorial:
            flags,sha=reference_flags(args.reference_completed_tutorial,services.catalog)
            bootstrap.update(flags=flags,intro_pages=0);bootstrap['sources']['reference_tutorial']=sha
        prep=dict(schema='djtt-tutorial-preparation-1',seed=base64.b64encode(seed_bytes(seed)).decode('ascii'),
                  bootstrap=bootstrap,fresh_proof=proof,catalog=services.catalog)
        write_once(path,json_bytes(prep))
    for name,raw in (('seed.json',seed_bytes(seed)),('fresh-proof.json',json_bytes(prep['fresh_proof'])),('catalog.json',json_bytes(prep['catalog']))):
        write_once(root/name,raw)
    return seed,prep['bootstrap']


def run(args, *, combat_adapter=None, runtime_type=TutorialRuntime):
    require(not native_processes(),'another native game is running')
    services=TutorialServices(args.elf,args.assets,args.host)
    root=private_output(args.work);root.mkdir(parents=True,exist_ok=True)
    seed, bootstrap = prepare_session(args, services, root, combat_adapter=combat_adapter)
    store=TutorialStore(root/'journal',bootstrap,resume=(root/'journal/bootstrap.json').exists(),adapter=combat_adapter)
    if (root/'publication.json').exists() or (root/'first-before.json').exists():
        return verify_published(root, services, seed, store)
    if store.state['phase']=='exited' and (root/'runs').exists():
        candidates=[p for p in (root/'runs').glob('*/session.json') if json.loads(p.read_text()).get('first_initialization')]
        if candidates:return verify_published(root, services, seed, store)
    if not args.run_native:return dict(prepared=True,phase=store.state['phase'],native_launches=0,combat_detector='pending Windows integration')
    runs=root/'runs';runs.mkdir(exist_ok=True);runroot=runs/f'{len(list(runs.iterdir()))+1:04d}';runroot.mkdir()
    controller=runtime_type(services,seed,store,runroot,route=args.test_route,interrupt_after=args.interrupt_after)
    import harness
    os.environ['DEFJAM_DATA']=str(args.data_root)
    env=dict(RECOMP_TEST_OBSERVATIONS='1',RECOMP_DJTT_STORY_PREVIEW=str(controller.card_path),
        RECOMP_DJTT_SCENE_ACK_DIR=str(runroot/'acks'),RECOMP_DJTT_UI_INPUT_DIR=str(runroot/'input'),
        RECOMP_PAD_SCRIPT='',RECOMP_PAD_SCRIPT_FORMAT='milliseconds',RECOMP_PAD_LIVE=str(controller.live),RECOMP_RECORD='0',
        RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR=str(controller.ipc),RECOMP_DJTT_CAMPAIGN_V2='1',RECOMP_DJTT_CAMPAIGN_PROTOTYPE='1',
        RECOMP_DJTT_OPENING_RULES='normal',RECOMP_FE_INJECT='setbmcurrentuserindex#*=>MemCard.SetBMCurrentUserIndex(0,2)',
        RECOMP_WINDOW_SHOT=str(runroot/'tutorial-window.bmp'),RECOMP_WINDOW_SHOT_FRAME=str(args.shot_frame),RECOMP_TEST_RNG_SEED='1')
    env.update(native_input_environment(False))
    require(not native_processes(),'another native game started during preparation')
    native=harness.run_game('djtt-tutorial-campaign',secs=args.seconds,scripted=False,controller=controller,env=env,inherit_recomp=False)
    report=dict(schema='djtt-tutorial-native-session-1',log=native.log,identity=native.identity,save_ok=native.save_ok,
        runtime_faults=harness.run_faults(native),verification_error=controller.error,qualification=bootstrap['qualification'],
        phase=store.state['phase'],learned=store.state['count'],acks=controller.ack_count,ui_pages=controller.trace.pages,
        ui_confirmed=controller.trace.acks,ui_menus=controller.trace.menus,interrupted=controller.interrupted,
        first_initialization=controller.initial,new_results=0,new_wins=0,new_earnings=0,native_combat_lessons=0 if combat_adapter is None else None,
        registered_lesson_successes=len(store.state['successes']))
    publish(runroot/'session.json',json_bytes(report))
    shot=runroot/'tutorial-window.bmp'
    if shot.exists():harness.bmp_to_png(shot)
    require(native.save_ok and not report['runtime_faults'] and controller.error is None,
            'tutorial native session did not close at a restored verified boundary')
    require(controller.interrupted or controller.initial is not None,'tutorial did not reach its requested boundary')
    require(not any(controller.ipc.glob('*-result.bin'))and not any(controller.ipc.glob('*-summary.bin')),
            'tutorial startup test unexpectedly completed a fight')
    replay=TutorialStore(root/'journal',bootstrap,resume=True,adapter=combat_adapter)
    require(replay.state==store.state,'tutorial journal changed on replay')
    if controller.interrupted:
        require(not list(controller.ipc.iterdir())and controller.prefix_end is None,
                'interrupted tutorial published a campaign plan')
    else:
        require(controller.message_done and controller.prefix_end is not None,'first fight released before message confirmation')
        trace=UiTrace();trace.poll(native.log,limit=controller.prefix_end)
        require(trace.pages==controller.trace.pages and trace.acks==controller.trace.acks,
                'tutorial UI log interval differs on replay')
        audit_handoff(root,runroot,services,seed,store)
    report['verified']=True;report['journal_replay_identical']=True
    publish(runroot/'session.json',json_bytes(report))
    if not controller.interrupted:
        cp,closed=audit_handoff(root,runroot,services,seed,store)
        publish_handoff(root,runroot,cp,closed,store)
    return {k:report[k]for k in('verified','phase','learned','qualification','acks','interrupted','first_initialization','new_results','new_wins','new_earnings')}


def argument_parser():
    p=argparse.ArgumentParser(description=__doc__)
    for name in('elf','assets','host','data-root','work'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--fresh-profile',type=Path,help='Optional captured original fresh full character, separate from native CAP')
    p.add_argument('--reference-completed-tutorial',type=Path,help='Import authentic PSP25/25 for labelled reference completion; never native-earned')
    p.add_argument('--run-native',action='store_true');p.add_argument('--resume',action='store_true')
    p.add_argument('--test-route',choices=('skip','tour','catalog'),help='UI-only QA route; never completes a lesson or fight')
    p.add_argument('--interrupt-after',type=int,help='Stop after this many confirmations with the next view visible')
    p.add_argument('--rng-words',type=lambda value:tuple(int(n,0)for n in value.split(',')),help='Explicit four-word research RNG; default1,2,3,4. Not retail RNG history.')
    p.add_argument('--seconds',type=int,default=360);p.add_argument('--shot-frame',type=int,default=160)
    return p


if __name__=='__main__':
    print(json.dumps(run(argument_parser().parse_args()),indent=2))
