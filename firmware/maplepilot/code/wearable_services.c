#include "wearable_internal.h"
#include <stdio.h>
#include "wearable_replay.h"
#include "wearable_stress.h"
#include <string.h>
static wearable_battery_t battery;
static uint16_t samples[4];
static uint8_t used, head;
static uint32_t next_battery, next_log;
static volatile uint8_t motor_active;
static uint32_t motor_start_us, motor_duration_us;
static char log_buffer[512];
static uint16_t log_length, log_position;
static uint8_t status_pending;
#define PPG_DEBUG_CAPACITY 64u
typedef struct {
    wearable_ppg_sample_t sample;
    uint32_t sequence;
    uint16_t bpm;
    uint8_t complete, valid;
} ppg_debug_row;
static ppg_debug_row ppg_debug[PPG_DEBUG_CAPACITY];
static uint16_t debug_read, debug_write;
static volatile uint16_t debug_used;
static volatile uint32_t debug_dropped;
static uint32_t debug_sequence;

/* Producer runs in the algorithm callback. Main copies one row at a time. */
void wearable_ppg_debug_push(const wearable_ppg_sample_t *sample, uint8_t complete,
                             ppg_metrics_t metrics)
{
    uint32_t sequence=debug_sequence++;
    if(debug_used==PPG_DEBUG_CAPACITY) {
        ++debug_dropped;
        return;
    }
    ppg_debug[debug_write]=(ppg_debug_row){*sample, sequence, metrics.bpm, complete, metrics.bpm_valid};
    debug_write=(uint16_t)((debug_write+1u)%PPG_DEBUG_CAPACITY);
    ++debug_used;
}

void wearable_motor_init(void)
{
    wearable_motor_pin_init();
    motor_active=0; motor_start_us=motor_duration_us=0;
}
void wearable_motor_stop(void)
{
    uint32_t lock=wearable_lock();
    wearable_motor_pin_write(0); motor_active=0;
    wearable_unlock(lock);
}
uint8_t wearable_motor_start(uint32_t duration_ms)
{
    uint32_t lock;
    if(duration_ms>60000u) return 0;
    if(!duration_ms) { wearable_motor_stop(); return 1; }
    lock=wearable_lock();
    motor_start_us=wearable_now_us(); motor_duration_us=duration_ms*1000u;
    wearable_motor_pin_write(1); motor_active=1;
    wearable_unlock(lock); return 1;
}
uint8_t wearable_motor_is_active(void) { return motor_active; }
void wearable_services_init(void)
{
    wearable_stress_init();
    memset(&battery,0,sizeof(battery)); battery.calibrated=WEARABLE_BAT_CALIBRATED;
    used=head=0; log_length=log_position=0;
    status_pending=0;
    debug_read=debug_write=debug_used=0;
    debug_sequence=debug_dropped=0;
    next_battery=wearable_now_us()+500000u; next_log=wearable_now_us()+1000000u;
}
wearable_battery_t wearable_battery_get(void)
{
    wearable_battery_t b; uint32_t lock=wearable_lock();
    b=battery; wearable_unlock(lock);
    if((uint32_t)(wearable_now_us()-b.sampled_us)>=3000000u) b.valid=0;
    return b;
}
void wearable_services_tick(void)
{
    uint32_t now=wearable_now_us(),lock,sum=0;
    uint16_t raw; uint8_t i;
    lock=wearable_lock();
    now=wearable_now_us();
    if(motor_active && (uint32_t)(now-motor_start_us)>=motor_duration_us) {
        wearable_motor_pin_write(0); motor_active=0;
    }
    wearable_unlock(lock);
    if((int32_t)(now-next_battery)<0) return;
    next_battery=now+500000u;
    if(!wearable_battery_adc_read(&raw) || raw>4095u) {
        used=head=0; battery.valid=0; battery.raw=battery.mv=0;
        ++wearable_diagnostics.battery_adc_errors; return;
    }
    samples[head]=raw; head=(uint8_t)((head+1u)%4u); if(used<4u) ++used;
    for(i=0;i<used;++i) sum+=samples[i];
    battery.raw=(uint16_t)((sum+used/2u)/used);
    {
        uint64_t den=(uint64_t)used*4095u*WEARABLE_BAT_DIVIDER_DEN*1000000u;
        uint64_t num=(uint64_t)sum*WEARABLE_ADC_REFERENCE_MV*WEARABLE_BAT_DIVIDER_NUM*WEARABLE_BAT_GAIN_PPM;
        uint64_t mv=(num+den/2u)/den;
        battery.mv=(uint16_t)(mv>65535u?65535u:mv);
    }
    battery.sampled_us=now; battery.valid=1;
    ++wearable_diagnostics.battery_samples;
}
void wearable_log_service(void)
{
    uint32_t now=wearable_now_us(); uint8_t quota=32;
    wearable_stress_service();
    if((int32_t)(now-next_log)>=0) {
        next_log=now+1000000u;
        if(status_pending) ++wearable_diagnostics.log_dropped;
        status_pending=1;
    }
    if(status_pending && log_position==log_length) {
            wearable_replay_result replay=wearable_replay_step();
            wearable_stress_status stress=wearable_stress_get();
            wearable_snapshot_t s; wearable_battery_t b=wearable_battery_get();
            wearable_i2c_stats_t bus=wearable_i2c_stats_get();
            uint32_t lock=wearable_lock(); int n;
            s=wearable_latest; wearable_unlock(lock);
            n=snprintf(log_buffer,sizeof(log_buffer),
                "MPU=%s MAX=%s GSR=%s GSR_ADC=%u BAT_ADC=%u BAT_MV=%u BAT_VALID=%u CAL=%s MOTOR=%s LOG_DROP=%lu CHIP=%s MPU_ADDR=%02X ID68=%02X/E%u ID69=%02X/E%u STEP=%u BUS=%u I2C_US=%lu MAX_US=%lu FAIL=%02X/%02X/E%u/%lu TO=%lu REPLAY=%u/16 ERR=%u FB=%u TRIG=%u PPG_DROP=%lu ISR_US=%lu LIVE=%s REST4=%u/480 TOK=%u/32 EDA_MILLI_US=%u XTR=%u SV=%u EXP_SCORE=%u EVAL=%lu INFER_US=%lu\r\n",
                s.mpu_ready?(s.mpu_step==12?"PAUSED":(s.mpu_step==10?"WARMUP":(s.imu_valid?"READY":"FAULT"))):"INIT/FAULT",
                s.max_ready?(s.ppg_valid && (uint32_t)(now-s.ppg_us)<1000000u?"READY":"NO_DATA"):"INIT/FAULT",
                s.gsr_valid?"READY":"INVALID",(unsigned)s.gsr,(unsigned)b.raw,(unsigned)b.mv,(unsigned)b.valid,
                b.calibrated?"CONFIRMED":"UNCALIBRATED",motor_active?"ON":"OFF",
                (unsigned long)wearable_diagnostics.log_dropped,
                s.mpu_kind==0x70?"MPU6500":(s.mpu_kind==0x68?"MPU6050":"UNKNOWN"),
                (unsigned)s.mpu_addr,(unsigned)s.mpu_id68,(unsigned)s.mpu_err68,
                (unsigned)s.mpu_id69,(unsigned)s.mpu_err69,(unsigned)s.mpu_step,(unsigned)s.mpu_bus_error,
                (unsigned long)bus.last_us,(unsigned long)bus.max_us,
                (unsigned)bus.fault_addr,(unsigned)bus.fault_reg,(unsigned)bus.fault_error,
                (unsigned long)bus.fault_us,(unsigned long)bus.timeouts,replay.cases,replay.failures,replay.feedback,replay.triggers,
                (unsigned long)debug_dropped,(unsigned long)wearable_diagnostics.combined_max_us,
                stress.state,stress.baseline_samples,stress.tokens,stress.eda_milli_us,stress.extrapolated,
                stress.score_valid,stress.score_milli,(unsigned long)stress.evaluations,(unsigned long)stress.inference_us);
            log_length=(uint16_t)(n<0?0:(n>=(int)sizeof(log_buffer)?sizeof(log_buffer)-1u:(unsigned)n));
            log_position=0;
            status_pending=0;
    }
    if(log_position==log_length && debug_used) {
        ppg_debug_row row;
        int n;
        uint32_t lock=wearable_lock();
        row=ppg_debug[debug_read];
        debug_read=(uint16_t)((debug_read+1u)%PPG_DEBUG_CAPACITY);
        --debug_used;
        wearable_unlock(lock);
        n=snprintf(log_buffer,sizeof(log_buffer),"PPG,%lu,%lu,%lu,%lu,%u,%u,%u\r\n",
                   (unsigned long)row.sequence,(unsigned long)row.sample.us,
                   (unsigned long)row.sample.red,(unsigned long)row.sample.ir,
                   (unsigned)row.complete,(unsigned)(row.complete && row.valid),
                   (unsigned)(row.complete && row.valid ? row.bpm : 0u));
        log_position=0;
        log_length=(uint16_t)(n>0 && n<(int)sizeof(log_buffer) ? n : 0);
    }
    while(quota-- && log_position<log_length) {
        if(!wearable_debug_tx_byte((uint8_t)log_buffer[log_position])) return;
        ++log_position;
    }
}
