#!/usr/bin/env python3
"""Qualify an opaque presentation cover across the original automatic bridge."""
import json
from pathlib import Path
from djtt_native_campaign_loop import Controller as Loop
from djtt_native_automatic import require

POLICY='djtt-native-covered-automatic-loop-1'
COVER='djtt-native-automatic-input-ready-cover-1'

class Controller(Loop):
    policy=POLICY
    def configuration_context(self,config):
        config=super().configuration_context(config);config['native_transition_cover']=COVER;return config
    def environment_context(self,env):
        env=super().environment_context(env);env['RECOMP_DJTT_NATIVE_TRANSITION_COVER']='1';return env


class ExitDiagnosticController(Controller):
    policy='djtt-native-covered-exit-diagnostic-1'
    def configuration_context(self,config):
        config=super().configuration_context(config)
        config['native_exit_loader_probe']='original-save-quit-two-context-io-read-only-3'
        return config
    def environment_context(self,env):
        env=super().environment_context(env)
        env.update(RECOMP_DJTT_NATIVE_IO_PROBE=str(self.root),RECOMP_DJTT_NATIVE_EXIT_IO_PROBE='1')
        return env


from djtt_native_pool148 import Controller as Pooled
class PooledExitController(ExitDiagnosticController,Pooled):
    policy='djtt-native-covered-pooled-exit-diagnostic-1'


def cover_observations(root,s,*,allow_empty=False):
    root=Path(root)
    needed=dict(RECOMP_DJTT_NATIVE_TRANSITION_COVER='1',RECOMP_TEST_OBSERVATIONS='1',
        RECOMP_DJTT_STORY_PREVIEW=str(root/'card.txt'),RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR=str(root/'session'))
    require(all(s['identity']['environment'].get(k)==v for k,v in needed.items()),'native cover input-guard observation context differs')
    rows=[]
    with Path(s['log']).open()as f:
        for n,line in enumerate(f,1):
            if line.startswith(('[DJTT-NATIVE-TRANSITION]','[DJTT-TRANSITION-UI]','[DJTT-NATIVE-HUB] AUTOMATIC-SHELL ','[DJTT-NATIVE-HUB] INPUT-BOUND ')):
                rows.append((n,line.strip()))
    targets=[r['serial']for r in s['automatic_events']]
    require(len(set(targets))==len(targets)and all(type(x)is int and 2<=x<=100 for x in targets),'native cover target ledger differs')
    markers=[t for _,t in rows if t.startswith(('[DJTT-NATIVE-TRANSITION]','[DJTT-TRANSITION-UI]'))]
    require(len(markers)==4*len(targets),'native cover contains an orphaned lifecycle')
    for serial in targets:
        def one(prefix):
            found=[n for n,t in rows if t.startswith(prefix)]
            require(len(found)==1,'native cover missing/duplicate lifecycle: '+prefix);return found[0]
        begin=one(f'[DJTT-NATIVE-TRANSITION] BEGIN parent={serial-1} serial={serial};')
        draw=one(f'[DJTT-TRANSITION-UI] DRAW serial={serial} alpha=255;')
        ready=one(f'[DJTT-NATIVE-TRANSITION] READY serial={serial};')
        retired=one(f'[DJTT-TRANSITION-UI] RETIRED serial={serial};')
        bound=one(f'[DJTT-NATIVE-HUB] INPUT-BOUND serial={serial} ')
        shell=one(f'[DJTT-NATIVE-HUB] AUTOMATIC-SHELL parent={serial-1} ')
        require(begin<draw<shell<bound<ready<retired,'native cover did not span original loading/input readiness')
    require(targets or allow_empty,'native cover gate needs an actual automatic encounter')
    return dict(policy=COVER,serials=targets,opaque_draw_observed=bool(targets),
        retires_after_original_input_ready=True,guest_state_or_results_written=False,
        human_visual_review_pending=True)


def audit(root,arguments):
    from djtt_native_campaign_replay import audit as replay
    root=Path(root);s=json.loads((root/'session.json').read_text());decl=json.loads((root/'hub-session.json').read_text())
    context={POLICY:Controller,ExitDiagnosticController.policy:ExitDiagnosticController,PooledExitController.policy:PooledExitController}.get(decl['policy'])
    require(context is not None,'unknown native covered context')
    accepted=replay(root,arguments,context_class=context,minimum=decl['qa_fights'])
    accepted['native_transition_cover']=cover_observations(root,s)
    if issubclass(context,ExitDiagnosticController):
        env=s['identity']['environment']
        require(env.get('RECOMP_DJTT_NATIVE_IO_PROBE')==str(root)and env.get('RECOMP_DJTT_NATIVE_EXIT_IO_PROBE')=='1','native exit probe environment differs')
        with Path(s['log']).open()as f:exit_rows=[line.strip()for line in f if line.startswith('[DJTT-NATIVE-EXIT] ')]
        serial=len(s['events'])
        require(exit_rows==[
            f'[DJTT-NATIVE-EXIT] REQUESTED serial={serial}; original Save/Quit observation only',
            f'[DJTT-NATIVE-EXIT] MENU serial={serial}; original frontend observed'],
            'native exit probe request/menu lifecycle differs')
        accepted['native_exit_loader_probe']=dict(policy='original-save-quit-two-context-io-read-only-3',serial=serial,
            actual_menu_observed=True,io_operations_completed_or_signalled=0)
    return accepted


if __name__=='__main__':
    from djtt_native_full_hub_cycles import parser,run
    from djtt_native_player_session import controller_type
    p=parser();p.add_argument('--qa-fights',type=int,default=3);p.add_argument('--exit-diagnostic',action='store_true');p.add_argument('--pooled-events',action='store_true');opts=p.parse_args()
    require(not opts.pooled_events or opts.exit_diagnostic,'pooled covered QA requires the explicit exit diagnostic')
    limit=12 if opts.pooled_events else 8
    require(type(opts.qa_fights)is int and 3<=opts.qa_fights<=limit,'covered QA exceeds its explicit actual-fight bound')
    base=controller_type(json.loads(opts.source.read_text()),qa_fights=opts.qa_fights)
    context=PooledExitController if opts.pooled_events else ExitDiagnosticController if opts.exit_diagnostic else Controller
    kind=type('CoveredNativeQA',(context,base),dict(deadline_seconds=2100 if opts.pooled_events else 900))
    print(json.dumps(run(opts,controller_type=kind,policy=context.policy,auditor=audit,isolated_workdir=True),indent=2))
