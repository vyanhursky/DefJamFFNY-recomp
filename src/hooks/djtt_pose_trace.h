#ifndef DEFJAM_DJTT_POSE_TRACE_H
#define DEFJAM_DJTT_POSE_TRACE_H
#include <stdint.h>
typedef struct djtt_pose_context {
    uint32_t context, mode, index, time_bits;
    uint32_t forced, original_mode, original_index, original_time_bits, root, pose;
    uint32_t donor_written, donor_root[3];
    uint32_t pair_active, pair_slot, pair_written, pair_heading, pair_root[3];
    long long step;
} djtt_pose_context;
int djtt_pose_trace_enabled(void);
void djtt_pose_trace_sample(djtt_pose_context *call, uint32_t model, uint32_t pose);
int djtt_pose_playback_begin(djtt_pose_context *call, uint32_t stack);
void djtt_pose_playback_finish(const djtt_pose_context *call);
void djtt_submission_trace_finish(const djtt_pose_context *call);
void djtt_cap_partner_fixture(uint32_t game_data);
void djtt_pair_capture_step(void);
#endif
