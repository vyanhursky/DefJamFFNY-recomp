"""Source-bound DJNA7 CAP scene/fight transport with no QA, combat input or outcome setter."""
from djtt_native_hub_cycles import Mux
from djtt_native_cap_chain import admission,request
from djtt_native_automatic import require
from djtt_story_campaign import digest,json_bytes,write_once
from djtt_story_checkpoint import encode
from djtt_story_campaign_continuous import publish


class CapChainMux(Mux):
    source_admission=staticmethod(admission)
    source_request=staticmethod(request)
    def check_parent(self,proof):pass
    def arm(self,serial,elapsed,checkpoint):
        o=self.owner
        if serial==o.serial:return super().arm(serial,elapsed,checkpoint)
        require(serial==o.serial+1==len(self.releases)+1 and 2<=serial<=100,'compound native epoch differs')
        cp,plan,proof=self.source_admission(o.root,o.services,o.serial,o.child.actions,o.child.results,o.child.events,o.last_log,o.who['native_profile_index'])
        self.check_parent(proof)
        require(checkpoint==plan['checkpoint_sha256'],'compound released source checkpoint differs')
        proof['token']=digest(o.hub.encode());raw=json_bytes(proof)
        hashes={k:proof[k]for k in('parent_plan','result','summary','receipt','checkpoint','plan')}
        hashes.update(token=proof['token'],proof=digest(raw))
        wire=self.source_request(profile=o.who['native_profile_index'],parent=o.serial,parent_event=proof['parent_event'],
            parent_stage=proof['parent_stage'],parent_count=proof['parent_count'],parent_lineup=proof['parent_lineup'],
            event=proof['next_event'],stage=proof['next_stage'],count=proof['next_count'],lineup=proof['next_lineup'],
            winner=proof['winner'],**hashes)
        o.serial=serial;folder=o.folder();folder.mkdir()
        for name,data in [('automatic-proof.json',raw),('automatic-request.txt',wire),('automatic-checkpoint.json',encode(cp))]:write_once(folder/name,data)
        publish(o.root/'automatic-proof.json',raw);publish(o.root/'automatic.txt',wire)
        row=dict(serial=serial,parent=serial-1,elapsed=elapsed,checkpoint=checkpoint,plan_sha256=proof['plan'],
            request_sha256=digest(wire),proof_sha256=digest(raw),automatic=True)
        self.releases.append(row);write_once(folder/'launch.json',json_bytes(row));o.automatic_events.append(row)
