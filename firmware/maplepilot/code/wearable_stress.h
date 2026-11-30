#ifndef WEARABLE_STRESS_H
#define WEARABLE_STRESS_H
#include <stdint.h>

typedef struct {
    const char *state;
    unsigned baseline_samples, tokens, eda_milli_us, extrapolated;
    unsigned score_valid, score_milli, score_extrapolated;
    uint32_t evaluations, inference_us, score_us;
} wearable_stress_status;

void wearable_stress_init(void);
void wearable_stress_service(void);
wearable_stress_status wearable_stress_get(void);
#endif
