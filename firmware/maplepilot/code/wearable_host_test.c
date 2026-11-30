#include "wearable_replay.h"
#include "wearable_stress.h"
/* Host-only deterministic HAL tests. Never include in the IAR target. */
#include "wearable_internal.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
void reference_add(uint32_t red,uint32_t ir);
void reference_reset(void);
ppg_metrics_t reference_get(void);
static uint32_t now_us,sample_id,imu_reads,adc_reads,fifo_reads;
static uint32_t reds[32],irs[32];
static unsigned rp,wp,count,overflow,enabled,missing,fail_bus,fail_adc,context,lock_depth;
static unsigned budget,tx_blocked,no_ppg,reference_on,metric_matches;
static unsigned char output[200000];
static unsigned mpu_accel2_writes,mpu_power2_writes;
static uint8_t mpu_fail_reg;
static uint8_t mpu_test_address=0x68,mpu_test_id=0x68;
uint8_t wearable_i2c_last_error(void) { return 1; }
wearable_i2c_stats_t wearable_i2c_stats_get(void) { wearable_i2c_stats_t s={0}; return s; }
static unsigned output_size,wire_pos,wire_length,complete_bytes;
static uint16_t battery_input=2500;
static unsigned battery_fail,battery_reads,motor_pin,debug_blocked,debug_bytes;
uint8_t wearable_battery_adc_read(uint16_t *v) { assert(context==1 && !lock_depth); ++battery_reads; *v=battery_input; return (uint8_t)!battery_fail; }
void wearable_motor_pin_init(void) { motor_pin=0; }
void wearable_motor_pin_write(uint8_t active) { motor_pin=active; }
uint8_t wearable_debug_tx_byte(uint8_t value) { (void)value; assert(context==3 && !lock_depth); if(debug_blocked)return 0; ++debug_bytes; return 1; }

uint32_t wearable_now_us(void) { return now_us; }
uint32_t wearable_lock(void) { ++lock_depth; return 0; }
void wearable_unlock(uint32_t state) { (void)state; assert(lock_depth); --lock_depth; }
void wearable_hal_init(void) { }
uint8_t wearable_tx_ready(void) { return !tx_blocked && budget>0; }
uint8_t wearable_tx_idle(void) { return !tx_blocked && wire_pos==0; }
uint8_t wearable_tx_byte(uint8_t b)
{
    assert(context==3 && !lock_depth);
    if(!wearable_tx_ready()) return 0;
    assert(output_size<sizeof(output)); output[output_size++]=b;
    if(wire_pos==0) wire_length=36;
    if(wire_pos==2) wire_length=b==1?36u:(b==2?16u:20u);
    ++wire_pos; if(wire_pos==wire_length) wire_pos=0;
    --budget; return 1;
}
uint8_t wearable_adc_read(uint16_t *v)
{
    assert(context==1 && !lock_depth); ++adc_reads;
    *v=2500; return !fail_adc;
}
uint8_t wearable_reg_write(uint8_t addr,uint8_t reg,uint8_t value)
{
    assert(context==1 && !lock_depth);
    if(missing || fail_bus) return 0;
    if((addr==0x68 || addr==0x69) && addr!=mpu_test_address) return 0;
    if(addr==mpu_test_address && reg==mpu_fail_reg) return 0;
    if(addr==mpu_test_address && reg==0x1d) { assert(value==3); ++mpu_accel2_writes; }
    if(addr==mpu_test_address && reg==0x6c) { assert(value==0); ++mpu_power2_writes; }
    if(addr==0x57 && reg==9 && value==0x40) { enabled=0; rp=wp=count=overflow=0; }
    if(addr==0x57 && reg==9 && value==3) enabled=1;
    return 1;
}
uint8_t wearable_reg_read(uint8_t addr,uint8_t reg,uint8_t *data,uint8_t n)
{
    uint32_t r,i; unsigned j;
    assert(context==1 && !lock_depth);
    if(missing || fail_bus) return 0;
    if((addr==0x68 || addr==0x69) && addr!=mpu_test_address) return 0;
    memset(data,0,n);
    if(addr==mpu_test_address && reg==0x75) data[0]=mpu_test_id;
    else if(addr==0x57 && reg==0xff) data[0]=0x15;
    else if(addr==mpu_test_address && reg==0x3b) { ++imu_reads; for(j=0;j<n;++j)data[j]=(uint8_t)(j+1); }
    else if(addr==0x57 && reg==4) { data[0]=(uint8_t)wp; data[1]=(uint8_t)overflow; data[2]=(uint8_t)rp; }
    else if(addr==0x57 && reg==7) {
        assert(count && ++fifo_reads<=4); r=reds[rp]; i=irs[rp]; rp=(rp+1)%32; --count;
        data[0]=(uint8_t)(r>>16); data[1]=(uint8_t)(r>>8); data[2]=(uint8_t)r;
        data[3]=(uint8_t)(i>>16); data[4]=(uint8_t)(i>>8); data[5]=(uint8_t)i;
        if(reference_on) reference_add(r,i);
    } else assert(0);
    return 1;
}
static void enqueue(void)
{
    double wave=sin(6.283185307179586*(double)sample_id/80.0);
    if(count==31) { overflow=1; return; }
    reds[wp]=(uint32_t)(18000+900*wave); irs[wp]=(uint32_t)(20000+1500*wave);
    wp=(wp+1)%32; ++count; ++sample_id;
}
static void reset(uint32_t start)
{
    now_us=start; sample_id=imu_reads=adc_reads=fifo_reads=0;
    rp=wp=count=overflow=enabled=missing=fail_bus=fail_adc=lock_depth=0;
    tx_blocked=no_ppg=reference_on=metric_matches=output_size=0;
    wire_pos=wire_length=complete_bytes=0;
    battery_reads=battery_fail=debug_blocked=debug_bytes=0; battery_input=2500;
    mpu_test_address=0x68; mpu_test_id=0x68;
    mpu_accel2_writes=mpu_power2_writes=0; mpu_fail_reg=0;
    context=0; wearable_motor_init(); wearable_stream_init(); reference_reset();
}
static void step(unsigned tick,unsigned algorithm)
{
    now_us+=5000u;
    if(enabled && !no_ppg && tick%2==0) enqueue();
    fifo_reads=0; context=1; wearable_acquisition_tick();
    if(algorithm) { context=2; wearable_algorithm_tick(); }
    if(reference_on && algorithm) {
        ppg_metrics_t a=reference_get(),b=wearable_latest.metrics;
        if (wearable_diagnostics.ppg_samples>=500u) {
            assert(a.bpm==b.bpm && a.spo2_percent==b.spo2_percent && a.bpm_valid==b.bpm_valid && a.spo2_valid==b.spo2_valid);
        } else assert(!b.bpm_valid && !b.spo2_valid);
        ++metric_matches;
    }
    context=3; budget=(tick%5u==0u?4u:5u); wearable_stream_service(); wearable_log_service(); context=0;
}
static void run(unsigned n,unsigned algorithm) { unsigned i; for(i=0;i<n;++i) step(i,algorithm); }
static void verify_frames(void)
{
    unsigned at=0,i,j; uint16_t seq[3]={0,0,0};
    complete_bytes=0;
    while(at+3<=output_size) {
        unsigned kind=output[at+2]-1u, size=kind==0?36u:(kind==1?16u:20u);
        uint16_t crc=0xffffu;
        assert(kind<3 && output[at]==0xa5 && output[at+1]==0x5a);
        if(at+size>output_size) break;
        assert((output[at+4]|output[at+5]<<8)==seq[kind]++);
        for(i=0;i<size-2;++i) { crc^=output[at+i]; for(j=0;j<8;++j)crc=(uint16_t)((crc>>1)^((crc&1)?0xa001:0)); }
        assert(crc==(output[at+size-2]|output[at+size-1]<<8));
        at+=size; complete_bytes=at;
    }
}
static void test_pulse_filter(void)
{
    const unsigned targets[]={50,75,120,160,75,0,60,75,95,100,180,195};
    unsigned scenario,i;
    for(scenario=0;scenario<sizeof(targets)/sizeof(targets[0]);scenario++) {
        unsigned good=0,old_good=0,valid=0,seed=12345;
        ppg_metrics_reset(); reference_reset();
        for(i=0;i<10500;i++) {
            double phase=6.28318530718*i*targets[scenario]/6000.0;
            double signal=1000*sin(phase);
            unsigned ir;
            seed=1664525u*seed+1013904223u;
            if(scenario==4) signal+=1800*sin(0.012*i)+700*sin(0.68*i);
            if(scenario==5) signal=(double)(seed>>16)/8-4000;
            if(scenario>=6 && scenario<=9) signal+=6000*sin(2*phase+0.4);
            ir=(unsigned)(57000+signal);
            ppg_metrics_add(ir+10000,ir); reference_add(ir+10000,ir);
            if(i%500==499) {
                ppg_metrics_t n=ppg_metrics_get(),o=reference_get();
                valid+=n.bpm_valid;
                good+=n.bpm_valid && abs((int)n.bpm-(int)targets[scenario])<=3;
                old_good+=o.bpm_valid && abs((int)o.bpm-(int)targets[scenario])<=3;
            }
        }
        printf("case %u BPM %u: within 3 BPM old=%u new=%u /21, new valid=%u\n",scenario,targets[scenario],old_good,good,valid);
        fflush(stdout); if(targets[scenario]) assert(good>=19);
        else assert(valid==0);
    }
}

static void test_stress_live(const char *capture_file)
{
    wearable_stress_status s;
    reset(UINT32_MAX-100000u);
    for(unsigned i=0;i<(120u+36u+5u)*20u;++i) {
        now_us+=50000u;
        wearable_latest.gsr=350u+(i/5u)%12u;
        wearable_latest.gsr_valid=1;
        wearable_latest.gsr_us=now_us;
        wearable_stress_service();
        wearable_stress_service(); /* The same ADC sample must not be counted twice. */
        s=wearable_stress_get();
        if(i+1u<120u*20u) assert(s.baseline_samples==(i+1u)/5u);
        if(i+1u<(120u+36u)*20u) assert(!s.score_valid && !s.evaluations);
    }
    assert(s.baseline_samples==480 && s.tokens==32 && s.extrapolated);
    assert(s.eda_milli_us>5500 && s.eda_milli_us<5900 && s.score_valid && s.evaluations==2);
    context=3;
    for(unsigned i=0;i<4u;++i) { budget=36; wearable_stream_service(); }
    now_us+=1000000u;
    wearable_stress_service();
    s=wearable_stress_get();
    assert(!s.score_valid && s.tokens==0 && s.baseline_samples==480);
    wearable_latest.gsr=2567;
    wearable_latest.gsr_us=now_us;
    wearable_stress_service();
    assert(!wearable_stress_get().score_valid);
    for(unsigned i=0;i<4u;++i) { budget=36; wearable_stream_service(); }
    verify_frames();
    if(capture_file) {
        FILE *file=fopen(capture_file,"wb");
        assert(file && fwrite(output,1,complete_bytes,file)==complete_bytes);
        fclose(file);
    }
    puts("live GSR: downsample, 120 s baseline, 36 s window, 5 s cadence, extrapolation, gap and wrap passed");
}

int main(int argc,char **argv)
{
    unsigned before,i; uint32_t epoch;
    FILE *f;
    wearable_battery_t bat;
    _set_abort_behavior(0, _WRITE_ABORT_MSG | _CALL_REPORTFAULT);
    test_stress_live(argc>2?argv[2]:NULL);
    /* One complete good block, then one contact-loss block. */
    ppg_metrics_reset();
    for(i=0;i<1000;i++) {
        unsigned ir=i<500 ? (unsigned)(50000+1500*sin(6.28318530718*i/80)) : 0;
        ppg_metrics_add(ir+10000,ir);
        assert(ppg_metrics_get().bpm_valid==(i>=499 && i<999));
        assert(ppg_metrics_get().spo2_valid==(i>=499 && i<999));
    }
    {
        wearable_replay_result r;
        for(i=0;i<16;i++) r=wearable_replay_step();
        assert(r.cases==16 && r.failures==0 && r.feedback==6 && r.triggers==1);
        printf("stress replay: 16 cases, max error %.8f, feedback 6, triggers 1\n",(double)r.max_error);
    }
    test_pulse_filter();
    assert(wearable_pause_imu_burst==0);
    wearable_pause_imu_burst=1;
    reset(0); mpu_test_id=0x70; run(4000,1);
    assert(wearable_latest.mpu_ready && wearable_latest.mpu_step==12 && imu_reads==0);
    assert(mpu_accel2_writes==1 && mpu_power2_writes==1 && !wearable_latest.imu_valid);
    assert(wearable_diagnostics.ppg_samples>=1995 && wearable_latest.metrics.bpm_valid);
    puts("PPG control: MPU6500 configured, zero IMU bursts, PPG and BPM valid");
    wearable_pause_imu_burst=0;
    reset(0); reference_on=1; run(4000,1);
    assert(imu_reads==2000 && adc_reads==400 && battery_reads==40);
    assert(wearable_diagnostics.ppg_samples>=1995 && wearable_diagnostics.ppg_samples<=2000);
    assert(wearable_diagnostics.frames_started==400 && metric_matches==4000);
    assert(wearable_latest.metrics.bpm_valid && wearable_latest.metrics.bpm==75);
    verify_frames();
    if(argc>1) { f=fopen(argv[1],"wb"); assert(f); fwrite(output,1,complete_bytes,f); fclose(f); }
    printf("normal: 4000 dual ticks, 2000 IMU, 400 ADC, 400 frames, 4000 cadence/reference checks\n");

    reset(0); run(1100,1); assert(wearable_latest.metrics.bpm_valid);
    no_ppg=1; run(220,1); assert(!wearable_latest.metrics.bpm_valid && !wearable_latest.metrics.spo2_valid);
    no_ppg=0; run(1100,1); assert(wearable_latest.metrics.bpm_valid);
    puts("empty FIFO / stale PPG / recovery: pass");

    reset(0); run(1000,1); overflow=1; step(0,1);
    assert(wearable_diagnostics.fifo_overflows==1 && !wearable_latest.metrics.bpm_valid);
    run(1300,1); assert(wearable_latest.metrics.bpm_valid);
    epoch=wearable_ppg_epoch(); run(150,0);
    assert(wearable_diagnostics.queue_overflows>0 && wearable_ppg_epoch()>epoch);
    context=2; wearable_algorithm_tick(); assert(!wearable_latest.metrics.bpm_valid);
    puts("FIFO and software queue overflow / reset: pass");

    reset(0); missing=1; run(500,1);
    assert(wearable_diagnostics.ppg_samples==0 && !wearable_latest.imu_valid);
    missing=0; run(1400,1); assert(wearable_latest.metrics.bpm_valid);
    fail_bus=1; step(0,1); assert(!wearable_latest.metrics.bpm_valid && !wearable_latest.imu_valid);
    fail_bus=0; run(1400,1); assert(wearable_latest.metrics.bpm_valid);
    fail_adc=1; run(20,1); assert(!wearable_latest.gsr_valid && wearable_diagnostics.adc_errors>0);
    puts("missing sensors / bus failure / ADC failure / reconnect: pass");

    reset(0); run(200,1); before=output_size; tx_blocked=1; run(2000,1);
    assert(output_size==before && wearable_diagnostics.acquisition_calls==2200);
    tx_blocked=0; run(100,1); verify_frames();
    /* Partial frame remains immutable across a long stall. */
    reset(0); step(0,1); assert(output_size==4); tx_blocked=1; run(1000,1);
    assert(output_size==4); tx_blocked=0; run(100,1); verify_frames();
    puts("TX full / partial frame stall / bounded latest-only recovery: pass");

    reset(0xffff0000u); run(1400,1); verify_frames(); assert(wearable_latest.metrics.bpm_valid);
    now_us+=20000; step(0,1); assert(wearable_diagnostics.missed_acquisition_ticks>=4);
    assert(!wearable_latest.metrics.bpm_valid);
    puts("32-bit time wrap / missed tick discontinuity: pass");

    reset(0); run(20,1); no_ppg=1; for(i=0;i<12;++i)enqueue();
    before=wearable_diagnostics.ppg_samples; step(0,1);
    assert(wearable_diagnostics.ppg_samples-before==4 && count==8);
    assert((uint32_t)(now_us-wearable_latest.ppg_us)>=80000);
    step(1,1); step(2,1); assert(count==0);
    puts("FIFO backlog quota/order/sample age: pass");
    reset(0); bat=wearable_battery_get(); assert(!bat.valid && !bat.calibrated);
    battery_input=1000; run(100,1); bat=wearable_battery_get(); assert(bat.raw==1000 && bat.mv==1612 && bat.valid);
    battery_input=3000; run(100,1); bat=wearable_battery_get(); assert(bat.raw==2000 && bat.mv==3223);
    battery_input=2000; run(200,1); bat=wearable_battery_get(); assert(bat.raw==2000);
    battery_input=4000; run(100,1); bat=wearable_battery_get(); assert(bat.raw==2750);
    battery_fail=1; run(100,1); bat=wearable_battery_get(); assert(!bat.valid && wearable_diagnostics.battery_adc_errors==1);
    battery_fail=0; battery_input=4095; run(100,1); bat=wearable_battery_get(); assert(bat.raw==4095 && bat.mv==6600);
    battery_input=0; battery_fail=1; run(100,1); battery_fail=0; run(100,1);
    bat=wearable_battery_get(); assert(bat.valid && bat.raw==0 && bat.mv==0);
    now_us+=3000000u; bat=wearable_battery_get(); assert(!bat.valid);
    puts("battery: startup / exact integer conversion / moving mean / failed ADC reset / rails / expiry: pass");

    reset(0); assert(!motor_pin && !wearable_motor_is_active());
    assert(wearable_motor_start(10)); run(1,1); assert(motor_pin); run(1,1); assert(!motor_pin);
    assert(wearable_motor_start(10)); run(1,1); assert(wearable_motor_start(20)); run(3,1); assert(motor_pin); run(1,1); assert(!motor_pin);
    assert(wearable_motor_start(60000)); assert(!wearable_motor_start(60001) && motor_pin);
    wearable_motor_stop(); assert(!motor_pin); assert(wearable_motor_start(1)); assert(wearable_motor_start(0) && !motor_pin);
    reset(0xfffff000u); assert(wearable_motor_start(10)); run(1,1); assert(motor_pin); run(1,1); assert(!motor_pin);
    assert(lock_depth==0);
    puts("motor: default OFF / deadline / restart / stop / invalid duration / time wrap: pass");

    reset(0); debug_blocked=1; run(2000,1);
    assert(wearable_diagnostics.log_dropped>=8 && debug_bytes==0);
    assert(imu_reads==1000 && wearable_diagnostics.frames_started>=199 && wearable_diagnostics.battery_frames>=8);
    debug_blocked=0; run(220,1); assert(debug_bytes>0); verify_frames();
    puts("UART0 blocked / bounded log dropping / BLE and acquisition independent: pass");
    reset(0); mpu_test_address=0x69; run(20,1);
    assert(wearable_latest.mpu_addr==0x69 && wearable_latest.imu_valid);
    reset(0); mpu_test_id=0x71; run(20,1);
    assert(!wearable_latest.imu_valid && wearable_latest.mpu_step==2);
    reset(0); missing=1; run(20,1);
    assert(!wearable_latest.imu_valid && wearable_latest.mpu_step==1);
    puts("MPU alternate address / reject wrong identity / missing-device diagnostics: pass");
    reset(0); run(20,1); assert(mpu_accel2_writes==0 && mpu_power2_writes==0);
    reset(0); mpu_test_id=0x70; run(20,1);
    assert(wearable_latest.mpu_kind==0x70 && !wearable_latest.imu_valid && imu_reads==0);
    assert(mpu_accel2_writes==1 && mpu_power2_writes==1);
    run(10,1); assert(wearable_latest.imu_valid && wearable_latest.mpu_step==0 && imu_reads==5);
    reset(0); mpu_test_id=0x70; mpu_test_address=0x69; run(30,1);
    assert(wearable_latest.imu_valid && wearable_latest.mpu_addr==0x69);
    reset(0); mpu_test_id=0x70; mpu_fail_reg=0x1d;run(30,1);
    assert(!wearable_latest.imu_valid && wearable_latest.mpu_step==9);
    reset(0); mpu_test_id=0x70; mpu_fail_reg=0x6c;run(30,1);
    assert(!wearable_latest.imu_valid && wearable_latest.mpu_step==11);
    puts("MPU6500 profile / both addresses / warm-up / register failures / MPU6050 unchanged: pass");
    puts("ALL HOST TESTS PASSED"); return 0;
}
