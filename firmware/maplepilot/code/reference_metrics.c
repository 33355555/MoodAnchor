#include "ppg_metrics.h"
#include <math.h>

#define WINDOW 400u
#define RATE_HZ 100u

static uint32_t red_ring[WINDOW];
static uint32_t ir_ring[WINDOW];
static float smooth[WINDOW];
static uint16_t head;
static uint16_t filled;
static uint16_t since_calc;
static ppg_metrics_t result;

static void calculate(void)
{
    uint16_t i, peaks[16], n_peaks = 0;
    uint32_t start = head;
    float mean_red = 0.0f, mean_ir = 0.0f;
    float var_red = 0.0f, var_ir = 0.0f;
    float ratio, value, threshold;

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

    /* Five point smoothing, then local maxima separated by >= 0.3 s. */
    for (i = 2; i < WINDOW - 2u; ++i) {
        uint16_t j;
        float sum = 0.0f;
        for (j = i - 2u; j <= i + 2u; ++j)
            sum += (float)ir_ring[(start + j) % WINDOW];
        smooth[i] = sum * 0.2f;
    }
    threshold = mean_ir + 0.3f * sqrtf(var_ir);
    for (i = 3; i < WINDOW - 3u; ++i) {
        if (smooth[i] > threshold && smooth[i] >= smooth[i-1u] && smooth[i] > smooth[i+1u]) {
            if (n_peaks == 0u || (uint16_t)(i - peaks[n_peaks-1u]) >= 30u) {
                if (n_peaks < 16u) peaks[n_peaks++] = i;
            }
        }
    }
    if (n_peaks >= 3u) {
        uint32_t total = 0u;
        uint16_t good = 0u;
        for (i = 1; i < n_peaks; ++i) {
            uint16_t period = (uint16_t)(peaks[i] - peaks[i-1u]);
            if (period >= 30u && period <= 150u) { total += period; ++good; }
        }
        if (good >= 2u && total != 0u) {
            uint32_t bpm = (6000u * good + total/2u) / total;
            if (bpm >= 40u && bpm <= 200u) {
                result.bpm = (uint16_t)bpm;
                result.bpm_valid = 1u;
            }
        }
    }
}

void ppg_metrics_add(uint32_t red, uint32_t ir)
{
    red_ring[head] = red;
    ir_ring[head] = ir;
    head = (uint16_t)((head + 1u) % WINDOW);
    if (filled < WINDOW) ++filled;
    if (++since_calc >= RATE_HZ) {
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
