"""Read original sender-to-face keys from the player's audited PSP image.

No game lookup table is embedded in source. IDs82/83 bypass the roster table
in both original formatter branches; ordinary IDs are roster indices.
"""
import struct
from pathlib import Path
from djtt_story_identity import declarations
from djtt_story_campaign import digest
from djtt_frontend_assets import require

TABLE_RVA=0x2cd758
SCHEMA='djtt-source-phone-sender-icons-1'


class PhoneIcons:
    def __init__(self,elf,assets):
        from elftools.elf.elffile import ELFFile
        from djtt_move_probe import BOOT_SHA
        elf=Path(elf);raw=elf.read_bytes()
        require(digest(raw)==BOOT_SHA,'phone icons require the audited source image')
        names=(Path(assets)/'maestro/fightername.xml').read_bytes()
        labels=declarations(names,'NAMELIST','FIGHTER',('NAME',))
        require(len(labels)==68,'phone sender roster shape differs')
        with elf.open('rb')as stream:
            segments=[s for s in ELFFile(stream).iter_segments()if s['p_type']=='PT_LOAD']
            require(len(segments)==2,'phone icon source segments differ')
            code=segments[0].data()
        require(TABLE_RVA+4*len(labels)<=len(code),'phone icon table outside source segment')
        table=code[TABLE_RVA:TABLE_RVA+4*len(labels)]
        self.keys=struct.unpack('<68i',table)
        require(all(0<=v<=83 for v in self.keys),'phone face key outside source texture domain')
        self.record=dict(schema=SCHEMA,elf_sha256=BOOT_SHA,names_sha256=digest(names),
            table_rva=TABLE_RVA,table_sha256=digest(table),roster_count=len(labels),special_senders=[82,83],
            original_formatters=['0x46270','0x46670'])

    def face(self,sender):
        if type(sender)is not int:raise ValueError('phone sender must be an integer')
        if sender in(82,83):key=sender
        elif 0<=sender<len(self.keys):key=self.keys[sender]
        else:raise ValueError('phone sender outside qualified identity domain')
        return f'FI_{key:02d}'
