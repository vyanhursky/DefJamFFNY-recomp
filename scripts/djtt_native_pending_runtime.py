"""Shared preparation for distinct, explicitly launched pending-entry probes.

The retained ordinary hub is a profile/resource binding base only. No pending
source hub or Map admission is created, and no game process is started here.
"""
import os
from pathlib import Path
from types import SimpleNamespace
from djtt_native_pending import ENTRY_POLICY,verify,entry_request
from djtt_native_automatic import require
from djtt_story_campaign import digest,json_bytes,write_once
from djtt_story_campaign_continuous import publish
from djtt_crew_health import mounted_source


def environment(root):
    from djtt_campaign_prototype_native import native_input_environment
    env=native_input_environment(False,menu_guard=True);env.pop('RECOMP_PAD_SCRIPT_VIRTUAL',None)
    env.update(RECOMP_DJTT_NATIVE_ENTRY=str(root/'entry.txt'),RECOMP_DJTT_NATIVE_ENTRY_READY=str(root/'entry-ready.txt'),RECOMP_DJTT_NATIVE_ENTRY_PROOF=str(root/'entry-proof.json'),
        RECOMP_DJTT_NATIVE_APPEARANCE_PROBE=str(root),RECOMP_DJTT_NATIVE_CONTROLLER_RETURN='1',RECOMP_DJTT_NATIVE_FULL_FE_LOG='1',
        RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR=str(root/'session'),RECOMP_DJTT_CAMPAIGN_V2='1',RECOMP_DJTT_CAMPAIGN_PROTOTYPE='1',
        RECOMP_DJTT_FULL_CAMPAIGN='1',RECOMP_DJTT_FULL_PREFIGHTS='1',RECOMP_DJTT_FULL_LIVE_MENUS='1',RECOMP_DJTT_CAMPAIGN_LIMBS='1',
        RECOMP_TEST_OBSERVATIONS='1',RECOMP_DJTT_STORY_PREVIEW=str(root/'card.txt'),RECOMP_DJTT_UI_STYLE='takeover',
        RECOMP_RECORD='0',RECOMP_UNLOCK_ALL='0',RECOMP_TEST_RNG_SEED='1',RECOMP_ASPECT='4:3',RECOMP_START_LOG='1')
    return env


def prepare(opts,*,verifier=verify,entry_builder=entry_request):
    from djtt_native_phone_probe import prepare as prepare_binding
    from djtt_story_campaign_native import native_processes
    require(opts.run,'pending native runtime requires explicit --run')
    cp,plan,packed,origin=verifier(opts.pending)
    binding_source=Path(origin['binding_source'])if 'binding_source'in origin else Path(origin['retained_session'])/'source.json'
    base_opts=SimpleNamespace(work=opts.work,source=binding_source,arguments=Path(origin['arguments']))
    root,base,library,before,args,services,unused=prepare_binding(base_opts)
    require(before['record']['fighter']==origin['protected_source']['fighter'],'pending actor differs from native binding base')
    for old,new in [('source.json','binding-base-source.json'),('hub-before.json','binding-base-hub.json'),('capsule.txt','binding-base-capsule.txt')]:
        (root/old).rename(root/new)
    source=dict(schema=ENTRY_POLICY,pending_source=str(opts.pending.resolve()),binding_base_sha256=digest((root/'binding-base-source.json').read_bytes()))
    write_once(root/'source.json',json_bytes(source));(root/'session').mkdir()
    write_once(root/'session/plan-0001.txt',packed);proof=json_bytes(origin);write_once(root/'entry-proof.json',proof)
    who=before['record']['fighter'];wire=entry_builder(who['native_profile_index'],cp.sequence,plan['checkpoint_sha256'],digest(packed),digest(proof))
    write_once(root/'entry.txt',wire)
    publish(root/'card.txt',b'DJTG1\nTHE TAKEOVER\nResuming the required Jervis fight\nLoading the native character.\n')
    require(not native_processes(),'another native game is running')
    os.environ['DEFJAM_DATA']=str(root/'data');runtime=root/'runtime';runtime.mkdir();(runtime/'game').symlink_to(root/'data/extracted')
    game=Path('game');old=os.readlink(game);stock=mounted_source(root/'data/extracted')
    return SimpleNamespace(root=root,base=base,library=library,before=before,args=args,services=services,
        cp=cp,plan=plan,packed=packed,origin=origin,who=who,token=wire.splitlines()[1],
        runtime=runtime,game=game,old=old,stock=stock,env=environment(root))
