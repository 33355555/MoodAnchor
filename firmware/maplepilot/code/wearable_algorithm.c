#include "wearable_internal.h"
static uint32_t seen_epoch,last_sample;
static uint8_t have_sample;
static uint16_t window_samples;
static void reset_window(void)
{
    ppg_metrics_reset();
    window_samples=0;
}
void wearable_algorithm_init(void)
{
    reset_window(); seen_epoch=wearable_ppg_epoch(); have_sample=0; last_sample=0;
}
void wearable_algorithm_tick(void)
{
    uint32_t start=wearable_now_us(),duration,combined;
    wearable_ppg_sample_t sample;
    uint8_t i;
    ++wearable_diagnostics.algorithm_calls;
    if(seen_epoch!=wearable_ppg_epoch()) {
        reset_window(); have_sample=0; seen_epoch=wearable_ppg_epoch();
    }
    if(have_sample && (uint32_t)(start-last_sample)>=1000000u) {
        reset_window(); have_sample=0;
    }
    for(i=0;i<4u && wearable_ppg_pop(&sample);++i) {
        if((uint32_t)(start-sample.us)>=1000000u) {
            reset_window(); have_sample=0; continue;
        }
        if(have_sample && (uint32_t)(sample.us-last_sample)>=1000000u) reset_window();
        ppg_metrics_add(sample.red,sample.ir); last_sample=sample.us; have_sample=1;
        if(++window_samples==PPG_WINDOW_SAMPLES) {
            window_samples=0;
        }
        wearable_ppg_debug_push(&sample, window_samples==0, ppg_metrics_get());
    }
    wearable_latest.metrics=ppg_metrics_get();
    duration=wearable_now_us()-start;
    if(duration>wearable_diagnostics.algorithm_max_us) wearable_diagnostics.algorithm_max_us=duration;
    if(duration>=5000u) ++wearable_diagnostics.algorithm_overruns;
    combined=duration+wearable_acquisition_last_duration();
    if(combined>wearable_diagnostics.combined_max_us) wearable_diagnostics.combined_max_us=combined;
    if(combined>=5000u) ++wearable_diagnostics.combined_overruns;
}
