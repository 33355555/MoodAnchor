#include "wa_deploy.h"
#include "wa_vectors.h"

/* Read these words from SRAM with the debugger when state == 0x5741444e. */
__attribute__((section(".result"),used)) volatile struct {
    uint32_t state, cases, failures, max_cycles, feedback_count, trigger_count;
    float max_error;
} wa_result;

static wa_workspace work;

void wa_start(void)
{
    __asm volatile("cpsid i" ::: "memory");
    volatile uint32_t *cpacr=(volatile uint32_t *)0xe000ed88u;
    volatile uint32_t *demcr=(volatile uint32_t *)0xe000edfcu;
    volatile uint32_t *dwt=(volatile uint32_t *)0xe0001000u;
    *cpacr |= (15u<<20);
    __asm volatile("dsb\nisb" ::: "memory");
    *demcr |= 1u<<24;
    dwt[1]=0; dwt[0]|=1;
    wa_result.state=0x5741524eu;
    wa_result.cases=0;wa_result.failures=0;wa_result.max_cycles=0;wa_result.max_error=0;
    for(unsigned i=0;i<WA_VECTOR_COUNT;++i){
        float context[4];
        uint32_t before=dwt[1];
        wa_pair p=wa_infer(&work, vectors[i].eda, vectors[i].hr);
        float value=wa_fuse(p,vectors[i].history,vectors[i].eda,vectors[i].hr,vectors[i].offset,context);
        uint32_t elapsed=dwt[1]-before;
        float err=value-vectors[i].expected;if(err<0)err=-err;
        if(!(err<.0003f) || (value>=WA_THRESHOLD)!=(vectors[i].expected>=WA_THRESHOLD)) ++wa_result.failures;
        if(err>wa_result.max_error)wa_result.max_error=err;
        if(elapsed>wa_result.max_cycles)wa_result.max_cycles=elapsed;
        ++wa_result.cases;
    }
    wa_feedback feedback;feedback.count=0;feedback.last_second=0;
    for(unsigned i=0;i<7;++i){
        float x[4]={(float)i*4,0,0,0};
        if(wa_add_feedback(&feedback,i*60,.255f,x,0)!=(i<6)) ++wa_result.failures;
        if(i<6 && wa_personal(&feedback,.255f,x)>=WA_THRESHOLD) ++wa_result.failures;
    }
    wa_result.feedback_count=feedback.count;
    wa_trigger trigger;
    const float center[2]={0,0}, scale[2]={1,1};
    wa_trigger_init(&trigger,center,scale);
    wa_result.trigger_count=0;
    for(unsigned i=0;i<15;++i){
        float x[2]={i<4?0.f:3.f,0.f};
        wa_result.trigger_count+=wa_trigger_push(&trigger,i,x,1);
    }
    if(wa_result.trigger_count!=1) ++wa_result.failures;
    wa_result.state=0x5741444eu;
    for(;;) __asm volatile("nop");
}
