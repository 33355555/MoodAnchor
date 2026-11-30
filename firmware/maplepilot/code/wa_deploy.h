#ifndef WA_DEPLOY_H
#define WA_DEPLOY_H

#include <stdint.h>

#define WA_THRESHOLD 0.25f
#define WA_FEEDBACK_LIMIT 6

typedef struct { float work[2][36][24]; } wa_workspace;
typedef struct { float eda, hr; } wa_pair;
typedef struct {
    float context[WA_FEEDBACK_LIMIT][4];
    int8_t direction[WA_FEEDBACK_LIMIT];
    unsigned count;
    uint32_t last_second;
} wa_feedback;
typedef struct {
    float smooth[2], reference[2], scale[2];
    int run[2];
    uint32_t last_second;
    unsigned triggered;
} wa_trigger;

/* Inputs are calibrated TCN windows. History is the preceding 15 pairs, oldest first.
   Invalid HR is NaN. With unavailable HR in the current window, the base uses EDA alone.
   offset is the [0,1] slow-offset evidence from the past 120 normalized raw seconds. */
wa_pair wa_infer(wa_workspace *w, const float eda[32][14], const float hr[36]);
float wa_fuse(wa_pair now, const wa_pair history[15], const float eda[32][14],
              const float hr[36], float offset, float context[4]);
float wa_offset(const float eda[120], const float hr[120]);
float wa_personal(const wa_feedback *user, float base, const float context[4]);
int wa_add_feedback(wa_feedback *user, uint32_t seconds, float base, const float context[4], int label);
void wa_trigger_init(wa_trigger *t, const float center[2], const float scale[2]);
int wa_trigger_push(wa_trigger *t, uint32_t seconds, const float sample[2], int ready);

#endif
