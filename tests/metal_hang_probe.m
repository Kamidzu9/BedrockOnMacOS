#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <QuartzCore/QuartzCore.h>
#include <unistd.h>
extern void bom_hang_device(id<MTLDevice> device);
extern void bom_hang_tick(void);
int main(void) {
    @autoreleasepool {
        id<MTLDevice> device=MTLCreateSystemDefaultDevice();
        if(!device)return 2;
        bom_hang_device(device);
        id<MTLCommandQueue> queue=[device newCommandQueue];
        id<MTLSharedEvent> event=[device newSharedEvent];
        for(unsigned i=0;i<20;i++) {
            id<MTLCommandBuffer> buffer=[queue commandBuffer];
            [buffer encodeSignalEvent:event value:i+1];
            [buffer commit];[buffer waitUntilCompleted];
            if(buffer.status!=MTLCommandBufferStatusCompleted)return 3;
        }
        if(event.signaledValue!=20)return 4;
        event.signaledValue=21;
        id<MTLCommandBuffer> waiter=[queue commandBuffer];
        [waiter encodeWaitForEvent:event value:21];[waiter commit];[waiter waitUntilCompleted];
        if(waiter.status!=MTLCommandBufferStatusCompleted)return 5;
        bom_hang_tick();
        printf("METAL_HANG_PROBE pid=%d completed=21 shared_event=21 PASS\n",getpid());
        return 0;
    }
}
