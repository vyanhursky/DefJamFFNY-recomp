"""Explicit application context for the separately qualified native SE148 pool."""
from djtt_native_pool148 import Controller as Pooled
from campaign_native_required import EXPANDED_POLICY as POLICY


class Controller(Pooled):
    policy=POLICY
    def configuration_context(self,config):
        config=super().configuration_context(config)
        config['native_application_required_events']=POLICY
        return config
