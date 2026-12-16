"""Actual sculpt reader/adapter with invented guest buffers and evaluator ABI."""
import hashlib
import os
from pathlib import Path
import shutil
import struct
import subprocess
import pytest
from test_fighter_motion_native import TYPES
from test_fighter_caf_face import fixture
from fighter_caf_face import encode_rows
import fighter_caf_layout as layout

ROOT=Path(__file__).resolve().parents[2]
DRIVER=r'''
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "hooks/guest_call.h"
#include "patches/fighter_caf_layout.h"
unsigned char memory[0xC00000];
uint32_t g_eax,g_ecx,g_edx,g_esp,g_ebx,g_esi,g_edi,g_ebp;
int g_fp_top;
#include "@SOURCE@"
static uint8_t recipe[CAF_ROW_STRIDE];
static unsigned calls;
static int wrong_result;
static const uint8_t *lookup(uint32_t selection,uint32_t outfit) {return selection==100&&outfit==0?recipe:NULL;}
static unsigned selector_binds;
void sub_00119950(void) {
 assert(MEM32(g_esp+4)==4 && MEM32(g_esp+8)==0x52000);
 ++selector_binds;
 g_esp+=8;
}
static void test_suppressed_skin(void) {
 uint32_t cmd=0x53000,param=0x53100;
 ref_asset=(const uint8_t *)"fixture";
 HeadLease *l=&leases[0];l->replacement[2]=1;l->blank=0x51014;l->blankSelector=0x52000;l->arena=0x700000;
 MEM32(cmd+8)=4;MEM32(cmd+12)=2;MEM32(param)=54;MEM32(l->blank-20)=0x54000;
 MEM32(0x3a6e20)=0x54004;assert(!private_head_bind(cmd,param));
 MEM32(0x3a6e20)=0x54000;assert(private_head_bind(cmd,param) && selector_binds==1);
 memset(l,0,sizeof *l);ref_asset=NULL;
}
void sub_0021BB10(void) {assert(!"unexpected stream unbind");}
void sub_000296B0(void) {assert(MEM32(g_esp+4)==0x4000);g_eax=0x600000;g_esp+=4;}
void sub_00026140(void) {
 uint32_t wrapper=MEM32(g_esp+4),root=MEM32(wrapper),at=root+36,model=MEM32(g_ecx+0x12c);
 uint32_t rows=MEM32(model+0xb8)+12;
 assert(MEM32(root)==1&&MEM32(root+16)==1&&MEM32(root+24)==1&&MEM32(root+28)==0&&MEM32(root+32)==9);
 assert(!strcmp((char *)XBOX_PTR(MEM32(root+20)),"Coordinates"));
 MEM32(model+0xd4)=root;
 for(unsigned m=0;m<9;++m) {
  uint32_t count=MEM32(at+4),rm=MEM32(at+12);
  assert(rm==s_rms[m]&&count==s_counts[m]&&MEM32(at)==0xc0000000u+count*12&&MEM32(at+8)==0);at+=16;
  uint32_t target=MEM32(rows+rm*16+12);
  for(uint32_t v=0;v<count;++v)for(unsigned k=0;k<3;++k) {if(!wrong_result)MEMF(target+v*12+k*4)+=MEMF(at)*.9999f;at+=4;}
 }
 ++calls;g_esp+=12;
}
static void make_head(uint32_t visual,uint32_t base,const uint8_t *source) {
 uint32_t part=visual+0x140+2u*0x420,model=base,group=base+0x100;
 MEM32(part+0x12c)=model;MEM32(model+0xb8)=group;MEM32(model+0xd4)=0xABCD;
 MEM32(group+4)=base+0x300;memcpy(XBOX_PTR(base+0x300),"Coordinates",12);MEM32(group+8)=10;
 unsigned vertex=0,mesh=0;
 for(unsigned rm=0;rm<10;++rm) {
  uint32_t row=group+12+rm*16,count=rm==8?10:s_counts[mesh++],data=base+0x1000+rm*0x3000;
  MEM32(row)=rm;MEM16(row+4)=(uint16_t)count;MEM16(row+6)=24;MEM32(row+8)=count*12;MEM32(row+12)=data;
  for(uint32_t v=0;v<count;++v) {
   if(rm==8) {MEMF(data+v*12+4)=19.5f;continue;}
   memcpy(XBOX_PTR(data+v*12),source+CAF_FACE_VERTEX_AT(vertex),12);++vertex;
  }
 }
}
/* Build a small synthetic refinement with the same four-slot lifecycle as a
 * real one. Its final donor fails only after the earlier slots were copied. */
static void refinement_lifecycle(int reject_normals) {
 enum { batches=76, record_bytes=28+16+3*28+8 };
 static uint32_t packed[(12+batches*record_bytes)/4];
 packed[0]=0x4b30314d;packed[1]=batches;packed[2]=batches*record_bytes;
 const unsigned counts[]={54,40,118,156}, strides[]={12,8,4,4,2};
 uint32_t visual=0x10000, fields[4], models[4], last_param=0;
 for(unsigned k=0;k<4;k++){
  uint32_t model=0x100000+k*0x10000, table=model+0x100, rm=model+0x200;
  uint32_t program=model+0x600, pair=rm+0x3c, stream_data=model+0x1000;
  fields[k]=visual+0x140+head_slots[k]*0x420+0x12c;models[k]=model;
  MEM32(fields[k])=model;MEM32(model+0xcc)=table;MEM32(model+0x9c)=1;
  MEM32(table)=0;MEM32(table+4)=1;MEM32(table+8)=rm+0x38;
  MEM32(rm)=program;MEM32(rm+8)=program+108;MEM32(rm+0x38)=rm;
  const unsigned binding_ops[]={31,14,2};
  for(unsigned j=0;j<3;j++){
   MEM32(program+8*j)=(binding_ops[j]<<16)|2;
   MEM32(pair)=1;MEM32(pair+4)=model+0x880;pair+=8;
  }
  for(unsigned stream=0;stream<5;stream++){
   uint32_t at=program+24+16*stream,src=stream_data+0x1000*stream;
   MEM32(at)=(9<<16)|4;MEM32(at+4)=0;MEM32(at+8)=stream;MEM32(at+12)=strides[stream];
   MEM32(pair)=counts[k];MEM32(pair+4)=src;MEM32(src-20)=model+0x900;
   last_param=pair;pair+=8;
  }
 }
 for(unsigned b=0;b<batches;b++){
  unsigned k=b<73?0:b-72;
  uint32_t *r=packed+3+b*(record_bytes/4);
  r[0]=head_slots[k];r[1]=0;r[2]=counts[k];r[3]=3;r[4]=1;r[5]=3;r[6]=record_bytes-28;
 }
 ref_asset=(const uint8_t *)packed;ref_selection=100;ref_mask=3;
 assert(head_records_valid(ref_asset,sizeof packed));
 assert(!head_records_valid(ref_asset,sizeof packed-4));
 packed[3+5]=0xffffffffu;assert(!head_records_valid(ref_asset,sizeof packed));packed[3+5]=3;
 /* The peer's live lease and its actual stream bytes are sentinels. */
 leases[1].arena=0x900000;leases[1].visual=0x30000;leases[1].replacement[2]=0x920000;
 MEM32(0x920000)=0x12345678;HeadLease peer=leases[1];
 leases[0].arena=0x700000;
 if(reject_normals){
  /* All four donors can bind. The live donor lacks the required normal VB header. */
  HeadLease probe={0};probe.arena=leases[0].arena;assert(head_build(&probe,visual));
  make_head(visual,0x300000,s_data);
  MEM32(models[0]+0xb8)=MEM32(0x300000+0xb8);MEM32(fields[0])=models[0];
  make_head(0x30000,0x400000,s_data);
  defjam_caf_faces_apply(0x30000,1,101,0,recipe);
  uint32_t peer_hash=hash_bytes(s_live[1][1],s_sizes[1][1]);
  static uint32_t normal[CAF_NORMAL_STRIDE/4];
  normal[0]=100;normal[2]=1;normal[3]=3;
  float y=19.f;memcpy(normal+7,&y,sizeof y);
  normal[9]=normal[10]=1023; /* Two valid packed unit normals. */
  ref_mask=1;assert(defjam_caf_normals_start((const uint8_t *)normal,1));
  s_normals[0].arena=0x980000;
  defjam_caf_faces_apply(visual,0,100,0,recipe);
  assert(calls==1 && s_normals[0].blocked && !leases[0].draws);
  for(unsigned k=0;k<4;k++)assert(MEM32(fields[k])==models[k]);
  assert(!memcmp(&peer,&leases[1],sizeof peer) && MEM32(0x920000)==0x12345678);
  assert(peer_hash==hash_bytes(s_live[1][1],s_sizes[1][1]));
  return;
 }
 MEM32(last_param)--;
 head_apply(visual,0,100,0);
 assert(!leases[0].draws && !leases[0].visual);
 for(unsigned k=0;k<4;k++)assert(MEM32(fields[k])==models[k] && !leases[0].replacement[head_slots[k]]);
 assert(!memcmp(&peer,&leases[1],sizeof peer) && MEM32(0x920000)==0x12345678);
 MEM32(last_param)++;
 head_apply(visual,0,100,0);assert(leases[0].draws==76);
 for(unsigned k=0;k<3;k++)head_release(visual,head_slots[k]);
 HeadLease live=leases[0];uint32_t bytes=hash_bytes(live.arena,live.used);
 head_apply(visual,0,100,1);
 assert(!memcmp(&live,&leases[0],sizeof live) && hash_bytes(live.arena,live.used)==bytes);
 assert(MEM32(fields[3])==live.replacement[15]);
 head_release(visual,15);assert(MEM32(fields[3])==models[3]);
 head_apply(visual,0,100,1);
 for(unsigned k=0;k<4;k++)assert(MEM32(fields[k])!=models[k] && MEM32(fields[k])==leases[0].replacement[head_slots[k]]);
 assert(!memcmp(&peer,&leases[1],sizeof peer) && MEM32(0x920000)==0x12345678);
}
int main(int argc,char **argv) {
 assert(argc==4);const char *mode=argv[3];uint32_t count=(uint32_t)strtoul(argv[2],NULL,10);
 FILE *file=fopen(argv[1],"rb");assert(file);static uint8_t rows[CAF_FACE_STRIDE*4u+16];
 size_t size=fread(rows,1,sizeof rows,file);fclose(file);assert(size==(size_t)count*CAF_FACE_STRIDE);
 for(unsigned i=0;i<6;++i) {static const unsigned slots[]={0,5,6,9,10,11};uint32_t v=i?1:0;memcpy(recipe+CAF_ROW_VALUE_AT(slots[i]),&v,4);}
 if(!strcmp(mode,"refinement-lifecycle")){refinement_lifecycle(0);return 0;}
 if(!strcmp(mode,"bad-read")) {assert(!defjam_caf_faces_start(lookup,rows,count));return 0;}
 assert(defjam_caf_faces_start(lookup,rows,count));assert(s_count==1);
 if(!strcmp(mode,"reject-normals")){g_esp=0xB00000;refinement_lifecycle(1);return 0;}
 make_head(0x10000,0x100000,s_data);make_head(0x30000,0x200000,s_data);
 g_esp=0xB00000;test_suppressed_skin();g_eax=123;g_ecx=456;
 if(!strncmp(mode,"odd-",4))MEM32(0x100000+0x100+8)=9; /* participant 0's head has an unsupported channel layout */
 int topology_mismatch=!strcmp(mode,"topology-mismatch");
 if(topology_mismatch) {
  uint32_t row=0x100100+12+s_rms[0]*16;
  MEM16(row+4)=(uint16_t)(s_counts[0]-1);
  MEM32(row+8)=(s_counts[0]-1)*12;
 }
 static uint8_t original_head[0x20000];
 memcpy(original_head,XBOX_PTR(0x100000),sizeof original_head);
 if(topology_mismatch) {
  defjam_caf_faces_apply(0x10000,0,100,0,recipe);
  assert(!s_arena && s_live[0][1]); /* Original head still participates in the peer proof. */
 } else defjam_caf_faces_apply(0x10000,0,101,0,recipe);
 assert(!calls);
 if(!strcmp(mode,"odd-head")) {
  /* No sculpt for participant 0: its unfamiliar head must not stop the game, and must not be touched. */
  assert(s_unknown[0]&&!s_live[0][1]&&!calls);
  defjam_caf_faces_clear();assert(!s_unknown[0]);return 0;
 }
 uint32_t control=s_live[0][1],before=hash_bytes(control,s_sizes[0][1]);
 if(!strcmp(mode,"reference"))MEMF(0x200000+0x1000)=.01f;
 if(!strcmp(mode,"alias"))MEM32(0x200100+12+12)=s_live[0][0];
 wrong_result=!strcmp(mode,"result");
 defjam_caf_faces_apply(0x30000,1,100,0,recipe);
 assert(calls==1);
 assert(!memcmp(original_head,XBOX_PTR(0x100000),sizeof original_head));
 assert(hash_bytes(control,s_sizes[0][1])==before&&MEM32(0x200000+0xd4)==0xABCD);
 assert(g_esp==0xB00000&&g_eax==123&&g_ecx==456);
 defjam_caf_faces_clear();assert(!s_live[0][1]&&!s_live[1][1]);return 0;
}
'''


@pytest.fixture(scope='module')
def tool(tmp_path_factory):
    cc=shutil.which('cl') if os.name=='nt' else shutil.which('cc') or shutil.which('clang')
    if not cc:pytest.skip('native C compiler unavailable')
    folder=tmp_path_factory.mktemp('caf-face-native');(folder/'recomp/gen').mkdir(parents=True)
    (folder/'recomp/gen/recomp_types.h').write_text(TYPES)
    source=ROOT/'src/patches/fighter_caf_face.c'
    driver=folder/'driver.c';driver.write_text(DRIVER.replace('@SOURCE@',source.as_posix()))
    exe=folder/('face.exe' if os.name=='nt' else 'face')
    extra=[str(ROOT/'src/patches/fighter_fatal.c'), str(ROOT/'src/patches/fighter_config.c'),str(ROOT/'tests/unit/native_stubs/host_fatal.c')]
    if os.name=='nt':
        command=[cc,'/nologo','/W4','/WX','/wd5105','/D_CRT_SECURE_NO_WARNINGS','/I'+str(folder),'/I'+str(ROOT/'src'),str(driver),*extra,'/Fe:'+str(exe)]
    else:
        command=[cc,'-std=c11','-D_POSIX_C_SOURCE=200809L','-Wall','-Wextra','-Werror','-I',str(folder),'-I',str(ROOT/'src'),str(driver),*extra,'-lm','-o',str(exe)]
    result=subprocess.run(command,cwd=folder,capture_output=True,text=True)
    assert result.returncode==0,result.stdout+result.stderr
    return exe


def raw():
    value,recipe=fixture()
    return encode_rows({'a/b':{'outfits':[dict(recipe=recipe,face=value)]}},{'bindings':{'a/b':{'selection_key':100}}})


def run(tool,tmp_path,payload,count,mode):
    path=tmp_path/'faces.bin';path.write_bytes(payload)
    return subprocess.run([str(tool),str(path),str(count),mode],capture_output=True,text=True)


def test_partial_refinement_and_live_accessory_retry(tool,tmp_path):
    count,payload=raw()
    result=run(tool,tmp_path,payload,count,'refinement-lifecycle')
    assert result.returncode==0,result.stderr
    assert result.stderr.count('refinement skipped')==1
    assert result.stderr.count('[HEAD] bound')==2


def test_live_normal_rejection_retains_base_sculpt(tool,tmp_path):
    count,payload=raw()
    result=run(tool,tmp_path,payload,count,'reject-normals')
    assert result.returncode==0,result.stderr
    assert 'neck normals rejected' in result.stderr
    assert 'peer-buffers=unchanged' in result.stderr
    assert '[HEAD] bound' not in result.stderr


@pytest.mark.parametrize('mode,error',[('good',None),('reference','template differs'),('alias','alias another'),('result','result differs')])
def test_real_native_adapter_bounds_reference_output_isolation_and_lifetime(tool,tmp_path,mode,error):
    count,payload=raw()
    result=run(tool,tmp_path,payload,count,mode)
    assert result.returncode==(1 if error else 0),result.stdout+result.stderr
    if error:assert error in result.stderr
    else:assert 'peer-buffers=unchanged' in result.stderr


def test_fighter_without_a_sculpt_is_not_held_to_the_sculpt_head_layout(tool,tmp_path):
    count,payload=raw()
    result=run(tool,tmp_path,payload,count,'odd-head')
    assert result.returncode==0,result.stdout+result.stderr
    assert 'stopped' not in result.stderr


def test_live_topology_mismatch_keeps_native_head_and_peer_sculpt(tool,tmp_path):
    count,payload=raw()
    result=run(tool,tmp_path,payload,count,'topology-mismatch')
    assert result.returncode==0,result.stdout+result.stderr
    assert 'CAF sculpt skipped participant=0 logical=100 outfit=0: native head topology differs' in result.stderr
    assert 'face sculpt participant=1' in result.stderr


def test_a_sculpt_still_refuses_to_run_beside_a_head_it_cannot_prove_isolated(tool,tmp_path):
    count,payload=raw()
    result=run(tool,tmp_path,payload,count,'odd-peer')
    assert result.returncode==1,result.stdout+result.stderr
    assert 'cannot be isolated' in result.stderr


@pytest.mark.parametrize('field,offset,value',[('selection',0,999),('outfit',0,3),('basis',0,5),('vertices',0,0x7fc00000),('vertices',12,0x3f800000)])
def test_real_native_reader_rejects_invalid_or_unbound_rows(tool,tmp_path,field,offset,value):
    count,payload=raw();payload=bytearray(payload);struct.pack_into('<I',payload,layout.FACE[field]+offset,value)
    result=run(tool,tmp_path,payload,count,'bad-read')
    assert result.returncode==0,result.stdout+result.stderr
