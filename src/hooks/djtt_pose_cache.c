/* Mathematical cache interpolation for the audited core-body profile.
 * No generated game code or donor payloads; see djtt-loaded-pose-gate.md. */
#include "djtt_pose_cache.h"
#include <math.h>
#include <string.h>

const unsigned djtt_pose_slots[DJTT_POSE_MAPPED]={
    0,1,3,6,7,10,12,13,14,16,17,18,19,37,38,39,40,57,58,60,61,82,83,85,88,89,92
};
static const unsigned components[10]={0,1,2,4,5,6,7,8,9,10};

int djtt_pose_cache_sample(const float *cache,unsigned frames,float time,float pose[94][12])
{
    float output[DJTT_POSE_MAPPED][10];
    if (!cache || !pose || frames<2 || frames>4096 || !isfinite(time) || time<0 || time>frames-1) return 0;
    unsigned low=(unsigned)time,high=low+1<frames?low+1:low;
    double fraction=(double)time-low;
    for (unsigned j=0;j<DJTT_POSE_MAPPED;++j) {
        unsigned slot=djtt_pose_slots[j];
        const float *a=cache+(low*94+slot)*12,*b=cache+(high*94+slot)*12;
        for (unsigned k=0;k<10;++k)
            if (!isfinite(a[components[k]]) || !isfinite(b[components[k]])) return 0;
        double qa=0,qb=0,q[4],r[4],dot=0,v[4],norm=0;
        for (unsigned k=0;k<4;++k) { qa+=(double)a[4+k]*a[4+k];qb+=(double)b[4+k]*b[4+k]; }
        if (qa<1e-16 || qb<1e-16) return 0;
        if (fraction==0) {
            for(unsigned k=0;k<10;++k) memcpy(&output[j][k],a+components[k],4);
            continue;
        }
        qa=sqrt(qa);qb=sqrt(qb);
        for(unsigned k=0;k<4;++k) { q[k]=a[4+k]/qa;r[k]=b[4+k]/qb;dot+=q[k]*r[k]; }
        if(dot<0) { for(unsigned k=0;k<4;++k)r[k]=-r[k];dot=-dot; }
        if(dot>.9995) {
            for(unsigned k=0;k<4;++k)v[k]=q[k]+fraction*(r[k]-q[k]);
        } else {
            double angle=acos(dot>1?1:dot),denom=sin(angle);
            double left=sin((1-fraction)*angle)/denom,right=sin(fraction*angle)/denom;
            for(unsigned k=0;k<4;++k)v[k]=left*q[k]+right*r[k];
        }
        for(unsigned k=0;k<4;++k)norm+=v[k]*v[k];
        norm=sqrt(norm);
        if(!isfinite(norm) || norm<1e-8)return 0;
        for(unsigned k=0;k<4;++k)output[j][3+k]=(float)(v[k]/norm);
        for(unsigned k=0;k<3;++k) {
            output[j][k]=(float)((double)a[k]+fraction*((double)b[k]-a[k]));
            output[j][7+k]=(float)((double)a[8+k]+fraction*((double)b[8+k]-a[8+k]));
        }
        for(unsigned k=0;k<10;++k)if(!isfinite(output[j][k]))return 0;
    }
    /* Commit only after every selected record passed. Padding, fingers and
     * other unmapped local records are never reconstructed or normalized. */
    for(unsigned j=0;j<DJTT_POSE_MAPPED;++j)
        for(unsigned k=0;k<10;++k)
            memcpy(&pose[djtt_pose_slots[j]][components[k]],&output[j][k],4);
    return 1;
}
