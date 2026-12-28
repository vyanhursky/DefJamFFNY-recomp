"""Compile ordinary local transform samples to reviewed cinematic codecs."""
import math

from fighter_animation import require
from fighter_animation_graphs import array, fields, floats, integer, times
from fighter_animation_numeric import FORMAT
from fighter_animation_quaternions import SEED_SCALE
from fighter_animation_scalars import f32


def encode_samples(leaf, role, bone_count):
    fields(leaf,'kind destinations times samples')
    quaternion=role=='rotation' and leaf['kind']=='quaternion-samples'
    require(quaternion or role=='position' and leaf['kind']=='translation-samples',
            'Cinematic samples differ from the output role')
    bones=array(leaf['destinations'],1,min(bone_count,255) if quaternion else bone_count)
    require(len(set(integer(b,0,bone_count-1) for b in bones))==len(bones),
            'Cinematic samples repeat a destination')
    samples=array(leaf['samples'],1,4096)
    stamps=array(leaf['times'],len(samples),len(samples))
    require(type(stamps[0]) is int and stamps[0]==0,'Cinematic samples must start at tick zero')
    if len(stamps)>1:
        times(stamps[1:],len(stamps)-1)
    rows=[]
    for frame in samples:
        row=[]
        for channel,components in enumerate(array(frame,len(bones),len(bones))):
            floats(components,4 if quaternion else 3)
            values=list(map(f32,components))
            if quaternion:
                norm=math.sqrt(sum(v*v for v in values))
                require(abs(norm-1)<=.002,'Cinematic sample quaternion must be normalized')
                factor=-norm if rows and sum(a*b for a,b in zip(rows[-1][channel],values))<0 else norm
                values=[v/factor for v in values]
            row.append(values)
        rows.append(row)
    if quaternion:
        kind=18
        coefficients=[[32768]*4+[0]*4 for _ in bones]
        seeds=[[[min(4095,max(0,round((v+1)/SEED_SCALE))) for v in q] for q in row] for row in rows]
        header=[]
    else:
        kind=20
        axes=[[list(axis) for axis in zip(*channel)] for channel in zip(*rows)]
        bases=[list(map(min,channel)) for channel in axes]
        extents=[[f32(max(axis)-low) for axis,low in zip(channel,base)] for channel,base in zip(axes,bases)]
        coefficients=[{'base':base,'extent':extent,'offset':[0]*3,'range':[0]*3}
                      for base,extent in zip(bases,extents)]
        seeds=[[[min(65535,max(0,round((v-low)*65535/span))) if span else 0
                 for v,low,span in zip(channel,base,extent)]
                for channel,base,extent in zip(row,bases,extents)] for row in rows]
        bones=[12*b+8 for b in bones]
        header=[0,0]
    return {'format':FORMAT,'kind':kind,'keys':len(samples),'block_shift':0,
            'destinations':bones,'constant_destinations':[],'coefficients':coefficients,
            'blocks':[{'seeds':row,'deltas':[]} for row in seeds],'static':[],
            'times':stamps[1:] or None,'unused_header':header}
