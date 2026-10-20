// Opt-in MetalFX lifecycle diagnostics; optional private-output experiment.
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <MetalFX/MetalFX.h>
#import <objc/runtime.h>
#import <objc/message.h>
#include <mutex>
#include <unordered_map>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <atomic>

extern "C" bool BOMMetalFXEncodePrivateOutput(id, SEL, id<MTLCommandBuffer>, IMP);

namespace {
struct Key {
    Class cls;
    SEL selector;
    bool operator==(const Key& other) const { return cls == other.cls && selector == other.selector; }
};
struct Hash {
    size_t operator()(const Key& key) const { return (size_t)key.cls ^ (size_t)key.selector; }
};
struct Methods { std::recursive_mutex mutex; std::unordered_map<Key, IMP, Hash> originals; };
Methods& methods() { static Methods value; return value; }
char frameKey;
std::atomic<unsigned long> created{0}, encoded{0};
typedef id (*NewScaler)(id, SEL, id<MTLDevice>) __attribute__((ns_returns_retained));

IMP original(id object, SEL selector) {
    auto& state = methods();
    std::lock_guard<std::recursive_mutex> lock(state.mutex);
    for (Class cls = object_getClass(object); cls; cls = class_getSuperclass(cls)) {
        auto found = state.originals.find({cls, selector});
        if (found != state.originals.end()) return found->second;
    }
    std::abort();
}

void install(Class cls, SEL selector, IMP replacement) {
    if (!cls) return;
    auto& state = methods();
    std::lock_guard<std::recursive_mutex> lock(state.mutex);
    if (state.originals.count({cls, selector})) return;
    Method method = class_getInstanceMethod(cls, selector);
    if (!method || method_getImplementation(method) == replacement) return;
    state.originals[{cls, selector}] = method_getImplementation(method);
    if (!class_addMethod(cls, selector, replacement, method_getTypeEncoding(method)))
        method_setImplementation(class_getInstanceMethod(cls, selector), replacement);
}

NSUInteger dimension(id object, const char *name) {
    SEL selector = sel_registerName(name);
    if (![object respondsToSelector:selector]) return 0;
    return reinterpret_cast<NSUInteger (*)(id, SEL)>(objc_msgSend)(object, selector);
}

id<MTLTexture> inputTexture(id scaler, const char *name) {
    SEL selector = sel_registerName(name);
    if (![scaler respondsToSelector:selector]) return nil;
    return reinterpret_cast<id<MTLTexture> (*)(id, SEL)>(objc_msgSend)(scaler, selector);
}

void encode(id scaler, SEL selector, id<MTLCommandBuffer> command) {
    encoded.fetch_add(1, std::memory_order_relaxed);
    @autoreleasepool {
        NSUInteger frame;
        @synchronized(scaler) {
            frame = [objc_getAssociatedObject(scaler, &frameKey) unsignedIntegerValue] + 1;
            objc_setAssociatedObject(scaler, &frameKey, @(frame), OBJC_ASSOCIATION_RETAIN_NONATOMIC);
        }
        if (frame == 1 || frame % 120 == 0) {
            id<MTLTexture> color = inputTexture(scaler, "colorTexture");
            id<MTLTexture> output = inputTexture(scaler, "outputTexture");
            fprintf(stderr, "BOM_METALFX_ENCODE scaler=%p class=%s frame=%lu color=%lux%lu content=%lux%lu output=%lux%lu depth=%d motion=%d reactive=%d\n",
                (__bridge void *)scaler, class_getName(object_getClass(scaler)), (unsigned long)frame,
                (unsigned long)color.width, (unsigned long)color.height,
                (unsigned long)dimension(scaler, "inputContentWidth"), (unsigned long)dimension(scaler, "inputContentHeight"),
                (unsigned long)output.width, (unsigned long)output.height,
                inputTexture(scaler, "depthTexture") != nil, inputTexture(scaler, "motionTexture") != nil,
                inputTexture(scaler, "reactiveMaskTexture") != nil);
        }
        IMP implementation = original(scaler, selector);
        if (!BOMMetalFXEncodePrivateOutput(scaler, selector, command, implementation))
            reinterpret_cast<void (*)(id, SEL, id<MTLCommandBuffer>)>(implementation)(scaler, selector, command);
    }
}

__attribute__((ns_returns_retained)) id create(id descriptor, SEL selector, id<MTLDevice> device) {
    id scaler = reinterpret_cast<NewScaler>(original(descriptor, selector))(descriptor, selector, device);
    fprintf(stderr, "BOM_METALFX_CREATE descriptor=%s input=%lux%lu output=%lux%lu success=%d scaler=%p\n",
        class_getName(object_getClass(descriptor)),
        (unsigned long)dimension(descriptor, "inputWidth"), (unsigned long)dimension(descriptor, "inputHeight"),
        (unsigned long)dimension(descriptor, "outputWidth"), (unsigned long)dimension(descriptor, "outputHeight"),
        scaler != nil, (__bridge void *)scaler);
    if (scaler) {
        created.fetch_add(1, std::memory_order_relaxed);
        install(object_getClass(scaler), @selector(encodeToCommandBuffer:), (IMP)encode);
    }
    return scaler;
}

void summary() {
    fprintf(stderr, "BOM_METALFX_SUMMARY created=%lu encoded=%lu\n",
        created.load(std::memory_order_relaxed), encoded.load(std::memory_order_relaxed));
}
}

@interface BlockintoshMetalFXTrace : NSObject
@end
@implementation BlockintoshMetalFXTrace
+ (void)load {
    const char *enabled = getenv("BOM_METALFX_TRACE");
    if (!enabled || strcmp(enabled, "1")) return;
    std::atexit(summary);
    install([MTLFXSpatialScalerDescriptor class], @selector(newSpatialScalerWithDevice:), (IMP)create);
    install([MTLFXTemporalScalerDescriptor class], @selector(newTemporalScalerWithDevice:), (IMP)create);
    install(NSClassFromString(@"MTLFXTemporalDenoisedScalerDescriptor"),
            sel_registerName("newTemporalDenoisedScalerWithDevice:"), (IMP)create);
    const char *compatibility = getenv("BOM_METALFX_PRIVATE_OUTPUT");
    fprintf(stderr, "BOM_METALFX_TRACE enabled (creation and encode sizes; private-output experiment=%d)\n",
        compatibility && !strcmp(compatibility, "1"));
}
@end
