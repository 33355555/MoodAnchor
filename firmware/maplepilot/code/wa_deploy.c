#include "wa_deploy.h"

typedef struct { float value; uint16_t left, right; uint8_t feature, leaf, missing_left; } wa_node;
#include "wa_weights.h"

static float maxf(float a, float b) { return a>b?a:b; }
static float absf(float a) { return a<0?-a:a; }
static float clip(float x,float lo,float hi) { return x<lo?lo:x>hi?hi:x; }
static int valid(float x) { return x<=3.402823466e38f && x>=-3.402823466e38f; }

/* Single precision math for the freestanding replay image. Keep the same implementation on host. */
static float exponential(float x)
{
    x=clip(x,-80.,80.);
    int n=(int)(x*1.4426950409f+(x>=0 ? .5f : -.5f));
    float a=x-(float)n*.69314718056f;
    float p=1.f+a*(1.f+a*(.5f+a*(.166666667f+a*(.041666667f+a*(.008333333f+a*.001388889f)))));
    union { uint32_t bits; float value; } pow2 = { (uint32_t)(n+127)<<23 };
    return p*pow2.value;
}
static float logarithm(float x)
{
    union { float value; uint32_t bits; } v = { x };
    int n=(int)((v.bits>>23)&255u)-127;
    v.bits=(v.bits&0x7fffffu)|0x3f800000u;
    float a=(v.value-1.f)/(v.value+1.f), s=a*a;
    return (float)n*.69314718056f+2.f*a*(1.f+s*(1.f/3.f+s*(1.f/5.f+s*(1.f/7.f+s*(1.f/9.f+s/11.f)))));
}
static float root(float x)
{
    if(x<=0) return 0;
    union { float value; uint32_t bits; } guess={x};
    guess.bits=(guess.bits>>1)+0x1fc00000u;
    for(int i=0;i<5;++i) guess.value=.5f*(guess.value+x/guess.value);
    return guess.value;
}
static float asinhf_local(float x)
{
    float a=absf(x), out=logarithm(a+root(1+a*a));
    return x<0?-out:out;
}
static float sigmoid(float x) { return 1.f/(1.f+exponential(-x)); }
static float logit(float x) { x=clip(x,1e-6f,1.f-1e-6f);return logarithm(x/(1.f-x)); }

static float tcn(wa_workspace *w,const float *x,int n,int stride,const float *weights)
{
    const float *bias=weights+24*stride;
    for(int t=0;t<n;++t) for(int o=0;o<24;++o){
        float v=bias[o];
        for(int c=0;c<stride;++c){
            float a=x[t*stride+c];
            if(stride==14) a=(a-eda_mean[c])/eda_scale[c];
            v+=a*weights[o*stride+c];
        }
        w->work[0][t][o]=maxf(v,0);
    }
    weights=bias+24;
    for(int b=0;b<5;++b){
        int d=1<<b;
        float (*from)[24]=w->work[b%2],(*to)[24]=w->work[1-b%2];
        bias=weights+24*24*3;
        for(int t=0;t<n;++t) for(int o=0;o<24;++o){
            float v=bias[o];
            for(int c=0;c<24;++c) for(int k=0;k<3;++k){
                int i=t-(2-k)*d;
                if(i>=0) v+=from[i][c]*weights[(o*24+c)*3+k];
            }
            to[t][o]=from[t][o]+maxf(v,0);
        }
        weights=bias+24;
    }
    float v=weights[49]-weights[48];
    for(int c=0;c<24;++c) v+=w->work[1][n-1][c]*(weights[24+c]-weights[c]);
    return sigmoid(v);
}

wa_pair wa_infer(wa_workspace *w,const float eda[32][14],const float hr[36])
{
    wa_pair p={tcn(w,&eda[0][0],32,14,eda_weights), hr[0]};
    for(int i=0;i<36;++i) if(!valid(hr[i])) { p.hr=hr[i]; return p; }
    p.hr=tcn(w,hr,36,1,hr_weights);
    return p;
}

static float rest_vote(const wa_node *nodes, const uint16_t *starts, unsigned n, float bias,const float *x)
{
    for(unsigned t=0;t<n;++t){
        const wa_node *tree=nodes+starts[t];
        const wa_node *node=tree;
        while(!node->leaf){
            float v=x[node->feature];
            int left=valid(v)?v<=node->value:node->missing_left;
            node=tree+(left?node->left:node->right);
        }
        bias+=node->value;
    }
    return sigmoid(-bias);
}

float wa_fuse(wa_pair now,const wa_pair history[15],const float eda[32][14],
              const float hr[36],float offset,float context[4])
{
    float x[14]={now.eda,now.hr,now.eda,now.hr,0,0};
    float en=0,hn=0;
    for(int i=0;i<32;++i){
        float value=eda[i][0]; x[6]+=value;
        x[7]+=(i>=24?value:i<8?-value:0.f)/8.f;
        x[8]+=value*value; x[9]+=eda[i][1]; x[10]+=eda[i][5];
    }
    x[6]/=32; x[8]=root(x[8]/32-x[6]*x[6]); x[9]/=32; x[10]/=32;
    en=asinhf_local(x[6])/2; context[0]=en; context[1]=asinhf_local(x[7])/2;
    if(!valid(now.hr)){ context[2]=now.hr;context[3]=now.hr;return now.eda; }
    for(int i=0;i<36;++i){
        x[11]+=hr[i]; x[12]+=(i>=27?hr[i]:i<9?-hr[i]:0.f)/9.f; x[13]+=hr[i]*hr[i];
    }
    x[11]/=36; x[13]=root(x[13]/36-x[11]*x[11]);
    hn=asinhf_local(x[11]);context[2]=hn;context[3]=asinhf_local(x[12]);
    for(int i=0;i<15;++i){x[2]+=history[i].eda;x[3]+=valid(history[i].hr)?history[i].hr:now.hr;}
    x[2]/=16;x[3]/=16;x[4]=now.eda-history[0].eda;
    x[5]=valid(history[0].hr)?now.hr-history[0].hr:0;
    float g=0;
    for(int i=0;i<8;++i){
        float z=gate_bias[i]; for(int j=0;j<6;++j) z+=x[j]*gate_weights[i*6+j];
        g+=gate_out[i]*(2.f*sigmoid(2.f*z)-1.f);
    }
    float a=logit(now.eda), b=logit(now.hr);
    float base=sigmoid(a+sigmoid(g)*(b-a));
    base=maxf(0,base-V1_CAP*maxf(0,2*rest_vote(v1_nodes,v1_starts,V1_COUNT,V1_BIAS,x)-1));
    base=maxf(0,base-STAGE_CAP*maxf(0,2*rest_vote(stage_nodes,stage_starts,STAGE_COUNT,STAGE_BIAS,x)-1));
    if(now.eda>=WA_THRESHOLD && now.hr>=WA_THRESHOLD){
        float p=rest_vote(joint_nodes,joint_starts,JOINT_COUNT,JOINT_BIAS,x);
        base=maxf(0,base-JOINT_CAP*maxf(0,(p-JOINT_GATE)/(1-JOINT_GATE)));
        base=maxf(0,base-OFFSET_CAP*clip(offset,0,1));
    }
    return base;
}

static void sort(float *x,int n)
{
    for(int i=1;i<n;++i){float v=x[i];int j=i;while(j>0&&x[j-1]>v){x[j]=x[j-1];--j;}x[j]=v;}
}

float wa_offset(const float eda[120],const float hr[120])
{
    float ordered[120],recent[15]; unsigned quiet=0;
    for(int i=0;i<120;++i){
        if(!valid(eda[i])) return 0;
        ordered[i]=eda[i];
        if(i>=105) recent[i-105]=eda[i];
        quiet+=valid(hr[i])&&hr[i]<=1.f;
    }
    sort(ordered,120);sort(recent,15);
    float floor=ordered[23]+.8f*(ordered[24]-ordered[23]);
    return clip((floor-.5f)/1.5f,0,1)*clip(1-absf(recent[7]-floor)/2,0,1)*clip(((float)quiet/120-.5f)/.3f,0,1);
}

float wa_personal(const wa_feedback *user,float base,const float context[4])
{
    float proximity=(base-WA_THRESHOLD)/.10f;
    if(absf(proximity)>=1 || !user->count) return base;
    for(int i=0;i<4;++i) if(!valid(context[i])) return base;
    float correction=0;
    for(unsigned i=0;i<user->count;++i){
        float distance=0;
        for(unsigned j=0;j<4;++j){float d=context[j]-user->context[i][j];distance+=d*d;}
        float a=maxf(0,1-distance/4);correction+=user->direction[i]*a*a;
    }
    return base+(1-proximity*proximity)*clip(.012f*correction,-.03f,.03f);
}

int wa_add_feedback(wa_feedback *user,uint32_t seconds,float base,const float context[4],int label)
{
    if((label!=0&&label!=1)||!valid(base)) return -1;
    for(int i=0;i<4;++i) if(!valid(context[i])) return -1;
    if(user->count>=WA_FEEDBACK_LIMIT || (user->count && seconds-user->last_second<60u)) return 0;
    if((wa_personal(user,base,context)>=WA_THRESHOLD)==label) return 0;
    for(int i=0;i<4;++i) user->context[user->count][i]=context[i];
    user->direction[user->count++]=label?1:-1;
    user->last_second=seconds;
    return 1;
}

void wa_trigger_init(wa_trigger *t,const float center[2],const float scale[2])
{
    for(int i=0;i<2;++i){ t->smooth[i]=t->reference[i]=center[i];t->scale[i]=scale[i];t->run[i]=0; }
    t->triggered=0;t->last_second=0;
}

int wa_trigger_push(wa_trigger *t,uint32_t seconds,const float sample[2],int ready)
{
    for(int i=0;i<2;++i){
        int dir=0;
        if(valid(sample[i])){
            t->smooth[i]+=.35f*(sample[i]-t->smooth[i]);
            float deviation=(t->smooth[i]-t->reference[i])/t->scale[i];
            if(absf(deviation)>=1.25f) dir=deviation>0?1:-1;
        }
        if(!dir) t->run[i]=0;
        else if(t->run[i]*dir<=0) t->run[i]=dir;
        else if(t->run[i]*dir<3) t->run[i]+=dir;
    }
    if(!ready || (t->triggered && seconds-t->last_second<4u) ||
       (t->run[0]*t->run[0]<9 && t->run[1]*t->run[1]<9)) return 0;
    for(int i=0;i<2;++i){if(valid(sample[i])) t->reference[i]=t->smooth[i];t->run[i]=0;}
    t->triggered=1;t->last_second=seconds;return 1;
}
