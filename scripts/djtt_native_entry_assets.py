"""Private native Story campaign-picker recipe using original FFNY popup art.

This menu-only gate changes one original main-menu branch. New/Continue emit
requests; the campaign worker must admit them before any character or campaign
can start. It is not an owner-ready campaign launcher.
"""
from pathlib import Path
import importlib.util
import struct
from hd_assets import archive_entries,unpack_refpack
from djtt_native_phone_assets import big,refpack_literals
from djtt_story_campaign import digest

POLICY='djtt-native-story-picker-menu-gate-1'
ACK_POLICY='djtt-native-story-picker-menu-gate-2'
BANK_PROBE_POLICY='djtt-native-story-picker-save-bank-probe-1'
NEW_GAME_POLICY='djtt-native-new-game-entry-1'
SESSION_POLICY='djtt-native-story-picker-session-1'
MOVIE='screens/intMain/mainMenu.big'
ORIGINAL_APT='d1183e6673b8f3eac688c4df0d4bdf366dc99fee01c8ae3b8464ba91c8320549'
ORIGINAL_CONST='62ef965806a5112eded66bb1a3a61ca170b0bbbd647125bf69300b0d5f45c0a9'
STORY_START,STORY_END=0x1104c,0x1107d


def popup(name,title,message,options,callback):
    return f'name={name}&title={title}&message={message}&options={options}&default=0&note=&help=&callback={callback}&static=&cancelindex=2&canceltext=~CMN_BACK'


PICKER=popup('djttCampaignPicker','STORY','CHOOSE A CAMPAIGN','Fight for NY,The Takeover','djttCampaignChoice')
TAKEOVER=popup('djttTakeoverPicker','THE TAKEOVER','CHOOSE HOW TO BEGIN','New Game,Continue','djttTakeoverChoice')
BANK_TAKEOVER=popup('djttTakeoverPicker','SAVE BANK PROBE','PRIVATE STORAGE EXPERIMENT - NOT THE TAKEOVER CAMPAIGN','New (menu check),Continue (bank B)','djttTakeoverChoice')
CONTINUE_UNAVAILABLE=popup('djttContinueUnavailable','THE TAKEOVER','A saved Takeover campaign could not be opened. You can return and choose New Game.','Back','djttContinueUnavailableChoice')
PENDING=popup('djttEntryCheck','DEVELOPMENT CHECK','Campaign request captured. Campaign startup is not connected in this menu check.','Back','CLOSE')


class Code:
    """Small EA APT emitter. String pointers and aligned branches are absolute."""
    def __init__(self,origin,strings,*,admission_ack=False):self.origin=origin;self.strings=strings;self.admission_ack=admission_ack;self.raw=bytearray();self.labels={};self.fixups=[]
    @property
    def at(self):return self.origin+len(self.raw)
    def emit(self,*values):self.raw.extend(values)
    def align(self):self.raw.extend(bytes((-self.at)%4))
    def string(self,text):self.emit(0xa1);self.align();self.raw+=struct.pack('<I',self.strings[text])
    def var(self,text):self.string(text);self.emit(0x1c)
    def number(self,value):
        if value in (0,1):self.emit(0x59+value)
        elif 0<=value<=255:self.emit(0xb5,value)
        else:self.emit(0xb6);self.raw+=struct.pack('<H',value&65535)
    def method(self,method,argc=0,obj='_root',result=False):
        self.number(argc);self.var(obj);self.string(method);self.emit(0x52 if result else 0x5d)
    def notify(self,action):self.command('Campaign.Entry('+action+')')
    def command(self,text):
        self.string(text);self.method('FuncCall',1,result=self.admission_ack)
        if not self.admission_ack:return
        self.string('1');self.emit(0x49)
        approved='ack-'+str(len(self.fixups));self.jump(0x9d,approved)
        self.ret();self.label(approved)
    def show(self,parameters):self.string(parameters);self.method('openPopup',1)
    def close(self):self.method('closePopup')
    def label(self,name):
        if name in self.labels:raise ValueError('duplicate APT label')
        self.labels[name]=self.at
    def jump(self,opcode,label):
        self.emit(opcode);self.align();self.fixups.append((len(self.raw),label));self.raw+=bytes(4)
    def when(self,value,label):self.var('choice');self.number(value);self.emit(0x49);self.jump(0x9d,label)
    def ret(self):self.emit(0x76,0x3e)
    def finish(self):
        for pos,label in self.fixups:
            if label not in self.labels:raise ValueError('undefined APT label')
            struct.pack_into('<i',self.raw,pos,self.labels[label]-(self.origin+pos+4))
        return bytes(self.raw)


def patch_movie(raw,const,*,admission_ack=False,bank_probe=False,new_game_gate=False,continue_gate=False,profile_first=False):
    if type(admission_ack)is not bool:raise ValueError('invalid native admission ACK mode')
    if type(bank_probe)is not bool or(bank_probe and not admission_ack):raise ValueError('save bank probe requires native ACK mode')
    if type(new_game_gate)is not bool or(new_game_gate and(not admission_ack or bank_probe)):raise ValueError('new game gate requires exclusive native ACK mode')
    if type(continue_gate)is not bool or(continue_gate and(not admission_ack or bank_probe)):raise ValueError('Continue gate requires exclusive native ACK mode')
    if type(profile_first)is not bool or(profile_first and not(new_game_gate and continue_gate)):raise ValueError('profile-first requires owned New and Continue')
    if digest(raw)!=ORIGINAL_APT or digest(const)!=ORIGINAL_CONST:raise ValueError('requires original native main menu and constants')
    spec=importlib.util.spec_from_file_location('djtt_entry_apt',Path(__file__).with_name('apt-dump.py'))
    apt=importlib.util.module_from_spec(spec);spec.loader.exec_module(apt)
    entry,_=apt.parse_const(const)
    movie=apt.parse_character(raw,entry);chars=apt.read_characters_list(raw,movie)
    sprite=chars[222]
    if sprite['type']!='Sprite' or sprite['frames'][0][0]!=('Action',dict(instructions_at=0x10cf8)):
        raise ValueError('native main-menu action scope differs')
    if raw[STORY_START:STORY_START+2]!=bytes((0xae,0x2d)) or raw[STORY_END:STORY_END+2]!=bytes((0x59,0xae)):
        raise ValueError('original Story branch boundary differs')
    out=bytearray(raw)
    def append(data):
        out.extend(bytes((-len(out))%4));at=len(out);out.extend(data);return at
    texts=('_root','_parent','choice','FuncCall','openPopup','closePopup','djttCampaignChoice','djttTakeoverChoice','djttOpenCampaign','transitionStart',
           'mainMenu.spotlight._x','mainMenu.spotlightRim._x','_root.g_modeType','_root.kStoryMode','options/userID.swf',
           PICKER,TAKEOVER,PENDING,'')+(('1',)if admission_ack else())+tuple('Campaign.Entry('+x+')' for x in ('open','ffny','djtt','back','new','continue'))+((BANK_TAKEOVER,'Campaign.Probe(bank-b)')if bank_probe else())
    if continue_gate:texts+=('djttContinueUnavailableChoice',CONTINUE_UNAVAILABLE)
    if profile_first:texts+=('Campaign.ProfileOpen()',)
    strings={text:append(text.encode('ascii')+b'\0') for text in texts}
    # The native loader relocates every argument-name table in place. Each
    # function must own its table; sharing one applies relocation twice.
    parameters={name:append(struct.pack('<I',strings['choice'])) for name in (('djttCampaignChoice','djttTakeoverChoice','djttContinueUnavailableChoice')if continue_gate else('djttCampaignChoice','djttTakeoverChoice'))}
    if len(set(parameters.values()))!=len(parameters):raise ValueError('native function argument tables alias')
    # Add functions in the same original movie-clip scope as keyX. Existing
    # actions, constants, artwork, placements and frame order remain intact.
    out.extend(bytes((-len(out))%4));action_at=len(out);action=bytearray()
    def define(name,body,argc=1):
        origin=action_at+len(action);header=bytearray((0x9b,));header.extend(bytes((-(origin+1))%4))
        body_at=origin+len(header)+24;code=Code(body_at,strings,admission_ack=admission_ack);body(code);payload=code.finish()
        header+=struct.pack('<6I',strings[name],argc,parameters[name] if argc else 0,len(payload),0x98765432,0x12345678);action.extend(header+payload)
    def stock_transition(c):
        for path in ('mainMenu.spotlight._x','mainMenu.spotlightRim._x'):
            c.string(path);c.number(-300);c.emit(0x1d)
        c.string('_root.g_modeType');c.var('_root.kStoryMode');c.emit(0x1d)
        c.string('options/userID.swf');c.number(1);c.var('_parent');c.string('_parent');c.emit(0x4e);c.string('transitionStart');c.emit(0x5d);c.ret()
    def choose(c):
        c.when(0,'stock');c.when(1,'takeover');c.notify('back');c.close();c.ret()
        c.label('stock');c.notify('ffny');c.close();stock_transition(c)
        c.label('takeover');c.notify('djtt')
        if profile_first:
            c.command('Campaign.ProfileOpen()');c.close();stock_transition(c)
        else:c.close();c.show(BANK_TAKEOVER if bank_probe else TAKEOVER);c.ret()
    def takeover(c):
        c.when(0,'new');c.when(1,'continue');c.notify('back');c.close();c.show(PICKER);c.ret()
        c.label('new');c.notify('new');c.close()
        if new_game_gate:stock_transition(c)
        else:c.show(PENDING);c.ret()
        c.label('continue')
        if bank_probe:c.command('Campaign.Probe(bank-b)');c.close();stock_transition(c)
        elif continue_gate:
            c.string('Campaign.Entry(continue)');c.method('FuncCall',1,result=True);c.string('1');c.emit(0x49);c.jump(0x9d,'continue-approved')
            c.close();c.show(CONTINUE_UNAVAILABLE);c.ret();c.label('continue-approved');c.close();stock_transition(c)
        else:c.notify('continue');c.close();c.show(PENDING);c.ret()
    def open_menu(c):c.notify('open');c.show(PICKER);c.ret()
    define('djttCampaignChoice',choose);define('djttTakeoverChoice',takeover);define('djttOpenCampaign',open_menu,0)
    if continue_gate:
        def unavailable(c):c.close();c.show(TAKEOVER);c.ret()
        define('djttContinueUnavailableChoice',unavailable)
    action.append(0);out.extend(action)
    item_at=append(struct.pack('<II',1,action_at))
    count,frames=struct.unpack_from('<II',raw,sprite['offset']+8)
    n,items=struct.unpack_from('<II',raw,frames);old=struct.unpack_from('<'+'I'*n,raw,items)
    pointers=append(struct.pack('<'+'I'*(n+1),item_at,*old));struct.pack_into('<II',out,frames,n+1,pointers)
    # The original Story branch calls the new helper in its own clip scope.
    # All other menu branches retain their original instructions.
    c=Code(STORY_START,strings,admission_ack=admission_ack);c.number(0);c.string('djttOpenCampaign');c.emit(0x3d,0x17);c.ret();replacement=c.finish()
    if len(replacement)>STORY_END-STORY_START:raise ValueError('native Story branch exceeds original extent')
    padding=STORY_END-STORY_START-len(replacement)
    replacement+=bytes((0x59,0x17))*(padding//2)+bytes((0x17,))*(padding%2)
    out[STORY_START:STORY_END]=replacement
    result=bytes(out)
    # Every original byte outside the branch and one frame-list header remains.
    allowed=((STORY_START,STORY_END),(frames,frames+8))
    if any(a!=b and not any(x<=i<y for x,y in allowed) for i,(a,b) in enumerate(zip(raw,result))):
        raise ValueError('native campaign picker moved unrelated original content')
    return result,dict(policy=SESSION_POLICY if continue_gate else NEW_GAME_POLICY if new_game_gate else BANK_PROBE_POLICY if bank_probe else ACK_POLICY if admission_ack else POLICY,original_apt_sha256=digest(raw),original_const_sha256=digest(const),patched_apt_sha256=digest(result),
        added_actions=1,unique_parameter_tables=list(parameters.values()),changed_branch=[STORY_START,STORY_END],stock_route='options/userID.swf',
        native_popup_art=True,source_or_save_changes=False,owner_ready=False,**(dict(isolated_bank_probe=True)if bank_probe else{}),**(dict(continue_gate=True)if continue_gate else{}))


def patch_archive(blob,*,admission_ack=False,bank_probe=False,new_game_gate=False,continue_gate=False,profile_first=False):
    rows=list(archive_entries(blob));matches=[i for i,(n,_) in enumerate(rows) if n==MOVIE]
    if len(matches)!=1:raise ValueError('main-menu archive identity differs')
    index=matches[0];original=unpack_refpack(rows[index][1]);inner=list(archive_entries(original));parts=dict(inner)
    patched,proof=patch_movie(parts['mainMenu.apt'],parts['mainMenu.const'],admission_ack=admission_ack,bank_probe=bank_probe,new_game_gate=new_game_gate,continue_gate=continue_gate,profile_first=profile_first)
    if profile_first:proof['profile_first']=True
    changed=[(n,patched if n=='mainMenu.apt' else b) for n,b in inner]
    rows[index]=(MOVIE,refpack_literals(big(changed,original[:4])));result=big(rows,blob[:4])
    if list(archive_entries(unpack_refpack(dict(archive_entries(result))[MOVIE])))!=changed:
        raise ValueError('native picker archive round-trip differs')
    if [(n,digest(b)) for n,b in archive_entries(blob) if n!=MOVIE]!=[(n,digest(b)) for n,b in archive_entries(result) if n!=MOVIE]:
        raise ValueError('native picker changed another movie')
    return result,dict(**proof,input_archive_sha256=digest(blob),output_archive_sha256=digest(result),unchanged_outer_movies=len(rows)-1)
