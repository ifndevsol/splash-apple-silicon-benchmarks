#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <cstdio>
#include <cstdint>
#include <cstdlib>
int main(){@autoreleasepool{
  auto dev=MTLCreateSystemDefaultDevice();auto queue=[dev newCommandQueue];NSError *err=nil;
  NSString *src=@"#include <metal_stdlib>\nusing namespace metal;\n"
   "kernel void rd(device const uint4* in [[buffer(0)]],device uint* out [[buffer(1)]],uint i [[thread_position_in_grid]],uint lane [[thread_index_in_simdgroup]]){"
   "uint4 x=0; for(uint n=0;n<16;n++) x^=in[i+n*524288]; uint sum=simd_xor(x.x^x.y^x.z^x.w);if(!lane)out[i/32]=sum;}";
  auto lib=[dev newLibraryWithSource:src options:nil error:&err];if(!lib){NSLog(@"%@",err);return 1;}
  auto pipe=[dev newComputePipelineStateWithFunction:[lib newFunctionWithName:@"rd"] error:&err];if(!pipe||pipe.threadExecutionWidth!=32||pipe.maxTotalThreadsPerThreadgroup<256)return 2;
  const size_t n=1<<27;auto a=[dev newBufferWithLength:n options:MTLResourceStorageModeShared];auto b=[dev newBufferWithLength:65536 options:MTLResourceStorageModeShared];if(!a||!b)return 3;
  uint32_t *p=(uint32_t*)a.contents,*q=(uint32_t*)b.contents;uint32_t state=497;uint32_t exp[16384]={};
  for(size_t j=0;j<n/4;++j){state^=state<<13;state^=state>>17;state^=state<<5;p[j]=state;exp[(j/128)%16384]^=state;}
  puts("trial,gpu_ms,GB_s");
  for(int j=-4;j<20;j++){@autoreleasepool{
    auto c=[queue commandBuffer];auto e=[c computeCommandEncoder];[e setComputePipelineState:pipe];[e setBuffer:a offset:0 atIndex:0];[e setBuffer:b offset:0 atIndex:1];
    for(int k=0;k<32;k++)[e dispatchThreads:MTLSizeMake(524288,1,1) threadsPerThreadgroup:MTLSizeMake(256,1,1)];
    [e endEncoding];[c commit];[c waitUntilCompleted];if(c.status!=MTLCommandBufferStatusCompleted)return 4;
    for(size_t i=0;i<16384;++i)if(q[i]!=exp[i])return 5;
    double dt=c.GPUEndTime-c.GPUStartTime;if(dt<=0)return 6;printf("%d,%.6f,%.6f\n",j,dt*1e3,32.0*n/dt/1e9);
  }} return 0;
}}
