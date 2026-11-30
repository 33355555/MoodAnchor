/* EDA-only hardware smoke test. Inference runs on the main loop. */
#include "wearable_stress.h"
#include "wearable_internal.h"
#include "wa_deploy.h"
#include <math.h>
#include <string.h>

#define BASELINE 480u
#define WINDOW 20u
#define TOKENS 32u
#define FEATURES 7u
#define CAL_ROWS ((BASELINE-WINDOW)/4u+1u)
#define RAW_HISTORY 8u
#define ADC_OPEN 2567u
#define ADC_FIT_FLOOR 1465u
/* Small guards around the observed open and saturated bands. */
#define ADC_MIN_TRIAL 12u
#define ADC_MAX_TRIAL 2558u

static wa_workspace workspace;
static float calibration[FEATURES][CAL_ROWS], scratch[CAL_ROWS];
static float center[FEATURES], scale[FEATURES], sigma;
static float baseline_mean, baseline_m2;
static float waveform[WINDOW], raw_history[RAW_HISTORY];
static float tokens[TOKENS][14], model_input[TOKENS][14], missing_hr[36];
static unsigned adc_count, adc_sum, n_samples, n_features, token_head;
static unsigned raw_count, raw_head, raw_used, inference_countdown;
static unsigned extrapolation_tail;
static uint32_t last_stamp;
static uint8_t have_stamp, calibrated, baseline_extrapolated;
static wearable_stress_status status;

static float median(float *a, unsigned count)
{
    for(unsigned i=1;i<count;++i) {
        float value=a[i];
        unsigned j=i;
        while(j && a[j-1]>value) { a[j]=a[j-1]; --j; }
        a[j]=value;
    }
    return (a[(count-1u)/2u]+a[count/2u])*0.5f;
}

static void features(const float x[WINDOW], float f[FEATURES])
{
    float lo=x[0], hi=x[0], sum=0, power=0, dsum=0, absdiff=0, variance=0, dvariance=0;
    for(unsigned i=0;i<WINDOW;++i) {
        if(x[i]<lo) lo=x[i];
        if(x[i]>hi) hi=x[i];
        sum+=x[i];
        power+=x[i]*x[i];
        if(i) { float d=x[i]-x[i-1]; dsum+=d; absdiff+=fabsf(d); }
    }
    f[0]=sum/WINDOW;
    for(unsigned i=0;i<WINDOW;++i) {
        float z=x[i]-f[0];
        variance+=z*z;
        if(i) { float d=x[i]-x[i-1]-dsum/(WINDOW-1u); dvariance+=d*d; }
    }
    f[1]=sqrtf(variance/WINDOW);
    f[2]=hi-lo;
    f[3]=(x[WINDOW-1u]-x[0])/5.0f;
    f[4]=sqrtf(power/WINDOW);
    f[5]=absdiff/(WINDOW-1u);
    f[6]=sqrtf(dvariance/(WINDOW-1u));
}

static void clear_window(void)
{
    adc_count=adc_sum=n_samples=n_features=token_head=0;
    raw_count=raw_head=raw_used=inference_countdown=0;
    extrapolation_tail=0;
    baseline_mean=baseline_m2=0;
    status.tokens=status.score_valid=status.score_milli=status.eda_milli_us=status.extrapolated=0;
    status.state="WAIT";
    if(!calibrated) {
        status.baseline_samples=0;
        baseline_extrapolated=0;
    }
}

void wearable_stress_init(void)
{
    memset(&status,0,sizeof(status));
    calibrated=have_stamp=0;
    last_stamp=0;
    clear_window();
    for(unsigned i=0;i<36;++i) missing_hr[i]=NAN;
}

static void accept_eda(float value)
{
    float f[FEATURES];
    if(!calibrated) {
        float delta=value-baseline_mean;
        ++status.baseline_samples;
        baseline_mean+=delta/status.baseline_samples;
        baseline_m2+=delta*(value-baseline_mean);
        status.state="CAL";
    } else {
        float raw=value;
        status.state=status.score_valid?"SCORE":"WARM";
        if(raw_used==RAW_HISTORY) {
            float past;
            memcpy(scratch,raw_history,sizeof(raw_history));
            past=median(scratch,RAW_HISTORY);
            for(unsigned i=0;i<RAW_HISTORY;++i) scratch[i]=fabsf(raw_history[i]-past);
            if(fabsf(value-past)>fmaxf(8.8956f*median(scratch,RAW_HISTORY),sigma)) value=past;
        } else ++raw_used;
        raw_history[raw_head]=raw;
        raw_head=(raw_head+1u)%RAW_HISTORY;
    }
    waveform[raw_count%WINDOW]=value;
    raw_count=(raw_count+1u)%WINDOW;
    if(n_samples<WINDOW) ++n_samples;
    else n_samples=WINDOW+((n_samples-WINDOW+1u)%4u);
    if(!calibrated) {
        if(status.baseline_samples<WINDOW || (status.baseline_samples-WINDOW)%4u) return;
    } else if(n_samples!=WINDOW) return;

    /* Chronological five-second window. */
    for(unsigned i=0;i<WINDOW;++i) scratch[i]=waveform[(raw_count+i)%WINDOW];
    features(scratch,f);
    if(!calibrated) {
        for(unsigned j=0;j<FEATURES;++j) calibration[j][n_features]=f[j];
        if(++n_features<CAL_ROWS) return;
        for(unsigned j=0;j<FEATURES;++j) {
            float average=0, m2=0;
            memcpy(scratch,calibration[j],sizeof(scratch));
            center[j]=median(scratch,CAL_ROWS);
            for(unsigned i=0;i<CAL_ROWS;++i) {
                float v=calibration[j][i];
                float d=v-average;
                average+=d/(i+1u);
                m2+=d*(v-average);
                scratch[i]=fabsf(v-center[j]);
            }
            scale[j]=1.4826f*median(scratch,CAL_ROWS);
            if(scale[j]<=1e-6f) scale[j]=sqrtf(m2/CAL_ROWS);
            if(scale[j]<=1e-6f) scale[j]=1.0f;
        }
        sigma=fmaxf(sqrtf(baseline_m2/BASELINE),1e-6f);
        calibrated=1;
        n_samples=raw_count=n_features=0;
        status.state="WARM";
        return;
    }

    for(unsigned i=0;i<FEATURES;++i) tokens[token_head][i]=(f[i]-center[i])/scale[i];
    token_head=(token_head+1u)%TOKENS;
    if(status.tokens<TOKENS && ++status.tokens<TOKENS) return;
    if(inference_countdown) { --inference_countdown; return; }
    for(unsigned i=0;i<TOKENS;++i) memcpy(model_input[i],tokens[(token_head+i)%TOKENS],sizeof(tokens[0]));
    uint32_t start=wearable_now_us();
    wa_pair score=wa_infer(&workspace,model_input,missing_hr);
    status.inference_us=wearable_now_us()-start;
    ++status.evaluations;
    status.score_valid=(score.eda>=0.0f && score.eda<=1.0f);
    status.score_milli=status.score_valid?(unsigned)(score.eda*1000.0f+0.5f):0u;
    status.score_us=last_stamp;
    status.score_extrapolated=(baseline_extrapolated || extrapolation_tail);
    status.state=status.score_valid?"SCORE":"WARM";
    inference_countdown=4;
}

void wearable_stress_service(void)
{
    uint32_t now, stamp, lock=wearable_lock();
    uint16_t adc=wearable_latest.gsr;
    uint8_t valid=wearable_latest.gsr_valid;
    stamp=wearable_latest.gsr_us;
    now=wearable_now_us();
    wearable_unlock(lock);
    if(!valid || now-stamp>=100000u || adc<ADC_MIN_TRIAL || adc>ADC_MAX_TRIAL) {
        if(have_stamp) clear_window();
        have_stamp=0;
        return;
    }
    if(have_stamp && stamp==last_stamp) return;
    if(have_stamp && (stamp-last_stamp<35000u || stamp-last_stamp>75000u)) clear_window();
    last_stamp=stamp;
    have_stamp=1;
    adc_sum+=adc;
    if(++adc_count==5u) {
        float average=(float)adc_sum/5.0f;
        float eda=6.16603538f*(ADC_OPEN-average)/(average+2048.0f);
        status.eda_milli_us=(unsigned)(eda*1000.0f+0.5f);
        status.extrapolated=average<ADC_FIT_FLOOR;
        if(!calibrated && status.extrapolated) baseline_extrapolated=1;
        /* Four Hz: 36 s feature window plus 2 s causal filter history. */
        if(calibrated && status.extrapolated) extrapolation_tail=152u;
        else if(extrapolation_tail) --extrapolation_tail;
        adc_sum=adc_count=0;
        accept_eda(eda);
    }
}

wearable_stress_status wearable_stress_get(void) { return status; }
