#ifndef WEARABLE_REPLAY_H
#define WEARABLE_REPLAY_H
typedef struct {
    unsigned cases, failures, feedback, triggers;
    float max_error;
} wearable_replay_result;
wearable_replay_result wearable_replay_step(void);
#endif
