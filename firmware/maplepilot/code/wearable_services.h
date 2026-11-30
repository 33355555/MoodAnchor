#ifndef WEARABLE_SERVICES_H
#define WEARABLE_SERVICES_H
#include <stdint.h>
/* Nominal only: confirm reference and divider against the actual board. */
#define WEARABLE_ADC_REFERENCE_MV 3300u
#define WEARABLE_BAT_DIVIDER_NUM 2u
#define WEARABLE_BAT_DIVIDER_DEN 1u
#define WEARABLE_BAT_GAIN_PPM 1000000u
#define WEARABLE_BAT_CALIBRATED 0u
typedef struct {
    uint16_t raw, mv;
    uint8_t valid, calibrated;
    uint32_t sampled_us;
} wearable_battery_t;
void wearable_services_init(void);
void wearable_services_tick(void);
void wearable_log_service(void);
wearable_battery_t wearable_battery_get(void);
void wearable_motor_init(void);
uint8_t wearable_motor_start(uint32_t duration_ms);
void wearable_motor_stop(void);
uint8_t wearable_motor_is_active(void);
#endif
