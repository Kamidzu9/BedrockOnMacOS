// Isolated API/readback control; never injected into Wine or shipped as a renderer.
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <MetalFX/MetalFX.h>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <vector>

static void require(bool condition, const char *message) {
    if (!condition) { fprintf(stderr, "%s\n", message); exit(1); }
}

static double complete(id<MTLCommandBuffer> command) {
    require(command != nil, "Command buffer allocation failed");
    [command commit];
    [command waitUntilCompleted]; // Deliberate serialization for isolated pass timing.
    if (command.status != MTLCommandBufferStatusCompleted) {
        fprintf(stderr, "GPU error: %s\n", command.error.description.UTF8String);
        exit(1);
    }
    double ms = (command.GPUEndTime - command.GPUStartTime) * 1000.0;
    require(std::isfinite(ms) && ms > 0, "GPU timestamps unavailable");
    return ms;
}

static id<MTLTexture> texture(id<MTLDevice> device, NSUInteger width, NSUInteger height,
                              MTLTextureUsage usage) {
    MTLTextureDescriptor *desc = [MTLTextureDescriptor
        texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm
        width:width height:height mipmapped:NO];
    desc.storageMode = MTLStorageModePrivate;
    desc.usage = usage;
    id<MTLTexture> result = [device newTextureWithDescriptor:desc];
    require(result != nil, "Texture allocation failed");
    return result;
}

static id<MTLAccelerationStructure> build(id<MTLDevice> device, id<MTLCommandQueue> queue,
                                           MTLAccelerationStructureDescriptor *desc,
                                           double *milliseconds) {
    MTLAccelerationStructureSizes sizes = [device accelerationStructureSizesWithDescriptor:desc];
    id<MTLAccelerationStructure> result = [device newAccelerationStructureWithSize:sizes.accelerationStructureSize];
    id<MTLBuffer> scratch = [device newBufferWithLength:sizes.buildScratchBufferSize options:MTLResourceStorageModePrivate];
    require(result && scratch, "Acceleration structure allocation failed");
    id<MTLCommandBuffer> command = [queue commandBuffer];
    id<MTLAccelerationStructureCommandEncoder> encoder = [command accelerationStructureCommandEncoder];
    [encoder buildAccelerationStructure:result descriptor:desc scratchBuffer:scratch scratchBufferOffset:0];
    [encoder endEncoding];
    *milliseconds = complete(command);
    return result;
}

static NSDictionary *statistics(const std::vector<double>& times) {
    auto sorted = times;
    std::sort(sorted.begin(), sorted.end());
    double total = 0;
    for (double value : times) total += value;
    return @{@"mean": @(total / times.size()), @"median": @(sorted[sorted.size() / 2]),
             @"p95": @(sorted[(NSUInteger)std::ceil(sorted.size() * 0.95) - 1])};
}

static void validate(id<MTLDevice> device, id<MTLCommandQueue> queue, id<MTLTexture> image) {
    NSUInteger row = (image.width * 4 + 255) & ~NSUInteger(255);
    id<MTLBuffer> readback = [device newBufferWithLength:row * image.height options:MTLResourceStorageModeShared];
    require(readback != nil, "Readback allocation failed");
    id<MTLCommandBuffer> command = [queue commandBuffer];
    id<MTLBlitCommandEncoder> blit = [command blitCommandEncoder];
    [blit copyFromTexture:image sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0, 0, 0)
              sourceSize:MTLSizeMake(image.width, image.height, 1) toBuffer:readback
       destinationOffset:0 destinationBytesPerRow:row destinationBytesPerImage:row * image.height];
    [blit endEncoding];
    complete(command);
    auto bytes = static_cast<const uint8_t *>(readback.contents);
    // Every pixel must remain opaque, and distant hit/miss regions retain their colors.
    for (NSUInteger y = 0; y < image.height; ++y)
        for (NSUInteger x = 0; x < image.width; ++x)
            require(bytes[y * row + x * 4 + 3] >= 250, "Output contains invalid alpha");
    const uint8_t *center = bytes + image.height / 2 * row + image.width / 2 * 4;
    const uint8_t *corner = bytes + image.height / 16 * row + image.width / 16 * 4;
    const int hit[] = {51, 204, 51}, miss[] = {26, 51, 153};
    for (int channel = 0; channel < 3; ++channel) {
        require(std::abs(int(center[channel]) - hit[channel]) <= 8, "Triangle hit readback mismatch");
        require(std::abs(int(corner[channel]) - miss[channel]) <= 8, "Triangle miss readback mismatch");
    }
}

int main(int argc, const char **argv) {
    @autoreleasepool {
        require(argc == 6, "usage: probe shader.metal width height frames report.json");
        NSUInteger width = strtoul(argv[2], nullptr, 10), height = strtoul(argv[3], nullptr, 10);
        NSUInteger frames = strtoul(argv[4], nullptr, 10);
        require(width >= 64 && width <= 8192 && height >= 64 && height <= 8192 && frames >= 1 && frames <= 1000,
                "Invalid dimensions or frame count");
        id<MTLDevice> device = MTLCreateSystemDefaultDevice();
        require(device != nil, "No Metal device visible to this process");
        require(device.supportsRaytracing, "Metal ray tracing unsupported");
        require([MTLFXSpatialScalerDescriptor supportsDevice:device], "MetalFX spatial unsupported");
        id<MTLCommandQueue> queue = [device newCommandQueue];
        require(queue != nil, "Command queue allocation failed");
        NSError *error = nil;
        NSString *source = [NSString stringWithContentsOfFile:@(argv[1]) encoding:NSUTF8StringEncoding error:&error];
        require(source != nil, "Cannot read Metal shader");
        MTLCompileOptions *options = [MTLCompileOptions new];
        options.languageVersion = MTLLanguageVersion3_1;
        id<MTLLibrary> library = [device newLibraryWithSource:source options:options error:&error];
        if (!library) fprintf(stderr, "%s\n", error.description.UTF8String);
        require(library != nil, "Shader compilation failed");
        id<MTLComputePipelineState> pipeline = [device newComputePipelineStateWithFunction:
            [library newFunctionWithName:@"traceTriangle"] error:&error];
        require(pipeline != nil, "Compute pipeline creation failed");

        const float vertices[] = {-0.8f,-0.8f,0, 0.8f,-0.8f,0, 0,0.8f,0};
        id<MTLBuffer> vertexBuffer = [device newBufferWithBytes:vertices length:sizeof(vertices) options:MTLResourceStorageModeShared];
        require(vertexBuffer != nil, "Vertex allocation failed");
        MTLAccelerationStructureTriangleGeometryDescriptor *geometry = [MTLAccelerationStructureTriangleGeometryDescriptor descriptor];
        geometry.vertexBuffer = vertexBuffer;
        geometry.vertexStride = 3 * sizeof(float);
        geometry.triangleCount = 1;
        geometry.opaque = YES;
        MTLPrimitiveAccelerationStructureDescriptor *primitive = [MTLPrimitiveAccelerationStructureDescriptor descriptor];
        primitive.geometryDescriptors = @[geometry];
        double blasMS, tlasMS;
        id<MTLAccelerationStructure> blas = build(device, queue, primitive, &blasMS);
        id<MTLBuffer> compactSize = [device newBufferWithLength:sizeof(uint32_t) options:MTLResourceStorageModeShared];
        require(compactSize != nil, "Compaction size allocation failed");
        id<MTLCommandBuffer> command = [queue commandBuffer];
        id<MTLAccelerationStructureCommandEncoder> encoder = [command accelerationStructureCommandEncoder];
        [encoder writeCompactedAccelerationStructureSize:blas toBuffer:compactSize offset:0];
        [encoder endEncoding];
        double compactMS = complete(command);
        NSUInteger compactBytes = *static_cast<const uint32_t *>(compactSize.contents);
        require(compactBytes > 0 && compactBytes <= blas.size, "Invalid compacted size");
        id<MTLAccelerationStructure> compact = [device newAccelerationStructureWithSize:compactBytes];
        require(compact != nil, "Compacted structure allocation failed");
        command = [queue commandBuffer];
        encoder = [command accelerationStructureCommandEncoder];
        [encoder copyAndCompactAccelerationStructure:blas toAccelerationStructure:compact];
        [encoder endEncoding];
        compactMS += complete(command);
        NSUInteger originalBytes = blas.size;
        blas = nil;

        MTLAccelerationStructureInstanceDescriptor instance = {};
        instance.transformationMatrix.columns[0].x = 1;
        instance.transformationMatrix.columns[1].y = 1;
        instance.transformationMatrix.columns[2].z = 1;
        instance.mask = 0xff;
        id<MTLBuffer> instances = [device newBufferWithBytes:&instance length:sizeof(instance) options:MTLResourceStorageModeShared];
        require(instances != nil, "Instance allocation failed");
        MTLInstanceAccelerationStructureDescriptor *top = [MTLInstanceAccelerationStructureDescriptor descriptor];
        top.instancedAccelerationStructures = @[compact];
        top.instanceDescriptorBuffer = instances;
        top.instanceCount = 1;
        id<MTLAccelerationStructure> tlas = build(device, queue, top, &tlasMS);

        NSMutableArray *presets = [NSMutableArray array];
        NSArray *names = @[@"quality", @"balanced", @"performance"];
        const double scales[] = {0.67, 0.58, 0.5};
        for (NSUInteger preset = 0; preset < 3; ++preset) {
            @autoreleasepool {
                NSUInteger iw = (NSUInteger)std::ceil(width * scales[preset]);
                NSUInteger ih = (NSUInteger)std::ceil(height * scales[preset]);
                MTLFXSpatialScalerDescriptor *desc = [MTLFXSpatialScalerDescriptor new];
                desc.inputWidth = iw; desc.inputHeight = ih;
                desc.outputWidth = width; desc.outputHeight = height;
                desc.colorTextureFormat = desc.outputTextureFormat = MTLPixelFormatRGBA8Unorm;
                desc.colorProcessingMode = MTLFXSpatialScalerColorProcessingModeLinear;
                id<MTLFXSpatialScaler> scaler = [desc newSpatialScalerWithDevice:device];
                require(scaler != nil, "Spatial scaler creation failed");
                id<MTLTexture> input = texture(device, iw, ih, scaler.colorTextureUsage |
                    MTLTextureUsageShaderRead | MTLTextureUsageShaderWrite);
                id<MTLTexture> output = texture(device, width, height, scaler.outputTextureUsage |
                    MTLTextureUsageShaderRead);
                scaler.colorTexture = input; scaler.outputTexture = output;
                scaler.inputContentWidth = iw; scaler.inputContentHeight = ih;
                std::vector<double> traceTimes, upscaleTimes;
                for (NSUInteger frame = 0; frame < frames + 5; ++frame) {
                    @autoreleasepool {
                        command = [queue commandBuffer];
                        id<MTLComputeCommandEncoder> compute = [command computeCommandEncoder];
                        [compute setComputePipelineState:pipeline];
                        [compute setAccelerationStructure:tlas atBufferIndex:0];
                        [compute useResource:compact usage:MTLResourceUsageRead];
                        [compute setTexture:input atIndex:0];
                        NSUInteger tw = pipeline.threadExecutionWidth;
                        NSUInteger th = std::min(NSUInteger(8), pipeline.maxTotalThreadsPerThreadgroup / tw);
                        [compute dispatchThreads:MTLSizeMake(iw, ih, 1) threadsPerThreadgroup:MTLSizeMake(tw, th, 1)];
                        [compute endEncoding];
                        double traceMS = complete(command);
                        command = [queue commandBuffer];
                        [scaler encodeToCommandBuffer:command];
                        double upscaleMS = complete(command);
                        if (frame >= 5) { traceTimes.push_back(traceMS); upscaleTimes.push_back(upscaleMS); }
                    }
                }
                validate(device, queue, input);
                validate(device, queue, output);
                [presets addObject:@{@"preset": names[preset], @"inputWidth": @(iw), @"inputHeight": @(ih),
                    @"outputWidth": @(width), @"outputHeight": @(height), @"frames": @(frames),
                    @"traceGpuMs": statistics(traceTimes), @"spatialUpscaleGpuMs": statistics(upscaleTimes),
                    @"inputAndOutputReadbackPassed": @YES}];
            }
        }
        BOOL denoised = NO;
        if (@available(macOS 26.0, *)) denoised = [MTLFXTemporalDenoisedScalerDescriptor supportsDevice:device];
        NSDictionary *report = @{@"device": device.name, @"os": NSProcessInfo.processInfo.operatingSystemVersionString,
            @"supportsRaytracing": @(device.supportsRaytracing),
            @"supportsApple9": @([device supportsFamily:MTLGPUFamilyApple9]),
            @"supportsTemporalScaler": @([MTLFXTemporalScalerDescriptor supportsDevice:device]),
            @"supportsTemporalDenoisedScaler": @(denoised),
            @"syntheticControlOnly": @YES, @"minecraftVerified": @NO,
            @"temporalEncodingTested": @NO, @"warmupFrames": @5,
            @"blasBuildCount": @1, @"tlasBuildCount": @1, @"scalerCreations": @3,
            @"blasBuildGpuMs": @(blasMS), @"tlasBuildGpuMs": @(tlasMS), @"compactionGpuMs": @(compactMS),
            @"originalBlasBytes": @(originalBytes), @"compactedBlasBytes": @(compactBytes), @"presets": presets};
        NSData *json = [NSJSONSerialization dataWithJSONObject:report options:NSJSONWritingPrettyPrinted error:&error];
        require(json && [json writeToFile:@(argv[5]) options:NSDataWritingAtomic error:&error], "Report write failed");
        puts([[NSString alloc] initWithData:json encoding:NSUTF8StringEncoding].UTF8String);
    }
    return 0;
}
