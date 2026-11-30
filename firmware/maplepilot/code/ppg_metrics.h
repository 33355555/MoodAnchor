#ifndef PPG_METRICS_H
#define PPG_METRICS_H

#include <stdint.h>
#define PPG_WINDOW_SAMPLES 500u

typedef struct {
    uint16_t bpm;
    uint16_t spo2_percent;
    uint8_t bpm_valid;
    uint8_t spo2_valid;
} ppg_metrics_t;

/* Feed every MAX30102 FIFO pair in acquisition order at 100 samples/s. */
void ppg_metrics_add(uint32_t red, uint32_t ir);
ppg_metrics_t ppg_metrics_get(void);
void ppg_metrics_reset(void);

#endif
