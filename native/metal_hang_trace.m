/* Bounded, opt-in Metal lifecycle observation. Never changes GPU waits/fences. */
#import <AppKit/AppKit.h>
#import <Metal/Metal.h>
#import <QuartzCore/QuartzCore.h>
#import <objc/runtime.h>
#include <stdatomic.h>
#include <os/lock.h>
#include <mach/mach.h>
#include <mach/mach_time.h>
#include <sys/sysctl.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/stat.h>
#include <stdlib.h>
#include <string.h>

#define GPU_SLOTS 1024
#define GPU_EVENTS 256
struct gpu_entry { atomic_int lock; uint64_t id; double created, submitted, completed; long status, error; };
struct gpu_event { atomic_int lock; uint64_t sequence, command, object, value; double time; unsigned kind; };
static struct gpu_entry entries[GPU_SLOTS];
static struct gpu_event events[GPU_EVENTS];
static atomic_ullong next_id, next_event, dropped, pending, cpu_waits, completed_count;
static _Atomic double last_present, last_submit, last_complete, last_acquire, appkit_heartbeat;
static _Atomic double focus_changed;
static atomic_ullong focus_transitions;
static atomic_int key_window, main_window, minimized;
static atomic_int visible, foreground, pressure;
static void * _Atomic gpu_device;
static os_unfair_lock hook_lock = OS_UNFAIR_LOCK_INIT;
static Class hooked[128];
static unsigned hooked_count;
static char identity_key;
static IMP installed_imps[1024];
static unsigned installed_imp_count;

BOOL bom_hang_enabled(void) { const char *v=getenv("BOM_HANG_TRACE"); return v && !strcmp(v,"1"); }
static BOOL take(atomic_int *v) { int expected=0;return atomic_compare_exchange_strong(v,&expected,1); }
static void release_slot(atomic_int *v) { atomic_store(v,0); }
static uint64_t identity(id object) {
    if(!object) return 0;
    NSNumber *value=objc_getAssociatedObject(object,&identity_key);
    if(!value) { value=@(atomic_fetch_add(&next_id,1)+1); objc_setAssociatedObject(object,&identity_key,value,OBJC_ASSOCIATION_RETAIN_NONATOMIC); }
    return value.unsignedLongLongValue;
}
static void event(unsigned kind,uint64_t command,uint64_t object,uint64_t value) {
    uint64_t seq=atomic_fetch_add(&next_event,1)+1; struct gpu_event *e=&events[seq%GPU_EVENTS];
    if(!take(&e->lock)) {atomic_fetch_add(&dropped,1);return;}
    e->sequence=seq;e->time=CACurrentMediaTime();e->kind=kind;e->command=command;e->object=object;e->value=value;release_slot(&e->lock);
}
static void command_created(id object) {
    uint64_t ident=identity(object); struct gpu_entry *e=&entries[ident%GPU_SLOTS];
    if(take(&e->lock)) { if(e->status==1) atomic_fetch_add(&dropped,1);
        e->id=ident;e->created=CACurrentMediaTime();e->submitted=e->completed=0;e->status=0;e->error=0;release_slot(&e->lock); }
    event(1,ident,0,0);
}
static void command_finished(uint64_t ident,id<MTLCommandBuffer> command) {
    struct gpu_entry *e=&entries[ident%GPU_SLOTS];double now=CACurrentMediaTime();
    atomic_store(&last_complete,now);atomic_fetch_add(&completed_count,1);atomic_fetch_sub(&pending,1);
    if(take(&e->lock)) {if(e->id==ident) {e->completed=now;e->status=command.status==MTLCommandBufferStatusError?3:2;e->error=command.error.code;}release_slot(&e->lock);}
    event(3,ident,(uint64_t)command.status,(uint64_t)command.error.code);
}
static IMP replace(Class cls,SEL sel,IMP *original,id block) {
    Method method=class_getInstanceMethod(cls,sel); if(!method) return NULL;
    IMP old=method_getImplementation(method);
    for(unsigned i=0;i<installed_imp_count;i++) if(installed_imps[i]==old) return NULL;
    if(installed_imp_count==1024) return NULL;
    IMP replacement=imp_implementationWithBlock(block); installed_imps[installed_imp_count++]=replacement;
    // Publish the forwarding target before another thread can enter the hook.
    *original=old;
    class_replaceMethod(cls,sel,replacement,method_getTypeEncoding(method));return old;
}
static void install(Class cls);
static void observe_drawable(id<MTLDrawable> drawable) {
    if(!drawable) return;
    [drawable addPresentedHandler:^(id<MTLDrawable> presented) { (void)presented;atomic_store(&last_present,CACurrentMediaTime()); }];
}
void bom_hang_drawable(id<MTLDrawable> drawable) {
    if(!bom_hang_enabled() || !drawable)return;
    atomic_store(&last_acquire,CACurrentMediaTime());observe_drawable(drawable);
}
static void install(Class cls) {
    if(!cls || !os_unfair_lock_trylock(&hook_lock)) return;
    for(unsigned i=0;i<hooked_count;i++) if(hooked[i]==cls) {os_unfair_lock_unlock(&hook_lock);return;}
    if(hooked_count==128) {atomic_fetch_add(&dropped,1);os_unfair_lock_unlock(&hook_lock);return;}
    hooked[hooked_count++]=cls;
    // Swizzle each concrete implementation once. No application method is
    // invoked while the installation lock is held; no per-frame lock waits.
    if(class_getInstanceMethod(cls,@selector(commit))) {
        __block IMP commit=NULL;
        commit=replace(cls,@selector(commit),&commit,^(id<MTLCommandBuffer> object) {
            uint64_t ident=identity(object);struct gpu_entry *e=&entries[ident%GPU_SLOTS];double now=CACurrentMediaTime();
            atomic_fetch_add(&pending,1);atomic_store(&last_submit,now);
            if(take(&e->lock)) {if(e->id==ident){e->submitted=now;e->status=1;}release_slot(&e->lock);}
            event(2,ident,0,0);
            [object addCompletedHandler:^(id<MTLCommandBuffer> done) {command_finished(ident,done);}];
            ((void(*)(id,SEL))commit)(object,@selector(commit));
        });
        __block IMP wait=NULL;
        wait=replace(cls,@selector(waitUntilCompleted),&wait,^(id object) {
            uint64_t ident=identity(object);atomic_fetch_add(&cpu_waits,1);event(4,ident,0,0);
            ((void(*)(id,SEL))wait)(object,@selector(waitUntilCompleted));
            event(5,ident,0,0);atomic_fetch_sub(&cpu_waits,1);
        });
        for(NSString *name in @[@"encodeWaitForEvent:value:",@"encodeSignalEvent:value:"]) {
            SEL sel=NSSelectorFromString(name);__block IMP old=NULL;unsigned kind=[name hasPrefix:@"encodeWait"]?6:7;
            old=replace(cls,sel,&old,^(id object,id gpuEvent,uint64_t value){install(object_getClass(gpuEvent));event(kind,identity(object),(uint64_t)(uintptr_t)(__bridge void*)gpuEvent,value);((void(*)(id,SEL,id,uint64_t))old)(object,sel,gpuEvent,value);});
        }
        for(NSString *name in @[@"presentDrawable:",@"presentDrawable:atTime:",@"presentDrawable:afterMinimumDuration:"]) {
            SEL sel=NSSelectorFromString(name);__block IMP old=NULL;
            if([name isEqualToString:@"presentDrawable:"])
                old=replace(cls,sel,&old,^(id object,id<MTLDrawable> drawable){event(8,identity(object),identity(drawable),0);((void(*)(id,SEL,id))old)(object,sel,drawable);});
            else old=replace(cls,sel,&old,^(id object,id<MTLDrawable> drawable,double value){event(8,identity(object),identity(drawable),0);((void(*)(id,SEL,id,double))old)(object,sel,drawable,value);});
        }
    }
    for(NSString *name in @[@"commandBuffer",@"commandBufferWithUnretainedReferences",@"computeCommandEncoder",@"blitCommandEncoder"]) {
        SEL sel=NSSelectorFromString(name);if(!class_getInstanceMethod(cls,sel)) continue;
        __block IMP old=NULL;BOOL isCommand=[name hasPrefix:@"commandBuffer"];
        old=replace(cls,sel,&old,^id(id object){id result=((id(*)(id,SEL))old)(object,sel);if(isCommand)command_created(result);else event(13,identity(object),identity(result),0);install(object_getClass(result));return result;});
    }
    for(NSString *name in @[@"commandBufferWithDescriptor:",@"renderCommandEncoderWithDescriptor:",@"computeCommandEncoderWithDescriptor:",@"blitCommandEncoderWithDescriptor:"]) {
        SEL sel=NSSelectorFromString(name);if(!class_getInstanceMethod(cls,sel)) continue;
        __block IMP old=NULL;BOOL isCommand=[name hasPrefix:@"commandBuffer"];
        old=replace(cls,sel,&old,^id(id object,id descriptor){id result=((id(*)(id,SEL,id))old)(object,sel,descriptor);if(isCommand)command_created(result);else event(13,identity(object),identity(result),0);install(object_getClass(result));return result;});
    }
    for(NSString *name in @[@"updateFence:",@"waitForFence:"]) {
        SEL sel=NSSelectorFromString(name);__block IMP old=NULL;unsigned kind=[name hasPrefix:@"wait"]?10:11;
        old=replace(cls,sel,&old,^(id object,id fence){event(kind,identity(object),(uint64_t)(uintptr_t)(__bridge void*)fence,0);((void(*)(id,SEL,id))old)(object,sel,fence);});
    }
    for(NSString *name in @[@"updateFence:afterStages:",@"waitForFence:beforeStages:"]) {
        SEL sel=NSSelectorFromString(name);__block IMP old=NULL;unsigned kind=[name hasPrefix:@"wait"]?10:11;
        old=replace(cls,sel,&old,^(id object,id fence,NSUInteger stages){event(kind,identity(object),(uint64_t)(uintptr_t)(__bridge void*)fence,stages);((void(*)(id,SEL,id,NSUInteger))old)(object,sel,fence,stages);});
    }
    { __block IMP old=NULL;old=replace(cls,@selector(setSignaledValue:),&old,^(id object,uint64_t value){event(12,0,(uint64_t)(uintptr_t)(__bridge void*)object,value);((void(*)(id,SEL,uint64_t))old)(object,@selector(setSignaledValue:),value);}); }
    os_unfair_lock_unlock(&hook_lock);
}
void bom_hang_device(id<MTLDevice> device) {
    if(!bom_hang_enabled() || !device) return;
    static dispatch_once_t once;
    dispatch_once(&once,^{
        CFRetain((__bridge CFTypeRef)device);atomic_store(&gpu_device,(__bridge void*)device);
        // Discover concrete queue/buffer classes without submitting GPU work.
        id<MTLCommandQueue> queue=[device newCommandQueue];
        install(object_getClass(device));install(object_getClass(queue));
        id<MTLCommandBuffer> buffer=[queue commandBuffer];install(object_getClass(buffer));
        dispatch_source_t source=dispatch_source_create(DISPATCH_SOURCE_TYPE_MEMORYPRESSURE,0,
            DISPATCH_MEMORYPRESSURE_NORMAL|DISPATCH_MEMORYPRESSURE_WARN|DISPATCH_MEMORYPRESSURE_CRITICAL,dispatch_get_global_queue(QOS_CLASS_UTILITY,0));
        dispatch_source_set_event_handler(source,^{atomic_store(&pressure,(int)dispatch_source_get_data(source));});dispatch_resume(source);
    });
}
void bom_hang_window(NSWindow *window) {
    if(!bom_hang_enabled()) return;
    double now=CACurrentMediaTime();int active=NSApp.active;
    atomic_store(&appkit_heartbeat,now);
    if(atomic_exchange(&foreground,active)!=active || !atomic_load(&focus_changed)) {
        atomic_store(&focus_changed,now);atomic_fetch_add(&focus_transitions,1);
        event(14,0,0,(uint64_t)active);
    }
    atomic_store(&key_window,window.keyWindow);atomic_store(&main_window,window.mainWindow);
    atomic_store(&minimized,window.miniaturized);
    atomic_store(&visible,window.visible && !window.miniaturized && !!(window.occlusionState&NSWindowOcclusionStateVisible));
}
static double age(double now,double last) {return last>0?(now-last)*1000:1e12;}
static NSArray *thread_states(void) {
    thread_act_array_t threads=NULL;mach_msg_type_number_t count=0;NSMutableArray *rows=[NSMutableArray array];
    if(task_threads(mach_task_self(),&threads,&count)!=KERN_SUCCESS)return @[];
    for(unsigned i=0;i<count;i++) {
        thread_basic_info_data_t info={0};thread_identifier_info_data_t ident={0};thread_extended_info_data_t ext={0};
        mach_msg_type_number_t n=THREAD_BASIC_INFO_COUNT;
        kern_return_t result=thread_info(threads[i],THREAD_BASIC_INFO,(thread_info_t)&info,&n);
        n=THREAD_IDENTIFIER_INFO_COUNT;thread_info(threads[i],THREAD_IDENTIFIER_INFO,(thread_info_t)&ident,&n);
        n=THREAD_EXTENDED_INFO_COUNT;thread_info(threads[i],THREAD_EXTENDED_INFO,(thread_info_t)&ext,&n);
        if(result==KERN_SUCCESS) [rows addObject:@{@"native_thread_id":@(ident.thread_id),@"state":@(info.run_state),@"state_name":(info.run_state==TH_STATE_WAITING?@"waiting":info.run_state==TH_STATE_UNINTERRUPTIBLE?@"uninterruptible":info.run_state==TH_STATE_RUNNING?@"running":@"other"),@"cpu_usage":@(info.cpu_usage),@"name":@((const char*)ext.pth_name)}];
        mach_port_deallocate(mach_task_self(),threads[i]);
    }
    vm_deallocate(mach_task_self(),(vm_address_t)threads,count*sizeof(thread_act_t));return rows;
}
void bom_hang_tick(void) {
    if(!bom_hang_enabled())return;
    @autoreleasepool {
        static double previous_time,previous_allocated,peak;
        static uint64_t previous_cpu;
        double now=CACurrentMediaTime();if(now-previous_time<0.9)return;
        const char *folder=getenv("BOM_DIAGNOSTICS_DIR");if(!folder)return;
        id<MTLDevice> device=(__bridge id<MTLDevice>)atomic_load(&gpu_device);
        task_vm_info_data_t vm={0};mach_msg_type_number_t n=TASK_VM_INFO_COUNT;
        kern_return_t memory_result=task_info(mach_task_self(),TASK_VM_INFO,(task_info_t)&vm,&n);
        vm_statistics64_data_t system={0};n=HOST_VM_INFO64_COUNT;
        kern_return_t system_result=host_statistics64(mach_host_self(),HOST_VM_INFO64,(host_info64_t)&system,&n);
        struct xsw_usage swap={0};size_t swap_size=sizeof(swap);int mib[]={CTL_VM,VM_SWAPUSAGE};int swap_result=sysctl(mib,2,&swap,&swap_size,NULL,0);
        double allocated=device?device.currentAllocatedSize:0;peak=MAX(peak,allocated);
        NSMutableArray *commands=[NSMutableArray array],*history=[NSMutableArray array];
        for(unsigned i=0;i<GPU_SLOTS;i++) {struct gpu_entry *e=&entries[i],copy;if(!take(&e->lock))continue;memcpy(&copy,e,sizeof(copy));release_slot(&e->lock);
            if(copy.status==1)[commands addObject:@{@"id":@(copy.id),@"submitted":@(copy.submitted),@"age_ms":@((now-copy.submitted)*1000)}];}
        for(unsigned i=0;i<GPU_EVENTS;i++){struct gpu_event *e=&events[i],copy;if(!take(&e->lock))continue;memcpy(&copy,e,sizeof(copy));release_slot(&e->lock);
            if(copy.sequence)[history addObject:@{@"seq":@(copy.sequence),@"monotonic":@(copy.time),@"kind":@(copy.kind),@"command":@(copy.command),@"object":@(copy.object),@"value":@(copy.value)}];}
        NSDictionary *memory=@{@"available":@(memory_result==KERN_SUCCESS),@"footprint_bytes":@(vm.phys_footprint),@"resident_bytes":@(vm.resident_size),@"compressed_bytes":@(vm.compressed),
            @"metal_allocated_resource_bytes":@(allocated),@"gpu_recommended_working_set_bytes":@(device?device.recommendedMaxWorkingSetSize:0),
            @"metal_allocation_rate_bytes_per_second":@(previous_time?(allocated-previous_allocated)/(now-previous_time):0),@"metal_peak_resource_bytes":@(peak),
            @"memory_pressure_event":@(atomic_load(&pressure)),@"system_vm_available":@(system_result==KERN_SUCCESS),@"system_swapins":@(system.swapins),@"system_swapouts":@(system.swapouts),
            @"swap_usage_available":@(swap_result==0),@"system_swap_used_bytes":@(swap.xsu_used),@"allocation_is_physical_consumption":@NO};
        task_absolutetime_info_data_t cpu={0};n=TASK_ABSOLUTETIME_INFO_COUNT;
        kern_return_t cpu_result=task_info(mach_task_self(),TASK_ABSOLUTETIME_INFO,(task_info_t)&cpu,&n);
        mach_timebase_info_data_t timebase={0};mach_timebase_info(&timebase);
        uint64_t cpu_ns=timebase.denom?(uint64_t)(((__uint128_t)cpu.total_user+cpu.total_system)*timebase.numer/timebase.denom):0;
        double busy=(previous_time && cpu_ns>=previous_cpu)?(double)(cpu_ns-previous_cpu)/1e9/(now-previous_time):0;
        NSDictionary *state=@{@"monotonic":@(now),@"clock":@"mach absolute time seconds",@"pid":@(getpid()),@"visible":(atomic_load(&visible)?@YES:@NO),@"foreground":(atomic_load(&foreground)?@YES:@NO),
            @"foreground_age_ms":@(age(now,atomic_load(&focus_changed))),@"foreground_transition_count":@(atomic_load(&focus_transitions)),
            @"key_window":(atomic_load(&key_window)?@YES:@NO),@"main_window":(atomic_load(&main_window)?@YES:@NO),@"minimized":(atomic_load(&minimized)?@YES:@NO),
            @"foreground_basis":@"NSApplication.active; visibility is recorded independently",
            @"appkit_age_ms":@(age(now,atomic_load(&appkit_heartbeat))),@"last_present_age_ms":@(age(now,atomic_load(&last_present))),
            @"last_drawable_age_ms":@(age(now,atomic_load(&last_acquire))),@"last_submit_age_ms":@(age(now,atomic_load(&last_submit))),@"last_complete_age_ms":@(age(now,atomic_load(&last_complete))),
            @"cpu_accounting_available":(cpu_result==KERN_SUCCESS && previous_time?@YES:@NO),@"cpu_busy_cores":@(busy),@"pending_count":@(atomic_load(&pending)),@"cpu_gpu_waits":@(atomic_load(&cpu_waits)),@"completed_count":@(atomic_load(&completed_count)),@"dropped":@(atomic_load(&dropped)),
            @"pending":commands,@"events":history,@"threads":thread_states(),@"memory":memory,
            @"event_kinds":@{@"1":@"command-created",@"2":@"command-submitted",@"3":@"command-completed-status-error",@"4":@"cpu-wait-begin",@"5":@"cpu-wait-end",@"6":@"gpu-event-wait",@"7":@"gpu-event-signal",@"8":@"present-request",@"9":@"object-created",@"10":@"encoder-fence-wait",@"11":@"encoder-fence-update",@"12":@"cpu-shared-event-signal",@"13":@"encoder-created-for-command-buffer",@"14":@"application-activation-changed"},
            @"limitations":@[@"Opaque D3DMetal fence mapping and unhooked concrete implementations remain unknown.",@"Unsubmitted buffers can outlive bounded history. Dropped metadata is counted.",@"GPU resource allocation is not a measurement of physical GPU residency."]};
        NSData *data=[NSJSONSerialization dataWithJSONObject:state options:0 error:nil];
        NSString *path=[NSString stringWithFormat:@"%s/%d.gpu.json",folder,getpid()];
        [data writeToFile:path options:NSDataWritingAtomic error:nil];chmod(path.fileSystemRepresentation,0600);
        previous_time=now;previous_allocated=allocated;previous_cpu=cpu_ns;
    }
}
