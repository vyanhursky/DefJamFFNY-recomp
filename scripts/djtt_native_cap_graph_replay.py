"""Shared read-only CAP graph edges; outcome/input ownership belongs to callers."""
from djtt_native_campaign_replay import Replay
from djtt_native_cap_chain import admission,request
from djtt_native_source_scene_frontier import replay as scene_frontier
from djtt_native_automatic import require


class CapGraphReplay(Replay):
    def __init__(self,root,argument_file,context,minimum):
        super().__init__(root,argument_file,context,minimum);self.cap_edges=[]
    def continues_epoch(self,n,cp,done,receipt,following,selection):
        _,_,following,selection,_=scene_frontier(self.root,self.services,done,receipt,n,self.saved['actions'],
            self.saved['log'],scene_only_events=self.args.scene_only_events)
        if following is None:
            require(selection.get('hub_ready')is True,'CAP QA ended at an unqualified non-hub boundary')
            return False
        require(following.phase=='awaiting_result','CAP QA next physical frontier differs')
        return True
    def source_admission(self,n):
        return admission(self.root,self.services,n-1,self.saved['actions'],self.saved['results'][:n-1],
            self.saved['events'][:n-1],self.saved['log'],self.profile)
    def automatic_wire(self,n,proof,hashes):
        self.cap_edges.append(f'[DJTT-NATIVE-CAP] parent={n-1} parent-event={proof["parent_event"]} parent-stage={proof["parent_stage"]} parent-count={proof["parent_count"]} parent-lineup={proof["parent_lineup"]} event={proof["next_event"]} stage={proof["next_stage"]} count={proof["next_count"]} lineup={proof["next_lineup"]} winner={proof["winner"]}')
        return request(profile=self.profile,parent=n-1,parent_event=proof['parent_event'],
            parent_stage=proof['parent_stage'],parent_count=proof['parent_count'],parent_lineup=proof['parent_lineup'],
            event=proof['next_event'],stage=proof['next_stage'],count=proof['next_count'],lineup=proof['next_lineup'],
            winner=proof['winner'],**hashes)

    def require_native_edges(self):
        actual=[line for group in self.groups.values()for line in group if line.startswith('[DJTT-NATIVE-CAP] ')]
        require(actual==self.cap_edges,'CAP native stage/lineup admission metadata differs')
        return actual
