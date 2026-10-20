/* Launcher-owned pacing for Wine's Metal-backed views. */
#import <QuartzCore/QuartzCore.h>
#import <AppKit/AppKit.h>
#import <objc/runtime.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include <mach/mach.h>
#include <unistd.h>

static BOOL performance_trace_enabled(void)
{
    const char *value = getenv("BOM_METAL_PERFORMANCE_TRACE");
    return value && !strcmp(value, "1");
}

static void report_memory(const char *reason, double seconds)
{
    task_vm_info_data_t memory = {0};
    mach_msg_type_number_t count = TASK_VM_INFO_COUNT;
    if (task_info(mach_task_self(), TASK_VM_INFO, (task_info_t)&memory, &count) == KERN_SUCCESS) {
        fprintf(stderr, "BOM_METAL_MEMORY pid=%d monotonic=%.3f reason=%s seconds=%.3f footprintBytes=%llu residentBytes=%llu\n",
                getpid(), CACurrentMediaTime(), reason, seconds,
                (unsigned long long)memory.phys_footprint, (unsigned long long)memory.resident_size);
    }
}

static BOOL is_wine_layer(CAMetalLayer *layer)
{
    if (!strcmp(class_getName(object_getClass(layer)), "WineMetalLayer")) return YES;
    // Community mcSoda uses a plain CAMetalLayer backed by WineMetalView.
    id delegate = layer.delegate;
    return delegate && !strcmp(class_getName(object_getClass(delegate)), "WineMetalView");
}

/* Report AppKit state on its main thread, without taking a screen capture.
 * Neither fullscreen geometry nor these flags prove actual Direct scanout. */
static void observe_window(CAMetalLayer *layer)
{
    static char observerKey, stateKey;
    @synchronized(layer) {
        if (objc_getAssociatedObject(layer, &observerKey)) return;
        objc_setAssociatedObject(layer, &observerKey, @YES, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    }
    __weak CAMetalLayer *weakLayer = layer;
    dispatch_async(dispatch_get_main_queue(), ^{
        __block double lastMemory = 0;
        [NSTimer scheduledTimerWithTimeInterval:1 repeats:YES block:^(NSTimer *timer) {
            CAMetalLayer *current = weakLayer;
            if (!current) { [timer invalidate]; return; }
            id delegate = current.delegate;
            if (![delegate isKindOfClass:[NSView class]]) return;
            NSView *view = delegate;
            NSWindow *window = view.window;
            if (!window || !window.screen) return;
            NSRect frame = [window convertRectToScreen:[view convertRect:view.bounds toView:nil]];
            NSRect screen = window.screen.frame;
            BOOL coversScreen = fabs(NSMinX(frame) - NSMinX(screen)) < 1 &&
                                fabs(NSMinY(frame) - NSMinY(screen)) < 1 &&
                                fabs(NSWidth(frame) - NSWidth(screen)) < 1 &&
                                fabs(NSHeight(frame) - NSHeight(screen)) < 1;
            NSString *state = [NSString stringWithFormat:@"nativeFullscreen=%d coversScreen=%d windowOpaque=%d layerOpaque=%d drawable=%.0f,%.0f screen=%@ viewOnScreen=%@ viewBounds=%@ contentsScale=%.1f screenScale=%.1f",
                !!(window.styleMask & NSWindowStyleMaskFullScreen), coversScreen,
                window.opaque, current.opaque, current.drawableSize.width, current.drawableSize.height,
                NSStringFromRect(screen), NSStringFromRect(frame), NSStringFromRect(view.bounds),
                current.contentsScale, window.screen.backingScaleFactor];
            if (![objc_getAssociatedObject(current, &stateKey) isEqual:state]) {
                fprintf(stderr, "BOM_METAL_WINDOW %s\n", state.UTF8String);
                objc_setAssociatedObject(current, &stateKey, state, OBJC_ASSOCIATION_COPY_NONATOMIC);
            }
            double now = CACurrentMediaTime();
            if (performance_trace_enabled() && now - lastMemory >= 5) {
                report_memory("sample", 0);
                lastMemory = now;
            }
        }];
    });
}

@interface CAMetalLayer (BlockintoshPacing)
- (id<CAMetalDrawable>) bom_nextDrawable;
- (void) bom_setDisplaySyncEnabled:(BOOL)enabled;
@end

@implementation CAMetalLayer (BlockintoshPacing)
+ (void)load
{
    method_exchangeImplementations(class_getInstanceMethod(self, @selector(nextDrawable)),
                                   class_getInstanceMethod(self, @selector(bom_nextDrawable)));
    method_exchangeImplementations(class_getInstanceMethod(self, @selector(setDisplaySyncEnabled:)),
                                   class_getInstanceMethod(self, @selector(bom_setDisplaySyncEnabled:)));
}

- (void)bom_setDisplaySyncEnabled:(BOOL)enabled
{
    if (is_wine_layer(self)) {
        const char *value = getenv("BOM_METAL_VSYNC");
        if (value && !strcmp(value, "0")) enabled = NO;
        else if (value && !strcmp(value, "1")) enabled = YES;
    }
    [self bom_setDisplaySyncEnabled:enabled];
}

- (id<CAMetalDrawable>)bom_nextDrawable
{
    // Wine rendering threads need not drain Cocoa's temporary objects each
    // frame. Keep our per-frame NSNumber/NSString objects within a local pool.
    @autoreleasepool {
        if (is_wine_layer(self)) {
            if (getenv("BOM_METAL_OPAQUE")) {
                // WineMetalView declares itself opaque but its plain CAMetalLayer
                // keeps Core Animation's non-opaque default. Fullscreen scanout
                // needs the layer's own opacity declaration, too.
                self.opaque = YES;
                self.presentsWithTransaction = NO;
            }
            if (getenv("BOM_METAL_SURFACE_TRACE") || performance_trace_enabled()) {
                observe_window(self);
                static char surfaceKey;
                unsigned long long state = ((unsigned long long)self.pixelFormat << 2) |
                                           (self.opaque ? 1 : 0) | (self.presentsWithTransaction ? 2 : 0);
                NSNumber *previous = objc_getAssociatedObject(self, &surfaceKey);
                if (!previous || previous.unsignedLongLongValue != state) {
                    fprintf(stderr, "BOM_METAL_SURFACE opaque=%d transaction=%d pixelFormat=%lu\n",
                            self.opaque, self.presentsWithTransaction, (unsigned long)self.pixelFormat);
                    objc_setAssociatedObject(self, &surfaceKey, @(state), OBJC_ASSOCIATION_RETAIN_NONATOMIC);
                }
            }
            /* Also apply after construction: Wine need not call the setter itself. */
            [self setDisplaySyncEnabled:self.displaySyncEnabled];
            const char *value = getenv("BOM_METAL_MAX_FPS");
            char *end = NULL;
            unsigned long fps = value ? strtoul(value, &end, 10) : 0;
            if (value && end != value && !*end && fps && fps <= 1000) {
                static char deadlineKey;
                @synchronized(self) {
                    double deadline = [objc_getAssociatedObject(self, &deadlineKey) doubleValue];
                    double now = CACurrentMediaTime(), interval = 1.0 / fps;
                    while (deadline > now) {
                        [NSThread sleepForTimeInterval:deadline - now];
                        now = CACurrentMediaTime();
                    }
                    deadline = !deadline || now - deadline >= interval ? now + interval : deadline + interval;
                    objc_setAssociatedObject(self, &deadlineKey, @(deadline), OBJC_ASSOCIATION_RETAIN_NONATOMIC);
                }
            }
        }
        /* Never hold the timing lock while waiting for the GPU. */
        BOOL trace = performance_trace_enabled() && is_wine_layer(self);
        double started = trace ? CACurrentMediaTime() : 0;
        if (trace) {
            static char lastAcquireKey;
            double previous;
            @synchronized(self) {
                previous = [objc_getAssociatedObject(self, &lastAcquireKey) doubleValue];
                objc_setAssociatedObject(self, &lastAcquireKey, @(started), OBJC_ASSOCIATION_RETAIN_NONATOMIC);
            }
            if (previous && started - previous >= 0.5)
                report_memory("frame-gap", started - previous);
        }
        id<CAMetalDrawable> drawable = [self bom_nextDrawable];
        if (trace) {
            double elapsed = CACurrentMediaTime() - started;
            if (elapsed >= 0.5) report_memory("nextDrawable-wait", elapsed);
        }
        if (getenv("BOM_METAL_GEOMETRY_TRACE") &&
            is_wine_layer(self)) {
            static char sizeKey;
            CGSize size = CGSizeMake(self.bounds.size.width * self.contentsScale,
                                     self.bounds.size.height * self.contentsScale);
            NSString *description = [NSString stringWithFormat:@"%.0f,%.0f", size.width, size.height];
            if (![objc_getAssociatedObject(self, &sizeKey) isEqual:description]) {
                fprintf(stderr, "BOM_METAL_VIEW size=%s\n", description.UTF8String);
                objc_setAssociatedObject(self, &sizeKey, description, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
            }
        }
        return drawable;
    }
}
@end
