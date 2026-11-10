/* GPTK 4's ray tracing: acceleration structures in a GPU-only twin of their heap.
 *
 * GPTK 4's D3DMetal (D3D12AccelerationStructure::GetAccelerationStructure) places each acceleration structure in the
 * Metal heap behind the game's D3D12 buffer, at that buffer's offset, with a 64-byte private buffer beside it. That
 * heap has shared storage, which holds neither: Metal returns nil for the acceleration structure (the world renders as
 * sky alone) and aborts on the private buffer with a failed assertion in -[IOGPUMetalHeap
 * newSubResourceAtOffset:withLength:alignment:options:] ("The requested storage mode (MTLStorageModePrivate) is not
 * compatible with the heap's mode (MTLStorageModeShared)"), killing the game as it loads a ray-traced world.
 *
 * With BOM_METAL_SHADOW_HEAPS=1, an acceleration structure asked of a shared or managed placement heap is made in a
 * private heap of the same size, type and hazard tracking instead (the heap's twin, made at its first one), at the
 * same offset, so the ones D3DMetal places there keep the layout and aliasing it gave them. D3DMetal keeps its memory
 * resident through residency sets (macOS 15 and later): a heap's twin joins every set the heap is in, and leaves with
 * it. A private buffer or texture stays where D3DMetal places it, with the heap's storage instead: the 64-byte buffer
 * sits at the game's D3D12 address of its acceleration structure, where D3DMetal's GPU code looks for it (moved to the
 * twin, the GPU faults), and on Apple silicon's unified memory shared storage serves the GPU as private does. */
#import <Metal/Metal.h>
#import <objc/message.h>
#import <objc/runtime.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static char twin_key, sets_key;

static BOOL wants_twin(id<MTLHeap> heap)
{
    return heap.storageMode != MTLStorageModePrivate && heap.type == MTLHeapTypePlacement;
}

/* the residency sets' own add and remove, which their hooks below replace */
static IMP set_add, set_remove;

static NSHashTable *sets_of(id heap)
{
    @synchronized(heap) {
        NSHashTable *sets = objc_getAssociatedObject(heap, &sets_key);
        if (!sets) {
            sets = [NSHashTable weakObjectsHashTable];
            objc_setAssociatedObject(heap, &sets_key, sets, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
        }
        return sets;
    }
}

/* The heap's private twin, made at its first acceleration structure, put in the heap's sets. */
static id<MTLHeap> twin_of(id<MTLHeap> heap)
{
    id<MTLHeap> twin;
    NSArray *sets;
    @synchronized(heap) {
        twin = objc_getAssociatedObject(heap, &twin_key);
        if (twin) return twin;
        MTLHeapDescriptor *descriptor = [MTLHeapDescriptor new];
        descriptor.type = heap.type;
        descriptor.size = heap.size;
        descriptor.storageMode = MTLStorageModePrivate;
        descriptor.hazardTrackingMode = heap.hazardTrackingMode;
        twin = [heap.device newHeapWithDescriptor:descriptor];
        if (!twin) {
            fprintf(stderr, "BOM_METAL_SHADOW_HEAP could not make a private %lu-byte heap\n", (unsigned long)heap.size);
            return nil;
        }
        twin.label = @"Blockintosh private twin";
        objc_setAssociatedObject(heap, &twin_key, twin, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
        sets = sets_of(heap).allObjects;
    }
    static _Atomic int reported;
    if (reported++ < 8)
        fprintf(stderr, "BOM_METAL_SHADOW_HEAP %lu-byte heap (storage %lu) gets a private twin, in %lu residency set(s)\n",
                (unsigned long)heap.size, (unsigned long)heap.storageMode, (unsigned long)sets.count);
    if (@available(macOS 15.0, *)) {
        for (id<MTLResidencySet> set in sets) {
            ((void (*)(id, SEL, id))set_add)(set, @selector(addAllocation:), twin);
            [set commit];
        }
    }
    return twin;
}

static IMP original_of(Class class, const char *name)
{
    Method method = class_getInstanceMethod(class, sel_registerName(name));
    return method ? method_getImplementation(method) : NULL;
}

static void replace(Class class, const char *name, const char *types, id block)
{
    SEL selector = sel_registerName(name);
    Method method = class_getInstanceMethod(class, selector);
    if (!method || strcmp(method_getTypeEncoding(method), types)) {
        fprintf(stderr, "BOM_METAL_SHADOW_HEAP %s is not there as expected\n", name);
        return;
    }
    IMP implementation = imp_implementationWithBlock(block);
    /* added to the driver's class alone when it inherits the method */
    if (!class_addMethod(class, selector, implementation, types))
        method_setImplementation(method, implementation);
}

static void hook_heaps(Class heap)
{
    /* acceleration structures, which a shared heap does not hold; the twin takes the same call */
    {
        typedef id (*F)(id, SEL, NSUInteger, NSUInteger);
        SEL s = sel_registerName("newAccelerationStructureWithSize:offset:");
        F original = (F)original_of(heap, sel_getName(s));
        if (original)
            replace(heap, sel_getName(s), "@32@0:8Q16Q24", ^id(id self, NSUInteger size, NSUInteger offset) {
                id twin = wants_twin(self) ? twin_of(self) : nil;
                return twin ? ((F)objc_msgSend)(twin, s, size, offset) : original(self, s, size, offset);
            });
    }
    {
        typedef id (*F)(id, SEL, NSUInteger, NSUInteger, NSUInteger);
        SEL s = sel_registerName("newAccelerationStructureWithSize:offset:resourceIndex:");
        F original = (F)original_of(heap, sel_getName(s));
        if (original)
            replace(heap, sel_getName(s), "@40@0:8Q16Q24Q32", ^id(id self, NSUInteger size, NSUInteger offset, NSUInteger index) {
                id twin = wants_twin(self) ? twin_of(self) : nil;
                return twin ? ((F)objc_msgSend)(twin, s, size, offset, index) : original(self, s, size, offset, index);
            });
    }
    {
        typedef id (*F)(id, SEL, id, NSUInteger);
        SEL s = sel_registerName("newAccelerationStructureWithDescriptor:offset:");
        F original = (F)original_of(heap, sel_getName(s));
        if (original)
            replace(heap, sel_getName(s), "@32@0:8@16Q24", ^id(id self, id descriptor, NSUInteger offset) {
                id twin = wants_twin(self) ? twin_of(self) : nil;
                return twin ? ((F)objc_msgSend)(twin, s, descriptor, offset) : original(self, s, descriptor, offset);
            });
    }
    /* private buffers and textures, which a shared heap does not hold either: in place, with the heap's storage */
    const char *buffers[] = {"newBufferWithLength:options:offset:", "newBufferWithLength:options:atOffset:"};
    for (int i = 0; i < 2; i++) {
        typedef id (*F)(id, SEL, NSUInteger, MTLResourceOptions, NSUInteger);
        SEL s = sel_registerName(buffers[i]);
        F original = (F)original_of(heap, buffers[i]);
        if (!original) continue;
        replace(heap, buffers[i], "@40@0:8Q16Q24Q32", ^id(id self, NSUInteger length, MTLResourceOptions options, NSUInteger offset) {
            id<MTLHeap> placed = self;
            if ((options & MTLResourceStorageModeMask) == MTLResourceStorageModePrivate && wants_twin(placed))
                options = (options & ~MTLResourceStorageModeMask) |
                          ((MTLResourceOptions)placed.storageMode << MTLResourceStorageModeShift);
            return original(self, s, length, options, offset);
        });
    }
    const char *textures[] = {"newTextureWithDescriptor:offset:", "newTextureWithDescriptor:atOffset:"};
    for (int i = 0; i < 2; i++) {
        typedef id (*F)(id, SEL, MTLTextureDescriptor *, NSUInteger);
        SEL s = sel_registerName(textures[i]);
        F original = (F)original_of(heap, textures[i]);
        if (!original) continue;
        replace(heap, textures[i], "@32@0:8@16Q24", ^id(id self, MTLTextureDescriptor *descriptor, NSUInteger offset) {
            id<MTLHeap> placed = self;
            if (descriptor.storageMode == MTLStorageModePrivate && wants_twin(placed)) {
                descriptor = [descriptor copy];
                descriptor.storageMode = placed.storageMode;
            }
            return original(self, s, descriptor, offset);
        });
    }
}

static BOOL is_heap(id allocation)
{
    return [allocation conformsToProtocol:@protocol(MTLHeap)];
}

/* a set's add or remove of a heap: remember the set, and do the same with the heap's twin */
static void follow(id set, id allocation, BOOL adding)
{
    if (!is_heap(allocation)) return;
    @synchronized(allocation) {
        if (adding) [sets_of(allocation) addObject:set];
        else [sets_of(allocation) removeObject:set];
    }
    id twin = objc_getAssociatedObject(allocation, &twin_key);
    if (twin)
        ((void (*)(id, SEL, id))(adding ? set_add : set_remove))(set, adding ? @selector(addAllocation:) : @selector(removeAllocation:), twin);
}

static void hook_residency_sets(Class class)
{
    set_add = original_of(class, "addAllocation:");
    set_remove = original_of(class, "removeAllocation:");
    if (!set_add || !set_remove) {
        fprintf(stderr, "BOM_METAL_SHADOW_HEAP residency sets are not there as expected\n");
        return;
    }
    IMP add = set_add, remove = set_remove;
    replace(class, "addAllocation:", method_getTypeEncoding(class_getInstanceMethod(class, @selector(addAllocation:))),
            ^(id self, id allocation) {
        ((void (*)(id, SEL, id))add)(self, @selector(addAllocation:), allocation);
        follow(self, allocation, YES);
    });
    replace(class, "removeAllocation:", method_getTypeEncoding(class_getInstanceMethod(class, @selector(removeAllocation:))),
            ^(id self, id allocation) {
        ((void (*)(id, SEL, id))remove)(self, @selector(removeAllocation:), allocation);
        follow(self, allocation, NO);
    });
    typedef void (*Many)(id, SEL, const id __unsafe_unretained *, NSUInteger);
    for (int adding = 0; adding < 2; adding++) {
        const char *name = adding ? "addAllocations:count:" : "removeAllocations:count:";
        SEL s = sel_registerName(name);
        Method method = class_getInstanceMethod(class, s);
        if (!method) continue;
        Many original = (Many)method_getImplementation(method);
        replace(class, name, method_getTypeEncoding(method), ^(id self, const id __unsafe_unretained *allocations, NSUInteger count) {
            original(self, s, allocations, count);
            for (NSUInteger i = 0; i < count; i++) follow(self, allocations[i], adding);
        });
    }
}

__attribute__((constructor)) static void shadow_heaps(void)
{
    const char *enabled = getenv("BOM_METAL_SHADOW_HEAPS");
    if (!enabled || strcmp(enabled, "1")) return;
    @autoreleasepool {
        /* the driver's heap and residency set classes, from one of each */
        id<MTLDevice> device = MTLCreateSystemDefaultDevice();
        if (!device) return;
        MTLHeapDescriptor *descriptor = [MTLHeapDescriptor new];
        descriptor.type = MTLHeapTypePlacement;
        descriptor.size = 1 << 16;
        descriptor.storageMode = MTLStorageModeShared;
        id<MTLHeap> heap = [device newHeapWithDescriptor:descriptor];
        if (!heap) return;
        hook_heaps(object_getClass(heap));
        Class sets = Nil;
        if (@available(macOS 15.0, *)) {
            id<MTLResidencySet> set = [device newResidencySetWithDescriptor:[MTLResidencySetDescriptor new] error:nil];
            if (set) {
                sets = object_getClass(set);
                hook_residency_sets(sets);
            }
        }
        fprintf(stderr, "BOM_METAL_SHADOW_HEAP placement heaps %s, residency sets %s\n", class_getName(object_getClass(heap)),
                sets ? class_getName(sets) : "none");
    }
}
