#include "wearable_internal.h"
#include "wearable_stress.h"
#include <string.h>
static uint8_t frame[36],tx_pos,active,frame_length,frame_kind;
static uint16_t sequence,battery_sequence,stress_sequence;
static uint32_t next_output,frame_epoch,ack_epoch,next_battery,next_stress;
static void put16(uint8_t *p,uint16_t v) { p[0]=(uint8_t)v; p[1]=(uint8_t)(v>>8); }
static void put24(uint8_t *p,uint32_t v) { put16(p,(uint16_t)v); p[2]=(uint8_t)(v>>16); }
static void put32(uint8_t *p,uint32_t v) { put16(p,(uint16_t)v); put16(p+2,(uint16_t)(v>>16)); }
static uint16_t crc16(const uint8_t *data,uint8_t length)
{
    uint16_t crc=0xffffu; uint8_t i,bit;
    for(i=0;i<length;++i) { crc^=data[i]; for(bit=0;bit<8;++bit) crc=(uint16_t)((crc>>1)^((crc&1u)?0xa001u:0u)); }
    return crc;
}
void wearable_stream_init(void)
{
    wearable_hal_init(); wearable_acquisition_init(); wearable_algorithm_init(); wearable_services_init();
    sequence=battery_sequence=stress_sequence=0; tx_pos=active=0; ack_epoch=0;
    next_output=wearable_now_us();
    next_battery=next_output+1000000u;
    next_stress=next_output+500000u;
}
static void prepare(uint32_t now)
{
    wearable_snapshot_t s; uint32_t lock; uint8_t valid=0;
    lock=wearable_lock(); now=wearable_now_us(); s=wearable_latest; wearable_unlock(lock);
    memset(frame,0,sizeof(frame));
    if(s.imu_valid && (uint32_t)(now-s.imu_us)<30000u) { valid|=1u; memcpy(frame+10,s.imu,12); }
    if(s.ppg_valid && (uint32_t)(now-s.ppg_us)<50000u) { valid|=2u; put24(frame+22,s.red); put24(frame+25,s.ir); }
    if(s.gsr_valid && (uint32_t)(now-s.gsr_us)<100000u) { valid|=4u; put16(frame+28,s.gsr); }
    if(s.ppg_valid && (uint32_t)(now-s.ppg_us)<1000000u) {
        if(s.metrics.bpm_valid) { valid|=16u; put16(frame+30,s.metrics.bpm); }
        if(s.metrics.spo2_valid) { valid|=32u; put16(frame+32,s.metrics.spo2_percent); }
    }
    frame_epoch=s.discontinuities;
    frame[0]=0xa5; frame[1]=0x5a; frame[2]=1;
    frame[3]=(uint8_t)(valid | (frame_epoch!=ack_epoch?8u:0u));
    put16(frame+4,sequence); put32(frame+6,now/1000u); put16(frame+34,crc16(frame,34));
}
static void prepare_battery(void)
{
    wearable_battery_t b=wearable_battery_get();
    memset(frame,0,sizeof(frame));
    frame[0]=0xa5; frame[1]=0x5a; frame[2]=2;
    frame[3]=(uint8_t)((b.valid?1u:0u)|(b.calibrated?2u:0u));
    put16(frame+4,battery_sequence); put32(frame+6,b.sampled_us/1000u);
    if(b.valid) { put16(frame+10,b.mv); put16(frame+12,b.raw); }
    put16(frame+14,crc16(frame,14));
}
static void prepare_stress(uint32_t now)
{
    wearable_stress_status s=wearable_stress_get();
    uint8_t valid=(uint8_t)(s.score_valid && (uint32_t)(now-s.score_us)<8000000u);
    memset(frame,0,sizeof(frame));
    frame[0]=0xa5; frame[1]=0x5a; frame[2]=3;
    frame[3]=(uint8_t)((valid?1u:0u) |
        ((valid?s.score_extrapolated:s.extrapolated)?2u:0u) |
        (strcmp(s.state,"WAIT")!=0?4u:0u));
    put16(frame+4,stress_sequence);
    put32(frame+6,valid?s.score_us/1000u:0u);
    put16(frame+10,valid?(uint16_t)s.score_milli:0u);
    put16(frame+12,(uint16_t)s.baseline_samples);
    frame[14]=(uint8_t)s.tokens;
    put16(frame+16,(uint16_t)s.eda_milli_us);
    put16(frame+18,crc16(frame,18));
}
void wearable_stream_service(void)
{
    uint32_t now=wearable_now_us(); uint8_t quota=36;
    if(!active) {
        uint8_t sensor_due=(uint8_t)((int32_t)(now-next_output)>=0);
        uint8_t battery_due=(uint8_t)((int32_t)(now-next_battery)>=0);
        if(!sensor_due && !battery_due && (int32_t)(now-next_stress)<0) return;
        if(!wearable_tx_idle() || !wearable_tx_ready()) return;
        if(sensor_due) { prepare(now); frame_length=36; frame_kind=1; }
        else if(battery_due) { prepare_battery(); frame_length=16; frame_kind=2; }
        else { prepare_stress(now); frame_length=20; frame_kind=3; }
        tx_pos=0;
        if(!wearable_tx_byte(frame[0])) return;
        active=1; tx_pos=1;
        if(frame_kind==1) {
            ++sequence; ++wearable_diagnostics.frames_started;
            if(wearable_diagnostics.frames_started==1u) next_output=now+50000u;
            else next_output+=50000u;
            if((int32_t)(now-next_output)>=0) next_output=now+50000u;
        } else if(frame_kind==2) {
            ++battery_sequence; ++wearable_diagnostics.battery_frames;
            next_battery=now+1000000u;
        } else {
            ++stress_sequence;
            next_stress=now+1000000u;
        }
    }
    while(quota-- && tx_pos<frame_length) {
        if(!wearable_tx_byte(frame[tx_pos])) return;
        ++tx_pos;
    }
    if(tx_pos==frame_length) {
        active=0;
        if(frame_kind==1) ack_epoch=frame_epoch;
    }
}
