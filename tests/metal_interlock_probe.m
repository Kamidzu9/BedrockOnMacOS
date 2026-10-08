#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

int main(void) {
    @autoreleasepool {
        id<MTLDevice> device = MTLCreateSystemDefaultDevice();
        if (!device || !device.areRasterOrderGroupsSupported) return 2;
        printf("DEVICE %s ROG=%d\n", device.name.UTF8String, device.areRasterOrderGroupsSupported);
        id<MTLCommandQueue> queue = [device newCommandQueue];
        id<MTLBuffer> values = [device newBufferWithLength:32 * 32 * sizeof(uint32_t) options:MTLResourceStorageModeShared];
        id<MTLBuffer> descriptors = [device newBufferWithLength:32 options:MTLResourceStorageModeShared];
        id<MTLBuffer> root = [device newBufferWithLength:32 options:MTLResourceStorageModeShared];
        id<MTLBuffer> imageDescriptor = [device newBufferWithLength:8 options:MTLResourceStorageModeShared];
        ((uint64_t *)descriptors.contents)[0] = values.gpuAddress;
        ((uint64_t *)root.contents)[0] = descriptors.gpuAddress;
        ((uint64_t *)root.contents)[1] = values.gpuAddress;
        MTLTextureDescriptor *textureDescriptor = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm width:32 height:32 mipmapped:NO];
        textureDescriptor.usage = MTLTextureUsageRenderTarget;
        id<MTLTexture> texture = [device newTextureWithDescriptor:textureDescriptor];
        MTLTextureDescriptor *storageDescriptor = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatR32Uint width:32 height:32 mipmapped:NO];
        storageDescriptor.storageMode = MTLStorageModeShared;
        storageDescriptor.usage = MTLTextureUsageShaderRead | MTLTextureUsageShaderWrite;
        id<MTLTexture> storageImage = [device newTextureWithDescriptor:storageDescriptor];
        ((uint64_t *)imageDescriptor.contents)[0] = storageImage.gpuResourceID._impl;
        ((uint64_t *)root.contents)[2] = imageDescriptor.gpuAddress;
        NSString *common = @"#include <metal_stdlib>\nusing namespace metal;\n"
            "struct V {float4 p [[position]]; uint id [[flat]];};\n"
            "vertex V vertex_main(uint v [[vertex_id]], uint i [[instance_id]]) {\n"
            "float2 p[3] = {float2(-1,-1),float2(3,-1),float2(-1,3)}; return {float4(p[v],0,1),i};}\n"
            "struct Desc {device uint* p [[id(0),raster_order_group(0)]];};\n"
            "struct Root {constant Desc* d [[id(0)]]; device uint* p [[id(1)]];};\n"
            "struct ImageDesc {texture2d<uint,access::read_write> t [[id(0),raster_order_group(0)]];};\n"
            "struct ImageRoot {ulong pad[2]; constant ImageDesc* images [[id(2)]];};\n";
        const char *names[] = {"direct-rog", "raw-address-root-rog", "nested-descriptor-rog", "cast-descriptor-rog", "nested-roundtrip-rog", "raw-address-unordered", "device-root-roundtrip-rog", "constant-root-roundtrip-rog", "device-root-chain-rog", "device-root-constant-chain-rog", "device-root-image-rog", "root-roundtrip-image-rog", "typed-root-image-rog", "cast-typed-root-image-rog"};
        NSString *fragments[] = {
            @"fragment float4 fragment_main(V in [[stage_in]], device uint* data [[buffer(0),raster_order_group(0)]]) { uint n=uint(in.p.y)*32+uint(in.p.x); data[n]=data[n]*33+in.id+1; return float4(0); }\n",
            @"fragment float4 fragment_main(V in [[stage_in]], device ulong* root [[buffer(0),raster_order_group(0)]]) { device uint* data=(device uint*)root[1]; uint n=uint(in.p.y)*32+uint(in.p.x); data[n]=data[n]*33+in.id+1; return float4(0); }\n",
            @"fragment float4 fragment_main(V in [[stage_in]], constant Root& root [[buffer(0)]]) { device uint* data=root.d[0].p; uint n=uint(in.p.y)*32+uint(in.p.x); data[n]=data[n]*33+in.id+1; return float4(0); }\n",
            @"fragment float4 fragment_main(V in [[stage_in]], constant ulong* root [[buffer(0)]]) { constant Desc* d=(constant Desc*)root[0]; device uint* data=d[0].p; uint n=uint(in.p.y)*32+uint(in.p.x); data[n]=data[n]*33+in.id+1; return float4(0); }\n",
            @"fragment float4 fragment_main(V in [[stage_in]], constant Root& root [[buffer(0)]]) { ulong address=(ulong)root.d[0].p; uint n=uint(in.p.y)*32+uint(in.p.x); address+=ulong(n)*4; device uint* data=(device uint*)address; data[0]=data[0]*33+in.id+1; return float4(0); }\n",
            @"fragment float4 fragment_main(V in [[stage_in]], constant ulong* root [[buffer(0)]]) { device uint* data=(device uint*)root[1]; uint n=uint(in.p.y)*32+uint(in.p.x); data[n]=data[n]*33+in.id+1; return float4(0); }\n",
            @"fragment float4 fragment_main(V in [[stage_in]], device const ulong* root [[buffer(0),raster_order_group(0)]]) { ulong root_address=(ulong)root; ulong address=*((device const ulong*)(root_address+8)); uint n=uint(in.p.y)*32+uint(in.p.x); device uint* data=(device uint*)(address+ulong(n)*4); data[0]=data[0]*33+in.id+1; return float4(0); }\n",
            @"fragment float4 fragment_main(V in [[stage_in]], device const ulong* root [[buffer(0),raster_order_group(0)]]) { ulong root_address=(ulong)root; ulong address=*((constant ulong*)(root_address+8)); uint n=uint(in.p.y)*32+uint(in.p.x); device uint* data=(device uint*)(address+ulong(n)*4); data[0]=data[0]*33+in.id+1; return float4(0); }\n",
            @"fragment float4 fragment_main(V in [[stage_in]], device const ulong* root [[buffer(0),raster_order_group(0)]]) { ulong set_address=root[0]; ulong address=*((device const ulong*)set_address); uint n=uint(in.p.y)*32+uint(in.p.x); device uint* data=(device uint*)(address+ulong(n)*4); data[0]=data[0]*33+in.id+1; return float4(0); }\n",
            @"fragment float4 fragment_main(V in [[stage_in]], device const ulong* root [[buffer(0),raster_order_group(0)]]) { ulong set_address=root[0]; ulong address=*((constant ulong*)set_address); uint n=uint(in.p.y)*32+uint(in.p.x); device uint* data=(device uint*)(address+ulong(n)*4); data[0]=data[0]*33+in.id+1; return float4(0); }\n",
            @"fragment float4 fragment_main(V in [[stage_in]], device const ulong* root [[buffer(0),raster_order_group(0)]]) { texture2d<uint,access::read_write> data=*((constant texture2d<uint,access::read_write>*)root[2]); uint2 n=uint2(in.p.xy); data.write(uint4(data.read(n).x*33+in.id+1),n); return float4(0); }\n",
            @"fragment float4 fragment_main(V in [[stage_in]], device const ulong* root [[buffer(0),raster_order_group(0)]]) { ulong root_address=(ulong)root; ulong address=*((constant ulong*)(root_address+16)); texture2d<uint,access::read_write> data=*((constant texture2d<uint,access::read_write>*)address); uint2 n=uint2(in.p.xy); data.write(uint4(data.read(n).x*33+in.id+1),n); return float4(0); }\n",
            @"fragment float4 fragment_main(V in [[stage_in]], constant ImageRoot& root [[buffer(0)]]) { texture2d<uint,access::read_write> data=root.images[0].t; uint2 n=uint2(in.p.xy); data.write(uint4(data.read(n).x*33+in.id+1),n); return float4(0); }\n",
            @"fragment float4 fragment_main(V in [[stage_in]], constant ulong* root [[buffer(0)]]) { constant ImageRoot* typed_root=(constant ImageRoot*)root; texture2d<uint,access::read_write> data=typed_root->images[0].t; uint2 n=uint2(in.p.xy); data.write(uint4(data.read(n).x*33+in.id+1),n); return float4(0); }\n"
        };
        uint32_t expected = 0;
        for (uint32_t i = 0; i < 256; ++i) expected = expected * 33 + i + 1;
        unsigned failed = 0;
        for (unsigned mode = 0; mode < 14; ++mode) {
            NSError *error = nil;
            id<MTLLibrary> library = [device newLibraryWithSource:[common stringByAppendingString:fragments[mode]] options:nil error:&error];
            if (!library) { fprintf(stderr,"COMPILE %s %s\n",names[mode],error.localizedDescription.UTF8String); failed++; continue; }
            MTLRenderPipelineDescriptor *pipelineDescriptor = [MTLRenderPipelineDescriptor new];
            pipelineDescriptor.vertexFunction = [library newFunctionWithName:@"vertex_main"];
            pipelineDescriptor.fragmentFunction = [library newFunctionWithName:@"fragment_main"];
            pipelineDescriptor.colorAttachments[0].pixelFormat = MTLPixelFormatRGBA8Unorm;
            id<MTLRenderPipelineState> pipeline = [device newRenderPipelineStateWithDescriptor:pipelineDescriptor error:&error];
            if (!pipeline) { fprintf(stderr,"PIPELINE %s %s\n",names[mode],error.localizedDescription.UTF8String); failed++; continue; }
            unsigned bad = 0;
            for (unsigned repeat = 0; repeat < 32; ++repeat) {
                memset(values.contents,0,values.length);
                if (mode >= 10) [storageImage replaceRegion:MTLRegionMake2D(0,0,32,32) mipmapLevel:0 withBytes:values.contents bytesPerRow:32 * sizeof(uint32_t)];
                MTLRenderPassDescriptor *pass = [MTLRenderPassDescriptor renderPassDescriptor];
                pass.colorAttachments[0].texture = texture;
                pass.colorAttachments[0].loadAction = MTLLoadActionClear;
                pass.colorAttachments[0].storeAction = MTLStoreActionDontCare;
                id<MTLCommandBuffer> command = [queue commandBuffer];
                id<MTLRenderCommandEncoder> encoder = [command renderCommandEncoderWithDescriptor:pass];
                [encoder setRenderPipelineState:pipeline];
                [encoder setFragmentBuffer:mode == 0 ? values : root offset:0 atIndex:0];
                [encoder useResource:values usage:MTLResourceUsageRead | MTLResourceUsageWrite stages:MTLRenderStageFragment];
                [encoder useResource:descriptors usage:MTLResourceUsageRead stages:MTLRenderStageFragment];
                [encoder useResource:imageDescriptor usage:MTLResourceUsageRead stages:MTLRenderStageFragment];
                [encoder useResource:storageImage usage:MTLResourceUsageRead | MTLResourceUsageWrite stages:MTLRenderStageFragment];
                if (repeat & 1) {
                    for (unsigned draw = 0; draw < 16; ++draw)
                        [encoder drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3 instanceCount:16 baseInstance:draw * 16];
                } else {
                    [encoder drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3 instanceCount:256];
                }
                [encoder endEncoding];
                [command commit];
                [command waitUntilCompleted];
                if (command.status != MTLCommandBufferStatusCompleted) {fprintf(stderr,"GPU %s %s\n",names[mode],command.error.localizedDescription.UTF8String); return 3;}
                uint32_t *output = values.contents;
                if (mode >= 10) [storageImage getBytes:output bytesPerRow:32 * sizeof(uint32_t) fromRegion:MTLRegionMake2D(0,0,32,32) mipmapLevel:0];
                for (unsigned pixel = 0; pixel < 1024; ++pixel) if (output[pixel] != expected) bad++;
            }
            bool ordered = mode == 0 || mode == 1 || mode == 2 || mode == 4 || mode == 8 || mode == 9 || mode == 12;
            printf("ORDER %s expected=%08x mismatches=%u samples=32768 %s\n",names[mode],expected,bad,ordered?(bad?"FAIL":"PASS"):(bad?"UNORDERED_CONTROL":"CONTROL_INCONCLUSIVE"));
            if (ordered ? bad != 0 : bad == 0) failed++;
        }
        return failed ? 1 : 0;
    }
}
