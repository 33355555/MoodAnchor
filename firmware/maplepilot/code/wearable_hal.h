#ifndef WEARABLE_HAL_H
#define WEARABLE_HAL_H
#include <stdint.h>
/* I2C errors: 0 OK, 1 NACK, 2 SCL timeout, 3 SDA busy, 4 transaction timeout. */
uint8_t wearable_i2c_last_error(void);
typedef struct {
    uint32_t last_us, max_us, fault_us, timeouts;
    uint8_t fault_addr, fault_reg, fault_error;
} wearable_i2c_stats_t;
wearable_i2c_stats_t wearable_i2c_stats_get(void);
void wearable_hal_init(void);
uint8_t wearable_battery_adc_read(uint16_t *value);
void wearable_motor_pin_init(void);
void wearable_motor_pin_write(uint8_t active);
uint8_t wearable_debug_tx_byte(uint8_t value);
uint32_t wearable_now_us(void);
uint32_t wearable_lock(void);
void wearable_unlock(uint32_t state);
uint8_t wearable_reg_read(uint8_t addr, uint8_t reg, uint8_t *data, uint8_t count);
uint8_t wearable_reg_write(uint8_t addr, uint8_t reg, uint8_t data);
uint8_t wearable_adc_read(uint16_t *value);
uint8_t wearable_tx_ready(void);
uint8_t wearable_tx_idle(void);
uint8_t wearable_tx_byte(uint8_t value);
#endif
