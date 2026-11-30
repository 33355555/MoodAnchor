#ifndef WEARABLE_STREAM_H
#define WEARABLE_STREAM_H

#include <stdint.h>

typedef struct {
    uint32_t acquisition_calls, algorithm_calls;
    uint32_t acquisition_max_us, algorithm_max_us, combined_max_us;
    uint32_t acquisition_overruns, algorithm_overruns, combined_overruns;
    uint32_t queue_overflows, fifo_overflows, bus_errors, adc_errors;
    uint32_t missed_acquisition_ticks, ppg_samples, frames_started;
    uint32_t battery_samples, battery_adc_errors, battery_frames, log_dropped;
} wearable_diagnostics_t;
extern volatile wearable_diagnostics_t wearable_diagnostics;
void wearable_stream_init(void);
void wearable_acquisition_tick(void); /* PIT_CH0, 200 Hz, sole bus owner. */
void wearable_algorithm_tick(void);   /* PIT_CH1, 200 Hz, sole algorithm owner. */
void wearable_stream_service(void);   /* Foreground, bounded nonblocking TX. */

#endif
