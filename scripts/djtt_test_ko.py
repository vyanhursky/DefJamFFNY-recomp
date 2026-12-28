"""Explicit test-only original health/state24 intervention; never human evidence."""
import re
POLICY='djtt-controlled-native-health-state24-1'
PROTECTED_POLICY='djtt-controlled-native-protected-player-health-state24-2'

def request(serial,winner,fighting_steps,mode,opponent_core,initial,plan):
    if any(type(x)is not int for x in(serial,winner,fighting_steps,mode,opponent_core))or not(1<=serial<=100 and winner in(0,1)and 60<=fighting_steps<=3600 and mode in(2,5,19,21)and 0<=opponent_core<=190):raise ValueError('controlled KO identity/timing differs')
    if any(not isinstance(x,str)or not re.fullmatch('[0-9a-f]{64}',x)for x in(initial,plan)):raise ValueError('controlled KO digest differs')
    return f'DJTK1\n{serial}\n{winner}\n{fighting_steps}\n{mode}\n{opponent_core}\n{initial}\n{plan}\n'.encode('ascii')


def protected_request(serial,winner,fighting_steps,mode,opponent_core,initial,plan):
    if winner!=0 or type(winner)is not int or initial=='0'*64 or plan=='0'*64:
        raise ValueError('protected QA requires a bound player0 win')
    return request(serial,winner,fighting_steps,mode,opponent_core,initial,plan).replace(b'DJTK1\n',b'DJTK2\n',1)


def require_natural_outcome_environment(environment):
    """Old human/passive policies may not borrow labelled induced outcomes."""
    if any(key.startswith('RECOMP_DJTT_TEST_KO') for key in environment):
        raise ValueError('controlled KO is not natural/human outcome evidence')


def require_natural_outcome_log(path):
    with open(path,'rb') as stream:
        if any(line.startswith((b'[DJTT-TEST-KO',b'[DJTT-TEST-PROTECTION]')) for line in stream):
            raise ValueError('controlled KO log cannot qualify natural/human outcomes')


OWNED_POLICY='djtt-controlled-owned-first-fight-health-state24-3'


def owned_request(serial,winner,fighting_steps,mode,opponent_core,initial,plan):
    """New wire for the exact owned generation6 Rome/Heights gate only."""
    if any(type(v)is not int for v in(serial,winner,mode,opponent_core))or(serial,winner,mode,opponent_core)!=(1,0,6,60):
        raise ValueError('owned QA requires the exact first-fight win domain')
    raw=protected_request(serial,winner,fighting_steps,5,opponent_core,initial,plan).splitlines()
    raw[0]=b'DJTK3';raw[4]=b'6';return b'\n'.join(raw)+b'\n'


INSTALLED_POLICY='djtt-controlled-installed-health-state24-4'
UNPROTECTED_STOCK_MODES=(0,3,9,11,14,16,17,22,24,26,27)


def installed_request(serial,winner,fighting_steps,mode,opponent_core,initial,plan):
    """One timed QA win on an independently admitted installed match."""
    if type(mode)is not int or type(fighting_steps)is not int or not 1200<=fighting_steps<=1800:
        raise ValueError('installed QA needs 20 to 30 seconds of fighting')
    raw=protected_request(serial,winner,fighting_steps,5 if mode in (4,6)+UNPROTECTED_STOCK_MODES else mode,opponent_core,initial,plan).splitlines()
    raw[0]=b'DJTK4'
    raw[4]=str(mode).encode('ascii')
    return b'\n'.join(raw)+b'\n'


INSTALLED_PROTECTED_POLICY='djtt-controlled-installed-protected-player-health-state24-5'


def installed_protected_request(serial,winner,fighting_steps,mode,opponent_core,initial,plan,*,event=None):
    """Timed installed QA using separately labelled, plan-bound P1 protection."""
    protected_stock_events={14:636,16:992,17:992,22:636}
    if mode in UNPROTECTED_STOCK_MODES and (mode not in protected_stock_events or event!=protected_stock_events[mode]):
        raise ValueError('installed protected QA does not admit this measured stock mode')
    return installed_request(serial,winner,fighting_steps,mode,opponent_core,initial,plan).replace(b'DJTK4\n',b'DJTK5\n',1)
