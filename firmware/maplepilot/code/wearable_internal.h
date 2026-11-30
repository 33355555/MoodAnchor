#ifndef WEARABLE_INTERNAL_H
#define WEARABLE_INTERNAL_H
#include "wearable_stream.h"
#include "wearable_hal.h"
#include "ppg_metrics.h"
#include "wearable_services.h"
typedef struct { uint32_t red, ir, us; } wearable_ppg_sample_t;
typedef struct {
    uint8_t imu[12], imu_valid, gsr_valid, ppg_valid, mpu_ready, max_ready;
    uint16_t gsr;
    uint8_t mpu_kind, mpu_addr, mpu_id68, mpu_id69, mpu_err68, mpu_err69, mpu_step, mpu_bus_error;
    uint32_t red, ir, imu_us, gsr_us, ppg_us, discontinuities;
    ppg_metrics_t metrics;
} wearable_snapshot_t;
extern wearable_snapshot_t wearable_latest;
extern volatile uint8_t wearable_pause_imu_burst;
void wearable_acquisition_init(void);
uint8_t wearable_ppg_pop(wearable_ppg_sample_t *value);
uint32_t wearable_ppg_epoch(void);
void wearable_algorithm_init(void);
void wearable_ppg_debug_push(const wearable_ppg_sample_t *sample, uint8_t complete,
                             ppg_metrics_t metrics);
uint32_t wearable_acquisition_last_duration(void);
#endif
