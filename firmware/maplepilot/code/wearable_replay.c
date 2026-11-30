#include "wearable_replay.h"
#include "wa_deploy.h"
#include "wa_vectors.h"
#include <math.h>

static wa_workspace workspace;
static wearable_replay_result r;

wearable_replay_result wearable_replay_step(void)
{
    unsigned index = r.cases;
    float context[4], score, error;
    wa_pair pair;
    if (index >= WA_VECTOR_COUNT) return r;
    pair = wa_infer(&workspace, vectors[index].eda, vectors[index].hr);
    score = wa_fuse(pair, vectors[index].history, vectors[index].eda, vectors[index].hr,
                    vectors[index].offset, context);
    error = fabsf(score - vectors[index].expected);
    if (!(error < 0.0003f) || (score >= WA_THRESHOLD) != (vectors[index].expected >= WA_THRESHOLD))
        ++r.failures;
    if (error > r.max_error) r.max_error = error;
    if (++r.cases < WA_VECTOR_COUNT) return r;
    wa_feedback feedback;feedback.count=0;feedback.last_second=0;
    for(unsigned i=0;i<7;++i){
        float x[4]={(float)i*4,0,0,0};
        if(wa_add_feedback(&feedback,i*60,.255f,x,0)!=(i<6)) ++r.failures;
        if(i<6 && wa_personal(&feedback,.255f,x)>=WA_THRESHOLD) ++r.failures;
    }
    r.feedback=feedback.count;
    wa_trigger trigger;
    const float center[2]={0,0}, scale[2]={1,1};
    wa_trigger_init(&trigger,center,scale);
    r.triggers=0;
    for(unsigned i=0;i<15;++i){
        float x[2]={i<4?0.f:3.f,0.f};
        r.triggers+=wa_trigger_push(&trigger,i,x,1);
    }
    if(r.triggers!=1) ++r.failures;
    return r;
}
