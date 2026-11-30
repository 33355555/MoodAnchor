#include "ppg_metrics.h"
#include <math.h>

#define RATE_HZ 100u
#define WINDOW PPG_WINDOW_SAMPLES
#define AVG_COUNT (WINDOW / 5u)
#define FILTERED_COUNT (AVG_COUNT - 2u)
#define PULSE_COUNT (FILTERED_COUNT - 20u)

static uint32_t red_ring[WINDOW];
static uint32_t ir_ring[WINDOW];

static uint16_t head;
static uint16_t filled;
static uint16_t since_calc;
static ppg_metrics_t result;

/* Refine both the position and height so a peak between sample lags
 * can compete fairly with a peak that lands on an integer lag. */
static float refine_peak(const float *score, unsigned k, float *height)
{
    float slope=score[k-1]-score[k+1];
    float shift=0.5f*slope/(score[k-1]-2*score[k]+score[k+1]);
    *height=score[k]-0.25f*slope*shift;
    return k+shift;
}

/* Decimate to 20 Hz, smooth fast ripple, then remove the local baseline. */
static uint16_t pulse_rate(uint16_t start)
{
    static float avg[AVG_COUNT], pulse[PULSE_COUNT], score[32]; /* Algorithm ISR owns scratch space. */
    float sum=0, best=0, lag=0, confidence=0;
    unsigned i,j,k;
    for(i=0;i<AVG_COUNT;i++) {
        uint32_t group=0;
        for(j=0;j<5;j++) group+=ir_ring[(start+5*i+j)%WINDOW];
        avg[i]=(float)group/5;
    }
    /* Symmetric low-pass rejects fast ripple before period estimation. */
    for(i=0;i<FILTERED_COUNT;i++) avg[i]=(avg[i]+2*avg[i+1]+avg[i+2])*0.25f;
    for(i=0;i<21;i++) sum+=avg[i];
    for(i=0;i<PULSE_COUNT;i++) {
        pulse[i]=avg[i+10]-sum/21;
        if(i+21<FILTERED_COUNT) sum+=avg[i+21]-avg[i];
    }
    /* Normalized correlation. Prefer the shortest strong local maximum
     * to avoid interpreting two beats as one. Include boundary neighbors. */
    for(k=5;k<=31;k++) {
        float a=0,b=0,c=0;
        for(i=k;i<PULSE_COUNT;i++) {
            a+=pulse[i]*pulse[i];
            b+=pulse[i-k]*pulse[i-k];
            c+=pulse[i]*pulse[i-k];
        }
        score[k]=(a>0 && b>0) ? c/sqrtf(a*b) : 0;
    }
    for(k=6;k<=30;k++) {
        if(score[k]>=score[k-1] && score[k]>score[k+1]) {
            float height;
            (void)refine_peak(score,k,&height);
            if(height>best) best=height;
        }
    }
    if(best<0.78f) return 0;
    for(k=6;k<=30;k++) {
        float height,period;
        if(score[k]<score[k-1] || score[k]<=score[k+1]) continue;
        period=refine_peak(score,k,&height);
        if(height<0.78f || height<0.90f*best) continue;
        lag=period;
        confidence=height;
        break;
    }
    if(lag==0) return 0;

    /* A waveform can have two lobes per beat. Use the longer period only
     * if it is near twice the short one AND repeats perceptibly better. */
    for(k=12;k<=30;k++) {
        float height,period;
        if(fabsf(k-2*lag)>1.3f || score[k]<score[k-1] || score[k]<=score[k+1]) continue;
        period=refine_peak(score,k,&height);
        if(fabsf(period-2*lag)<0.8f && height>=0.88f && height>confidence+0.04f) {
            lag=period;
            break;
        }
    }
    k=(unsigned)(1200.0f/lag+0.5f);
    return k>=40 && k<=200 ? (uint16_t)k : 0;
}

static void calculate(void)
{
    uint16_t i;
    uint32_t start = head;
    float mean_red = 0.0f, mean_ir = 0.0f;
    float var_red = 0.0f, var_ir = 0.0f;
    float ratio, value;

    result.bpm_valid = 0u;
    result.spo2_valid = 0u;
    result.bpm = 0u;
    result.spo2_percent = 0u;
    if (filled < WINDOW) return;

    for (i = 0; i < WINDOW; ++i) {
        uint16_t pos = (uint16_t)((start + i) % WINDOW);
        mean_red += (float)red_ring[pos];
        mean_ir += (float)ir_ring[pos];
    }
    mean_red /= WINDOW;
    mean_ir /= WINDOW;
    if (mean_red < 5000.0f || mean_ir < 5000.0f) return;

    for (i = 0; i < WINDOW; ++i) {
        uint16_t pos = (uint16_t)((start + i) % WINDOW);
        float dr = (float)red_ring[pos] - mean_red;
        float di = (float)ir_ring[pos] - mean_ir;
        var_red += dr * dr;
        var_ir += di * di;
    }
    var_red /= WINDOW;
    var_ir /= WINDOW;
    if (var_red <= 0.0f || var_ir <= 0.0f) return;
    if (sqrtf(var_ir) / mean_ir < 0.002f) return; /* no usable pulse */

    ratio = (sqrtf(var_red) / mean_red) / (sqrtf(var_ir) / mean_ir);
    if (ratio > 0.2f && ratio < 1.2f) {
        /* Approximate ratio-of-ratios curve from the bundled example.
         * Calibration against a reference oximeter is still required. */
        value = -45.060f * ratio * ratio + 30.354f * ratio + 94.845f;
        if (value > 100.0f) value = 100.0f;
        if (value >= 70.0f) {
            result.spo2_percent = (uint16_t)(value + 0.5f);
            result.spo2_valid = 1u;
        }
    }

    result.bpm=pulse_rate((uint16_t)start);
    result.bpm_valid=(result.bpm!=0u);
}

void ppg_metrics_add(uint32_t red, uint32_t ir)
{
    red_ring[head] = red;
    ir_ring[head] = ir;
    head = (uint16_t)((head + 1u) % WINDOW);
    if (filled < WINDOW) ++filled;
    if (++since_calc >= WINDOW) {
        since_calc = 0u;
        calculate();
    }
}

ppg_metrics_t ppg_metrics_get(void)
{
    return result;
}

void ppg_metrics_reset(void)
{
    head = filled = since_calc = 0u;
    result.bpm = result.spo2_percent = 0u;
    result.bpm_valid = result.spo2_valid = 0u;
}
