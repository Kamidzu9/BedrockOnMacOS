/* Launcher-owned pacing for Wine's Metal-backed views. */
#import <QuartzCore/QuartzCore.h>
#import <objc/runtime.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>

static BOOL is_wine_layer(CAMetalLayer *layer)
{
    if (!strcmp(class_getName(object_getClass(layer)), "WineMetalLayer")) return YES;
    // Community mcSoda uses a plain CAMetalLayer backed by WineMetalView.
    id delegate = layer.delegate;
    return delegate && !strcmp(class_getName(object_getClass(delegate)), "WineMetalView");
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
    if (is_wine_layer(self)) {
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
    id<CAMetalDrawable> drawable = [self bom_nextDrawable];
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
@end
