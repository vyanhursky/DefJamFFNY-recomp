"""Bind a labelled QA KO to the actual owned fight result producers."""
import json,struct,math
from djtt_story_campaign import digest
from djtt_test_ko import INSTALLED_POLICY,INSTALLED_PROTECTED_POLICY,OWNED_POLICY,installed_request,installed_protected_request,owned_request
from djtt_owned_cap_plan import INSTALLED_POLICY as INSTALLED_PLAN,packet
from djtt_native_shop_wallet import require



def protection_line(serial, plan, event):
 return f'[DJTT-TEST-PROTECTION] ACTIVE serial={serial} event={event} plan={plan}; TEST ONLY P1 health'


def native_result_line(result):
 return (f"[DJTT-STORY-CAPTURE] result={result['code']} winners={result['winners']} losers={result['losers']} "
         f"step={result['step']} bytes=20416 io_error=0; private raw evidence")


def supports_protection(plan):
 arena=(plan.get('venue'),plan.get('mode'))
 return plan['policy']==INSTALLED_PLAN and (plan['event']==996 or
        (plan['event'] in (7,12) and arena==(8,5)) or
        (plan['event']==636 and arena in ((2,22),(13,14),(18,6))) or
        (plan['event']==992 and arena in ((10,16),(26,17))) or
        (plan['event']==997 and arena in ((8,5),(11,4))))


def protection_requested(plan,environment):
 if environment.get('RECOMP_DJTT_TEST_KO_PROTECTED')!='1' or environment.get('RECOMP_DJTT_TEST_KO_INSTALLED_SERIES')!='1':
  return False
 event=plan['event']
 return supports_protection(plan) and (event==996 or
        (event==7 and environment.get('RECOMP_DJTT_TEST_KO_PROTECTED_DRAGON_HOUSE')=='1') or
        (event==12 and environment.get('RECOMP_DJTT_TEST_KO_PROTECTED_SE12')=='1') or
        (event==636 and environment.get('RECOMP_DJTT_TEST_KO_PROTECTED_SE636')=='1') or
        (event==992 and environment.get('RECOMP_DJTT_TEST_KO_PROTECTED_SE992')=='1') or
        (event==997 and environment.get('RECOMP_DJTT_TEST_KO_PROTECTED_SE997')=='1'))


def verify_protection(plan,lines,*,requested):
 marks=[line for line in lines if line.startswith('[DJTT-TEST-PROTECTION]')]
 if not requested:
  require(not marks,'unexpected installed health protection')
  return None
 require(supports_protection(plan),'protected QA requires a qualified installed encounter')
 plan_sha=digest(packet(plan))
 serial=plan['serial']
 require(marks==[protection_line(serial,plan_sha,plan['event'])],'installed health protection lacks its bound activation')
 return dict(policy='djtt-installed-health-protection-1',serial=serial,event=plan['event'],plan=plan_sha,player_slot=0)


def verify(root,plan,initial,result,lines,request):
 require(isinstance(request,bytes)and len(request)<320,'owned KO request extent differs')
 fields=request.splitlines();require(len(fields)==8 and fields[3].isdigit(),'owned KO request shape differs')
 protected=fields[0]==b'DJTK5'
 timed=protected or fields[0]==b'DJTK4'
 serial,mode,core=(plan['serial'],plan['mode'],plan['opponent_core']) if timed else (1,6,60)
 if timed:
  require(plan['policy']==INSTALLED_PLAN and (not protected or supports_protection(plan)) and result['code']in(9,33) and
          result['fighters'][1]['state']==24 and result['fighters'][0]['health']>0,
          'installed controlled win lacks an actual current CAP KO')
 producer=installed_protected_request if protected else installed_request if timed else owned_request
 policy=INSTALLED_PROTECTED_POLICY if protected else INSTALLED_POLICY if timed else OWNED_POLICY
 options={'event':plan['event']} if protected else {}
 require(request==producer(serial,0,int(fields[3]),mode,core,digest(initial),digest(packet(plan)),**options),
         'owned KO request differs from actual initial/plan')
 raw=(root/f'test-ko-{serial:04d}.json').read_bytes();require(len(raw)<2048,'owned KO receipt exceeds bound');row=json.loads(raw)
 expected=dict(policy=policy,serial=serial,winner=0,loser=1,mode=mode,opponent_core=core,request=digest(request),initial=digest(initial),plan=digest(packet(plan)),human_win=False,combat_scoring_qualified=False)
 numbers={'step','fighting_steps','health_before','state_before'}
 if protected:
  expected['qa_health_protection']=True
  numbers.update(('winner_health_word','winner_capacity_word'))
 require(type(row)is dict and set(row)==set(expected)|numbers and all(type(row.get(k))is type(v)and row[k]==v for k,v in expected.items()),'owned KO receipt identity/label differs')
 require(all(type(row[k])is int for k in numbers)and 0<row['step']<result['step']and int(fields[3])<=row['fighting_steps']<=(1800 if timed else 3600) and 0<=row['health_before']<=0xffffffff and 0<=row['state_before']<=0xffffffff,'owned KO timing/state differs')
 health=struct.unpack('<f',struct.pack('<I',row['health_before']))[0];require(math.isfinite(health)and 0<health<=10000,'owned KO original health differs')
 if protected:
  words=row['winner_health_word'],row['winner_capacity_word']
  require(all(0<=word<=0xffffffff for word in words),'protected QA fighter health words differ')
  hp,capacity=struct.unpack('<2f',struct.pack('<2I',*words))
  require(math.isfinite(hp) and math.isfinite(capacity) and 0<hp<=capacity<=10000,
          'protected QA fighter health differs')
 intervention='protected player health and original loser health/state24' if protected else 'original health/state24'
 expected_apply=f"[DJTT-TEST-KO] APPLY serial={serial} winner=0 loser=1 step={row['step']} request={row['request']}; TEST ONLY {intervention}, not human combat"
 expected_applied=f'[DJTT-TEST-KO] APPLIED serial={serial} health=00000000 state=24 results=0; original simulation must decide result'
 events=[v for v in lines if v.startswith('[DJTT-TEST-KO')]
 require(events==[expected_apply,expected_applied]and result['winners']==1 and result['losers']==2,'owned KO lacks its unique actual intervention/result producers')
 if timed:
  controller=[line for line in lines if line.startswith('[DJTT-NATIVE-HUB] INPUT-BOUND ')]
  require(len(controller)==1 and controller[0].startswith(f'[DJTT-NATIVE-HUB] INPUT-BOUND serial={serial} port=0 '),
          'installed timed KO lacks its original controller binding')
  activation=[protection_line(serial,row['plan'],plan['event'])] if protected else []
  actual=[line for line in lines if line.startswith(('[DJTT-NATIVE-HUB] INPUT-BOUND ',
      '[DJTT-TEST-PROTECTION]', '[DJTT-TEST-KO', '[DJTT-STORY-CAPTURE] result='))]
  require(actual==controller+activation+events+[native_result_line(result)],
          'installed timed KO producers are outside their native order')
 return dict(schema='djtt-installed-win-controlled-provenance-1' if timed else 'djtt-owned-first-win-controlled-provenance-1',receipt=digest(raw),request=digest(request),policy=policy,human_win=False,combat_scoring_qualified=False,**({'qa_health_protection':True} if protected else {}))
