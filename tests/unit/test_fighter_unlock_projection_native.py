"""Selection clearing must retire live custom unlock marks, retaining history."""
import os
from pathlib import Path
import shutil
import subprocess

import pytest

from test_fighter_match_teardown_native import definition
from test_fighter_ui_native import TYPES
from test_fighter_native import catalog, pack
from fighter_window import encode_window

ROOT = Path(__file__).resolve().parents[2]
DRIVER = r'''
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "recomp/gen/recomp_types.h"
#include "fighter_window.h"
#include "fighter_keys.h"
#include "fighter_bindings.h"
#include "fighter_unlocks.h"
unsigned char memory[0x10000];
uint32_t g_eax,g_ecx,g_edx,g_esp,g_ebx,g_esi,g_edi,g_ebp;
int g_fp_top;
static FighterWindow s_window;
static FighterBindings s_bindings;
static FighterWindowRow rows[5];
static uint32_t s_settings=0x1000,s_custom_count=5;
static uint32_t s_custom_keys[5],s_custom_metadata[5];
static char s_state_dir[1];
void defjam_fighter_caf_menu_clear(uint32_t slot){assert(slot<4 || slot==UINT32_MAX);}
int defjam_fighter_caf_outfit(uint32_t slot,uint32_t selection,uint32_t index){(void)slot;(void)selection;(void)index;abort();}
#ifdef _MSC_VER
__declspec(noreturn)
#else
_Noreturn
#endif
static void fighter_stop(const char *message){fprintf(stderr,"%s\n",message);exit(23);}
int fighter_bindings_find(const FighterBindings *bindings,FighterBindingKey domain,uint32_t key,FighterBinding *out){
 assert(bindings==&s_bindings);
 memset(out,0,sizeof *out);out->stable_handle=key;
 if(domain==FIGHTER_BINDING_SELECTION){
  if(key<75){out->stable_handle=0x1000+key;return 1;}
  for(unsigned i=0;i<5;i++)if(rows[i].selection_key==key){out->flags=1;out->stable_handle=rows[i].stable_handle;return 1;}
  return 0;
 }
 assert(domain==FIGHTER_BINDING_STABLE);
 if(key>=0x1000&&key<0x1000+75)return 1;
 for(unsigned i=0;i<5;i++)if(rows[i].stable_handle==key){out->flags=1;return 1;}
 for(unsigned i=0;i<4;i++)if(s_window.banks[i].private_handle==key){out->flags=1;return 1;}
 return 0;
}
static void validate_immutable_banks(void){}
static int fighter_database_ready(void){return 1;}
static int remember_custom(uint32_t mark){(void)mark;return 0;}
static void custom_progress_changed(void){assert(!"existing historical progress must not change");}
static void defjam_fighter_selection_gate(uint32_t selection){(void)selection;assert(!"missing window");}
#define STARTS_WITH(text, literal) (!strncmp((text), (literal), sizeof(literal) - 1))
@FUNCTIONS@
static void submit(int participant,uint32_t selection){
 char text[4][32];int values[4]={participant,participant<0?-1:0,(int)selection,0};
 for(unsigned i=0;i<4;i++){
  snprintf(text[i],sizeof text[i],"%d",values[i]);
  strcpy((char*)memory+0x9000+i*32,text[i]);MEM32(0x8000+i*4)=0x9000+i*32;
 }
 (void)defjam_fighter_controller_submission(0x8000);
}
int main(int argc,char **argv){
 assert(argc==3);FILE *file=fopen(argv[1],"rb");assert(file);
 unsigned char bytes[1024];size_t size=fread(bytes,1,sizeof bytes,file);fclose(file);
 assert(fighter_window_decode(&s_window,bytes,size));s_bindings.bytes=bytes;
 for(unsigned i=0;i<5;i++){
  assert(fighter_window_at(&s_window,i,&rows[i]));
  s_custom_keys[i]=rows[i].stable_handle;s_custom_metadata[i]=FIGHTER_UNLOCK_METADATA;
  if(i<4){FighterWindowRow row;assert(fighter_window_bind(&s_window,i,rows[i].selection_key,&row));}
 }
 MEM32(s_settings+0x20)=MEM32(s_settings+0x1264)=79;
 for(unsigned i=0;i<75;i++)MEM32(s_settings+0x12E0+4*i)=0x1000+i;
 for(unsigned i=0;i<4;i++)MEM32(s_settings+0x12E0+4*(75+i))=rows[i].stable_handle|FIGHTER_UNLOCK_METADATA;
 MEM32(s_settings+0x12E0+79*4)=0xDEAD;
 if(!strcmp(argv[2],"duplicate") || !strcmp(argv[2],"overflow")){
  MEM32(s_settings+0x20)=MEM32(s_settings+0x1264)=80;
  MEM32(s_settings+0x1C)=80;
  uint32_t before[80];for(unsigned i=0;i<80;i++)before[i]=MEM32(s_settings+0x12E0+i*4);
  g_esp=0x7000;MEM32(g_esp+4)=0x7100;
  MEM32(0x7100)=!strcmp(argv[2],"duplicate")?rows[4].stable_handle:0x9999;
  MEM32(0x7104)=0x87654321;
  defjam_fighter_unlock_inserting(s_settings+0x1C);
  assert(MEM32(s_settings+0x20)==79 && MEM32(s_settings+0x1264)==79);
  assert(MEM32(0x7100)==(rows[1].stable_handle|FIGHTER_UNLOCK_METADATA));
  assert(MEM32(0x7104)==0x87654321);
  for(unsigned i=0;i<76;i++)assert(MEM32(s_settings+0x12E0+i*4)==before[i]);
  for(unsigned i=76;i<79;i++)assert(MEM32(s_settings+0x12E0+i*4)==before[i+1]);
  assert(MEM32(s_settings+0x12E0+79*4)==0);return 0;
 }
 unsigned expected=78;
 if(!strcmp(argv[2],"bad-count"))MEM32(s_settings+0x20)=81;
 if(!strcmp(argv[2],"prefix")){
  /* Near misses and unrelated long commands in the namespace pass through untouched. */
  const char *through[]={"Fighters.Outfi(0,100,1)","Fighters.KeepRead(2)","Fighters.Other(1)","Fighters.",
   "Fighters.Unrelated(0123456789012345678901234567890123456789012345678901234567890123456789)"};
  for(unsigned i=0;i<sizeof through/sizeof *through;i++){strcpy((char*)memory+0xA000,through[i]);assert(defjam_fighter_ui_command(0xA000)==0);}
  strcpy((char*)memory+0xA000,"Fighters.KeepReady(2)");assert(defjam_fighter_ui_command(0xA000)==1);
  /* Only our own two commands are fatal when over budget. */
  strcpy((char*)memory+0xA000,"Fighters.KeepReady(2)0123456789012345678901234567890123456789012345678901234567890123");
  (void)defjam_fighter_ui_command(0xA000);return 1;
 }
 if(!strcmp(argv[2],"all")){submit(-1,0);expected=75;}
 else if(!strcmp(argv[2],"ready")){
  strcpy((char*)memory+0xA000,"Fighters.KeepReady(2)");
  assert(defjam_fighter_ui_command(0xA000)==1);expected=76;
 }else{
  submit(0,1);
  if(!strcmp(argv[2],"bind")){submit(0,rows[4].selection_key);expected=79;}
  if(!strcmp(argv[2],"outfit")){
   submit(0,rows[4].selection_key);expected=78;
   assert(outfit_progress_handle(rows[4].stable_handle)==0x1003);
   MEM32(s_settings+0x1C)=FIGHTER_UNLOCK_CAPACITY;
   g_esp=0x7000;MEM32(g_esp+4)=0x7100;
   MEM32(0x70FC)=0x12345678;MEM32(0x7104)=0x87654321;
   MEM32(0x7100)=rows[4].stable_handle|FIGHTER_UNLOCK_METADATA;
   defjam_fighter_unlock_inserting(s_settings+0x1C);
   assert(MEM32(0x7100)==(0x1003|FIGHTER_UNLOCK_METADATA));
   assert(MEM32(0x70FC)==0x12345678&&MEM32(0x7104)==0x87654321);
   /* The original native insertion now replaces this one retired owner. */
   assert(MEM32(s_settings+0x20)==77);
   for(unsigned i=77;i>3;i--)MEM32(s_settings+0x12E0+4*i)=MEM32(s_settings+0x12E0+4*(i-1));
   MEM32(s_settings+0x12E0+4*3)=MEM32(0x7100);
   MEM32(s_settings+0x20)=MEM32(s_settings+0x1264)=78;
  }
  if(!strcmp(argv[2],"custom-outfit")){
   submit(0,rows[4].selection_key);expected=78;
   assert(outfit_progress_handle(rows[4].stable_handle)==rows[1].stable_handle);
   /* The sibling already owns this unlock, including its historical metadata. */
   unsigned found=0;
   for(unsigned i=0;i<expected;i++)if(MEM32(s_settings+0x12E0+4*i)==(rows[1].stable_handle|FIGHTER_UNLOCK_METADATA))found++;
   assert(found==1);
   /* Retiring the parent's participant must retain the selected child's owner. */
   submit(1,1);
   found=0;for(unsigned i=0;i<expected;i++)if(MEM32(s_settings+0x12E0+4*i)==(rows[1].stable_handle|FIGHTER_UNLOCK_METADATA))found++;
   assert(found==1);
  }
 }
 assert(MEM32(s_settings+0x20)==expected&&MEM32(s_settings+0x1264)==expected);
 for(unsigned retail=0;retail<75;retail++){
  unsigned found=0;
  for(unsigned i=0;i<expected;i++)if((MEM32(s_settings+0x12E0+i*4)&~FIGHTER_UNLOCK_METADATA)==0x1000+retail)found++;
  assert(found==1);
 }
 for(unsigned i=expected;i<80;i++)assert(MEM32(s_settings+0x12E0+i*4)==0);
 for(unsigned i=0;i<expected;i++){
  uint32_t mark=MEM32(s_settings+0x12E0+i*4),identity=mark&~FIGHTER_UNLOCK_METADATA;
  assert(identity!=rows[0].stable_handle);
  if(identity<0x1000)assert(mark&FIGHTER_UNLOCK_METADATA);
 }
 for(unsigned i=0;i<5;i++)assert(s_custom_keys[i]==rows[i].stable_handle&&s_custom_metadata[i]==FIGHTER_UNLOCK_METADATA);
 assert(s_custom_count==5);return 0;
}
'''


@pytest.fixture(scope='module')
def projection(tmp_path_factory):
    cc = shutil.which('cl') if os.name == 'nt' else shutil.which('cc')
    if not cc:
        pytest.skip('Native compiler unavailable')
    folder = tmp_path_factory.mktemp('fighter-unlock-projection')
    (folder / 'recomp/gen').mkdir(parents=True)
    (folder / 'recomp/gen/recomp_types.h').write_text(TYPES, encoding='utf-8')
    runtime = (ROOT / 'src/patches/fighter_runtime.c').read_text(encoding='utf-8')
    names = ['outfit_progress_handle', 'defjam_fighter_unlock_inserting', 'submission_integer',
             'defjam_fighter_controller_submission', 'defjam_fighter_ui_command']
    helper = 'prune_participant_unlocks'
    if 'static void ' + helper + '(' in runtime:
        names.insert(1, helper)
    functions = '\n'.join(definition(runtime, name) for name in names)
    source = folder / 'probe.c'
    source.write_text(DRIVER.replace('@FUNCTIONS@', functions), encoding='utf-8')
    exe = folder / ('probe.exe' if os.name == 'nt' else 'probe')
    inputs = [str(source), str(ROOT / 'src/hooks/fighter_window.c')]
    command = ([cc, '/nologo', '/W4', '/WX', '/D_CRT_SECURE_NO_WARNINGS', '/I' + str(folder),
                '/I' + str(ROOT / 'src/hooks'), *inputs, '/Fe:' + str(exe)] if os.name == 'nt'
               else [cc, '-std=c11', '-Wall', '-Wextra', '-Werror', '-I', str(folder),
                     '-I', str(ROOT / 'src/hooks'), *inputs, '-o', str(exe)])
    result = subprocess.run(command, cwd=folder, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    _, report = catalog(menu=True)[0].compile([pack(count=5)], binding_window=True)
    window = folder / 'window.bin'
    window.write_bytes(encode_window(report['window']))
    report['window']['fighters'][4]['reserved']=4  # native retail selection3+1
    outfit=folder/'outfit.bin';outfit.write_bytes(encode_window(report['window']))
    report['window']['fighters'][4]['reserved']=report['window']['fighters'][1]['selection_key']+1
    custom=folder/'custom.bin';custom.write_bytes(encode_window(report['window']))
    return exe, window, outfit, custom


@pytest.mark.parametrize('mode', ['retail', 'all', 'ready', 'bind', 'bad-count', 'outfit', 'custom-outfit', 'duplicate', 'overflow', 'prefix'])
def test_actual_selection_clear_prunes_only_unbound_live_marks(projection, mode):
    exe, window, outfit, custom = projection
    if mode=='outfit':window=outfit
    if mode in ('custom-outfit','duplicate','overflow'):window=custom
    result = subprocess.run([str(exe), str(window), mode], capture_output=True, text=True, timeout=10)
    assert result.returncode == (23 if mode in ('bad-count', 'prefix', 'overflow') else 0), result.stdout + result.stderr
    if mode == 'prefix':
        assert 'exceeds its budget' in result.stderr


SAVE_DRIVER = r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "recomp/gen/recomp_types.h"
#include "fighter_bindings.h"
#include "fighter_unlocks.h"

unsigned char memory[0x10000];
static uint32_t s_settings = 0x1000, s_custom_count;
static FighterBindings s_bindings;
static char s_state_dir[2] = "x";
static int s_custom_dirty;
static unsigned sidecar_writes, validations, restores;
@STATE@

static int unlock_payload_ok(uint32_t self, uint32_t payload, uint32_t *count) {
    assert(payload == self + 0x4C);
    *count = MEM32(self + 0x20);
    return 1;
}
static void defjam_fighter_settings_validate(uint32_t self, uint32_t payload) {
    assert(payload == self + 0x4C);
    ++validations;
}
static void remember_custom(uint32_t mark) {
    if (mark == (2 | FIGHTER_UNLOCK_METADATA)) {
        s_custom_count = 1;
        s_custom_dirty = 1;
    }
}
int fighter_bindings_find(const FighterBindings *bindings, FighterBindingKey domain, uint32_t key, FighterBinding *out) {
    assert(bindings == &s_bindings && domain == FIGHTER_BINDING_STABLE && (key == 1 || key == 2));
    out->flags = key == 2;
    return 1;
}
static void write_sidecar(void) { ++sidecar_writes; s_custom_dirty = 0; }
static void test_save_stop(int before) { if (before == 2) ++restores; }
@FUNCTIONS@

static void check_projected(void) {
    assert(MEM32(s_settings + 0x1264) == 1);
    assert(MEM32(s_settings + 0x12E0) == 1);
    assert(MEM32(s_settings + 0x12E4) == UINT32_MAX);
}

int main(int argc, char **argv) {
    assert(argc == 2);
    unsigned char live[FIGHTER_SETTINGS_SIZE];
    unsigned char *payload = memory + s_settings + 0x4C;
    int missing = strcmp(argv[1], "missing") == 0;
    int skipped = strcmp(argv[1], "skipped") == 0;
    int no_sidecar = strcmp(argv[1], "no-sidecar") == 0;
    int ordinary = strcmp(argv[1], "ordinary") == 0;
    int projected = !missing && !skipped && !no_sidecar;
    s_bindings.bytes = missing ? NULL : memory;
    if (no_sidecar) s_state_dir[0] = 0;
    memset(payload, 0x7B, sizeof live);
    MEM32(s_settings + 0x20) = 2;
    MEM32(s_settings + 0x1264) = skipped ? 3 : 2;
    MEM32(s_settings + 0x12E0) = 1;
    MEM32(s_settings + 0x12E4) = 2 | FIGHTER_UNLOCK_METADATA;
    memcpy(live, payload, sizeof live);

    defjam_fighter_settings_saving();
    if (projected) check_projected();
    else assert(memcmp(payload, live, sizeof live) == 0);
    if (!ordinary) {
        /* Make an initially skipped save eligible before entering the inner wrapper. */
        s_bindings.bytes = memory;
        s_state_dir[0] = 'x';
        if (skipped) {
            MEM32(s_settings + 0x1264) = 2;
            memcpy(live, payload, sizeof live);
        }
        defjam_fighter_settings_saving();
        if (projected) check_projected();
        else assert(memcmp(payload, live, sizeof live) == 0);
        defjam_fighter_settings_saved();
        if (projected) check_projected();
        else assert(memcmp(payload, live, sizeof live) == 0);
        assert(restores == 0);
    }
    defjam_fighter_settings_saved();
    assert(memcmp(payload, live, sizeof live) == 0);
    assert(sidecar_writes == (unsigned)projected && restores == (unsigned)projected);
    assert(validations == (unsigned)(projected || no_sidecar));

    MEM32(s_settings + 0x20) = MEM32(s_settings + 0x1264) = 2;
    memcpy(live, payload, sizeof live);
    defjam_fighter_settings_saved(); /* An unmatched return is harmless. */
    defjam_fighter_settings_saving();
    check_projected();
    defjam_fighter_settings_saved();
    assert(memcmp(payload, live, sizeof live) == 0);
    assert(sidecar_writes == (unsigned)projected + 1 && restores == (unsigned)projected + 1);
    return 0;
}
'''


@pytest.fixture(scope="module")
def options_save(tmp_path_factory):
    cc = shutil.which("cl" if os.name == "nt" else "cc")
    if not cc:
        pytest.skip("Native compiler unavailable")
    folder = tmp_path_factory.mktemp("options-save")
    (folder / "recomp/gen").mkdir(parents=True)
    (folder / "recomp/gen/recomp_types.h").write_text(TYPES, encoding="utf-8")
    runtime = (ROOT / "src/patches/fighter_runtime.c").read_text(encoding="utf-8")
    state = "\n".join(line for line in runtime.splitlines() if line.startswith("static ") and
                      any(name in line for name in ("s_live_settings", "s_projecting_settings",
                                                    "s_projected_settings", "s_settings_save_depth")))
    functions = "\n".join(definition(runtime, name) for name in
                          ("defjam_fighter_settings_saving", "defjam_fighter_settings_saved"))
    source = folder / "probe.c"
    source.write_text(SAVE_DRIVER.replace("@STATE@", state).replace("@FUNCTIONS@", functions), encoding="utf-8")
    exe = folder / ("probe.exe" if os.name == "nt" else "probe")
    hooks = ROOT / "src/hooks"
    command = ([cc, "/nologo", "/W4", "/WX", "/I" + str(folder), "/I" + str(hooks),
                str(source), "/Fe:" + str(exe)] if os.name == "nt" else
               [cc, "-std=c11", "-Wall", "-Wextra", "-Werror", "-I", str(folder), "-I", str(hooks),
                str(source), "-o", str(exe)])
    result = subprocess.run(command, cwd=folder, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    return exe


@pytest.mark.parametrize("mode", ["nested", "ordinary", "skipped", "missing", "no-sidecar"])
def test_options_save_projection_is_balanced(options_save, mode):
    result = subprocess.run([str(options_save), mode], capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stdout + result.stderr
