// Opt-in experiment: MetalFX requires a private output even when the D3D12
// renderer gives it a shared texture. Encode privately, then copy back on the
// same command buffer. Does not change input data or NGX loading/trust checks.
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <objc/runtime.h>
#import <objc/message.h>
#include <cstdlib>
#include <cstring>
#include <cstdio>

extern "C" bool BOMMetalFXEncodePrivateOutput(id scaler, SEL selector,
    id<MTLCommandBuffer> command, IMP implementation) {
    const char *enabled = getenv("BOM_METALFX_PRIVATE_OUTPUT");
    if (!enabled || strcmp(enabled, "1")) return false;
    static char textureKey;
    SEL getter = sel_registerName("outputTexture");
    SEL setter = sel_registerName("setOutputTexture:");
    if (![scaler respondsToSelector:getter] || ![scaler respondsToSelector:setter]) return false;
    @synchronized(scaler) {
        id<MTLTexture> output = reinterpret_cast<id<MTLTexture> (*)(id, SEL)>(objc_msgSend)(scaler, getter);
        if (!output || output.storageMode == MTLStorageModePrivate) return false;
        if (output.textureType != MTLTextureType2D || output.sampleCount != 1) return false;
        id<MTLTexture> temporary = objc_getAssociatedObject(scaler, &textureKey);
        if (!temporary || temporary.width != output.width || temporary.height != output.height ||
            temporary.pixelFormat != output.pixelFormat || temporary.device != output.device) {
            MTLTextureDescriptor *desc = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:output.pixelFormat
                width:output.width height:output.height mipmapped:NO];
            desc.storageMode = MTLStorageModePrivate;
            desc.usage = MTLTextureUsageShaderRead | MTLTextureUsageShaderWrite;
            SEL usage = sel_registerName("outputTextureUsage");
            if ([scaler respondsToSelector:usage])
                desc.usage |= reinterpret_cast<MTLTextureUsage (*)(id, SEL)>(objc_msgSend)(scaler, usage);
            temporary = [output.device newTextureWithDescriptor:desc];
            if (!temporary) {
                fprintf(stderr, "BOM_METALFX_PRIVATE_OUTPUT allocation failed\n");
                return false;
            }
            temporary.label = @"Blockintosh experimental MetalFX private output";
            objc_setAssociatedObject(scaler, &textureKey, temporary, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
            fprintf(stderr, "BOM_METALFX_PRIVATE_OUTPUT allocated=%lux%lu format=%lu destinationStorage=%lu\n",
                (unsigned long)output.width, (unsigned long)output.height,
                (unsigned long)output.pixelFormat, (unsigned long)output.storageMode);
        }
        reinterpret_cast<void (*)(id, SEL, id)>(objc_msgSend)(scaler, setter, temporary);
        @try {
            reinterpret_cast<void (*)(id, SEL, id<MTLCommandBuffer>)>(implementation)(scaler, selector, command);
        } @finally {
            reinterpret_cast<void (*)(id, SEL, id)>(objc_msgSend)(scaler, setter, output);
        }
        id<MTLBlitCommandEncoder> blit = [command blitCommandEncoder];
        [blit copyFromTexture:temporary sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0, 0, 0)
            sourceSize:MTLSizeMake(output.width, output.height, 1) toTexture:output
            destinationSlice:0 destinationLevel:0 destinationOrigin:MTLOriginMake(0, 0, 0)];
        [blit endEncoding];
        // Also retain textures across cache replacement/resizes and command
        // buffers that use unretained resource references.
        NSArray *keepAlive = @[temporary, output];
        [command addCompletedHandler:^(id<MTLCommandBuffer> completed) {
            (void)keepAlive.count;
            if (completed.status == MTLCommandBufferStatusError)
                fprintf(stderr, "BOM_METALFX_PRIVATE_OUTPUT GPU error: %s\n", completed.error.description.UTF8String);
        }];
        return true;
    }
}
