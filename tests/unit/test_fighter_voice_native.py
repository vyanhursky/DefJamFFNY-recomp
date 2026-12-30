"""Native voice adapter against invented guest tables and owned archive bytes."""
import os
from pathlib import Path
import shutil
import struct
import subprocess

import pytest

from test_fighter_ui_native import TYPES
from test_fighter_voice_compile import source, voice, explicit_source
from fighter_voice_compile import VoiceCompiler, encode_voice_bindings, CATEGORIES
from test_fighter_match_teardown_native import definition
import hashlib

ROOT = Path(__file__).resolve().parents[2]
DRIVER = r'''
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "recomp/gen/recomp_types.h"
#include "patches/fighter_voice.h"
unsigned char memory[0xC00000];
uint32_t g_eax,g_ecx,g_edx,g_esp,g_ebx,g_esi,g_edi,g_ebp;
int g_fp_top, enabled=1;
static uint32_t calls,bank601,bank602,bank22;
static char previous[96];
static int fail_load;
static int audio_adapter;
void sub_0003E170_gen(void) {
 // Native rematch setup rewrites voice rows but retains the registered banks.
 for(uint32_t slot=0;slot<4;slot++) MEM32(0x3403B4+slot*0x64)=slot==2?22:5;
 g_eax=1;g_esp+=4;
}
int defjam_fighter_motion_audio(uint32_t input) {
 assert(input==0x2000);
 if(!audio_adapter)return 0;
 sub_0003E170_gen();return 1;
}
int defjam_fighter_caf_audio(uint32_t input) {
 assert(input==0x2000);
 if(audio_adapter!=2)return 0;
 sub_0003E170_gen();return 1;
}
@AUDIO_WRAPPER@
uint32_t defjam_fighter_caf_selection(uint32_t slot) {(void)slot;return 0;}
int defjam_fighter_research_active(void) {return enabled;}
static void entry(void) {
 g_esp=0xB00000;g_eax=101;g_ecx=102;g_edx=103;
 g_ebx=104;g_esi=105;g_edi=106;g_ebp=107;g_fp_top=3;
}
void sub_0001C960(void) {
 uint32_t path=MEM32(g_esp+4);
 assert(path==0xAFFF00&&MEM32(g_esp+8)==0x290E24);
 const char *name=(const char*)XBOX_PTR(path);
 assert(strlen(name)<96&&strcmp(previous,name)<=0);
 strcpy(previous,name);
 if (strstr(name,"/601")) bank601++;
 if (strstr(name,"/602")) bank602++;
 if (strstr(name,"/022")) bank22++;
 assert(!strstr(name,"/005"));
 assert(!strstr(name,"/523"));
 if (strstr(name,"/506")) assert(strstr(name,"/Character/"));
 if (strstr(name,"/514")||strstr(name,"/516")||strstr(name,"/526")||strstr(name,"/528"))
  assert(!strstr(name,"/Enviro/"));
 g_eax=fail_load?UINT32_MAX:calls;calls++;
 g_esp+=4;g_ebx=g_esi=g_edi=g_ebp=0xBAD;
}
static void environment(const char *key,const char *value) {
#ifdef _WIN32
 assert(!_putenv_s(key,value));
#else
 assert(!setenv(key,value,1));
#endif
}
int main(int argc,char **argv) {
 assert(argc==5);const char *mode=argv[4];
 environment("RECOMP_FIGHTER_VOICES",argv[1]);
 environment("RECOMP_FIGHTER_VOICE_BINDINGS",argv[2]);
 environment("RECOMP_FIGHTER_VOICES_SHA256",argv[3]);
 if (!strcmp(mode,"inactive")) enabled=0;
 int started=defjam_fighter_voice_start();
 if (!strcmp(mode,"reject")||!strcmp(mode,"inactive")) {assert(!started);return 0;}
 assert(started&&!strcmp(defjam_fighter_voice_path(),argv[1]));
 // A restored Hero uses his materialized participant, never another
 // participant sharing a core or a selection number used as a template.
 assert(!defjam_fighter_voice_matches(0,141));
 defjam_fighter_voice_participant(1,100,141);
 assert(defjam_fighter_voice_matches(1,141));
 assert(!defjam_fighter_voice_matches(0,141));
 assert(!defjam_fighter_voice_matches(1,100));
 assert(!defjam_fighter_voice_matches(4,141));
 defjam_fighter_voice_participant(1,0,0);
 assert(!defjam_fighter_voice_matches(1,141));
 uint32_t alpha=!strcmp(mode,"partial")?1u:!strcmp(mode,"absent")?0u:3u;
 uint32_t beta=(!strcmp(mode,"partial")||!strcmp(mode,"absent"))?0u:3u;
 entry();assert(!defjam_fighter_voice_load(1)&&g_esp==0xB00000);
 for(uint32_t slot=0;slot<4;slot++) {
  MEM32(0x2020+slot*0x18)=(uint32_t[]){257,258,3,260}[slot];
  if (!strcmp(mode,"logical")) {
   MEM32(0x2020+slot*0x18)=1;
   defjam_fighter_voice_participant(slot,(uint32_t[]){100,101,0,102}[slot],1);
  }
  MEM32(0x3403A4+slot*0x64)=5;
  MEM32(0x3403B4+slot*0x64)=slot==2?22:5;
 }
 for(uint32_t i=0;i<256;i++) MEM32(0x332330+i*0x88)=UINT32_MAX;
 memset(XBOX_PTR(0x33EA78),0xA5,200);
 MEM32(0x2DD8B8)=0x4000;MEM32(0x2DD8BC)=0x4020;
 strcpy((char*)XBOX_PTR(0x4000),"Zeta");strcpy((char*)XBOX_PTR(0x4020),"Alpha");
 MEM32(0x2DD6E0)=0x4040;strcpy((char*)XBOX_PTR(0x4040),"One");
 if (!strcmp(mode,"capacity")) for(uint32_t i=0;i<256;i++) MEM32(0x332330+i*0x88)=0;
 if (!strcmp(mode,"load-failure")) fail_load=1;
 entry();defjam_fighter_voice_select(0x2000);assert(g_esp==0xB00000);
 if (!strcmp(mode,"retail-missing")) {
  uint32_t voices[] = {506, 514, 516, 523, 526, 528};
  uint32_t counts[] = {1, 2, 2, 0, 2, 2};
  for (unsigned i=0;i<sizeof(voices)/sizeof(voices[0]);i++) {
   uint32_t start=calls;
   MEM32(0x34047C)=voices[i];previous[0]=0;entry();
   assert(defjam_fighter_voice_load(1));
   assert(calls-start==2+alpha+beta+counts[i]);
   assert(MEM32(0x34047C)==voices[i]);
  }
  return 0;
 }
 assert(defjam_fighter_voice_load(1));
 assert(g_esp==0xB00004&&g_ebx==104&&g_esi==105&&g_edi==106&&g_ebp==107&&g_fp_top==3);
 assert(calls==5+alpha+beta&&bank601==alpha&&bank602==beta&&bank22==3);
 assert(MEM32(0x3403B4)==601&&MEM32(0x340418)==601&&MEM32(0x34047C)==22&&MEM32(0x3404E0)==602);
 for(uint32_t slot=0;slot<4;slot++) assert(MEM8(0x3403B9+slot*0x64)==1&&MEM32(0x3403A4+slot*0x64)==5);
 for(uint32_t i=0;i<200;i++) assert(MEM8(0x33EA78+i)==0xA5);
 // The real wrapper must restore owned IDs even when native skips bank reload.
 // Exercise native, motion-template and CAF-template adapter return paths.
 for(audio_adapter=0;audio_adapter<3;audio_adapter++) {
  entry();MEM32(g_esp+4)=0x2000;uint32_t registered=calls;
  sub_0003E170();
  assert(g_esp==0xB00004&&g_eax==1&&calls==registered);
  assert(MEM32(0x3403B4)==601&&MEM32(0x340418)==601&&MEM32(0x34047C)==22&&MEM32(0x3404E0)==602);
 }
 // Reload must rebuild its local set; no stale 'already loaded' state.
 previous[0]=0;MEM8(0x33EBC0)=1;entry();assert(defjam_fighter_voice_load(0));
 assert(calls==9+2*(alpha+beta)&&bank601==2*alpha&&bank602==2*beta&&bank22==6);
 // Empty participant clears only native loaded status; absent voice preserves it.
 MEM32(0x340408)=UINT32_MAX;MEM32(0x34047C)=UINT32_MAX;MEM8(0x340481)=42;
 previous[0]=0;entry();assert(defjam_fighter_voice_load(0));
 assert(calls==10+3*(alpha+beta)&&MEM8(0x34041D)==0&&MEM8(0x340481)==42);
 if (!strcmp(mode,"logical")) {
  // New match with the same cores but different roster entries.
  for (unsigned i=0;i<4;++i) defjam_fighter_voice_participant(i,0,0);
  defjam_fighter_voice_participant(2,102,1);
  MEM32(0x34047C)=28;
  defjam_fighter_voice_select(0x2000);
  defjam_fighter_voice_restore();
  assert(MEM32(0x34047C)==602);
  defjam_fighter_voice_participant(2,0,0);
  MEM32(0x34047C)=28;
  defjam_fighter_voice_select(0x2000);
  defjam_fighter_voice_restore();
  assert(MEM32(0x34047C)==28);
 }
 // Native early-out retains the current selection; a new retail setup clears it.
 MEM8(0x340540)=1;defjam_fighter_voice_select(0);MEM8(0x340540)=0;
 for(uint32_t slot=0;slot<4;slot++) MEM32(0x2020+slot*0x18)=3;
 defjam_fighter_voice_select(0x2000);entry();assert(!defjam_fighter_voice_load(1)&&g_esp==0xB00000);
 puts("voice namespaces, shared IDs, mixed retail, reload and ABI passed");return 0;
}
'''


@pytest.fixture(scope='module')
def tool(tmp_path_factory):
    cc = shutil.which('cl') if os.name == 'nt' else (shutil.which('cc') or shutil.which('clang'))
    if not cc:
        pytest.skip('native C compiler unavailable')
    folder = tmp_path_factory.mktemp('fighter-voice-native')
    (folder / 'recomp/gen').mkdir(parents=True)
    (folder / 'recomp/gen/recomp_types.h').write_text(TYPES, encoding='utf-8')
    driver = folder / 'driver.c'
    wrapper = definition((ROOT / 'src/recomp_manual.c').read_text(encoding='utf-8'), 'sub_0003E170')
    driver.write_text(DRIVER.replace('@AUDIO_WRAPPER@', wrapper), encoding='utf-8')
    exe = folder / ('voice.exe' if os.name == 'nt' else 'voice')
    sources = [str(driver), str(ROOT / 'src/patches/fighter_voice.c'), str(ROOT / 'src/patches/fighter_fatal.c'), str(ROOT / 'src/patches/fighter_config.c'), str(ROOT / 'tests/unit/native_stubs/host_fatal.c')]
    if os.name == 'nt':
        command = [cc, '/nologo', '/W4', '/WX', '/D_CRT_SECURE_NO_WARNINGS',
                   '/I' + str(folder), '/I' + str(ROOT / 'src'), *sources, '/Fe:' + str(exe)]
    else:
        command = [cc, '-std=c11', '-D_POSIX_C_SOURCE=200809L', '-Wall', '-Wextra', '-Werror',
                   '-I', str(folder), '-I', str(ROOT / 'src'), *sources, '-o', str(exe)]
    result = subprocess.run(command, cwd=folder, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    return exe


@pytest.fixture
def files(tmp_path):
    _, compiler = source()
    data, report = compiler.compose({'alpha/voice': voice(1), 'beta/voice': voice(2)})
    path, bindings = tmp_path / 'speech.viv', tmp_path / 'voices.bin'
    path.write_bytes(data)
    bindings.write_bytes(encode_voice_bindings(data, report,
                         {256: 'alpha/voice', 257: 'alpha/voice', 259: 'beta/voice'}))
    return path, bindings, report['sha256']


@pytest.mark.parametrize('mode', ['good', 'inactive', 'retail-missing'])
def test_voice_loader_abi_and_namespace(tool, files, mode):
    result = subprocess.run([tool, *files, mode], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize('mode,message', [('capacity', 'insufficient free slots'),
                                         ('load-failure', 'registration failed')])
def test_native_loader_failures_stop_before_invalid_playback(tool, files, mode, message):
    result = subprocess.run([tool, *files, mode], capture_output=True, text=True)
    assert result.returncode == 1 and message in result.stderr


@pytest.mark.parametrize('offset,value', [(0, 0), (4, 2), (8, 0), (8, 16384), (12, 0),
                                        (48, 140), (48, 16384), (56, 256), (52, 599), (52, 65535)])
def test_invalid_voice_receipt_is_rejected(tool, files, offset, value):
    path, bindings, digest = files
    data = bytearray(bindings.read_bytes())
    struct.pack_into('<I', data, offset, value)
    bindings.write_bytes(data)
    result = subprocess.run([tool, path, bindings, digest, 'reject'], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr


def absent_files(tmp_path, *, partial=True):
    compiler, item = explicit_source()
    # Reserve voice600 exactly as the legacy namespace fixture does.
    original = compiler.archive.compose(additions={'speech/streams/intro/600.asf': b'reserved'})
    compiler = VoiceCompiler(original, hashlib.sha256(original).hexdigest())
    for category in CATEGORIES:
        item['banks'][category] = ({**item['banks'][category], 'state': 'present'}
                                  if partial and category == 'Character' else {'state': 'absent'})
    other = {**item, 'banks': {category: {'state': 'absent'} for category in CATEGORIES}}
    data, report = compiler.compose({'alpha/voice': item, 'beta/voice': other})
    path, bindings = tmp_path / 'speech.viv', tmp_path / 'voices.bin'
    path.write_bytes(data)
    bindings.write_bytes(encode_voice_bindings(data, report,
                         {256: 'alpha/voice', 257: 'alpha/voice', 259: 'beta/voice'}))
    return path, bindings, report['sha256']


@pytest.mark.parametrize('partial', [True, False])
def test_absent_categories_deduplicate_shared_ids_and_reload_without_donor_banks(tool, tmp_path, partial):
    result = subprocess.run([tool, *absent_files(tmp_path, partial=partial), 'partial' if partial else 'absent'],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize('offset,value', [(4, 1), (56, 8), (56, 0xFFFFFFFF), (68, 0), (12, 0)])
def test_fva2_rejects_unknown_masks_and_conflicting_shared_voice_declarations(tool, tmp_path, offset, value):
    path, bindings, digest = absent_files(tmp_path)
    data = bytearray(bindings.read_bytes())
    struct.pack_into('<I', data, offset, value)
    bindings.write_bytes(data)
    result = subprocess.run([tool, path, bindings, digest, 'reject'], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr


def test_selection_bound_voices_with_shared_retail_core(tool, tmp_path):
    from fighter_behavior_identity import caf_key
    _, compiler = source()
    data, report = compiler.compose({'alpha/voice': voice(1), 'beta/voice': voice(2)})
    path, table = tmp_path / 'speech.viv', tmp_path / 'voices.bin'
    path.write_bytes(data)
    table.write_bytes(encode_voice_bindings(data, report, {
        caf_key(100): 'alpha/voice', caf_key(101): 'alpha/voice', caf_key(102): 'beta/voice'
    }, logical=True))
    result = subprocess.run([tool, path, table, report['sha256'], 'logical'], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
