#include "wearable_internal.h"
#include <string.h>
static uint8_t mpu_address=0x68u;
/* Diagnostic A/B build: 1 skips only the periodic 0x3B transaction. */
volatile uint8_t wearable_pause_imu_burst=0u;
static uint32_t mpu_valid_after;
#define MAX 0x57u
#define CAPACITY 64u
static wearable_ppg_sample_t queue[CAPACITY];
static uint16_t rd,wr,used;
static uint32_t epoch,mpu_probe,max_probe,reset_until,last_tick,acquisition_last_us;
static uint8_t tick,mpu_ready,max_state,mpu_errors,have_tick;
wearable_snapshot_t wearable_latest;
volatile wearable_diagnostics_t wearable_diagnostics;
static uint8_t due(uint32_t now,uint32_t deadline) { return (int32_t)(now-deadline)>=0; }
static void gap(void)
{
    rd=wr=used=0; ++epoch;
    wearable_latest.ppg_valid=0;
    memset(&wearable_latest.metrics,0,sizeof(wearable_latest.metrics));
}
uint32_t wearable_ppg_epoch(void) { return epoch; }
uint8_t wearable_ppg_pop(wearable_ppg_sample_t *value)
{
    if(!used) return 0;
    *value=queue[rd]; rd=(uint16_t)((rd+1u)%CAPACITY); --used; return 1;
}
static void push(uint32_t red,uint32_t ir,uint32_t us)
{
    if(used==CAPACITY) {
        ++wearable_diagnostics.queue_overflows;
        ++wearable_latest.discontinuities; gap();
    }
    queue[wr].red=red; queue[wr].ir=ir; queue[wr].us=us;
    wr=(uint16_t)((wr+1u)%CAPACITY); ++used;
    wearable_latest.red=red; wearable_latest.ir=ir;
    wearable_latest.ppg_us=us; wearable_latest.ppg_valid=1;
    ++wearable_diagnostics.ppg_samples;
}
static uint8_t mpu_setup(void)
{
    static const uint8_t reg[]={0x6b,0x1a,0x19,0x1b,0x1c};
    static const uint8_t value[]={1,3,9,0,0};
    uint8_t ok68,ok69,i;
    wearable_latest.mpu_kind=0;
    wearable_latest.mpu_addr=0;
    wearable_latest.mpu_id68=wearable_latest.mpu_id69=0xff;
    wearable_latest.mpu_step=1; /* WHO_AM_I read */
    ok68=wearable_reg_read(0x68,0x75,&wearable_latest.mpu_id68,1);
    wearable_latest.mpu_err68=wearable_i2c_last_error();
    ok69=wearable_reg_read(0x69,0x75,&wearable_latest.mpu_id69,1);
    wearable_latest.mpu_err69=wearable_i2c_last_error();
    if(ok68 && (wearable_latest.mpu_id68==0x68 || wearable_latest.mpu_id68==0x70)) mpu_address=0x68;
    else if(ok69 && (wearable_latest.mpu_id69==0x68 || wearable_latest.mpu_id69==0x70)) mpu_address=0x69;
    else {
        wearable_latest.mpu_step=(uint8_t)(ok68 || ok69?2:1); /* ID mismatch vs no read */
        wearable_latest.mpu_bus_error=wearable_latest.mpu_err68;
        return 0;
    }
    wearable_latest.mpu_addr=mpu_address;
    wearable_latest.mpu_kind=mpu_address==0x68?wearable_latest.mpu_id68:wearable_latest.mpu_id69;
    for(i=0;i<5;++i) {
        wearable_latest.mpu_step=(uint8_t)(3u+i); /* wake/filter/rate/gyro/accel */
        if(!wearable_reg_write(mpu_address,reg[i],value[i])) {
            wearable_latest.mpu_bus_error=wearable_i2c_last_error(); return 0;
        }
    }
    mpu_valid_after=wearable_now_us();
    if(wearable_latest.mpu_kind==0x70) {
        /* MPU6500 has an independent accelerometer DLPF register (0x1D).
           GYRO_CONFIG=0 selects +/-250 dps and enables its filtered path;
           ACCEL_CONFIG=0 selects +/-2 g. Retain the existing output scales. */
        wearable_latest.mpu_step=9;
        if(!wearable_reg_write(mpu_address,0x1d,3)) {
            wearable_latest.mpu_bus_error=wearable_i2c_last_error(); return 0;
        }
        wearable_latest.mpu_step=11;
        if(!wearable_reg_write(mpu_address,0x6c,0)) {
            wearable_latest.mpu_bus_error=wearable_i2c_last_error(); return 0;
        }
        /* Nonblocking warm-up; no sensor output is marked valid during it. */
        mpu_valid_after=wearable_now_us()+100000u;
        wearable_latest.mpu_step=10;
    } else wearable_latest.mpu_step=0;
    wearable_latest.mpu_bus_error=0;
    return 1;
}
static uint8_t max_configure(void)
{
    return wearable_reg_write(MAX,4,0) && wearable_reg_write(MAX,5,0) &&
        wearable_reg_write(MAX,6,0) && wearable_reg_write(MAX,8,0x10) &&
        wearable_reg_write(MAX,0x0a,0x27) && wearable_reg_write(MAX,0x0c,0x24) &&
        wearable_reg_write(MAX,0x0d,0x24) && wearable_reg_write(MAX,9,3);
}
static void max_restart(uint32_t now)
{
    gap(); max_state=0; max_probe=now+1000000u;
}
static void max_service(uint32_t now)
{
    uint8_t id,ptr[3],raw[6],count,n,i;
    if(max_state==0) {
        if(!due(now,max_probe)) return;
        gap();
        if(wearable_reg_read(MAX,0xff,&id,1) && id==0x15 && wearable_reg_write(MAX,9,0x40)) {
            reset_until=wearable_now_us()+10000u; max_state=1;
        } else { ++wearable_diagnostics.bus_errors; max_probe=now+1000000u; }
        return;
    }
    if(max_state==1) {
        if(!due(now,reset_until)) return;
        if(max_configure()) max_state=2;
        else { ++wearable_diagnostics.bus_errors; max_restart(now); }
        return;
    }
    if(!wearable_reg_read(MAX,4,ptr,3)) goto error;
    if(ptr[1]) {
        ++wearable_diagnostics.fifo_overflows; ++wearable_latest.discontinuities;
        max_restart(now); return;
    }
    count=(uint8_t)((ptr[0]-ptr[2])&31u); n=count>4u?4u:count;
    for(i=0;i<n;++i) {
        uint32_t red,ir;
        if(!wearable_reg_read(MAX,7,raw,6)) goto error;
        red=(((uint32_t)raw[0]<<16)|((uint32_t)raw[1]<<8)|raw[2])&0x3ffffu;
        ir=(((uint32_t)raw[3]<<16)|((uint32_t)raw[4]<<8)|raw[5])&0x3ffffu;
        /* FIFO backlog precedes this read; do not timestamp it as new. */
        push(red,ir,now-(uint32_t)(count-1u-i)*10000u);
    }
    return;
error:
    ++wearable_diagnostics.bus_errors;
    /* Partial FIFO reads may consume bytes: reset instead of splicing data. */
    max_restart(now);
}
void wearable_acquisition_init(void)
{
    memset(&wearable_latest,0,sizeof(wearable_latest));
    memset((void *)&wearable_diagnostics,0,sizeof(wearable_diagnostics));
    rd=wr=used=0; epoch=0; tick=mpu_ready=max_state=mpu_errors=have_tick=0;
    mpu_probe=max_probe=wearable_now_us(); acquisition_last_us=0;
}
void wearable_acquisition_tick(void)
{
    uint32_t now=wearable_now_us(),duration;
    uint8_t raw[14],i;
    ++wearable_diagnostics.acquisition_calls;
    wearable_services_tick();
    if(have_tick && (uint32_t)(now-last_tick)>=10000u) {
        wearable_diagnostics.missed_acquisition_ticks+=(now-last_tick)/5000u-1u; gap();
    }
    last_tick=now; have_tick=1;
    if(!mpu_ready && due(now,mpu_probe)) {
        mpu_ready=mpu_setup(); mpu_probe=now+1000000u;
        if(!mpu_ready) ++wearable_diagnostics.bus_errors;
    }
    if(wearable_pause_imu_burst && mpu_ready && due(now,mpu_valid_after)) {
        wearable_latest.imu_valid=0;
        wearable_latest.mpu_step=12; /* Identified and configured; sampling paused. */
    } else if(tick%2u==0u && mpu_ready && due(now,mpu_valid_after)) {
        if(wearable_reg_read(mpu_address,0x3b,raw,14)) {
            for(i=0;i<3;++i) {
                wearable_latest.imu[2*i]=raw[1+2*i]; wearable_latest.imu[2*i+1]=raw[2*i];
                wearable_latest.imu[6+2*i]=raw[9+2*i]; wearable_latest.imu[7+2*i]=raw[8+2*i];
            }
            wearable_latest.imu_valid=1; wearable_latest.imu_us=wearable_now_us(); mpu_errors=0;
            wearable_latest.mpu_step=wearable_latest.mpu_bus_error=0;
        } else {
            wearable_latest.imu_valid=0; ++wearable_diagnostics.bus_errors;
            wearable_latest.mpu_step=8; wearable_latest.mpu_bus_error=wearable_i2c_last_error();
            if(++mpu_errors>=20u) { mpu_ready=0; mpu_errors=0; mpu_probe=now+1000000u; }
        }
    }
    if(tick==0u) {
        wearable_latest.gsr_valid=wearable_adc_read(&wearable_latest.gsr);
        if(wearable_latest.gsr_valid) wearable_latest.gsr_us=now;
        else ++wearable_diagnostics.adc_errors;
    }
    max_service(now); tick=(uint8_t)((tick+1u)%10u);
    wearable_latest.mpu_ready=mpu_ready;
    wearable_latest.max_ready=(uint8_t)(max_state==2u);
    duration=wearable_now_us()-now; acquisition_last_us=duration;
    if(duration>wearable_diagnostics.acquisition_max_us) wearable_diagnostics.acquisition_max_us=duration;
    if(duration>=5000u) ++wearable_diagnostics.acquisition_overruns;
}
/* Same CPU IRQ serializes both PITs. Sum is work budget, not IRQ latency. */
uint32_t wearable_acquisition_last_duration(void) { return acquisition_last_us; }
