"""Exact native launch generations, preserving historical source evidence."""
BOOT = ('Controller.ControllerBootup()', 'Controller.ControllerBind(0)')


def with_input_bootstrap(commands):
    result = []
    for command in commands:
        result.append(command)
        if command == 'Game.SetMatchType(0)': result.extend(BOOT)
    return result


def commands_match(actual, legacy, *, require_bootstrap=False):
    # Only the complete generation changes: never discard unexpected commands.
    return actual == with_input_bootstrap(legacy) or (not require_bootstrap and actual == legacy)

CONTROLLER_RETURN_POLICY='original-controller-return-1'
CONTROLLER_RETURN=('Controller.ControllerReturn(0)','Controller.ControllerReturn(1)')



def menu_opponent(plan,*,full_campaign=False):
    """Exact existing hidden-stock bootstrap, after source-plan admission.

    The original normal CPU slot is subsequently replaced before resource/actor
    initialization. This never changes the source opponent or expected core.
    Legacy policies must not acquire that full-campaign path implicitly.
    """
    if type(full_campaign)is not bool:raise ValueError('full campaign menu policy must be explicit')
    hidden=(41,72),(52,11),(78,41),(40,69)
    return 3 if full_campaign and(plan['opponent'],plan['opponent_core'])in hidden else plan['opponent']


def menu_opponent_commands(plan,*,full_campaign=False):
    """Existing dev_unlock setup, including event75's legacy alternate hook.

    Full campaign issues ordinary CPU setup and then event75 issues its second
    original setup. Expect that exact sequence; never discard generic duplicates.
    """
    opponent=menu_opponent(plan,full_campaign=full_campaign)
    command=f'Controller.ControllerSetup(1,-1,{opponent},1)'
    return [command]*(2 if full_campaign and plan.get('sequence')==75 else 1)
