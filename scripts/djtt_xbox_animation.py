"""Audited Xbox type-0xD scalar codec, restricted to four-wide 8-bit data.

This is a research codec for the DJTT bridge, not a split-ELF/bank writer.
Retain surrounding descriptors, bindings, ancillary data and relocations.
"""
import math
import struct


def f32(value):
    return struct.unpack('<f', struct.pack('<f', value))[0]


def bits(value):
    return struct.pack('<f', value)


def coefficients(data, offset, keys):
    if offset < 0 or offset+4 > len(data) or not 1 <= keys <= 65535:
        raise ValueError('invalid scalar codec extent/key count')
    count, width = struct.unpack_from('<HB', data, offset)
    if not count or count > 4096 or count % 4 or width != 8:
        raise ValueError('only nonempty four-wide 8-bit scalar codecs are audited')
    start = offset+4+12*count
    end = start+(keys-1)*count
    if end > len(data):
        raise ValueError('truncated scalar codec')
    values = [struct.unpack_from('<3f',data,offset+4+12*i) for i in range(count)]
    if not all(math.isfinite(v) for row in values for v in row):
        raise ValueError('non-finite scalar coefficients')
    return values,start,end


def advance(previous, code, coefficient, index):
    bias, step, _ = coefficient
    product = f32(code*step)
    # FC3F0's unrolled SSE loop adds in a different order for lane zero.
    return f32(f32(product+previous)+bias) if index % 4 == 0 else f32(f32(product+bias)+previous)


def decode_scalar8(data, offset, keys):
    coeff,start,end = coefficients(data,offset,keys)
    previous = [row[2] for row in coeff]
    result = [previous[:]]
    for at in range(start,end,len(coeff)):
        previous = [advance(previous[i],data[at+i],row,i) for i,row in enumerate(coeff)]
        result.append(previous)
    return result,end


def reencode_scalar8(data, offset, frames):
    """Reconstruct delta bytes from float states using original coefficients.

    Reject states that cannot round-trip bit exactly. This deliberately does not
    fit new quantizers for arbitrary donor motion. Zero-step encodings may become
    canonical zero bytes; they must still preserve every decoded float bit.
    """
    coeff,start,end = coefficients(data,offset,len(frames))
    if any(len(row)!=len(coeff) for row in frames):
        raise ValueError('scalar state width changed')
    previous = [row[2] for row in coeff]
    if any(bits(a)!=bits(b) for a,b in zip(frames[0],previous)):
        raise ValueError('initial state differs from retained coefficients')
    encoded = bytearray()
    for frame in frames[1:]:
        for i,(target,(bias,step,_)) in enumerate(zip(frame,coeff)):
            if not math.isfinite(target):
                raise ValueError('non-finite target')
            estimate = round((target-previous[i]-bias)/step) if step else 0
            candidates = [c for c in range(max(0,estimate-2),min(255,estimate+2)+1)]
            code = next((c for c in candidates if bits(advance(previous[i],c,coeff[i],i))==bits(target)),None)
            if code is None:
                raise ValueError('target cannot round-trip exactly with existing quantizer')
            encoded.append(code); previous[i]=target
    output = bytearray(data)
    output[start:end] = encoded
    return bytes(output)


def vector_coefficients(data, offset):
    """Expand one audited type-0x14 animated vector; reject other variants."""
    if offset < 0 or offset+56 > len(data):
        raise ValueError('truncated vector descriptor')
    kind = struct.unpack_from('<H',data,offset)[0]
    keys,count,shift,constants = struct.unpack_from('<HHBB',data,offset+12)
    if kind != 0x14 or count != 1 or constants != 0 or not 1 <= keys <= 65535 or shift > 8:
        raise ValueError('only one animated type-0x14 vector with no constants is supported')
    values = struct.unpack_from('<6f6H',data,offset+20)
    base,span,bc,dc = [values[i:i+3] for i in (0,3,6,9)]
    if not all(math.isfinite(v) for v in base+span):
        raise ValueError('non-finite vector coefficients')
    c1,c2,c3 = f32(1/65535),f32(2/65535),f32(1/255)
    absolute = [f32(v*c1) for v in span]
    bias = [f32(f32(f32(c*v)*c2)-v) for c,v in zip(bc,span)]
    step = [f32(f32(f32(c*v)*c2)*c3) for c,v in zip(dc,span)]
    return keys,1<<shift,list(base)+absolute+bias+step


def decode_vector(data, offset):
    keys,block,coeff = vector_coefficients(data,offset)
    at,frames = offset+56,[]
    while len(frames) < keys:
        count = min(block,keys-len(frames))
        if at+6+(count-1)*3 > len(data):
            raise ValueError('truncated vector key block')
        codes = struct.unpack_from('<3H',data,at); at += 6
        value = [f32(f32(c*coeff[3+i])+coeff[i]) for i,c in enumerate(codes)]
        frames.append(value[:])
        for _ in range(count-1):
            value = [f32(v+f32(f32(c*coeff[9+i])+coeff[6+i]))
                     for i,(v,c) in enumerate(zip(value,data[at:at+3]))]
            at += 3; frames.append(value[:])
        at = (at+1)&~1
        if at > len(data):
            raise ValueError('truncated vector block alignment')
    return frames,at


def sample_vector(times, frames, time):
    """Fresh-anchor float32 sampling; no subtractive reverse-cache emulation."""
    if not math.isfinite(time) or len(times)!=len(frames) or len(times)<2:
        raise ValueError('invalid vector sampling inputs')
    if any(a>=b for a,b in zip(times,times[1:])):
        raise ValueError('vector times must strictly increase')
    time = f32(time)
    if time >= times[-1]:
        return frames[-1][:]
    right = next(i for i in range(1,len(times)) if times[i]>=time)
    alpha = f32(f32(time-times[right-1])/f32(times[right]-times[right-1]))
    return [f32(f32(f32(b-a)*alpha)+a) for a,b in zip(frames[right-1],frames[right])]
