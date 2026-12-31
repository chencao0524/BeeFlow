#include <Accelerate/Accelerate.h>
#include <arm_neon.h>
#include <cstdlib>
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <cmath>
#include <algorithm>
#include <chrono>
#include <dispatch/dispatch.h>
static BNNSNDArrayDescriptor mat(void *v,BNNSDataType tp,int m,int n){
  BNNSNDArrayDescriptor a={};
  a.layout=BNNSDataLayoutRowMajorMatrix;a.data=v;a.data_type=tp;
  a.size[0]=n;a.size[1]=m;a.stride[0]=1;a.stride[1]=n;a.data_scale=1.0;
  return a;
}
static BNNSDataType dt(int ty){return ty==0?BNNSDataTypeFloat32:ty==1?BNNSDataTypeFloat16:BNNSDataTypeBFloat16;}
extern "C" int mm(void *av,void *bv,void *cv,int m,int n,int k,int ty,int tout,int nt){
  if(ty<0){cblas_sgemm(CblasRowMajor,CblasNoTrans,CblasTrans,m,n,k,1,(float*)av,k,(float*)bv,k,0,(float*)cv,n);return 0;}
  auto a=mat(av,dt(ty),m,k),b=mat(bv,dt(ty),n,k),c=mat(cv,dt(tout),m,n);
  BNNSFilterParameters f={};f.n_threads=nt;
  return BNNSMatMul(false,true,1,&a,&b,&c,nullptr,&f);
}

// Expand the affine group-64 MLX matrices directly into reusable FP32 BLAS buffers.
static inline float unfold(uint16_t a){uint32_t u=((uint32_t)a)<<16;float f;memcpy(&f,&u,sizeof(float));return f;}
extern "C" void unpack64(const uint8_t *w,const uint16_t *sc,const uint16_t *bi,float *out,size_t groups){
  size_t block=1024;
  dispatch_apply((groups+block-1)/block,dispatch_get_global_queue(QOS_CLASS_DEFAULT,0),^(size_t b){
    for(size_t i=b*block;i<std::min(groups,block*(b+1));i++){
      const float32x4_t a=vdupq_n_f32(unfold(sc[i])),c=vdupq_n_f32(unfold(bi[i]));
      for(int j=0;j<64;j+=16){
        const uint8x16_t in=vld1q_u8(w+64*i+j);
        const uint16x8_t x=vmovl_u8(vget_low_u8(in)),y=vmovl_high_u8(in);
        vst1q_f32(out+64*i+j,vfmaq_f32(c,a,vcvtq_f32_u32(vmovl_u16(vget_low_u16(x)))));
        vst1q_f32(out+64*i+j+4,vfmaq_f32(c,a,vcvtq_f32_u32(vmovl_high_u16(x))));
        vst1q_f32(out+64*i+j+8,vfmaq_f32(c,a,vcvtq_f32_u32(vmovl_u16(vget_low_u16(y)))));
        vst1q_f32(out+64*i+j+12,vfmaq_f32(c,a,vcvtq_f32_u32(vmovl_high_u16(y))));
      }
    }
  });
}
