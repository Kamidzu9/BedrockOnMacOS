/* Compile without ARC. No GPU or Minecraft is needed: replace the drawable
 * acquisition with an autoreleased-object-producing callback. */
#import <Foundation/Foundation.h>
#import <QuartzCore/QuartzCore.h>
#import <objc/runtime.h>
#include <dlfcn.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

static int live, peak;
static int delayAcquisition;
@interface Temporary : NSObject
@end
@implementation Temporary
- (id)init { self=[super init]; if (self) { live++; if (live>peak) peak=live; } return self; }
- (void)dealloc { live--; [super dealloc]; }
@end
@interface WineMetalLayer : CAMetalLayer
@end
@implementation WineMetalLayer
@end
static id acquire(id self, SEL selector) {
    (void)self; (void)selector;
    [[[Temporary alloc] init] autorelease];
    if (delayAcquisition) usleep(600000);
    return nil;
}
int main(int argc, const char **argv) {
    if (argc<2) return 2;
    int expectedAccumulation=argc>2 && !strcmp(argv[2],"--original");
    delayAcquisition=argc>2 && !strcmp(argv[2],"--stall");
    @autoreleasepool {
        if (!dlopen(argv[1], RTLD_NOW | RTLD_GLOBAL)) { fprintf(stderr,"%s\n",dlerror()); return 2; }
        Method original=class_getInstanceMethod([CAMetalLayer class],NSSelectorFromString(@"bom_nextDrawable"));
        if (!original) return 2;
        method_setImplementation(original,(IMP)acquire);
        WineMetalLayer *layer=[[WineMetalLayer alloc] init];
        CAMetalLayer *unrelated=[[CAMetalLayer alloc] init];
        NSUInteger originalCount=unrelated.maximumDrawableCount;
        [unrelated nextDrawable];
        if (unrelated.maximumDrawableCount!=originalCount) return 1;
        [unrelated release];
        int frames=delayAcquisition ? 2 : 10000;
        for (int i=0;i<frames;i++) [layer nextDrawable];
        NSUInteger expectedCount=getenv("BOM_METAL_DRAWABLE_COUNT") &&
            !strcmp(getenv("BOM_METAL_DRAWABLE_COUNT"),"3") ? 3 : 2;
        if (!expectedAccumulation && layer.maximumDrawableCount!=expectedCount) return 1;
        /* A renderer may restore triple buffering during a resize. */
        layer.maximumDrawableCount=3;
        [layer nextDrawable];
        if (!expectedAccumulation && layer.maximumDrawableCount!=expectedCount) return 1;
        /* KVO isa-swizzles to NSKVONotifying_WineMetalLayer (seen on FEX);
         * the layer must still be recognized. */
        NSObject *observer=[[NSObject alloc] init];
        [layer addObserver:observer forKeyPath:@"bounds" options:0 context:NULL];
        if (!strncmp(object_getClassName(layer),"NSKVONotifying_",15)) {
            layer.maximumDrawableCount=3;
            [layer nextDrawable];
            if (!expectedAccumulation && layer.maximumDrawableCount!=expectedCount) return 1;
        } else return 2;
        [layer removeObserver:observer forKeyPath:@"bounds"];
        [observer release];
        printf("%d frames: live temporaries=%d peak=%d\n",frames,live,peak);
        if (expectedAccumulation ? live!=10002 : live!=0) return 1;
        [layer release];
    }
    return live ? 1 : 0;
}
