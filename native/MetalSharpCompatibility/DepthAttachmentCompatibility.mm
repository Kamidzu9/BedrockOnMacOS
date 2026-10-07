// MetalSharp diagnostic bridge for Vulkan's unused depth/stencil attachments.
// Preserve the shader and render state; specialize only omitted attachment formats.
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <QuartzCore/CAMetalLayer.h>
#import <objc/runtime.h>
#include <mutex>
#include <unordered_map>
#include <cstdio>
#include <atomic>
#include <cstdlib>
#include <cstring>

namespace {
struct MethodKey {
    Class cls;
    SEL selector;
    bool operator==(const MethodKey &other) const { return cls == other.cls && selector == other.selector; }
};
struct MethodHash {
    size_t operator()(const MethodKey &key) const {
        return reinterpret_cast<size_t>(key.cls) ^ reinterpret_cast<size_t>(key.selector);
    }
};
std::recursive_mutex methodMutex;
std::unordered_map<MethodKey, IMP, MethodHash> originalMethods;
char pipelineDescriptorKey, attachmentFormatsKey, pipelineVariantsKey;
std::atomic<unsigned long> queuedFrames{0}, completedFrames{0};
std::atomic<unsigned long> presentedDrawables{0};
typedef id (*NewPipelineFn)(id, SEL, MTLRenderPipelineDescriptor *, NSError **) __attribute__((ns_returns_retained));
typedef id (*NewPipelineReflectionFn)(id, SEL, MTLRenderPipelineDescriptor *, MTLPipelineOption,
    MTLRenderPipelineReflection **, NSError **) __attribute__((ns_returns_retained));
typedef id (*NewQueueFn)(id, SEL) __attribute__((ns_returns_retained));
typedef id (*NewQueueCountFn)(id, SEL, NSUInteger) __attribute__((ns_returns_retained));

IMP original(id object, SEL selector) {
    std::lock_guard<std::recursive_mutex> lock(methodMutex);
    for (Class cls = object_getClass(object); cls; cls = class_getSuperclass(cls)) {
        auto found = originalMethods.find({cls, selector});
        if (found != originalMethods.end()) return found->second;
    }
    std::abort(); // Every replacement is installed together with its original.
}

void installClass(Class cls, SEL selector, IMP replacement) {
    if (!cls) return;
    std::lock_guard<std::recursive_mutex> lock(methodMutex);
    if (originalMethods.count({cls, selector})) return;
    Method method = class_getInstanceMethod(cls, selector);
    if (!method) return;
    IMP implementation = method_getImplementation(method);
    if (implementation == replacement) return; // Already covered by a parent class.
    originalMethods[{cls, selector}] = implementation;
    if (!class_addMethod(cls, selector, replacement, method_getTypeEncoding(method)))
        method_setImplementation(class_getInstanceMethod(cls, selector), replacement);
}

void install(id object, SEL selector, IMP replacement) {
    if (object) installClass(object_getClass(object), selector, replacement);
}

void capturePipeline(id pipeline, MTLRenderPipelineDescriptor *descriptor) {
    if (pipeline && descriptor)
        objc_setAssociatedObject(pipeline, &pipelineDescriptorKey, [descriptor copy], OBJC_ASSOCIATION_RETAIN_NONATOMIC);
}

__attribute__((ns_returns_retained)) id createPipeline(id self, SEL selector, MTLRenderPipelineDescriptor *descriptor, NSError **error) {
    auto call = reinterpret_cast<NewPipelineFn>(original(self, selector));
    id result = call(self, selector, descriptor, error);
    capturePipeline(result, descriptor);
    return result;
}

__attribute__((ns_returns_retained)) id createPipelineReflection(id self, SEL selector, MTLRenderPipelineDescriptor *descriptor,
        MTLPipelineOption options, MTLRenderPipelineReflection **reflection, NSError **error) {
    auto call = reinterpret_cast<NewPipelineReflectionFn>(original(self, selector));
    id result = call(self, selector, descriptor, options, reflection, error);
    capturePipeline(result, descriptor);
    return result;
}

void createPipelineAsync(id self, SEL selector, MTLRenderPipelineDescriptor *descriptor,
        void (^completion)(id<MTLRenderPipelineState>, NSError *)) {
    auto call = reinterpret_cast<void (*)(id, SEL, MTLRenderPipelineDescriptor *,
        void (^)(id<MTLRenderPipelineState>, NSError *))>(original(self, selector));
    MTLRenderPipelineDescriptor *saved = [descriptor copy];
    call(self, selector, descriptor, ^(id<MTLRenderPipelineState> pipeline, NSError *error) {
        capturePipeline(pipeline, saved);
        if (completion) completion(pipeline, error);
    });
}

void createPipelineReflectionAsync(id self, SEL selector, MTLRenderPipelineDescriptor *descriptor,
        MTLPipelineOption options,
        void (^completion)(id<MTLRenderPipelineState>, MTLRenderPipelineReflection *, NSError *)) {
    auto call = reinterpret_cast<void (*)(id, SEL, MTLRenderPipelineDescriptor *, MTLPipelineOption,
        void (^)(id<MTLRenderPipelineState>, MTLRenderPipelineReflection *, NSError *))>(original(self, selector));
    MTLRenderPipelineDescriptor *saved = [descriptor copy];
    call(self, selector, descriptor, options,
        ^(id<MTLRenderPipelineState> pipeline, MTLRenderPipelineReflection *reflection, NSError *error) {
            capturePipeline(pipeline, saved);
            if (completion) completion(pipeline, reflection, error);
        });
}

void bindPipeline(id self, SEL selector, id<MTLRenderPipelineState> pipeline) {
    NSArray<NSNumber *> *formats = objc_getAssociatedObject(self, &attachmentFormatsKey);
    MTLRenderPipelineDescriptor *descriptor = objc_getAssociatedObject(pipeline, &pipelineDescriptorKey);
    id<MTLRenderPipelineState> selected = pipeline;
    if (formats && descriptor) {
        MTLPixelFormat depth = static_cast<MTLPixelFormat>(formats[0].unsignedIntegerValue);
        MTLPixelFormat stencil = static_cast<MTLPixelFormat>(formats[1].unsignedIntegerValue);
        bool patchDepth = descriptor.depthAttachmentPixelFormat == MTLPixelFormatInvalid && depth != MTLPixelFormatInvalid;
        bool patchStencil = descriptor.stencilAttachmentPixelFormat == MTLPixelFormatInvalid && stencil != MTLPixelFormatInvalid;
        if (patchDepth || patchStencil) {
            NSString *key = [NSString stringWithFormat:@"%lu/%lu", (unsigned long)depth, (unsigned long)stencil];
            @synchronized (pipeline) {
                NSMutableDictionary *variants = objc_getAssociatedObject(pipeline, &pipelineVariantsKey);
                if (!variants) {
                    variants = [NSMutableDictionary dictionary];
                    objc_setAssociatedObject(pipeline, &pipelineVariantsKey, variants, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
                }
                selected = variants[key];
                if (!selected) {
                    MTLRenderPipelineDescriptor *variant = [descriptor copy];
                    if (patchDepth) variant.depthAttachmentPixelFormat = depth;
                    if (patchStencil) variant.stencilAttachmentPixelFormat = stencil;
                    NSError *error = nil;
                    selected = [pipeline.device newRenderPipelineStateWithDescriptor:variant error:&error];
                    if (selected) {
                        variants[key] = selected;
                        fprintf(stderr, "[BOM-Metal] specialized unused attachments depth=%lu stencil=%lu pipeline=%s\n",
                            (unsigned long)depth, (unsigned long)stencil, pipeline.label.UTF8String ?: "unlabelled");
                    } else {
                        fprintf(stderr, "[BOM-Metal] attachment specialization failed: %s\n", error.description.UTF8String);
                        selected = pipeline;
                    }
                }
            }
        }
    }
    auto call = reinterpret_cast<void (*)(id, SEL, id<MTLRenderPipelineState>)>(original(self, selector));
    call(self, selector, selected);
}

id createRenderEncoder(id self, SEL selector, MTLRenderPassDescriptor *descriptor) {
    auto call = reinterpret_cast<id (*)(id, SEL, MTLRenderPassDescriptor *)>(original(self, selector));
    id encoder = call(self, selector, descriptor);
    if (encoder) {
        NSArray *formats = @[@(descriptor.depthAttachment.texture.pixelFormat), @(descriptor.stencilAttachment.texture.pixelFormat)];
        objc_setAssociatedObject(encoder, &attachmentFormatsKey, formats, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
        install(encoder, @selector(setRenderPipelineState:), reinterpret_cast<IMP>(bindPipeline));
    }
    return encoder;
}

void tracePresentation(id<MTLCommandBuffer> buffer) {
    unsigned long queued = ++queuedFrames;
    if (queued == 1 || queued % 60 == 0)
        fprintf(stderr, "[BOM-Metal] presentation queued=%lu completed=%lu\n", queued, completedFrames.load());
    [buffer addCompletedHandler:^(id<MTLCommandBuffer> completed) {
        if (completed.status == MTLCommandBufferStatusCompleted) {
            unsigned long frames = ++completedFrames;
            if (frames == 1 || frames % 60 == 0)
                fprintf(stderr, "[BOM-Metal] presentation completed=%lu\n", frames);
        } else {
            fprintf(stderr, "[BOM-Metal] presentation failed: %s\n", completed.error.description.UTF8String);
        }
    }];
}

void presentDrawable(id self, SEL selector, id<MTLDrawable> drawable) {
    tracePresentation(self);
    auto call = reinterpret_cast<void (*)(id, SEL, id<MTLDrawable>)>(original(self, selector));
    call(self, selector, drawable);
}

void presentDrawableTime(id self, SEL selector, id<MTLDrawable> drawable, CFTimeInterval time) {
    tracePresentation(self);
    auto call = reinterpret_cast<void (*)(id, SEL, id<MTLDrawable>, CFTimeInterval)>(original(self, selector));
    call(self, selector, drawable, time);
}

void observeCommandBuffer(id buffer) {
    install(buffer, @selector(renderCommandEncoderWithDescriptor:), reinterpret_cast<IMP>(createRenderEncoder));
    static bool traceFrames = std::getenv("BOM_METAL_TRACE_FRAMES") &&
        std::strcmp(std::getenv("BOM_METAL_TRACE_FRAMES"), "1") == 0;
    if (traceFrames) {
        install(buffer, @selector(presentDrawable:), reinterpret_cast<IMP>(presentDrawable));
        install(buffer, @selector(presentDrawable:atTime:), reinterpret_cast<IMP>(presentDrawableTime));
        install(buffer, @selector(presentDrawable:afterMinimumDuration:), reinterpret_cast<IMP>(presentDrawableTime));
    }
}

id createCommandBuffer(id self, SEL selector) {
    auto call = reinterpret_cast<id (*)(id, SEL)>(original(self, selector));
    id buffer = call(self, selector);
    observeCommandBuffer(buffer);
    return buffer;
}

id createCommandBufferDescriptor(id self, SEL selector, MTLCommandBufferDescriptor *descriptor) {
    auto call = reinterpret_cast<id (*)(id, SEL, MTLCommandBufferDescriptor *)>(original(self, selector));
    id buffer = call(self, selector, descriptor);
    observeCommandBuffer(buffer);
    return buffer;
}

void observeQueue(id queue) {
    install(queue, @selector(commandBuffer), reinterpret_cast<IMP>(createCommandBuffer));
    install(queue, @selector(commandBufferWithUnretainedReferences), reinterpret_cast<IMP>(createCommandBuffer));
    install(queue, @selector(commandBufferWithDescriptor:), reinterpret_cast<IMP>(createCommandBufferDescriptor));
}

id nextDrawable(id self, SEL selector) {
    auto call = reinterpret_cast<id (*)(id, SEL)>(original(self, selector));
    id<MTLDrawable> drawable = call(self, selector);
    if (drawable) {
        [drawable addPresentedHandler:^(id<MTLDrawable> presented) {
            if (presented.presentedTime <= 0) return;
            unsigned long count = ++presentedDrawables;
            if (count == 1 || count % 60 == 0)
                fprintf(stderr, "[BOM-Metal] drawable presented=%lu time=%.6f\n", count, presented.presentedTime);
        }];
    }
    return drawable;
}

__attribute__((ns_returns_retained)) id createQueue(id self, SEL selector) {
    auto call = reinterpret_cast<NewQueueFn>(original(self, selector));
    id queue = call(self, selector);
    observeQueue(queue);
    return queue;
}

__attribute__((ns_returns_retained)) id createQueueCount(id self, SEL selector, NSUInteger count) {
    auto call = reinterpret_cast<NewQueueCountFn>(original(self, selector));
    id queue = call(self, selector, count);
    observeQueue(queue);
    return queue;
}

void observeDevice(id device) {
    install(device, @selector(newRenderPipelineStateWithDescriptor:error:), reinterpret_cast<IMP>(createPipeline));
    install(device, @selector(newRenderPipelineStateWithDescriptor:options:reflection:error:), reinterpret_cast<IMP>(createPipelineReflection));
    install(device, @selector(newRenderPipelineStateWithDescriptor:completionHandler:), reinterpret_cast<IMP>(createPipelineAsync));
    install(device, @selector(newRenderPipelineStateWithDescriptor:options:completionHandler:), reinterpret_cast<IMP>(createPipelineReflectionAsync));
    install(device, @selector(newCommandQueue), reinterpret_cast<IMP>(createQueue));
    install(device, @selector(newCommandQueueWithMaxCommandBufferCount:), reinterpret_cast<IMP>(createQueueCount));
    if (std::getenv("BOM_METAL_TRACE_FRAMES") && std::strcmp(std::getenv("BOM_METAL_TRACE_FRAMES"), "1") == 0)
        installClass([CAMetalLayer class], @selector(nextDrawable), reinterpret_cast<IMP>(nextDrawable));
}
} // namespace

extern "C" __attribute__((ns_returns_retained)) id<MTLDevice> BOMCreateSystemDefaultDevice() {
    id<MTLDevice> device = MTLCreateSystemDefaultDevice();
    observeDevice(device);
    return device;
}

extern "C" __attribute__((ns_returns_retained)) NSArray<id<MTLDevice>> *BOMCopyAllDevices() {
    NSArray<id<MTLDevice>> *devices = MTLCopyAllDevices();
    for (id device in devices) observeDevice(device);
    return devices;
}

// dyld interposition applies only to processes launched with this explicit dylib.
__attribute__((used, section("__DATA,__interpose"))) static const struct {
    const void *replacement;
    const void *replacee;
} interpositions[] = {
    {reinterpret_cast<const void *>(BOMCreateSystemDefaultDevice), reinterpret_cast<const void *>(MTLCreateSystemDefaultDevice)},
    {reinterpret_cast<const void *>(BOMCopyAllDevices), reinterpret_cast<const void *>(MTLCopyAllDevices)},
};
