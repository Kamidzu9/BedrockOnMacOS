#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <cstdio>

int main() {
    @autoreleasepool {
        id<MTLDevice> device = MTLCreateSystemDefaultDevice();
        NSError *error = nil;
        NSString *source = @"#include <metal_stdlib>\nusing namespace metal;"
            "vertex float4 vs(uint id [[vertex_id]]) {"
            "return float4(id == 0 ? float2(-1,-1) : id == 1 ? float2(-1,3) : float2(3,-1),0,1); }"
            "fragment float4 ps() { return float4(1,0,0,1); }";
        id<MTLLibrary> library = [device newLibraryWithSource:source options:nil error:&error];
        if (!library) { fprintf(stderr, "%s\n", error.description.UTF8String); return 1; }
        for (int mode = 0; mode < 4; mode++) {
            MTLRenderPipelineDescriptor *descriptor = [MTLRenderPipelineDescriptor new];
            descriptor.vertexFunction = [library newFunctionWithName:@"vs"];
            descriptor.fragmentFunction = [library newFunctionWithName:@"ps"];
            descriptor.colorAttachments[0].pixelFormat = MTLPixelFormatRGBA8Unorm;
            // Omit depth/stencil formats as in the failing Bedrock pipeline.
            __block id<MTLRenderPipelineState> pipeline;
            if (mode == 0) pipeline = [device newRenderPipelineStateWithDescriptor:descriptor error:&error];
            else if (mode == 1) pipeline = [device newRenderPipelineStateWithDescriptor:descriptor options:MTLPipelineOptionNone reflection:nil error:&error];
            else {
                dispatch_semaphore_t ready = dispatch_semaphore_create(0);
                if (mode == 2) [device newRenderPipelineStateWithDescriptor:descriptor completionHandler:^(id<MTLRenderPipelineState> result, NSError *problem) {
                    pipeline = result;
                    if (problem) fprintf(stderr, "%s\n", problem.description.UTF8String);
                    dispatch_semaphore_signal(ready);
                }];
                else [device newRenderPipelineStateWithDescriptor:descriptor options:MTLPipelineOptionNone completionHandler:^(id<MTLRenderPipelineState> result, MTLRenderPipelineReflection *, NSError *problem) {
                    pipeline = result;
                    if (problem) fprintf(stderr, "%s\n", problem.description.UTF8String);
                    dispatch_semaphore_signal(ready);
                }];
                if (dispatch_semaphore_wait(ready, dispatch_time(DISPATCH_TIME_NOW, 15 * NSEC_PER_SEC))) return 1;
            }
            if (!pipeline) { fprintf(stderr, "%s\n", error.description.UTF8String); return 1; }
            MTLTextureDescriptor *colorDesc = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm width:8 height:8 mipmapped:NO];
            colorDesc.usage = MTLTextureUsageRenderTarget;
            colorDesc.storageMode = MTLStorageModeShared;
            id<MTLTexture> color = [device newTextureWithDescriptor:colorDesc];
            MTLTextureDescriptor *depthDesc = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatDepth32Float_Stencil8 width:8 height:8 mipmapped:NO];
            depthDesc.usage = MTLTextureUsageRenderTarget;
            depthDesc.storageMode = MTLStorageModePrivate;
            id<MTLTexture> depth = [device newTextureWithDescriptor:depthDesc];
            if (!color || !depth) return 1;
            id<MTLCommandQueue> queue = mode % 2 ? [device newCommandQueueWithMaxCommandBufferCount:2] : [device newCommandQueue];
            id<MTLCommandBuffer> buffer;
            if (mode == 0) buffer = [queue commandBuffer];
            else if (mode == 1) buffer = [queue commandBufferWithUnretainedReferences];
            else buffer = [queue commandBufferWithDescriptor:[MTLCommandBufferDescriptor new]];
            MTLRenderPassDescriptor *pass = [MTLRenderPassDescriptor renderPassDescriptor];
            pass.colorAttachments[0].texture = color;
            pass.colorAttachments[0].loadAction = MTLLoadActionClear;
            pass.colorAttachments[0].storeAction = MTLStoreActionStore;
            pass.depthAttachment.texture = depth;
            pass.depthAttachment.loadAction = MTLLoadActionClear;
            pass.depthAttachment.clearDepth = 1;
            pass.stencilAttachment.texture = depth;
            pass.stencilAttachment.loadAction = MTLLoadActionClear;
            id<MTLRenderCommandEncoder> encoder = [buffer renderCommandEncoderWithDescriptor:pass];
            [encoder setRenderPipelineState:pipeline];
            [encoder drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
            [encoder endEncoding];
            [buffer commit];
            [buffer waitUntilCompleted];
            if (buffer.status != MTLCommandBufferStatusCompleted) {
                fprintf(stderr, "%s\n", buffer.error.description.UTF8String); return 1;
            }
            unsigned char pixels[8 * 8 * 4];
            [color getBytes:pixels bytesPerRow:32 fromRegion:MTLRegionMake2D(0,0,8,8) mipmapLevel:0];
            unsigned char *center = pixels + 4 * 32 + 4 * 4;
            printf("depth-attachment path=%d rgb=%u,%u,%u\n", mode, center[0],center[1],center[2]);
            if (center[0] != 255 || center[1] || center[2]) return 1;
        }
        return 0;
    }
}
