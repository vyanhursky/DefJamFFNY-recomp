"""Bind retained native graph metadata to the independently selected context."""
from djtt_native_automatic import require
from djtt_native_player_session import POLICY as PLAYER_SCHEMA, MAX_FIGHTS, FRONTEND_LOG_POLICY
from djtt_native_commands import CONTROLLER_RETURN_POLICY


def validate(declared,*,policy,return_policy,slot_sha,hub_sha,profile,qa_fights):
    expected=dict(schema=PLAYER_SCHEMA,policy=policy,max_fights=MAX_FIGHTS,
        source_slot_sha256=slot_sha,initial_hub_sha256=hub_sha,native_profile_index=profile,
        qa_fights=qa_fights,frontend_call_log=FRONTEND_LOG_POLICY,
        native_return_completion=return_policy,native_controller_return=CONTROLLER_RETURN_POLICY)
    require(all(declared.get(key)==value for key,value in expected.items())
        and all(type(declared.get(key))is int for key in('max_fights','native_profile_index','qa_fights'))
        and declared.get('assisted')is False and declared.get('live_player')is False,
        'native graph declared source/context/return policy differs')
