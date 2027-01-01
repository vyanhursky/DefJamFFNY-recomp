"""Original campaign services that yield at ordinary Crib/Map boundaries.

Consecutive fights, scenes, recruitment and mandatory event priority still use
the qualified full provider. Only its ordinary offer-selection branch yields.
The application owns showing/persisting a cached source-checked hub next.
"""
from djtt_campaign_full import FullCampaignServices
from djtt_hub import snapshot,MandatoryEventRequired
from djtt_story_campaign import digest,json_bytes

POLICY='djtt-ordinary-hub-boundary-1'
RETAIL_POLICY='djtt-ordinary-hub-original-venues-1'

def boundary_policy(args):return RETAIL_POLICY if getattr(args,'retail_hub_offers',False)else POLICY


class HubBoundaryServices(FullCampaignServices):
    def select_next_event(self,completed,receipt,serial):
        try:hub=snapshot(completed,self,**(dict(retail_venues=True)if getattr(getattr(self,'args',None),'retail_hub_offers',False)else {}))
        except MandatoryEventRequired:
            return super().select_next_event(completed,receipt,serial)
        if hub.selection['automatic']:
            return super().select_next_event(completed,receipt,serial)
        return None,dict(frontier='ordinary campaign hub',hub_ready=True,policy=boundary_policy(getattr(self,'args',None)),
            receipt_sha256=digest(json_bytes(receipt)),snapshot_sha256=digest(hub.encode()),new_fight_credit=0)
