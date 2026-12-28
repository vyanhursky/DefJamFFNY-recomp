"""Private, hash-pinned original-Xbox instruction oracle for bounded probes."""
import hashlib
import struct

XBE_SHA = '31cc0d11f7c656b1a6f337fdf7d9bbaac9df11c324a2fb881f7eb639d4be00c2'


class XboxOracle:
    def __init__(self, path):
        from unicorn import Uc, UC_ARCH_X86, UC_MODE_32
        from unicorn.x86_const import UC_X86_REG_ECX, UC_X86_REG_ESP, UC_X86_REG_EIP
        self.ecx,self.esp,self.eip = UC_X86_REG_ECX,UC_X86_REG_ESP,UC_X86_REG_EIP
        image = path.read_bytes()
        if hashlib.sha256(image).hexdigest() != XBE_SHA:
            raise ValueError('requires the audited Xbox executable')
        self.cpu = Uc(UC_ARCH_X86,UC_MODE_32)
        self.cpu.mem_map(0x10000,0x500000)
        self.cpu.mem_map(0x1000000,0x400000)
        base = struct.unpack_from('<I',image,0x104)[0]
        count,table = struct.unpack_from('<II',image,0x11c)
        for i in range(count):
            va,_,raw,size = struct.unpack_from('<4I',image,table-base+i*56+4)
            self.cpu.mem_write(va,image[raw:raw+size])
        self.sp,self.stop = 0x13ff000,0x10000

    def words(self, address, *values):
        self.cpu.mem_write(address,struct.pack('<'+'I'*len(values),*values))

    def call(self, entry, this, args=()):
        self.words(self.sp,self.stop,*args)
        self.cpu.reg_write(self.ecx,this)
        self.cpu.reg_write(self.esp,self.sp)
        self.cpu.emu_start(entry,self.stop,count=200000)
        if self.cpu.reg_read(self.eip)!=self.stop or self.cpu.reg_read(self.esp)!=self.sp+4+4*len(args):
            raise AssertionError('original Xbox routine failed to return/restore stack')


def float_word(value):
    return struct.unpack('<I',struct.pack('<f',value))[0]
