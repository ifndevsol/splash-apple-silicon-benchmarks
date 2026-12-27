#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <poll.h>
#include <unistd.h>
#include <time.h>
#include <cstdio>
static double now(){return clock_gettime_nsec_np(CLOCK_UPTIME_RAW)*1e-9;}
int main(int argc,char **argv){@autoreleasepool {
  id<MTLDevice> d=MTLCreateSystemDefaultDevice(); id<MTLCommandQueue> q=[d newCommandQueue];
  NSError *err=nil;
  NSString *src=@"#include <metal_stdlib>\nusing namespace metal;\n"
   "vertex float4 vs(uint id [[vertex_id]]){float2 p[]={float2(-1,-1),float2(3,-1),float2(-1,3)};return float4(p[id],0,1);}\n"
   "fragment float4 fs(float4 p [[position]],constant float &t [[buffer(0)]]){float4 x=float4(p.xy*0.001,t,0.3f);for(int i=0;i<48;++i)x=fract(x*x.wxyz+0.12f*x.yzwx+0.22f);return x;}";
  id<MTLLibrary> lib=[d newLibraryWithSource:src options:nil error:&err];if(!lib){NSLog(@"%@",err);return 1;}
  MTLRenderPipelineDescriptor *pd=[MTLRenderPipelineDescriptor new];pd.vertexFunction=[lib newFunctionWithName:@"vs"];pd.fragmentFunction=[lib newFunctionWithName:@"fs"];pd.colorAttachments[0].pixelFormat=MTLPixelFormatRGBA8Unorm;
  id<MTLRenderPipelineState> pipe=[d newRenderPipelineStateWithDescriptor:pd error:&err];if(!pipe){NSLog(@"%@",err);return 2;}
  MTLTextureDescriptor *td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm width:1920 height:1080 mipmapped:NO];td.storageMode=MTLStorageModePrivate;td.usage=MTLTextureUsageRenderTarget;
  id<MTLTexture> tex=[d newTextureWithDescriptor:td];if(!tex||!q)return 3;
  MTLRenderPassDescriptor *pass=[MTLRenderPassDescriptor renderPassDescriptor];pass.colorAttachments[0].texture=tex;pass.colorAttachments[0].loadAction=MTLLoadActionDontCare;pass.colorAttachments[0].storeAction=MTLStoreActionStore;
  char mode; double start=now(),next=start;int n=0;double elapsed=0;
  while(read(0,&mode,1)==1){if(mode=='Q')break;if(mode!='A'&&mode!='B')return 4;
    start=next=now();n=0;elapsed=0;puts("ready");fflush(stdout);
    pollfd fd{0,POLLIN,0};
    while(now()-start<45 && poll(&fd,1,0)==0){@autoreleasepool{
      if(mode=='B'){
        id<MTLCommandBuffer> cb=[q commandBuffer];id<MTLRenderCommandEncoder> enc=[cb renderCommandEncoderWithDescriptor:pass];[enc setRenderPipelineState:pipe];float t=float(n%60)/60;[enc setFragmentBytes:&t length:sizeof(t) atIndex:0];[enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];[enc endEncoding];[cb commit];[cb waitUntilCompleted];if(cb.status!=MTLCommandBufferStatusCompleted)return 5;
        elapsed+=cb.GPUEndTime-cb.GPUStartTime;++n;
      }
      next+=1./60; double left=next-now();if(left>0)usleep((unsigned)(1e6*left));else next=now();
    }}
    if(read(0,&mode,1)!=1||mode!='S')return 6;
    printf("%d %.8f %.8f\n",n,now()-start,elapsed);fflush(stdout);
  }
  return 0;
}}
