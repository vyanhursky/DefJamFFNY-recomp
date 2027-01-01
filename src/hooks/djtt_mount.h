#ifndef DEFJAM_DJTT_MOUNT_H
#define DEFJAM_DJTT_MOUNT_H

#include <math.h>

/* PSP MOUNT DO placement at 261C14..261C78. The recipient's base frame is
 * the anchor; preserve the owner's ground height. No pose/guest memory here.
 * Refuse nonfinite inputs before writing any output. */
static inline int djtt_mount_place(const float recipient[3], float facing,
                                  float owner_y, float owner[3], float *owner_facing)
{
    if (!recipient || !owner || !owner_facing || !isfinite(facing) || !isfinite(owner_y)
        || !isfinite(recipient[0]) || !isfinite(recipient[1]) || !isfinite(recipient[2])) return 0;
    float angle=(facing/180.0f)*3.1415927410125732421875f;
    float x=recipient[0]-3.0f*sinf(angle),z=recipient[2]-3.0f*cosf(angle);
    float heading=fmodf(facing+180.0f,360.0f);
    if (heading>180.0f) heading-=360.0f;
    if (heading< -180.0f) heading+=360.0f;
    if (!isfinite(x) || !isfinite(z) || !isfinite(heading)) return 0;
    owner[0]=x;owner[1]=owner_y;owner[2]=z;*owner_facing=heading;
    return 1;
}
#endif
