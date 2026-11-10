/* Launcher-owned pacing for Wine's Metal-backed views. */
#import <QuartzCore/QuartzCore.h>
#import <Metal/Metal.h>
#import <AppKit/AppKit.h>
#import <objc/runtime.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include <mach/mach.h>
#include <mach/mach_host.h>
#include <mach/mach_time.h>
#include <unistd.h>
#include <stdatomic.h>
#include <os/lock.h>

extern BOOL bom_hang_enabled(void);
extern void bom_hang_device(id<MTLDevice> device);
extern void bom_hang_window(NSWindow *window);
extern void bom_hang_tick(void);
extern void bom_hang_drawable(id<MTLDrawable> drawable);

@interface BOMLatencySample : NSObject {
@public
    double start, previous, intervalTotal, intervalMax, limiterTotal, drawableTotal, drawableMax;
    unsigned frames, intervals;
}
@end
@implementation BOMLatencySample
@end

static BOOL latency_trace_enabled(void)
{
    const char *value = getenv("BOM_INPUT_LATENCY_TRACE");
    return value && !strcmp(value, "1");
}

static void trace_frame_latency(CAMetalLayer *layer, double entry, double acquire, double finished)
{
    static char sampleKey;
    @synchronized(layer) {
        BOMLatencySample *sample = objc_getAssociatedObject(layer, &sampleKey);
        if (!sample) {
            sample = [BOMLatencySample new];
            sample->start = entry;
            objc_setAssociatedObject(layer, &sampleKey, sample, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
        }
        if (sample->previous) {
            double interval = finished - sample->previous;
            sample->intervalTotal += interval;
            sample->intervalMax = fmax(sample->intervalMax, interval);
            sample->intervals++;
        }
        sample->previous = finished;
        sample->frames++;
        sample->limiterTotal += acquire - entry;
        sample->drawableTotal += finished - acquire;
        sample->drawableMax = fmax(sample->drawableMax, finished - acquire);
        if (finished - sample->start < 1) return;
        fprintf(stderr, "BOM_INPUT_FRAMES layer=%p spanSeconds=%.3f frames=%u intervalMeanMs=%.3f intervalMaxMs=%.3f helperMeanMs=%.3f drawableMeanMs=%.3f drawableMaxMs=%.3f vsync=%d drawableCount=%lu\n",
            (__bridge void *)layer, finished - sample->start, sample->frames,
            sample->intervals ? 1000 * sample->intervalTotal / sample->intervals : 0,
            1000 * sample->intervalMax, 1000 * sample->limiterTotal / sample->frames,
            1000 * sample->drawableTotal / sample->frames, 1000 * sample->drawableMax,
            layer.displaySyncEnabled, (unsigned long)layer.maximumDrawableCount);
        sample->start = finished;
        sample->frames = sample->intervals = 0;
        sample->intervalTotal = sample->intervalMax = sample->limiterTotal = 0;
        sample->drawableTotal = sample->drawableMax = 0;
    }
}

/* One summary line per second instead of one line per presented frame. */
static void trace_present(double age)
{
    static os_unfair_lock lock = OS_UNFAIR_LOCK_INIT;
    static double start, total, maximum;
    static unsigned count;
    double now = CACurrentMediaTime();
    os_unfair_lock_lock(&lock);
    if (!start) start = now;
    total += age;
    maximum = fmax(maximum, age);
    count++;
    if (now - start >= 1) {
        fprintf(stderr, "BOM_INPUT_PRESENT spanSeconds=%.3f frames=%u acquireToPresentMeanMs=%.3f acquireToPresentMaxMs=%.3f\n",
                now - start, count, 1000 * total / count, 1000 * maximum);
        start = now;
        total = maximum = 0;
        count = 0;
    }
    os_unfair_lock_unlock(&lock);
}

static BOOL performance_trace_enabled(void)
{
    const char *value = getenv("BOM_METAL_PERFORMANCE_TRACE");
    return bom_hang_enabled() || (value && !strcmp(value, "1"));
}

/* The Metal device behind the game's layer, so the memory line can separate
 * Metal's own allocations from the rest of the footprint. phys_footprint
 * counts GPU and IOKit memory next to the ordinary heap, which is why the
 * footprint alone cannot say which of the two grew. Retained once and never
 * released: the device outlives every frame, and this is a debug build. */
static void * _Atomic traced_device;

static void remember_device(id<MTLDevice> device)
{
    bom_hang_device(device);
    if (!device || atomic_load(&traced_device)) return;
    void *expected = NULL;
    /* Held as a void * so the atomic stays outside ARC's ownership rules. */
    if (atomic_compare_exchange_strong(&traced_device, &expected, (__bridge void *)device))
        CFRetain((CFTypeRef)device);
}

static void report_memory(const char *reason, double seconds)
{
    task_vm_info_data_t memory = {0};
    mach_msg_type_number_t count = TASK_VM_INFO_COUNT;
    if (task_info(mach_task_self(), TASK_VM_INFO, (task_info_t)&memory, &count) != KERN_SUCCESS)
        return;
    /* -1 distinguishes "no device seen yet" from a genuine zero. */
    long long allocated = -1;
    id<MTLDevice> device = (__bridge id<MTLDevice>)atomic_load(&traced_device);
    if (device) allocated = (long long)device.currentAllocatedSize;
    /* internal is the process's own anonymous memory, compressed is what the
     * compressor already holds for it, external is file-backed. A burst that
     * lands in metalAllocatedBytes is renderer-side; one that lands in
     * internalBytes is the game's own heap. */
    fprintf(stderr, "BOM_METAL_MEMORY pid=%d monotonic=%.3f reason=%s seconds=%.3f "
            "footprintBytes=%llu residentBytes=%llu metalAllocatedBytes=%lld "
            "internalBytes=%llu compressedBytes=%llu externalBytes=%llu\n",
            getpid(), CACurrentMediaTime(), reason, seconds,
            (unsigned long long)memory.phys_footprint, (unsigned long long)memory.resident_size,
            allocated, (unsigned long long)memory.internal,
            (unsigned long long)memory.compressed, (unsigned long long)memory.external);
}

/* Freeze watchdog. The frame-gap report above only fires once rendering
 * resumes, so it says a stall happened but never where the process was stuck.
 * This notices the stall while it is still in progress.
 *
 * These counters do not unwind stacks. The opt-in Python supervisor also
 * captures a bounded sample, preserving raw Wine syscall registers separately.
 * Earlier sample results require care: the game is x86-64 under
 * Rosetta, and an unreliable unwind can show every thread
 * came back as 500 frames of __wine_syscall_dispatcher over one wait. These
 * readings are kernel accounting instead, which Rosetta does not affect:
 * system-wide paging and compressor counters, the task's own CPU time, and
 * each thread's run state. Together they separate the two candidate causes.
 * Memory pressure: decompressions and pageins jump while CPU time barely
 * moves and no thread is running. A lock or a compute hitch: CPU time climbs,
 * or a thread sits in TH_STATE_RUNNING. */
static _Atomic double last_drawable_time;
static _Atomic int freeze_in_progress;
static _Atomic int freeze_reports;
static dispatch_source_t freeze_timer;

#define FREEZE_SECONDS 2.0
#define FREEZE_REPORT_LIMIT 5

/* Counters read at the last completed frame, so the deltas below cover the
 * stall itself rather than an arbitrary window inside it. */
struct freeze_baseline {
    double captured;
    uint64_t compressions, decompressions, pageins, pageouts, faults;
    uint64_t cpu_nanoseconds;
    unsigned compressor_pages, free_pages;
};

static struct freeze_baseline freeze_before;
static os_unfair_lock freeze_lock = OS_UNFAIR_LOCK_INIT;

static uint64_t task_cpu_nanoseconds(void)
{
    task_absolutetime_info_data_t info = {0};
    mach_msg_type_number_t count = TASK_ABSOLUTETIME_INFO_COUNT;
    if (task_info(mach_task_self(), TASK_ABSOLUTETIME_INFO, (task_info_t)&info, &count) != KERN_SUCCESS)
        return 0;
    /* Includes threads that have already exited, so a stall cannot hide work
     * by finishing and tearing its thread down before the watchdog looks. */
    static mach_timebase_info_data_t timebase;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ mach_timebase_info(&timebase); });
    if (!timebase.denom) return 0;
    __uint128_t ticks = (__uint128_t)info.total_user + info.total_system;
    return (uint64_t)(ticks * timebase.numer / timebase.denom);
}

static BOOL read_baseline(struct freeze_baseline *out)
{
    vm_statistics64_data_t vm = {0};
    mach_msg_type_number_t count = HOST_VM_INFO64_COUNT;
    if (host_statistics64(mach_host_self(), HOST_VM_INFO64, (host_info64_t)&vm, &count) != KERN_SUCCESS)
        return NO;
    out->captured = CACurrentMediaTime();
    out->compressions = vm.compressions;
    out->decompressions = vm.decompressions;
    out->pageins = vm.pageins;
    out->pageouts = vm.pageouts;
    out->faults = vm.faults;
    out->compressor_pages = vm.compressor_page_count;
    out->free_pages = vm.free_count;
    out->cpu_nanoseconds = task_cpu_nanoseconds();
    return YES;
}

/* Called from the frame heartbeat, so this snapshot predates any stall. */
static void record_freeze_baseline(void)
{
    struct freeze_baseline now;
    if (!read_baseline(&now)) return;
    os_unfair_lock_lock(&freeze_lock);
    freeze_before = now;
    os_unfair_lock_unlock(&freeze_lock);
}

/* Per-thread run states. Nothing here unwinds a stack, so Rosetta's
 * translated frames do not matter: the counts come from the kernel. */
static void report_thread_states(void)
{
    thread_act_array_t threads = NULL;
    mach_msg_type_number_t total = 0;
    if (task_threads(mach_task_self(), &threads, &total) != KERN_SUCCESS) return;
    unsigned running = 0, stopped = 0, waiting = 0, uninterruptible = 0, halted = 0, other = 0;
    char busiest[512] = "";
    size_t used = 0;
    for (mach_msg_type_number_t i = 0; i < total; i++) {
        thread_basic_info_data_t info = {0};
        mach_msg_type_number_t count = THREAD_BASIC_INFO_COUNT;
        if (thread_info(threads[i], THREAD_BASIC_INFO, (thread_info_t)&info, &count) != KERN_SUCCESS)
            continue;
        switch (info.run_state) {
            case TH_STATE_RUNNING: running++; break;
            case TH_STATE_STOPPED: stopped++; break;
            case TH_STATE_WAITING: waiting++; break;
            case TH_STATE_UNINTERRUPTIBLE: uninterruptible++; break;
            case TH_STATE_HALTED: halted++; break;
            default: other++; break;
        }
        /* Name the threads that are actually on a core: with memory pressure
         * this list is empty, with a spin or a compute hitch it is not. */
        if (info.run_state == TH_STATE_RUNNING && used < sizeof(busiest) - 64)
            used += (size_t)snprintf(busiest + used, sizeof(busiest) - used, "%s%u/cpu=%d/sec=%u",
                                     used ? "," : "", (unsigned)threads[i],
                                     info.cpu_usage, (unsigned)info.user_time.seconds);
        mach_port_deallocate(mach_task_self(), threads[i]);
    }
    vm_deallocate(mach_task_self(), (vm_address_t)threads, total * sizeof(thread_act_t));
    fprintf(stderr, "BOM_METAL_FREEZE_THREADS pid=%d total=%u running=%u waiting=%u uninterruptible=%u stopped=%u halted=%u other=%u onCpu=[%s]\n",
            getpid(), (unsigned)total, running, waiting, uninterruptible, stopped, halted, other, busiest);
}

static void capture_freeze(double elapsed)
{
    if (atomic_fetch_add(&freeze_reports, 1) >= FREEZE_REPORT_LIMIT) return;
    report_memory("freeze-detected", elapsed);

    struct freeze_baseline before, now;
    os_unfair_lock_lock(&freeze_lock);
    before = freeze_before;
    os_unfair_lock_unlock(&freeze_lock);
    if (before.captured <= 0 || !read_baseline(&now)) {
        fprintf(stderr, "BOM_METAL_FREEZE_BEGIN pid=%d seconds=%.3f counters=unavailable\n", getpid(), elapsed);
        report_thread_states();
        return;
    }

    double span = now.captured - before.captured;
    uint64_t cpu = now.cpu_nanoseconds > before.cpu_nanoseconds
                 ? now.cpu_nanoseconds - before.cpu_nanoseconds : 0;
    /* cpuBusyCores is CPU-seconds burned per wall second across the whole
     * process: near zero means the stall is not our own work. */
    fprintf(stderr, "BOM_METAL_FREEZE_BEGIN pid=%d seconds=%.3f spanSeconds=%.3f "
            "cpuNanoseconds=%llu cpuBusyCores=%.2f decompressions=%llu compressions=%llu "
            "pageins=%llu pageouts=%llu faults=%llu compressorPages=%u freePages=%u\n",
            getpid(), elapsed, span,
            (unsigned long long)cpu, span > 0 ? (double)cpu / (span * 1e9) : 0.0,
            (unsigned long long)(now.decompressions - before.decompressions),
            (unsigned long long)(now.compressions - before.compressions),
            (unsigned long long)(now.pageins - before.pageins),
            (unsigned long long)(now.pageouts - before.pageouts),
            (unsigned long long)(now.faults - before.faults),
            now.compressor_pages, now.free_pages);
    report_thread_states();
}

static void start_freeze_watchdog(void)
{
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        dispatch_queue_t queue = dispatch_queue_create("dev.bedrockonmacos.freeze-watchdog", DISPATCH_QUEUE_SERIAL);
        freeze_timer = dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER, 0, 0, queue);
        dispatch_source_set_timer(freeze_timer, dispatch_time(DISPATCH_TIME_NOW, 0),
                                  500ull * NSEC_PER_MSEC, 100ull * NSEC_PER_MSEC);
        dispatch_source_set_event_handler(freeze_timer, ^{
            bom_hang_tick();
            double last = atomic_load(&last_drawable_time);
            if (last <= 0) return;
            double elapsed = CACurrentMediaTime() - last;
            if (elapsed >= FREEZE_SECONDS && !atomic_exchange(&freeze_in_progress, 1))
                capture_freeze(elapsed);
        });
        dispatch_resume(freeze_timer);
        fprintf(stderr, "BOM_METAL_FREEZE_WATCHDOG armed threshold=%.1fs limit=%d\n",
                FREEZE_SECONDS, FREEZE_REPORT_LIMIT);
    });
}

/* Mullion attaches its own layer without setting a CALayer delegate. Track
 * that explicit attachment without changing the renderer's delegate/lifetime. */
static char wine_view_key;
@interface BOMMetalLayerOwner : NSObject
@property(weak) NSView *view;
@end
@implementation BOMMetalLayerOwner
@end

@interface NSView (BlockintoshMetalOwner)
- (void)bom_setLayer:(CALayer *)layer;
@end
@implementation NSView (BlockintoshMetalOwner)
+ (void)load
{
    method_exchangeImplementations(class_getInstanceMethod(self, @selector(setLayer:)),
                                   class_getInstanceMethod(self, @selector(bom_setLayer:)));
}
- (void)bom_setLayer:(CALayer *)layer
{
    [self bom_setLayer:layer];
    if (layer && [layer isKindOfClass:[CAMetalLayer class]] &&
        !strcmp(class_getName([self class]), "MullionMetalView")) {
        BOMMetalLayerOwner *owner = [BOMMetalLayerOwner new];
        owner.view = self;
        objc_setAssociatedObject(layer, &wine_view_key, owner, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    }
}
@end

static BOOL is_wine_layer(CAMetalLayer *layer)
{
    if (objc_getAssociatedObject(layer, &wine_view_key)) return YES;
    /* -class, not object_getClass: KVO swaps in NSKVONotifying_* subclasses
     * after the first frames (seen on FEX), but -class keeps the original. */
    if (!strcmp(class_getName([layer class]), "WineMetalLayer")) return YES;
    // The renderers also use plain layers backed by their own Metal views.
    id delegate = layer.delegate;
    const char *name = delegate ? class_getName([delegate class]) : "";
    if (getenv("BOM_METAL_LAYER_TRACE")) {
        static char reportedKey;
        if (!objc_getAssociatedObject(layer, &reportedKey)) {
            objc_setAssociatedObject(layer, &reportedKey, @YES, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
            fprintf(stderr, "BOM_METAL_LAYER class=%s delegate=%s\n", class_getName(object_getClass(layer)), name);
        }
    }
    return !strcmp(name, "WineMetalView") || !strcmp(name, "MullionMetalView");
}

BOOL bom_is_wine_layer(CAMetalLayer *layer) { return is_wine_layer(layer); }

/* MetalFX spatial upscaling for renderers without a scaler (metal_spatial_upscale.m) */
void bom_spatial_prepare(CAMetalLayer *layer, BOOL wine);
id<CAMetalDrawable> bom_spatial_drawable(CAMetalLayer *layer, id<CAMetalDrawable> drawable, BOOL wine);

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
            if (![delegate isKindOfClass:[NSView class]])
                delegate = ((BOMMetalLayerOwner *)objc_getAssociatedObject(current, &wine_view_key)).view;
            if (![delegate isKindOfClass:[NSView class]]) return;
            NSView *view = delegate;
            NSWindow *window = view.window;
            if (!window || !window.screen) return;
            static dispatch_once_t identityOnce;
            dispatch_once(&identityOnce, ^{
                NSBundle *bundle = NSBundle.mainBundle;
                fprintf(stderr, "BOM_GAME_WINDOW_IDENTITY pid=%d bundle=%s executable=%s\n", getpid(),
                        (bundle.bundleIdentifier ?: @"<none>").UTF8String,
                        (bundle.executablePath ?: @"<none>").UTF8String);
            });
            bom_hang_window(window);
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
    if (getenv("BOM_METAL_SURFACE_TRACE"))
        fprintf(stderr, "BOM_METAL_HELPER_LOADED pid=%d architecture=%s\n", getpid(),
#if defined(__aarch64__)
                "arm64"
#else
                "x86_64"
#endif
        );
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
        BOOL latencyTrace = latency_trace_enabled() && is_wine_layer(self);
        double latencyEntry = latencyTrace ? CACurrentMediaTime() : 0;
        if (is_wine_layer(self)) {
            /* Bound the native presentation pool rather than allowing a third
             * drawable to hold another stale input frame. Apply before the
             * first acquisition and after renderer reconfiguration. Keep a
             * diagnostic rollback for throughput-sensitive workloads. This
             * does not bound queues inside DXGI, the game, or the GPU. */
            const char *drawableOverride = getenv("BOM_METAL_DRAWABLE_COUNT");
            NSUInteger drawableCount = drawableOverride && !strcmp(drawableOverride, "3") ? 3 : 2;
            if (self.maximumDrawableCount != drawableCount) {
                self.maximumDrawableCount = drawableCount;
                fprintf(stderr, "BOM_METAL_BUFFERING drawableCount=%lu\n", (unsigned long)drawableCount);
            }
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
        if (trace) { remember_device(self.device); start_freeze_watchdog(); }
        double latencyAcquire = latencyTrace ? CACurrentMediaTime() : 0;
        BOOL wine = is_wine_layer(self);
        bom_spatial_prepare(self, wine);
        id<CAMetalDrawable> drawable = [self bom_nextDrawable];
        const char *presentTrace = getenv("BOM_METAL_PRESENT_TRACE");
        /* 1: one summary per second. 2: raw per-frame lines for probe-input-latency.py. */
        BOOL rawPresent = presentTrace && !strcmp(presentTrace, "2");
        if (drawable && latencyTrace && presentTrace && (rawPresent || !strcmp(presentTrace, "1"))) {
            double acquired = CACurrentMediaTime();
            [drawable addPresentedHandler:^(id<MTLDrawable> presented) {
                /* presentedTime is the system's presentation timestamp, not
                 * callback dispatch time. Zero means no valid measurement. */
                double shown = presented.presentedTime;
                if (shown < acquired || shown <= 0) return;
                if (rawPresent) fprintf(stderr, "BOM_INPUT_PRESENT acquireToPresentMs=%.6f\n", 1000 * (shown - acquired));
                else trace_present(shown - acquired);
            }];
        }
        if (latencyTrace) trace_frame_latency(self, latencyEntry, latencyAcquire, CACurrentMediaTime());
        if (trace) bom_hang_drawable(drawable);
        if (trace) {
            double finished = CACurrentMediaTime();
            double elapsed = finished - started;
            if (elapsed >= 0.5) report_memory("nextDrawable-wait", elapsed);
            /* Heartbeat for the watchdog, plus the end of any stall it caught.
             * The stall is measured from the previous drawable, not from this
             * call's start: a freeze inside game code sits between the calls. */
            start_freeze_watchdog();
            double preceding = atomic_exchange(&last_drawable_time, finished);
            if (atomic_exchange(&freeze_in_progress, 0))
                fprintf(stderr, "BOM_METAL_FREEZE_END pid=%d monotonic=%.3f stalledSeconds=%.3f insideNextDrawable=%.3f\n",
                        getpid(), finished, preceding > 0 ? finished - preceding : 0.0, elapsed);
            /* Re-baseline the counters now the frame is done, so a stall that
             * starts after this point is measured from a clean starting point. */
            static _Atomic double lastBaseline;
            double baselineTime = atomic_load(&lastBaseline);
            if (finished - baselineTime >= 1 && atomic_compare_exchange_strong(&lastBaseline, &baselineTime, finished))
                record_freeze_baseline();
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
        return bom_spatial_drawable(self, drawable, wine);
    }
}
@end
